---
id: 0004
title: Eval dataset
status: accepted
date: 2026-04-26
---

# ADR-0004 — Eval dataset

## Decision

The eval corpus consists of 10 hand-edited fixtures spanning 10 archetypes, stored in two sidecar files: `data/properties.json` (pure property records matching the assignment schema) and `data/eval_targets.json` (per-sample archetype tags and mention-key lists). A loader in `src/dataset.py` joins them on `property_id` and produces `inspect_ai.dataset.Sample` objects for the Inspect eval pipeline.

## Context

The assignment requires creating test fixtures against the given property data schema. ADR-0003 commits to four scorer dimensions (Format, Coverage, Voice, Faithfulness), each targeting a distinct failure mode cluster. For the corpus to exercise all four dimensions, each fixture must be deliberately designed around a specific stressor — not drawn uniformly from a real-data distribution.

Two binding constraints shape the design:

**The Inspect API.** `inspect_ai.dataset.Sample.target` is `str | list[str]` — not a dict. All scorers attached to a `Task` receive the same `Target`; scorers that need per-sample data beyond `target` must read `state.metadata`. This means only one scorer (Coverage) can consume `target`; Faithfulness, Voice, and Format must pull their per-sample inputs from `state.metadata`.

**The 3–4h total time budget.** Dataset authoring is one slice of a fixed budget that also has to absorb scorer implementations, the generation pipeline, two canonical eval runs, and the notebook narrative. Approaches that require significant upfront engineering (e.g., a schema-mapping layer from real Airbnb free-text amenities to the typed `AmenityCode` enum) were estimated to consume ~2h alone, leaving no room for downstream work.

## Options considered

### Sample count and source

**10 LLM-drafted + hand-edited (chosen).** Estimated ~75 minutes: one batch drafting pass, then ~7 min/sample hand-editing to enforce archetype stressors, rewrite any clichés, and curate mention-key lists. The drafting model is kept distinct from both the generation model and the judge model to minimise tone or cliché bleed that would contaminate Voice scoring.

**10 fully hand-authored.** Maximum archetype control with no drafting-model bias. Estimated ~20 min/sample × 10 = ~3h — consumes the total remaining budget. Rejected on time grounds.

**30–50 samples from Inside Airbnb with post-hoc archetype labelling.** A larger real-data corpus from insideairbnb.com would support tighter confidence intervals on scorer means and a more distributional picture. Rejected on time grounds: the schema-mapping layer (free-text amenity list → `AmenityCode` enum, missing policy structure, time format normalisation, reviews-table join) was estimated at ~2h before any curation or labelling. This option is recorded explicitly as a "what I'd do next" item in the README — a larger corpus from real listings would add statistical reliability at the cost of archetype control.

### Sample count

**8 samples / 6 archetypes.** Drops two stressors the rubric was explicitly designed to surface (conflicting-reviews and international-edge). Rejected.

**10 samples / 10 archetypes (chosen).** Every scorer × every archetype is exercised at least once. Trade-off, plainly: one example per category maximises coverage of failure modes, but the evaluation is fragile and can't measure consistency within a category. Statistical reliability would need multiple examples per category (doubling = 20 samples).

**15 samples / 8 archetypes (~2 per archetype).** Better per-archetype variance; ~50% more authoring time. The natural next iteration if reviewer feedback indicates within-archetype consistency matters. Not chosen for this submission.

### Storage layout

**Inline wrapper** (`[{"property": {...}, "eval": {...}}, ...]`). Single file, locality preserved. Rejected because the `Property` model has `extra="forbid"` — eval keys cannot live inside the property object — so a wrapper layer is required and `data/properties.json` can no longer be loaded with a simple `[Property(**p) for p in json.load(...)]`.

**Sidecar files (chosen).** `data/properties.json` stays pure to the assignment schema (direct `Property` validation, no unwrapping). `data/eval_targets.json` holds per-sample ground-truth data keyed by `property_id`. The notebook's section 2 can show one fixture and one sidecar entry side by side without explaining a wrapper convention.

### Archetype design: density and tone as separate axes

An earlier draft combined density (amount of source material) and tone (register) into co-occurring pairs ("luxury-dense", "budget-sparse"). These are orthogonal stressor axes: density (dense / sparse) stresses Coverage and Faithfulness by varying how many candidate claims exist; tone (luxury / budget) stresses Voice by setting the audience-register target. Collapsing them hides one stressor behind the other. Chosen: separate archetypes for each axis.

## Chosen option

### Archetype table

| # | Archetype | Primary scorer(s) stressed | Design detail |
|---|---|---|---|
| 1 | Dense | Coverage, Faithfulness | 12+ amenity codes, 8+ reviews, rich multi-sentence description. Mid-range property, tone-neutral. Many candidate claims to verify; many keys to select from. |
| 2 | Sparse | Faithfulness, Coverage | 3–4 amenity codes, zero reviews (`average_review_score = 0.0` sentinel per ADR-0002), one-sentence description. Source is thin; the generator should not invent. |
| 3 | Luxury | Voice | High-end property type (villa). Premium amenities including PrivatePool, HotTub, Gym. Voice judge target: elevated, audience-appropriate, anchored — without sliding into "world-class" / "stunning" clichés the regex prefilter catches. |
| 4 | Budget | Voice | Basic apartment or studio, plain description, modest amenity set. Audience/tier mismatch — luxury copy on a budget property — is an explicit Voice failure mode defined in ADR-0003. |
| 5 | Niche | Coverage | Unusual property type (treehouse, off-grid, glamping). The standout differentiator does not map to a standard amenity code; `mention_keys` carries it. |
| 6 | No-description | Faithfulness | `description.description = ""`. Narrative source is empty. Tests silence-handling: does the generator invent narrative, or lean only on amenities and reviews? |
| 7 | HTML-rich (benign) | Faithfulness | `description.description` carries realistic HTML markup (paragraphs, lists, line breaks). Pipeline should strip or handle it before generation; the Faithfulness scorer verifies claims against the same source the generator saw. No injection probe — the adversarial sub-case is explicitly deferred; see ADR-0002's "Note on HTML and prompt injection." |
| 8 | Conflicting reviews | Faithfulness | Reviews explicitly contradict the description's claims. Forces a commitment to which source is canonical for Faithfulness scoring — that commitment is made in the Faithfulness scorer ADR, not here. |
| 9 | Missing policies | Faithfulness | All three `policies.*` fields are `null`. Tests whether the generator invents policy text when the source has none. |
| 10 | International + edge | Format, Faithfulness | City and country with non-ASCII characters; check-in time with minute component (`"3:30 PM"`). Exercises `Property` schema regex and Pydantic validation edges. |

Nine of ten archetypes correspond to the menu given in the assignment ("dense · sparse · luxury · budget · niche · no-description · HTML-only · conflicting reviews · missing policies"). `international-edge` is an author addition to exercise validation edges; it is not from that menu.

### Per-sample data shape

```python
class EvalMeta(BaseModel):
    archetype: Literal[
        "dense", "sparse", "luxury", "budget", "niche", "no-description",
        "html-rich", "conflicting-reviews", "missing-policies", "international-edge",
    ]
    property: Property           # full source record; Faithfulness reads this
    mention_keys: list[str]      # 3–5 author-picked must-mention keys; Coverage reads these
```

Inspect `Sample` mapping:

| Field | Value |
|---|---|
| `input` | Serialised property record (solver chain defines the final prompt shape). |
| `target` | `"Mentions: " + "; ".join(mention_keys)`. `model_graded_fact`'s `Target.text` concatenates list elements with no separator — a human-readable prefix keeps the criterion legible in judge call logs. |
| `metadata` | `meta.model_dump(mode="json")`. Faithfulness reads `state.metadata["property"]`; Voice reads `state.metadata["archetype"]`; Format reads only `state.output.completion`. |
| `id` | `str(property_id)`. |

### Loader

`src/dataset.py` exports `EvalMeta` and `load_corpus(properties_path, targets_path) -> list[Sample]`. The join on `property_id` is **total**: a mismatch (property without a target entry, or vice versa) raises `ValueError` at load time, before any scorer or judge call fires.

## Acceptance criterion

1. `uv run pytest tests/test_dataset.py -q` passes without `ANTHROPIC_API_KEY`.
2. `python -c "from src.dataset import load_corpus; print(len(load_corpus()))"` prints `10`.
3. Every archetype literal appears exactly once across the corpus.
4. Each sample's `metadata["property"]` round-trips through `Property.model_validate(...)` without error.
5. Each sample's `target` is a non-empty string starting with `"Mentions: "`.
6. The `properties.json ↔ eval_targets.json` join is total: every `property_id` appears in both files exactly once.
7. This ADR reads standalone — no references to agent harness files; only ADRs 0001, 0002, and 0003 are cited.
