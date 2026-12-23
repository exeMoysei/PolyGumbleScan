"""Casino alert rules (US10 #10, US33 #47, US34 #48; owner: Mikhailo Ivanyshyn).

Pure functions only (no network): they decide which casino bets are worth an alert and who should get it. Thresholds
are in US dollars, because casino bets are placed in many tokens. A bet in a token without a known price never
becomes an alert: its value is unknown and is not guessed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CasinoBet:
    casino: str  # e.g. a contract address or a casino id
    player: str  # wallet address or public nickname
    game: str
    amount: Decimal  # stake, in ``currency``
    payout: Decimal  # 0 when the bet lost
    currency: str
    at: datetime  # UTC
    tx_hash: str | None = None
    log_index: int | None = None  # position in the block: one transaction can settle several bets
    usd_rate: Decimal | None = None  # price of one unit of ``currency`` in USD; None = unknown

    @property
    def amount_usd(self) -> Decimal | None:
        return None if self.usd_rate is None else self.amount * self.usd_rate

    @property
    def payout_usd(self) -> Decimal | None:
        return None if self.usd_rate is None else self.payout * self.usd_rate

    @property
    def is_win(self) -> bool:
        return self.payout > self.amount


@dataclass(frozen=True, slots=True)
class CasinoRule:
    min_bet: Decimal = Decimal("10000")  # USD: alert on a stake of at least this much …
    min_win: Decimal = Decimal("25000")  # USD: … or a winning payout of at least this much
    watched_players: frozenset[str] = frozenset()  # empty = everybody


def _norm_player(player: str) -> str:
    """Wallet addresses are compared without letter case (0xAbC… == 0xabc…); nicknames too."""
    return player.strip().lower()


def is_watched(player: str, rule: CasinoRule) -> bool:
    """An empty watch list means every player is watched."""
    if not rule.watched_players:
        return True
    return _norm_player(player) in {_norm_player(p) for p in rule.watched_players}


def is_big_bet(bet: CasinoBet, rule: CasinoRule) -> bool:
    """True when the bet is large enough (stake or payout) and the player is watched."""
    if not is_watched(bet.player, rule):
        return False
    stake, payout = bet.amount_usd, bet.payout_usd
    if stake is None or payout is None:
        return False
    return stake >= rule.min_bet or (bet.is_win and payout >= rule.min_win)


def bet_key(bet: CasinoBet) -> str:
    """Identity of a bet: transaction + log position, or the bet's own fields when there is no transaction."""
    if bet.tx_hash:
        return bet.tx_hash.lower() + (f":{bet.log_index}" if bet.log_index is not None else "")
    return f"{bet.casino}|{_norm_player(bet.player)}|{bet.game}|{bet.amount}|{bet.at.isoformat()}"


def bet_size(bet: CasinoBet) -> Decimal:
    """What makes a bet 'big' for sorting: the larger of the stake and the payout, in USD."""
    return max(bet.amount_usd or Decimal(0), bet.payout_usd or Decimal(0))


def alerts_for(bets: Iterable[CasinoBet], rule: CasinoRule) -> list[CasinoBet]:
    """Bets that should become alerts, biggest first, without duplicates."""
    seen: set[str] = set()
    picked: list[CasinoBet] = []
    for bet in bets:
        key = bet_key(bet)
        if key in seen or not is_big_bet(bet, rule):
            continue
        seen.add(key)
        picked.append(bet)
    return sorted(picked, key=lambda b: (bet_size(b), b.at), reverse=True)


@dataclass(frozen=True, slots=True)
class PlayerFollow:
    """One entry of a chat's list of casino players (US34)."""

    chat_id: int
    player: str
    min_usd: Decimal
    label: str | None = None


def audience(
    bet: CasinoBet, rule: CasinoRule, chats: Iterable[int], follows: Iterable[PlayerFollow]
) -> dict[int, str | None]:
    """Chats that should get this bet, with the label each chat gave the player.

    A chat that follows at least one player hears only about its own players, from its own minimum. A chat without
    a list hears about every big bet (``rule``).
    """
    by_chat: dict[int, list[PlayerFollow]] = {}
    for f in follows:
        by_chat.setdefault(f.chat_id, []).append(f)
    big = is_big_bet(bet, rule)
    value = bet_size(bet)
    out: dict[int, str | None] = {}
    for chat in chats:
        own = by_chat.get(chat)
        if own is None:
            if big:
                out[chat] = None
            continue
        match = next((f for f in own if _norm_player(f.player) == _norm_player(bet.player)), None)
        if match is not None and bet.usd_rate is not None and value >= match.min_usd:
            out[chat] = match.label
    return out
