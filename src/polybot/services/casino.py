"""Casino player alerts (US33 #47, US34 #48): poll settled on-chain bets and queue alerts."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polybot.bot.alerts import render_casino
from polybot.bot.i18n import localized
from polybot.data import players_repo, repo, wallets_repo
from polybot.data.casino import CasinoSource, OnChainCasinoSource
from polybot.logic.alerts import AlertType
from polybot.logic.casino_alerts import CasinoBet, CasinoRule, audience, bet_key, bet_size
from polybot.services.health import CASINO, record_run
from polybot.settings import Settings

log = logging.getLogger(__name__)

PriceFn = Callable[[str], Awaitable[Decimal | None]]  # token symbol -> USD, None = unknown

FIRST_LOOKBACK = timedelta(minutes=10)
OVERLAP = timedelta(minutes=2)  # polls overlap, so a late node never hides a bet; duplicates are filtered
MAX_LOOKBACK = timedelta(hours=1)  # after a longer outage old bets are no longer news
PRICE_TTL = timedelta(minutes=10)
PRICED_SYMBOLS = {"POL": "POL/USDT"}  # tokens with an exchange price; every other token stays "unknown"


async def exchange_price(symbol: str) -> Decimal | None:
    """Best bid on Binance or OKX (USDT counted as USD); None when the token is not listed or nobody answers."""
    pair = PRICED_SYMBOLS.get(symbol)
    if pair is None:
        return None
    from polybot.data.crypto_prices import fetch_tickers

    tickers = await fetch_tickers(["binance", "okx"], [pair])
    return min((t.bid for t in tickers if t.bid > 0), default=None)


class CasinoWatcher:
    def __init__(
        self,
        settings: Settings,
        sessions: async_sessionmaker[AsyncSession],
        source: CasinoSource | None = None,
        price: PriceFn = exchange_price,
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        if source is None and settings.casino_rpc_url is not None:
            source = OnChainCasinoSource(
                settings.casino_rpc_url.get_secret_value(), max_block_range=settings.casino_max_block_range
            )
        self.source = source
        self.price = price
        self.rule = CasinoRule(settings.casino_min_bet_usd, settings.casino_min_win_usd)
        self._prices: dict[str, tuple[datetime, Decimal | None]] = {}
        self._last_ok: datetime | None = None
        self._stop = asyncio.Event()

    async def _priced(self, bet: CasinoBet, now: datetime) -> CasinoBet:
        if bet.usd_rate is not None:
            return bet
        cached = self._prices.get(bet.currency)
        if cached is None or now - cached[0] >= PRICE_TTL:
            cached = (now, await self.price(bet.currency))
            self._prices[bet.currency] = cached
        return replace(bet, usd_rate=cached[1])

    def _since(self, now: datetime) -> datetime:
        if self._last_ok is None:
            return now - FIRST_LOOKBACK
        return max(self._last_ok - OVERLAP, now - MAX_LOOKBACK)

    async def check(self, now: datetime | None = None) -> int:
        """One poll. Returns the number of queued alerts."""
        if self.source is None:
            return 0
        now = now or datetime.now(UTC)
        bets = [await self._priced(b, now) for b in await self.source.recent_bets(self._since(now))]
        async with self.sessions() as s:
            subs = {x.chat_id: x for x in wallets_repo.recipients(await repo.active_subscriptions(s), AlertType.CASINO)}
            follows = await players_repo.follows(s)
        queued = 0
        for bet in sorted(bets, key=bet_size, reverse=True):  # with a daily limit the biggest bets go first
            chats = audience(bet, self.rule, subs, follows)
            if not chats:
                continue
            key = bet_key(bet)
            async with self.sessions() as s, s.begin():
                if not await wallets_repo.claim_new(s, [f"casino:{key}"], now):
                    continue
                for chat_id, label in chats.items():
                    queued += await wallets_repo.send_alert(
                        s,
                        [subs[chat_id]],
                        "casino",
                        AlertType.CASINO,
                        localized(render_casino, bet, label),
                        key,
                        now,
                        self.settings.free_alert_limit(),
                    )
        self._last_ok = now
        return queued

    async def run(self) -> None:
        if self.source is None:
            log.info("POLYBOT_CASINO_RPC_URL is not set: casino alerts are off")
            return
        try:
            while not self._stop.is_set():
                try:
                    await self.check()
                except Exception as exc:  # one failing RPC call must not stop the watcher
                    log.exception("casino watcher failed")
                    await record_run(self.sessions, CASINO, self.settings.casino_interval_s, exc)
                else:
                    await record_run(self.sessions, CASINO, self.settings.casino_interval_s)
                try:
                    await asyncio.wait_for(self._stop.wait(), self.settings.casino_interval_s)
                except TimeoutError:
                    continue
        finally:
            await self.source.aclose()

    def stop(self) -> None:
        self._stop.set()
