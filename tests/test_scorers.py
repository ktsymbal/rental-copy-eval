"""Tests for src/scorers.py — build TaskState manually; no model calls needed."""

import json

import pytest
from inspect_ai.model import ModelName, ModelOutput
from inspect_ai.scorer import Target
from inspect_ai.solver import TaskState

from src.scorers import format_score
from tests.test_schema import CANONICAL_COPY


def _state(completion: str) -> TaskState:
    return TaskState(
        model=ModelName("mockllm/model"),
        sample_id=1,
        epoch=1,
        input="",
        messages=[],
        output=ModelOutput(completion=completion),
    )


_TARGET = Target(target="")


def _copy_with(**overrides) -> dict:
    return {**CANONICAL_COPY, **overrides}


def _words(n: int) -> str:
    return " ".join(["word"] * n)


@pytest.fixture
def scorer_fn():
    return format_score()


@pytest.mark.asyncio
class TestFormatScoreHappyPath:
    async def test_canonical_passes(self, scorer_fn):
        state = _state(json.dumps(CANONICAL_COPY))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 1.0

    async def test_about_at_lower_word_bound(self, scorer_fn):
        state = _state(json.dumps(_copy_with(about=_words(80))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 1.0

    async def test_about_at_upper_word_bound(self, scorer_fn):
        state = _state(json.dumps(_copy_with(about=_words(220))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 1.0

    async def test_headline_at_lower_word_bound(self, scorer_fn):
        state = _state(json.dumps(_copy_with(hero_headline=_words(4))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 1.0

    async def test_headline_at_upper_word_bound(self, scorer_fn):
        state = _state(json.dumps(_copy_with(hero_headline=_words(16))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 1.0


@pytest.mark.asyncio
class TestFormatScoreFailures:
    async def test_invalid_json(self, scorer_fn):
        state = _state("not json at all")
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0

    async def test_missing_required_field(self, scorer_fn):
        payload = {k: v for k, v in CANONICAL_COPY.items() if k != "about"}
        state = _state(json.dumps(payload))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0

    async def test_extra_field(self, scorer_fn):
        state = _state(json.dumps(_copy_with(extra_field="oops")))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0

    async def test_too_few_highlights(self, scorer_fn):
        state = _state(json.dumps(_copy_with(highlights=["One", "Two"])))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0

    async def test_too_many_highlights(self, scorer_fn):
        state = _state(
            json.dumps(_copy_with(highlights=[f"Item {i}" for i in range(7)]))
        )
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0

    async def test_about_too_few_words(self, scorer_fn):
        state = _state(json.dumps(_copy_with(about=_words(30))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0
        assert "about" in score.explanation

    async def test_about_too_many_words(self, scorer_fn):
        state = _state(json.dumps(_copy_with(about=_words(250))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0
        assert "about" in score.explanation

    async def test_headline_one_word(self, scorer_fn):
        state = _state(json.dumps(_copy_with(hero_headline="Welcome")))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0
        assert "hero_headline" in score.explanation

    async def test_headline_too_many_words(self, scorer_fn):
        state = _state(json.dumps(_copy_with(hero_headline=_words(18))))
        score = await scorer_fn(state, _TARGET)
        assert score.value == 0.0
        assert "hero_headline" in score.explanation


@pytest.mark.asyncio
class TestFormatScoreShape:
    async def test_explanation_on_pass(self, scorer_fn):
        state = _state(json.dumps(CANONICAL_COPY))
        score = await scorer_fn(state, _TARGET)
        assert score.explanation
        assert score.metadata is None or "errors" not in (score.metadata or {})

    async def test_metadata_errors_on_fail(self, scorer_fn):
        state = _state("not json")
        score = await scorer_fn(state, _TARGET)
        assert score.metadata is not None
        assert isinstance(score.metadata.get("errors"), list)
        assert len(score.metadata["errors"]) >= 1
