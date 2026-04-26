"""Inspect AI @scorer definitions: faithfulness, coverage, format, style."""

from __future__ import annotations

from pydantic import ValidationError

from inspect_ai.scorer import Score, Target, mean, scorer
from inspect_ai.solver import TaskState

from src.schema import GeneratedCopy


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
