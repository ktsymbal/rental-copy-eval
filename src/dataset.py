from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from inspect_ai.dataset import Sample
from pydantic import BaseModel

from src.schema import Property

_DEFAULT_PROPERTIES = Path(__file__).parent.parent / "data" / "properties.json"
_DEFAULT_TARGETS = Path(__file__).parent.parent / "data" / "eval_targets.json"

Archetype = Literal[
    "dense",
    "sparse",
    "luxury",
    "budget",
    "niche",
    "no-description",
    "html-rich",
    "conflicting-reviews",
    "missing-policies",
    "international-edge",
]


class EvalMeta(BaseModel):
    archetype: Archetype
    property: Property
    mention_keys: list[str]


def load_corpus(
    properties_path: Path = _DEFAULT_PROPERTIES,
    targets_path: Path = _DEFAULT_TARGETS,
) -> list[Sample]:
    raw_props: list[dict[str, Any]] = json.loads(properties_path.read_text())
    raw_targets: list[dict[str, Any]] = json.loads(targets_path.read_text())

    properties = {p["property_id"]: p for p in raw_props}
    targets = {t["property_id"]: t for t in raw_targets}

    prop_ids, target_ids = set(properties), set(targets)
    if prop_ids != target_ids:
        parts = []
        if prop_ids - target_ids:
            parts.append(f"properties without targets: {prop_ids - target_ids}")
        if target_ids - prop_ids:
            parts.append(f"targets without properties: {target_ids - prop_ids}")
        raise ValueError("Corpus join is not total — " + "; ".join(parts))

    samples: list[Sample] = []
    for pid, prop_data in properties.items():
        t = targets[pid]
        meta = EvalMeta(
            archetype=t["archetype"],
            property=Property(**prop_data),
            mention_keys=t["mention_keys"],
        )
        samples.append(
            Sample(
                input=json.dumps(prop_data),
                target="Mentions: " + "; ".join(meta.mention_keys),
                metadata=meta.model_dump(mode="json"),
                id=str(pid),
            )
        )

    return samples
