"""On-chain casino source (US32 #46) against a fake JSON-RPC node on TEST DATA logs (no network)."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from polybot.data.casino import GAMES, OnChainCasinoSource, RpcError, parse_roll
from polybot.data.http import HttpError

FIX = json.loads((Path(__file__).parent.parent / "fixtures" / "casino_betswirl_logs.json").read_text())
LATEST_AT = datetime.fromtimestamp(FIX["latest_timestamp"], tz=UTC)
LATEST = int(FIX["latest_block"], 16) - 5  # five confirmations
D = Decimal
URL = "https://rpc.example.invalid/polygon/SECRETKEY"


class Node:
    """A node with 2-second blocks."""

    def __init__(self, error: str | None = None, status: int = 200) -> None:
        self.calls: list[tuple[str, list[Any]]] = []
        self.error, self.status = error, status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == URL
        body = json.loads(request.content)
        method, params = body["method"], body["params"]
        self.calls.append((method, params))
        if self.status != 200:
            return httpx.Response(self.status, text="denied")
        if self.error:
            return httpx.Response(
                200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32005, "message": self.error}}
            )
        result: Any
        if method == "eth_blockNumber":
            result = FIX["latest_block"]
        elif method == "eth_getBlockByNumber":
            at = LATEST_AT - timedelta(seconds=2 * (LATEST - int(params[0], 16)))
            result = {"timestamp": hex(int(at.timestamp()))}
        else:
            q = params[0]
            lo, hi, topics = int(q["fromBlock"], 16), int(q["toBlock"], 16), q["topics"]
            result = [
                r
                for r in FIX["logs"]
                if lo <= int(r["blockNumber"], 16) <= hi
                and r["address"] in q["address"]
                and r["topics"][0] in topics[0]
                and (len(topics) < 3 or r["topics"][2] == topics[2])
            ]
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})


def source(node: Node, **kw: Any) -> OnChainCasinoSource:
    return OnChainCasinoSource(URL, transport=httpx.MockTransport(node), **kw)


async def test_recent_bets_are_decoded() -> None:
    src = source(Node())
    bets = await src.recent_bets(LATEST_AT - timedelta(minutes=10))
    await src.aclose()
    assert [(b.game, b.amount, b.payout, b.currency) for b in bets] == [
        ("dice", D(12000), D(24000), "USDC"),
        ("coin toss", D(50000), D(0), "POL"),
        ("roulette", D(25), D(900), "USDC"),
        ("keno", D(5), D(0), "USDC"),
    ]  # the bet in an unknown token is skipped: its decimals are not guessed
    assert bets[0].usd_rate == 1 and bets[1].usd_rate is None
    assert bets[0].player == "0x" + "1" * 40 and bets[0].is_win and not bets[1].is_win
    assert bets[0].at == LATEST_AT - timedelta(seconds=200)  # time sent with the log
    assert bets[1].at == LATEST_AT - timedelta(seconds=2 * (LATEST - 1950))  # time read from the block


async def test_since_player_filter_and_block_ranges() -> None:
    node = Node()
    src = source(node, max_block_range=100)
    assert [b.game for b in await src.recent_bets(LATEST_AT - timedelta(seconds=90))] == ["roulette", "keno"]
    ranges = [(int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)) for m, p in node.calls if m == "eth_getLogs"]
    assert all(hi - lo < 100 for lo, hi in ranges) and ranges[-1][1] == LATEST
    mine = await src.player_bets("0x" + "2" * 40, LATEST_AT - timedelta(minutes=10))
    assert [b.game for b in mine] == ["coin toss", "roulette"]
    assert await src.recent_bets(LATEST_AT + timedelta(minutes=1)) == []
    await src.aclose()


async def test_errors_never_show_the_rpc_key() -> None:
    src = source(Node(error="query returned more than 10000 results"))
    with pytest.raises(RpcError, match="10000 results"):
        await src.recent_bets(LATEST_AT - timedelta(minutes=10))
    denied = source(Node(status=403))
    with pytest.raises(HttpError) as exc:
        await denied.recent_bets(LATEST_AT - timedelta(minutes=10))
    assert "SECRETKEY" not in str(exc.value) and "polygon-rpc" in str(exc.value)


def test_other_and_removed_logs_are_ignored() -> None:
    row = FIX["logs"][0]
    assert parse_roll(row, LATEST_AT) is not None
    assert parse_roll({**row, "removed": True}, LATEST_AT) is None
    assert parse_roll({**row, "address": "0x" + "0" * 40}, LATEST_AT) is None
    assert parse_roll({**row, "topics": row["topics"][:1]}, LATEST_AT) is None
    assert len({g.topic for g in GAMES.values()}) == 5
