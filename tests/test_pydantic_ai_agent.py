"""Tests for the Pydantic AI agent example: a scripted model calls the tool, fetch is patched."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from tickerflow import NoDataError

if TYPE_CHECKING:
    from tickerflow.models import Candle


@pytest.fixture
def sample_candles() -> list[Candle]:
    from tickerflow.models import Candle

    return [
        Candle(time=1_700_000_000, open=100.0, high=110.0, low=95.0, close=105.0, volume=1000.0),
        Candle(time=1_700_086_400, open=105.0, high=115.0, low=100.0, close=112.0, volume=1500.0),
    ]


async def _tool_return(fetch_mock: AsyncMock, providers: list[str] | None = None) -> str:
    """Run the agent once with a scripted model and return what fetch_market_data gave the model."""
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart, ToolReturnPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    from examples.pydantic_ai_agent import Dependencies, MarketAnalysis, agent

    # first turn calls the tool with values other than its defaults, second turn answers
    def call_tool_then_answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            args = {"symbol": "btcusdt", "interval": "4h", "limit": 5}
            return ModelResponse(parts=[ToolCallPart("fetch_market_data", args)])
        answer = {"symbol": "BTCUSDT", "interval": "4h", "summary": "test"}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    model = FunctionModel(call_tool_then_answer)
    with patch("examples.pydantic_ai_agent.fetch", fetch_mock):
        result = await agent.run("Analyze BTCUSDT", deps=Dependencies(providers=providers), model=model)

    assert isinstance(result.output, MarketAnalysis)
    [part] = [
        p
        for message in result.all_messages()
        for p in message.parts
        if isinstance(p, ToolReturnPart) and p.tool_name == "fetch_market_data"
    ]
    return part.content


async def test_tool_passes_the_request_and_the_chain_to_fetch(sample_candles: list[Candle]) -> None:
    fetch_mock = AsyncMock(return_value=sample_candles)

    content = await _tool_return(fetch_mock, providers=["okx"])

    fetch_mock.assert_awaited_once_with("BTCUSDT", interval="4h", limit=5, providers=["okx"])
    assert content.startswith("BTCUSDT — 2 candles (4h)\n")
    assert "112.0000" in content


async def test_tool_keeps_the_default_chain_without_providers(sample_candles: list[Candle]) -> None:
    fetch_mock = AsyncMock(return_value=sample_candles)

    await _tool_return(fetch_mock)

    assert fetch_mock.await_args.kwargs["providers"] is None


async def test_tool_tells_the_model_when_no_provider_has_data() -> None:
    fetch_mock = AsyncMock(side_effect=NoDataError("BTCUSDT", "4h", {"okx": "no rows"}))

    content = await _tool_return(fetch_mock)

    # the message repeats the symbol as the model wrote it
    assert content.startswith("No data available for btcusdt: ")
