"""Tiingo OHLCV provider — intraday, daily and weekly bars for stocks and ETFs.

Requires a free Tiingo API key: https://www.tiingo.com/account/api/token
Set the ``TIINGO_API_KEY`` environment variable before use.
"""

from __future__ import annotations

import asyncio
import datetime
import os
import re
from zoneinfo import ZoneInfo

import requests

from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.base import OHLCVProvider, market_window, paginate

_BASE_URL = "https://api.tiingo.com/tiingo/daily"
_INTRADAY_URL = "https://api.tiingo.com/tiingo/equity/intraday"

_RESAMPLE: dict[str, str] = {
    "1d": "daily",
    "1w": "weekly",
}

_BAR_DURATION: dict[str, datetime.timedelta] = {
    "1d": datetime.timedelta(days=1),
    "1w": datetime.timedelta(weeks=1),
}

# The Tiingo bar each interval asks for, and the interval's length in seconds. Tiingo's hour
# bars open on the clock hour and leave out the start of the session, so 1h and 4h merge 30min bars
_INTRADAY: dict[str, tuple[str, int]] = {
    "1m":  ("1min", 60),
    "5m":  ("5min", 300),
    "15m": ("15min", 900),
    "30m": ("30min", 1_800),
    "1h":  ("30min", 3_600),
    "4h":  ("30min", 14_400),
}

#: Most rows one Tiingo request returns; past it, Tiingo keeps the newest
_MAX_ROWS = 10_000
_NEW_YORK = ZoneInfo("America/New_York")

# Tiingo covers US-listed stocks and ETFs: 1-5 uppercase letters, or exchange-suffixed
_STOCK_RE     = re.compile(r"^\^?[A-Z]{1,5}$")
_INTL_STOCK_RE = re.compile(r"^[A-Z0-9]{1,7}\.[A-Z]{1,3}$")


def _api_key() -> str:
    api_key = os.getenv("TIINGO_API_KEY")
    if not api_key:
        raise RuntimeError(
            "TIINGO_API_KEY environment variable is not set. "
            "Get a free key at https://www.tiingo.com/account/api/token"
        )
    return api_key


def _session_bars(candles: list[Candle], bar: int) -> list[Candle]:
    """Merge bars into bars of *bar* seconds, opening at 9:30 New York time and every *bar* seconds after."""
    out: list[Candle] = []
    for c in candles:
        day = datetime.datetime.fromtimestamp(c.time, _NEW_YORK).date()
        opens = int(datetime.datetime.combine(day, datetime.time(9, 30), _NEW_YORK).timestamp())
        t = opens + (c.time - opens) // bar * bar
        if out and out[-1].time == t:
            p = out[-1]
            out[-1] = Candle(time=t, open=p.open, high=max(p.high, c.high), low=min(p.low, c.low), close=c.close)
        else:
            out.append(Candle(time=t, open=c.open, high=c.high, low=c.low, close=c.close))
    return out


class TiingoProvider(OHLCVProvider):
    """Fetches OHLCV bars for US stocks and ETFs from the Tiingo REST API.

    Daily and weekly bars come from Tiingo's end-of-day endpoint, intraday bars
    (1m to 4h, session hours only) from its intraday endpoint, which also serves
    date ranges. Intraday volume is left at 0: Tiingo counts only part of the
    market's trades.

    An API key is required. If ``TIINGO_API_KEY`` is not set the provider
    raises ``RuntimeError`` at fetch time rather than silently returning empty
    data, so the caller knows the root cause immediately.
    """

    name = "tiingo"

    def supports(self, symbol: str) -> bool:
        up = symbol.upper()
        return bool(_STOCK_RE.match(up) or _INTL_STOCK_RE.match(up))

    async def fetch(
        self,
        symbol: str,
        interval: str,
        limit: int,
    ) -> list[Candle] | None:
        if interval in _INTRADAY:
            candles = await self._intraday(symbol.upper(), interval, _api_key(), limit=limit)
            return candles[-limit:] or None

        resample = _RESAMPLE.get(interval)
        if resample is None:
            raise ProviderError(f"no {interval} bars")

        api_key = _api_key()
        start = datetime.datetime.now(datetime.UTC) - market_window(_BAR_DURATION[interval], limit)

        ticker = symbol.upper()
        rows = await asyncio.to_thread(
            self._download, ticker, resample, start, api_key
        )
        if not rows:
            return None

        candles: list[Candle] = []
        for row in rows[-limit:]:
            try:
                ts = datetime.datetime.fromisoformat(row["date"])
                candles.append(
                    Candle(
                        time=int(ts.timestamp()),
                        open=float(row.get("adjOpen") or row["open"]),
                        high=float(row.get("adjHigh") or row["high"]),
                        low=float(row.get("adjLow") or row["low"]),
                        close=float(row.get("adjClose") or row["close"]),
                        volume=float(row.get("adjVolume") or row.get("volume") or 0.0),
                    )
                )
            except (KeyError, ValueError):
                continue

        return candles or None

    async def fetch_range(
        self,
        symbol: str,
        interval: str,
        start: int,
        end: int,
    ) -> list[Candle] | None:
        if interval not in _INTRADAY:
            raise ProviderError("serves date ranges of intraday bars only")
        candles = await self._intraday(symbol.upper(), interval, _api_key(), end=end - 1, start=start)
        return [c for c in candles if c.time >= start] or None

    async def _intraday(
        self,
        ticker: str,
        interval: str,
        api_key: str,
        *,
        end: int | None = None,
        limit: int | None = None,
        start: int | None = None,
    ) -> list[Candle]:
        freq, bar = _INTRADAY[interval]
        step = int(freq.removesuffix("min")) * 60
        if start is not None and end is not None:
            span = datetime.timedelta(seconds=end - start)
        else:
            span = market_window(datetime.timedelta(seconds=bar), limit or 1)

        async def page(before: int | None) -> list[Candle]:
            now = datetime.datetime.now(datetime.UTC)
            last = now if before is None else datetime.datetime.fromtimestamp(before, datetime.UTC)
            params = {
                "startDate": str((last - span).date()),
                "endDate": str(last.date()),
                "resampleFreq": freq,
            }
            rows = await asyncio.to_thread(
                self._get, f"{_INTRADAY_URL}/{ticker}/prices", params, api_key
            )
            candles = [
                Candle(
                    time=int(datetime.datetime.fromisoformat(row["date"]).timestamp()),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                )
                for row in rows
            ]
            if bar == step:
                return candles
            merged = _session_bars(candles, bar)
            # A page cut at the row cap can start inside a bar; the next page holds all of it
            return merged[1:] if len(rows) >= _MAX_ROWS else merged

        # Each page asks for the bars before the oldest one the last page returned
        return await paginate(page, end=end, limit=limit, start=start)

    @staticmethod
    def _download(
        ticker: str,
        resample: str,
        start: datetime.datetime,
        api_key: str,
    ) -> list[dict] | None:
        """Blocking Tiingo request — called via asyncio.to_thread."""
        params = {
            "startDate": start.strftime("%Y-%m-%d"),
            "resampleFreq": resample,
            "format": "json",
        }
        return TiingoProvider._get(f"{_BASE_URL}/{ticker}/prices", params, api_key) or None

    @staticmethod
    def _get(url: str, params: dict[str, str], api_key: str) -> list[dict]:
        """GET a Tiingo endpoint with the key in the header and return its rows."""
        headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        if resp.status_code != 200:
            raise ProviderError(f"HTTP {resp.status_code}")
        data = resp.json()
        return data if isinstance(data, list) else []
