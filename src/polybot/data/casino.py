"""On-chain casino bets (US32 #46, owner: Mikhailo Ivanyshyn).

Large crypto casinos (Stake, Rollbit, BC.Game) publish no API of other players' bets and forbid scraping. BetSwirl
settles every bet in a smart contract, so its bets are public ``Roll`` events on Polygon, read here through any
standard JSON-RPC node (``eth_getLogs``).

Addresses and event layouts come from the official SDK, npm ``@betswirl/sdk-core`` 0.1.27 (``casinoChainById[137]``
and the game ABIs). Every ``Roll`` event has the same outline, only the types of the game input and of the drawn
numbers differ, which is why each game has its own topic:

    Roll(uint256 indexed id, address indexed receiver, address indexed token,
         uint256 totalBetAmount, <game input>, <type>[] rolled, uint256 payout)

In ``data`` the words are: 0 = stake, 1 = game input, 2 = offset of ``rolled``, 3 = payout.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

import httpx

from polybot.data.http import HttpClient
from polybot.logic.casino_alerts import CasinoBet

log = logging.getLogger(__name__)

CASINO = "BetSwirl"


@dataclass(frozen=True, slots=True)
class Game:
    name: str
    topic: str  # keccak256 of the game's Roll event signature


# contract address on Polygon (lower case) -> game
GAMES: dict[str, Game] = {
    "0xaa4d2931a9fe14c3dec8ac3f12923cbb535c0e5f": Game(
        "dice", "0xd6cf56d3b0939fb8f087d4d20c20712fbdc90e0499c65933b4e60d8eef4a33d6"
    ),
    "0xc3dff2489f8241729b824e23ed01f986fcdf8ec3": Game(
        "coin toss", "0x6578851016b5f7583e0b6ecce861748091bfb929ef64a592e7cdf15552aaa750"
    ),
    "0x6678e3b4ab2a8c8cdd068f132c21293ccbda33cb": Game(
        "roulette", "0xf46cf755c738539a65d938dd4f8e259494c506f526922e16868e996ec4ae48f4"
    ),
    "0xc3428e4feb5c770db51dcb9b1c08223b10994a89": Game(
        "keno", "0x8ae671a39da1afafbc3ba9fcdb88ad78f83aca08115f73629e57d1bed956de31"
    ),
    # one contract serves both weighted games
    "0xdec2a4f75c5fae4a09c83975681ce1dd1dff764b": Game(
        "wheel / plinko", "0x3e72f8f1b3dd1d1d4bfc06c895f25e9b90ebd06b7d693971b83a37144d013a18"
    ),
}


@dataclass(frozen=True, slots=True)
class Token:
    symbol: str
    decimals: int
    stable: bool = False  # pegged to the US dollar


# token address on Polygon (lower case) -> token. The address decides: a symbol can be faked, an address cannot.
TOKENS: dict[str, Token] = {
    "0x0000000000000000000000000000000000000000": Token("POL", 18),
    "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": Token("USDC", 6, stable=True),
    "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": Token("USDC.e", 6, stable=True),
    "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": Token("USDT", 6, stable=True),
    "0x94025780a1ab58868d9b2dbbb775f44b32e8e6e5": Token("BETS", 18),
}


class CasinoSource(Protocol):
    """What the alert logic needs from any casino data source."""

    async def recent_bets(self, since: datetime) -> list[CasinoBet]: ...

    async def player_bets(self, player: str, since: datetime) -> list[CasinoBet]: ...

    async def aclose(self) -> None: ...


class RpcError(RuntimeError):
    """The node answered with a JSON-RPC error."""


def _address(topic: str) -> str:
    return "0x" + topic[-40:].lower()


def parse_roll(row: dict[str, Any], at: datetime) -> CasinoBet | None:
    """One ``eth_getLogs`` row -> bet. None for other events, unknown tokens and logs removed by a reorg."""
    topics = [str(t).lower() for t in row.get("topics") or []]
    game = GAMES.get(str(row.get("address") or "").lower())
    if row.get("removed") or game is None or len(topics) != 4 or topics[0] != game.topic:
        return None
    token = TOKENS.get(_address(topics[3]))
    data = str(row.get("data") or "")[2:]
    if token is None or len(data) < 4 * 64:
        log.info("casino log skipped", extra={"tx": row.get("transactionHash"), "token": _address(topics[3])})
        return None
    unit = Decimal(1).scaleb(-token.decimals)
    return CasinoBet(
        casino=CASINO,
        player=_address(topics[2]),
        game=game.name,
        amount=int(data[0:64], 16) * unit,
        payout=int(data[192:256], 16) * unit,
        currency=token.symbol,
        at=at,
        tx_hash=str(row["transactionHash"]).lower(),
        log_index=int(str(row["logIndex"]), 16),
        usd_rate=Decimal(1) if token.stable else None,
    )


class OnChainCasinoSource:
    """Reads settled bets of the BetSwirl contracts from a Polygon JSON-RPC node."""

    def __init__(
        self,
        rpc_url: str,
        *,
        max_block_range: int = 1000,
        confirmations: int = 5,
        max_lookback_blocks: int = 20_000,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url = rpc_url  # may contain an API key: never log it
        self.http = HttpClient("", concurrency=3, transport=transport, log_name="polygon-rpc")
        self.max_block_range = max(1, max_block_range)
        self.confirmations = confirmations
        self.max_lookback_blocks = max_lookback_blocks

    # ------------------------------------------------------------------ JSON-RPC
    async def _call(self, method: str, params: list[Any]) -> Any:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        answer = await self.http.request_json("POST", self._url, json=body)
        if not isinstance(answer, dict) or answer.get("error") or "result" not in answer:
            error = answer.get("error") if isinstance(answer, dict) else None
            message = error.get("message") if isinstance(error, dict) else error
            raise RpcError(f"{method}: {message or 'unexpected answer'}")
        return answer["result"]

    async def _block_time(self, number: int) -> datetime:
        block = await self._call("eth_getBlockByNumber", [hex(number), False])
        if not isinstance(block, dict):
            raise RpcError(f"block {number} is not available")
        return datetime.fromtimestamp(int(block["timestamp"], 16), tz=UTC)

    async def _first_block(self, latest: int, since: datetime) -> int | None:
        """A block safely before ``since``; None when nothing newer than ``since`` is confirmed yet."""
        latest_at = await self._block_time(latest)
        if since >= latest_at:
            return None
        # the block time is measured, not assumed: it has changed with network upgrades
        sample = min(1000, latest)
        seconds = (latest_at - await self._block_time(latest - sample)).total_seconds()
        per_block = max(seconds / sample, 0.1) if sample else 2.0
        wanted = math.ceil((latest_at - since).total_seconds() / per_block * 1.1) + 10
        if wanted > self.max_lookback_blocks:
            log.warning("casino lookback shortened", extra={"wanted": wanted, "used": self.max_lookback_blocks})
            wanted = self.max_lookback_blocks
        return max(0, latest - wanted)

    async def _bets(self, since: datetime, player: str | None) -> list[CasinoBet]:
        latest = max(0, int(await self._call("eth_blockNumber", []), 16) - self.confirmations)
        first = await self._first_block(latest, since)
        if first is None:
            return []
        topics: list[Any] = [sorted({g.topic for g in GAMES.values()})]
        if player is not None:
            topics += [None, "0x" + player.lower().removeprefix("0x").rjust(64, "0")]
        rows: list[dict[str, Any]] = []
        for start in range(first, latest + 1, self.max_block_range):
            query = {
                "address": sorted(GAMES),
                "topics": topics,
                "fromBlock": hex(start),
                "toBlock": hex(min(start + self.max_block_range - 1, latest)),
            }
            rows += await self._call("eth_getLogs", [query])
        times = await self._times(rows)
        bets = [parse_roll(r, times[int(r["blockNumber"], 16)]) for r in rows]
        return [b for b in bets if b is not None and b.at >= since]

    async def _times(self, rows: Iterable[dict[str, Any]]) -> dict[int, datetime]:
        """Time of every block with a bet; newer nodes send it with the log, for others the block is fetched."""
        times: dict[int, datetime] = {}
        missing: set[int] = set()
        for r in rows:
            number = int(r["blockNumber"], 16)
            if r.get("blockTimestamp"):
                times[number] = datetime.fromtimestamp(int(r["blockTimestamp"], 16), tz=UTC)
            else:
                missing.add(number)
        wanted = sorted(missing - times.keys())
        fetched = await asyncio.gather(*(self._block_time(n) for n in wanted))
        return times | dict(zip(wanted, fetched, strict=True))

    # ------------------------------------------------------------------ CasinoSource
    async def recent_bets(self, since: datetime) -> list[CasinoBet]:
        """Every settled bet after ``since``, oldest first."""
        return await self._bets(since, None)

    async def player_bets(self, player: str, since: datetime) -> list[CasinoBet]:
        """Settled bets of one player (wallet) after ``since``."""
        return await self._bets(since, player)

    async def aclose(self) -> None:
        await self.http.aclose()
