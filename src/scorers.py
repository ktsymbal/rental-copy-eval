"""Inspect AI @scorer definitions: faithfulness, coverage, format, voice."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from inspect_ai.model import GenerateConfig, Model, get_model
from inspect_ai.scorer import Score, Target, accuracy, mean, model_graded_fact, scorer, stderr
from inspect_ai.solver import TaskState

from src.judge_prompts import (
    COVERAGE_JUDGE_INSTRUCTIONS,
    FAITHFULNESS_CLAIM_EXTRACTION_PROMPT,
    FAITHFULNESS_CLAIM_VERIFICATION_PROMPT,
    VOICE_SPECIFICITY_PROMPT,
    VOICE_TONE_PROMPT,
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


def _strip_fences(text: str) -> str:
    """Strip markdown code fences (```json ... ```) that some models wrap JSON in."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        if stripped.endswith("```"):
            stripped = stripped[: stripped.rfind("```")]
    return stripped.strip()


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
        return Verdict.model_validate_json(_strip_fences(raw))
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
            raw_claims = json.loads(_strip_fences(raw_extract))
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


# ---------------------------------------------------------------------------
# Voice scorer
# ---------------------------------------------------------------------------

VOICE_PER_HIT_PENALTY: float = 0.2

_BANNED_PHRASES_PATH = Path(__file__).parent.parent / "data" / "banned_phrases.json"


def _load_banned_phrases() -> dict[str, list[str]]:
    return json.loads(_BANNED_PHRASES_PATH.read_text())


_BANNED_PHRASES: dict[str, list[str]] = _load_banned_phrases()

_VOICE_REGEX_BY_CATEGORY: dict[str, re.Pattern[str]] = {
    category: re.compile(
        "|".join(r"\b" + re.escape(phrase) + r"\b" for phrase in phrases),
        re.IGNORECASE,
    )
    for category, phrases in _BANNED_PHRASES.items()
}


def _scan_banned_phrases(text: str) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for category, pattern in _VOICE_REGEX_BY_CATEGORY.items():
        for match in pattern.findall(text):
            hits.append((category, match.lower()))
    return hits


class VoiceCriterionScore(BaseModel):
    score: Literal[1, 2, 3, 4]
    reason: str


@scorer(metrics=[mean()])
def voice_score():
    """Score voice quality via regex pre-pass and two parallel judge calls.

    Regex pre-pass: each banned-phrase hit subtracts VOICE_PER_HIT_PENALTY
    from the judge mean, floored at 0. Two parallel judge calls grade tone
    and specificity on a 1–4 scale; scores are normalised to [0, 1] and
    averaged. Final score = max(0, judge_mean - penalty * hits).
    """

    async def score(state: TaskState, target: Target) -> Score:
        completion = state.output.completion if state.output else ""
        copy_text = _format_generated_copy(completion)
        hits = _scan_banned_phrases(copy_text)

        judge = get_model(role="grader", config=GenerateConfig(temperature=0))
        tone_result, spec_result = await asyncio.gather(
            judge.generate(VOICE_TONE_PROMPT.format(copy=copy_text)),
            judge.generate(VOICE_SPECIFICITY_PROMPT.format(copy=copy_text)),
        )

        tone_raw = tone_result.completion
        try:
            tone = VoiceCriterionScore.model_validate_json(_strip_fences(tone_raw))
        except (ValidationError, ValueError):
            return Score(
                value=0.0,
                explanation="tone parse failed",
                metadata={"stage": "tone", "raw": tone_raw, "regex_hits": hits},
            )

        spec_raw = spec_result.completion
        try:
            spec = VoiceCriterionScore.model_validate_json(_strip_fences(spec_raw))
        except (ValidationError, ValueError):
            return Score(
                value=0.0,
                explanation="specificity parse failed",
                metadata={"stage": "specificity", "raw": spec_raw, "regex_hits": hits},
            )

        judge_mean = ((tone.score - 1) / 3 + (spec.score - 1) / 3) / 2
        final = max(0.0, judge_mean - VOICE_PER_HIT_PENALTY * len(hits))
        return Score(
            value=final,
            explanation=f"tone={tone.score} specificity={spec.score} hits={len(hits)}",
            metadata={
                "regex_hits": [{"category": c, "phrase": p} for c, p in hits],
                "tone_score": tone.score,
                "tone_reason": tone.reason,
                "specificity_score": spec.score,
                "specificity_reason": spec.reason,
                "judge_mean": judge_mean,
            },
        )

    return score
