"""Real requests to the providers, run weekly by the Live workflow — set TICKERFLOW_LIVE=1, and TIINGO_API_KEY for Tiingo."""

from __future__ import annotations

import logging
import os
import re
import time
from datetime import UTC, datetime
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from tickerflow import ProviderError, fetch
from tickerflow.models import Candle
from tickerflow.providers.base import OHLCVProvider
from tickerflow.providers.binance import BinanceProvider
from tickerflow.providers.coingecko import CoinGeckoProvider
from tickerflow.providers.kraken import KrakenProvider
from tickerflow.providers.kucoin import KuCoinProvider
from tickerflow.providers.okx import OKXProvider
from tickerflow.providers.yfinance import YFinanceProvider

pytestmark = pytest.mark.skipif(
    os.environ.get("TICKERFLOW_LIVE") != "1", reason="live network test, set TICKERFLOW_LIVE=1"
)

_DAY = 86_400
# Region blocks and rate limits on shared runner IPs say nothing about tickerflow
_BLOCKED = re.compile(r"HTTP (429|451)")


async def _or_skip_if_blocked(provider: OHLCVProvider, call: object) -> list[Candle] | None:
    try:
        return await call  # type: ignore[misc]
    except ProviderError as e:
        if blocked := _BLOCKED.fullmatch(str(e)):
            pytest.skip(f"{provider.name} answered HTTP {blocked[1]} to this runner")
        raise


def _last_close(candles: list[Candle] | None, max_age: int) -> float:
    assert candles, "no bars"
    assert len(candles) == 5
    times = [c.time for c in candles]
    assert times == sorted(times)
    assert time.time() - times[-1] < max_age, "last bar is stale"
    return candles[-1].close


@pytest.mark.parametrize(
    ("provider", "interval"),
    [
        (BinanceProvider(), "1d"),
        (OKXProvider(), "1d"),
        (KrakenProvider(), "1d"),
        (KuCoinProvider(), "1d"),
        (CoinGeckoProvider(), "4h"),
    ],
    ids=lambda p: getattr(p, "name", p),
)
async def test_ethbtc_is_priced_in_btc(provider: OHLCVProvider, interval: str) -> None:
    candles = await _or_skip_if_blocked(provider, provider.fetch("ETHBTC", interval, 5))
    close = _last_close(candles, 2 * _DAY)
    assert 0 < close < 1, f"{provider.name} served ETHBTC at {close}, not a BTC price"


async def test_fallback_chain_serves_ethbtc_from_the_first_exchange(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="tickerflow.registry")
    candles = await fetch("ETHBTC", "1d", 5)
    close = _last_close(candles, 2 * _DAY)
    assert 0 < close < 1, f"the chain served ETHBTC at {close}, not a BTC price"
    # OKX serves when Binance turns this runner away, and Kraken when OKX does too, since CoinGecko has no 1d bars
    blocked = re.findall(r"provider (binance|okx) failed for ETHBTC 1d: HTTP (?:429|451)", caplog.text)
    assert candles.provider == next(p for p in ("binance", "okx", "kraken") if p not in blocked), caplog.text


@pytest.mark.parametrize(
    "provider", [BinanceProvider(), OKXProvider(), KuCoinProvider()], ids=lambda p: p.name
)
async def test_a_date_range_is_paged_back(provider: OHLCVProvider) -> None:
    # 2,000 hourly bars: two pages or more on every exchange
    end = int(time.time()) // 3_600 * 3_600 - 3 * _DAY
    start = end - 2_000 * 3_600
    candles = await _or_skip_if_blocked(
        provider, provider.fetch_range("ETHBTC", "1h", start, end)
    )
    assert candles, "no bars"
    times = [c.time for c in candles]
    assert times == sorted(set(times)), "bars out of order or repeated"
    assert start <= times[0] and times[-1] < end
    assert len(times) > 1_900, f"{len(times)} bars for 2,000 hours"


async def test_binance_builds_30s_bars_that_match_its_1m_bars() -> None:
    provider = BinanceProvider()
    end = int(time.time()) // 60 * 60 - 120  # ten minutes that have closed
    start = end - 600
    built = await _or_skip_if_blocked(provider, provider.fetch_range("BTCUSDT", "30s", start, end))
    minutes = await provider.fetch_range("BTCUSDT", "1m", start, end)
    assert built and minutes and len(built) == 20 and len(minutes) == 10
    for m, a, b in zip(minutes, built[::2], built[1::2], strict=True):
        assert (a.time, b.time) == (m.time, m.time + 30)
        assert (a.open, max(a.high, b.high)) == (m.open, m.high)
        assert (min(a.low, b.low), b.close) == (m.low, m.close)
        assert a.volume + b.volume == pytest.approx(m.volume)


async def test_okx_serves_5s_bars() -> None:
    provider = OKXProvider()
    candles = await _or_skip_if_blocked(provider, provider.fetch("BTCUSDT", "5s", 5))
    _last_close(candles, 60)
    assert candles[0].time % 5 == 0
    assert all(b.time - a.time == 5 for a, b in pairwise(candles))


async def test_yfinance_serves_aapl() -> None:
    # Five days cover a long weekend before a Monday run
    assert _last_close(await YFinanceProvider().fetch("AAPL", "1d", 5), 5 * _DAY) > 0


@pytest.mark.parametrize(
    ("symbol", "zone", "opens"),
    [
        # Stock bars open at the session open and four hours later
        ("AAPL", "America/New_York", {"09:30", "13:30"}),
        # Forex bars open every four hours from midnight London time
        ("EURUSD", "Europe/London", {"00:00", "04:00", "08:00", "12:00", "16:00", "20:00"}),
    ],
)
async def test_yfinance_serves_4h_bars(symbol: str, zone: str, opens: set[str]) -> None:
    candles = await YFinanceProvider().fetch(symbol, "4h", 5)
    assert _last_close(candles, 5 * _DAY) > 0
    tz = ZoneInfo(zone)
    assert {datetime.fromtimestamp(c.time, tz).strftime("%H:%M") for c in candles or []} <= opens


async def test_yfinance_serves_30m_bars() -> None:
    candles = await YFinanceProvider().fetch("AAPL", "30m", 5)
    assert _last_close(candles, 5 * _DAY) > 0
    times = [c.time for c in candles or []]
    assert {t % 1_800 for t in times} == {0}
    # Five bars of a 13-bar session include at least one 30-minute step; hourly bars never do
    assert 1_800 in {b - a for a, b in pairwise(times)}


@pytest.mark.parametrize(
    ("symbol", "zone"), [("AAPL", "America/New_York"), ("EURUSD", "Europe/London")]
)
async def test_yfinance_serves_monthly_bars(symbol: str, zone: str) -> None:
    candles = await YFinanceProvider().fetch(symbol, "1M", 5)
    # Until a month's first session, the last bar is the previous month's
    assert _last_close(candles, 35 * _DAY) > 0
    tz = ZoneInfo(zone)
    assert {datetime.fromtimestamp(c.time, tz).strftime("%d %H:%M") for c in candles or []} == {"01 00:00"}


_NEEDS_TIINGO = pytest.mark.skipif(not os.environ.get("TIINGO_API_KEY"), reason="needs TIINGO_API_KEY")


@_NEEDS_TIINGO
async def test_tiingo_serves_recent_5m_bars() -> None:
    from tickerflow.providers.tiingo import TiingoProvider  # needs the tiingo extra

    assert _last_close(await TiingoProvider().fetch("AAPL", "5m", 5), 5 * _DAY) > 0


@_NEEDS_TIINGO
async def test_tiingo_serves_hourly_bars_from_the_session_open() -> None:
    from tickerflow.providers.tiingo import TiingoProvider  # needs the tiingo extra

    # Older than the 729 days of hourly bars Yahoo serves
    start = int(datetime(2020, 1, 2, tzinfo=UTC).timestamp())
    candles = await TiingoProvider().fetch_range("AAPL", "1h", start, start + _DAY)
    tz = ZoneInfo("America/New_York")
    assert [datetime.fromtimestamp(c.time, tz).strftime("%H:%M") for c in candles or []] == [
        "09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"
    ]
