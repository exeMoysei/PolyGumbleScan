"""Pure rendering of opportunity cards (Telegram HTML)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from html import escape
from typing import Any

from polybot.bot.i18n import tr
from polybot.logic.money import fmt_money

REASONS_EN = {
    "limits_unknown": "venue limits are unknown",
    "aggregator_freshness": "price freshness is confirmed only by the aggregator",
    "rules_assumed": "sportsbook rules are assumed — verify them",
    "fee_assumed": "the venue does not publish its fee; an assumed fee is used",
    "venue_cuts_limits": "users report cut stakes or odds at this venue",
    "venue_voids_wins": "users report voided winning bets at this venue",
    "venue_slow_withdrawal": "users report long verification and slow withdrawals at this venue",
    "venue_fast_line": "sharp line that moves first — re-check the other prices",
    "venue_scam_reports": "users report unpaid withdrawals at this venue",
    "exceptional_loss_possible": "a cancellation or postponement may cause a loss",
    "exceptional_unknown": "cancellation or postponement settlement is unknown",
    "no_longer_profitable": "the opportunity is no longer profitable",
    "quote_missing": "quote is unavailable",
    "quote_stale": "quote has expired",
    "quote_not_open": "market is closed or suspended",
    "event_started": "event has started",
    "negative_pnl": "negative P&L",
    "below_threshold": "profit is below the threshold",
    "no_edge_top_of_book": "no edge at the best prices",
    "fx_stale": "exchange rate has expired",
    "fx_missing": "exchange rate is unavailable",
    "solver_limit": "solver evaluation limit exceeded",
    "mapping_invalidated": "market approval or settlement rules have changed",
    "superseded": "a newer revision is available",
    "ttl": "quote has expired",
}
POLICY_EN = {
    "win": "win",
    "lose": "loss",
    "refund": "stake refunded (fees are not refunded)",
    "half": "50/50 settlement",
    "no_wins": "NO wins",
    "carry": "position carries over to the rescheduled event",
    "unknown": "❓ unknown",
}
SPORT_ICON = {"nba": "🏀", "nfl": "🏈", "nhl": "🏒", "mlb": "⚾", "epl": "⚽"}
PERIOD_EN = {"full_game": "full game (including overtime)", "regulation": "regulation time"}
MARKET_EN = {"moneyline": "Winner", "match_result": "Match result (1X2)", "total": "Total"}
ROUTE_EN = {
    "prediction_prediction": "prediction ↔ prediction",
    "prediction_sportsbook": "prediction ↔ sportsbook",
    "sportsbook_sportsbook": "sportsbook ↔ sportsbook",
}


def reason_en(code: str) -> str:
    base, _, venue = code.partition(":")
    if base not in REASONS_EN:
        return code
    text = tr(REASONS_EN[base])
    return f"{text} ({venue})" if base.startswith("venue_") and venue else text


def english_label(label: str) -> str:
    """Outcome and scenario labels are stored in English; team names stay as they are."""
    for prefix in ("Win: ", "NOT "):
        if label.startswith(prefix):
            return tr(prefix) + label.removeprefix(prefix)
    return tr(label.removesuffix(" (refund)")) + (tr(" (refund)") if label.endswith(" (refund)") else "")


def _signed(v: Decimal) -> str:
    s = fmt_money(v)
    return s if v < 0 else f"+{s}"


def _t(iso: str, fmt: str = "%d.%m %H:%M") -> str:
    return datetime.fromisoformat(iso).strftime(fmt) + " UTC"


def render_card(p: dict[str, Any], *, header: str | None = None) -> str:
    ccy = p["currency"]
    signal = p["verdict"] == "signal"
    title = header or (tr("✅ <b>SIGNAL</b>") if signal else tr("🟡 <b>CANDIDATE</b> (risk flagged)"))
    ev = p["event"]
    lines = [
        f"{title} · {tr(ROUTE_EN.get(p['route'], p['route']))}",
        f"{SPORT_ICON.get(ev['league'], '🎯')} <b>{escape(ev['league'].upper())}</b> · {escape(ev['title'])}",
        f"🕒 Start: {_t(ev['start_at'])} · {tr(MARKET_EN.get(p['market_type'], p['market_type']))}, "
        f"{tr(PERIOD_EN.get(p['period'], p['period']))}",
        "",
        tr("<b>Bets</b> (budget {budget}):", budget=fmt_money(Decimal(p["budget"]), ccy)),
    ]
    for i, leg in enumerate(p["legs"], start=1):
        size, avg, best = Decimal(leg["size"]), Decimal(leg["avg_price"]), Decimal(leg["best_price"])
        avail = leg.get("available")
        avail_s = (
            tr("available {size}", size=f"{Decimal(avail):,.0f}".replace(",", " "))
            if avail is not None
            else tr("limit: unknown")
        )
        lines.append(f"{i}) <b>{escape(leg['venue']['name'])}</b> — {escape(english_label(leg['selection']['label']))}")
        if leg["is_prediction"]:
            fee = Decimal(leg["fee"] or "0")
            fee_s = tr(", fee {fee}", fee=fmt_money(fee)) if fee else ""
            lines.append(
                tr(
                    "   buy {size} contracts at avg. {avg} (best {best}){fee} = <b>{cost}</b> · {available}",
                    size=f"{size:f}",
                    avg=f"{avg:.4f}",
                    best=best,
                    fee=fee_s,
                    cost=fmt_money(Decimal(leg["cost"]), ccy),
                    available=avail_s,
                )
            )
        else:
            stake = fmt_money(size, leg["currency"])
            lines.append(
                tr("   stake <b>{stake}</b> @ {best} · {available}", stake=stake, best=best, available=avail_s)
            )
        if leg.get("payout_win"):
            lines.append(tr("   winning payout: {payout}", payout=fmt_money(Decimal(leg["payout_win"]), ccy)))
    lines += ["", tr("<b>P&amp;L by scenario:</b>")]
    regular = [x for x in p["pnl"] if x["kind"] == "regular"]
    exceptional = [x for x in p["pnl"] if x["kind"] == "exceptional"]
    for x in regular:
        lines.append(f"• {escape(english_label(x['label']))}: <b>{_signed(Decimal(x['value']))}</b>")
    if exceptional:
        lines.append(tr("<i>Exceptions:</i>"))
        for x in exceptional:
            v = tr("❓ unknown") if x["value"] is None else _signed(Decimal(x["value"]))
            lines.append(f"• {escape(english_label(x['label']))}: {v}")
    lines += [
        "",
        tr(
            "💰 Min. P&amp;L: <b>{profit}</b> · ROI {roi}% · invested {cost}",
            profit=f"{_signed(Decimal(p['min_profit']))} {ccy}",
            roi=f"{Decimal(p['roi']) * 100:.2f}",
            cost=fmt_money(Decimal(p["total_cost"]), ccy),
        ),
    ]
    if p.get("reasons"):
        lines.append("⚠️ " + escape("; ".join(reason_en(r) for r in p["reasons"])))
    links = " · ".join(
        f'<a href="{escape(leg["url"])}">{escape(leg["venue"]["name"])}</a>' for leg in p["legs"] if leg.get("url")
    )
    lines.append(
        tr(
            "📸 Snapshot: {taken} · expires {expires} · rev. {rev}",
            taken=_t(p["snapshot_at"], "%H:%M:%S"),
            expires=_t(p["expires_at"], "%H:%M:%S"),
            rev=p.get("revision", 1),
        )
    )
    if links:
        lines.append(f"🔗 {links}")
    lines.append(tr("<i>Place bets yourself. Verify the price and limit before placing a bet.</i>"))
    return "\n".join(lines)


def render_rules(p: dict[str, Any]) -> str:
    lines = [tr("📜 <b>Settlement rules by leg</b>")]

    def policy(code: str) -> str:
        return tr(POLICY_EN[code]) if code in POLICY_EN else code

    for leg in p["legs"]:
        r = leg["rules"]
        ot = tr({True: "yes", False: "no", None: "unknown"}[r.get("ot")])
        lines += [
            f"\n<b>{escape(leg['venue']['name'])}</b> — {escape(english_label(leg['selection']['label']))}"
            + (tr(" <i>(assumed rules — verify)</i>") if r.get("assumed") else ""),
            tr("• cancellation: {policy}", policy=policy(r["cancel"])),
            tr("• postponement: {policy}", policy=policy(r["postpone"])),
            tr("• draw (if no draw selection): {policy}", policy=policy(r["draw"])),
            tr("• overtime included: {answer}", answer=ot),
        ]
        if leg.get("rules_url"):
            lines.append(f'• <a href="{escape(leg["rules_url"])}">{tr("rules source")}</a>')
        lines.append(tr("• rules version: <code>{version}</code>", version=escape(leg["rules_version"])))
    return "\n".join(lines)


def render_closed(p: dict[str, Any], reasons: list[str]) -> str:
    ev = p["event"]
    why = "; ".join(reason_en(r) for r in reasons) or reason_en("no_longer_profitable")
    return tr(
        "❌ <b>Signal closed</b> · {title}\nReason: {reason}\nLast revision: {rev}",
        title=escape(ev["title"]),
        reason=escape(why),
        rev=p.get("revision", 1),
    )
