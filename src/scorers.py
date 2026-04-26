"""Inspect AI @scorer definitions: faithfulness, coverage, format, style."""

from __future__ import annotations

import asyncio
import json
from typing import Literal

from pydantic import BaseModel, ValidationError

from inspect_ai.model import GenerateConfig, Model, get_model
from inspect_ai.scorer import Score, Target, accuracy, mean, model_graded_fact, scorer, stderr
from inspect_ai.solver import TaskState

from src.prompts import (
    COVERAGE_JUDGE_INSTRUCTIONS,
    FAITHFULNESS_CLAIM_EXTRACTION_PROMPT,
    FAITHFULNESS_CLAIM_VERIFICATION_PROMPT,
)
from src.schema import GeneratedCopy, Property
from src.source_text import html_to_markdown


@scorer(metrics=[mean()])
def format_score():
    """Score whether `state.output.completion` parses as a valid `GeneratedCopy`.

    Returns 1.0 on parse success, 0.0 on `ValidationError` (schema violation
    or word-count rule). `target` is unused.
    """

    async def score(state: TaskState, target: Target) -> Score:
        completion = state.output.completion if state.output else ""
        try:
            GeneratedCopy.model_validate_json(completion)
        except ValidationError as e:
            return Score(
                value=0.0,
                explanation=str(e),
                metadata={"errors": e.errors(include_url=False)},
            )
        return Score(value=1.0, explanation="output is well-formed")

    return score


@scorer(metrics=[accuracy(), stderr()])
def coverage_score(model: str | Model = "anthropic/claude-haiku-4-5"):
    """Score whether required mention keys appear in the generated copy.

    Wraps `model_graded_fact` with custom partial-credit instructions
    (C/P/I); judge model defaults to `anthropic/claude-haiku-4-5`.
    `model` is overridable so tests can inject `mockllm`.
    """

    return model_graded_fact(
        partial_credit=True,
        instructions=COVERAGE_JUDGE_INSTRUCTIONS,
        model=model,
    )


class Claim(BaseModel):
    claim: str
    section: Literal["headline", "highlights", "about", "amenities"]


class Verdict(BaseModel):
    verdict: Literal["supported", "unsupported"]
    reason: str


class _VerifyParseError(Exception):
    def __init__(self, raw: str, claim: Claim) -> None:
        self.raw = raw
        self.claim = claim


def _format_generated_copy(completion: str) -> str:
    try:
        copy = GeneratedCopy.model_validate_json(completion)
        highlights = "\n".join(f"- {h}" for h in copy.highlights)
        amenities = "\n".join(f"- {a}" for a in copy.amenities_descriptions)
        return (
            f"Headline: {copy.hero_headline}\n\n"
            f"Highlights:\n{highlights}\n\n"
            f"About: {copy.about}\n\n"
            f"Amenities:\n{amenities}"
        )
    except ValidationError:
        return completion


async def _verify_one(judge, claim: Claim, property_json: str) -> Verdict:
    prompt = FAITHFULNESS_CLAIM_VERIFICATION_PROMPT.format(
        property_json=property_json,
        claim=claim.claim,
    )
    result = await judge.generate(prompt)
    raw = result.completion
    try:
        return Verdict.model_validate_json(raw)
    except (ValidationError, ValueError, json.JSONDecodeError):
        raise _VerifyParseError(raw=raw, claim=claim)


@scorer(metrics=[mean()])
def faithfulness_score():
    """Score faithfulness via two-stage extract→verify against the source Property record.

    Stage A: judge extracts atomic claims from GeneratedCopy (one call).
    Stage B: judge verifies each claim against the property record in parallel.
    Score = supported / total claims. Per-claim verdicts stored in Score.metadata.
    """

    async def score(state: TaskState, target: Target) -> Score:
        judge = get_model(role="grader", config=GenerateConfig(temperature=0))

        property_record = Property.model_validate(state.metadata["property"])
        property_for_judge = property_record.model_copy(deep=True)
        property_for_judge.description.description = html_to_markdown(
            property_for_judge.description.description
        )
        property_json = property_for_judge.model_dump_json(indent=2)

        completion = state.output.completion if state.output else ""
        extract_prompt = FAITHFULNESS_CLAIM_EXTRACTION_PROMPT.format(
            copy=_format_generated_copy(completion)
        )
        extract_result = await judge.generate(extract_prompt)
        raw_extract = extract_result.completion

        try:
            raw_claims = json.loads(raw_extract)
            claims = [Claim.model_validate(c) for c in raw_claims]
        except (json.JSONDecodeError, ValidationError, TypeError) as e:
            return Score(
                value=0.0,
                explanation=f"claim extraction failed: {e}",
                metadata={"stage": "extract", "raw": raw_extract},
            )

        if not claims:
            return Score(
                value=0.0,
                explanation="no claims extracted",
                metadata={"claims": []},
            )

        try:
            verdicts: list[Verdict] = await asyncio.gather(
                *[_verify_one(judge, c, property_json) for c in claims]
            )
        except _VerifyParseError as e:
            return Score(
                value=0.0,
                explanation=f"verdict parse failed: {e.raw!r}",
                metadata={
                    "stage": "verify",
                    "raw": e.raw,
                    "claim": e.claim.model_dump(),
                },
            )

        supported = sum(1 for v in verdicts if v.verdict == "supported")
        return Score(
            value=supported / len(verdicts),
            explanation=f"{supported}/{len(verdicts)} claims supported",
            metadata={
                "claims": [c.model_dump() for c in claims],
                "verdicts": [v.model_dump() for v in verdicts],
            },
        )

    return score
