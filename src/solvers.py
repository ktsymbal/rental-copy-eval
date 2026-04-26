"""Inspect AI @solver definitions for the listing-copy task."""
from __future__ import annotations

from anthropic import AsyncAnthropic

from inspect_ai.solver import Generate, Solver, TaskState, solver

from src import pipeline
from src.schema import Property


@solver
def generate_listing_copy(client: AsyncAnthropic | None = None) -> Solver:
    _client = client or AsyncAnthropic()

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        prop = Property.model_validate(state.metadata["property"])
        copy = await pipeline.generate(prop, _client)
        state.output.completion = copy.model_dump_json()
        return state

    return solve
