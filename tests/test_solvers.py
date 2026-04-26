"""Tests for src/solvers.py — use a mocked AsyncAnthropic client; no real API."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from anthropic.types import Message, ToolUseBlock, Usage
from inspect_ai.model import ModelName, ModelOutput
from inspect_ai.solver import TaskState

from src.schema import GeneratedCopy
from src.solvers import generate_listing_copy
from tests.test_schema import CANONICAL_COPY, CANONICAL_PROPERTY


def _make_tool_message(tool_input: dict) -> Message:
    from src.pipeline import TOOL_NAME
    return Message(
        id="msg_01",
        type="message",
        role="assistant",
        content=[ToolUseBlock(type="tool_use", id="toolu_01", name=TOOL_NAME, input=tool_input)],
        model="claude-sonnet-4-5",
        stop_reason="tool_use",
        stop_sequence=None,
        usage=Usage(input_tokens=10, output_tokens=50),
    )


def _mock_client(response: Message) -> MagicMock:
    client = MagicMock()
    client.messages = MagicMock()
    client.messages.create = AsyncMock(return_value=response)
    return client


def _state_with_property(property_dict: dict | None = None) -> TaskState:
    prop = property_dict if property_dict is not None else CANONICAL_PROPERTY
    return TaskState(
        model=ModelName("mockllm/model"),
        sample_id=1,
        epoch=1,
        input="",
        messages=[],
        output=ModelOutput(completion=""),
        metadata={"property": prop, "archetype": "dense", "mention_keys": []},
    )


@pytest.mark.asyncio
async def test_solver_writes_completion():
    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    solver = generate_listing_copy(client=client)
    state = _state_with_property()

    result = await solver(state, None)

    assert result.output.completion
    parsed = GeneratedCopy.model_validate_json(result.output.completion)
    assert parsed.model_dump() == CANONICAL_COPY


@pytest.mark.asyncio
async def test_solver_preserves_metadata_property():
    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    solver = generate_listing_copy(client=client)
    state = _state_with_property()
    original_property = json.dumps(state.metadata["property"], sort_keys=True)

    await solver(state, None)

    assert json.dumps(state.metadata["property"], sort_keys=True) == original_property


@pytest.mark.asyncio
async def test_solver_propagates_pipeline_errors():
    client = MagicMock()
    client.messages = MagicMock()
    client.messages.create = AsyncMock(side_effect=RuntimeError("API failure"))
    solver = generate_listing_copy(client=client)
    state = _state_with_property()

    with pytest.raises(RuntimeError, match="API failure"):
        await solver(state, None)
