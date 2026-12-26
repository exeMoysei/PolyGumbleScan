"""/history with a CSV file (US43) and /digest (US42)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import escape
from typing import TYPE_CHECKING

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.filters.callback_data import CallbackData
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from polybot.bot.alerts import render_digest
from polybot.bot.i18n import current_lang, tr
from polybot.data import history_repo, repo
from polybot.data.polymarket_users import PolymarketUsersClient
from polybot.data.tables import Subscription
from polybot.logic.alerts import ALERT_LABELS
from polybot.logic.history import DEFAULT_DAYS, MAX_DAYS, AlertRecord, count_by_type, parse_days, to_csv
from polybot.logic.money import fmt_money
from polybot.services.digest import build_digest, digest_enabled, load_pnl, wallets_of

if TYPE_CHECKING:  # the context comes from the dispatcher
    from polybot.bot.handlers import BotContext

router = Router(name="polybot-history")
SHOWN = 10


class HistCb(CallbackData, prefix="h"):
    days: int


def history_keyboard(days: int) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=tr("📄 Download CSV"), callback_data=HistCb(days=days).pack())
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def render_history(records: list[AlertRecord], days: int) -> str:
    counts = ", ".join(f"{tr(ALERT_LABELS[a])}: {n}" for a, n in count_by_type(records).items())
    lines = [
        tr("🗂 <b>Alert history</b> · last {days} days · alerts: {n}", days=days, n=len(records)),
        escape(counts),
        "",
    ]
    for r in records[:SHOWN]:
        money = ""
        if r.min_profit is not None and r.roi is not None:
            sign = "+" if r.min_profit >= 0 else ""
            money = f" · <b>{sign}{fmt_money(r.min_profit, r.currency)}</b> ({r.roi * 100:.2f}%)"
        lines.append(f"• {r.sent_at:%d.%m %H:%M} · {escape(r.title[:120])}{money}")
    if len(records) > SHOWN:
        lines.append(tr("The CSV file contains all of them."))
    return "\n".join(lines)


async def _records(ctx: BotContext, chat_id: int, days: int) -> list[AlertRecord]:
    async with ctx.sessions() as s:
        return await history_repo.sent_alerts(s, chat_id, datetime.now(UTC) - timedelta(days=days))


async def _send_csv(message: Message, ctx: BotContext, days: int) -> None:
    records = await _records(ctx, message.chat.id, days)
    if not records:
        await message.answer(tr("No alerts in the last {days} days.", days=days))
        return
    # Excel with Polish regional settings expects semicolons
    data = to_csv(records, delimiter=";" if current_lang() == "pl" else ",")
    name = f"polybot_alerts_{datetime.now(UTC):%Y-%m-%d}.csv"
    await message.answer_document(BufferedInputFile(data, name), caption=tr("Alerts: {n}", n=len(records)))


@router.message(Command("history"))
async def cmd_history(message: Message, command: CommandObject, ctx: BotContext) -> None:
    args = (command.args or "").lower().split()
    as_csv = "csv" in args
    rest = [a for a in args if a != "csv"]
    days = parse_days(rest[0] if rest else None)
    if days is None or len(rest) > 1:
        await message.answer(tr("Usage: /history [days, 1–{maximum}] [csv]. Example: /history 7 csv", maximum=MAX_DAYS))
        return
    if as_csv:
        await _send_csv(message, ctx, days)
        return
    records = await _records(ctx, message.chat.id, days)
    if not records:
        await message.answer(tr("No alerts in the last {days} days.", days=days))
        return
    await message.answer(
        render_history(records, days), reply_markup=history_keyboard(days), disable_web_page_preview=True
    )


@router.callback_query(HistCb.filter())
async def cb_history_csv(query: CallbackQuery, callback_data: HistCb, ctx: BotContext) -> None:
    msg = query.message
    if not isinstance(msg, Message):
        return
    async with ctx.sessions() as s:
        sub = await s.get(Subscription, msg.chat.id)
    if sub is None or sub.user_id != query.from_user.id:
        await query.answer(tr("This subscription belongs to another user"), show_alert=True)
        return
    await query.answer()
    await _send_csv(msg, ctx, parse_days(str(callback_data.days)) or DEFAULT_DAYS)


@router.message(Command("digest"))
async def cmd_digest(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    choice = (command.args or "").strip().lower()
    hour = ctx.settings.digest_hour_utc
    async with ctx.sessions() as s, s.begin():
        sub = await s.get(Subscription, message.chat.id)
        if sub is None:
            sub = await repo.ensure_subscription(
                s, message.chat.id, message.from_user.id, ctx.settings.default_budget, current_lang()
            )
        if choice in ("on", "off"):
            sub.filters = {**(sub.filters or {}), "digest": choice == "on"}
        is_on = digest_enabled(sub)
        await s.flush()
        wallets = await wallets_of(s, sub.chat_id)
    if choice == "on":
        await message.answer(tr("Daily summary is on: every day after {hour}:00 UTC. /digest off stops it.", hour=hour))
        return
    if choice == "off":
        await message.answer(tr("Daily summary is off. /digest shows it at any time."))
        return
    client = PolymarketUsersClient()
    try:
        pnl = await load_pnl(client, wallets)
    finally:
        await client.aclose()
    async with ctx.sessions() as s:
        sub = await s.get(Subscription, message.chat.id)
        assert sub is not None
        digest = await build_digest(s, ctx.settings, sub, pnl, datetime.now(UTC))
    hint = "" if is_on else "\n\n" + tr("Get it every day: /digest on")
    await message.answer(render_digest(digest) + hint, disable_web_page_preview=True)
