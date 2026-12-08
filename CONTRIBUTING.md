# Contributing to tickerflow

Thanks for considering a contribution! This guide will get you set up.

## Development Setup

```bash
# Clone the repo
git clone https://github.com/FaustoS88/tickerflow.git
cd tickerflow

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install every extra and the dev tools, as the CI does
pip install -e ".[dev,all]"
```

## Running Tests

```bash
pytest tests/ -v
```

All tests use mocked HTTP responses — no API keys or network access needed. The exception is `tests/test_live.py`, which makes real requests to the providers and runs only with `TICKERFLOW_LIVE=1`; its Tiingo tests also need the `tiingo` extra and `TIINGO_API_KEY`. The Live workflow runs it every Monday and on pull requests that change it, with the repository's Tiingo key.

## Code Style

We use [ruff](https://docs.astral.sh/ruff/) for linting, as the CI does:

```bash
ruff check src tests
```

Rules:
- **Type hints everywhere** — the package ships `py.typed`
- **Line length**: 100 characters
- **Docstrings**: required for public functions and classes

## Adding a New Provider

The provider architecture makes this straightforward. Here's the pattern:

### 1. Create `src/tickerflow/providers/your_provider.py`

```python
from __future__ import annotations
import logging
from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.base import OHLCVProvider

logger = logging.getLogger(__name__)

class YourProvider(OHLCVProvider):
    name = "your_provider"

    def supports(self, symbol: str) -> bool:
        # Return True if this provider can handle the symbol
        ...

    async def fetch(self, symbol: str, interval: str, limit: int) -> list[Candle] | None:
        # Return the last `limit` candles, oldest first, or None when there are none.
        # Raise ProviderError("<reason>") when the request fails or the interval is not served;
        # the reason shows up in NoDataError.
        ...
```

### 2. Wire it into the registry

In `src/tickerflow/registry.py`:
- Add the provider to `_FACTORIES`: `"your_provider": _lazy("tickerflow.providers.your_provider.YourProvider")`
- Add the provider to the appropriate chain(s) in `pick()`

In `src/tickerflow/cli.py`, add its name to the help of `--provider`.

### 3. Add tests

Create `tests/test_your_provider.py`. For an aiohttp provider, add its URL constant to the `upstream` fixture in `tests/conftest.py`, then set replies in each test with `upstream.reply(prefix, payload, status=...)`: the provider talks to a local server, never the network.

If the provider needs no API key, add one real request for it to `tests/test_live.py`.

### 4. Update docs

- Add the provider to the routing table in `README.md`
- Add a changelog entry

## Pull Request Process

1. Fork the repo and create a feature branch
2. Make your changes with tests
3. Run `pytest tests/ -v` and `ruff check src tests`
4. Open a PR with a clear description of what changed and why

## Good First Issues

Look for issues labelled [`good first issue`](https://github.com/FaustoS88/tickerflow/labels/good%20first%20issue) — these are specifically scoped for new contributors.
