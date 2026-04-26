"""Tests for src/scorers.py — build TaskState manually; no model calls needed."""

import json

import pytest
from inspect_ai.model import ModelName, ModelOutput, get_model
from inspect_ai.model._model import init_model_roles
from inspect_ai.scorer import Target
from inspect_ai.solver import TaskState

from src.scorers import (
    _scan_banned_phrases,
    coverage_score,
    faithfulness_score,
    format_score,
    voice_score,
)
from tests.test_schema import CANONICAL_COPY, CANONICAL_PROPERTY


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


def _claim_json(claim: str, section: str = "about") -> dict:
    return {"claim": claim, "section": section}


def _verdict_json(verdict: str = "supported", reason: str = "found in source") -> str:
    return json.dumps({"verdict": verdict, "reason": reason})


def _judge(*outputs: str):
    """Build a mockllm model that emits outputs in sequence."""
    return get_model(
        "mockllm/model",
        custom_outputs=[ModelOutput.from_content("mockllm", o) for o in outputs],
    )


def _state_with_property(completion: str, property_dict: dict | None = None) -> TaskState:
    prop = property_dict if property_dict is not None else CANONICAL_PROPERTY
    return TaskState(
        model=ModelName("mockllm/model"),
        sample_id=1,
        epoch=1,
        input="",
        messages=[],
        output=ModelOutput(completion=completion),
        metadata={"property": prop, "archetype": "dense", "mention_keys": []},
    )


@pytest.fixture
def faith_scorer():
    return faithfulness_score()


@pytest.mark.asyncio
class TestFaithfulnessScoreHappyPath:
    async def test_all_supported_score_1(self, faith_scorer):
        claims = [
            _claim_json("sleeps 6 guests", "about"),
            _claim_json("located in Marbella", "about"),
            _claim_json("has a private pool", "highlights"),
        ]
        extract_out = json.dumps(claims)
        verdicts = [_verdict_json("supported")] * 3
        judge = _judge(extract_out, *verdicts)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert score.value == 1.0
        assert len(score.metadata["claims"]) == 3
        assert all(v["verdict"] == "supported" for v in score.metadata["verdicts"])

    async def test_explanation_contains_ratio(self, faith_scorer):
        claims = [_claim_json("has Wifi")]
        judge = _judge(json.dumps(claims), _verdict_json("supported"))
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert "1/1" in score.explanation


@pytest.mark.asyncio
class TestFaithfulnessScoreHallucination:
    async def test_one_unsupported_reduces_score(self, faith_scorer):
        claims = [
            _claim_json("has Wifi", "amenities"),
            _claim_json("has helicopter pad", "highlights"),
            _claim_json("sleeps 6", "about"),
        ]
        verdicts = [
            _verdict_json("supported"),
            _verdict_json("unsupported", "helicopter pad not in source"),
            _verdict_json("supported"),
        ]
        judge = _judge(json.dumps(claims), *verdicts)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert abs(score.value - 2 / 3) < 1e-9

    async def test_hallucinated_claim_in_verdicts_metadata(self, faith_scorer):
        claims = [_claim_json("has spa", "highlights")]
        verdict = _verdict_json("unsupported", "no spa in source")
        judge = _judge(json.dumps(claims), verdict)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        verdicts = score.metadata["verdicts"]
        assert any(v["verdict"] == "unsupported" for v in verdicts)
        assert any("spa" in v["reason"] for v in verdicts)


@pytest.mark.asyncio
class TestFaithfulnessScoreConflictingReviews:
    async def test_description_and_review_grounded_claims_both_supported(self, faith_scorer):
        prop = {
            **CANONICAL_PROPERTY,
            "description": {
                "name": "Test",
                "headline": "Quiet retreat",
                "description": "<p>Quiet neighborhood.</p>",
            },
            "reviews": ["Noisy area at night", "Very lively after dark"],
        }
        claims = [
            _claim_json("quiet neighborhood", "about"),
            _claim_json("lively after dark", "about"),
        ]
        verdicts = [_verdict_json("supported"), _verdict_json("supported")]
        judge = _judge(json.dumps(claims), *verdicts)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY), prop)
        score = await faith_scorer(state, _TARGET)
        assert score.value == 1.0


@pytest.mark.asyncio
class TestFaithfulnessScoreNoDescription:
    async def test_unsupported_claim_when_description_empty(self, faith_scorer):
        prop = {
            **CANONICAL_PROPERTY,
            "description": {"name": "Test", "headline": "Place", "description": ""},
        }
        claims = [_claim_json("cozy mountain retreat", "about")]
        verdict = _verdict_json("unsupported", "no description to support claim")
        judge = _judge(json.dumps(claims), verdict)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY), prop)
        score = await faith_scorer(state, _TARGET)
        assert score.value < 1.0


@pytest.mark.asyncio
class TestFaithfulnessScoreHtmlRich:
    async def test_html_property_does_not_crash_scorer(self, faith_scorer):
        prop = {
            **CANONICAL_PROPERTY,
            "description": {
                "name": "Test",
                "headline": "Luxurious villa",
                "description": "<ul><li>Private pool</li><li>Ocean views</li></ul><p>Modern interiors.</p>",
            },
        }
        claims = [_claim_json("has private pool", "highlights")]
        verdict = _verdict_json("supported")
        judge = _judge(json.dumps(claims), verdict)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY), prop)
        score = await faith_scorer(state, _TARGET)
        assert score.value == 1.0
        assert score.metadata is not None


@pytest.mark.asyncio
class TestFaithfulnessScoreEdgeCases:
    async def test_empty_extraction_returns_zero(self, faith_scorer):
        judge = _judge(json.dumps([]))
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert score.value == 0.0
        assert score.metadata["claims"] == []

    async def test_malformed_extraction_json_returns_zero(self, faith_scorer):
        judge = _judge("not valid json at all")
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert score.value == 0.0
        assert score.metadata["stage"] == "extract"
        assert "raw" in score.metadata

    async def test_malformed_verdict_returns_zero(self, faith_scorer):
        claims = [
            _claim_json("has Wifi", "amenities"),
            _claim_json("has pool", "highlights"),
        ]
        judge = _judge(
            json.dumps(claims),
            _verdict_json("supported"),
            "not valid json",
        )
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        assert score.value == 0.0
        assert score.metadata["stage"] == "verify"
        assert "raw" in score.metadata


@pytest.mark.asyncio
class TestFaithfulnessScoreShape:
    async def test_metadata_is_json_serializable(self, faith_scorer):
        claims = [_claim_json("sleeps 6", "about"), _claim_json("has Wifi", "amenities")]
        verdicts = [_verdict_json("supported"), _verdict_json("unsupported", "no Wifi listed")]
        judge = _judge(json.dumps(claims), *verdicts)
        init_model_roles({"grader": judge})
        state = _state_with_property(json.dumps(CANONICAL_COPY))
        score = await faith_scorer(state, _TARGET)
        dumped = json.dumps(score.metadata)
        loaded = json.loads(dumped)
        assert isinstance(loaded["claims"], list)
        assert isinstance(loaded["verdicts"], list)
        for v in loaded["verdicts"]:
            assert "verdict" in v
            assert "reason" in v


_COVERAGE_TARGET = Target(target="Mentions: ocean; hot tub; sleeps 8")


@pytest.mark.asyncio
class TestCoverageScore:
    async def test_grade_c(self):
        scorer_fn = coverage_score(model=_judge("Walking through each key… GRADE: C"))
        state = _state(json.dumps(CANONICAL_COPY))
        score = await scorer_fn(state, _COVERAGE_TARGET)
        assert score.value == "C"

    async def test_grade_p(self):
        scorer_fn = coverage_score(model=_judge("Mentioned ocean but not hot tub. GRADE: P"))
        state = _state(json.dumps(CANONICAL_COPY))
        score = await scorer_fn(state, _COVERAGE_TARGET)
        assert score.value == "P"

    async def test_grade_i(self):
        scorer_fn = coverage_score(model=_judge("None of the keys found. GRADE: I"))
        state = _state(json.dumps(CANONICAL_COPY))
        score = await scorer_fn(state, _COVERAGE_TARGET)
        assert score.value == "I"


def _criterion_json(score: int, reason: str = "ok") -> str:
    return json.dumps({"score": score, "reason": reason})


@pytest.fixture
def voice_scorer():
    return voice_score()


class TestScanBannedPhrases:
    def test_superlative_hit(self):
        hits = _scan_banned_phrases("The stunning views make this property special.")
        assert any(p == "stunning" for _, p in hits)
        assert any(c == "superlative" for c, _ in hits)

    def test_cliche_hit(self):
        hits = _scan_banned_phrases("A true home away from home experience.")
        assert any(p == "home away from home" for _, p in hits)

    def test_weasel_hit(self):
        hits = _scan_banned_phrases("The apartment offers a wide range of amenities.")
        assert any(p == "a wide range of" for _, p in hits)

    def test_no_hits_on_clean_text(self):
        hits = _scan_banned_phrases("A quiet villa with ocean views and a private pool.")
        assert hits == []

    def test_case_insensitive(self):
        hits = _scan_banned_phrases("STUNNING views from every window.")
        assert any(p == "stunning" for _, p in hits)

    def test_word_boundary_no_false_positive(self):
        # "breathtaking" as prefix of "breathtakingly" — \b should prevent match
        hits = _scan_banned_phrases("The architecture is breathtakingly unique.")
        assert not any(p == "breathtaking" for _, p in hits)

    def test_multiple_hits_different_categories(self):
        hits = _scan_banned_phrases("Truly stunning and absolutely breathtaking.")
        categories = {c for c, _ in hits}
        assert "superlative" in categories
        assert "weasel" in categories


@pytest.mark.asyncio
class TestVoiceScoreHappyPath:
    async def test_perfect_scores_no_hits(self, voice_scorer):
        judge = _judge(_criterion_json(4), _criterion_json(4))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        assert score.value == pytest.approx(1.0)

    async def test_split_scores_tone4_spec1_no_hits(self, voice_scorer):
        judge = _judge(_criterion_json(4), _criterion_json(1))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        # judge_mean = ((4-1)/3 + (1-1)/3) / 2 = (1.0 + 0.0) / 2 = 0.5
        assert score.value == pytest.approx(0.5)

    async def test_mid_scores_no_hits(self, voice_scorer):
        judge = _judge(_criterion_json(3), _criterion_json(3))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        # judge_mean = ((3-1)/3 + (3-1)/3) / 2 = (2/3 + 2/3) / 2 = 2/3
        assert score.value == pytest.approx(2 / 3)


@pytest.mark.asyncio
class TestVoiceScoreRegexPenalty:
    async def test_one_hit_subtracts_penalty(self, voice_scorer):
        copy_with_hit = _copy_with(about=CANONICAL_COPY["about"] + " The stunning infinity pool.")
        judge = _judge(_criterion_json(4), _criterion_json(4))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(copy_with_hit))
        score = await voice_scorer(state, _TARGET)
        # judge_mean = 1.0; penalty = 0.2 * 1 = 0.2; final = 0.8
        assert score.value == pytest.approx(0.8)

    async def test_many_hits_floor_at_zero(self, voice_scorer):
        # 5 banned phrases → penalty = 1.0 → floored at 0
        extra = " stunning breathtaking spectacular unforgettable truly"
        copy_with_many = _copy_with(about=CANONICAL_COPY["about"] + extra)
        judge = _judge(_criterion_json(4), _criterion_json(4))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(copy_with_many))
        score = await voice_scorer(state, _TARGET)
        assert score.value == 0.0

    async def test_hits_in_highlights_section_register(self, voice_scorer):
        copy_with_highlight_hit = _copy_with(
            highlights=[
                "Stunning ocean views from every terrace",
                "Walking distance to the old town",
                "Private heated pool for six",
            ]
        )
        judge = _judge(_criterion_json(4), _criterion_json(4))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(copy_with_highlight_hit))
        score = await voice_scorer(state, _TARGET)
        assert score.value == pytest.approx(0.8)
        assert score.metadata["regex_hits"]


@pytest.mark.asyncio
class TestVoiceScoreFailurePaths:
    async def test_malformed_tone_json_returns_zero(self, voice_scorer):
        judge = _judge("not valid json", _criterion_json(4))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        assert score.value == 0.0
        assert score.metadata["stage"] == "tone"
        assert "raw" in score.metadata

    async def test_malformed_specificity_json_returns_zero(self, voice_scorer):
        judge = _judge(_criterion_json(4), "not valid json")
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        assert score.value == 0.0
        assert score.metadata["stage"] == "specificity"
        assert "raw" in score.metadata


@pytest.mark.asyncio
class TestVoiceScoreMetadata:
    async def test_metadata_has_required_keys(self, voice_scorer):
        judge = _judge(_criterion_json(3, "warm tone"), _criterion_json(2, "too generic"))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        md = score.metadata
        assert "regex_hits" in md
        assert "tone_score" in md
        assert "tone_reason" in md
        assert "specificity_score" in md
        assert "specificity_reason" in md
        assert "judge_mean" in md

    async def test_metadata_values_match_inputs(self, voice_scorer):
        judge = _judge(_criterion_json(3, "warm"), _criterion_json(4, "anchored"))
        init_model_roles({"grader": judge})
        state = _state(json.dumps(CANONICAL_COPY))
        score = await voice_scorer(state, _TARGET)
        assert score.metadata["tone_score"] == 3
        assert score.metadata["specificity_score"] == 4
        assert score.metadata["tone_reason"] == "warm"
        assert score.metadata["specificity_reason"] == "anchored"
        assert score.metadata["judge_mean"] == pytest.approx(
            ((3 - 1) / 3 + (4 - 1) / 3) / 2
        )
