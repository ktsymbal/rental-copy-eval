---
id: 0001
title: Notebook structure
status: accepted
date: 2026-04-26
---

# ADR-0001 — Notebook structure

## Decision

`notebooks/evals.ipynb` is the canonical deliverable: a 9-section narrative that reads end-to-end without an API key by loading committed `.eval` logs. Content that demonstrates evaluation judgment (prompts, rubric, archetype rationale) is displayed inline; mechanical scaffolding lives in `src/` and `evals/`.

## Context

The take-home is judged on evaluation craftsmanship more than on generation. Reviewers run `uv sync` and read committed logs — they have no API key, so re-execution is not required. The notebook must surface the decisions that constitute the eval work: which dimensions, which judge prompts, which archetypes, why v1 → v2 changed what it did.

A thin orchestrator (`from src.scorers import *` plus charts) hides the substance in sidecar files. A maximalist notebook that pulls every implementation detail inline becomes a code dump that drowns the narrative. This ADR draws the line between substance and scaffolding.

## Options considered

- **Thin orchestration** — notebook calls `inspect.eval()` inline, prints results. Rejected: reviewers cannot re-execute without a key, and the substance hides in modules.
- **Pure log-viewer** — notebook only reads logs; all code lives in modules. Rejected: the deliverable is a readable artifact, not a dashboard — readers should see the prompts and rubric without leaving the notebook.
- **Substance / scaffolding split (chosen)** — notebook displays content that demonstrates evaluation judgment; modules hold mechanical wiring. Notebook reads committed logs, never invokes `eval()` itself.

## Chosen option

### Section skeleton

0. Setup — imports, log paths
1. Problem & approach — eval-first framing
2. Property schema & dataset — archetype list with rationale, sample row
3. Eval rubric — rubric table, each judge prompt displayed inline per dimension
4. Generation pipeline — generation prompt v1 displayed inline, solver chain summary
5. v1 baseline — load `logs/canonical_run_v1.eval`, summary tables
6. Failure analysis — worst-scoring samples, judge-reasoning excerpts
7. v2 iteration — generation prompt v2 displayed inline, load v2 log, v1 ↔ v2 delta
8. Limitations & future work
9. Reproduce — CLI invocations that produced the committed logs

### The substance line

Test applied to every code chunk: *does reading this show a reviewer something about evaluation judgment, or is it scaffolding that could appear in any project?*

| Inline in notebook | In `src/` or `evals/` |
|---|---|
| Judge prompts, per rubric dimension | `Property` Pydantic model |
| Generation prompts — v1 and v2 verbatim | `@scorer` decorator wiring (parsing → `Score`) |
| Rubric definition (dimensions + methods) | `@solver` chain construction |
| Archetype list with rationale | JSON → `Sample` mapping |
| Banned-phrase regex list | `@task` registration for CLI |
| Results loading, comparison tables, failure-mode analysis | Pytest fixtures, format/length validators |

### Single source of truth for prompts

Prompt strings live in `src/prompts.py` (constants only, no logic). The notebook imports and prints them so readers see the content in reading flow. `src/scorers.py` takes prompts as parameters; `evals/listing_copy.py` wires the same constants into the `@task`. No duplication.

### Execution model

The notebook never calls `inspect.eval()`. It loads pre-committed `logs/*.eval` files via Inspect's log-reading API. CLI re-execution is documented in section 9. This keeps the deliverable readable without a key and decouples narrative from runtime.

## Acceptance criterion

A reviewer with no `ANTHROPIC_API_KEY` set can:

1. Run `uv sync` and open the notebook.
2. Read all 9 sections with populated cell outputs.
3. See inline: every judge prompt, both generation prompts, the rubric table, the archetype rationale.
4. Re-run any cell without `KeyError: ANTHROPIC_API_KEY` or other API-related errors.
5. Find in section 9 the exact CLI commands that produced `logs/canonical_run_v1.eval` and `logs/canonical_run_v2.eval`.
