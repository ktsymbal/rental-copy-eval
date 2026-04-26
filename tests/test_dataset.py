import json
import tempfile
from pathlib import Path
from typing import get_args

import pytest

from src.dataset import Archetype, load_corpus
from src.schema import Property

EXPECTED_ARCHETYPES = set(get_args(Archetype))


def test_all_archetypes_represented():
    archetypes = {s.metadata["archetype"] for s in load_corpus()}
    assert archetypes == EXPECTED_ARCHETYPES


def test_every_archetype_at_least_once():
    archetypes = {s.metadata["archetype"] for s in load_corpus()}
    assert EXPECTED_ARCHETYPES.issubset(archetypes)


def test_every_property_roundtrips():
    for s in load_corpus():
        prop = Property.model_validate(s.metadata["property"])
        assert prop.property_id == int(s.id)


def test_mention_keys_non_empty():
    for s in load_corpus():
        assert len(s.metadata["mention_keys"]) >= 1


def test_target_prefixed_for_model_graded_fact():
    for s in load_corpus():
        assert isinstance(s.target, str)
        assert s.target.startswith("Mentions: ")
        assert len(s.target) > len("Mentions: ")


def test_no_duplicate_ids():
    ids = [int(s.id) for s in load_corpus()]
    assert len(ids) == len(set(ids))


def test_join_mismatch_raises(tmp_path: Path):
    from src.dataset import _DEFAULT_PROPERTIES

    bad_targets = tmp_path / "bad_targets.json"
    bad_targets.write_text(
        json.dumps([{"property_id": 9999, "archetype": "dense", "mention_keys": ["x"]}])
    )
    with pytest.raises(ValueError, match="not total"):
        load_corpus(properties_path=_DEFAULT_PROPERTIES, targets_path=bad_targets)
