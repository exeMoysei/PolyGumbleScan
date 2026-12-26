"""Casino alert rules and alert text (US10 #10) on TEST DATA bets (no network)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from polybot.bot.alerts import render_casino
from polybot.logic.casino_alerts import (
    CasinoBet,
    CasinoRule,
    PlayerFollow,
    alerts_for,
    audience,
    bet_key,
    is_big_bet,
    is_watched,
)

D = Decimal
ONE = D(1)
T0 = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
WHALE = "0x" + "A" * 40
SMALL_FISH = "0x" + "b" * 40


def bet(
    amount: str,
    payout: str = "0",
    player: str = WHALE,
    tx: str | None = "0xtx1",
    minutes: int = 0,
    rate: Decimal | None = ONE,
) -> CasinoBet:
    return CasinoBet(
        casino="TEST DATA casino",
        player=player,
        game="dice",
        amount=D(amount),
        payout=D(payout),
        currency="USDC",
        at=T0 + timedelta(minutes=minutes),
        tx_hash=tx,
        usd_rate=rate,
    )


RULE = CasinoRule(min_bet=D(10000), min_win=D(25000))


def test_big_stake_or_big_win_triggers() -> None:
    assert is_big_bet(bet("10000"), RULE)  # exactly the threshold counts
    assert not is_big_bet(bet("9999.99"), RULE)
    assert is_big_bet(bet("500", "25000"), RULE)  # small stake, big win
    assert not is_big_bet(bet("500", "24999"), RULE)


def test_watch_list() -> None:
    watched = CasinoRule(min_bet=D(10000), watched_players=frozenset({WHALE.lower()}))
    assert is_watched(WHALE, watched)  # address case does not matter
    assert not is_watched(SMALL_FISH, watched)
    assert not is_big_bet(bet("50000", player=SMALL_FISH), watched)
    assert is_watched(SMALL_FISH, RULE)  # empty list = everybody


def test_alerts_sorted_and_deduplicated() -> None:
    bets = [
        bet("12000", tx="0xA1"),
        bet("100", tx="0xA2"),  # too small
        bet("1000", "40000", tx="0xA3"),  # big win
        bet("12000", tx="0xa1"),  # same tx again (other case)
        bet("15000", tx=None, minutes=5),
        bet("15000", tx=None, minutes=5),  # same bet without a tx hash
    ]
    picked = alerts_for(bets, RULE)
    assert [b.tx_hash for b in picked] == ["0xA3", None, "0xA1"]
    assert len({bet_key(b) for b in picked}) == 3


def test_render_casino_texts() -> None:
    win = render_casino(bet("1000", "40000", tx="0xabcdef1234567890"))
    assert "BIG WIN" in win and "40 000.00 USDC" in win and "x40.00" in win and "/tx/0xabcdef1234567890" in win
    loss = render_casino(bet("12000"), label="Big Joe")
    assert "BIG BET" in loss and "Big Joe" in loss and "lost the stake" in loss
    assert "0xAAAA…AAAA" in render_casino(bet("12000"))
    nick = render_casino(bet("12000", player="<lucky>"))
    assert "&lt;lucky&gt;" in nick  # nicknames are escaped for Telegram HTML


def test_value_is_compared_in_usd_and_unknown_prices_never_alert() -> None:
    assert not is_big_bet(bet("20000", rate=D("0.1")), RULE)  # 20 000 tokens worth 2 000 USD
    assert is_big_bet(bet("200000", rate=D("0.1")), RULE)
    assert not is_big_bet(bet("1000000000", rate=None), RULE)
    assert "(≈ 2 000.00 USD)" in render_casino(bet("20000", rate=D("0.1")))
    # a payout below the stake is a loss, not a big win
    assert not is_big_bet(bet("9000", "8000"), CasinoRule(min_bet=D(10000), min_win=D(5000)))


def test_several_bets_in_one_transaction_are_different_bets() -> None:
    a, b = replace(bet("12000"), log_index=1), replace(bet("12000"), log_index=2)
    assert len(alerts_for([a, b, a], RULE)) == 2


def test_audience_own_list_replaces_the_general_rule() -> None:
    follows = [PlayerFollow(2, WHALE.lower(), D(50), "Joe"), PlayerFollow(3, SMALL_FISH, D(50))]
    assert audience(bet("20000"), RULE, [1, 2, 3], follows) == {1: None, 2: "Joe"}  # chat 3 follows someone else
    assert audience(bet("60"), RULE, [1, 2, 3], follows) == {2: "Joe"}  # small, but above Joe's minimum
    assert audience(bet("40"), RULE, [1, 2, 3], follows) == {}
    assert audience(bet("60", rate=None), RULE, [2], follows) == {}
