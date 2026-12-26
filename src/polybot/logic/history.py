"""Alert history and daily summary (US42 #56, US43 #57): pure data and CSV, no database and no Telegram."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from html import unescape

from polybot.logic.alerts import OUTBOX_KINDS, AlertType

MAX_DAYS = 90
DEFAULT_DAYS = 30


@dataclass(frozen=True, slots=True)
class AlertRecord:
    """One alert delivered to a chat. Money fields are known only for arbitrage cards."""

    sent_at: datetime
    alert: AlertType
    title: str
    details: str = ""  # the text of the message, without HTML
    verdict: str = ""
    route: str = ""
    status: str = ""  # what happened to the opportunity: active | closed | …
    currency: str = ""
    cost: Decimal | None = None
    min_profit: Decimal | None = None
    roi: Decimal | None = None


@dataclass(frozen=True, slots=True)
class BestOpportunity:
    title: str
    min_profit: Decimal
    roi: Decimal
    currency: str
    active: bool


@dataclass(frozen=True, slots=True)
class WalletResult:
    wallet: str
    label: str | None
    change: Decimal | None  # PnL over the last day in USDC; None = the API did not say


@dataclass(frozen=True, slots=True)
class Digest:
    at: datetime
    counts: dict[AlertType, int]
    best: tuple[BestOpportunity, ...]
    wallets: tuple[WalletResult, ...]
    more_wallets: int = 0  # followed wallets left out of the message


def plain_text(html: str) -> str:
    """Telegram HTML -> plain text."""
    return unescape(re.sub(r"<[^>]+>", "", html)).strip()


def alert_type(kind: str) -> AlertType:
    return OUTBOX_KINDS[kind]


def count_by_type(records: Iterable[AlertRecord]) -> dict[AlertType, int]:
    out: dict[AlertType, int] = {}
    for r in records:
        out[r.alert] = out.get(r.alert, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def parse_days(raw: str | None) -> int | None:
    """Days from "/history 7"; None when the value is not acceptable."""
    if not (raw or "").strip():
        return DEFAULT_DAYS
    try:
        days = int((raw or "").strip())
    except ValueError:
        return None
    return days if 1 <= days <= MAX_DAYS else None


CSV_COLUMNS = (
    "sent_at_utc",
    "type",
    "title",
    "verdict",
    "route",
    "status",
    "currency",
    "cost",
    "min_profit",
    "roi_percent",
    "details",
)


def _cell(text: str) -> str:
    """Titles come from outside: a leading = + - @ would run as a formula in a spreadsheet."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(records: Iterable[AlertRecord], delimiter: str = ",") -> bytes:
    """CSV with a header, in UTF-8 with a BOM so that Excel shows every character."""
    out = io.StringIO()
    w = csv.writer(out, delimiter=delimiter, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for r in records:
        w.writerow(
            [
                r.sent_at.strftime("%Y-%m-%d %H:%M:%S"),
                r.alert.value,
                _cell(r.title),
                r.verdict,
                r.route,
                r.status,
                r.currency,
                "" if r.cost is None else f"{r.cost:.2f}",
                "" if r.min_profit is None else f"{r.min_profit:.2f}",
                "" if r.roi is None else f"{r.roi * 100:.2f}",
                _cell(r.details),
            ]
        )
    return out.getvalue().encode("utf-8-sig")
