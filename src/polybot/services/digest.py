"""Daily summary (US42 #56): best opportunities of the day and results of followed wallets."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polybot.bot.alerts import render_digest
from polybot.bot.i18n import localized
from polybot.data import history_repo, repo, wallets_repo
from polybot.data.tables import Subscription
from polybot.logic.history import Digest, WalletResult, count_by_type
from polybot.services.premium import plan_limits
from polybot.settings import Settings

log = logging.getLogger(__name__)

DAY = timedelta(hours=24)
BEST_SHOWN = 3
WALLETS_SHOWN = 10


class PnlSource(Protocol):
    async def day_pnl(self, wallet: str) -> Decimal | None: ...

    async def aclose(self) -> None: ...


def digest_enabled(sub: Subscription) -> bool:
    return bool((sub.filters or {}).get("digest"))


async def build_digest(
    s: AsyncSession, settings: Settings, sub: Subscription, pnl: dict[str, Decimal | None], now: datetime
) -> Digest:
    """``pnl``: wallet -> result of the day, filled by ``load_pnl`` before the transaction."""
    since = now - DAY
    follows = await wallets_repo.followed_by_chat(s, sub.chat_id)
    best = await history_repo.best_opportunities(
        s,
        sub,
        since,
        now,
        limit=BEST_SHOWN,
        # the free plan limits active signals, so its summary shows only the finished ones
        include_active=plan_limits(settings, sub, now).daily_alerts is None,
    )
    return Digest(
        at=now,
        counts=count_by_type(await history_repo.sent_alerts(s, sub.chat_id, since)),
        best=tuple(best),
        wallets=tuple(WalletResult(f.wallet, f.label, pnl.get(f.wallet)) for f in follows[:WALLETS_SHOWN]),
        more_wallets=max(0, len(follows) - WALLETS_SHOWN),
    )


async def load_pnl(source: PnlSource, wallets: set[str]) -> dict[str, Decimal | None]:
    async def one(wallet: str) -> Decimal | None:
        try:
            return await source.day_pnl(wallet)
        except Exception:  # an unknown result is shown as unknown; the rest of the summary is still useful
            log.warning("no day result for a followed wallet", exc_info=True)
            return None

    order = sorted(wallets)
    return dict(zip(order, await asyncio.gather(*(one(w) for w in order)), strict=True))


async def wallets_of(s: AsyncSession, chat_id: int) -> set[str]:
    return {f.wallet for f in (await wallets_repo.followed_by_chat(s, chat_id))[:WALLETS_SHOWN]}


class DigestService:
    """Sends the summary once a day, after ``digest_hour_utc``, to the chats that asked for it (/digest on)."""

    def __init__(
        self, settings: Settings, sessions: async_sessionmaker[AsyncSession], pnl: PnlSource | None = None
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        if pnl is None:
            from polybot.data.polymarket_users import PolymarketUsersClient

            pnl = PolymarketUsersClient()
        self.pnl = pnl
        self._done: date | None = None
        self._stop = asyncio.Event()

    async def tick(self, now: datetime | None = None) -> int:
        now = now or datetime.now(UTC)
        if now.hour < self.settings.digest_hour_utc or self._done == now.date():
            return 0
        async with self.sessions() as s:
            subs = [x for x in await repo.active_subscriptions(s) if digest_enabled(x)]
            wallets: set[str] = set()
            for sub in subs:
                wallets |= await wallets_of(s, sub.chat_id)
        pnl = await load_pnl(self.pnl, wallets)
        queued = 0
        for sub in subs:
            async with self.sessions() as s, s.begin():
                digest = await build_digest(s, self.settings, sub, pnl, now)
                text = localized(render_digest, digest)(sub.language)
                # the date in the key: a restart in the evening never sends the summary twice
                queued += await repo.enqueue_text(s, [sub.chat_id], text, f"{now:%Y%m%d}", now, kind="digest")
        self._done = now.date()
        return queued

    async def run(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    await self.tick()
                except Exception:
                    log.exception("daily summary failed")
                try:
                    await asyncio.wait_for(self._stop.wait(), 60)
                except TimeoutError:
                    continue
        finally:
            await self.pnl.aclose()

    def stop(self) -> None:
        self._stop.set()
