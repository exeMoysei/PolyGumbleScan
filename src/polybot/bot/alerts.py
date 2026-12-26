"""Texts of the Polymarket-only alerts: new-wallet whales, followed wallets, YES-sum arbitrage, ranking."""

from __future__ import annotations

from decimal import Decimal
from html import escape

from polybot.bot.i18n import tr
from polybot.logic.alerts import ALERT_LABELS
from polybot.logic.casino_alerts import CasinoBet
from polybot.logic.history import Digest
from polybot.logic.money import fmt_money
from polybot.logic.wallets import LeaderRow, WalletHistory, WalletTrade, short_wallet
from polybot.logic.yes_sum import YesSumPlan


def _profile(wallet: str) -> str:
    return f"https://polymarket.com/profile/{wallet}"


def _trade_lines(t: WalletTrade) -> list[str]:
    return [
        f"<b>{escape(t.title)}</b>",
        tr(
            "{side} <b>{outcome}</b>: {amount} ({size} shares @ {price})",
            side=tr(t.side),
            outcome=escape(t.outcome),
            amount=fmt_money(t.usdc, "USDC"),
            size=f"{t.size:,.0f}",
            price=t.price,
        ),
        f'🔗 <a href="{escape(t.url)}">{tr("Market")}</a> · <a href="{_profile(t.wallet)}">{tr("Wallet")}</a> · '
        f"{t.at:%d.%m %H:%M} UTC",
    ]


def render_whale(t: WalletTrade, history: WalletHistory) -> str:
    who = escape(t.name) if t.name and not t.name.lower().startswith("0x") else short_wallet(t.wallet)
    first = (
        tr("first trade {at} UTC", at=f"{history.first_seen:%d.%m %H:%M}")
        if history.first_seen
        else tr("no earlier trades")
    )
    return "\n".join(
        [
            tr("🐋 <b>NEW WALLET, BIG BET</b>"),
            tr(
                "Wallet <code>{wallet}</code> ({who}): {trades} trades so far, {first}",
                wallet=short_wallet(t.wallet),
                who=who,
                trades=history.trades_seen,
                first=first,
            ),
            *_trade_lines(t),
            tr("<i>Information only — new wallets with big bets are sometimes informed, often not.</i>"),
        ]
    )


def render_followed(t: WalletTrade, label: str | None) -> str:
    who = escape(label) if label else short_wallet(t.wallet)
    return "\n".join([tr("👀 <b>FOLLOWED WALLET</b> · {who}", who=who), *_trade_lines(t)])


def render_yes_sum(plan: YesSumPlan, outcomes: int) -> str:
    return "\n".join(
        [
            tr("🧮 <b>POLYMARKET YES SUM &lt; 1</b>"),
            tr(
                "<b>{title}</b> — outcomes: {n}, exactly one pays 1 USDC per share",
                title=escape(plan.event_title),
                n=outcomes,
            ),
            tr("Best asks add up to {total}", total=f"{plan.top_sum:.3f}"),
            tr(
                "Buy <b>{shares}</b> YES shares of every outcome: cost {cost} (fees {fees})",
                shares=f"{plan.shares:f}",
                cost=fmt_money(plan.cost, "USDC"),
                fees=fmt_money(plan.fees),
            ),
            tr(
                "Payout {payout} · profit <b>+{profit}</b> ({roi}%)",
                payout=fmt_money(plan.payout, "USDC"),
                profit=fmt_money(plan.profit),
                roi=f"{plan.roi * 100:.2f}",
            ),
            f'🔗 <a href="{escape(plan.event_url)}">{tr("Event")}</a>',
            tr("<i>Check every outcome's price before buying: the edge disappears if one leg moves.</i>"),
        ]
    )


def _coins(amount: Decimal, usd: Decimal | None, currency: str) -> str:
    """Amount in the token of the bet; for tokens that are not dollars also the value in USD."""
    text = fmt_money(amount, currency)
    return text if usd is None or usd == amount else f"{text} (≈ {fmt_money(usd, 'USD')})"


def render_casino(bet: CasinoBet, label: str | None = None) -> str:
    """Alert text for a large casino stake or win (US10, US33)."""
    is_wallet = bet.player.startswith("0x")
    who = escape(label) if label else escape(short_wallet(bet.player) if is_wallet else bet.player)
    payout = _coins(bet.payout, bet.payout_usd, bet.currency)
    head = tr("🎰 <b>CASINO: BIG WIN</b>") if bet.is_win else tr("🎰 <b>CASINO: BIG BET</b>")
    if bet.is_win:
        mult = f" (x{bet.payout / bet.amount:.2f})" if bet.amount > 0 else ""
        result = tr("won <b>{payout}</b>{mult}", payout=payout, mult=mult)
    elif bet.payout > 0:
        result = tr("got back {payout}", payout=payout)
    else:
        result = tr("lost the stake")
    lines = [head, f"{tr('Player')} <b>{who}</b> · {escape(bet.casino)} · {escape(bet.game)}"]
    if is_wallet:
        lines.append(f"<code>{escape(bet.player)}</code>")
    lines.append(f"{tr('Stake')} {_coins(bet.amount, bet.amount_usd, bet.currency)} · {result}")
    tx = ""
    if bet.tx_hash:
        tx = f' · <a href="https://polygonscan.com/tx/{escape(bet.tx_hash)}">{tr("Transaction")}</a>'
    lines += [f"{bet.at:%d.%m %H:%M} UTC{tx}", tr("<i>Information only — gambling carries a high risk of loss.</i>")]
    return "\n".join(lines)


def render_leaderboard(rows: list[LeaderRow], period: str, sort_by: str) -> str:
    if not rows:
        return tr("The leaderboard is empty right now.")
    by = tr("by profit") if sort_by == "PNL" else tr("by volume")
    lines = [tr("🏆 <b>Polymarket top traders</b> · {period} · {by}", period=tr(period), by=by)]
    for r in rows:
        name = escape(r.name) if r.name and not r.name.lower().startswith("0x") else short_wallet(r.wallet)
        roi = tr(" · {roi}% of volume", roi=f"{r.roi * 100:.1f}") if r.roi is not None else ""
        lines.append(
            f'{r.rank}. <a href="{_profile(r.wallet)}">{name}</a> — PnL {_signed(r.pnl)} USDC, '
            f"{tr('volume')} {fmt_money(r.volume)}{roi}"
        )
    lines.append(tr("Follow one: /follow 0x… (copy the address from the profile link)"))
    return "\n".join(lines)


def render_digest(d: Digest) -> str:
    """Summary of the last 24 hours (US42)."""
    counts = ", ".join(f"{tr(ALERT_LABELS[a])}: {n}" for a, n in d.counts.items())
    lines = [
        tr("🗓 <b>Your day</b> · {at} UTC, last 24 hours", at=f"{d.at:%d.%m %H:%M}"),
        tr("Alerts: {n}", n=sum(d.counts.values())) + (f" ({escape(counts)})" if counts else ""),
        "",
        tr("<b>Best opportunities</b>"),
    ]
    for o in d.best:
        state = tr("still active, /signals") if o.active else tr("finished")
        lines.append(
            f"• {escape(o.title)}: <b>{_signed(o.min_profit)} {escape(o.currency)}</b> ({o.roi * 100:.2f}%) · {state}"
        )
    if not d.best:
        lines.append(tr("None for your budget and filters."))
    lines += ["", tr("<b>Followed wallets</b> (Polymarket result of the day)")]
    for w in d.wallets:
        name = escape(w.label) if w.label else short_wallet(w.wallet)
        result = tr("no data") if w.change is None else f"<b>{_signed(w.change)} USDC</b>"
        lines.append(f'• <a href="{_profile(w.wallet)}">{name}</a>: {result}')
    if d.more_wallets:
        lines.append(tr("… and {n} more: /following", n=d.more_wallets))
    if not d.wallets:
        lines.append(tr("None yet. Add one: /follow 0x…"))
    return "\n".join(lines)


def _signed(v: Decimal) -> str:
    s = fmt_money(v)
    return s if v < 0 else f"+{s}"
