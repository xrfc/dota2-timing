"""Structural regressions for complete review evidence, not gameplay semantics."""

from copy import deepcopy

import pytest

from dota_items.data.mechanics_review_sources import (
    ReviewSources,
    kv_leaf_inventory,
    kv_literal_changes,
    pointer_at,
    special_value_alignment,
)
from dota_items.data.mechanics_source_blocks import keyvalue_tokens
from dota_items.data.patch_asset_evidence import EvidencePins


def test_duplicate_kv_keys_retain_occurrences_and_do_not_hide_a_change():
    old = keyvalue_tokens('"Values" { "damage" "10" "damage" "20" }')
    new = keyvalue_tokens('"Values" { "damage" "10" "damage" "25" }')
    changes = kv_literal_changes(old, new)
    assert len(changes) == 1
    assert changes[0]["key_path"] == [
        {"key": "Values", "occurrence": 1},
        {"key": "damage", "occurrence": 2},
    ]
    assert changes[0]["old"]["literal"] == "20"
    assert changes[0]["new"]["literal"] == "25"


def test_inserted_kv_field_does_not_turn_shifted_values_into_parameter_changes():
    old = keyvalue_tokens('"value" "7" "other" "9"')
    new = keyvalue_tokens('"new" "6" "value" "7" "other" "9"')
    changes = kv_literal_changes(old, new)
    assert len(changes) == 1 and changes[0]["change"] == "added"
    assert changes[0]["key_path"] == [{"key": "new", "occurrence": 1}]
    assert kv_leaf_inventory(old)[0]["token_index"] != kv_leaf_inventory(new)[1]["token_index"]


def test_nested_occurrences_distinguish_equal_key_names():
    tokens = keyvalue_tokens('"a" { "value" "1" } "a" { "value" "2" }')
    leaves = kv_leaf_inventory(tokens)
    assert leaves[0]["key_path"][0]["occurrence"] == 1
    assert leaves[1]["key_path"][0]["occurrence"] == 2
    assert leaves[0]["key_path"][1] == leaves[1]["key_path"][1]


@pytest.mark.parametrize("text", ['"a" {', "}", '"a"', '"a" }', '{ "a" "b" }'])
def test_incomplete_kv_is_rejected(text):
    with pytest.raises(ValueError):
        kv_leaf_inventory(keyvalue_tokens(text))


def test_special_insertion_preserves_original_indices_and_names():
    old = {"special_values": [{"name": "damage", "values_float": [80]}]}
    new = {
        "special_values": [
            {"name": "scepter_transfer_cooldown", "values_float": [6]},
            {"name": "damage", "values_float": [80]},
        ]
    }
    result = {r["name"]: r for r in special_value_alignment(old, new)}
    assert result["damage"]["differences"] == []
    assert (result["damage"]["old_index"], result["damage"]["new_index"]) == (0, 1)
    assert result["scepter_transfer_cooldown"]["old"] is None
    assert result["scepter_transfer_cooldown"]["new"]["values_float"] == [6]


def test_special_alignment_retains_array_length_and_type_changes():
    old = {"special_values": [{"name": "mana", "values_float": [100]}]}
    new = {"special_values": [{"name": "mana", "values_float": [100.0, 125, 150]}]}
    differences = special_value_alignment(old, new)[0]["differences"]
    assert [d["change"] for d in differences] == ["replaced", "added", "added"]
    assert differences[0]["old"] == 100 and type(differences[0]["new"]) is float


@pytest.mark.parametrize("which", ["old", "new"])
def test_ambiguous_special_names_are_rejected(which):
    original = {"special_values": [{"name": "damage", "values_float": [80]}]}
    old, new = deepcopy(original), deepcopy(original)
    (old if which == "old" else new)["special_values"].append(
        deepcopy(original["special_values"][0])
    )
    with pytest.raises(ValueError, match="Ambiguous"):
        special_value_alignment(old, new)


@pytest.mark.parametrize("pointer", ["/a/01", "/a/-1", "/a/2", "/b", "/bad~2"])
def test_invalid_pointer_cannot_select_another_value(pointer):
    with pytest.raises(ValueError):
        pointer_at({"a": [1, 2]}, pointer)


def test_pointer_escape_is_exact():
    assert pointer_at({"a/b": {"~x": 7}}, "/a~1b/~0x") == 7


def test_public_source_reader_rejects_outside_and_drifted_cache(tmp_path):
    import hashlib

    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    ref = {"path": str(outside), "sha256": hashlib.sha256(outside.read_bytes()).hexdigest()}
    pins = EvidencePins()
    sources = ReviewSources(pins, root)
    with pytest.raises(ValueError, match="outside repository"):
        sources.raw(ref)
    inside = root / "inside.json"
    inside.write_text("{}")
    ref["path"] = str(inside)
    assert sources.json(ref) == {}
    inside.write_text('{"changed":true}')
    with pytest.raises(ValueError, match="changed before publication"):
        pins.verify()
