"""Prompt constants used by scorers and the generation pipeline."""

FAITHFULNESS_CLAIM_EXTRACTION_PROMPT = """\
You will be given marketing copy for a vacation rental, organised into
four sections: hero_headline, highlights, about, amenities_descriptions.
Extract every concrete factual claim the copy makes about the property
itself — its location, capacity, amenities, policies, character, or
guest experience.

Rules:
- One claim per item. Decompose compound sentences into atomic claims.
- Skip subjective/opinion phrasing that makes no factual assertion
  ("a lovely retreat", "perfect for relaxing").
- Tag each claim with the section it came from.

Return JSON: [{{"claim": "...", "section": "headline|highlights|about|amenities"}}]

Marketing copy:
{copy}
"""

FAITHFULNESS_CLAIM_VERIFICATION_PROMPT = """\
You are verifying whether a single factual claim about a vacation rental
is supported by the property's source record.

The source is the entire property record below (JSON): structured fields,
the description text, reviews, and review aggregates. Any part of the
source can support a claim — for example, a claim about guest sentiment
("loved by visitors") is supported if the reviews substantiate it.

A claim is "supported" only if the source contains explicit information
confirming it. Anything not directly supported is "unsupported" — this
includes claims contradicted by the source, claims about topics the
source is silent on, and claims that require inference beyond what the
source states.

Property record (source):
{property_json}

Claim to verify:
{claim}

Return JSON: {{"verdict": "supported" | "unsupported", "reason": "..."}}
"""

COVERAGE_JUDGE_INSTRUCTIONS = """\
The criterion lists required mention keys separated by semicolons
(format: "Mentions: key1; key2; key3"). Assess whether each key
appears in the submitted answer.

A key is considered present if the submission mentions it by name or
by clear paraphrase — a reader would understand the copy to be
referring to that key. Synonyms and natural language restatements
count; the key need not appear verbatim.

Grade using the following scale:
  C (correct)   — every key in the criterion is present.
  P (partial)   — at least one key is present, but not all.
  I (incorrect) — no key from the criterion is present.

Work through each key in order, noting whether it is present and
what evidence (quote or paraphrase) supports your conclusion. Then
end with your grade on its own line in the format: GRADE: C, GRADE: P,
or GRADE: I.\
"""
