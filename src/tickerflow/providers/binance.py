"""Binance OHLCV provider — fetches klines from the Binance public REST API."""

from __future__ import annotations

from itertools import groupby

import aiohttp

from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.base import BAR_SECONDS, CRYPTO_RE, HTTP_TIMEOUT, OHLCVProvider, paginate

_KLINES_URL = "https://api.binance.com/api/v3/klines"

#: Most bars Binance returns per request
_PAGE = 1000

#: Intervals Binance does not serve, built from its 1s bars
_FROM_1S = ("5s", "15s", "30s")


def _aggregate(candles: list[Candle], seconds: int) -> list[Candle]:
    """Merge 1s candles into bars that open on multiples of *seconds*; drop a partial first bar.

    Like Binance's own bars, prices come from the seconds with trades; a second without
    any repeats the last close.
    """
    bars: list[Candle] = []
    for start, group in groupby(candles, key=lambda c: c.time - c.time % seconds):
        every = list(group)
        traded = [c for c in every if c.volume] or every
        high, low = max(c.high for c in traded), min(c.low for c in traded)
        volume = sum(c.volume for c in every)
        bars.append(Candle(start, traded[0].open, high, low, traded[-1].close, volume))
    # Binance sends a 1s bar for every second: a first bar without its opening second is partial
    return bars[1:] if candles and candles[0].time % seconds else bars


def _normalise(symbol: str) -> str:
    """Return a Binance-compatible symbol string.

    Strips slashes, hyphens, and whitespace then uppercases.
    Examples: ``BTC/USDT`` → ``BTCUSDT``, ``btc-usdt`` → ``BTCUSDT``.
    """
    return symbol.upper().replace("/", "").replace("-", "").strip()


class BinanceProvider(OHLCVProvider):
    """Fetches OHLCV klines from the Binance public REST API.

    No API key required. Covers any pair quoted in USDT, USDC, BTC, ETH,
    BNB, BUSD, or FDUSD. Requests past 1 000 bars (Binance's cap per call)
    and date ranges are paged back from the newest bar. 5s, 15s and 30s bars
    are built from 1s bars.
    """

    name = "binance"

    def supports(self, symbol: str) -> bool:
        return bool(CRYPTO_RE.match(_normalise(symbol)))

    async def fetch(
        self,
        symbol: str,
        interval: str,
        limit: int,
    ) -> list[Candle] | None:
        if interval in _FROM_1S:
            n = BAR_SECONDS[interval]
            candles = _aggregate(await self._walk(symbol, "1s", limit=limit * n), n)
        else:
            candles = await self._walk(symbol, interval, limit=limit)
        return candles[-limit:] or None

    async def fetch_range(
        self,
        symbol: str,
        interval: str,
        start: int,
        end: int,
    ) -> list[Candle] | None:
        if interval in _FROM_1S:
            # Whole bars, from the first opening at or after start to the last opening before end
            n = BAR_SECONDS[interval]
            first, stop = -(-start // n) * n, -(-end // n) * n
            seconds = await self._walk(symbol, "1s", end=stop - 1, start=first)
            candles = _aggregate([c for c in seconds if c.time >= first], n)
        else:
            candles = await self._walk(symbol, interval, end=end - 1, start=start)
        return [c for c in candles if c.time >= start] or None

    async def _walk(
        self,
        symbol: str,
        interval: str,
        *,
        end: int | None = None,
        limit: int | None = None,
        start: int | None = None,
    ) -> list[Candle]:
        if interval not in BAR_SECONDS:
            raise ProviderError(f"no {interval} bars")
        ticker = _normalise(symbol)
        size = min(limit, _PAGE) if limit else _PAGE

        # One session per call, like the other providers: nothing stays bound to a closed event loop
        async with aiohttp.ClientSession(timeout=HTTP_TIMEOUT) as session:

            async def page(before: int | None) -> list[Candle]:
                params: dict[str, str | int] = {"symbol": ticker, "interval": interval, "limit": size}
                if before is not None:
                    params["endTime"] = before * 1000 + 999
                async with session.get(_KLINES_URL, params=params) as resp:
                    if resp.status != 200:
                        raise ProviderError(f"HTTP {resp.status}")
                    data = await resp.json(content_type=None)
                # Binance kline row layout (positions 0-5):
                # [open_time_ms, open, high, low, close, volume, close_time_ms, ...]
                return [
                    Candle(
                        time=int(row[0]) // 1000,  # milliseconds → seconds
                        open=float(row[1]),
                        high=float(row[2]),
                        low=float(row[3]),
                        close=float(row[4]),
                        volume=float(row[5]),
                    )
                    for row in data or []
                ]

            return await paginate(page, end=end, limit=limit, start=start)
