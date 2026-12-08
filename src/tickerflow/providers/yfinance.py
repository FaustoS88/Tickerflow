"""yfinance OHLCV provider — stocks, ETFs, indices, crypto, and forex."""

from __future__ import annotations

import asyncio
import datetime

import yfinance as yf

from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.base import (
    BAR_SECONDS,
    CRYPTO_RE,
    FOREX_RE,
    INTL_STOCK_RE,
    STOCK_RE,
    OHLCVProvider,
    market_window,
)

# tickerflow interval → yfinance interval
_INTERVAL_MAP: dict[str, str] = {
    "1m":  "1m",
    "5m":  "5m",
    "15m": "15m",
    "30m": "30m",
    "1h":  "1h",
    "4h":  "4h",
    "1d":  "1d",
    "1w":  "1wk",
    "1M":  "1mo",
}

# Furthest look-back per intraday request, a day inside Yahoo's limits (yfinance history.py)
_MAX_LOOKBACK: dict[str, datetime.timedelta] = {
    "1m":  datetime.timedelta(days=7),
    "5m":  datetime.timedelta(days=59),
    "15m": datetime.timedelta(days=59),
    "30m": datetime.timedelta(days=59),
    "1h":  datetime.timedelta(days=729),
    "4h":  datetime.timedelta(days=729),
}


def _to_yf_symbol(symbol: str) -> str:
    """Map a normalised symbol to its yfinance ticker string.

    Rules:
    - Crypto  : strip quote currency, join with hyphen, USD-settle
                ``BTCUSDT`` → ``BTC-USD``, ``ETHBTC`` → ``ETH-BTC``
    - Forex   : append ``=X``  — ``EURUSD`` → ``EURUSD=X``
    - Stocks  : unchanged      — ``AAPL`` → ``AAPL``
    - Intl    : unchanged      — ``WM.TO`` → ``WM.TO``
    """
    up = symbol.upper()

    # Crypto — detect and strip known quote currencies
    for quote in ("USDT", "USDC", "BUSD", "FDUSD", "BNB", "ETH", "BTC"):
        if up.endswith(quote):
            base = up[: -len(quote)]
            # USD-settled stablecoins → -USD; coin-settled → keep quote ticker
            yf_quote = "USD" if quote in ("USDT", "USDC", "BUSD", "FDUSD") else quote
            return f"{base}-{yf_quote}"

    # Forex — yfinance expects the six-letter pair followed by =X
    if FOREX_RE.match(up):
        return f"{up}=X"

    return up


class YFinanceProvider(OHLCVProvider):
    """Fetches OHLCV data via yfinance.

    Covers stocks, ETFs, indices (^GSPC), crypto (BTC-USD), and forex (EURUSD=X).
    yfinance is synchronous; blocking calls run in a thread pool so the async
    interface stays non-blocking.

    Stock 4h bars open at the session open and four hours later, so a US session ends
    with a shorter bar; forex 4h bars open every four hours from midnight London time.
    yfinance builds 30m bars from Yahoo's 15m bars. Monthly bars open at midnight on the
    first of the month, exchange time, which for forex is London time.
    """

    name = "yfinance"

    def supports(self, symbol: str) -> bool:
        up = symbol.upper()
        return bool(
            CRYPTO_RE.match(up)
            or FOREX_RE.match(up)
            or STOCK_RE.match(up)
            or INTL_STOCK_RE.match(up)
        )

    async def fetch(
        self,
        symbol: str,
        interval: str,
        limit: int,
    ) -> list[Candle] | None:
        yf_interval = _yf_interval(interval)
        window = market_window(datetime.timedelta(seconds=BAR_SECONDS[interval]), limit)
        window = min(window, _MAX_LOOKBACK.get(interval, window))
        start = datetime.datetime.now(datetime.UTC) - window

        df = await asyncio.to_thread(self._download, _to_yf_symbol(symbol), yf_interval, start)
        return _candles(df.tail(limit)) if df is not None else None

    async def fetch_range(
        self,
        symbol: str,
        interval: str,
        start: int,
        end: int,
    ) -> list[Candle] | None:
        yf_interval = _yf_interval(interval)
        begin = datetime.datetime.fromtimestamp(start, datetime.UTC)
        lookback = _MAX_LOOKBACK.get(interval)
        if lookback and datetime.datetime.now(datetime.UTC) - begin > lookback:
            raise ProviderError(f"Yahoo serves {interval} bars for the last {lookback.days} days")
        # An end in the future would stretch the request past Yahoo's intraday limits
        finish = min(datetime.datetime.fromtimestamp(end, datetime.UTC), datetime.datetime.now(datetime.UTC))
        df = await asyncio.to_thread(
            self._download, _to_yf_symbol(symbol), yf_interval, begin, finish
        )
        if df is None:
            return None
        return [c for c in _candles(df) or [] if start <= c.time < end] or None

    @staticmethod
    def _download(
        ticker: str,
        interval: str,
        start: datetime.datetime,
        end: datetime.datetime | None = None,
    ):
        """Blocking yfinance fetch — called via asyncio.to_thread."""
        df = yf.Ticker(ticker).history(start=start, end=end, interval=interval, auto_adjust=True)
        return df if not df.empty else None


def _yf_interval(interval: str) -> str:
    yf_interval = _INTERVAL_MAP.get(interval)
    if yf_interval is None:
        raise ProviderError(f"no {interval} bars")
    return yf_interval


def _candles(df) -> list[Candle] | None:
    candles: list[Candle] = []
    for ts, row in df.iterrows():
        try:
            candles.append(
                Candle(
                    time=int(ts.timestamp()),
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    volume=float(row.get("Volume", 0.0) or 0.0),
                )
            )
        except (ValueError, KeyError):
            continue
    return candles or None
