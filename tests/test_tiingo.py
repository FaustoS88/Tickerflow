"""Tests for TiingoProvider — mocked requests via unittest.mock."""

from __future__ import annotations

import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from tickerflow.errors import ProviderError
from tickerflow.models import Candle
from tickerflow.providers.tiingo import TiingoProvider

_NEW_YORK = ZoneInfo("America/New_York")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_row(
    date: str = "2024-01-15T00:00:00+00:00",
    open_: float = 150.0,
    high: float = 155.0,
    low: float = 148.0,
    close: float = 153.0,
    volume: float = 1_000_000.0,
    adj: bool = True,
) -> dict:
    if adj:
        return {
            "date": date,
            "adjOpen": open_,
            "adjHigh": high,
            "adjLow": low,
            "adjClose": close,
            "adjVolume": volume,
        }
    return {
        "date": date,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }


@pytest.fixture()
def provider() -> TiingoProvider:
    return TiingoProvider()


# ---------------------------------------------------------------------------
# supports()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "symbol,expected",
    [
        ("AAPL", True),
        ("TSLA", True),
        ("MSFT", True),
        ("SPY", True),
        ("A", True),
        ("GOOGL", True),
        ("WM.TO", True),      # Canadian exchange suffix
        ("RIO.L", True),      # London suffix
        ("BTCUSDT", False),   # crypto — too long for plain stock
        ("EURUSD", False),    # forex — 6 letters but no suffix
        ("BTC-USD", False),   # contains dash
        ("", False),
    ],
)
def test_supports(provider: TiingoProvider, symbol: str, expected: bool) -> None:
    assert provider.supports(symbol) is expected


# ---------------------------------------------------------------------------
# fetch() — interval guard
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_has_no_2h_bars(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with patch("requests.get") as mock_get, pytest.raises(ProviderError, match="no 2h bars"):
        await provider.fetch("AAPL", "2h", 10)
    mock_get.assert_not_called()


@pytest.mark.asyncio
async def test_fetch_raises_without_api_key(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="TIINGO_API_KEY"):
        await provider.fetch("AAPL", "1d", 10)


# ---------------------------------------------------------------------------
# fetch() — happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_daily_returns_candles(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    rows = [_make_row(f"2024-01-{15 + i:02d}T00:00:00+00:00") for i in range(5)]

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = rows

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("AAPL", "1d", 5)

    assert result is not None
    assert len(result) == 5
    assert all(isinstance(c, Candle) for c in result)


@pytest.mark.asyncio
async def test_fetch_weekly_returns_candles(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    rows = [_make_row(f"2024-0{1 + i}-01T00:00:00+00:00") for i in range(3)]

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = rows

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("SPY", "1w", 3)

    assert result is not None
    assert len(result) == 3


@pytest.mark.asyncio
async def test_fetch_uses_adj_fields_when_present(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    row = _make_row(open_=100.0, high=110.0, low=90.0, close=105.0, volume=500_000.0, adj=True)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [row]

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("AAPL", "1d", 1)

    assert result is not None
    c = result[0]
    assert c.open == 100.0
    assert c.high == 110.0
    assert c.low == 90.0
    assert c.close == 105.0
    assert c.volume == 500_000.0


@pytest.mark.asyncio
async def test_fetch_falls_back_to_unadj_fields(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    row = _make_row(open_=200.0, high=210.0, low=195.0, close=205.0, volume=250_000.0, adj=False)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [row]

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("MSFT", "1d", 1)

    assert result is not None
    assert result[0].open == 200.0
    assert result[0].close == 205.0


@pytest.mark.asyncio
async def test_fetch_respects_limit(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    rows = [_make_row(f"2024-01-{i + 1:02d}T00:00:00+00:00") for i in range(20)]

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = rows

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("AAPL", "1d", 5)

    assert result is not None
    assert len(result) == 5


@pytest.mark.asyncio
async def test_fetch_symbol_uppercased_in_url(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [_make_row()]

    with patch("requests.get", return_value=mock_resp) as mock_get:
        await provider.fetch("aapl", "1d", 1)

    called_url = mock_get.call_args[0][0]
    assert "AAPL" in called_url
    assert "aapl" not in called_url


@pytest.mark.asyncio
async def test_fetch_passes_correct_resample_freq(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [_make_row()]

    with patch("requests.get", return_value=mock_resp) as mock_get:
        await provider.fetch("AAPL", "1w", 1)

    params = mock_get.call_args[1]["params"]
    assert params["resampleFreq"] == "weekly"


@pytest.mark.asyncio
async def test_fetch_passes_auth_header(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "my-secret-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [_make_row()]

    with patch("requests.get", return_value=mock_resp) as mock_get:
        await provider.fetch("AAPL", "1d", 1)

    headers = mock_get.call_args[1]["headers"]
    assert "Token my-secret-key" in headers["Authorization"]


# ---------------------------------------------------------------------------
# fetch() — error cases
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_raises_on_http_error(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 404

    with patch("requests.get", return_value=mock_resp), pytest.raises(
        ProviderError, match="HTTP 404"
    ):
        await provider.fetch("AAPL", "1d", 10)


@pytest.mark.asyncio
async def test_fetch_passes_the_network_error_on(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    with patch("requests.get", side_effect=Exception("timeout")), pytest.raises(
        Exception, match="timeout"
    ):
        await provider.fetch("AAPL", "1d", 10)


@pytest.mark.asyncio
async def test_fetch_returns_none_on_empty_response(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = []

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("AAPL", "1d", 10)

    assert result is None


@pytest.mark.asyncio
async def test_fetch_returns_none_when_api_returns_dict(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tiingo error responses return a dict, not a list — should return None."""
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"detail": "Not found."}

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("INVALID", "1d", 10)

    assert result is None


@pytest.mark.asyncio
async def test_fetch_skips_malformed_rows(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")

    good = _make_row()
    bad = {"date": "not-a-date", "adjOpen": "oops"}

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [bad, good]

    with patch("requests.get", return_value=mock_resp):
        result = await provider.fetch("AAPL", "1d", 10)

    assert result is not None
    assert len(result) == 1


# ---------------------------------------------------------------------------
# _download() — unit tests (sync)
# ---------------------------------------------------------------------------

def test_download_returns_list_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_make_row()]
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = rows

    with patch("requests.get", return_value=mock_resp):
        result = TiingoProvider._download(
            "AAPL",
            "daily",
            datetime.datetime(2024, 1, 1, tzinfo=datetime.UTC),
            "key",
        )

    assert result == rows


def test_download_raises_on_non_200(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 500

    with patch("requests.get", return_value=mock_resp), pytest.raises(
        ProviderError, match="HTTP 500"
    ):
        TiingoProvider._download(
            "AAPL",
            "daily",
            datetime.datetime(2024, 1, 1, tzinfo=datetime.UTC),
            "key",
        )


def test_download_passes_the_exception_on() -> None:
    with patch("requests.get", side_effect=ConnectionError("dns failure")), pytest.raises(
        ConnectionError, match="dns failure"
    ):
        TiingoProvider._download(
            "AAPL",
            "daily",
            datetime.datetime(2024, 1, 1, tzinfo=datetime.UTC),
            "key",
        )


# ---------------------------------------------------------------------------
# Intraday bars
# ---------------------------------------------------------------------------

def _session_opens(day: datetime.date, step: int) -> list[int]:
    """Bar opens of a weekday's 9:30-16:00 New York session, every *step* seconds."""
    if day.weekday() >= 5:
        return []
    first = int(datetime.datetime.combine(day, datetime.time(9, 30), _NEW_YORK).timestamp())
    return list(range(first, first + 23_400, step))


def _intraday_row(t: int, price: float = 100.0) -> dict:
    date = datetime.datetime.fromtimestamp(t, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"date": date, "open": price, "high": price + 0.5, "low": price - 0.5, "close": price + 0.25, "volume": 120}


def _price(t: int) -> float:
    """A price that changes every half hour, so a bar missing its first rows opens at another price."""
    return float(t // 1_800 % 1_000)


def _tiingo(url: str, headers: dict, params: dict, timeout: int) -> MagicMock:
    """Like Tiingo: the session bars from startDate to endDate, only the newest 10,000 of them."""
    step = int(params["resampleFreq"].removesuffix("min")) * 60
    day = datetime.date.fromisoformat(params["startDate"])
    opens: list[int] = []
    while day <= datetime.date.fromisoformat(params["endDate"]):
        opens += _session_opens(day, step)
        day += datetime.timedelta(days=1)
    resp = MagicMock(status_code=200)
    resp.json.return_value = [_intraday_row(t, _price(t)) for t in opens[-10_000:]]
    return resp


@pytest.mark.asyncio
async def test_fetch_intraday_reads_rows_without_their_volume(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = [_intraday_row(1_796_394_600, 349.74)]  # 2026-12-04 14:30 UTC
    with patch("requests.get", return_value=mock_resp):
        candles = await provider.fetch("AAPL", "5m", 1)

    assert candles == [Candle(time=1_796_394_600, open=349.74, high=350.24, low=349.24, close=349.99, volume=0.0)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("interval", "freq"),
    [("1m", "1min"), ("5m", "5min"), ("15m", "15min"), ("30m", "30min"), ("1h", "30min"), ("4h", "30min")],
)
async def test_fetch_intraday_asks_the_intraday_endpoint_for_tiingo_bars(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch, interval: str, freq: str
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with patch("requests.get", side_effect=_tiingo) as mock_get:
        await provider.fetch("aapl", interval, 5)

    url = mock_get.call_args.args[0]
    kwargs = mock_get.call_args.kwargs
    assert url == "https://api.tiingo.com/tiingo/equity/intraday/AAPL/prices"
    assert kwargs["params"]["resampleFreq"] == freq
    assert kwargs["headers"]["Authorization"] == "Token test-key"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("day", "interval", "opens"),
    [
        (datetime.date(2026, 12, 4), "1h", ["14:30", "15:30", "16:30", "17:30", "18:30", "19:30", "20:30"]),
        (datetime.date(2026, 7, 6), "1h", ["13:30", "14:30", "15:30", "16:30", "17:30", "18:30", "19:30"]),
        (datetime.date(2026, 12, 4), "4h", ["14:30", "18:30"]),
        (datetime.date(2026, 7, 6), "4h", ["13:30", "17:30"]),
    ],
)
async def test_fetch_builds_hour_bars_from_the_session_open(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch, day: datetime.date, interval: str, opens: list[str]
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    mock_resp = MagicMock(status_code=200)
    prices = [5.0, 9.0, 2.0, 7.0, 3.0, 8.0, 1.0, 6.0, 4.0, 10.0, 0.0, 11.0, 12.0]
    mock_resp.json.return_value = [
        _intraday_row(t, p) for t, p in zip(_session_opens(day, 1_800), prices, strict=True)
    ]
    with patch("requests.get", return_value=mock_resp):
        candles = await provider.fetch("AAPL", interval, len(opens))

    assert candles is not None
    assert [datetime.datetime.fromtimestamp(c.time, datetime.UTC).strftime("%H:%M") for c in candles] == opens
    # The first bar merges the first 2 or 8 half hours; the session's last half hour closes the last bar
    halves = prices[: {"1h": 2, "4h": 8}[interval]]
    first = candles[0]
    assert (first.open, first.high, first.low, first.close) == (
        halves[0], max(halves) + 0.5, min(halves) - 0.5, halves[-1] + 0.25
    )
    assert candles[-1].close == 12.25


@pytest.mark.asyncio
async def test_fetch_pages_back_past_tiingo_row_cap(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with patch("requests.get", side_effect=_tiingo) as mock_get:
        candles = await provider.fetch("AAPL", "1m", 12_000)

    today = datetime.datetime.now(datetime.UTC).date()
    expected: list[int] = []
    for back in range(120, -1, -1):
        expected += _session_opens(today - datetime.timedelta(days=back), 60)
    assert candles is not None
    assert [c.time for c in candles] == expected[-12_000:]
    assert mock_get.call_count == 2


@pytest.mark.asyncio
async def test_fetch_pages_back_past_tiingo_row_cap_with_whole_4h_bars(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with patch("requests.get", side_effect=_tiingo) as mock_get:
        candles = await provider.fetch("AAPL", "4h", 2_000)

    assert candles is not None
    assert len(candles) == 2_000
    assert mock_get.call_count == 2
    # A bar cut at the row cap would open with a later half hour's price
    assert [c.open for c in candles] == [_price(c.time) for c in candles]


@pytest.mark.asyncio
async def test_fetch_range_returns_the_intraday_bars_that_open_inside_it(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    days = [datetime.date(2020, 1, 2), datetime.date(2020, 1, 3), datetime.date(2020, 1, 6)]
    opens = [t for d in days for t in _session_opens(d, 300)]
    start, end = opens[10], opens[-10]
    with patch("requests.get", side_effect=_tiingo) as mock_get:
        candles = await provider.fetch_range("AAPL", "5m", start, end)

    assert candles is not None
    assert [c.time for c in candles] == opens[10:-10]
    assert mock_get.call_args_list[0].kwargs["params"]["endDate"] == "2020-01-06"


@pytest.mark.asyncio
async def test_fetch_range_pages_back_past_tiingo_row_cap(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    first = datetime.date(2020, 1, 2)
    opens = [t for back in range(45) for t in _session_opens(first + datetime.timedelta(days=back), 60)]
    with patch("requests.get", side_effect=_tiingo) as mock_get:
        candles = await provider.fetch_range("AAPL", "1m", opens[0], opens[-1] + 60)

    assert len(opens) > 10_000
    assert candles is not None
    assert [c.time for c in candles] == opens
    assert mock_get.call_count == 2


@pytest.mark.asyncio
async def test_fetch_range_of_daily_bars_raises(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with pytest.raises(ProviderError, match="date ranges of intraday bars only"):
        await provider.fetch_range("AAPL", "1d", 1_577_836_800, 1_580_515_200)


@pytest.mark.asyncio
async def test_fetch_intraday_raises_on_http_error(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIINGO_API_KEY", "test-key")
    with patch("requests.get", return_value=MagicMock(status_code=404)), pytest.raises(
        ProviderError, match="HTTP 404"
    ):
        await provider.fetch("ZZZZQ", "5m", 5)


@pytest.mark.asyncio
async def test_fetch_intraday_raises_without_api_key(
    provider: TiingoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="TIINGO_API_KEY"):
        await provider.fetch("AAPL", "5m", 5)
