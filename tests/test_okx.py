"""Tests for OKXProvider — HTTP answered by the local test server."""

from __future__ import annotations

import pytest

from tests.upstream import Upstream
from tickerflow.errors import ProviderError
from tickerflow.providers.okx import _BASE_URL, OKXProvider, _normalise

_HOUR = 3_600
_T0 = 1_700_000_000 // _HOUR * _HOUR  # open time of the first fake bar
_OPENS = [_T0 + i * _HOUR for i in range(1_000)]


def _okx(query: dict[str, str]) -> dict[str, object]:
    """Like OKX: the newest `limit` bars that open strictly before `after`, newest first."""
    after_ms = int(query.get("after", 10**18))
    opens = [t for t in _OPENS if t * 1000 < after_ms][-int(query["limit"]) :]
    rows = [[str(t * 1000), "100", "110", "90", "105", "7.5", "750", "750", "1"] for t in opens]
    return {"code": "0", "msg": "", "data": rows[::-1]}


@pytest.fixture()
def provider() -> OKXProvider:
    return OKXProvider()


def test_calls_the_real_endpoint_outside_tests() -> None:
    assert _BASE_URL == "https://www.okx.com/api/v5/market/history-candles"


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("BTCUSDT", "BTC-USDT"), ("ethusdc", "ETH-USDC"), ("SOL/BTC", "SOL-BTC"), ("ETH-BTC", "ETH-BTC")],
)
def test_normalise(symbol: str, expected: str) -> None:
    assert _normalise(symbol) == expected


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("BTCUSDT", True), ("ETHBTC", True), ("SOLUSDC", True), ("BNBFDUSD", False), ("AAPL", False), ("EURUSD", False)],
)
def test_supports(provider: OKXProvider, symbol: str, expected: bool) -> None:
    assert provider.supports(symbol) is expected


async def test_fetch_reads_rows_newest_first(provider: OKXProvider, upstream: Upstream) -> None:
    rows = [
        ["1700003600000", "2", "4", "1", "3", "20", "60", "60", "0"],
        ["1700000000000", "1", "3", "0.5", "2", "10", "20", "20", "1"],
    ]
    upstream.reply("/okx", {"code": "0", "msg": "", "data": rows})
    candles = await provider.fetch("BTCUSDT", "1h", 2)

    assert candles is not None
    assert [(c.time, c.open, c.high, c.low, c.close, c.volume) for c in candles] == [
        (1_700_000_000, 1.0, 3.0, 0.5, 2.0, 10.0),
        (1_700_003_600, 2.0, 4.0, 1.0, 3.0, 20.0),
    ]


@pytest.mark.parametrize(
    ("interval", "bar"),
    [
        ("1s", "1s"),
        ("30s", "30s"),
        ("1m", "1m"),
        ("1h", "1H"),
        ("2h", "2H"),
        ("4h", "4H"),
        ("6h", "6Hutc"),
        ("12h", "12Hutc"),
        ("1d", "1Dutc"),
        ("3d", "3Dutc"),
        ("1M", "1Mutc"),
    ],
)
async def test_fetch_asks_okx_for_its_bar_and_symbol(
    provider: OKXProvider, upstream: Upstream, interval: str, bar: str
) -> None:
    upstream.reply("/okx", _okx)
    await provider.fetch("ETHBTC", interval, 5)

    assert upstream.requests[0][1] == {"instId": "ETH-BTC", "bar": bar, "limit": "5"}


async def test_fetch_has_no_8h_bars(provider: OKXProvider, upstream: Upstream) -> None:
    with pytest.raises(ProviderError, match="no 8h bars"):
        await provider.fetch("BTCUSDT", "8h", 5)
    assert upstream.requests == []


async def test_fetch_pages_back_past_300_bars(provider: OKXProvider, upstream: Upstream) -> None:
    upstream.reply("/okx", _okx)
    candles = await provider.fetch("BTCUSDT", "1h", 700)

    assert candles is not None
    assert [c.time for c in candles] == _OPENS[-700:]
    assert len(upstream.requests) == 3


async def test_fetch_range_returns_the_bars_that_open_inside_it(
    provider: OKXProvider, upstream: Upstream
) -> None:
    upstream.reply("/okx", _okx)
    candles = await provider.fetch_range("BTCUSDT", "1h", _OPENS[100], _OPENS[750])

    assert candles is not None
    assert [c.time for c in candles] == _OPENS[100:750]
    assert upstream.requests[0][1]["after"] == str(_OPENS[750] * 1000 - 999)
    assert len(upstream.requests) == 3  # stops once it reaches the start


async def test_fetch_raises_the_api_error_sent_with_http_200(
    provider: OKXProvider, upstream: Upstream
) -> None:
    msg = "Instrument ID, Instrument ID code, or Spread ID doesn't exist."
    upstream.reply("/okx", {"code": "51001", "data": [], "msg": msg})
    with pytest.raises(ProviderError, match="API error 51001: Instrument ID"):
        await provider.fetch("FOOUSDT", "1h", 5)


async def test_fetch_raises_on_http_error(provider: OKXProvider, upstream: Upstream) -> None:
    upstream.reply("/okx", status=429)
    with pytest.raises(ProviderError, match="HTTP 429"):
        await provider.fetch("BTCUSDT", "1h", 5)
