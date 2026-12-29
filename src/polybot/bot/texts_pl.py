"""Polish texts of the bot (US41). Key = the English text used in the code, value = its translation.

Placeholders in braces and HTML tags must be the same on both sides (checked by ``tests/unit/test_i18n.py``).
"""

from __future__ import annotations

PL: dict[str, str] = {
    # ---------------------------------------------------------------- help and commands
    "<b>PolyBot</b> finds combinations of bets on the same event across prediction markets and sportsbooks, "
    "where the payout covers the investment in every regular outcome. It also reports Polymarket events whose "
    "YES prices add up to less than 1, new wallets placing big bets, trades of wallets you follow, and big bets "
    "in on-chain casinos.\n\n"
    "/signals — active signals for your budget\n"
    "/budget 250 — set the budget per combination\n"
    "/filters — alert types, routes and minimum ROI\n"
    "/minprofit 2.5 — minimum alert profit (0 to reset)\n"
    "/top — Polymarket top traders (day, week, month, all; add 'volume')\n"
    "/follow 0x… — alerts when a wallet trades · /following · /unfollow\n"
    "/casinofollow 0x… — alerts about one casino player · /casinofollowing · /casinounfollow\n"
    "/history — your alerts of the last 30 days, with a CSV file\n"
    "/digest — summary of the day (/digest on: every day)\n"
    "/premium — Premium: alerts without the daily limit\n"
    "/language — English / Polski\n"
    "/stop — pause alerts\n"
    "/help — help\n\n"
    "✅ <b>Signal</b> — reviewed rules, known limits, no loss in the described exceptions.\n"
    "🟡 <b>Candidate</b> — risk flagged (unknown limits, aggregator-only prices or cancellation losses).\n"
    "You place the bets yourself. The bot scans markets and sends alerts.": (
        "<b>PolyBot</b> szuka kombinacji zakładów na to samo wydarzenie na rynkach predykcyjnych i u bukmacherów, "
        "w których wypłata pokrywa wkład przy każdym zwykłym wyniku. Informuje też o wydarzeniach Polymarket, "
        "w których ceny YES sumują się do mniej niż 1, o nowych portfelach z dużymi zakładami, o transakcjach "
        "obserwowanych portfeli i o dużych zakładach w kasynach on-chain.\n\n"
        "/signals — aktywne sygnały dla Twojego budżetu\n"
        "/budget 250 — budżet na jedną kombinację\n"
        "/filters — typy alertów, trasy i minimalne ROI\n"
        "/minprofit 2.5 — minimalny zysk alertu (0 usuwa próg)\n"
        "/top — najlepsi gracze Polymarket (day, week, month, all; dodaj 'volume')\n"
        "/follow 0x… — alerty o transakcjach portfela · /following · /unfollow\n"
        "/casinofollow 0x… — alerty o jednym graczu kasyna · /casinofollowing · /casinounfollow\n"
        "/history — Twoje alerty z ostatnich 30 dni, z plikiem CSV\n"
        "/digest — podsumowanie dnia (/digest on: codziennie)\n"
        "/premium — Premium: alerty bez dziennego limitu\n"
        "/language — English / Polski\n"
        "/stop — wstrzymanie alertów\n"
        "/help — pomoc\n\n"
        "✅ <b>Sygnał</b> — sprawdzone zasady, znane limity, brak straty w opisanych wyjątkach.\n"
        "🟡 <b>Kandydat</b> — oznaczone ryzyko (nieznane limity, ceny tylko z agregatora albo strata przy odwołaniu).\n"
        "Zakłady stawiasz samodzielnie. Bot skanuje rynki i wysyła alerty."
    ),
    "Active signals": "Aktywne sygnały",
    "Budget per combination": "Budżet na kombinację",
    "Filters": "Filtry",
    "Minimum profit": "Minimalny zysk",
    "Top traders": "Najlepsi gracze",
    "Follow a wallet": "Obserwuj portfel",
    "Followed wallets": "Obserwowane portfele",
    "Follow a casino player": "Obserwuj gracza kasyna",
    "Followed casino players": "Obserwowani gracze kasyn",
    "Alert history": "Historia alertów",
    "Summary of the day": "Podsumowanie dnia",
    "Premium": "Premium",
    "English / Polski": "English / Polski",
    "Menu": "Menu",
    "Help": "Pomoc",
    # ---------------------------------------------------------------- menu, budget, filters
    "Subscription active. Budget: {budget}.": "Subskrypcja aktywna. Budżet: {budget}.",
    "Menu:": "Menu:",
    "Choose the language of the bot:": "Wybierz język bota:",
    "The bot now speaks English.": "Bot mówi teraz po polsku.",
    "Current budget: {budget}. Change it with /budget 250": "Obecny budżet: {budget}. Zmiana: /budget 250",
    "Alerts paused. Use /start to resume.": "Alerty wstrzymane. /start włącza je ponownie.",
    "Invalid amount. Example: /budget 250": "Nieprawidłowa kwota. Przykład: /budget 250",
    "Budget must be between 10 and {maximum}.": "Budżet musi być między 10 a {maximum}.",
    "The free plan allows a budget up to {maximum}. /premium removes the cap.": (
        "W darmowym planie budżet może wynosić najwyżej {maximum}. /premium znosi ten limit."
    ),
    "Budget set: {budget}. Calculations for this budget will appear on the next scan.": (
        "Budżet ustawiony: {budget}. Obliczenia dla tego budżetu pojawią się przy następnym skanie."
    ),
    "minimum profit {amount}": "minimalny zysk {amount}",
    "minimum profit is not set (/minprofit 2.5)": "minimalny zysk nie jest ustawiony (/minprofit 2.5)",
    "Alert settings ({line}).\nTop rows switch alert types on/off; the rest refines arbitrage alerts.": (
        "Ustawienia alertów ({line}).\n"
        "Górne wiersze włączają i wyłączają typy alertów, reszta zawęża alerty arbitrażowe."
    ),
    "Usage: /minprofit 2.5 (in your budget currency). Use /minprofit 0 to remove the threshold.": (
        "Użycie: /minprofit 2.5 (w walucie budżetu). /minprofit 0 usuwa próg."
    ),
    "Alerts will require a minimum profit of {amount}.": "Alerty będą wymagać zysku co najmniej {amount}.",
    "Profit threshold removed.": "Próg zysku usunięty.",
    "This subscription belongs to another user": "Ta subskrypcja należy do innego użytkownika",
    "Saved": "Zapisano",
    "📈 Signals": "📈 Sygnały",
    "💰 Budget": "💰 Budżet",
    "⚙️ Filters": "⚙️ Filtry",
    "ℹ️ Help": "ℹ️ Pomoc",
    "🔄 Recheck": "🔄 Sprawdź",
    "📜 Rules": "📜 Zasady",
    "🙈 Hide": "🙈 Ukryj",
    "Signals": "Sygnały",
    "Candidates": "Kandydaci",
    "prediction↔prediction": "predykcyjny↔predykcyjny",
    "prediction↔sportsbook": "predykcyjny↔bukmacher",
    "Arbitrage": "Arbitraż",
    "YES sum < 1": "Suma YES < 1",
    "New-wallet whales": "Nowe duże portfele",
    "Casino players": "Gracze kasyn",
    # ---------------------------------------------------------------- signals and card actions
    "No active signals for a budget of {budget}. New alerts will be sent when available.": (
        "Brak aktywnych sygnałów dla budżetu {budget}. Nowe alerty przyjdą, gdy się pojawią."
    ),
    "🔒 More active signals with /premium: {n}.": "🔒 Więcej aktywnych sygnałów z /premium: {n}.",
    "This card belongs to another user": "Ta karta należy do innego użytkownika",
    "This card is out of date": "Ta karta jest nieaktualna",
    "Hidden: updates for this combination are muted": "Ukryto: aktualizacje tej kombinacji są wyciszone",
    "A newer revision is available — showing it now": "Jest nowsza wersja — już ją pokazuję",
    "Market approval has changed. Wait for a reviewed signal.": (
        "Zatwierdzenie rynku się zmieniło. Poczekaj na sprawdzony sygnał."
    ),
    "Rechecking…": "Sprawdzam…",
    "🔄 <b>Rechecked</b> (rev. {rev})": "🔄 <b>Sprawdzono ponownie</b> (wer. {rev})",
    "🔁 <b>Update</b> (rev. {rev})": "🔁 <b>Aktualizacja</b> (wer. {rev})",
    # ---------------------------------------------------------------- opportunity card
    "✅ <b>SIGNAL</b>": "✅ <b>SYGNAŁ</b>",
    "🟡 <b>CANDIDATE</b> (risk flagged)": "🟡 <b>KANDYDAT</b> (oznaczone ryzyko)",
    "prediction ↔ prediction": "rynek predykcyjny ↔ rynek predykcyjny",
    "prediction ↔ sportsbook": "rynek predykcyjny ↔ bukmacher",
    "sportsbook ↔ sportsbook": "bukmacher ↔ bukmacher",
    "Winner": "Zwycięzca",
    "Match result (1X2)": "Wynik meczu (1X2)",
    "Total": "Suma punktów",
    "full game (including overtime)": "cały mecz (z dogrywką)",
    "regulation time": "regulaminowy czas gry",
    "<b>Bets</b> (budget {budget}):": "<b>Zakłady</b> (budżet {budget}):",
    "available {size}": "dostępne {size}",
    "limit: unknown": "limit: nieznany",
    ", fee {fee}": ", prowizja {fee}",
    "   buy {size} contracts at avg. {avg} (best {best}){fee} = <b>{cost}</b> · {available}": (
        "   kup kontrakty: {size}, średnio po {avg} (najlepsza {best}){fee} = <b>{cost}</b> · {available}"
    ),
    "   stake <b>{stake}</b> @ {best} · {available}": "   stawka <b>{stake}</b> @ {best} · {available}",
    "   winning payout: {payout}": "   wypłata przy wygranej: {payout}",
    "<b>P&amp;L by scenario:</b>": "<b>Wynik w każdym scenariuszu:</b>",
    "<i>Exceptions:</i>": "<i>Wyjątki:</i>",
    "❓ unknown": "❓ nieznane",
    "💰 Min. P&amp;L: <b>{profit}</b> · ROI {roi}% · invested {cost}": (
        "💰 Min. wynik: <b>{profit}</b> · ROI {roi}% · wkład {cost}"
    ),
    "📸 Snapshot: {taken} · expires {expires} · rev. {rev}": "📸 Ceny z: {taken} · ważne do {expires} · wer. {rev}",
    "<i>Place bets yourself. Verify the price and limit before placing a bet.</i>": (
        "<i>Zakłady stawiasz samodzielnie. Przed postawieniem sprawdź cenę i limit.</i>"
    ),
    "Win: ": "Wygrywa: ",
    "NOT ": "NIE ",
    "Draw": "Remis",
    "Not a draw": "Bez remisu",
    " (refund)": " (zwrot)",
    "Event cancelled": "Wydarzenie odwołane",
    "Postponed beyond the cutoff": "Przełożone poza dopuszczalny termin",
    # ---------------------------------------------------------------- rules and reasons
    "📜 <b>Settlement rules by leg</b>": "📜 <b>Zasady rozliczenia każdego zakładu</b>",
    " <i>(assumed rules — verify)</i>": " <i>(zasady domyślne — sprawdź)</i>",
    "• cancellation: {policy}": "• odwołanie: {policy}",
    "• postponement: {policy}": "• przełożenie: {policy}",
    "• draw (if no draw selection): {policy}": "• remis (gdy nie można go obstawić): {policy}",
    "• overtime included: {answer}": "• dogrywka wliczona: {answer}",
    "• rules version: <code>{version}</code>": "• wersja zasad: <code>{version}</code>",
    "rules source": "źródło zasad",
    "yes": "tak",
    "no": "nie",
    "unknown": "nieznane",
    "win": "wygrana",
    "loss": "przegrana",
    "stake refunded (fees are not refunded)": "zwrot stawki (bez prowizji)",
    "50/50 settlement": "rozliczenie 50/50",
    "NO wins": "wygrywa NO",
    "position carries over to the rescheduled event": "pozycja przechodzi na nowy termin",
    "❌ <b>Signal closed</b> · {title}\nReason: {reason}\nLast revision: {rev}": (
        "❌ <b>Sygnał zamknięty</b> · {title}\nPowód: {reason}\nOstatnia wersja: {rev}"
    ),
    "venue limits are unknown": "limity platformy są nieznane",
    "price freshness is confirmed only by the aggregator": "aktualność ceny potwierdza tylko agregator",
    "sportsbook rules are assumed — verify them": "zasady bukmachera są domyślne — sprawdź je",
    "the venue does not publish its fee; an assumed fee is used": (
        "platforma nie publikuje prowizji; przyjęto prowizję szacunkową"
    ),
    "users report cut stakes or odds at this venue": "użytkownicy zgłaszają cięcie stawek lub kursów na tej platformie",
    "users report voided winning bets at this venue": "użytkownicy zgłaszają anulowanie wygranych na tej platformie",
    "users report long verification and slow withdrawals at this venue": (
        "użytkownicy zgłaszają długą weryfikację i wolne wypłaty na tej platformie"
    ),
    "sharp line that moves first — re-check the other prices": (
        "ostra linia, która zmienia się pierwsza — sprawdź ponownie pozostałe ceny"
    ),
    "users report unpaid withdrawals at this venue": "użytkownicy zgłaszają niewypłacone środki na tej platformie",
    "a cancellation or postponement may cause a loss": "odwołanie lub przełożenie może przynieść stratę",
    "cancellation or postponement settlement is unknown": "rozliczenie odwołania lub przełożenia jest nieznane",
    "the opportunity is no longer profitable": "okazja nie jest już opłacalna",
    "quote is unavailable": "kurs jest niedostępny",
    "quote has expired": "kurs wygasł",
    "market is closed or suspended": "rynek jest zamknięty lub zawieszony",
    "event has started": "wydarzenie już się zaczęło",
    "negative P&L": "ujemny wynik",
    "profit is below the threshold": "zysk jest poniżej progu",
    "no edge at the best prices": "brak przewagi przy najlepszych cenach",
    "exchange rate has expired": "kurs waluty wygasł",
    "exchange rate is unavailable": "kurs waluty jest niedostępny",
    "solver evaluation limit exceeded": "przekroczono limit obliczeń",
    "market approval or settlement rules have changed": "zmieniło się zatwierdzenie rynku lub zasady rozliczenia",
    "a newer revision is available": "jest nowsza wersja",
    # ---------------------------------------------------------------- wallet and YES-sum alerts
    "{side} <b>{outcome}</b>: {amount} ({size} shares @ {price})": (
        "{side} <b>{outcome}</b>: {amount} (akcje: {size} @ {price})"
    ),
    "BUY": "KUPNO",
    "SELL": "SPRZEDAŻ",
    "Market": "Rynek",
    "Wallet": "Portfel",
    "Event": "Wydarzenie",
    "first trade {at} UTC": "pierwsza transakcja {at} UTC",
    "no earlier trades": "brak wcześniejszych transakcji",
    "🐋 <b>NEW WALLET, BIG BET</b>": "🐋 <b>NOWY PORTFEL, DUŻY ZAKŁAD</b>",
    "Wallet <code>{wallet}</code> ({who}): {trades} trades so far, {first}": (
        "Portfel <code>{wallet}</code> ({who}): dotychczasowe transakcje: {trades}, {first}"
    ),
    "<i>Information only — new wallets with big bets are sometimes informed, often not.</i>": (
        "<i>Tylko informacja — nowe portfele z dużymi zakładami czasem coś wiedzą, często nie.</i>"
    ),
    "👀 <b>FOLLOWED WALLET</b> · {who}": "👀 <b>OBSERWOWANY PORTFEL</b> · {who}",
    "🧮 <b>POLYMARKET YES SUM &lt; 1</b>": "🧮 <b>POLYMARKET: SUMA YES &lt; 1</b>",
    "<b>{title}</b> — outcomes: {n}, exactly one pays 1 USDC per share": (
        "<b>{title}</b> — wyniki: {n}, dokładnie jeden płaci 1 USDC za akcję"
    ),
    "Best asks add up to {total}": "Suma najlepszych cen: {total}",
    "Buy <b>{shares}</b> YES shares of every outcome: cost {cost} (fees {fees})": (
        "Kup po <b>{shares}</b> akcji YES każdego wyniku: koszt {cost} (prowizje {fees})"
    ),
    "Payout {payout} · profit <b>+{profit}</b> ({roi}%)": "Wypłata {payout} · zysk <b>+{profit}</b> ({roi}%)",
    "<i>Check every outcome's price before buying: the edge disappears if one leg moves.</i>": (
        "<i>Przed zakupem sprawdź cenę każdego wyniku: przewaga znika, gdy zmieni się choć jedna cena.</i>"
    ),
    # ---------------------------------------------------------------- casino
    "🎰 <b>CASINO: BIG WIN</b>": "🎰 <b>KASYNO: DUŻA WYGRANA</b>",
    "🎰 <b>CASINO: BIG BET</b>": "🎰 <b>KASYNO: DUŻY ZAKŁAD</b>",
    "Player": "Gracz",
    "Stake": "Stawka",
    "won <b>{payout}</b>{mult}": "wygrana <b>{payout}</b>{mult}",
    "got back {payout}": "zwrot {payout}",
    "lost the stake": "stawka przegrana",
    "Transaction": "Transakcja",
    "<i>Information only — gambling carries a high risk of loss.</i>": (
        "<i>Tylko informacja — hazard wiąże się z dużym ryzykiem straty.</i>"
    ),
    "Format: /casinofollow 0xPLAYER [min_usd] [label]\n"
    "Example: /casinofollow 0x0d6a1ada6d7ff785ab4b7263d9ce8e2baa85aa98 50 high roller\n"
    "Copy the address from a casino alert. While your list is empty you get every big bet; "
    "with at least one player you get only the bets of your players.": (
        "Format: /casinofollow 0xGRACZ [min_usd] [nazwa]\n"
        "Przykład: /casinofollow 0x0d6a1ada6d7ff785ab4b7263d9ce8e2baa85aa98 50 gruba ryba\n"
        "Adres skopiuj z alertu kasyna. Gdy lista jest pusta, dostajesz każdy duży zakład; "
        "gdy jest na niej choć jeden gracz — tylko zakłady swoich graczy."
    ),
    "⚠️ Casino alerts are not switched on in this bot yet.": "⚠️ Alerty kasyn nie są jeszcze włączone w tym bocie.",
    "Your limit of followed casino players is {n}. /casinounfollow one first.": (
        "Limit obserwowanych graczy kasyn to {n}. Najpierw usuń kogoś: /casinounfollow."
    ),
    ": casino bets and wins from {minimum} USD. /casinofollowing lists your players.": (
        ": zakłady i wygrane w kasynie od {minimum} USD. Lista graczy: /casinofollowing."
    ),
    "Format: /casinounfollow 0xPLAYER": "Format: /casinounfollow 0xGRACZ",
    "You do not follow this player.": "Nie obserwujesz tego gracza.",
    "You do not follow any casino player yet.": "Nie obserwujesz jeszcze żadnego gracza kasyna.",
    "🎰 <b>Followed casino players</b>": "🎰 <b>Obserwowani gracze kasyn</b>",
    # ---------------------------------------------------------------- followed wallets and ranking
    "Format: /follow 0xWALLET [min_usdc] [label]\n"
    "Example: /follow 0x0d6a1ada6d7ff785ab4b7263d9ce8e2baa85aa98 500 big fish\n"
    "Copy the address from a Polymarket profile link (polymarket.com/profile/0x…) or from /top.": (
        "Format: /follow 0xPORTFEL [min_usdc] [nazwa]\n"
        "Przykład: /follow 0x0d6a1ada6d7ff785ab4b7263d9ce8e2baa85aa98 500 gruba ryba\n"
        "Adres skopiuj z linku do profilu Polymarket (polymarket.com/profile/0x…) albo z /top."
    ),
    "Now following {who}": "Obserwujesz {who}",
    "Updated {who}": "Zmieniono {who}",
    ": alerts for trades from {minimum} USDC. /following lists your wallets.": (
        ": alerty o transakcjach od {minimum} USDC. Lista portfeli: /following."
    ),
    "Your limit of followed wallets is {n}. /unfollow one first.": (
        "Limit obserwowanych portfeli to {n}. Najpierw usuń któryś: /unfollow."
    ),
    "Format: /unfollow 0xWALLET": "Format: /unfollow 0xPORTFEL",
    "Removed.": "Usunięto.",
    "You do not follow this wallet.": "Nie obserwujesz tego portfela.",
    "You do not follow any wallet yet.": "Nie obserwujesz jeszcze żadnego portfela.",
    "👀 <b>Followed wallets</b>": "👀 <b>Obserwowane portfele</b>",
    "from {minimum}": "od {minimum}",
    "Polymarket did not answer. Try again in a minute.": "Polymarket nie odpowiada. Spróbuj za minutę.",
    "The leaderboard is empty right now.": "Ranking jest teraz pusty.",
    "🏆 <b>Polymarket top traders</b> · {period} · {by}": "🏆 <b>Najlepsi gracze Polymarket</b> · {period} · {by}",
    "by profit": "według zysku",
    "by volume": "według wolumenu",
    "day": "dzień",
    "week": "tydzień",
    "month": "miesiąc",
    "all": "cały czas",
    "volume": "wolumen",
    " · {roi}% of volume": " · {roi}% wolumenu",
    "Follow one: /follow 0x… (copy the address from the profile link)": (
        "Obserwuj gracza: /follow 0x… (adres skopiuj z linku do profilu)"
    ),
    # ---------------------------------------------------------------- history and daily summary
    "📄 Download CSV": "📄 Pobierz CSV",
    "🗂 <b>Alert history</b> · last {days} days · alerts: {n}": (
        "🗂 <b>Historia alertów</b> · ostatnie dni: {days} · alerty: {n}"
    ),
    "The CSV file contains all of them.": "Plik CSV zawiera wszystkie.",
    "No alerts in the last {days} days.": "Brak alertów z ostatnich dni ({days}).",
    "Alerts: {n}": "Alerty: {n}",
    "Usage: /history [days, 1–{maximum}] [csv]. Example: /history 7 csv": (
        "Użycie: /history [dni, 1–{maximum}] [csv]. Przykład: /history 7 csv"
    ),
    "Daily summary is on: every day after {hour}:00 UTC. /digest off stops it.": (
        "Podsumowanie dnia włączone: codziennie po {hour}:00 UTC. Wyłącza je /digest off."
    ),
    "Daily summary is off. /digest shows it at any time.": (
        "Podsumowanie dnia wyłączone. /digest pokazuje je w każdej chwili."
    ),
    "Get it every day: /digest on": "Chcesz dostawać je codziennie? /digest on",
    "🗓 <b>Your day</b> · {at} UTC, last 24 hours": "🗓 <b>Twój dzień</b> · {at} UTC, ostatnie 24 godziny",
    "<b>Best opportunities</b>": "<b>Najlepsze okazje</b>",
    "still active, /signals": "nadal aktywna, /signals",
    "finished": "zakończona",
    "None for your budget and filters.": "Brak dla Twojego budżetu i filtrów.",
    "<b>Followed wallets</b> (Polymarket result of the day)": (
        "<b>Obserwowane portfele</b> (wynik dnia na Polymarket)"
    ),
    "no data": "brak danych",
    "… and {n} more: /following": "… i jeszcze {n}: /following",
    "None yet. Add one: /follow 0x…": "Jeszcze żadnego. Dodaj: /follow 0x…",
    # ---------------------------------------------------------------- premium
    "⭐ {days} days — {stars} Stars": "⭐ {days} dni — {stars} Stars",
    "⭐ <b>Premium is active</b> until {until} ({days} days left).": (
        "⭐ <b>Premium jest aktywne</b> do {until} (pozostało dni: {days})."
    ),
    "Your plan: <b>Free</b>.": "Twój plan: <b>darmowy</b>.",
    "<b>Free</b>\n"
    "• up to {alerts} alerts per 24 hours\n"
    "• /signals shows {cards} card(s)\n"
    "• budget up to {free_budget}\n\n"
    "<b>Premium</b>\n"
    "• every alert, no daily limit\n"
    "• /signals shows all active cards\n"
    "• budget up to {premium_budget}\n\n"
    "Buying again extends the current period. Payment in Telegram Stars.": (
        "<b>Plan darmowy</b>\n"
        "• alerty na 24 godziny: do {alerts}\n"
        "• karty w /signals: {cards}\n"
        "• budżet do {free_budget}\n\n"
        "<b>Premium</b>\n"
        "• wszystkie alerty, bez dziennego limitu\n"
        "• /signals pokazuje wszystkie aktywne karty\n"
        "• budżet do {premium_budget}\n\n"
        "Ponowny zakup przedłuża obecny okres. Płatność w Telegram Stars."
    ),
    "This plan is no longer available. Open /premium again.": (
        "Ten plan nie jest już dostępny. Otwórz ponownie /premium."
    ),
    "PolyBot Premium — {days} days": "PolyBot Premium — {days} dni",
    "PolyBot alerts without the free-plan limits, days: {days}.": (
        "Alerty PolyBot bez limitów darmowego planu, liczba dni: {days}."
    ),
    "{days} days": "{days} dni",
    "Unknown invoice.": "Nieznana faktura.",
    "The price has changed. Open /premium again.": "Cena się zmieniła. Otwórz ponownie /premium.",
    "Payment received, but it could not be matched to a plan. "
    "An admin will check it — use /paysupport and keep this message.": (
        "Płatność dotarła, ale nie udało się jej przypisać do planu. "
        "Sprawdzi to administrator — użyj /paysupport i zachowaj tę wiadomość."
    ),
    "⭐ Thank you! Premium is active until {until}.": "⭐ Dziękujemy! Premium jest aktywne do {until}.",
    "Write to {contact}": "Napisz do {contact}",
    "Contact the bot administrator": "Skontaktuj się z administratorem bota",
    "<b>Payment support</b>\n{where}, and include the date of the payment. "
    "Premium is a digital service; if alerts did not work because of us, we refund the Stars.": (
        "<b>Pomoc w sprawie płatności</b>\n{where} i podaj datę płatności. "
        "Premium to usługa cyfrowa; jeśli alerty nie działały z naszej winy, zwracamy Stars."
    ),
}
