"""Storage of job health (US46): one row per data source or background job, shared by all processes."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from polybot.data.tables import Outbox, SourceHealth
from polybot.logic.health import Health


async def beat(s: AsyncSession, name: str, interval_s: int, now: datetime, error: str | None = None) -> None:
    row = await s.get(SourceHealth, name)
    if row is None:
        row = SourceHealth(name=name, interval_s=interval_s, failures=0)
        s.add(row)
    row.interval_s, row.updated_at = interval_s, now
    if error is None:
        row.last_ok_at, row.failures = now, 0
    else:
        row.failures += 1
        row.last_error, row.last_error_at = error[:300], now


async def load(s: AsyncSession) -> dict[str, Health]:
    return {
        r.name: Health(r.name, r.interval_s, r.last_ok_at, r.failures, r.last_error, r.down_since, r.reminded_at)
        for r in (await s.execute(select(SourceHealth).order_by(SourceHealth.name))).scalars()
    }


async def save_state(s: AsyncSession, h: Health) -> None:
    """Store only what the monitor decides; the counters belong to the jobs."""
    row = await s.get(SourceHealth, h.name)
    if row is None:
        row = SourceHealth(name=h.name, interval_s=h.interval_s, failures=0)
        s.add(row)
    row.down_since, row.reminded_at = h.down_since, h.reminded_at


async def delivery_delay(s: AsyncSession, now: datetime) -> timedelta:
    """Age of the oldest message that should already have been sent."""
    q = select(func.min(Outbox.next_attempt_at)).where(Outbox.status == "pending", Outbox.next_attempt_at <= now)
    oldest = (await s.execute(q)).scalar()
    return now - oldest if oldest is not None else timedelta(0)
