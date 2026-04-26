---
id: 0003
title: Eval rubric
status: accepted
date: 2026-04-26
---

# ADR-0003 — Eval rubric

## Decision

The eval suite measures generated listing copy along **four dimensions**, each acting as primary owner of one failure-mode cluster (see *Failure modes*). Dimensions overlap rather than partition: a single bad sample can drag more than one score. Each dimension commits to a method *category* (deterministic, single-call structured judge, multi-call semantic groundedness, or `model_graded_fact`); concrete prompts, regex lists, judge models, and algorithm choices are deferred to per-scorer ADRs.

| # | Dimension | Method category | Cost / sample |
|---|---|---|---|
| 1 | Format | Deterministic — Pydantic + counters | 0 LLM calls |
| 2 | Coverage | `model_graded_fact` against per-sample required-key list | 1 LLM call |
| 3 | Voice | Deterministic banned-phrase regex prefilter + single-call structured judge | 1 LLM call (plus free regex) |
| 4 | Faithfulness | Multi-call semantic groundedness scorer | several LLM calls |

A fifth failure-mode cluster (Section-role collapse) is enumerated below but **not implemented** in this take-home — see *Considered and rejected*.

Aggregation is mean per dimension. There is no overall composite score; combining heterogeneous failure modes into a single number was explicitly rejected (see Options).

## Context

The eval suite is the deliverable; ADR-0001 commits the notebook to displaying the rubric inline, and ADR-0002 commits both input and output schemas. Neither commits to *what* the suite measures or *how* each dimension is scored. That gap is what this ADR closes.

The rubric is the artefact a reviewer reads first to assess judgment about *what matters* for property-listing copy. The cut here must therefore be defensible by reference to specific failure modes observed in production listings, not by importing a generic LLM-eval template.

Two upstream constraints shape the design:

- The output schema (`GeneratedCopy`) has four sections — headline, highlights, about, amenities descriptions — each with a distinct rhetorical role per the production-listing research in `docs/research/lodgify_listing_format.md`.
- The input schema (`Property`) preserves raw HTML in `description.description` and uses a typed amenity enum. Faithfulness scoring must work against the same source the generator saw; HTML handling is a downstream-owned concern (see *Considered and rejected*).

## Options considered

### Option 1 — Composite single-judge rubric

One LLM judge call per sample, rendering all criteria (faithfulness, coverage, style, etc.) in one structured tool output.

- **Pro:** cheapest — one call covers everything.
- **Con:** documented dimension-domination bias in combined-criteria judges (MT-Bench, G-Eval): the most salient criterion swamps the others, masking specific failures. Produces a single score that's hard to act on for prompt iteration. **Rejected.**

### Option 2 — Failure-mode-clustered dimensions, one primary owner per cluster (chosen)

One dimension per cluster, cheapest method that does the job. Faithfulness gets a multi-call scorer because hallucination is safety-critical for vacation rentals; everything else stays single-call or free.

- **Pro:** when a score moves, there's a known place to look. Deterministic checks block trivial errors before judge calls fire.
- **Con:** more judge calls per sample than Option 1.
- **Chosen.**


## Failure modes the rubric must catch

Four production-listing failure modes (research in `docs/research/lodgify_listing_format.md`) plus one structural failure. The table groups sub-failures into clusters and names the primary scorer for each.

| # | Failure-mode cluster | Sub-failures absorbed | Impact                                                | Primary dimension |
|---|---|---|-------------------------------------------------------|---|
| 1 | **Hallucination** | Copy claims a fact the source doesn't support (e.g. "private hot tub" that isn't there); numeric off-by-ones ("sleeps 9" when `max_guests = 8`); internal contradictions across sections (headline says adults-only, about says family-friendly); off-topic content (weather, area, things the source doesn't mention). All four reduce to "claim doesn't trace to source." | Refunds, negative review rate, compliance.            | **Faithfulness** |
| 2 | **Missing differentiator (semantic)** | Copy reads as a generic instance of its property type; omits the standout facts (oceanfront, sleeps-twelve, adults-only) that would actually drive a booking; headline lacks a differentiator or echoes `property_name` verbatim. *Literal* SEO-keyword absence is a related but separate concern, not in this rubric — see *Considered and rejected*. | Lower CTR from search.                                | **Coverage** |
| 3 | **Flat or generic prose** | Instructional fact-listing with no sensory texture; sensory writing that could describe any property of the same type; marketing clichés ("world-class", "stunning", "perfect for everyone"); audience/tier tone mismatch (luxury copy on a budget property). | Lower engagement, lower CR to booking, trust erosion. | **Voice** |
| 4 | **Section-role collapse** | Highlights become an amenities list rather than reasons-to-book; intra-section duplication (two highlights saying basically the same thing); inter-section repetition (same fact carried in headline, highlights, *and* about). | Bounce, poor scannability.                            | *Not implemented in this take-home* — see *Considered and rejected*. |
| 5 | **Structural runaway** | Bullet counts outside schema bounds, paragraphs past length caps, fields the wrong shape. | Hard breaks in template rendering.                    | **Format** |


## Chosen rubric

### Design principles

1. **Deterministic first.** Format is fully free. Voice is gated by a free banned-phrase regex prefilter so cliché-heavy copy is caught before the judge call fires.
2. **Method is not dimension.** Banned-phrase regex is a *method* that could power several dimensions (clichés for Voice, slurs for a future Bias dimension, legal terms for compliance). It lives inside the dimension it serves — for this rubric, Voice — not as a dimension of its own.
3. **One structured call per dimension.** No combined judges where one criterion dominates. Each cheap-judge dimension is one focused call with one rubric.
4. **Faithfulness gets the engineering investment.** Hallucination is the safety-critical failure mode for vacation rentals (a fabricated hot tub causes a real-world refund); it earns the multi-call treatment while everything else stays single-call or free.
5. **Offline rubric as proxy for production signal.** No deployed system exists, so the rubric measures offline what would map to specific online failures: Faithfulness → post-stay review damage and refunds; Coverage → click-through from search; Voice → engagement, booking-from-view, and trust erosion (cliché-driven); Format → hard display breaks.

### The four dimensions

#### 1. Format

The output has the right shape: bullet counts within bounds, schema-valid fields, lengths that don't run away.

- **Bad:** 12 highlight bullets (schema allows 3–6), or an about-paragraph at 1,500 words.
- **Good:** 5 highlights, about-paragraph at 150 words.
- **Why isolated:** purely structural — doesn't care what the words say.
- **Method:** Pydantic validation (already provided by `GeneratedCopy`) plus word/bullet counters. Zero LLM calls.
- **Downstream owner:** trivially implementable inline; no further ADR.

#### 2. Coverage

For each property, an eval-author-picked list of "must-mention" keys based on the archetype. The judge checks whether the copy mentions each one.

- **Bad (luxury-oceanfront archetype, required keys: ocean, hot tub, group capacity):** copy reads as a generic luxury home, never mentions the ocean.
- **Good:** copy mentions oceanfront views, the private hot tub, and the eight-person capacity.
- **Why isolated:** Faithfulness asks "is everything claimed *true*?" Coverage asks "is everything *important* mentioned?" A copy can be 100% faithful and still skip the headline differentiator.
- **Method:** `model_graded_fact` with the required-key list as the per-sample target. One LLM call per sample.
- **Downstream owner:** future coverage scorer ADR (judge prompt, target-format).

#### 3. Voice

Grades prose quality: sensory, audience-appropriate, anchored to this property.

- **Bad (flat / instructional):** "This is a house with three bedrooms. The kitchen has equipment. Guests can sleep eight people."
- **Bad (sensory but generic):** "Warm sunlight, gentle breezes, comfortable beds, the smell of fresh coffee in the morning. A perfect retreat for your next getaway." Could describe any rental anywhere.
- **Bad (cliché-heavy):** "World-class amenities and stunning views — perfect for everyone." Caught by the regex prefilter without a judge call.
- **Good:** "Sunlight pours through the panoramic window onto the slate floor of the open kitchen — your morning espresso brews on the Keurig while you watch the tide come in."
- **Why isolated:** this is *prose texture and anchoring*. Doesn't care if the facts are right (Faithfulness's job) or if the required keys appear at all (Coverage's job).
- **Method:** layered. Free banned-phrase regex prefilter via Inspect's `pattern()` (three categories: clichés like "world-class", superlatives like "stunning", weasels like "many"). Then one structured judge call grading three sub-criteria: tone (warm, audience-appropriate, not robotic), sensory language, and specificity — both *experiential* ("Keurig with a starter pack" beats "coffee maker") and *anchoring* (couldn't be lifted onto a different property of the same type).
- **Downstream owner:** future voice scorer ADR (judge prompt and the final regex wordlist per category).

#### 4. Faithfulness

Every concrete claim in the generated copy must be supported by the input `Property` record.

- **Bad:** copy says "minutes from downtown" — input has no location info that supports this. Or "newly renovated" — input never mentioned renovation.
- **Good:** every concrete claim has a corresponding source field.
- **Why it's the headline dimension:** hallucination is safety-critical for vacation rentals — a fabricated "private hot tub" or "ocean view" causes a real-world refund.
- **Why isolated from Coverage:** Coverage = recall (what's missing); Faithfulness = precision (what's invented). Different failure modes.
- **Method category:** multi-call semantic groundedness scorer (i.e. neither a single combined judge nor a deterministic match). Multi-call is justified because per-claim verification produces inspectable judge reasoning. Implementation source — an existing library (Ragas `Faithfulness`, DeepEval `FaithfulnessMetric`, TruLens groundedness) wrapped as an Inspect `@scorer`, or a custom Inspect scorer — is not picked here; neither is the underlying algorithm (Ragas-style two-stage extract→verify, FActScore atomic-claim verification, single-call structured tool returning a claim list with verdicts, or claim-graph variants).
- **Cost shape:** several LLM calls per sample (order of magnitude, not 1, not 100). Precise per-sample call count depends on the algorithm and is set downstream.
- **Downstream owners:** future ADRs — *faithfulness dimension* (what counts as a claim, how silence-as-absence is handled, whether the source is raw HTML or stripped text) and *faithfulness scorer* (algorithm + implementation source).

## Considered and rejected dimensions

Grouped by reason for rejection.

### Absorbed by a chosen dimension

- **Distinctiveness** ("could this copy describe a different property of the same type?"). Coverage's per-archetype required keys force property-specific facts; Voice's specificity sub-criterion grades anchoring. Residual signal too small to justify a separate judge call.
- **Verbatim policy/numeric** (`includes()` for check-in, max guests). Strictness check on facts that *are* mentioned is inherently non-deterministic — duplicates Faithfulness. Deterministic version conflates with Coverage and false-positives when copy validly omits the fact.
- **Sentiment / over-promising.** Folded into Voice (regex prefilter catches superlatives; judge catches the broader over-promising tone).
- **Internal cross-section consistency.** Falls out of Faithfulness when every section is verified against the same source.
- **Inter-section repetition** as a standalone dimension. Weak signal in isolation; subsumed by the Section-role-collapse cluster, which is itself deferred (below).

### Wrong shape for an offline rubric

- **Production metrics** — A/B testing, conversion rate, engagement (time on page, scroll depth, click-through), booking-value lift, post-stay review sentiment. The actual business goals for any deployed system. Rejected structurally: an offline eval has no live traffic. The chosen dimensions are the *proxy* for these signals (mappings in design principle 5).
- **Reading level (Flesch).** Deterministic readability formula based on sentence and word length. Rewards flat short prose ("This house has 3 rooms.") and penalises the sensory longer-sentence style of good listing copy.
- **SEO / target keywords.** A genuine, distinct failure mode — Coverage's semantic match accepts paraphrase ("by the water" for "ocean") while SEO ranking depends on literal target tokens. Rejected for *scope*: real SEO is demand-driven (Google Keyword Planner, Ahrefs, on-platform search analytics), and target keywords often don't appear in the source ("lake michigan vacation rental" when the host wrote "lakeside retreat"). Operationalising it requires per-property keyword lists from search-demand data this take-home doesn't have; inventing them on priors would model a production concern without its inputs. Deferred to a future product context.

### Deferred — real failure mode, cut for take-home effort/impact

- **Section roles** (failure cluster #4 in the table above). A real production failure with bounce as proxy, but cut from the implemented rubric: the prompt-design effort (highlights-vs-amenities role fit, intra-section duplication, inter-section repetition across all four sections) is high relative to the business proxy. The cluster stays in the failure-mode table for honesty — it isn't covered, just deferred. Owner if revived: a future section-roles scorer ADR.

### Out of scope for this take-home

- **Image-text alignment.** Vision out of scope; `image_urls` are decorative for the pipeline.
- **Bias / inclusive language.** Important in production; a future dimension when corpus and wordlist exist.
- **Translation quality.** Single-language pipeline.
- **HTML in `description.description` and prompt-injection resilience.** Splits across multiple downstream owners — generation pipeline (how prompts are built, raw vs stripped source), faithfulness scorer (raw vs stripped at verify time), dataset (`html-only` archetype). The production threat model (sanitisation, injection-detection pre-pass, structured-tool fencing) is explicitly **not addressed** here; the take-home corpus is author-controlled.

## Acceptance criterion

1. The four dimensions are each implemented or stubbed by a downstream scorer, with the method category preserved (deterministic / `model_graded_fact` / single-call structured judge with regex prefilter / multi-call semantic groundedness).
2. No scorer aggregates across dimensions: each scorer reports its own `Score`, and Inspect's metric pipeline aggregates per-dimension means.
3. Notebook section 3 ("Eval rubric") draws its content from this ADR — the failure-mode table and the dimension blocks above are the source of truth for what the reviewer sees.
4. Every rejected dimension in the list above either has a named downstream owner or is explicitly named as not-addressed-by-this-deliverable; no rejected concern is left dangling without an owner or a scope marker.
