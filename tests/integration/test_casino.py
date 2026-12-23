"""Casino watcher end to end on the database: thresholds, own player lists, switch in /filters, de-duplication."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from polybot.data import players_repo, repo
from polybot.data.tables import Outbox
from polybot.logic.alerts import AlertType, toggle
from polybot.logic.casino_alerts import CasinoBet
from polybot.services.casino import CasinoWatcher
from polybot.settings import Settings

NOW = datetime(2026, 12, 23, 18, 0, tzinfo=UTC)
JOE = "0x" + "1" * 40
ANN = "0x" + "2" * 40


def _bet(player: str, amount: int, tx: str, currency: str = "USDC", payout: int = 0) -> CasinoBet:
    rate = Decimal(1) if currency == "USDC" else None
    stake, back = Decimal(amount), Decimal(payout)
    return CasinoBet("TEST DATA", player, "dice", stake, back, currency, NOW, tx, 1, rate)


class FakeSource:
    def __init__(self, bets: list[CasinoBet]) -> None:
        self.bets = bets
        self.since: list[datetime] = []

    async def recent_bets(self, since: datetime) -> list[CasinoBet]:
        self.since.append(since)
        return self.bets

    async def player_bets(self, player: str, since: datetime) -> list[CasinoBet]:
        return [b for b in self.bets if b.player == player]

    async def aclose(self) -> None:
        return None


async def test_casino_alerts_reach_the_right_chats_once(sessions) -> None:  # type: ignore[no-untyped-def]
    async with sessions() as s, s.begin():
        for chat in (1, 2, 3):
            await repo.ensure_subscription(s, chat, chat, Decimal(100))
        sub3 = await repo.ensure_subscription(s, 3, 3, Decimal(100))
        sub3.filters = toggle(sub3.filters, AlertType.CASINO)  # chat 3 switched casino alerts off
        assert await players_repo.follow(s, 2, ANN, Decimal(50), "Ann", 20) == "added"
        assert await players_repo.follow(s, 2, ANN, Decimal(60), None, 20) == "updated"
        assert await players_repo.follow(s, 2, JOE, Decimal(60), None, 1) == "limit"

    asked: list[str] = []

    async def price(symbol: str) -> Decimal | None:
        asked.append(symbol)
        return Decimal("0.5") if symbol == "POL" else None

    source = FakeSource(
        [
            _bet(JOE, 5000, "0xa"),  # big: everyone without a list -> chat 1
            _bet(ANN, 70, "0xb"),  # small, but chat 2 follows Ann
            _bet(JOE, 3000, "0xc", "POL"),  # 1500 USD -> chat 1
            _bet(JOE, 10**9, "0xd", "BETS"),  # unknown price: no alert
        ]
    )
    st = Settings(odds_api_key=None, casino_min_bet_usd=Decimal(1000))  # type: ignore[call-arg]
    w = CasinoWatcher(st, sessions, source, price)
    assert await w.check(NOW) == 3
    assert await w.check(NOW + timedelta(minutes=1)) == 0  # the same bets never alert twice
    assert source.since == [NOW - timedelta(minutes=10), NOW - timedelta(minutes=2)]
    assert sorted(asked) == ["BETS", "POL"]  # prices are cached
    async with sessions() as s:
        rows = (await s.execute(select(Outbox.chat_id, Outbox.kind, Outbox.text).order_by(Outbox.id))).all()
    assert [(r.chat_id, r.kind) for r in rows] == [(1, "casino"), (1, "casino"), (2, "casino")]
    assert "Ann" in rows[2].text and "≈ 1 500.00 USD" in rows[1].text

    async with sessions() as s, s.begin():
        assert await players_repo.unfollow(s, 2, ANN) and not await players_repo.unfollow(s, 2, ANN)


async def test_watcher_without_rpc_url_is_off(sessions) -> None:  # type: ignore[no-untyped-def]
    w = CasinoWatcher(Settings(odds_api_key=None, casino_rpc_url=None), sessions)  # type: ignore[call-arg]
    assert await w.check(NOW) == 0
    await w.run()  # returns at once instead of looping
