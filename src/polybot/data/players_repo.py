"""Queries for followed casino players (US34)."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from polybot.data.tables import FollowedPlayer
from polybot.logic.casino_alerts import PlayerFollow


async def follow(
    s: AsyncSession, chat_id: int, player: str, min_usd: Decimal, label: str | None, max_per_chat: int
) -> str:
    """Returns "added", "updated" or "limit"."""
    row = (
        await s.execute(
            select(FollowedPlayer).where(FollowedPlayer.chat_id == chat_id, FollowedPlayer.player == player)
        )
    ).scalar_one_or_none()
    if row is not None:
        row.min_usd, row.label = min_usd, label or row.label
        return "updated"
    count = (
        await s.execute(select(func.count()).select_from(FollowedPlayer).where(FollowedPlayer.chat_id == chat_id))
    ).scalar() or 0
    if count >= max_per_chat:
        return "limit"
    s.add(FollowedPlayer(chat_id=chat_id, player=player, min_usd=min_usd, label=label))
    return "added"


async def unfollow(s: AsyncSession, chat_id: int, player: str) -> bool:
    res = await s.execute(
        delete(FollowedPlayer).where(FollowedPlayer.chat_id == chat_id, FollowedPlayer.player == player)
    )
    return bool(getattr(res, "rowcount", 0))


async def follows(s: AsyncSession, chat_id: int | None = None) -> list[PlayerFollow]:
    """Followed players of one chat, or of every chat."""
    q = select(FollowedPlayer).order_by(FollowedPlayer.id)
    if chat_id is not None:
        q = q.where(FollowedPlayer.chat_id == chat_id)
    return [PlayerFollow(r.chat_id, r.player, r.min_usd, r.label) for r in (await s.execute(q)).scalars()]
