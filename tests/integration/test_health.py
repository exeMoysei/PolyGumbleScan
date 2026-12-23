"""Monitoring end to end on the database: reports of the jobs, messages to admins, /health."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from aiogram import Bot
from sqlalchemy import select

from polybot.bot.handlers import BotContext
from polybot.data import health_repo, repo
from polybot.data.fixtures import fixture_adapters
from polybot.data.tables import Outbox
from polybot.logic.health import Event
from polybot.services.health import DELIVERY, SCAN, MonitorService, catalog_job, quotes_job, record_run
from polybot.services.ingest import IngestService
from polybot.services.scan import ScanService
from polybot.settings import Settings
from tests.integration.conftest import quote_store
from tests.integration.test_language import RecordingSession, _dispatcher, _release, text_update

T0 = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
FIX = Path(__file__).resolve().parents[1] / "fixtures"


def _settings(**kw) -> Settings:  # type: ignore[no-untyped-def]
    base = dict(
        odds_api_key=None, casino_rpc_url=None, wallets_enabled=False, yes_sum_enabled=False, kalshi_enabled=False,
        admin_ids=[7], tech_chat_id=None,
    )  # fmt: skip
    return Settings(**(base | kw))  # type: ignore[arg-type]


async def _messages(sessions) -> list[tuple[int, str]]:  # type: ignore[no-untyped-def]
    async with sessions() as s:
        q = select(Outbox.chat_id, Outbox.text).where(Outbox.kind == "tech").order_by(Outbox.id)
        return [(r.chat_id, r.text) for r in (await s.execute(q)).all()]


async def test_outage_and_recovery_messages(sessions) -> None:  # type: ignore[no-untyped-def]
    mon = MonitorService(_settings(), sessions, started=T0)
    healthy = (SCAN, catalog_job("polymarket"))
    quotes = quotes_job("polymarket")

    async def minute(n: int, error: Exception | None) -> list[tuple[str, Event]]:
        now = T0 + timedelta(minutes=n)
        for name in healthy:
            await record_run(sessions, name, 30, None, now)
        await record_run(sessions, quotes, 15, error, now)
        # delivered messages: this test has no notifier
        async with sessions() as s, s.begin():
            for row in (await s.execute(select(Outbox))).scalars():
                row.status = "sent"
        return await mon.tick(now)

    assert await minute(0, None) == []
    down = RuntimeError("503 token=abcdef <b>")
    assert [await minute(n, down) for n in (1, 2)] == [[], []]
    assert await minute(3, down) == [(quotes, Event.DOWN)]
    assert await minute(4, down) == []
    # a restarted monitor remembers that the admins already know
    mon = MonitorService(_settings(), sessions, started=T0 + timedelta(minutes=5))
    assert await minute(6, down) == []
    assert await minute(7, None) == [(quotes, Event.RECOVERED)]
    msgs = await _messages(sessions)
    assert [c for c, _ in msgs] == [7, 7]
    assert "🔴" in msgs[0][1] and "errors in a row: 3" in msgs[0][1] and "&lt;b&gt;" in msgs[0][1]
    assert "abcdef" not in msgs[0][1]  # secrets are masked before they are stored
    assert "works again" in msgs[1][1]


async def test_dead_process_and_waiting_messages(sessions) -> None:  # type: ignore[no-untyped-def]
    mon = MonitorService(_settings(tech_chat_id=-100), sessions, started=T0)
    async with sessions() as s, s.begin():
        await repo.enqueue_text(s, [1], "stuck", "k", T0)
    events: dict[str, Event] = {}
    for n in range(0, 40, 1):
        events |= dict(await mon.tick(T0 + timedelta(minutes=n)))
    # nobody ever reported: the ingest and scan processes are not running
    assert events[SCAN] is Event.DOWN and events[quotes_job("polymarket")] is Event.DOWN
    assert events[DELIVERY] is Event.DOWN
    msgs = await _messages(sessions)
    assert any(c == -100 and "is the process running?" in t for c, t in msgs)
    async with sessions() as s, s.begin():
        await repo.set_flag(s, repo.PUBLISHING_PAUSED, "1", None)
    later = await mon.tick(T0 + timedelta(minutes=41))
    assert (DELIVERY, Event.RECOVERED) in later  # /pause holds messages back on purpose


async def test_real_jobs_report(sessions, redis) -> None:  # type: ignore[no-untyped-def]
    st = _settings(kalshi_enabled=True)
    now = datetime(2026, 1, 15, 23, 0, tzinfo=UTC)
    adapters = fixture_adapters(FIX, ["nba"], now=now)
    store = quote_store(redis)
    ingest = IngestService(st, adapters, sessions, store)
    await ingest.discover_once(now)
    poly = next(a for a in adapters if a.id == "polymarket")
    await ingest.quotes_once(poly)

    async def broken(markets):  # type: ignore[no-untyped-def]
        raise RuntimeError("feed down")

    ingest.approved = {(m.provider, m.external_id) for m in ingest.catalogs["polymarket"].markets}
    poly.snapshot = broken  # type: ignore[method-assign]
    assert await ingest.quotes_once(poly) == 0  # reported, not raised
    scan = ScanService(st, sessions, store)
    original = scan.scan

    async def once(*a, **k):  # type: ignore[no-untyped-def]
        scan.stop()
        return await original(*a, **k)

    scan.scan = once  # type: ignore[method-assign]
    await scan.run()
    async with sessions() as s:
        known = await health_repo.load(s)
    assert known[catalog_job("kalshi")].last_ok_at is not None and known[SCAN].failures == 0
    assert known[quotes_job("polymarket")].failures == 1
    assert "feed down" in (known[quotes_job("polymarket")].last_error or "")


async def test_health_command_is_for_admins(sessions) -> None:  # type: ignore[no-untyped-def]
    async with sessions() as s, s.begin():
        await repo.ensure_subscription(s, 7, 7, Decimal(100))
    await record_run(sessions, SCAN, 30)
    session = RecordingSession()
    bot = Bot("123456:" + "A" * 35, session=session)
    dp = _dispatcher(BotContext(_settings(), sessions))
    try:
        await dp.feed_update(bot, text_update(8, "/health", "en"))
        assert session.texts() == []
        await dp.feed_update(bot, text_update(7, "/health", "en"))
        assert "🟢 scanner" in session.texts()[0] and "⚪ polymarket: quotes" in session.texts()[0]
    finally:
        _release(dp)
