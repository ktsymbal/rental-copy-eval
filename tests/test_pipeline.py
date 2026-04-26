"""Tests for src/pipeline.py — use unittest.mock for Anthropic calls; no real API."""
from __future__ import annotations

import copy
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
from pydantic import ValidationError

from src.pipeline import TOOL_NAME, generate
from src.schema import GeneratedCopy, Property
from tests.test_schema import CANONICAL_COPY, CANONICAL_PROPERTY


def _make_tool_message(tool_input: dict) -> Message:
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


def _make_text_message(text: str = "Sorry, I can't do that.") -> Message:
    return Message(
        id="msg_02",
        type="message",
        role="assistant",
        content=[TextBlock(type="text", text=text)],
        model="claude-sonnet-4-5",
        stop_reason="end_turn",
        stop_sequence=None,
        usage=Usage(input_tokens=10, output_tokens=5),
    )


def _mock_client(response: Message) -> MagicMock:
    client = MagicMock()
    client.messages = MagicMock()
    client.messages.create = AsyncMock(return_value=response)
    return client


def _canonical_property() -> Property:
    return Property.model_validate(CANONICAL_PROPERTY)


@pytest.mark.asyncio
async def test_generate_returns_valid_copy():
    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    result = await generate(_canonical_property(), client)
    assert isinstance(result, GeneratedCopy)
    assert result.model_dump() == CANONICAL_COPY


@pytest.mark.asyncio
async def test_generate_html_description_pre_processed():
    prop_data = copy.deepcopy(CANONICAL_PROPERTY)
    prop_data["description"]["description"] = "<p>Ocean views.</p><ul><li>Pool</li></ul>"
    prop = Property.model_validate(prop_data)

    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    await generate(prop, client)

    call_kwargs = client.messages.create.call_args.kwargs
    user_content = call_kwargs["messages"][0]["content"]
    assert "<p>" not in user_content
    assert "<ul>" not in user_content


@pytest.mark.asyncio
async def test_generate_raises_when_tool_block_missing():
    client = _mock_client(_make_text_message())
    with pytest.raises(RuntimeError, match=TOOL_NAME):
        await generate(_canonical_property(), client)


@pytest.mark.asyncio
async def test_generate_raises_validation_error_on_bad_schema():
    client = _mock_client(_make_tool_message({"hero_headline": "Missing fields here"}))
    with pytest.raises(ValidationError):
        await generate(_canonical_property(), client)


@pytest.mark.asyncio
async def test_generate_passes_tool_choice_and_schema():
    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    await generate(_canonical_property(), client)

    call_kwargs = client.messages.create.call_args.kwargs
    assert call_kwargs["tool_choice"] == {"type": "tool", "name": TOOL_NAME}
    assert call_kwargs["tools"][0]["input_schema"] == GeneratedCopy.model_json_schema()


@pytest.mark.asyncio
async def test_generate_uses_system_prompt():
    client = _mock_client(_make_tool_message(CANONICAL_COPY))
    await generate(_canonical_property(), client)

    call_kwargs = client.messages.create.call_args.kwargs
    assert "system" in call_kwargs
    assert len(call_kwargs["system"]) > 0
