"""Tests for stdlib terminal candlestick chart rendering."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tickerflow.chart import render, render_chart
from tickerflow.models import Candle


def sample_candles() -> list[Candle]:
    return [
        Candle(time=1700000000, open=100.0, high=110.0, low=95.0, close=105.0, volume=1000.0),
        Candle(time=1700086400, open=105.0, high=115.0, low=100.0, close=112.0, volume=1500.0),
        Candle(time=1700172800, open=112.0, high=120.0, low=108.0, close=102.0, volume=2000.0),
    ]


def test_render_chart_returns_nonempty_string() -> None:
    candles = sample_candles()
    output = render(candles, symbol="BTCUSDT", interval="1d", color=False)
    assert "BTCUSDT" in output
    assert "1d" in output
    assert "vol" in output


def test_render_chart_empty_candles() -> None:
    output = render([], symbol="BTCUSDT", interval="1d")
    assert "No candles to chart" in output


def test_render_chart_helper(capsys) -> None:
    candles = sample_candles()
    render_chart(candles, symbol="AAPL", interval="1d")
    captured = capsys.readouterr()
    assert "AAPL" in captured.out


@pytest.mark.parametrize(
    ("step", "start", "times", "dates"),
    [
        (5, "2026-12-01 12:00", ["12:00:00", "12:01:10", "12:02:25"], ["01/12"]),
        (900, "2026-12-06 06:00", ["06:00", "09:30", "13:15"], ["06/12"]),
        (14_400, "2026-12-01 00:00", ["00:00", "08:00", "20:00"], ["01/12", "03/12", "05/12"]),
        (43_200, "2026-12-01 00:00", ["00:00", "00:00", "12:00"], ["01/12", "08/12", "15/12"]),
        (86_400, "2026-11-07 00:00", None, ["07/11", "21/11", "06/12"]),
    ],
    ids=[
        "5s-inside-three-minutes", "15m-inside-one-day", "4h-over-five-days",
        "12h-over-two-weeks", "1d",
    ],
)
def test_render_labels_the_x_axis_by_bar_size(
    step: int, start: str, times: list[str] | None, dates: list[str]
) -> None:
    t0 = int(datetime.strptime(start, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp())
    candles = [
        Candle(time=t0 + i * step, open=100.0, high=101.0, low=99.0, close=100.5, volume=1.0)
        for i in range(30)
    ]
    *_, above, last = render(candles, color=False).splitlines()
    assert last.split() == dates
    if times is None:
        assert ":" not in above
    else:
        assert above.split() == times
