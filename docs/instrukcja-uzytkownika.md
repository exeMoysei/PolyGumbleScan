# Instrukcja użytkownika PolyBot

PolyBot to bot w Telegramie. Porównuje kursy na rynkach predykcyjnych i u bukmacherów i wysyła alert, gdy znajdzie
okazję. **Bot nie stawia zakładów i nie ma dostępu do Twoich pieniędzy.** Każdy zakład stawiasz samodzielnie i na
własne ryzyko.

## Pierwsze kroki

1. Otwórz bota w Telegramie i wyślij `/start`. Od tej chwili dostajesz alerty.
2. Wybierz język: `/language` (angielski lub polski).
3. Ustaw budżet na jedną kombinację zakładów, np. `/budget 250`. Bot dopasuje do niego stawki.
4. W `/filters` wyłącz typy alertów, których nie chcesz.

`/stop` wstrzymuje alerty, `/start` włącza je ponownie. Ustawienia zostają.

## Rodzaje alertów

| Alert | Co oznacza |
|---|---|
| ✅ **Sygnał** | Kombinacja zakładów na różnych platformach daje zysk przy każdym zwykłym wyniku. Zasady są sprawdzone, limity znane, a w opisanych wyjątkach nie ma straty. |
| 🟡 **Kandydat** | Zysk jest możliwy, ale coś jest niepewne, np. nieznany limit bukmachera albo strata przy odwołaniu meczu. Powód jest na karcie przy ⚠️. |
| 🧮 **Suma YES < 1** | W jednym wydarzeniu Polymarket kupno YES każdego wyniku kosztuje mniej niż pewna wypłata 1 USDC. |
| 🐋 **Nowy portfel, duży zakład** | Portfel z bardzo krótką historią postawił dużą kwotę na Polymarket. |
| 👀 **Obserwowany portfel** | Transakcja portfela, który obserwujesz. |
| 🎰 **Kasyno** | Duży zakład lub duża wygrana w kasynie on-chain. Działa, jeśli administrator włączył to źródło. |

Alerty 🐋, 👀 i 🎰 to tylko informacja, a nie porada, co obstawiać.

## Jak czytać kartę okazji

* **Zakłady** — co, gdzie i za ile kupić. Stawki mieszczą się w Twoim budżecie i uwzględniają prowizje.
* **Wynik w każdym scenariuszu** — ile zyskasz lub stracisz przy każdym wyniku.
* **Wyjątki** — odwołanie i przełożenie meczu. Platformy rozliczają je różnie, więc tu może pojawić się strata.
* **Min. wynik i ROI** — najgorszy zwykły wynik w pieniądzach i w procentach wkładu.
* **Ceny z … · ważne do …** — ceny szybko się zmieniają.

Przyciski pod kartą:

* **Sprawdź** — pobiera aktualne ceny. Użyj go tuż przed postawieniem zakładów.
* **Zasady** — jak każda platforma rozlicza odwołanie, przełożenie, remis i dogrywkę.
* **Ukryj** — nie pokazuj więcej tej kombinacji.

### Zanim postawisz

1. Naciśnij **Sprawdź**.
2. Porównaj cenę i dostępny limit na stronie platformy.
3. Postaw **wszystkie** zakłady z karty. Jeden zakład bez pozostałych to zwykły zakład z pełnym ryzykiem.

## Polecenia

| Polecenie | Opis |
|---|---|
| `/signals` | aktywne okazje dla Twojego budżetu |
| `/budget 250` | budżet na jedną kombinację |
| `/filters` | typy alertów, sygnały/kandydaci, trasy, minimalne ROI |
| `/minprofit 2.5` | minimalny zysk alertu arbitrażowego; `0` usuwa próg |
| `/top week` | ranking graczy Polymarket: `day`, `week`, `month`, `all`; dodaj `volume`, aby sortować według wolumenu |
| `/history 7` | Twoje alerty z ostatnich 7 dni (domyślnie 30, najwyżej 90) |
| `/history 7 csv` | to samo jako plik CSV do arkusza |
| `/digest` | podsumowanie ostatnich 24 godzin |
| `/digest on`, `/digest off` | codzienne podsumowanie: włącz, wyłącz |
| `/language` | język bota |
| `/premium`, `/paysupport` | plan Premium i pomoc w sprawie płatności (jeśli Premium jest włączone) |
| `/stop`, `/start` | wstrzymanie i wznowienie alertów |
| `/help` | lista poleceń |

### Obserwowanie portfeli Polymarket

`/follow 0xADRES 500 gruba ryba` — alerty o transakcjach tego portfela od 500 USDC, z Twoją nazwą. Kwotę i nazwę można
pominąć. Adres skopiujesz z linku do profilu na Polymarket albo z `/top`. Lista: `/following`, usuwanie:
`/unfollow 0xADRES`.

### Obserwowanie graczy kasyn

Bez własnej listy dostajesz wszystkie duże zakłady. Po dodaniu pierwszego gracza dostajesz alerty **tylko** o graczach
ze swojej listy.

`/casinofollow 0xADRES 50 Joe` — zakłady i wygrane tego gracza od 50 USD. Adres jest w alercie kasyna. Lista:
`/casinofollowing`, usuwanie: `/casinounfollow 0xADRES`.

## Częste pytania

**Nie dostaję alertów.** Sprawdź `/filters` i `/minprofit`: zbyt wysoki próg odrzuca większość okazji. Okazje zależą
też od rynku i bywają dni bez żadnej. W planie darmowym obowiązuje dzienny limit alertów (`/premium`).

**Karta zniknęła albo mówi „Sygnał zamknięty”.** Ceny się zmieniły i zysku już nie ma. To normalne: okazje często
trwają krótko.

**W podsumowaniu dnia jest „brak danych”.** Polymarket nie podał wyniku tego portfela. To nie znaczy, że wynik to zero.

**W jakim czasie są godziny?** Wszędzie w UTC. W Polsce to +1 godzina zimą i +2 latem.

## Ryzyko

* Cena może się zmienić między jednym zakładem a drugim.
* Bukmacher może ograniczyć stawkę lub anulować zakład.
* Odwołany albo przełożony mecz platformy mogą rozliczyć różnie. Sprawdź **Zasady**.
* Dostępność platform i zasady gry zależą od kraju. Sprawdź, czy możesz legalnie z nich korzystać. Hazard jest
  dozwolony od 18 lat i może uzależniać.
