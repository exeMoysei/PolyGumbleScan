"""US46: when a job counts as down and when the admins get a message (pure rules)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from polybot.logic.health import Event, Health, Problem, fmt_age, problem, step
from polybot.services.health import CASINO, catalog_job, expected_jobs, quotes_job
from polybot.settings import Settings

T0 = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
START = T0 - timedelta(days=1)


def m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_short_hiccups_are_not_outages() -> None:
    h = Health("x", 15, last_ok_at=T0, failures=3)
    assert problem(h, m(1), START) is None  # three quick errors within a minute
    assert problem(h, m(2), START) is Problem.FAILING
    assert problem(replace(h, failures=2), m(5), START) is None
    assert problem(replace(h, failures=1), m(11), START) is Problem.FAILING


def test_silent_job_gets_time_proportional_to_its_interval() -> None:
    fast, slow = Health("fast", 15, last_ok_at=T0), Health("slow", 600, last_ok_at=T0)
    assert problem(fast, m(10), START) is None and problem(fast, m(11), START) is Problem.SILENT
    assert problem(slow, m(30), START) is None and problem(slow, m(31), START) is Problem.SILENT


def test_downtime_of_the_whole_system_is_not_an_outage_of_every_source() -> None:
    h = Health("x", 15, last_ok_at=T0 - timedelta(hours=5))
    assert problem(h, m(1), watching_since=T0) is None
    assert problem(h, m(11), watching_since=T0) is Problem.SILENT
    never = Health("never reported", 15)
    assert problem(never, m(5), T0) is None and problem(never, m(11), T0) is Problem.SILENT


def test_one_message_then_reminders_then_recovery() -> None:
    h = Health("x", 15, last_ok_at=T0, failures=9)
    h, event = step(h, m(3), START)
    assert event is Event.DOWN and h.down_since == m(3)
    assert step(h, m(60), START) == (h, None)
    h, event = step(h, m(3 + 6 * 60), START)
    assert event is Event.REMINDER
    assert step(h, m(4 + 6 * 60), START)[1] is None
    h, event = step(replace(h, last_ok_at=m(400), failures=0), m(400), START)
    assert event is Event.RECOVERED and h.down_since is None
    assert step(h, m(401), START) == (h, None)


def test_expected_jobs_follow_the_settings() -> None:
    st = Settings(odds_api_key=None, kalshi_enabled=False, casino_rpc_url=None)  # type: ignore[call-arg]
    jobs = expected_jobs(st)
    assert catalog_job("polymarket") in jobs and quotes_job("kalshi") not in jobs and CASINO not in jobs
    on = Settings(odds_api_key="k", casino_rpc_url="https://rpc.example.invalid")  # type: ignore[arg-type]
    assert {CASINO, catalog_job("oddsapi")} <= expected_jobs(on).keys()


def test_age_format() -> None:
    ages = [timedelta(seconds=30), timedelta(minutes=59), timedelta(minutes=61), timedelta(days=3)]
    assert [fmt_age(a) for a in ages] == ["0 min", "59 min", "1 h 1 min", "3 days"]
