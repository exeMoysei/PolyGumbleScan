"""Account risks of a venue that make a mathematically valid plan unsafe to rely on.

The defaults come from user reports (a Telegram post about bookmaker verification, December 2026), not from
the venues themselves, so a flagged leg turns a signal into a candidate instead of hiding it. An admin can
override any venue with ``POLYBOT_VENUE_RISK``. A venue that is not listed has no known risk; it is not
treated as safe or unsafe beyond the existing checks.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum


class VenueRisk(StrEnum):
    CUTS_LIMITS = "cuts_limits"  # stakes or odds are cut for winning accounts
    VOIDS_WINS = "voids_wins"  # winning bets have been voided after the event
    SLOW_WITHDRAWAL = "slow_withdrawal"  # account frozen for weeks or months during verification
    FAST_LINE = "fast_line"  # sharp line that moves first: a stale price elsewhere is the usual cause of the gap
    SCAM_REPORTS = "scam_reports"  # deposits reported as not paid out


# brand key (prediction venue id, or the bookmaker key inside "oddsapi:<key>:<region>") -> reported risks
DEFAULT_VENUE_RISK: dict[str, frozenset[VenueRisk]] = {
    "pinnacle": frozenset({VenueRisk.FAST_LINE}),
    "betboom": frozenset({VenueRisk.SLOW_WITHDRAWAL}),
    "onewin": frozenset({VenueRisk.VOIDS_WINS}),
    "mellstroy": frozenset({VenueRisk.VOIDS_WINS}),
    "fonbet": frozenset({VenueRisk.SLOW_WITHDRAWAL}),
    "pari": frozenset({VenueRisk.SLOW_WITHDRAWAL}),
    "olimpbet": frozenset({VenueRisk.CUTS_LIMITS}),
    "betcity": frozenset({VenueRisk.CUTS_LIMITS, VenueRisk.SLOW_WITHDRAWAL}),
    "marathonbet": frozenset({VenueRisk.CUTS_LIMITS, VenueRisk.SLOW_WITHDRAWAL}),
    "melbet": frozenset({VenueRisk.CUTS_LIMITS, VenueRisk.SLOW_WITHDRAWAL}),
    "zenit": frozenset({VenueRisk.CUTS_LIMITS, VenueRisk.SLOW_WITHDRAWAL}),
    "winline": frozenset({VenueRisk.SLOW_WITHDRAWAL}),
    "thunderpick": frozenset({VenueRisk.SLOW_WITHDRAWAL}),
    "5051x": frozenset({VenueRisk.SCAM_REPORTS}),
    "vbet": frozenset({VenueRisk.SCAM_REPORTS}),
    "egb": frozenset({VenueRisk.SCAM_REPORTS}),
    "dafabet": frozenset({VenueRisk.SCAM_REPORTS}),
}


def brand_of(venue_id: str) -> str:
    """``"oddsapi:pinnacle:eu"`` -> ``"pinnacle"``; ``"kalshi"`` -> ``"kalshi"``."""
    parts = venue_id.split(":")
    return parts[1] if len(parts) >= 2 else parts[0]


def merge_profiles(overrides: Mapping[str, Iterable[str]] | None) -> dict[str, frozenset[VenueRisk]]:
    """Admin overrides replace the default of a venue; an empty list clears it. Unknown tags are ignored."""
    merged = dict(DEFAULT_VENUE_RISK)
    for key, tags in (overrides or {}).items():
        merged[key.lower()] = frozenset(VenueRisk(t) for t in tags if t in VenueRisk._value2member_map_)
    return merged


def venue_flags(venue_ids: Iterable[str], profiles: Mapping[str, frozenset[VenueRisk]]) -> list[str]:
    """Risk flags ``venue_<risk>:<venue id>`` for the venues of a plan, sorted and without duplicates."""
    flags: set[str] = set()
    for vid in venue_ids:
        risks = profiles.get(vid.lower(), profiles.get(brand_of(vid).lower(), frozenset()))
        flags.update(f"venue_{risk.value}:{vid}" for risk in risks)
    return sorted(flags)
