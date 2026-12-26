"""Queries for the alert history (US43) and the daily summary (US42)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polybot.data import repo
from polybot.data.premium_repo import ALERT_KINDS
from polybot.data.tables import Opportunity, Outbox, Subscription
from polybot.logic.history import AlertRecord, BestOpportunity, alert_type, plain_text


def _record(row: Outbox, opp: Opportunity | None) -> AlertRecord:
    assert row.sent_at is not None
    if opp is None:
        text = plain_text(row.text or "")
        lines = [x for x in text.splitlines() if x.strip()]
        return AlertRecord(row.sent_at, alert_type(row.kind), " · ".join(lines[:2])[:200], text)
    return AlertRecord(
        sent_at=row.sent_at,
        alert=alert_type(row.kind),
        title=str(opp.payload["event"]["title"]),
        verdict=opp.verdict,
        route=opp.route,
        status=opp.status,
        currency=opp.budget_currency,
        cost=Decimal(opp.total_cost),
        min_profit=Decimal(opp.min_profit),
        roi=Decimal(opp.roi),
    )


async def sent_alerts(s: AsyncSession, chat_id: int, since: datetime, limit: int = 5000) -> list[AlertRecord]:
    """Alerts delivered to the chat since ``since``, newest first (technical messages are not alerts)."""
    q = (
        select(Outbox, Opportunity)
        .outerjoin(Opportunity, Outbox.opportunity_id == Opportunity.id)
        .where(
            Outbox.chat_id == chat_id,
            Outbox.status == "sent",
            Outbox.kind.in_(ALERT_KINDS),
            Outbox.sent_at >= since,
        )
        .order_by(Outbox.sent_at.desc(), Outbox.id.desc())
        .limit(limit)
    )
    return [_record(row, opp) for row, opp in (await s.execute(q)).all()]


async def best_opportunities(
    s: AsyncSession, sub: Subscription, since: datetime, now: datetime, *, limit: int, include_active: bool
) -> list[BestOpportunity]:
    """Most profitable opportunities since ``since`` for this chat's budget and filters, one row per combination."""
    q = select(Opportunity).where(Opportunity.created_at >= since, Opportunity.budget == sub.budget)
    best: dict[str, Opportunity] = {}
    active: set[str] = set()
    for o in (await s.execute(q)).scalars():
        if not repo.subscription_accepts(sub, o.payload):
            continue
        if o.status == "active" and o.expires_at > now:
            active.add(o.fingerprint)
        if o.fingerprint not in best or Decimal(o.min_profit) > Decimal(best[o.fingerprint].min_profit):
            best[o.fingerprint] = o
    rows = [o for o in best.values() if include_active or o.fingerprint not in active]
    rows.sort(key=lambda o: Decimal(o.min_profit), reverse=True)
    return [
        BestOpportunity(
            str(o.payload["event"]["title"]),
            Decimal(o.min_profit),
            Decimal(o.roi),
            o.budget_currency,
            o.fingerprint in active,
        )
        for o in rows[:limit]
    ]
