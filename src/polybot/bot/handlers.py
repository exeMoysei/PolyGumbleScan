"""aiogram 3 bot: user commands, card actions and admin review (long polling, one process per token)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from html import escape
from typing import Any

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import BotCommand, BotCommandScopeChat, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polybot import metrics
from polybot.bot.cards import english_label, reason_en, render_card, render_closed, render_rules
from polybot.bot.i18n import LANGUAGES, LanguageMiddleware, current_lang, set_lang, tr, use_lang
from polybot.bot.keyboards import (
    FltCb,
    LangCb,
    MapCb,
    MenuCb,
    OppCb,
    card_keyboard,
    filters_keyboard,
    language_keyboard,
    main_menu_keyboard,
    mapping_keyboard,
    toggle_filter,
)
from polybot.data import repo
from polybot.data.sources import Adapter
from polybot.data.tables import MarketMapping, Opportunity, Subscription
from polybot.logic.enums import MappingStatus
from polybot.services.health import status_text
from polybot.services.pipeline import fx_table_from, scan_config_from
from polybot.services.premium import plan_limits
from polybot.services.recheck import fetch_fresh, recheck_with
from polybot.settings import Settings

log = logging.getLogger(__name__)
router = Router(name="polybot")

HELP = (
    "<b>PolyBot</b> finds combinations of bets on the same event across prediction markets and sportsbooks, "
    "where the payout covers the investment in every regular outcome. It also reports Polymarket events whose "
    "YES prices add up to less than 1, new wallets placing big bets, trades of wallets you follow, and big bets "
    "in on-chain casinos.\n\n"
    "/signals — active signals for your budget\n"
    "/budget 250 — set the budget per combination\n"
    "/filters — alert types, routes and minimum ROI\n"
    "/minprofit 2.5 — minimum alert profit (0 to reset)\n"
    "/top — Polymarket top traders (day, week, month, all; add 'volume')\n"
    "/follow 0x… — alerts when a wallet trades · /following · /unfollow\n"
    "/casinofollow 0x… — alerts about one casino player · /casinofollowing · /casinounfollow\n"
    "/history — your alerts of the last 30 days, with a CSV file\n"
    "/digest — summary of the day (/digest on: every day)\n"
    "/premium — Premium: alerts without the daily limit\n"
    "/language — English / Polski\n"
    "/stop — pause alerts\n"
    "/help — help\n\n"
    "✅ <b>Signal</b> — reviewed rules, known limits, no loss in the described exceptions.\n"
    "🟡 <b>Candidate</b> — risk flagged (unknown limits, aggregator-only prices or cancellation losses).\n"
    "You place the bets yourself. The bot scans markets and sends alerts."
)
ADMIN_HELP = (
    "\n\n<b>Admin:</b> /pending — review mappings, /pause, /resume — publishing, /stats, /health, "
    "/alias &lt;league&gt; &lt;alias&gt; &lt;team_id&gt;"
)


@dataclass
class BotContext:
    settings: Settings
    sessions: async_sessionmaker[AsyncSession]
    adapters: list[Adapter] = field(default_factory=list)
    started: datetime = field(default_factory=lambda: datetime.now(UTC))

    def is_admin(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.settings.admin_ids


def _owner_ok(sub: Subscription | None, user_id: int) -> bool:
    return sub is not None and sub.user_id == user_id


def _help_text(user_id: int | None, ctx: BotContext) -> str:
    return tr(HELP) + (ADMIN_HELP if ctx.is_admin(user_id) else "")


def _budget_text(budget: Decimal, ctx: BotContext) -> str:
    return f"{Decimal(budget):.2f} {ctx.settings.budget_currency}"


# ---------------------------------------------------------------------------- user commands
@router.message(Command("start"))
async def cmd_start(message: Message, ctx: BotContext) -> None:
    assert message.from_user is not None
    async with ctx.sessions() as s, s.begin():
        sub = await repo.ensure_subscription(
            s, message.chat.id, message.from_user.id, ctx.settings.default_budget, current_lang()
        )
        budget = sub.budget
    active = tr("Subscription active. Budget: {budget}.", budget=_budget_text(budget, ctx))
    await message.answer(
        f"{active}\n\n{_help_text(message.from_user.id, ctx)}",
        reply_markup=main_menu_keyboard(),
    )


@router.message(Command("menu"))
async def cmd_menu(message: Message) -> None:
    await message.answer(tr("Menu:"), reply_markup=main_menu_keyboard())


@router.callback_query(MenuCb.filter())
async def cb_menu(query: CallbackQuery, callback_data: MenuCb, ctx: BotContext) -> None:
    msg = query.message
    if not isinstance(msg, Message):
        return
    await query.answer()
    if callback_data.action == "signals":
        await _send_signals(msg, ctx)
    elif callback_data.action == "filters":
        await _send_filters(msg, query.from_user.id, ctx)
    elif callback_data.action == "budget":
        async with ctx.sessions() as s:
            sub = await s.get(Subscription, msg.chat.id)
        budget = Decimal(sub.budget) if sub else ctx.settings.default_budget
        await msg.answer(tr("Current budget: {budget}. Change it with /budget 250", budget=_budget_text(budget, ctx)))
    elif callback_data.action == "language":
        await msg.answer(tr("Choose the language of the bot:"), reply_markup=language_keyboard())
    else:
        await msg.answer(_help_text(query.from_user.id, ctx))


@router.message(Command("help"))
async def cmd_help(message: Message, ctx: BotContext) -> None:
    uid = message.from_user.id if message.from_user else None
    await message.answer(_help_text(uid, ctx))


async def _change_language(message: Message, user_id: int, lang: str, ctx: BotContext) -> None:
    async with ctx.sessions() as s, s.begin():
        sub = await s.get(Subscription, message.chat.id)
        if sub is None:
            sub = await repo.ensure_subscription(s, message.chat.id, user_id, ctx.settings.default_budget, lang)
        sub.language = lang
    set_lang(lang)
    if message.bot is not None:
        try:  # the command list next to the input field; the bot works without it
            await message.bot.set_my_commands(bot_commands(), scope=BotCommandScopeChat(chat_id=message.chat.id))
        except TelegramAPIError:
            log.warning("command list not updated", exc_info=True)
    await message.answer(tr("The bot now speaks English."), reply_markup=main_menu_keyboard())


@router.message(Command("language"))
async def cmd_language(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    lang = (command.args or "").strip().lower()
    if lang in LANGUAGES:
        await _change_language(message, message.from_user.id, lang, ctx)
        return
    await message.answer(tr("Choose the language of the bot:"), reply_markup=language_keyboard())


@router.callback_query(LangCb.filter())
async def cb_language(query: CallbackQuery, callback_data: LangCb, ctx: BotContext) -> None:
    msg = query.message
    if not isinstance(msg, Message) or callback_data.lang not in LANGUAGES:
        return
    async with ctx.sessions() as s:
        sub = await s.get(Subscription, msg.chat.id)
    if sub is not None and not _owner_ok(sub, query.from_user.id):
        await query.answer(tr("This subscription belongs to another user"), show_alert=True)
        return
    await query.answer()
    await _change_language(msg, query.from_user.id, callback_data.lang, ctx)


@router.message(Command("stop"))
async def cmd_stop(message: Message, ctx: BotContext) -> None:
    async with ctx.sessions() as s, s.begin():
        sub = await s.get(Subscription, message.chat.id)
        if sub:
            sub.active = False
    await message.answer(tr("Alerts paused. Use /start to resume."))


@router.message(Command("budget"))
async def cmd_budget(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    async with ctx.sessions() as s, s.begin():
        sub = await repo.ensure_subscription(
            s, message.chat.id, message.from_user.id, ctx.settings.default_budget, current_lang()
        )
        if not command.args:
            await message.answer(
                tr("Current budget: {budget}. Change it with /budget 250", budget=_budget_text(sub.budget, ctx))
            )
            return
        try:
            value = Decimal(command.args.strip().replace(",", "."))
        except InvalidOperation:
            await message.answer(tr("Invalid amount. Example: /budget 250"))
            return
        if not value.is_finite() or not (Decimal(10) <= value <= ctx.settings.max_budget):
            await message.answer(tr("Budget must be between 10 and {maximum}.", maximum=ctx.settings.max_budget))
            return
        limits = plan_limits(ctx.settings, sub, datetime.now(UTC))
        if limits.max_budget is not None and value > limits.max_budget:
            await message.answer(
                tr(
                    "The free plan allows a budget up to {maximum}. /premium removes the cap.",
                    maximum=f"{limits.max_budget:.0f} {ctx.settings.budget_currency}",
                )
            )
            return
        sub.budget = value.quantize(Decimal(1))
    await message.answer(
        tr(
            "Budget set: {budget}. Calculations for this budget will appear on the next scan.",
            budget=f"{value.quantize(Decimal(1))} {ctx.settings.budget_currency}",
        )
    )


def _filters_text(filters: dict[str, Any], currency: str) -> str:
    mp = filters.get("min_profit")
    line = (
        tr("minimum profit {amount}", amount=f"{mp} {currency}")
        if mp
        else tr("minimum profit is not set (/minprofit 2.5)")
    )
    return tr(
        "Alert settings ({line}).\nTop rows switch alert types on/off; the rest refines arbitrage alerts.", line=line
    )


async def _send_filters(message: Message, user_id: int, ctx: BotContext) -> None:
    async with ctx.sessions() as s, s.begin():
        sub = await repo.ensure_subscription(s, message.chat.id, user_id, ctx.settings.default_budget, current_lang())
        filters = dict(sub.filters or {})
    await message.answer(_filters_text(filters, ctx.settings.budget_currency), reply_markup=filters_keyboard(filters))


@router.message(Command("filters"))
async def cmd_filters(message: Message, ctx: BotContext) -> None:
    assert message.from_user is not None
    await _send_filters(message, message.from_user.id, ctx)


def parse_min_profit(raw: str | None, maximum: Decimal) -> Decimal | None:
    """Parse the /minprofit argument; ``None`` means the value is not acceptable."""
    try:
        value = Decimal((raw or "").strip().replace(",", "."))
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0 or value > maximum:
        return None
    return value.quantize(Decimal("0.01"))


@router.message(Command("minprofit"))
async def cmd_minprofit(message: Message, command: CommandObject, ctx: BotContext) -> None:
    assert message.from_user is not None
    value = parse_min_profit(command.args, ctx.settings.max_budget)
    if value is None:
        await message.answer(
            tr("Usage: /minprofit 2.5 (in your budget currency). Use /minprofit 0 to remove the threshold.")
        )
        return
    async with ctx.sessions() as s, s.begin():
        sub = await repo.ensure_subscription(
            s, message.chat.id, message.from_user.id, ctx.settings.default_budget, current_lang()
        )
        filters = dict(sub.filters or {})
        filters["min_profit"] = str(value) if value > 0 else None
        sub.filters = filters
    if value > 0:
        await message.answer(
            tr("Alerts will require a minimum profit of {amount}.", amount=f"{value} {ctx.settings.budget_currency}")
        )
    else:
        await message.answer(tr("Profit threshold removed."))


@router.callback_query(FltCb.filter())
async def cb_filter(query: CallbackQuery, callback_data: FltCb, ctx: BotContext) -> None:
    msg = query.message
    if not isinstance(msg, Message):
        return
    async with ctx.sessions() as s, s.begin():
        sub = await s.get(Subscription, msg.chat.id)
        if not _owner_ok(sub, query.from_user.id):
            await query.answer(tr("This subscription belongs to another user"), show_alert=True)
            return
        assert sub is not None
        sub.filters = toggle_filter(sub.filters or {}, callback_data.field, callback_data.value)
        filters = dict(sub.filters)
    await msg.edit_reply_markup(reply_markup=filters_keyboard(filters))
    await query.answer(tr("Saved"))


async def _send_signals(message: Message, ctx: BotContext) -> None:
    async with ctx.sessions() as s:
        sub = await s.get(Subscription, message.chat.id)
        budget = Decimal(sub.budget) if sub else ctx.settings.default_budget
        now = datetime.now(UTC)
        limits = plan_limits(ctx.settings, sub, now)
        opps = await repo.active_opportunities(s, budget, limit=5, now=now)
        if sub:
            opps = [o for o in opps if repo.subscription_accepts(sub, o.payload)]
    hidden_by_plan = max(0, len(opps) - limits.signals_shown)
    opps = opps[: limits.signals_shown]
    if not opps:
        await message.answer(
            tr(
                "No active signals for a budget of {budget}. New alerts will be sent when available.",
                budget=f"{budget:.0f}",
            )
        )
        return
    for o in opps:
        await message.answer(
            render_card(o.payload),
            reply_markup=card_keyboard(o.id, o.revision, o.payload),
            disable_web_page_preview=True,
        )
    if hidden_by_plan:
        await message.answer(tr("🔒 More active signals with /premium: {n}.", n=hidden_by_plan))


@router.message(Command("signals"))
async def cmd_signals(message: Message, ctx: BotContext) -> None:
    await _send_signals(message, ctx)


# ---------------------------------------------------------------------------- card actions
async def _load_card(s: AsyncSession, query: CallbackQuery, data: OppCb) -> Opportunity | None:
    msg = query.message
    if not isinstance(msg, Message):
        return None
    sub = await s.get(Subscription, msg.chat.id)
    if not _owner_ok(sub, query.from_user.id) and query.from_user.id != msg.chat.id:
        await query.answer(tr("This card belongs to another user"), show_alert=True)
        return None
    opp = await s.get(Opportunity, data.opp_id)
    if opp is None or opp.revision != data.rev:
        await query.answer(tr("This card is out of date"), show_alert=True)
        return None
    return opp


@router.callback_query(OppCb.filter(F.action == "rl"))
async def cb_rules(query: CallbackQuery, callback_data: OppCb, ctx: BotContext) -> None:
    async with ctx.sessions() as s:
        opp = await _load_card(s, query, callback_data)
    if opp is None:
        return
    await query.answer()
    if isinstance(query.message, Message):
        await query.message.answer(render_rules(opp.payload), disable_web_page_preview=True)


@router.callback_query(OppCb.filter(F.action == "hd"))
async def cb_hide(query: CallbackQuery, callback_data: OppCb, ctx: BotContext) -> None:
    async with ctx.sessions() as s, s.begin():
        opp = await _load_card(s, query, callback_data)
        if opp is None:
            return
        assert isinstance(query.message, Message)
        await repo.hide(s, query.message.chat.id, opp.fingerprint)
    await query.answer(tr("Hidden: updates for this combination are muted"))
    if isinstance(query.message, Message):
        await query.message.delete()


@router.callback_query(OppCb.filter(F.action == "rc"))
async def cb_recheck(query: CallbackQuery, callback_data: OppCb, ctx: BotContext) -> None:
    async with ctx.sessions() as s:
        opp = await _load_card(s, query, callback_data)
        if opp is None:
            return
        latest = await repo.latest_revision(s, opp.fingerprint)
        if latest is not None and latest.revision != opp.revision:
            await query.answer(tr("A newer revision is available — showing it now"))
            if isinstance(query.message, Message):
                if latest.status == "active" and latest.expires_at > datetime.now(UTC):
                    await query.message.answer(
                        render_card(latest.payload),
                        reply_markup=card_keyboard(latest.id, latest.revision, latest.payload),
                    )
                else:
                    await query.message.answer(render_closed(latest.payload, [latest.closed_reason or "quote_stale"]))
            return
        expected = {
            (leg["market"]["provider"], leg["market"]["external_id"], leg["rules_version"])
            for leg in opp.payload["legs"]
        }
        if not expected <= await repo.approved_markets(s):
            await query.answer(tr("Market approval has changed. Wait for a reviewed signal."), show_alert=True)
            return
        subs = await repo.active_subscriptions(s)
    await query.answer(tr("Rechecking…"))
    payload: dict[str, Any] = opp.payload
    try:
        quotes = await fetch_fresh(payload, ctx.adapters)
    except Exception:
        log.exception("recheck fetch failed")
        quotes = []
    now = datetime.now(UTC)
    cfg = scan_config_from(ctx.settings, Decimal(payload["budget"]))
    result = recheck_with(payload, quotes, cfg, fx_table_from(ctx.settings, now), now)
    msg = query.message
    if not isinstance(msg, Message):
        return
    if result.draft is None:
        async with ctx.sessions() as s, s.begin():
            row = await s.get(Opportunity, opp.id, with_for_update=True)
            if row and row.status == "active":
                row.status, row.closed_reason, row.closed_at = "closed", f"recheck:{result.reasons[0]}", now
        metrics.RECHECKS.labels("closed").inc()
        await msg.edit_text(render_closed(payload, list(result.reasons)))
        return
    async with ctx.sessions() as s, s.begin():
        if not expected <= await repo.approved_markets(s):
            await msg.edit_text(render_closed(payload, ["mapping_invalidated"]))
            return
        # the user who asked gets the card directly; others are notified only on material change
        paused = await repo.get_flag(s, repo.PUBLISHING_PAUSED) == "1"
        pub = await repo.publish_draft(
            s,
            result.draft,
            [x for x in subs if x.chat_id != msg.chat.id],
            now,
            paused=paused,
            free_daily_alerts=ctx.settings.free_alert_limit(),
        )
        fresh = await s.get(Opportunity, pub.opportunity_id)
    assert fresh is not None
    metrics.RECHECKS.labels("updated" if pub.material else "unchanged").inc()
    header = None if not pub.material else tr("🔄 <b>Rechecked</b> (rev. {rev})", rev=fresh.revision)
    await msg.edit_text(
        render_card(fresh.payload, header=header) if header else render_card(fresh.payload),
        reply_markup=card_keyboard(fresh.id, fresh.revision, fresh.payload),
        disable_web_page_preview=True,
    )


# ---------------------------------------------------------------------------- admin
def _mapping_text(m: MarketMapping, market_title: str, provider: str) -> str:
    doc = m.proposal
    outs = "\n".join(
        f"   • {escape(english_label(o['label']))} → <code>{escape(o['selection']['key'])}</code>"
        for o in doc.get("outcomes", [])
    )
    rules = doc.get("market", {}).get("rules", {})
    reasons = (
        ", ".join(
            reason_en(r) if not r.startswith(("rules_", "event_", "start_", "fuzzy", "role")) else r
            for r in (m.reasons or [])
        )
        or "—"
    )
    return (
        f"🧩 <b>Mapping #{m.id}</b> · {m.status}\n"
        f"Event: <code>{escape(m.canonical_event_id)}</code>\n"
        f"Key: <code>{escape(m.canonical_market_key)}</code>\n"
        f"Venue: <b>{escape(provider)}</b> — {escape(market_title)}\n"
        f"Outcomes:\n{outs}\n"
        f"Rules: cancellation={rules.get('on_cancel')}, postponement={rules.get('on_postpone')}, "
        f"draw={rules.get('on_draw')}, OT={rules.get('ot')}{' (assumed)' if rules.get('assumed') else ''}\n"
        f"Notes: {escape(reasons)}\n"
        f"Rules version: <code>{escape(m.rules_version)}</code>"
    )


@router.message(Command("pending"))
async def cmd_pending(message: Message, ctx: BotContext) -> None:
    if not ctx.is_admin(message.from_user.id if message.from_user else None):
        return
    async with ctx.sessions() as s:
        rows = await repo.pending_mappings(s, limit=8)
    if not rows:
        await message.answer("The review queue is empty ✅")
        return
    for m, mrow in rows:
        await message.answer(
            _mapping_text(m, mrow.title or mrow.external_id, mrow.provider),
            reply_markup=mapping_keyboard(m.id, m.rules_version),
        )


@router.callback_query(MapCb.filter())
async def cb_mapping(query: CallbackQuery, callback_data: MapCb, ctx: BotContext) -> None:
    if not ctx.is_admin(query.from_user.id):
        await query.answer("Admin access required", show_alert=True)
        return
    now = datetime.now(UTC)
    async with ctx.sessions() as s, s.begin():
        current = await s.get(MarketMapping, callback_data.mapping_id)
        if current is None or not current.rules_version.startswith(callback_data.rv):
            await query.answer("Rules have changed — reopen /pending", show_alert=True)
            return
        row = await repo.decide_mapping(
            s, callback_data.mapping_id, callback_data.action == "a", query.from_user.id, "telegram", now
        )
        status = row.status if row else "?"
        if row is not None and status == MappingStatus.REJECTED.value:
            await repo.invalidate_by_markets(s, {row.canonical_market_key}, now)
    await query.answer(f"Status: {status}")
    if isinstance(query.message, Message):
        await query.message.edit_reply_markup(reply_markup=None)
        await query.message.answer(f"Mapping #{callback_data.mapping_id}: <b>{status}</b> (admin {query.from_user.id})")


@router.message(Command("pause"))
async def cmd_pause(message: Message, ctx: BotContext) -> None:
    if not message.from_user or not ctx.is_admin(message.from_user.id):
        return
    async with ctx.sessions() as s, s.begin():
        await repo.set_flag(s, repo.PUBLISHING_PAUSED, "1", message.from_user.id)
    await message.answer("⏸ Signal publishing paused. Scanning continues. Use /resume to publish again.")


@router.message(Command("resume"))
async def cmd_resume(message: Message, ctx: BotContext) -> None:
    if not message.from_user or not ctx.is_admin(message.from_user.id):
        return
    async with ctx.sessions() as s, s.begin():
        await repo.set_flag(s, repo.PUBLISHING_PAUSED, "0", message.from_user.id)
    await message.answer("▶️ Signal publishing resumed.")


@router.message(Command("stats"))
async def cmd_stats(message: Message, ctx: BotContext) -> None:
    if not message.from_user or not ctx.is_admin(message.from_user.id):
        return
    async with ctx.sessions() as s:
        st = await repo.stats(s, datetime.now(UTC) - timedelta(hours=24))
    lines = [
        "📊 <b>Statistics</b>",
        f"Users: {st['users_total']} (active subscriptions: {st['users_active']})",
        f"Notifications sent: {st['alerts_sent_total']} total, {st['alerts_sent_recent']} in the last 24 hours",
        "<b>Last 24 hours</b>",
        f"Shared events (2+ venues): {st['shared_events']}",
        f"Mappings: {st['mappings']}",
        f"Signals/candidates: {st['opportunities']}",
        f"Notifications: {st['outbox']}",
        "Top rejection reasons:",
    ]
    lines += [f"• {reason_en(k)}: {v}" for k, v in st["rejections"].items()]
    await message.answer(escape("\n".join(lines)).replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>"))


@router.message(Command("health"))
async def cmd_health(message: Message, ctx: BotContext) -> None:
    if not message.from_user or not ctx.is_admin(message.from_user.id):
        return
    async with ctx.sessions() as s:
        text = await status_text(ctx.settings, s, datetime.now(UTC), ctx.started)
    await message.answer(text)


@router.message(Command("alias"))
async def cmd_alias(message: Message, command: CommandObject, ctx: BotContext) -> None:
    if not message.from_user or not ctx.is_admin(message.from_user.id):
        return
    parts = (command.args or "").split()
    if len(parts) < 3:
        await message.answer('Usage: /alias nba "LA Lakers" nba:lal  (aliases can contain multiple words)')
        return
    league, team_id, alias = parts[0], parts[-1], " ".join(parts[1:-1]).strip("\"'")
    async with ctx.sessions() as s, s.begin():
        await repo.add_team_alias(s, league, alias, team_id, message.from_user.id)
    await message.answer(f"Alias added: {escape(alias)} → {escape(team_id)}. It will apply on the next discovery run.")


# ---------------------------------------------------------------------------- wiring
COMMANDS = [
    BotCommand(command="signals", description="Active signals"),
    BotCommand(command="budget", description="Budget per combination"),
    BotCommand(command="filters", description="Filters"),
    BotCommand(command="minprofit", description="Minimum profit"),
    BotCommand(command="top", description="Top traders"),
    BotCommand(command="follow", description="Follow a wallet"),
    BotCommand(command="following", description="Followed wallets"),
    BotCommand(command="casinofollow", description="Follow a casino player"),
    BotCommand(command="casinofollowing", description="Followed casino players"),
    BotCommand(command="history", description="Alert history"),
    BotCommand(command="digest", description="Summary of the day"),
    BotCommand(command="premium", description="Premium"),
    BotCommand(command="language", description="English / Polski"),
    BotCommand(command="menu", description="Menu"),
    BotCommand(command="help", description="Help"),
]


def bot_commands() -> list[BotCommand]:
    """The command list in the current language."""
    return [BotCommand(command=c.command, description=tr(c.description)) for c in COMMANDS]


async def publish_commands(bot: Bot) -> None:
    """Command list for everybody, plus the Polish one for Telegram apps set to Polish."""
    await bot.set_my_commands(COMMANDS)
    with use_lang("pl"):
        await bot.set_my_commands(bot_commands(), language_code="pl")


def build_bot(token: str) -> Bot:
    return Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def build_dispatcher(ctx: BotContext) -> Dispatcher:
    dp = Dispatcher()
    dp["ctx"] = ctx
    language = LanguageMiddleware(ctx)
    for observer in (dp.message, dp.callback_query, dp.pre_checkout_query):
        observer.outer_middleware(language)
    dp.include_router(router)
    from polybot.bot.casino import router as casino_router
    from polybot.bot.history import router as history_router
    from polybot.bot.wallets import router as wallets_router

    dp.include_router(wallets_router)
    dp.include_router(casino_router)
    dp.include_router(history_router)
    if ctx.settings.premium_enabled:
        from polybot.bot.premium import router as premium_router

        dp.include_router(premium_router)
    return dp
