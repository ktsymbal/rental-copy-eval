"""Content generation pipeline: Property -> GeneratedCopy."""
from __future__ import annotations

from anthropic import AsyncAnthropic
from anthropic.types import ToolUseBlock

from src.generation_prompts import LISTING_COPY_GENERATION_PROMPT
from src.schema import GeneratedCopy, Property
from src.source_text import html_to_markdown

DEFAULT_MODEL = "claude-sonnet-4-5"
TOOL_NAME = "emit_listing_copy"
MAX_TOKENS = 2048


def _build_tool() -> dict:
    return {
        "name": TOOL_NAME,
        "description": "Emit the listing marketing copy in the required schema.",
        "input_schema": GeneratedCopy.model_json_schema(),
    }


def _serialise_property(prop: Property) -> str:
    cleaned = prop.model_copy(deep=True)
    cleaned.description.description = html_to_markdown(cleaned.description.description)
    return cleaned.model_dump_json(indent=2)


async def generate(
    prop: Property,
    client: AsyncAnthropic,
    *,
    model: str = DEFAULT_MODEL,
) -> GeneratedCopy:
    response = await client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=LISTING_COPY_GENERATION_PROMPT,
        messages=[{"role": "user", "content": _serialise_property(prop)}],
        tools=[_build_tool()],
        tool_choice={"type": "tool", "name": TOOL_NAME},
    )
    tool_block = next(
        (b for b in response.content if isinstance(b, ToolUseBlock) and b.name == TOOL_NAME),
        None,
    )
    if tool_block is None:
        raise RuntimeError(f"model did not emit tool {TOOL_NAME!r}: {response.content!r}")
    return GeneratedCopy.model_validate(tool_block.input)
