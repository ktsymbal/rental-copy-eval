"""Inspect AI task: generate listing copy and score it across four dimensions."""
from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset

from src.dataset import load_corpus
from src.scorers import coverage_score, faithfulness_score, format_score, voice_score
from src.solvers import generate_listing_copy


@task
def listing_copy() -> Task:
    return Task(
        dataset=MemoryDataset(load_corpus()),
        solver=generate_listing_copy(),
        scorer=[format_score(), faithfulness_score(), coverage_score(), voice_score()],
    )
