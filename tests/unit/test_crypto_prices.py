from datetime import UTC, datetime
from decimal import Decimal

import pytest
import respx

from polybot.data.crypto_prices import fetch_tickers, parse_binance, parse_okx

AT = datetime(2026, 12, 10, tzinfo=UTC)
BINANCE = {"symbol": "BTCUSDT", "bidPrice": "100.10", "bidQty": "2", "askPrice": "100.20", "askQty": "3"}
OKX = {"code": "0", "data": [{"bidPx": "100.30", "bidSz": "1", "askPx": "100.40", "askSz": "4"}]}


def test_parse_binance() -> None:
    ticker = parse_binance(BINANCE, "BTC/USDT", AT)
    assert (ticker.bid, ticker.ask) == (Decimal("100.10"), Decimal("100.20"))
    assert (ticker.bid_size, ticker.ask_size) == (Decimal("2"), Decimal("3"))


def test_parse_okx() -> None:
    ticker = parse_okx(OKX, "BTC/USDT", AT)
    assert (ticker.exchange, ticker.bid, ticker.ask) == ("okx", Decimal("100.30"), Decimal("100.40"))


@respx.mock
async def test_fetch_tickers_from_both_exchanges() -> None:
    respx.get("https://api.binance.com/api/v3/ticker/bookTicker", params={"symbol": "BTCUSDT"}).respond(json=BINANCE)
    respx.get("https://www.okx.com/api/v5/market/ticker", params={"instId": "BTC-USDT"}).respond(json=OKX)
    tickers = await fetch_tickers(["binance", "okx"], ["BTC/USDT"])
    assert [t.exchange for t in tickers] == ["binance", "okx"]


@respx.mock
async def test_broken_exchange_is_skipped() -> None:
    respx.get("https://api.binance.com/api/v3/ticker/bookTicker").respond(json=BINANCE)
    respx.get("https://www.okx.com/api/v5/market/ticker").respond(json={"code": "51001", "data": []})
    tickers = await fetch_tickers(["binance", "okx"], ["BTC/USDT"])
    assert [t.exchange for t in tickers] == ["binance"]


async def test_unknown_exchange_raises() -> None:
    with pytest.raises(ValueError):
        await fetch_tickers(["nope"], ["BTC/USDT"])
