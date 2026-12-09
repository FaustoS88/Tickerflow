<div align="center">

# tickerflow

### OHLCV bars from one minute to one month for crypto, stocks and forex, behind one async `fetch()`.

**`1m` · `5m` · `15m` · `30m` · `1h` · `4h` · `1d` · `1w` · `1M`**<br>
Eight providers, six of them without an API key. When one fails, the next serves the bars;<br>
when none can, the error tells you why for each.

[![CI](https://github.com/FaustoS88/tickerflow/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/FaustoS88/tickerflow/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/tickerflow?logo=pypi&logoColor=white&style=flat-square)](https://pypi.org/project/tickerflow/)
[![Python](https://img.shields.io/pypi/pyversions/tickerflow?logo=python&logoColor=white&style=flat-square)](https://pypi.org/project/tickerflow/)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](https://github.com/FaustoS88/tickerflow/blob/main/LICENSE)
[![Listed in awesome-systematic-trading](https://img.shields.io/badge/listed_in-awesome--systematic--trading-fc60a8?logo=awesomelists&logoColor=white&style=flat-square)](https://github.com/wangzhe3224/awesome-systematic-trading)
[![GitHub Stars](https://img.shields.io/github/stars/FaustoS88/tickerflow?style=social)](https://github.com/FaustoS88/tickerflow)

**[Quick Start](#quick-start)** · **[What You Get](#what-you-get)** · **[CLI](#cli)** · **[Self-Hosted API](#self-hosted-api)** · **[Providers](#providers)** · **[Intervals](#intervals)** · **[Data Terms](#data-terms)** · **[Examples](#examples)**

<br>

![tickerflow fetching 4h, 15m and 1m bars, drawing a 15m chart and serving them over HTTP](https://raw.githubusercontent.com/FaustoS88/tickerflow/main/assets/demo.gif)

</div>

```python
import asyncio
from tickerflow import fetch

async def main():
    btc = await fetch("BTCUSDT", "15m")   # crypto → Binance → OKX → CoinGecko → Kraken → KuCoin → yfinance
    aapl = await fetch("AAPL", "5m")      # stocks → yfinance → Tiingo → Finnhub
    eur = await fetch("EURUSD", "1h")     # forex  → yfinance → Finnhub
    print(btc.provider, btc[-1].close, aapl[-1].close, eur[-1].close)

asyncio.run(main())
```

## What You Get

- **Intraday and daily bars in one call.** `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`, `1w` and `1M` on all three asset classes, and more on Binance and OKX, down to `1s` bars on crypto. The [interval table](#intervals) shows which.
- **No key to start.** Binance, OKX, KuCoin, Kraken, CoinGecko and Yahoo Finance (through yfinance) work out of the box; Tiingo (free key) and Finnhub (paid plan) add a fallback once you install their extra and set their key.
- **Fallback that explains itself.** The symbol picks the chain: Binance first for crypto, yfinance for stocks and forex. `NoDataError` lists each provider's reason, and every result names the provider that served it.
- **Date ranges.** `start` and `end` return every bar in between, paged on Binance, OKX, KuCoin and Tiingo.
- **A CLI, a terminal chart and a local API.** `tickerflow fetch` prints a table, CSV or JSON, `tickerflow chart` draws candles in the terminal, and `tickerflow serve` puts it all behind a FastAPI server on your machine.
- **Typed, async and cached.** Frozen `Candle` dataclasses or a pandas DataFrame, an in-memory cache with a TTL per interval, and a [Pydantic AI](#pydantic-ai-integration) agent example.

## Who It Is For

tickerflow is for code that needs recent bars and would rather not keep one client per provider:

- AI agents that read prices through a tool call
- trading bots, screeners and alerts that run on intraday bars
- dashboards and notebooks that put crypto, stocks and forex side by side
- backtests on history from Binance, OKX, KuCoin or Yahoo Finance

It works on bars, from `1s` up on crypto and from `1m` up on stocks and forex. For ticks and order books, use an exchange's WebSocket API or a paid data vendor. What you may do with the bars depends on each provider's terms: see [Data Terms](#data-terms).

## Install

```bash
pip install tickerflow
```

Extras:

```bash
pip install "tickerflow[pandas]"    # DataFrame output
pip install "tickerflow[serve]"     # self-hosted API server
pip install "tickerflow[ai]"        # Pydantic AI integration
pip install "tickerflow[tiingo]"    # Tiingo provider (TIINGO_API_KEY)
pip install "tickerflow[finnhub]"   # Finnhub provider (FINNHUB_API_KEY, paid plan)
pip install "tickerflow[all]"       # everything
```

## Quick Start

```python
import asyncio
from tickerflow import fetch, fetch_df

async def main():
    # The last 12 hourly bars; the provider is picked from the symbol
    candles = await fetch("BTCUSDT", "1h", limit=12)
    print(candles.provider)
    for c in candles[-3:]:
        print(f"{c.time}  O:{c.open:.2f}  H:{c.high:.2f}  L:{c.low:.2f}  C:{c.close:.2f}")

    # The last 30 daily bars as a DataFrame
    df = await fetch_df("AAPL", "1d", limit=30)
    print(df.describe())

asyncio.run(main())
```

The result is a list of candles, oldest first, and `candles.provider` names the provider that served it. Without `limit` or `start`, `fetch` returns the last 100 bars.

## Date Ranges

```python
import asyncio
from datetime import UTC, datetime
from tickerflow import fetch

async def main():
    candles = await fetch(
        "ETHBTC", "1d", start=datetime(2020, 1, 1, tzinfo=UTC), end=datetime(2026, 1, 1, tzinfo=UTC)
    )
    print(len(candles), candles.provider)  # 2192 binance

asyncio.run(main())
```

With `start`, `fetch` returns every bar that opens from `start` up to `end` (default: now), so leave `limit` out. Binance, OKX and KuCoin page back from the newest bar, also when `limit` asks for more bars than one request holds. `start` and `end` are timezone-aware datetimes or Unix seconds. How far back each provider reaches is in the [provider table](#providers).

## Errors

`fetch` returns bars or raises. When no provider serves them, `NoDataError` says why for each one, in its message and in `.reasons`:

```python
import asyncio
from datetime import UTC, datetime
from tickerflow import NoDataError, fetch

async def main():
    try:
        await fetch("ETHBTC", "1d", start=datetime(2020, 1, 1, tzinfo=UTC), providers=["kraken"])
    except NoDataError as e:
        print(e)  # no data for ETHBTC 1d: kraken: serves only its last 720 1d bars, from 2024-12-17 00:00 UTC (run on 2026-12-06)

asyncio.run(main())
```

An unknown interval or provider, a `limit` below 1 or an empty range raise `ValueError` before any request. `providers=` tries the named providers in that order instead of the chain for the symbol, and `timeout=` (30 seconds by default) bounds the whole chain, yfinance included.

## CLI

```bash
tickerflow fetch BTCUSDT 15m 20                    # symbol, interval, number of bars
tickerflow fetch EURUSD 1h 24 --provider yfinance  # force a provider
tickerflow fetch AAPL 1d 10 --csv                  # or --json
tickerflow chart BTCUSDT 4h 30                     # terminal candlestick chart
tickerflow serve --port 8000                       # self-hosted market data API
```

Real output, run on 2026-12-06 (a Sunday, so the last AAPL bars are Friday's close; times are Unix seconds, bar open):

```console
$ tickerflow fetch AAPL 15m 5

        time        open        high         low       close          volume
  1796413500    345.8571    346.0300    345.5300    345.7500       542216.00
  1796414400    345.7400    345.7700    344.7000    344.7900       848092.00
  1796415300    344.7900    345.2868    344.2700    344.5801       795902.00
  1796416200    344.5950    345.1700    344.4900    345.0600       965869.00
  1796417100    345.0400    346.7500    344.9600    345.6900      2774728.00
```

## Terminal Chart

`tickerflow chart` draws Unicode candlesticks with green and red ANSI colors and a volume pane, in pure stdlib and in the base package. On the x-axis, intraday charts show bar times in UTC with the date below wherever it changes, and daily and longer charts show dates. `--no-color` and `NO_COLOR` turn the colors off.

```console
$ tickerflow chart BTCUSDT 4h 30 --no-color
BTCUSDT · 4h · 30 candles
 61,747
        █████││
        ██││█████
                █
 56,592         ██
                │███
                 ███││
                 █████│ │
                  │███████
 50,148               ██│█
                         ██
                          █         ││
                          █│        ██
 44,992                   ████ │ ││██
                          │█████████
                          │  │██││
                              │
 39,837
        ┼──────────────────────────────
    vol                   █
                 ██       ██  █
                ███ █    ███ ██
                ██████████████████ ██
        20:00       04:00        16:00
        01/12       04/12        06/12
```

## Self-Hosted API

One command starts a FastAPI server with live market data endpoints:

```bash
tickerflow serve --port 8000
```

Then:

```bash
curl 'localhost:8000/ohlcv/BTCUSDT?interval=1h&limit=5'
curl localhost:8000/providers/BTCUSDT
curl localhost:8000/health
```

All three return JSON, and `/ohlcv` names the provider that served the bars. The server adds no rate limit of its own; each provider's limits still apply.

By default the server listens on `127.0.0.1` only and allows any CORS origin; pass `--host 0.0.0.0` to open it to your network.

Requires: `pip install "tickerflow[serve]"`

## DataFrame Output

`fetch_df` takes the same arguments as `fetch`:

```python
df = await fetch_df("ETHUSDT", interval="5m", limit=288)
print(df.describe())
```

Returns a `pandas.DataFrame` with columns `time` (UTC datetime), `open`, `high`, `low`, `close`, `volume`; `df.attrs["provider"]` names the provider that served it.

Requires: `pip install "tickerflow[pandas]"`

## Pydantic AI Integration

Use tickerflow as a tool in your [Pydantic AI](https://github.com/pydantic/pydantic-ai) agents. The model below runs through OpenRouter and reads `OPENROUTER_API_KEY`; any model Pydantic AI supports can take its place:

```python
from pydantic_ai import Agent
from tickerflow import NoDataError, fetch

agent = Agent("openrouter:google/gemini-3.8-flash", instructions="You are a market analyst.")

@agent.tool_plain
async def fetch_market_data(symbol: str, interval: str = "1d", limit: int = 30) -> str:
    """Fetch OHLCV bars for a crypto, stock or forex ticker."""
    try:
        candles = await fetch(symbol, interval=interval, limit=limit)
    except (NoDataError, ValueError) as e:
        return f"No data for {symbol}: {e}"
    closes = ", ".join(f"{c.close:.2f}" for c in candles)
    return f"{symbol} {interval} closes, oldest first: {closes}"

result = agent.run_sync("How has BTCUSDT moved over the last week?")
print(result.output)
```

[examples/pydantic_ai_agent.py](https://github.com/FaustoS88/tickerflow/blob/main/examples/pydantic_ai_agent.py) is a complete agent on the same model, with structured output and a provider chain you set per run.

Requires: `pip install "tickerflow[ai]"`

## Providers

The symbol decides the asset class and the chain:

```
BTCUSDT  →  Binance  →  OKX  →  CoinGecko  →  Kraken  →  KuCoin  →  yfinance
AAPL     →  yfinance  →  Tiingo  →  Finnhub
RY.TO    →  yfinance  →  Finnhub
EURUSD   →  yfinance  →  Finnhub
```

| Provider  | Key required | Asset classes         | Intervals                                  | Date ranges                                     |
|-----------|--------------|-----------------------|--------------------------------------------|-------------------------------------------------|
| Binance   | No           | Crypto                | All of `tickerflow.INTERVALS`              | Yes, paged                                      |
| OKX       | No           | Crypto                | All of `tickerflow.INTERVALS` but `8h`     | Yes, paged                                      |
| KuCoin    | No           | Crypto                | `1m` `5m` `15m` `30m` `1h` `4h` `1d` `1w`  | Yes, paged                                      |
| Kraken    | No           | Crypto                | `1m` `5m` `15m` `30m` `1h` `4h` `1d` `1w`  | Last 720 bars                                   |
| CoinGecko | No           | Crypto                | `4h`, up to 180 bars                       | No                                              |
| yfinance  | No           | Stocks, forex, crypto | `1m` `5m` `15m` `30m` `1h` `4h` `1d` `1w` `1M` | Yes: `1m` 7 days back, `5m`, `15m` and `30m` 59 days, `1h` and `4h` 729 days |
| Tiingo    | Yes (free)   | Stocks, ETFs          | `1m` `5m` `15m` `30m` `1h` `4h` `1d` `1w`  | `1m` to `4h`, paged                             |
| Finnhub   | Yes (paid)   | Stocks, forex         | `1m` `5m` `15m` `30m` `1h` `1d` `1w`       | No                                              |

Rules worth knowing:

- Without API keys, stocks and forex have one source, yfinance. A free `TIINGO_API_KEY` adds a fallback for stocks, with intraday date ranges further back than Yahoo's, and a paid-plan `FINNHUB_API_KEY` adds one for stocks and forex; Finnhub's free plan serves no candles. Both need their extra installed.
- Binance turns some regions away with HTTP 451, GitHub's hosted runners among them; there the next provider in the chain serves the bars.
- [Data Terms](#data-terms) links each provider's terms on market data.
- Bars whose `provider` is `tiingo` come from [Tiingo](https://www.tiingo.com), whose [developer program](https://www.tiingo.com/documentation/appendix/developers) asks that Tiingo be clearly attributed as the data source.
- CoinGecko bars, yfinance forex bars and Tiingo intraday bars carry zero volume, and CoinGecko prices stablecoin pairs in USD.
- Crypto pairs quoted in fiat, such as `BTCEUR`, are read as forex and return no data. A symbol that matches no pattern tries every provider.
- Bars whose `provider` is `kraken` come from [Kraken](https://www.kraken.com), which prefers to be credited, typically as "Market Data: Kraken".

## Intervals

| Asset class | `1s` `5s` `15s` `30s` | `1m` | `5m` | `15m` | `30m` | `1h` | `4h` | `1d` | `1w` | `1M` |
|-------------|:---------------------:|:----:|:----:|:-----:|:-----:|:----:|:----:|:----:|:----:|:----:|
| Crypto      | ✓                     | ✓    | ✓    | ✓     | ✓     | ✓    | ✓    | ✓    | ✓    | ✓    |
| Stocks      |                       | ✓    | ✓    | ✓     | ✓     | ✓    | ✓    | ✓    | ✓    | ✓    |
| Forex       |                       | ✓    | ✓    | ✓     | ✓     | ✓    | ✓    | ✓    | ✓    | ✓    |

Bars under a minute come from Binance and OKX. OKX serves all four; Binance serves `1s`, and tickerflow builds the `5s`, `15s` and `30s` bars from them. Binance sends 1,000 `1s` bars per request, so 100 `30s` bars take three requests. OKX keeps months of sub-minute bars, Binance years.

Binance also serves `3m`, `2h`, `6h`, `8h`, `12h` and `3d`, and OKX all of them but `8h`, with `3d` bars that open on other days than Binance's; `tickerflow.INTERVALS` lists every interval `fetch` accepts. On stocks, yfinance opens `4h` bars at the session open and four hours later, so a US session ends with a shorter bar; on forex, it opens them every four hours from midnight London time. Tiingo's `1h` and `4h` bars also start at the session open. yfinance builds `30m` bars from Yahoo's `15m` bars, and opens monthly bars at midnight on the first of the month, exchange time, which for forex is London time.

## Data Terms

tickerflow fetches the bars from your machine, with your own key where a provider needs one, and each provider's terms govern the data it serves. Several of them allow personal or non-commercial use only, and some limit automated access, storing the data or showing it to others. `providers=` limits the chain to the providers you name.

| Provider  | Terms | On market data |
|-----------|-------|----------------|
| Binance   | [Terms of Use](https://www.binance.com/en/terms) | Binance's [API documentation](https://developers.binance.com/en/docs/products/spot/PROD-TERMS-OF-USE) says its products and services are subject to these terms; that page has no terms of its own on market data. |
| OKX       | [API Agreement](https://www.okx.com/help/okx-api-agreement), §3.2 and §9.4 | Market data, public candles included, only for your own personal, non-commercial trading and account management; no redistribution or display to others without OKX's written consent. |
| KuCoin    | [Terms of Use](https://www.kucoin.com/legal/terms-of-use), chapter 14 | No copying, distribution or commercial use of the platform's information, and no systematic collection of it into databases, without KuCoin's written consent. |
| Kraken    | [Terms of Service](https://www.kraken.com/legal/global-terms), §§8–9 ([EEA](https://www.kraken.com/legal/eea-terms), §11) | Use of its content for your own benefit only; no sharing it with third parties and no bots, scripts or other automation; no third-party applications that interact with it without Kraken's prior written consent. Asked about tickerflow by email in December 2026, Kraken's market data team answered that software that interacts with its API needs no license or written approval, and that its market data may be collected programmatically as long as it stays for your own benefit: not sold, redistributed, published as a data service or made available to third parties. |
| CoinGecko | [API Terms](https://www.coingecko.com/en/api_terms), §4 and §6 | Attribution to CoinGecko ("Powered by Coingecko"), cached data refreshed at least every 24 hours, and no resale or redistribution of access to the API. Its [keyless API](https://docs.coingecko.com/docs/keyless-public-api), the one tickerflow calls, is presented as useful for prototyping, open-source projects and educational use. |
| yfinance  | Yahoo's [Terms of Service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html), §2 | No collection of data by automated means without Yahoo's prior permission, and no commercial use; Yahoo Finance's [data disclaimer](https://help.yahoo.com/kb/finance-for-web/SLN2310.html) forbids redistributing its data. [yfinance](https://github.com/ranaroussi/yfinance) says Yahoo's API is "intended for personal use only". |
| Tiingo    | [Terms of Use](https://www.tiingo.com/tos), §1.6 and §7.3 | Internal use only, and redistribution only with Tiingo's permission; on the free plan the data may not be stored, only held in memory for the operation it was fetched for. Its [developer program](https://www.tiingo.com/documentation/appendix/developers) covers software in which each user sets their own key, with Tiingo credited as the data source. |
| Finnhub   | [Terms of Service](https://finnhub.io/terms-of-service) | Every plan listed on Finnhub's website is for personal use only unless stated otherwise, and neither the data nor results derived from it may be shared without Finnhub's written approval. |

These are summaries of the texts as read on 7 December 2026; the linked texts are what apply.

## Caching

Responses are cached in memory with a TTL per interval:

| Interval | TTL    |
|----------|--------|
| `1s`     | 1s     |
| `5s`     | 2s     |
| `15s`    | 5s     |
| `30s`    | 15s    |
| `1m`     | 30s    |
| `3m`     | 90s    |
| `5m`     | 2 min  |
| `15m`    | 5 min  |
| `30m`    | 10 min |
| `1h`     | 30 min |
| `2h`     | 1h     |
| `4h`     | 2h     |
| `6h`     | 3h     |
| `8h`     | 4h     |
| `12h`    | 4h     |
| `1d`     | 4h     |
| `3d`     | 12h    |
| `1w`     | 24h    |
| `1M`     | 24h    |

On exchanges the last bar is the current, unfinished one, and a cached result is reused for its interval's TTL (4 hours for `1d`). Disable the cache with `OHLCV_CACHE_ENABLED=false`.

Bars from Tiingo are not cached, so each call that reaches Tiingo sends it a new request. Tiingo's [Terms of Use](https://www.tiingo.com/tos), §1.6, let free-plan data be held in memory only for the operation it was fetched for. tickerflow does not know which plan a key is on, so this holds for every key.

## Examples

Runnable scripts in [examples/](https://github.com/FaustoS88/tickerflow/tree/main/examples):

- [basic_fetch.py](https://github.com/FaustoS88/tickerflow/blob/main/examples/basic_fetch.py): candles for crypto, stocks and forex
- [multi_provider.py](https://github.com/FaustoS88/tickerflow/blob/main/examples/multi_provider.py): provider chains and fallback
- [pandas_output.py](https://github.com/FaustoS88/tickerflow/blob/main/examples/pandas_output.py): DataFrame output for quick analysis
- [pydantic_ai_agent.py](https://github.com/FaustoS88/tickerflow/blob/main/examples/pydantic_ai_agent.py): an AI agent with a market data tool and structured output

## Roadmap

**Shipped in v0.2**
- pandas DataFrame output
- `tickerflow serve`, a self-hosted FastAPI market data API
- `tickerflow chart`, terminal candlestick charts
- Pydantic AI integration example

**Shipped in v0.3**
- Date ranges with pagination where the exchange allows it
- Errors that give each provider's reason, and results that name the provider

**Shipped in v0.4**
- `4h`, `30m` and monthly bars for stocks and forex without an API key
- OKX for crypto where Binance answers HTTP 451
- Intraday stock bars and their date ranges from Tiingo, with a free key
- A Data Terms section that links each provider's terms

**Planned**
- A Bybit provider
- WebSocket streaming
- Batch fetching of many symbols within each provider's rate limits

## Contributing

See [CONTRIBUTING.md](https://github.com/FaustoS88/tickerflow/blob/main/CONTRIBUTING.md) for development setup, how to add providers, and PR guidelines.

## License

MIT
