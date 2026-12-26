"""Casino player commands (US34): /casinofollow, /casinounfollow and /casinofollowing."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from polybot.bot.i18n import current_lang, tr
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
NOT_CONFIGURED = "⚠️ Casino alerts are not switched on in this bot yet."


def _note(ctx: BotContext) -> str:
    return "" if ctx.settings.casino_rpc_url is not None else "\n" + tr(NOT_CONFIGURED)


@router.message(Command("casinofollow"))
async def cmd_casino_follow(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    parsed = parse_follow(command.args, ctx.settings.casino_follow_default_min_usd)
    if parsed is None:
        await message.answer(tr(FOLLOW_HELP))
        return
    player, min_usd, label = parsed
    limit = ctx.settings.max_followed_per_chat
    async with ctx.sessions() as s, s.begin():
        await repo.ensure_subscription(
            s, message.chat.id, message.from_user.id, ctx.settings.default_budget, current_lang()
        )
        result = await players_repo.follow(s, message.chat.id, player, min_usd, label, limit)
    if result == "limit":
        await message.answer(tr("Your limit of followed casino players is {n}. /casinounfollow one first.", n=limit))
        return
    who = f"<code>{short_wallet(player)}</code>" + (f" ({escape(label)})" if label else "")
    done = tr("Now following {who}", who=who) if result == "added" else tr("Updated {who}", who=who)
    await message.answer(
        done
        + tr(": casino bets and wins from {minimum} USD. /casinofollowing lists your players.", minimum=min_usd)
        + _note(ctx)
    )


@router.message(Command("casinounfollow"))
async def cmd_casino_unfollow(message: Message, command: CommandObject, ctx: BotContext) -> None:
    player = normalize_wallet((command.args or "").split()[0] if (command.args or "").strip() else "")
    if player is None:
        await message.answer(tr("Format: /casinounfollow 0xPLAYER"))
        return
    async with ctx.sessions() as s, s.begin():
        removed = await players_repo.unfollow(s, message.chat.id, player)
    await message.answer(tr("Removed.") if removed else tr("You do not follow this player."))


@router.message(Command("casinofollowing"))
async def cmd_casino_following(message: Message, ctx: BotContext) -> None:
    async with ctx.sessions() as s:
        rows = await players_repo.follows(s, message.chat.id)
    if not rows:
        await message.answer(tr("You do not follow any casino player yet.") + "\n" + tr(FOLLOW_HELP) + _note(ctx))
        return
    lines = [tr("🎰 <b>Followed casino players</b>")]
    for r in rows:
        name = f" — {escape(r.label)}" if r.label else ""
        lines.append(f"• <code>{r.player}</code>{name}, " + tr("from {minimum}", minimum=f"{r.min_usd:.0f} USD"))
    await message.answer("\n".join(lines) + _note(ctx))
