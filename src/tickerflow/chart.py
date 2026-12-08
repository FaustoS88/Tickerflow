"""Terminal candlestick charts — pure stdlib, ANSI colors.

Renders an OHLC candlestick chart with a volume pane below,
green/red coloring, and a date x-axis with the time on intraday charts,
to the second on charts of bars under a minute.
Zero third-party plotting dependencies.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from itertools import pairwise

from tickerflow.models import Candle

_RESET, _DIM = "\033[0m", "\033[2m"
_GREEN, _RED = "\033[32m", "\033[31m"
_BODY, _WICK, _VOL = "█", "│", "█"
MAX_COLS = 60


def _color() -> bool:
    return not (os.getenv("NO_COLOR") or os.getenv("TICKERFLOW_NO_COLOR")) and sys.stdout.isatty()


def _p(text: str, code: str, on: bool) -> str:
    return f"{code}{text}{_RESET}" if on else text


def _fmt(p: float) -> str:
    return f"{p:,.0f}" if p >= 1000 else (f"{p:,.2f}" if p >= 1 else f"{p:.4f}")


def _date(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%d/%m")


def _clock(ts: int, seconds: bool) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%H:%M:%S" if seconds else "%H:%M")


def render(
    candles: list[Candle],
    symbol: str = "",
    interval: str = "",
    height: int = 18,
    color: bool | None = None,
) -> str:
    """Render an OHLC candlestick chart with volume pane as a string."""
    if not candles:
        return f"No candles to chart for {symbol}."
    on = _color() if color is None else color
    # Intraday = bars under 20 h apart (daily bars move by an hour with DST), before downsampling
    gap = min((b.time - a.time for a, b in pairwise(candles)), default=86_400)
    intraday, seconds = gap < 72_000, gap < 60

    # Downsample very long series so it fits a terminal
    if len(candles) > MAX_COLS:
        step = len(candles) / MAX_COLS
        candles = [candles[int(i * step)] for i in range(MAX_COLS)]
    n = len(candles)

    lo, hi = min(c.low for c in candles), max(c.high for c in candles)
    pad = (hi - lo) * 0.05 or hi * 0.01 or 1
    lo, hi = lo - pad, hi + pad
    rows = height
    axis_w = max(len(_fmt(hi)), len(_fmt(lo))) + 1

    def row(price: float) -> int:  # 0 = top
        return round((hi - price) / (hi - lo) * (rows - 1))

    grid = [[" "] * n for _ in range(rows)]
    codes = [[""] * n for _ in range(rows)]
    for i, c in enumerate(candles):
        up = c.close >= c.open
        r_hi, r_lo, r_o, r_c = row(c.high), row(c.low), row(c.open), row(c.close)
        b_top, b_bot = min(r_o, r_c), max(r_o, r_c)
        code = _GREEN if up else _RED
        for r in range(rows):
            if b_top <= r <= b_bot:
                grid[r][i], codes[r][i] = _BODY, code
            elif r_hi <= r <= r_lo:
                grid[r][i], codes[r][i] = _WICK, _DIM

    title_parts = [symbol.upper(), interval]
    title_str = " · ".join(p for p in title_parts if p)
    header = f"{title_str} · {n} candles" if title_str else f"{n} candles"
    out = [header]

    ticks = {0, rows // 4, rows // 2, (3 * rows) // 4, rows - 1}
    for r in range(rows):
        label = _fmt(hi - (r / (rows - 1)) * (hi - lo)).rjust(axis_w) if r in ticks else " " * axis_w
        line = _p(label, _DIM, on) + " "
        line += "".join(_p(grid[r][i], codes[r][i], on) if grid[r][i] != " " else " " for i in range(n))
        out.append(line)

    # Volume pane (vertical bars, colored by direction)
    vol_rows = 4
    max_vol = max((c.volume for c in candles), default=0) or 1
    out.append(_p(" " * axis_w + " ┼" + "─" * n, _DIM, on))
    for r in range(vol_rows):
        line = _p("vol".rjust(axis_w) if r == 0 else " " * axis_w, _DIM, on) + " "
        for i, c in enumerate(candles):
            h = min(round(c.volume / max_vol * vol_rows), vol_rows)
            filled = r >= vol_rows - h
            line += _p(_VOL, _GREEN if c.close >= c.open else _RED, on) if filled else " "
        out.append(line)

    # X-axis at first / mid / last (skip on overlap): intraday time row, then each date that changes
    mid, width = (n - 1) // 2, 8 if seconds else 5
    picks = [
        (0, candles[0].time), (mid - width // 2, candles[mid].time), (n - width, candles[-1].time)
    ]

    def axis(labels: list[tuple[int, str]]) -> str:
        xs = [" "] * n
        for idx, text in labels:
            for j, ch in enumerate(text):
                if 0 <= idx + j < n and xs[idx + j] == " ":
                    xs[idx + j] = ch
        return _p(" " * (axis_w + 1) + "".join(xs), _DIM, on)

    if intraday:
        out.append(axis([(i, _clock(t, seconds)) for i, t in picks]))
    dates = [_date(t) for _, t in picks]
    out.append(axis([(i, d) for (i, _), d, prev in zip(picks, dates, ["", *dates]) if d != prev]))
    return "\n".join(out)


def render_chart(
    candles: list[Candle],
    symbol: str = "",
    interval: str = "",
) -> None:
    """Print the rendered candlestick chart to stdout."""
    print(render(candles, symbol=symbol, interval=interval))
