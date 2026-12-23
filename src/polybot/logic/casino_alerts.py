"""Casino alert rules (US10 #10, then US32–US34 #46–#48 in sprint 11,
owner: Mikhailo Ivanyshyn).

Pure functions only (no network): they decide which casino bets are worth an alert. The data source
(``polybot.data.casino``) is chosen and filled in sprint 11 (US32, #46); these rules do not depend on it.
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

    @property
    def is_win(self) -> bool:
        return self.payout > self.amount


@dataclass(frozen=True, slots=True)
class CasinoRule:
    min_bet: Decimal = Decimal("10000")  # alert on a stake of at least this much …
    min_win: Decimal = Decimal("25000")  # … or a payout of at least this much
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
    return bet.amount >= rule.min_bet or bet.payout >= rule.min_win


def bet_key(bet: CasinoBet) -> str:
    """Identity of a bet for de-duplication: the tx hash, or the bet's own fields when there is none."""
    if bet.tx_hash:
        return bet.tx_hash.lower()
    return f"{bet.casino}|{_norm_player(bet.player)}|{bet.game}|{bet.amount}|{bet.at.isoformat()}"


def bet_size(bet: CasinoBet) -> Decimal:
    """What makes a bet 'big' for sorting: the larger of the stake and the payout."""
    return max(bet.amount, bet.payout)


def alerts_for(bets: Iterable[CasinoBet], rule: CasinoRule) -> list[CasinoBet]:
    """Bets that should become alerts, biggest first, without duplicates (same tx hash)."""
    seen: set[str] = set()
    picked: list[CasinoBet] = []
    for bet in bets:
        key = bet_key(bet)
        if key in seen or not is_big_bet(bet, rule):
            continue
        seen.add(key)
        picked.append(bet)
    return sorted(picked, key=lambda b: (bet_size(b), b.at), reverse=True)
