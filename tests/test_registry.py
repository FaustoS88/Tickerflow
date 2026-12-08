"""Tests for registry routing — symbol classification → provider chain."""

from __future__ import annotations

import pytest

from tests.upstream import Upstream
from tickerflow import NoDataError, fetch
from tickerflow.registry import _FACTORIES, _lazy, pick

# ---------------------------------------------------------------------------
# Crypto
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDC", "ETHBTC", "BNBUSDT"])
def test_crypto_routes_to_binance_first(symbol: str) -> None:
    chain = pick(symbol)
    assert chain[0] == "binance"


def test_default_chains_include_kraken() -> None:
    assert pick("BTCUSDT") == ["binance", "okx", "coingecko", "kraken", "kucoin", "yfinance"]
    assert "kraken" in pick("BTC-USD")  # matches no pattern


# ---------------------------------------------------------------------------
# US stocks / indices
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", ["AAPL", "TSLA", "MSFT", "SPY"])
def test_stock_routes_to_yfinance_first(symbol: str) -> None:
    chain = pick(symbol)
    assert chain[0] == "yfinance"


def test_stock_chain_includes_tiingo_and_finnhub() -> None:
    names = pick("AAPL")
    assert "tiingo" in names
    assert "finnhub" in names


def test_index_symbol_classified_as_stock() -> None:
    chain = pick("^GSPC")
    assert chain[0] == "yfinance"


# ---------------------------------------------------------------------------
# International stocks
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", ["WM.TO", "RIO.L", "OGC.AX"])
def test_intl_stock_routes_to_yfinance_first(symbol: str) -> None:
    chain = pick(symbol)
    assert chain[0] == "yfinance"


def test_intl_stock_chain_includes_finnhub() -> None:
    names = pick("WM.TO")
    assert "finnhub" in names


# ---------------------------------------------------------------------------
# Forex
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD"])
def test_forex_routes_to_yfinance_first(symbol: str) -> None:
    chain = pick(symbol)
    assert chain[0] == "yfinance"


def test_forex_chain_includes_finnhub() -> None:
    names = pick("EURUSD")
    assert "finnhub" in names


# ---------------------------------------------------------------------------
# Chain ordering — market-class providers come before fallbacks
# ---------------------------------------------------------------------------

def test_yfinance_before_tiingo_for_stocks() -> None:
    names = pick("AAPL")
    assert names.index("yfinance") < names.index("tiingo")


def test_yfinance_before_finnhub_for_forex() -> None:
    names = pick("EURUSD")
    assert names.index("yfinance") < names.index("finnhub")


# ---------------------------------------------------------------------------
# Provider factories
# ---------------------------------------------------------------------------

def test_a_factory_builds_its_provider_once_and_retries_a_failed_import() -> None:
    assert _FACTORIES["binance"]() is _FACTORIES["binance"]()
    missing = _lazy("tickerflow.providers.missing.MissingProvider")
    for _ in range(2):
        with pytest.raises(ModuleNotFoundError):
            missing()


def test_every_factory_builds_the_provider_it_names() -> None:
    for name, factory in _FACTORIES.items():
        assert factory().name == name


async def test_only_binance_and_okx_serve_bars_below_a_minute(upstream: Upstream) -> None:
    upstream.reset()  # every path answers 404
    with pytest.raises(NoDataError) as err:
        await fetch("ETHBTC", "5s", 5)
    assert err.value.reasons == {
        "binance": "HTTP 404",
        "okx": "HTTP 404",
        "coingecko": "serves 4h bars only",
        "kraken": "no 5s bars",
        "kucoin": "no 5s bars",
        "yfinance": "no 5s bars",
    }
    assert {path for path, _ in upstream.requests} == {"/binance/klines", "/okx/history-candles"}

    with pytest.raises(NoDataError) as err:
        await fetch("AAPL", "5s", 5)
    assert err.value.reasons == {"yfinance": "no 5s bars", "tiingo": "no 5s bars", "finnhub": "no 5s bars"}

    with pytest.raises(NoDataError) as err:
        await fetch("EURUSD", "5s", 5)
    assert err.value.reasons == {"yfinance": "no 5s bars", "finnhub": "no 5s bars"}
