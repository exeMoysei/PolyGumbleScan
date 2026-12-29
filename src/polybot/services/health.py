"""Reports from the jobs and messages to the admins (US46 #60)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polybot import metrics
from polybot.data import health_repo, repo
from polybot.logging import mask
from polybot.logic.health import Event, Health, fmt_age, problem, step
from polybot.settings import Settings

log = logging.getLogger(__name__)

SCAN = "scanner"
DELIVERY = "message delivery"
WALLETS = "polymarket: wallets"
YES_SUM = "polymarket: YES sum"
CASINO = "casino: Polygon"
MONITOR_INTERVAL_S = 60
MAX_DELIVERY_DELAY = timedelta(minutes=5)


def catalog_job(provider: str) -> str:
    return f"{provider}: catalogue"


def quotes_job(provider: str) -> str:
    return f"{provider}: quotes"


async def record_run(
    sessions: async_sessionmaker[AsyncSession],
    name: str,
    interval_s: int,
    error: BaseException | None = None,
    now: datetime | None = None,
) -> None:
    """Record one run of a job. Never raises: a broken report must not stop the job itself."""
    text = None if error is None else mask(f"{type(error).__name__}: {error}")
    try:
        async with sessions() as s, s.begin():
            await health_repo.beat(s, name, interval_s, now or datetime.now(UTC), text)
    except Exception:
        log.warning("health report failed", extra={"job": name}, exc_info=True)


def expected_jobs(settings: Settings) -> dict[str, int]:
    """Jobs that must report with the current settings -> interval. A switched-off source is not an outage."""
    jobs = {SCAN: 30, DELIVERY: MONITOR_INTERVAL_S}
    providers = []
    if settings.polymarket_enabled:
        providers.append("polymarket")
    if settings.kalshi_enabled:
        providers.append("kalshi")
    if settings.limitless_enabled:
        providers.append("limitless")
    for p in providers:
        jobs[catalog_job(p)] = settings.discovery_interval_s
        jobs[quotes_job(p)] = settings.quote_interval_s.get(p, 30)
    if settings.odds_api_enabled and settings.odds_api_key is not None:
        jobs[catalog_job("oddsapi")] = settings.discovery_interval_s
    if settings.wallets_enabled:
        jobs[WALLETS] = settings.wallets_interval_s
    if settings.yes_sum_enabled:
        jobs[YES_SUM] = settings.yes_sum_interval_s
    if settings.casino_rpc_url is not None:
        jobs[CASINO] = settings.casino_interval_s
    return jobs


def _last_ok(h: Health, now: datetime) -> str:
    return f"last success {fmt_age(now - h.last_ok_at)} ago" if h.last_ok_at else "no success yet"


def _why(h: Health, now: datetime) -> str:
    if h.failures and h.last_error:
        return f"{_last_ok(h, now)}, errors in a row: {h.failures}\n   <code>{escape(h.last_error[:200])}</code>"
    return f"{_last_ok(h, now)}, no reports — is the process running?"


def render_events(events: list[tuple[Health, Event]], now: datetime) -> str:
    lines = ["🩺 <b>Monitoring</b>"]
    for h, event in events:
        name = escape(h.name)
        if event is Event.RECOVERED:
            lines.append(f"✅ <b>{name}</b> works again")
        else:
            head = "🔴" if event is Event.DOWN else "⏰ still down:"
            lines.append(f"{head} <b>{name}</b> — {_why(h, now)}")
    lines.append("All jobs: /health")
    return "\n".join(lines)


def render_status(jobs: list[Health], now: datetime, watching_since: datetime) -> str:
    lines = [f"🩺 <b>Health</b> · {now:%d.%m %H:%M} UTC"]
    for h in jobs:
        bad = h.down_since is not None or problem(h, now, watching_since) is not None
        if bad:
            lines.append(f"🔴 <b>{escape(h.name)}</b> — {_why(h, now)}")
        elif h.failures:
            lines.append(f"🟡 {escape(h.name)} — {_why(h, now)}")
        elif h.last_ok_at is None:
            lines.append(f"⚪ {escape(h.name)} — waiting for the first report")
        else:
            lines.append(f"🟢 {escape(h.name)} — {_last_ok(h, now)}")
    return "\n".join(lines)


class MonitorService:
    """Runs next to the bot and watches the jobs of every process through the database."""

    def __init__(
        self, settings: Settings, sessions: async_sessionmaker[AsyncSession], started: datetime | None = None
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.started = started or datetime.now(UTC)
        self._stop = asyncio.Event()

    def _admins(self) -> list[int]:
        return [self.settings.tech_chat_id] if self.settings.tech_chat_id else list(self.settings.admin_ids)

    async def _check_delivery(self, now: datetime) -> None:
        async with self.sessions() as s:
            paused = await repo.get_flag(s, repo.PUBLISHING_PAUSED) == "1"
            delay = await health_repo.delivery_delay(s, now)
        late = not paused and delay > MAX_DELIVERY_DELAY  # /pause keeps messages waiting on purpose
        error = TimeoutError(f"messages wait for {fmt_age(delay)}") if late else None
        await record_run(self.sessions, DELIVERY, MONITOR_INTERVAL_S, error, now)

    async def tick(self, now: datetime | None = None) -> list[tuple[str, Event]]:
        now = now or datetime.now(UTC)
        await self._check_delivery(now)
        events: list[tuple[Health, Event]] = []
        async with self.sessions() as s, s.begin():
            known = await health_repo.load(s)
            for name, interval in expected_jobs(self.settings).items():
                state, event = step(known.get(name) or Health(name, interval), now, self.started)
                metrics.JOB_UP.labels(name).set(0 if state.down_since else 1)
                if event is not None:
                    await health_repo.save_state(s, state)
                    events.append((state, event))
            if events and self._admins():
                text = render_events(events, now)
                await repo.enqueue_text(s, self._admins(), text, f"health:{now:%Y%m%d%H%M%S}", now)
        return [(h.name, e) for h, e in events]

    async def run(self) -> None:
        while not self._stop.is_set():
            try:
                await self.tick()
            except Exception:
                log.exception("monitor failed")
            try:
                await asyncio.wait_for(self._stop.wait(), MONITOR_INTERVAL_S)
            except TimeoutError:
                continue

    def stop(self) -> None:
        self._stop.set()


async def status_text(settings: Settings, s: AsyncSession, now: datetime, watching_since: datetime) -> str:
    known = await health_repo.load(s)
    jobs = [known.get(name) or Health(name, interval) for name, interval in expected_jobs(settings).items()]
    return render_status(jobs, now, watching_since)
