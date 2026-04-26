---
id: 0002
title: Schemas — Property and GeneratedCopy
status: accepted
date: 2026-04-26
---

# ADR-0002 — Schemas: Property and GeneratedCopy

## Decision

Define two Pydantic v2 models in `src/schema.py`:

- `Property` — the input, translating the property data schema given in the assignment.
- `GeneratedCopy` — the output, the four marketing-copy sections the pipeline must produce.

Both belong in one ADR because evals come first: format / coverage / faithfulness scorers introspect both schemas directly, so the output shape is a scorer-facing decision, not a downstream pipeline detail.

### `Property` — input schema

- `description.description` is kept **raw** (HTML preserved); no stripping in the model. Prompt-injection risk is **not addressed** by this ADR — keeping raw is the lossless choice that lets a future layer decide how to handle it (see *Note on HTML and prompt injection* below).
- `amenities: list[AmenityCode]` where `AmenityCode` is a `StrEnum` of synthesized canonical codes (CamelCase, mirroring Lodgify's style: e.g. `BathroomAndLaundry`, `DishWasher`, `InternetBroadband`). The enum lives in `src/schema.py` and seeds ~20 codes spanning representative categories: connectivity, kitchen, laundry, climate, outdoor, parking, accessibility, safety, entertainment, wellness. Adding codes is a deliberate, reviewable schema change.
- `policies.cancellation_policy`, `policies.payment_schedule`, `policies.damage_deposit` are each typed `str | None` with **no default** — the keys must be present in the input, values may be `null` (matches the spec literally; an omitted key is a corpus bug). Structural enforcement comes from the predefined `Policies` model fields + `extra="forbid"`, not from constraining the value vocabulary. Every other field is required.
- `house_rules.check_in_time` / `house_rules.check_out_time` are typed `str` constrained by `Field(pattern=r"^(1[0-2]|[1-9])(:[0-5]\d)? (AM|PM)$")` — 12-hour clock with optional minutes (e.g. `"3 PM"`, `"11 AM"`, `"11:30 AM"`). String-typed per spec, but with a verbatim format the policy scorer can `includes()`-check against.
- `average_review_score: float ∈ [0, 5]`, non-null per literal spec. Convention: when `num_of_reviews == 0`, the field is set to `0.0` in the corpus; the convention is to be carried into whatever decision drives corpus authoring, and treated as a sentinel by scorers that care.
- Numeric ranges enforced via `Field`: `max_guests ≥ 1`, `bedrooms ≥ 0`, `bathrooms ≥ 0`, `num_of_reviews ≥ 0`, latitude `∈ [-90, 90]`, longitude `∈ [-180, 180]`.
- `model_config = ConfigDict(extra="forbid")` on every nested model — typos in `data/properties.json` fail loudly at load time.
- Field paths are stable and match the spec verbatim, so scorer code reads e.g. `prop.house_rules.check_in_time` without translation layers.

### `GeneratedCopy` — output schema

- `hero_headline: str` with `Field(min_length=1, max_length=120)`; word-count rule (4–16 words) is enforced by the model-level validator alongside char bounds.
- `highlights: list[str]` with `Field(min_length=3, max_length=6)`; each bullet `Field(min_length=1, max_length=140)`. 3–6 bullets is typical marketing-copy density and gives the coverage scorer a stable target.
- `about: str` with `Field(min_length=1, max_length=2000)`; word-count rule (80–220 words) is enforced by the model-level validator alongside char bounds.
- `amenities_descriptions: list[str]` with `Field(min_length=3, max_length=8)`; each item `Field(min_length=1, max_length=120)`. One short line per amenity highlight, matching the flat-list format observed on real Lodgify-powered properties (see `docs/research/lodgify_listing_format.md`). The coverage scorer checks which `Property.amenities` codes are referenced across the list — no enum keys in the output.
- `model_config = ConfigDict(extra="forbid")`, same as `Property`.

## Context

The eval suite needs typed sources of truth on **both sides** of the pipeline so that:

- Format / numeric / verbatim-policy scorers introspect models directly (no string parsing).
- The corpus author catches typos and missing keys at load time, not in a judge call.
- The faithfulness scorer feeds an unambiguous source record to the judge — any ambiguity in the source obscures whether a failure is a generation or a data issue.
- The coverage scorer compares `GeneratedCopy.amenities_descriptions.keys()` against `Property.amenities` directly, on `AmenityCode`-typed values, with no string-matching glue.

The input shape is dictated by the assignment; the open choices are typing strictness, HTML handling, and which fields can be missing. The output shape is a design choice driven by what the scorers need: number of sections, how amenity descriptions are addressed, where length is hard-failed vs graded. Each is decided below.

## Options considered

Each sub-decision leads with the choice and why; rejected alternatives follow. Sub-decisions are grouped by which schema they affect.

### `Property` (input) — HTML handling in `description.description`

The real question is **where** HTML stripping happens, not whether it does.

- **Chosen — keep raw in the schema; the pipeline strips before generation if it wants.** Lossless at the boundary; transformation is a pipeline concern; the faithfulness scorer compares against whatever the LLM actually saw.
- *Rejected — strip in the schema (on load).* Lossy: no consumer ever sees the raw HTML; can't inspect for injection or compare raw vs cleaned prompts later.
- *Rejected — never strip; raw all the way through.* Wastes tokens; risks the model copying markup into the output.

### `Property` — amenity typing

- **Chosen — `StrEnum AmenityCode` of ~20 synthesized canonical codes.** Pydantic validates membership at load; typos in corpus or scorer code fail fast; the "niche" archetype just adds a code.
- *Rejected — `list[str]`.* Defers vocabulary validation to the scorer where typos already cost a judge call.
- *Rejected — external vocabulary file (`data/amenities.json`).* Indirection without benefit at this scale.

### `Property` — validation strictness

- **Chosen — `extra="forbid"` on every nested model.** Typos like `policys` fail at load. Verified in research that `extra="forbid"` does **not** cascade in Pydantic v2 — must be set per nested model.
- *Rejected — `extra="ignore"` (Pydantic default).* Typos pass silently; the field appears `None`; scorer degrades.

### `GeneratedCopy` (output) — overall shape

- **Chosen — single `GeneratedCopy` model returned by one structured call.** One generation per property; format scorer introspects all four sections at once; maps cleanly onto Anthropic structured output.
- *Rejected — four separate generation calls (one per section).* Quadruples cost; the eval has to track four traces per property.
- *Rejected — free-form text + post-hoc parser.* Reverts to string parsing; defeats typed evals.

### `GeneratedCopy` — length constraints, schema vs scorer

- **Chosen — char-length caps and word-count rules together in the schema (`GeneratedCopy.@model_validator`).** Format failures surface as `ValidationError`; the format scorer wraps `model_validate_json` and translates any error to `Score(value=0.0)` — the hard-fail *is* the format-dimension signal. Keeps the rule next to the type that owns it; removes word-count code from the scorer.
- *Rejected — char caps in the schema, word-count rules in the scorer.* Splits two deterministic format checks across two modules; duplicates a word-count helper that has no other caller.

## Note on HTML and prompt injection

The schema decision (raw vs stripped) does not by itself create or eliminate prompt-injection risk. HTML in `description.description` could in principle carry hidden instructions (inside comments, attributes, or tags) that an LLM may interpret. Two things to be clear about:

- **In our take-home corpus**, we author every byte. The `html-only` archetype carries realistic but benign HTML; if we want the eval to surface injection failures, that is a deliberate adversarial sub-case authored when the corpus is built — not a property of the schema.
- **In real Lodgify production data**, descriptions originate from hosts and could contain adversarial content. Mitigation (fencing the source with strong delimiters, sanitising before send, feeding the source via a structured tool input, or running an injection-detection pre-pass) is **not addressed anywhere yet** — it is an open concern for whichever future decision defines generation behaviour. Stripping HTML in the schema would mask the source the LLM actually saw, making faithfulness scoring less truthful — the wrong place to defend.

The schema's job is fidelity to the source. Safe handling is unowned at present and must be picked up downstream.

## Acceptance criterion

1. `from src.schema import Property, GeneratedCopy, AmenityCode` works.
2. `tests/test_schema.py` passes without `ANTHROPIC_API_KEY`, covering:

   For `Property`:
   - A canonical valid record loads.
   - Each `policies.*` field accepts both arbitrary strings and `null`, and requires the key to be present (omitting any `policies.*` key raises `ValidationError`).
   - Removing any other required key raises `ValidationError`.
   - An out-of-range numeric (e.g. `average_review_score = 6.0`) raises `ValidationError`.
   - An unknown extra key (e.g. `policys`) raises `ValidationError` — verified at every nesting level (top-level, `description`, `rental_info`, `location`, `policies`, `house_rules`).
   - An unknown `AmenityCode` (e.g. `"Teleporter"`) raises `ValidationError`.
   - `check_in_time` / `check_out_time` reject malformed values (`"15:00"`, `"3pm"`, `"13 PM"`, `"0 AM"`, `"3 pm"`) and accept valid 12-hour values (`"3 PM"`, `"11 AM"`, `"11:30 AM"`, `"12 AM"`, `"12 PM"`).

   For `GeneratedCopy`:
   - A canonical valid output loads.
   - `highlights` with fewer than 3 or more than 6 items raises `ValidationError`.
   - An empty `hero_headline` / `about` / bullet / amenity description raises `ValidationError`.
   - `amenities_descriptions` with fewer than 3 or more than 8 items raises `ValidationError`.
   - An empty amenity description string raises `ValidationError`.
   - An unknown extra key on `GeneratedCopy` raises `ValidationError`.

3. Field paths exposed by `Property` match the verbatim spec one-to-one — no renames, no flattening (the new enums and the time-format regex are typing constraints, not path changes).
4. Both models are import-only (no I/O, no LLM calls); the corpus loader uses `Property`, the generation pipeline uses both.

## Amendment — 2026-04-26

The "length constraints" decision originally placed word-count rules in the format scorer ("brittle to prompt tweaks"). Implementing the rubric (ADR-0003) moved them into `GeneratedCopy.@model_validator` instead.

The original "brittle" concern assumed a pipeline that constructs `GeneratedCopy` instances and propagates exceptions. In the eval rubric the format scorer wraps `model_validate_json` and a `ValidationError` becomes `Score(value=0.0)` — the hard-fail *is* the format signal, not a pipeline crash. The rule lives once, declaratively, next to the type that owns it; the scorer becomes a thin wrapper.

Word-count rules don't appear in `model_json_schema()`, so a generation step using `GeneratedCopy` as a structured-output tool schema sees only char bounds — the model can drift on word counts and a `ValidationError` will surface client-side. That drift is exactly what the Format dimension is meant to catch; a real generation pipeline that needs reliability can include the word-count rule in the prompt and retry on `ValidationError`.

Other scorers that need a typed `GeneratedCopy` will inherit `ValidationError` on word-count drift; how they surface that (Score(0.0), NOANSWER, skip-and-report) is each scorer ADR's call.

Sections above were updated in-place; this note is kept so the change of mind is not silent.
