"""Health of data sources and background jobs (US46 #60): pure rules, no database and no Telegram.

Every job reports each run ("beat"): success or error. A job is down when it keeps failing, or when it has stopped
reporting (its process died or hangs). The rules decide when an admin gets a message: once when a job goes down, a
reminder every few hours while it stays down, and once when it works again.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

FAILURES = 3  # consecutive errors …
FAILING_FOR = timedelta(minutes=2)  # … and at least this long without success: short API hiccups are normal
SILENT_MIN = timedelta(minutes=10)
SILENT_INTERVALS = 3  # a slow job (discovery every 10 minutes) gets proportionally more time
REMIND_AFTER = timedelta(hours=6)


class Problem(StrEnum):
    FAILING = "failing"
    SILENT = "silent"


class Event(StrEnum):
    DOWN = "down"
    REMINDER = "reminder"
    RECOVERED = "recovered"


@dataclass(frozen=True, slots=True)
class Health:
    name: str
    interval_s: int
    last_ok_at: datetime | None = None
    failures: int = 0  # consecutive
    last_error: str | None = None
    down_since: datetime | None = None  # set when the admins were told
    reminded_at: datetime | None = None


def problem(h: Health, now: datetime, watching_since: datetime) -> Problem | None:
    """``watching_since``: start of the monitor; time when nobody was running does not count as an outage."""
    quiet_for = now - max(h.last_ok_at or watching_since, watching_since)
    if h.failures >= FAILURES and quiet_for >= FAILING_FOR:
        return Problem.FAILING
    if quiet_for > max(SILENT_MIN, SILENT_INTERVALS * timedelta(seconds=h.interval_s)):
        return Problem.FAILING if h.failures else Problem.SILENT
    return None


def step(h: Health, now: datetime, watching_since: datetime) -> tuple[Health, Event | None]:
    """New state and the message to send, if any."""
    if h.down_since is None:
        if problem(h, now, watching_since) is None:
            return h, None
        return replace(h, down_since=now, reminded_at=now), Event.DOWN
    if h.last_ok_at is not None and h.last_ok_at > h.down_since:
        return replace(h, down_since=None, reminded_at=None), Event.RECOVERED
    if now - (h.reminded_at or h.down_since) >= REMIND_AFTER:
        return replace(h, reminded_at=now), Event.REMINDER
    return h, None


def fmt_age(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if hours < 48 else f"{hours // 24} days"
