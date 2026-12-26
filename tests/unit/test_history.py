"""US42/US43: CSV export, arguments, day result of a wallet and the summary text (no database, no network)."""

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

from polybot.bot.alerts import render_digest
from polybot.bot.i18n import use_lang
from polybot.data.polymarket_users import parse_day_pnl
from polybot.logic.alerts import AlertType
from polybot.logic.history import (
    AlertRecord,
    BestOpportunity,
    Digest,
    WalletResult,
    count_by_type,
    parse_days,
    plain_text,
    to_csv,
)

NOW = datetime(2026, 12, 23, 19, 0, tzinfo=UTC)
CARD = AlertRecord(
    NOW, AlertType.ARBITRAGE, "Łódź @ Boston", "", "signal", "prediction_prediction", "closed", "USD",
    Decimal(97), Decimal("-1.5"), Decimal("0.0123"),
)  # fmt: skip
EVIL = AlertRecord(NOW, AlertType.WHALES, '=HYPERLINK("http://x")', 'line 1\nline; "2"')


def test_csv_opens_in_a_spreadsheet_and_cannot_run_formulas() -> None:
    for sep in (",", ";"):
        raw = to_csv([CARD, EVIL], delimiter=sep)
        assert raw.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=sep))
        assert rows[0]["title"] == "Łódź @ Boston" and rows[0]["roi_percent"] == "1.23"
        assert rows[0]["min_profit"] == "-1.50"  # a number stays a number
        assert rows[1]["title"].startswith("'=") and rows[1]["details"] == 'line 1\nline; "2"'
        assert rows[1]["cost"] == ""


def test_arguments_and_counts() -> None:
    assert [parse_days(x) for x in (None, " ", "7", "90", "0", "91", "x")] == [30, 30, 7, 90, None, None, None]
    assert list(count_by_type([EVIL, CARD, EVIL]).items()) == [(AlertType.WHALES, 2), (AlertType.ARBITRAGE, 1)]
    assert plain_text("🐋 <b>A &amp; B</b>\n") == "🐋 A & B"


def test_day_pnl_unknown_is_not_zero() -> None:
    def series(*values: float | None) -> dict:  # type: ignore[type-arg]
        return {"data": {"points": [{"position_pnl": v} for v in values]}}

    assert parse_day_pnl(series(100.5, None, 130.75)) == Decimal("30.25")
    assert parse_day_pnl(series(100, 40)) == Decimal(-60)
    assert parse_day_pnl(series(100, None)) is None
    assert parse_day_pnl(series(100)) is None and parse_day_pnl({"data": None}) is None


def test_digest_text() -> None:
    d = Digest(
        NOW,
        {AlertType.YES_SUM: 2},
        (BestOpportunity("A <b> C", Decimal("2.5"), Decimal("0.01"), "USD", True),),
        (WalletResult("0x" + "1" * 40, "Joe", Decimal(-5)), WalletResult("0x" + "2" * 40, None, None)),
        3,
    )
    text = render_digest(d)
    assert "A &lt;b&gt; C" in text and "+2.50 USD" in text and "YES sum &lt; 1: 2" in text
    assert "Joe</a>: <b>-5.00 USDC</b>" in text and "no data" in text and "3 more" in text
    with use_lang("pl"):
        empty = render_digest(Digest(NOW, {}, (), ()))
    assert "Twój dzień" in empty and "Brak dla Twojego budżetu" in empty and "Jeszcze żadnego" in empty
