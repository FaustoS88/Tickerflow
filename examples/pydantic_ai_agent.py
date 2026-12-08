"""Example — Pydantic AI agent with tickerflow as a market data tool.

This agent can answer natural language questions about market data by
fetching live OHLCV candles using tickerflow under the hood.

Install:
    pip install "tickerflow[ai]"

Set your OpenRouter API key:
    export OPENROUTER_API_KEY=sk-or-...

Run:
    python examples/pydantic_ai_agent.py
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass

from dotenv import load_dotenv
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext

from tickerflow import NoDataError, fetch

load_dotenv()


@dataclass
class Dependencies:
    """Runtime dependencies injected per run."""

    # None keeps the default chain; ["okx"] uses OKX alone, e.g. where Binance answers HTTP 451
    providers: list[str] | None = None


class MarketAnalysis(BaseModel):
    """Structured output from the market data agent."""

    symbol: str
    interval: str
    summary: str
    current_price: float | None = None
    price_change_pct: float | None = None
    recommendation: str | None = None


agent = Agent(
    "openrouter:google/gemini-3.8-flash",
    deps_type=Dependencies,
    output_type=MarketAnalysis,
    instructions=(
        "You are a market data analyst. When asked about a ticker, "
        "use the fetch_market_data tool to get recent candles, then "
        "provide a concise analysis including current price, recent trend, "
        "and a brief recommendation. Be factual and data-driven."
    ),
    # the model is built when a run needs it, so the module imports without OPENROUTER_API_KEY
    defer_model_check=True,
)


@agent.tool
async def fetch_market_data(
    ctx: RunContext[Dependencies],
    symbol: str,
    interval: str = "1d",
    limit: int = 30,
) -> str:
    """Fetch OHLCV candles for any crypto, stock, or forex ticker.

    Args:
        ctx:      Run context with the provider chain.
        symbol:   Ticker — e.g. BTCUSDT, AAPL, EURUSD, RY.TO
        interval: Bar size — 1s, 5s, 15s, 30s, 1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d,
                  3d, 1w, 1M
        limit:    Number of bars to retrieve (default 30)
    """
    try:
        candles = await fetch(
            symbol.upper(), interval=interval, limit=limit, providers=ctx.deps.providers
        )
    except (NoDataError, ValueError) as e:
        return f"No data available for {symbol}: {e}"

    lines = [f"{'time':>12}  {'open':>10}  {'high':>10}  {'low':>10}  {'close':>10}  {'volume':>14}"]
    for c in candles[-10:]:  # return last 10 to keep context short
        lines.append(
            f"{c.time:>12}  {c.open:>10.4f}  {c.high:>10.4f}  "
            f"{c.low:>10.4f}  {c.close:>10.4f}  {c.volume:>14.2f}"
        )

    return (
        f"{symbol.upper()} — {len(candles)} candles ({interval})\n"
        + "\n".join(lines)
    )


async def main() -> None:
    if not os.getenv("OPENROUTER_API_KEY"):
        print("Set OPENROUTER_API_KEY=sk-or-... to run live queries.")
        return

    deps = Dependencies()
    questions = [
        "What's the current Bitcoin price and how has it moved this week?",
        "How has AAPL moved over the last 10 days?",
    ]

    for question in questions:
        print(f"\n{'=' * 60}")
        print(f"Q: {question}")
        print("=" * 60)

        result = await agent.run(question, deps=deps)
        analysis = result.output
        print(f"\nSymbol:   {analysis.symbol}")
        print(f"Interval: {analysis.interval}")
        print(f"Summary:  {analysis.summary}")
        if analysis.current_price is not None:
            print(f"Price:    ${analysis.current_price:,.2f}")
        if analysis.price_change_pct is not None:
            print(f"Change:   {analysis.price_change_pct:+.2f}%")
        if analysis.recommendation:
            print(f"Take:     {analysis.recommendation}")


if __name__ == "__main__":
    asyncio.run(main())
