"""Casino player commands (US34): /casinofollow, /casinounfollow and /casinofollowing."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from polybot.bot.wallets import parse_follow
from polybot.data import players_repo, repo
from polybot.logic.wallets import normalize_wallet, short_wallet

if TYPE_CHECKING:  # the context comes from the dispatcher
    from polybot.bot.handlers import BotContext

router = Router(name="polybot-casino")

FOLLOW_HELP = (
    "Format: /casinofollow 0xPLAYER [min_usd] [label]\n"
    "Example: /casinofollow 0x0d6a1ada6d7ff785ab4b7263d9ce8e2baa85aa98 50 high roller\n"
    "Copy the address from a casino alert. While your list is empty you get every big bet; "
    "with at least one player you get only the bets of your players."
)
NOT_CONFIGURED = "\n⚠️ Casino alerts are not switched on in this bot yet."


def _note(ctx: BotContext) -> str:
    return "" if ctx.settings.casino_rpc_url is not None else NOT_CONFIGURED


@router.message(Command("casinofollow"))
async def cmd_casino_follow(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    parsed = parse_follow(command.args, ctx.settings.casino_follow_default_min_usd)
    if parsed is None:
        await message.answer(FOLLOW_HELP)
        return
    player, min_usd, label = parsed
    limit = ctx.settings.max_followed_per_chat
    async with ctx.sessions() as s, s.begin():
        await repo.ensure_subscription(s, message.chat.id, message.from_user.id, ctx.settings.default_budget)
        result = await players_repo.follow(s, message.chat.id, player, min_usd, label, limit)
    if result == "limit":
        await message.answer(f"You already follow {limit} casino players. /casinounfollow one first.")
        return
    verb = "Now following" if result == "added" else "Updated"
    name = f" ({escape(label)})" if label else ""
    await message.answer(
        f"{verb} casino player <code>{short_wallet(player)}</code>{name}: bets and wins from {min_usd} USD. "
        f"/casinofollowing lists your players.{_note(ctx)}"
    )


@router.message(Command("casinounfollow"))
async def cmd_casino_unfollow(message: Message, command: CommandObject, ctx: BotContext) -> None:
    player = normalize_wallet((command.args or "").split()[0] if (command.args or "").strip() else "")
    if player is None:
        await message.answer("Format: /casinounfollow 0xPLAYER")
        return
    async with ctx.sessions() as s, s.begin():
        removed = await players_repo.unfollow(s, message.chat.id, player)
    await message.answer("Removed." if removed else "You do not follow this player.")


@router.message(Command("casinofollowing"))
async def cmd_casino_following(message: Message, ctx: BotContext) -> None:
    async with ctx.sessions() as s:
        rows = await players_repo.follows(s, message.chat.id)
    if not rows:
        await message.answer("You do not follow any casino player yet.\n" + FOLLOW_HELP + _note(ctx))
        return
    lines = ["🎰 <b>Followed casino players</b>"]
    for r in rows:
        name = f" — {escape(r.label)}" if r.label else ""
        lines.append(f"• <code>{r.player}</code>{name}, from {r.min_usd:.0f} USD")
    await message.answer("\n".join(lines) + _note(ctx))
