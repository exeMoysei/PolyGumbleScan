"""Limitless Exchange (Base, USDC): sports market pages and CLOB order books.

Contract checked live on 29.12.2026 against the public, keyless API at ``https://api.limitless.exchange``:

* ``GET /market-pages/by-path?path=/sport`` gives the id of the sport page;
* ``GET /market-pages/{id}/markets?page=&limit=`` lists its markets. A ``single`` market is a two-way game
  (NBA): its YES token pays on ``metadata.outcomeLabels["0"]``, the NO token on ``["1"]``. A ``group`` with
  ``metadata.marketType == "match_winner"`` is a football 1X2 game: one YES/NO sub-market per team and one for
  the draw;
* ``GET /markets/{slug}/orderbook`` is the YES-token book. Buying NO at ``1 - p`` fills against a YES bid at
  ``p``, so the NO ask ladder is derived from the YES bids. Sizes are in 1e-6 shares.

The taker fee is not published per market (``metadata.fee`` is only ``true``), so the adapter tags markets with
an *assumed* fee rate; legs priced with it are never sent as a signal, only as a candidate.
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from polybot.data.http import HttpClient
from polybot.data.parsing import LEAGUE_SPORT, default_winner_market, raw_hash
from polybot.data.rules import parse_rules
from polybot.data.sources import Catalog, ProbeReport
from polybot.logic.enums import FreshnessSource, MarketType, Period, QuoteKind, QuoteStatus, VenueKind
from polybot.logic.models import (
    Capabilities,
    PriceLevel,
    ProviderEvent,
    ProviderMarket,
    ProviderOutcome,
    Quote,
    StartPrecision,
    Tri,
    Venue,
)
from polybot.logic.money import dec

PROVIDER = "limitless"
VENUE = Venue(PROVIDER, PROVIDER, VenueKind.PREDICTION, "Limitless")
CAPABILITIES = Capabilities(
    quote_source="order_book",
    depth=Tri.YES,
    limits=Tri.YES,
    fee_model="assumed",
    update_interval_s=15,
    market_types=(MarketType.MONEYLINE, MarketType.MATCH_RESULT),
    currencies=("USDC",),
    deep_links=Tri.YES,
    recheck=Tri.YES,
    streaming=Tri.NO,
)
SHARE_UNIT = Decimal("1000000")  # order book sizes are in 1e-6 shares
SITE = "https://limitless.exchange/markets"
ET = ZoneInfo("America/New_York")
# league as published (metadata.seriesSlug / metadata.leagueName, lower case) -> our league id
LEAGUES = {"nba": "nba", "nfl": "nfl", "nhl": "nhl", "mlb": "mlb", "epl": "epl"}
_SCHEDULED = re.compile(
    r"scheduled for \w+, (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4}) at (?P<time>\d{1,2}:\d{2} [AP]M) ET", re.IGNORECASE
)
_SLUG_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})$")
_TAGS = re.compile(r"<[^>]+>")


def plain_text(raw: Any) -> str:
    """Rule texts come as HTML paragraphs; the rule parser needs plain sentences."""
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub(" ", str(raw or "")))).strip()


def league_of(item: dict[str, Any]) -> str | None:
    md = item.get("metadata") or {}
    for key in ("seriesSlug", "leagueName"):
        value = str(md.get(key) or "").strip().lower()
        if value in LEAGUES:
            return LEAGUES[value]
    return None


def game_start(item: dict[str, Any], rules_text: str) -> tuple[datetime, StartPrecision] | None:
    md = item.get("metadata") or {}
    ts = md.get("startMatchTimestampInUTC")
    if isinstance(ts, int | float) or (isinstance(ts, str) and ts.isdigit()):
        return datetime.fromtimestamp(float(ts), tz=UTC), StartPrecision.EXACT
    m = _SCHEDULED.search(rules_text)
    if m:
        stamp = f"{m.group('date')} {m.group('time').upper()}"
        local = datetime.strptime(stamp, "%B %d, %Y %I:%M %p")  # noqa: DTZ007 - the time is in ET, set below
        return local.replace(tzinfo=ET).astimezone(UTC), StartPrecision.EXACT
    d = _SLUG_DATE.search(str(md.get("externalSlug") or item.get("hrSlug") or ""))
    if d:
        day = datetime.fromisoformat(d.group(1)).replace(tzinfo=ET)
        return day.astimezone(UTC), StartPrecision.DATE
    return None


def _fee_params(assumed_rate: Decimal) -> tuple[tuple[str, str], ...]:
    return (("assumed_rate", str(assumed_rate)),)


def parse_markets(items: list[dict[str, Any]], leagues: set[str], fee_rate: Decimal) -> Catalog:
    """Games of the requested leagues; futures, props and specials are skipped."""
    cat = Catalog(venues=[VENUE], fetched_at=datetime.now(UTC))
    for item in items:
        league = league_of(item)
        if league is None or league not in leagues or item.get("expired") or item.get("tradeType") != "clob":
            continue
        if item.get("marketType") == "single":
            _single(item, league, fee_rate, cat)
        elif item.get("marketType") == "group" and (item.get("metadata") or {}).get("marketType") == "match_winner":
            _match_winner(item, league, fee_rate, cat)
    return cat


def _event(item: dict[str, Any], league: str, start: tuple[datetime, StartPrecision]) -> ProviderEvent:
    md = item.get("metadata") or {}
    home, away = str(md.get("homeTeam") or ""), str(md.get("awayTeam") or "")
    codes = tuple(str(md[k]).upper() for k in ("homeAcronym", "awayAcronym") if md.get(k))
    slug = str(item.get("slug"))
    return ProviderEvent(
        provider=PROVIDER,
        external_id=slug,
        sport=LEAGUE_SPORT.get(league, "unknown"),
        league=league,
        title=str(item.get("title") or ""),
        participants=(home, away) if home and away else (),
        start_at=start[0],
        home=home or None,
        away=away or None,
        start_precision=start[1],
        date_tz="America/New_York" if start[1] == StartPrecision.DATE else "UTC",
        abbreviations=codes if len(codes) == 2 else (),
        url=f"{SITE}/{slug}",
    )


def _single(item: dict[str, Any], league: str, fee_rate: Decimal, cat: Catalog) -> None:
    md = item.get("metadata") or {}
    labels = md.get("outcomeLabels") or {}
    tokens = item.get("tokens") or {}
    first, second = str(labels.get("0") or ""), str(labels.get("1") or "")
    if not (first and second and tokens.get("yes") and tokens.get("no")):
        return
    rules_text = plain_text(item.get("description"))
    start = game_start(item, rules_text)
    if start is None:
        return
    event = _event(item, league, start)
    winner_type, period = default_winner_market(league)
    if winner_type != MarketType.MONEYLINE:
        return  # a two-way market on a sport with draws would not cover every result
    cat.events.append(event)
    cat.markets.append(
        ProviderMarket(
            provider=PROVIDER,
            external_id=str(item.get("slug")),
            external_event_id=event.external_id,
            market_type=MarketType.MONEYLINE,
            period=period,
            outcomes=(
                ProviderOutcome(str(tokens["yes"]), first, first),
                ProviderOutcome(str(tokens["no"]), second, second),
            ),
            rules=parse_rules(PROVIDER, rules_text, default_period=period, url=event.url),
            url=event.url,
            title=str(item.get("title") or ""),
            status="open" if item.get("status") == "FUNDED" else "suspended",
            fee_params=_fee_params(fee_rate),
        )
    )


def _match_winner(item: dict[str, Any], league: str, fee_rate: Decimal, cat: Catalog) -> None:
    subs = [m for m in item.get("markets") or [] if not m.get("expired") and (m.get("tokens") or {}).get("yes")]
    if len(subs) != 3:
        return
    rules_text = plain_text(subs[0].get("description"))
    start = game_start(item, rules_text)
    if start is None:
        return
    event = _event(item, league, start)
    cat.events.append(event)
    for sub in subs:
        title = str(sub.get("title") or "")
        subject = "draw" if title.strip().lower() in {"draw", "tie"} else title
        text = plain_text(sub.get("description"))
        tokens = sub["tokens"]
        cat.markets.append(
            ProviderMarket(
                provider=PROVIDER,
                external_id=str(sub.get("slug")),
                external_event_id=event.external_id,
                market_type=MarketType.MATCH_RESULT,
                period=Period.REGULATION,
                outcomes=(
                    ProviderOutcome(str(tokens["yes"]), "Yes", subject),
                    ProviderOutcome(str(tokens["no"]), "No", subject, negated=True),
                ),
                rules=parse_rules(PROVIDER, text, default_period=Period.REGULATION, url=event.url),
                url=event.url,
                title=f"{item.get('title')}: {title}",
                status="open" if sub.get("status") == "FUNDED" else "suspended",
                fee_params=_fee_params(fee_rate),
            )
        )


def _ladder(levels: Any) -> list[tuple[Decimal, Decimal]]:
    out = []
    for lv in levels or []:
        price, size = dec(lv.get("price")), dec(lv.get("size")) / SHARE_UNIT
        if 0 < price < 1 and size > 0:
            out.append((price, size))
    return out


def parse_orderbook(book: dict[str, Any], market: ProviderMarket, received_at: datetime | None = None) -> list[Quote]:
    """YES asks as published; NO asks derived from YES bids (``1 - p``, same size). Best price first."""
    now = received_at or datetime.now(UTC)
    yes = sorted(_ladder(book.get("asks")), key=lambda x: x[0])
    no = sorted(((1 - p, s) for p, s in _ladder(book.get("bids"))), key=lambda x: x[0])
    rh = raw_hash(book)
    quotes = []
    for outcome, ladder in zip(market.outcomes, (yes, no), strict=True):
        levels = tuple(PriceLevel(p, s) for p, s in ladder)
        quotes.append(
            Quote(
                venue_id=PROVIDER,
                provider=PROVIDER,
                market_external_id=market.external_id,
                outcome_external_id=outcome.external_id,
                kind=QuoteKind.ASK_LEVELS,
                levels=levels,
                currency="USDC",
                source_at=now,  # the REST book is current when received; it carries no timestamp
                received_at=now,
                freshness=FreshnessSource.VENUE,
                status=QuoteStatus.OPEN if market.status == "open" and levels else QuoteStatus.SUSPENDED,
                min_size=Decimal(1),
                size_step=Decimal("0.001"),
                tick_size=Decimal("0.001"),
                fee_params=market.fee_params,
                url=market.url,
                raw_hash=rh,
            )
        )
    return quotes


class LimitlessAdapter:
    id = PROVIDER
    capabilities = CAPABILITIES

    def __init__(
        self,
        leagues: list[str],
        *,
        base_url: str = "https://api.limitless.exchange",
        assumed_fee_rate: Decimal = Decimal("0.03"),
        horizon: timedelta = timedelta(days=3),
        max_pages: int = 20,
        client: HttpClient | None = None,
    ) -> None:
        self.leagues = set(leagues) & set(LEAGUES.values())
        self.http = client or HttpClient(base_url, concurrency=4)
        self.fee_rate = assumed_fee_rate
        self.horizon = horizon
        self.max_pages = max_pages

    async def _sport_items(self) -> list[dict[str, Any]]:
        page_info = await self.http.get_json("/market-pages/by-path", params={"path": "/sport"})
        page_id = page_info.get("id") if isinstance(page_info, dict) else None
        if not page_id:
            return []
        items: list[dict[str, Any]] = []
        for page in range(1, self.max_pages + 1):
            payload = await self.http.get_json(f"/market-pages/{page_id}/markets", params={"page": page, "limit": 25})
            data = payload.get("data") if isinstance(payload, dict) else None
            if not data:
                break
            items.extend(data)
            pages = (payload.get("pagination") or {}).get("totalPages")
            if not isinstance(pages, int) or page >= pages:
                break
        return items

    async def discover(self) -> Catalog:
        if not self.leagues:
            return Catalog(venues=[VENUE], fetched_at=datetime.now(UTC))
        cat = parse_markets(await self._sport_items(), self.leagues, self.fee_rate)
        now = datetime.now(UTC)
        keep = {e.external_id for e in cat.events if now - timedelta(hours=6) <= e.start_at <= now + self.horizon}
        cat.events = [e for e in cat.events if e.external_id in keep]
        cat.markets = [m for m in cat.markets if m.external_event_id in keep]
        return cat

    async def snapshot(self, markets: list[ProviderMarket]) -> list[Quote]:
        import asyncio

        async def one(m: ProviderMarket) -> list[Quote]:
            book = await self.http.get_json(f"/markets/{m.external_id}/orderbook")
            return parse_orderbook(book, m) if isinstance(book, dict) else []

        quotes: list[Quote] = []
        for chunk in (markets[i : i + 20] for i in range(0, len(markets), 20)):
            for part in await asyncio.gather(*(one(m) for m in chunk)):
                quotes.extend(part)
        return quotes

    async def probe(self) -> ProbeReport:
        started = datetime.now(UTC)
        try:
            cat = await self.discover()
            quotes = await self.snapshot(cat.markets[:20])
        except Exception as exc:
            return ProbeReport(PROVIDER, False, error=str(exc))
        with_depth = sum(1 for q in quotes if q.total_size is not None)
        return ProbeReport(
            PROVIDER,
            True,
            len(cat.events),
            len(cat.markets),
            len(quotes),
            with_depth,
            with_depth,
            (datetime.now(UTC) - started).total_seconds() * 1000,
        )

    async def aclose(self) -> None:
        await self.http.aclose()
