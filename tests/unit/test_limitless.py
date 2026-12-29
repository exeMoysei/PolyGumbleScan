"""Limitless adapter, assumed fee, venue risk profile and the OpenAPI Hub cross-check (TEST DATA fixtures)."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx

from polybot.data.http import HttpClient
from polybot.data.limitless import LimitlessAdapter, game_start, parse_markets, parse_orderbook, plain_text
from polybot.data.openapihub import OpenApiHubClient, parse_arbs
from polybot.logic.enums import MarketType, Period, QuoteStatus, SettlementPolicy, Verdict
from polybot.logic.fees import AssumedFee
from polybot.logic.models import StartPrecision, Venue
from polybot.logic.scanner import ScanConfig, fee_model_for
from polybot.logic.solver import solve
from polybot.logic.venue_risk import VenueRisk, brand_of, merge_profiles, venue_flags
from polybot.logic.verdict import Thresholds, assess
from tests.factories import POLY, nba_space, prediction_leg, rules, sportsbook_leg

FIX = Path(__file__).parent.parent / "fixtures"
D = Decimal
RATE = D("0.03")
LIMITLESS = Venue("limitless", "limitless", POLY.kind, "Limitless")


def load(name: str):  # type: ignore[no-untyped-def]
    return json.loads((FIX / name).read_text())


def catalog(leagues: set[str] | None = None):  # type: ignore[no-untyped-def]
    return parse_markets(load("limitless_sport_markets.json")["data"], leagues or {"nba", "epl"}, RATE)


def test_games_are_parsed_and_futures_skipped() -> None:
    cat = catalog()
    assert [e.league for e in cat.events] == ["nba", "epl"]  # the season-winner group is not a game
    nba, epl = cat.events
    assert (nba.home, nba.away, nba.abbreviations) == ("Warriors", "Suns", ("GSW", "PHX"))
    assert nba.start_at == datetime(2026, 1, 16, 3, 0, tzinfo=UTC)  # "10:00 PM ET" on 15 January
    assert nba.start_precision == StartPrecision.EXACT
    assert epl.start_at == datetime(2026, 1, 17, 15, 0, tzinfo=UTC)
    assert [e.league for e in catalog({"nba"}).events] == ["nba"]


def test_two_way_game_outcomes_and_rules() -> None:
    m = catalog().markets[0]
    assert m.market_type == MarketType.MONEYLINE and m.period == Period.FULL_GAME
    assert [(o.external_id, o.subject, o.negated) for o in m.outcomes] == [
        ("ll-gsw-0115", "Warriors", False),
        ("ll-phx-0115", "Suns", False),
    ]
    assert m.rules.includes_overtime is True
    assert m.rules.on_draw == SettlementPolicy.HALF
    assert m.rules.on_postpone == SettlementPolicy.HALF
    assert "&quot;" not in m.rules.text and "<p>" not in m.rules.text
    assert m.fee_param("assumed_rate") == "0.03"


def test_match_winner_group_is_three_binary_markets() -> None:
    markets = catalog().markets[1:]
    assert [m.outcomes[0].subject for m in markets] == ["Arsenal", "Chelsea", "draw"]
    assert all(m.market_type == MarketType.MATCH_RESULT and m.period == Period.REGULATION for m in markets)
    assert all(m.outcomes[1].negated for m in markets)
    assert markets[0].rules.on_cancel == SettlementPolicy.NO_WINS
    # the draw market resolves YES when the match is cancelled: not representable, so it stays unknown
    assert markets[2].rules.on_cancel == SettlementPolicy.UNKNOWN


def test_orderbook_sizes_and_derived_no_side() -> None:
    m = catalog().markets[0]
    yes, no = parse_orderbook(load("limitless_orderbooks.json")["books"][m.external_id], m)
    assert [(lv.price, lv.size) for lv in yes.levels] == [(D("0.46"), D(150)), (D("0.999"), D(100))]
    # NO asks come from YES bids: 1 - 0.52 = 0.48 for 200 shares, then 1 - 0.001
    assert [(lv.price, lv.size) for lv in no.levels] == [(D("0.48"), D(200)), (D("0.999"), D(100))]
    assert yes.status == QuoteStatus.OPEN and yes.currency == "USDC" and no.outcome_external_id == "ll-phx-0115"


def test_unfunded_market_is_suspended_and_empty_book_closed() -> None:
    item = dict(load("limitless_sport_markets.json")["data"][0], status="RESOLVED")
    m = parse_markets([item], {"nba"}, RATE).markets[0]
    assert m.status == "suspended"
    quotes = parse_orderbook({"asks": [], "bids": []}, m)
    assert all(q.status == QuoteStatus.SUSPENDED and not q.levels for q in quotes)


def test_start_falls_back_to_the_slug_date() -> None:
    start = game_start({"metadata": {"externalSlug": "nba-bkn-sac-2026-12-31"}}, "no schedule in the text")
    assert start is not None and start[1] == StartPrecision.DATE
    assert start[0] == datetime(2026, 12, 31, 5, 0, tzinfo=UTC)  # midnight in New York
    assert game_start({"metadata": {}}, "") is None
    assert plain_text("<p>A &amp; B</p><p><br></p><p>C</p>") == "A & B C"


async def test_adapter_pages_through_the_sport_page() -> None:
    data = load("limitless_sport_markets.json")["data"]
    soon = int(datetime.now(UTC).timestamp()) + 86_400
    data[1]["metadata"]["startMatchTimestampInUTC"] = soon  # the EPL game is tomorrow, the NBA game is past
    books = load("limitless_orderbooks.json")["books"]

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/market-pages/by-path":
            return httpx.Response(200, json={"id": "page-1"})
        if path == "/market-pages/page-1/markets":
            page = int(request.url.params["page"])
            body = {"data": data[page - 1 : page], "pagination": {"page": page, "totalPages": len(data)}}
            return httpx.Response(200, json=body)
        slug = path.split("/")[2]
        return httpx.Response(200, json=books.get(slug, {"asks": [], "bids": []}))

    client = HttpClient("https://x.test", transport=httpx.MockTransport(handler), backoff=0.001)
    adapter = LimitlessAdapter(["nba", "epl", "xyz"], client=client)
    assert adapter.leagues == {"nba", "epl"}
    cat = await adapter.discover()
    assert [e.league for e in cat.events] == ["epl"] and len(cat.markets) == 3
    quotes = await adapter.snapshot(catalog().markets)
    assert len(quotes) == 8 and sum(1 for q in quotes if q.levels) == 8
    await adapter.aclose()


def test_assumed_fee_and_flag_keep_the_plan_a_candidate() -> None:
    fee = AssumedFee(RATE)
    assert fee.entry_fee([(D("0.48"), D("100"))], D(0)) == D("1.44")
    m = catalog().markets[0]
    q = parse_orderbook(load("limitless_orderbooks.json")["books"][m.external_id], m)[1]
    assert isinstance(fee_model_for(q, m, ScanConfig()), AssumedFee)

    space = nba_space()
    good = rules("x", cancel=SettlementPolicy.HALF, postpone=SettlementPolicy.HALF)
    legs = [
        prediction_leg(POLY, space.team_win("nba:lal"), [("0.40", "500")], rule_set=good),
        prediction_leg(LIMITLESS, space.team_win("nba:bos"), [("0.50", "500")], fee=fee, rule_set=good),
    ]
    a = assess(solve(legs, space.all, D(100)), legs, Thresholds())
    assert a.verdict == Verdict.CANDIDATE and "fee_assumed" in a.reasons


def test_venue_risk_profile_flags_and_overrides() -> None:
    assert brand_of("oddsapi:pinnacle:eu") == "pinnacle" and brand_of("kalshi") == "kalshi"
    profiles = merge_profiles({"pinnacle": [], "TestBook": ["cuts_limits", "not-a-risk"]})
    assert profiles["pinnacle"] == frozenset()
    assert profiles["testbook"] == frozenset({VenueRisk.CUTS_LIMITS})
    assert venue_flags(["oddsapi:testbook:eu", "polymarket"], profiles) == ["venue_cuts_limits:oddsapi:testbook:eu"]
    assert venue_flags(["oddsapi:pinnacle:eu"], merge_profiles(None)) == ["venue_fast_line:oddsapi:pinnacle:eu"]

    space = nba_space()
    good = rules("polymarket", cancel=SettlementPolicy.HALF, postpone=SettlementPolicy.HALF)
    legs = [
        prediction_leg(POLY, space.team_win("nba:lal"), [("0.40", "1000")], rule_set=good),
        sportsbook_leg(space.team_win("nba:bos"), "2.10"),
    ]
    result = solve(legs, space.all, D(100))
    flagged = assess(result, legs, Thresholds(), profiles)
    assert flagged.verdict == Verdict.CANDIDATE and "venue_cuts_limits:oddsapi:testbook:eu" in flagged.reasons
    assert not any(r.startswith("venue_") for r in assess(result, legs, Thresholds(), {}).reasons)


async def test_openapihub_feed_envelope() -> None:
    disabled = {
        "status": "disabled",
        "stale": True,
        "generated_at": "2026-12-29T23:37:16.677663+00:00",
        "counts": {"verified": 0, "found": 0, "review": 0, "total": 0},
        "opportunities": [],
    }
    feed = parse_arbs(disabled)
    assert feed.status == "disabled" and feed.stale is True and not feed.available
    assert feed.counts["total"] == 0 and feed.generated_at == datetime(2026, 12, 29, 23, 37, 16, 677663, tzinfo=UTC)
    assert parse_arbs(None).status == "unknown"

    live = dict(disabled, status="ok", stale=False, opportunities=[{"roi": "1.2"}, "junk"])
    client = HttpClient("https://x.test", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=live)))
    hub = OpenApiHubClient(client=client)
    got = await hub.prediction_arbs()
    assert got.available and got.opportunities == ({"roi": "1.2"},)
    await hub.aclose()
