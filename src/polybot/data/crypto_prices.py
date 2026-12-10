"""Crypto prices on exchanges (backlog "price differences between cryptocurrencies": sprint 9, US26–US28,
issues #40–#42, owner: Artem Vozniak) — not wired into the app yet.

Done: best bid/ask from the public APIs of Binance and OKX (no API key needed).
Still to do: DEX quotes (Jupiter / 0x), CoinGecko as a reference price, withdrawal fees.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from polybot.data.http import HttpClient, HttpError
from polybot.logic.crypto_arbitrage import Ticker

log = logging.getLogger(__name__)

BASE_URLS = {"binance": "https://api.binance.com", "okx": "https://www.okx.com"}
# Basic spot taker fee of a regular account (an assumption: it depends on the user's level).
TAKER_FEES = {"binance": Decimal("0.001"), "okx": Decimal("0.001")}


def parse_binance(payload: dict[str, Any], symbol: str, at: datetime) -> Ticker:
    """Answer of GET /api/v3/ticker/bookTicker."""
    return Ticker(
        exchange="binance",
        symbol=symbol,
        bid=Decimal(payload["bidPrice"]),
        ask=Decimal(payload["askPrice"]),
        bid_size=Decimal(payload["bidQty"]),
        ask_size=Decimal(payload["askQty"]),
        at=at,
        taker_fee=TAKER_FEES["binance"],
    )


def parse_okx(payload: dict[str, Any], symbol: str, at: datetime) -> Ticker:
    """Answer of GET /api/v5/market/ticker (the ticker is the first element of ``data``)."""
    row = payload["data"][0]
    return Ticker(
        exchange="okx",
        symbol=symbol,
        bid=Decimal(row["bidPx"]),
        ask=Decimal(row["askPx"]),
        bid_size=Decimal(row["bidSz"]),
        ask_size=Decimal(row["askSz"]),
        at=at,
        taker_fee=TAKER_FEES["okx"],
    )


async def _fetch_one(client: HttpClient, exchange: str, symbol: str) -> Ticker | None:
    """One ticker, or None when the exchange does not answer or sends unexpected data."""
    try:
        if exchange == "binance":
            # Binance writes the pair as BTCUSDT
            payload = await client.get_json("/api/v3/ticker/bookTicker", {"symbol": symbol.replace("/", "")})
            return parse_binance(payload, symbol, datetime.now(UTC))
        # OKX writes the pair as BTC-USDT
        payload = await client.get_json("/api/v5/market/ticker", {"instId": symbol.replace("/", "-")})
        return parse_okx(payload, symbol, datetime.now(UTC))
    except (HttpError, KeyError, IndexError, ValueError, ArithmeticError) as exc:
        log.warning("no ticker from %s for %s: %s", exchange, symbol, exc)
        return None


async def fetch_tickers(exchanges: list[str], symbols: list[str]) -> list[Ticker]:
    """Best bid/ask per exchange and symbol ("BTC/USDT"). Failed requests are skipped."""
    unknown = set(exchanges) - set(BASE_URLS)
    if unknown:
        raise ValueError(f"unsupported exchanges: {sorted(unknown)}")
    clients = {name: HttpClient(BASE_URLS[name]) for name in exchanges}
    try:
        # all requests run at the same time, the results keep the order of the arguments
        results = await asyncio.gather(
            *(_fetch_one(clients[name], name, symbol) for name in exchanges for symbol in symbols)
        )
    finally:
        for client in clients.values():
            await client.aclose()
    return [ticker for ticker in results if ticker is not None]


async def withdrawal_fee(exchange: str, asset: str, network: str) -> Decimal | None:
    """Cost of moving ``asset`` out of ``exchange`` on ``network``; None when unknown."""
    raise NotImplementedError("crypto arbitrage, sprint 9")
