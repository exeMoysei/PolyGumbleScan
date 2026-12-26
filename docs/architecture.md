# Architektura PolyBot

Modularny monolit w trzech warstwach: `data/` (API, baza, kursy) → `logic/` (reguły bez I/O) ← `bot/` (Telegram),
połączonych przez `services/`. Lokalnie wszystko działa w jednym procesie (`python -m polybot run`, SQLite, kursy
w pamięci). Na serwerze trzy procesy (`run-ingest`, `run-scan`, `run-bot`) skalowane niezależnie; PostgreSQL jest
źródłem prawdy, Redis przechowuje tylko bieżące kursy oraz strumień zmian dla skanera.

## Przepływ danych

1. **Discovery** (`services/ingest.py`, co `DISCOVERY_INTERVAL_S`): każdy adapter zwraca `ProviderEvent`
   i `ProviderMarket` z rozpoznanymi zasadami (`RuleSet`). Awaria jednego źródła nie zatrzymuje pozostałych.
2. **Dopasowanie wydarzeń** (`logic/events.py`):
   * nazwa → stabilne ID drużyny (`TeamRegistry`): dokładny alias → kod platformy → „zawiera dokładnie jeden
     alias” → porównanie rozmyte (rapidfuzz, próg 88 i odstęp 6 od drugiego kandydata). Dopasowanie rozmyte
     nigdy nie jest uznawane za pewne i zawsze trafia do weryfikacji. Niejednoznaczne aliasy (np. „Los Angeles”
     w NBA) są automatycznie usuwane ze słownika;
   * grupowanie po `(liga, nieuporządkowana para drużyn)`, potem po czasie startu: dokładne czasy w oknie 3 h,
     najbliższy klaster, najwyżej jedno wydarzenie danej platformy w klastrze;
   * wydarzenia „tylko data” (Kalshi) są dołączane do jedynego meczu tego lokalnego dnia ligi; przy
     doubleheaderze — po numerze gry, w przeciwnym razie osobny klaster `ambiguous_doubleheader`;
   * role gospodarz/gość ustalane głosowaniem platform, konflikt → `role_conflict`;
   * pewność (`confidence`) spada za rozmyte nazwy, rozbieżność czasu i konflikt ról.
3. **Dopasowanie rynków** (`logic/markets.py`): klucz `wydarzenie|typ|okres[|linia]`. Wyniki zamieniane są
   na kanoniczne `Selection` (w których zwykłych scenariuszach wygrywają, gdzie jest zwrot, gdzie wynik zależy
   od zasad platformy). „Nie” na kontrakcie binarnym = wszystkie scenariusze poza „tak”. Brakujące zasady
   (`unknown`) i zasady domyślne → `needs_review`.
4. **Ręczna weryfikacja**: `/pending` w Telegramie albo `polybot mappings`. Akceptacja zapisuje wersję zasad
   i parametry (drużyny, czas, typ, okres, linia). Każda zmiana → `invalidated`, aktywne sygnały dla klucza
   są zamykane.
5. **Kursy**: tylko dla zatwierdzonych rynków. Zapis do Redisa jest monotoniczny (Lua): starszy lub powtórzony
   kurs jest odrzucany. Każdy zapis to zdarzenie w `pb:changes`. Historia — w `quote_snapshots`
   (ograniczony czas przechowywania).
6. **Skan** (`services/scan.py` → `logic/scanner.py`): przeliczenie kluczy, dla których przyszły zmiany
   (z debounce), pełne przeliczenie co 30 s (TTL). Filtry: status, TTL per źródło, różnica czasu między nogami,
   kurs walut, start wydarzenia. Kombinacje 2–3 nóg pokrywające wszystkie zwykłe scenariusze bez nakładania się,
   na różnych platformach; trasa musi być włączona.
7. **Publikacja**: przed zapisem sprawdzane jest, czy kursy wejściowe się nie zmieniły. Okazja i wpisy outbox
   zapisywane są w jednej transakcji; deduplikacja po `(czat, fingerprint, rewizja)`; nowa rewizja tylko przy
   istotnej zmianie (werdykt, rozmiary, ceny, zysk w krokach 0.5). Identyczny sygnał zamknięty z powodu braku
   danych (restart, awaria źródła) jest reaktywowany bez ponownego powiadomienia.
8. **Powiadomienia** (`bot/notifier.py`): pobranie z dzierżawą (`FOR UPDATE SKIP LOCKED`), backoff,
   rezygnacja po wygaśnięciu sygnału; przy niepewnej odpowiedzi Telegrama — ponowienie z wpisem w logu
   (możliwy duplikat).

## Matematyka

* Wstępna selekcja dla podziału liniowego: `S = Σ 1/dᵢ` po najlepszych cenach z prowizją — to dolna granica
  kosztu, więc `S ≥ 1` pewnie odrzuca. `S < 1` to tylko kandydat dla solvera.
* Decyzja zapada na scenariuszach: `pnl[s] = Σ cashflow(noga, s) − Σ koszt_całkowity(noga)`, gdzie koszt to
  przejście po poziomach arkusza + prowizja wg modelu platformy + kurs walut z rezerwą na niekorzyść
  użytkownika; wypłata bukmachera zaokrąglana w dół do centa; przy zwrocie wraca tylko nominał, prowizje nie.
* Solver: kotwicą jest noga z najmniejszą liczbą dopuszczalnych rozmiarów; dla pozostałych sprawdzane są
  sąsiednie dopuszczalne rozmiary wokół punktu równej wypłaty oraz granice. Przeszukiwanie jest ograniczone
  (`solver_limit`). Wybór: maksimum najmniejszego zysku w zwykłych scenariuszach, przy remisie mniejszy wkład.
  Plany bez straty w opisanych wyjątkach dają „zwykły” sygnał; najlepszy plan bez tego ograniczenia — osobnego
  „kandydata”.
* Przełożenie: jeśli obie pozycje „czekają na rozegranie”, scenariusz równa się najgorszemu zwykłemu; jeśli
  jedna strona jest anulowana, pozostała pozycja w najgorszym razie przegrywa.
* Werdykt: sygnał tylko wtedy, gdy minimum przekracza progi kwotowy i procentowy, limity są znane, świeżość
  potwierdza sama platforma i nie ma straty w wyjątkach. W przeciwnym razie — kandydat z listą powodów.

## Model danych (PostgreSQL)

`providers`, `canonical_events`, `provider_events`, `rule_sets`, `markets`, `outcomes`, `market_mappings`,
`quote_snapshots`, `opportunities`, `scan_rejections`, `subscriptions`, `outbox`, `hidden_opportunities`,
`system_flags`, `team_aliases`, `admin_actions`, `payments`, `followed_wallets`, `followed_players`, `seen_trades`,
`source_health`. Zewnętrzne ID są unikalne w obrębie dostawcy, kwoty i ceny to
`NUMERIC`, daty w UTC. Schemat tworzą migracje w `migrations/versions/`.

## Alerty Polymarket bez drugiej platformy (`services/wallets.py`)

* **Suma YES < 1** (`logic/yes_sum.py`): dla wydarzeń `negRisk` (wyniki wykluczające się i wyczerpujące) kupno
  tej samej liczby akcji YES każdego wyniku daje pewną wypłatę. Szukana jest liczba akcji o największym zysku
  po przejściu po arkuszach i prowizjach, w granicach budżetu `YES_SUM_BUDGET`.
* **Nowy portfel, duży zakład** (`logic/wallets.py`): transakcje ≥ `WHALE_MIN_USDC` z Data API v2; portfel jest
  „nowy”, gdy cała jego historia ma ≤ `WHALE_MAX_PRIOR_TRADES` transakcji z ostatnich `WHALE_MAX_AGE_DAYS` dni.
* **Obserwowane portfele**: świeże transakcje (≤ 1 h) portfeli z `/follow`, powyżej progu ustawionego przez
  użytkownika.
* Każda transakcja trafia do tabeli `seen_trades`, więc restart nie powtarza alertów. Wiadomości idą przez ten sam
  outbox co karty arbitrażu; wysyłka sprawdza, czy typ alertu jest włączony i czy publikacja nie jest wstrzymana.

## Alerty kasyn (`services/casino.py`)

Co `CASINO_INTERVAL_S` pobierane są rozliczone zakłady BetSwirl z Polygon (`data/casino.py`), przeliczane na USD
i przydzielane czatom (`logic/casino_alerts.py`, `audience`): czat bez listy graczy dostaje zakłady powyżej progów
ogólnych, czat z listą — tylko zakłady swoich graczy, od własnego minimum. Okna odpytywania zachodzą na siebie, a
powtórki odrzuca tabela `seen_trades` (klucz: transakcja + pozycja w bloku). Alerty portfeli i kasyn działają
w procesie bota (`run` i `run-bot`), bo potrzebują tylko bazy.

## Język bota (`bot/i18n.py`)

Teksty w kodzie są po angielsku, w `tr("…")`; polskie tłumaczenia są w `bot/texts_pl.py`. Język czatu
(`subscriptions.language`) ustawia middleware dla każdej wiadomości. Alerty trafiają do kolejki osobno dla każdego
języka odbiorców, a karty okazji są renderowane przy wysyłce. Test `tests/unit/test_i18n.py` sprawdza, że żadnego
tłumaczenia nie brakuje. Komendy administratora pozostają po angielsku.

## Historia i podsumowanie dnia

`/history` czyta z `outbox` tylko alerty faktycznie dostarczone. Podsumowanie dnia (`services/digest.py`) wysyłane jest
raz dziennie czatom z `/digest on`; data w kluczu deduplikacji chroni przed powtórką po restarcie.

## Monitoring (`services/health.py`)

Każde zadanie zapisuje wynik przebiegu w `source_health`, a monitor w procesie bota ocenia je regułami z
`logic/health.py` i pisze do admina. Szczegóły progów: [runbook.md](runbook.md).
