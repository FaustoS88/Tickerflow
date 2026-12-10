# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

The project was called `ohlcv-hub` from 2026-02-22 (repository and import name), `ohlcv-router` from 2026-03-14 (on PyPI as 0.1.0 to 0.1.2) and `tickerflow` from 2026-08-03 (on PyPI from 0.2.0).

---

## [Unreleased]

### Changed

- The table from `tickerflow fetch` shows when each bar opens as a UTC date and time, under `time (UTC)`, with seconds for `1s` to `30s` bars. `--csv`, `--json`, `Candle.time` and the API keep Unix seconds.

## [0.5.0] — 2026-12-09

### Added
- `1s`, `5s`, `15s` and `30s` bars for crypto. OKX serves all four, and Binance serves `1s` bars, from which tickerflow builds the other three. `tickerflow chart` labels the time axis to the second for them.

### Changed
- Tiingo and Finnhub raise `ProviderError` when their API key is not set, like their other failures. The reason `NoDataError` gives for them reads the same.
- The README's Pydantic AI snippet runs on the example's model through OpenRouter and asks the agent a question, and its Terminal Chart section shows the chart in color, recorded with `vhs chart.tape`.

## [0.4.1] — 2026-12-08

### Changed
- The Pydantic AI example defines its dependencies, agent and tool once at module level, as the Pydantic AI docs do, and `run(model=...)` swaps the model for one run. `Dependencies(providers=...)` sets the provider chain for a run, and the README snippet registers its tool with `tool_plain`.
- The default chains include Kraken, so crypto symbols try Binance, OKX, CoinGecko, Kraken, KuCoin and yfinance, and a symbol that matches no pattern tries every provider. Asked about tickerflow, Kraken's market data team answered that software that interacts with its API needs no license or written approval, and that the data must stay for the benefit of whoever fetches it.

### Fixed
- The local API server (`tickerflow serve`) accepts every interval `fetch` accepts, `30m` and `1M` among them. The cache keeps each interval's bars for a TTL that fits its length, 24 hours for `1M` and 12 hours for `3d`, and the help of `tickerflow fetch` and `tickerflow chart` lists every interval.
- The Pydantic AI example runs on `openrouter:google/gemini-3.8-flash`. OpenRouter does not serve `google/gemini-2.5-flash`, the model of the 0.4.0 example.

## [0.4.0] — 2026-12-07

### Added
- yfinance serves `4h` bars, so `fetch("AAPL", "4h")` and `fetch("EURUSD", "4h")` return bars without an API key. Its stock bars open at the session open and four hours later, and its forex bars every four hours from midnight London time.
- yfinance serves `30m` and `1M` bars, so `fetch("AAPL", "30m")` and `fetch("EURUSD", "1M")` return bars without an API key. yfinance builds its `30m` bars from Yahoo's `15m` bars, so they reach 59 days back like `15m`. Its monthly bars open at midnight on the first of the month, exchange time (London time for forex).
- OKX serves crypto bars without an API key, right after Binance in the crypto chain, so `fetch("BTCUSDT", "3d")` and `fetch("BTCUSDT", "12h")` return bars even where Binance answers HTTP 451. It has every interval but `8h`, pages date ranges back from the newest bar, and opens bars of `6h` and longer on UTC boundaries. OKX's API Agreement allows use of its market data only for your own personal, non-commercial trading and account management; `providers=` without `okx` leaves OKX out.
- With `TIINGO_API_KEY` set, Tiingo serves stock bars from `1m` to `4h` and pages their date ranges back, so `fetch("AAPL", "1h", start=datetime(2020, 1, 2, tzinfo=UTC), end=datetime(2020, 1, 3, tzinfo=UTC))` returns bars older than the 729 days Yahoo serves. Its `1h` and `4h` bars open at the session open, like yfinance's, and its intraday bars carry zero volume.
- The README's Data Terms section links each provider's terms and sums up in one line what the linked pages say about its market data.

### Changed
- `tickerflow fetch --help` lists all eight providers that `--provider` accepts.
- When `FINNHUB_API_KEY` is not set, or Finnhub answers HTTP 403 to a key without candle access, Finnhub's reason in `NoDataError` says that Finnhub candles need a paid plan. It links to Finnhub's pricing page.
- `tickerflow chart` labels intraday charts with bar times in UTC and puts the date below wherever it changes. Daily and longer charts keep their dates.
- Bars from Tiingo stay out of the cache, so each call that reaches Tiingo sends it a new request. Tiingo's Terms of Use let free-plan data be held in memory only for the operation it was fetched for.
- Kraken leaves the default chains, so crypto symbols try Binance, OKX, CoinGecko, KuCoin and yfinance, and a symbol that matches no pattern tries every provider but Kraken. `providers=["kraken"]` and `--provider kraken` still reach it. Kraken's Terms of Service require written consent before a third-party application interacts with its content.

## [0.3.0] — 2026-11-26

### Added
- `fetch` takes `start` and `end` for a date range. Binance and KuCoin page back from the newest bar, yfinance asks Yahoo for the range, and Kraken serves ranges inside its last 720 bars. On Binance and KuCoin a `limit` above one request's cap is paged too.
- `fetch_df` returns a pandas DataFrame, with the provider that served it in `df.attrs["provider"]`.
- `fetch` returns `Candles`, a list whose `provider` attribute names the provider that served it; the server's `/ohlcv` answer has a `provider` field.
- `providers=` tries the named providers in that order; `timeout=` (30 seconds by default) bounds the whole chain, yfinance included.
- `tickerflow.INTERVALS` lists the intervals `fetch` accepts.

### Changed
- When no provider serves the bars, `fetch` raises `NoDataError` with each provider's reason in its message and in `.reasons`, instead of returning `None`. The CLI and the server show that message.
- Providers raise `ProviderError` with the reason (HTTP status, API error, unsupported interval or range) instead of returning `None`, which now means no bars. Finnhub errors show `***` in place of the API key.
- An unknown interval or provider, a `limit` below 1 or an empty range raise `ValueError` before any request.
- `tickerflow serve` listens on 127.0.0.1 by default; `--host 0.0.0.0` opens it to the network.
- The `dev` extra installs mypy, and a test type-checks the first README example.

### Removed
- `fetch(..., as_dataframe=True)`: use `fetch_df`.

## [0.2.6] — 2026-11-25

### Added
- Python 3.14: CI runs the tests on Python 3.11 to 3.14 and the classifiers list 3.14.
- A weekly job makes a real request to each provider that needs no key and fails when ETHBTC is not priced in BTC.

### Fixed
- Binance opens one HTTP session per request, so a second `asyncio.run` in the same process is served by Binance again instead of falling through to another provider.
- CoinGecko prices each pair in its quote currency (stablecoins in USD), serves only `4h` (its free API has no daily bars) and stamps candles at their open time, like the exchanges.
- Every aiohttp provider stops waiting after 10 seconds, so a silent upstream hands over to the next one.
- yfinance and Tiingo download a window sized for weekends, holidays and trading hours, so stocks and forex return the `limit` bars asked for, up to Yahoo's intraday look-back (AAPL `1h` with limit 100 gave 26 bars, now 100). yfinance intraday requests stay inside that look-back.

### Changed
- `teardown()` has nothing left to close and is kept as a no-op for compatibility.
- Releases are published from a version tag by GitHub Actions, only after the tests pass, through PyPI trusted publishing; the tag must match the package version.
- The package drops the empty `chart` extra; `tickerflow chart` needs no extra.
- aiohttp has no upper bound any more (was `<3.11.0`), so tickerflow installs next to ccxt 4.5.94 and litellm 1.111.0, which need aiohttp 3.14. The tests run against a local aiohttp server instead of aioresponses, which is gone from the `dev` extra.

## [0.2.5] — 2026-08-04

### Changed
- `tickerflow chart` draws ANSI candlesticks with the standard library instead of plotext, so the `chart` extra installs nothing and is kept for compatibility. `--no-color` prints the chart without colours.

### Fixed
- Install hints quote the extras (`pip install "tickerflow[serve]"`), so they work in zsh.

## [0.2.4] — 2026-08-03

### Fixed
- `teardown()` closes only the providers that were created, so a crypto-only run no longer imports yfinance at shutdown.

## [0.2.3] — 2026-08-03

### Changed
- Providers are built only when the fallback chain reaches them, and `registry.pick()` returns provider names instead of provider instances.

### Fixed
- A provider that cannot be imported or built, or that raises while fetching, hands over to the next one instead of stopping `fetch`.
- `tickerflow fetch --provider` ignores case, and `tickerflow serve` reports the installed version instead of 0.2.0.

## [0.2.2] — 2026-08-03

### Fixed
- README images use absolute URLs, so they show on PyPI.
- Stock symbols follow one pattern, `^\^?[A-Z]{1,5}$`, in every provider and in the registry: Tiingo now accepts index symbols such as `^GSPC`, and yfinance, Finnhub and the registry accept index symbols of up to five letters after the caret (before, any length).
- `teardown()` closes the HTTP session of every provider, not only Binance's.

## [0.2.1] — 2026-08-03

### Changed
- README drops the PyPI downloads badge.

## [0.2.0] — 2026-08-03

### Added
- **pandas DataFrame output** — `await fetch("BTCUSDT", as_dataframe=True)` returns a `pd.DataFrame` with UTC datetime `time` column. Requires `pip install tickerflow[pandas]`
- **`tickerflow serve`** — self-hosted FastAPI market data API. `GET /ohlcv/{symbol}`, `/providers/{symbol}`, `/health`. Requires `pip install tickerflow[serve]`
- **`tickerflow chart`** — terminal chart rendering with price lines and volume subplot via plotext. Requires `pip install tickerflow[chart]`
- **`--json` CLI flag** — output candles as JSON array alongside existing `--csv`
- **Pydantic AI integration example** — `examples/pydantic_ai_agent.py` showing tickerflow as a tool in a Pydantic AI v2 agent
- **`ai`, `serve`, `chart`, `pandas`, `all` optional dependency groups** in pyproject.toml
- **CONTRIBUTING.md** — development setup, provider addition guide, PR process
- **GitHub issue templates** — feature request and bug report
- **VHS demo tape** — `demo.tape` for recording terminal GIF demos

### Changed
- README completely rewritten — new hero section, removed ccxt comparison table, added sections for serve/chart/DataFrame/AI integration, "Why This Exists" story section
- `pyproject.toml` keywords expanded for PyPI/GitHub discoverability
- Development status promoted to Beta
- Python 3.13 added to classifiers
- aiohttp capped below 3.11 (`aiohttp<3.11.0`)

## [0.1.2] — 2026-03-14

### Added
- In-memory TTL cache in `tickerflow.cache` — interval-aware expiry (30s for `1m` up to 24h for `1w`)
- Cache integrated into `registry.fetch()` — hit avoids all provider calls, miss populates on success
- `OHLCV_CACHE_ENABLED=false` env var to disable cache process-wide
- `cache.clear()` and `cache.size()` for testing and CLI tooling
- 26 cache tests covering TTL expiry, eviction, env toggle, and registry integration
- README Caching section with TTL table and usage examples

## [0.1.1] — 2026-03-14

### Changed
- README roadmap: replace GitHub-flavored checkboxes with plain text (renders correctly on PyPI)
- Roadmap updated to reflect current state — all v0.1.0 items complete, new planned items added

---

## [0.1.0] — 2026-03-14

### Added
- `KuCoinProvider` — public REST API, no key, `BASE-QUOTE` symbol normalisation, all intervals, 1500 bars
- `KrakenProvider` — public REST API for crypto OHLCV, no key required; BTC→XBT symbol mapping; all standard intervals
- `CoinGeckoProvider` — crypto OHLCV with no API key; 4h and 1d granularity via auto-detection
- GitHub Actions release workflow — publishes to PyPI on `v*` tag push

### Fixed
- Logging added to registry fallback chain — silent `None` returns now emit `debug`/`warning` diagnostics

---

## [0.0.5] — 2026-03-03

### Added
- CLI tool: `tickerflow fetch SYMBOL INTERVAL LIMIT [--provider] [--csv]` via click
- `examples/basic_fetch.py` and `examples/multi_provider.py`
- GitHub Actions CI — pytest + ruff on Python 3.11 and 3.12

### Fixed
- Session reuse in `BinanceProvider` — single `aiohttp.ClientSession` per instance
- Close session on CLI exit via `registry.teardown()`
- Move `click` to core dependencies (was optional, broke CLI install)

---

## [0.0.4] — 2026-02-25

### Added
- `FinnhubProvider` — US stock candles and forex quotes via OANDA format
- `TiingoProvider` — daily and weekly bars for stocks and ETFs; requires `TIINGO_API_KEY`
- Tiingo and Finnhub wired into `registry.pick()` routing chains

### Fixed
- `build-backend` value in `pyproject.toml` (`setuptools.build_meta`)
- Replace `respx` with `aioresponses` in dev dependencies

---

## [0.0.3] — 2026-02-23

### Added
- `YFinanceProvider` — stocks, forex, and crypto via yfinance
- `py.typed` marker for typed package consumers

---

## [0.0.2] — 2026-02-22

### Added
- `BinanceProvider` — crypto OHLCV via Binance klines endpoint
- `OHLCVProvider` abstract base class and `Candle` model
- Provider registry with asset-class-based routing

---

## [0.0.1] — 2026-02-22

### Added
- Initial project scaffold — `pyproject.toml`, package structure, README
