# Property Listing Content Generator

A content generation pipeline for vacation rental listings, evaluated with [Inspect AI](https://inspect.aisi.org.uk/).

## Approach

The pipeline generates four sections of marketing copy from structured vacation rental data — hero headline, highlights, "about this place", and amenity descriptions — via a tool-call schema so output is always typed JSON.


The eval suite scores four dimensions: faithfulness, coverage, format, and voice. Faithfulness is the safety-critical one (a hallucinated amenity or policy creates real guest harm) and gets the most engineering investment.
The notebook walks through rubric design, v1 baseline scores, and failure analysis.

## Run

```bash
# Install dependencies (Python 3.13, no API key needed for tests)
uv sync

# Run the test suite
uv run pytest -q

# Run the eval (needs ANTHROPIC_API_KEY)
PYTHONPATH=. uv run inspect eval evals/listing_copy.py \
  --model anthropic/claude-haiku-4-5 \
  --log-dir logs
```

The `--model` flag sets the judge model for faithfulness, coverage, and voice. The generator model is hardcoded in `src/pipeline.py` (`claude-sonnet-4-5`).

## View results

The committed logs in `logs/` can be read without an API key:

```bash
# Interactive browser UI
uv run inspect view --log-dir logs

# Or open the notebook
uv run jupyter lab notebooks/evals.ipynb
```

`logs/canonical_run_v1.eval` is the primary log. `logs/canonical_run_v1.json` is a human-readable mirror (grep-able without tooling).

The notebook (`notebooks/evals.ipynb`) is the narrative deliverable. It reads the committed log and walks through: rubric design, v1 baseline scores, failure analysis with judge reasoning excerpts, and a discussion of what the eval surfaced and where to go next.

## How I used AI

This project was developed with the assistance of Claude Code, primarily for scaffolding, ADR drafting, and expanding evaluation cases.

All architectural decisions, evaluation design, and final implementations were reviewed and validated manually. AI-generated outputs were treated as suggestions and verified for correctness, consistency, and failure modes before inclusion.

Only curated artifacts are included in this repository; intermediate drafts and exploratory work were omitted for clarity.
