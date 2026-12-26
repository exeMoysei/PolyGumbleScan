"""History, CSV and the daily summary on the database, through the dispatcher."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aiogram import Bot
from aiogram.methods import SendDocument
from sqlalchemy import select

from polybot.bot.handlers import BotContext
from polybot.data import history_repo, repo, wallets_repo
from polybot.data.tables import Opportunity, Outbox, Subscription
from polybot.logic.alerts import AlertType
from polybot.services.digest import DigestService
from polybot.settings import Settings
from tests.integration.test_language import RecordingSession, _dispatcher, _release, text_update

NOW = datetime.now(UTC).replace(hour=20, minute=0, second=0, microsecond=0)
WALLET = "0x" + "1" * 40


def _settings(**kw) -> Settings:  # type: ignore[no-untyped-def]
    return Settings(odds_api_key=None, **kw)  # type: ignore[call-arg]


def _opp(fp: str, profit: str, status: str, rev: int = 1, verdict: str = "signal", budget: int = 100) -> Opportunity:
    payload = {
        "event": {"title": f"TEST DATA {fp}", "league": "nba"}, "verdict": verdict,
        "route": "prediction_prediction", "roi": "0.02", "min_profit": profit,
    }  # fmt: skip
    return Opportunity(
        fingerprint=fp, revision=rev, calc_version="t", canonical_market_key="k", canonical_event_id="e",
        route="prediction_prediction", verdict=verdict, status=status, budget=Decimal(budget), budget_currency="USD",
        total_cost=Decimal(98), min_profit=Decimal(profit), roi=Decimal("0.02"), signature="s", payload=payload,
        snapshot_at=NOW, expires_at=NOW + timedelta(minutes=5), created_at=NOW - timedelta(hours=1),
    )  # fmt: skip


async def _seed(sessions) -> None:  # type: ignore[no-untyped-def]
    async with sessions() as s, s.begin():
        await repo.ensure_subscription(s, 1, 1, Decimal(100))
        await repo.ensure_subscription(s, 2, 2, Decimal(100))
        opps = [
            _opp("a", "9.5", "closed"),  # string order would put 9.5 above 12
            _opp("a", "12", "closed", rev=2),
            _opp("b", "3", "active"),
            _opp("c", "50", "closed", budget=500),  # another budget
        ]
        s.add_all(opps)
        await s.flush()
        sent = NOW - timedelta(minutes=30)
        rows = [
            (opps[1].id, "signal", None, "sent", sent),
            (None, "whale", "🐋 <b>NEW</b>\nWallet", "sent", sent + timedelta(minutes=1)),
            (None, "tech", "not an alert", "sent", sent),
            (None, "whale", "never delivered", "expired", None),
            (None, "whale", "too old", "sent", NOW - timedelta(days=40)),
        ]
        for i, (opp_id, kind, text, status, at) in enumerate(rows):
            s.add(
                Outbox(
                    opportunity_id=opp_id,
                    chat_id=1,
                    kind=kind,
                    text=text,
                    status=status,
                    sent_at=at,
                    dedup_key=str(i),
                    expires_at=NOW,
                )
            )


async def test_history_lists_only_delivered_alerts_of_this_chat(sessions) -> None:  # type: ignore[no-untyped-def]
    await _seed(sessions)
    async with sessions() as s:
        rows = await history_repo.sent_alerts(s, 1, NOW - timedelta(days=30))
        assert [(r.alert, r.title) for r in rows] == [
            (AlertType.WHALES, "🐋 NEW · Wallet"),
            (AlertType.ARBITRAGE, "TEST DATA a"),
        ]
        assert rows[1].min_profit == 12 and rows[1].status == "closed"
        assert await history_repo.sent_alerts(s, 2, NOW - timedelta(days=30)) == []


async def test_history_and_digest_commands(sessions) -> None:  # type: ignore[no-untyped-def]
    await _seed(sessions)
    session = RecordingSession()
    bot = Bot("123456:" + "A" * 35, session=session)
    dp = _dispatcher(BotContext(_settings(), sessions))
    try:
        await dp.feed_update(bot, text_update(1, "/history 2", "en"))
        assert "alerts: 2" in session.texts()[-1] and "+12.00 USD" in session.texts()[-1]
        await dp.feed_update(bot, text_update(1, "/history 2 csv", "en"))
        doc = next(m for m in session.calls if isinstance(m, SendDocument))
        assert doc.document.filename.endswith(".csv") and doc.document.data.count(b"TEST DATA a") == 1
        await dp.feed_update(bot, text_update(1, "/history nonsense", "en"))
        assert session.texts()[-1].startswith("Usage: /history")
        await dp.feed_update(bot, text_update(2, "/history", "en"))
        assert session.texts()[-1] == "No alerts in the last 30 days."
        await dp.feed_update(bot, text_update(1, "/digest on", "en"))
        await dp.feed_update(bot, text_update(1, "/digest", "en"))
        assert "Your day" in session.texts()[-1] and "/digest on" not in session.texts()[-1]
    finally:
        _release(dp)
    async with sessions() as s:
        sub = await s.get(Subscription, 1)
    assert sub is not None and sub.filters["digest"] is True and sub.filters["verdicts"]  # other filters stay


class FakePnl:
    async def day_pnl(self, wallet: str) -> Decimal | None:
        if wallet != WALLET:
            raise RuntimeError("API down")
        return Decimal("41.5")

    async def aclose(self) -> None:
        return None


async def _digest_texts(sessions) -> list[tuple[int, str]]:  # type: ignore[no-untyped-def]
    async with sessions() as s:
        q = select(Outbox.chat_id, Outbox.text).where(Outbox.kind == "digest").order_by(Outbox.id)
        return [(r.chat_id, r.text) for r in (await s.execute(q)).all()]


async def test_daily_summary_once_a_day_only_for_those_who_asked(sessions) -> None:  # type: ignore[no-untyped-def]
    await _seed(sessions)
    async with sessions() as s, s.begin():
        sub = await s.get(Subscription, 1)
        assert sub is not None
        sub.filters = {**sub.filters, "digest": True}
        await wallets_repo.follow(s, 1, WALLET, Decimal(100), "Joe", 20)
        await wallets_repo.follow(s, 1, "0x" + "9" * 40, Decimal(100), "Ann", 20)
    svc = DigestService(_settings(digest_hour_utc=19), sessions, FakePnl())
    assert await svc.tick(NOW.replace(hour=18)) == 0  # too early
    assert await svc.tick(NOW) == 1
    assert await svc.tick(NOW + timedelta(minutes=1)) == 0
    assert await DigestService(_settings(), sessions, FakePnl()).tick(NOW) == 0  # after a restart
    ((chat, text),) = await _digest_texts(sessions)
    assert chat == 1 and "+41.50 USDC" in text and "Ann</a>: no data" in text
    assert text.index("TEST DATA a: <b>+12.00") < text.index("TEST DATA b: <b>+3.00") and "TEST DATA c" not in text


async def test_free_plan_summary_hides_active_signals(sessions) -> None:  # type: ignore[no-untyped-def]
    await _seed(sessions)
    async with sessions() as s, s.begin():
        sub = await s.get(Subscription, 1)
        assert sub is not None
        sub.filters = {**sub.filters, "digest": True}
    await DigestService(_settings(premium_enabled=True), sessions, FakePnl()).tick(NOW)
    ((_, text),) = await _digest_texts(sessions)
    assert "TEST DATA a" in text and "TEST DATA b" not in text
