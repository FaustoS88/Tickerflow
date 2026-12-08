"""Tests for BinanceProvider — HTTP answered by the local test server."""

from __future__ import annotations

import pytest

from tests.upstream import Upstream
from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.binance import _KLINES_URL, BinanceProvider, _aggregate

# One kline row in Binance format: [open_time_ms, O, H, L, C, V, close_time_ms, ...]
_KLINE_ROW = [
    1_700_000_000_000,  # open time ms
    "30000.00",         # open
    "30500.00",         # high
    "29800.00",         # low
    "30200.50",         # close
    "123.45",           # volume
    1_700_086_399_999,  # close time ms
    "3711000.00",       # quote asset volume (ignored)
    42,                 # number of trades (ignored)
]


@pytest.fixture()
def provider() -> BinanceProvider:
    return BinanceProvider()


def test_calls_the_real_endpoint_outside_tests() -> None:
    assert _KLINES_URL == "https://api.binance.com/api/v3/klines"


# ---------------------------------------------------------------------------
# supports()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "symbol,expected",
    [
        ("BTCUSDT", True),
        ("ETHUSDT", True),
        ("SOLUSDC", True),
        ("ETHBTC", True),
        ("BNBUSDT", True),
        ("AAPL", False),
        ("EURUSD", False),
        ("WM.TO", False),
        ("", False),
    ],
)
def test_supports(provider: BinanceProvider, symbol: str, expected: bool) -> None:
    assert provider.supports(symbol) is expected


# ---------------------------------------------------------------------------
# fetch() — happy path
# ---------------------------------------------------------------------------

async def test_fetch_returns_candles(provider: BinanceProvider, upstream: Upstream) -> None:
    payload = [_KLINE_ROW]

    upstream.reply("/binance", payload)
    result = await provider.fetch("BTCUSDT", "1d", 1)

    assert result is not None
    assert len(result) == 1
    candle = result[0]
    assert isinstance(candle, Candle)
    assert candle.time == 1_700_000_000_000 // 1000
    assert candle.open == 30000.00
    assert candle.high == 30500.00
    assert candle.low == 29800.00
    assert candle.close == 30200.50
    assert candle.volume == 123.45


async def test_fetch_multiple_candles(provider: BinanceProvider, upstream: Upstream) -> None:
    second_row = [
        1_700_086_400_000, "30200.50", "30800.00", "30100.00", "30700.00",
        "200.00", 1_700_172_799_999, "6140000.00", 88,
    ]
    payload = [_KLINE_ROW, second_row]

    upstream.reply("/binance", payload)
    result = await provider.fetch("BTCUSDT", "1d", 2)

    assert result is not None
    assert len(result) == 2
    assert result[0].time < result[1].time  # oldest-first


# ---------------------------------------------------------------------------
# fetch() — error cases
# ---------------------------------------------------------------------------

async def test_fetch_raises_with_the_status_on_http_error(
    provider: BinanceProvider, upstream: Upstream
) -> None:
    upstream.reply("/binance", {"code": -1121, "msg": "Invalid symbol."}, status=400)
    with pytest.raises(ProviderError, match="HTTP 400"):
        await provider.fetch("BTCUSDT", "1d", 10)


async def test_fetch_returns_none_on_empty_response(
    provider: BinanceProvider, upstream: Upstream
) -> None:
    upstream.reply("/binance", [])
    result = await provider.fetch("BTCUSDT", "1d", 10)

    assert result is None


async def test_fetch_raises_for_unsupported_interval(provider: BinanceProvider) -> None:
    # No HTTP call should be made — provider rejects the interval before fetching
    with pytest.raises(ProviderError, match="no 2d bars"):
        await provider.fetch("BTCUSDT", "2d", 10)


async def test_fetch_raises_on_server_error(
    provider: BinanceProvider, upstream: Upstream
) -> None:
    upstream.reply("/binance", {}, status=500)
    with pytest.raises(ProviderError, match="HTTP 500"):
        await provider.fetch("BTCUSDT", "1d", 10)


# ---------------------------------------------------------------------------
# 5s, 15s and 30s, built from 1s bars
# ---------------------------------------------------------------------------

_NOW = 1_700_000_000 // 60 * 60 + 2  # the third second of a 5s bar


def _seconds(query: dict[str, str]) -> list[list[object]]:
    """Like Binance: the newest `limit` 1s klines up to `endTime`, one per second, oldest first."""
    last = min(_NOW, int(query.get("endTime", _NOW * 1000)) // 1000)
    first = last - int(query["limit"]) + 1
    return [[t * 1000, t, t + 0.5, t - 0.5, t + 0.25, 1, t * 1000 + 999] for t in range(first, last + 1)]


async def test_fetch_builds_5s_bars_from_1s_bars(
    provider: BinanceProvider, upstream: Upstream
) -> None:
    upstream.reply("/binance", _seconds)
    candles = await provider.fetch("BTCUSDT", "5s", 3)

    assert upstream.requests[0][1]["interval"] == "1s"
    assert upstream.requests[0][1]["limit"] == "15"
    # The oldest 1s bars start mid-bar, so that bar is left out; the newest bar is still open
    t = _NOW - 2
    assert candles == [
        Candle(t - 10, t - 10, t - 6 + 0.5, t - 10 - 0.5, t - 6 + 0.25, 5),
        Candle(t - 5, t - 5, t - 1 + 0.5, t - 5 - 0.5, t - 1 + 0.25, 5),
        Candle(t, t, _NOW + 0.5, t - 0.5, _NOW + 0.25, 3),
    ]


async def test_fetch_range_returns_the_whole_15s_bars_that_open_inside_it(
    provider: BinanceProvider, upstream: Upstream
) -> None:
    upstream.reply("/binance", _seconds)
    t0 = _NOW - 2 - 120  # a minute boundary
    candles = await provider.fetch_range("BTCUSDT", "15s", t0 + 7, t0 + 52)

    assert candles is not None
    assert [c.time for c in candles] == [t0 + 15, t0 + 30, t0 + 45]
    assert [c.volume for c in candles] == [15, 15, 15]
    assert upstream.requests[0][1]["endTime"] == str((t0 + 60) * 1000 - 1)


def test_a_bar_that_misses_its_first_seconds_is_left_out() -> None:
    t = _NOW - 2  # opens a 5s bar
    seconds = [Candle(s, 1.0, 1.0, 1.0, 1.0, 1.0) for s in range(t - 3, _NOW + 1)]
    assert _aggregate(seconds, 5) == [Candle(t, 1.0, 1.0, 1.0, 1.0, 3.0)]


def test_prices_come_from_the_seconds_with_trades() -> None:
    # Like Binance, a second without trades repeats the last close with no volume
    t = _NOW - 2
    seconds = [
        Candle(t, 13.0, 13.0, 13.0, 13.0, 0.0),
        Candle(t + 1, 10.0, 12.0, 10.0, 11.0, 2.0),
        Candle(t + 2, 11.0, 11.0, 11.0, 11.0, 0.0),
        Candle(t + 3, 11.0, 11.5, 8.0, 8.5, 1.0),
        Candle(t + 4, 8.5, 8.5, 8.5, 8.5, 0.0),
        Candle(t + 5, 8.5, 8.5, 8.5, 8.5, 0.0),
    ]
    assert _aggregate(seconds, 5) == [
        Candle(t, 10.0, 12.0, 8.0, 8.5, 3.0),
        Candle(t + 5, 8.5, 8.5, 8.5, 8.5, 0.0),
    ]
