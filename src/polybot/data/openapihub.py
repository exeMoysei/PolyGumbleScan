"""OpenAPI Hub: third-party scan of sports/esports arbitrage between prediction markets, used as a cross-check.

``GET /unified/predictions/arbs`` works without a key in a low-rate sandbox (an ``X-Hub-Key`` raises the limit).
Checked live on 29.12.2026: the feed answered ``"status": "disabled"`` with no opportunities, so only the envelope
is parsed (status, staleness, counts); opportunity items are kept as published and not interpreted until their
format can be checked on real data. The hub is not a quote source for the scanner: no uptime guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from polybot.data.http import HttpClient
from polybot.data.parsing import parse_ts

ARBS_PATH = "/unified/predictions/arbs"


@dataclass(frozen=True, slots=True)
class ArbFeed:
    status: str  # "ok", "disabled", ... as published; "unknown" when missing
    stale: bool | None
    generated_at: datetime | None
    counts: dict[str, int] = field(default_factory=dict)
    opportunities: tuple[dict[str, Any], ...] = ()

    @property
    def available(self) -> bool:
        return self.status not in {"disabled", "unknown"} and not self.stale


def parse_arbs(payload: Any) -> ArbFeed:
    if not isinstance(payload, dict):
        return ArbFeed("unknown", None, None)
    counts = {str(k): int(v) for k, v in (payload.get("counts") or {}).items() if isinstance(v, int)}
    items = tuple(o for o in payload.get("opportunities") or [] if isinstance(o, dict))
    stale = payload.get("stale")
    return ArbFeed(
        status=str(payload.get("status") or "unknown"),
        stale=stale if isinstance(stale, bool) else None,
        generated_at=parse_ts(payload.get("generated_at")),
        counts=counts,
        opportunities=items,
    )


class OpenApiHubClient:
    def __init__(self, base_url: str = "https://openapihub.dev", client: HttpClient | None = None) -> None:
        self.http = client or HttpClient(base_url, concurrency=1)

    async def prediction_arbs(self, limit: int = 100) -> ArbFeed:
        return parse_arbs(await self.http.get_json(ARBS_PATH, params={"limit": limit}))

    async def aclose(self) -> None:
        await self.http.aclose()
