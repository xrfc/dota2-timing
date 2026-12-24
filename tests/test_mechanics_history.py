"""Consolidated regression tests for historical mechanics packages (v2-v26, derived v2-v17)."""

import builtins
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

from dota_items.data import mechanics_facts_history as _facts_history
from dota_items.data import mechanics_profiles_history as _profiles_history

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_mechanics_history as _history_builder  # noqa: E402


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _verify_output_receipt(package):
    manifest = _load_json(package / "manifest.json")
    for name, expected in manifest["output_sha256"].items():
        assert hashlib.sha256((package / name).read_bytes()).hexdigest() == expected, (
            package.name,
            name,
        )


@pytest.mark.parametrize("version", list(range(2, 27)))
def test_all_frozen_facts_packages_match_manifest_outputs(version):
    _verify_output_receipt(ROOT / f"knowledge/mechanics/extractions/v{version}")


@pytest.mark.parametrize("version", list(range(2, 18)))
def test_all_frozen_derived_packages_match_manifest_outputs(version):
    _verify_output_receipt(ROOT / f"knowledge/mechanics/profiles/derived-v{version}")


@pytest.mark.parametrize("version", [3, *range(8, 27)])
def test_facts_history_replays_match_frozen_packages(tmp_path, version):
    package = ROOT / f"knowledge/mechanics/extractions/v{version}"
    out = tmp_path / f"v{version}"
    _history_builder.run_facts(version, out)
    assert (
        _load_json(out / "manifest.json")["output_sha256"]
        == _load_json(package / "manifest.json")["output_sha256"]
    )


@pytest.mark.parametrize("version", list(range(2, 18)))
def test_derived_history_replays_match_frozen_packages(tmp_path, version):
    package = ROOT / f"knowledge/mechanics/profiles/derived-v{version}"
    out = tmp_path / f"derived-v{version}"
    _history_builder.run_derived(version, out)
    assert (
        _load_json(out / "manifest.json")["output_sha256"]
        == _load_json(package / "manifest.json")["output_sha256"]
    )


@pytest.mark.parametrize("version", list(range(14, 27)))
def test_facts_history_evaluation_replay_notices_broken_rule_engine(monkeypatch, tmp_path, version):
    builder = _history_builder.facts_builder(version)
    package = ROOT / f"knowledge/mechanics/extractions/v{version}"

    def empty(rule, doc, fields=None):
        return {"sources": [], "targets": []}

    monkeypatch.setattr(builder, "evaluate_rule", empty)
    _, evaluation = builder.run(tmp_path / f"v{version}")
    stored = _load_json(package / "rules-evaluation.json")
    assert json.dumps(evaluation, sort_keys=True) != json.dumps(stored, sort_keys=True)


@pytest.mark.parametrize("version", list(range(13, 27)))
def test_facts_history_every_file_read_is_declared(monkeypatch, tmp_path, version):
    builder = _history_builder.facts_builder(version)
    package = ROOT / f"knowledge/mechanics/extractions/v{version}"
    seen = set()
    real_open = builtins.open

    def spy(file, *args, **kwargs):
        try:
            path = os.path.abspath(os.fspath(file))
        except TypeError:
            return real_open(file, *args, **kwargs)
        if path.startswith(str(ROOT)) and os.path.isfile(path):
            seen.add(os.path.relpath(path, ROOT))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr("io.open", spy)
    builder.run(tmp_path / "out")
    monkeypatch.undo()
    read = {name for name in seen if not name.endswith(".py")}
    assert read
    assert read <= set(builder.declared_inputs())
    assert set(builder.declared_inputs()) == set(
        _load_json(package / "manifest.json")["input_sha256"]
    )


def test_history_builder_records_consolidated_modules():
    builder = _history_builder.facts_builder(26)
    assert "src/dota_items/data/mechanics_facts_history.py" in builder.IMPLEMENTATION
    assert "scripts/build_mechanics_history.py" in builder.IMPLEMENTATION
    derived = _history_builder.derived_builder(17)
    assert "src/dota_items/data/mechanics_profiles_history.py" in derived.IMPLEMENTATION
    assert "scripts/build_mechanics_history.py" in derived.IMPLEMENTATION
    profiles = _load_json(ROOT / "knowledge/mechanics/profiles/derived-v17/hero-profiles.json")
    assert profiles["relations"] == "candidate" and profiles["relation_verified"] is False
    assert "facts-v26.json" in profiles["sources"]["facts"]


def test_v13_changed_and_drift_detection(monkeypatch, tmp_path):
    builder = _history_builder.facts_builder(13)
    assert builder._changed({"a": "1", "b": "2"}, {"a": "1"}) == ["b"]
    assert builder._changed({"a": "1"}, {"a": "1", "c": "3"}) == ["c"]
    assert builder._changed({"a": "1"}, {"a": "1"}) == []
    name = builder.IMPLEMENTATION[0]
    monkeypatch.setitem(builder.IMPLEMENTATION_AT_IMPORT, name, "older")
    with pytest.raises(ValueError, match="changed"):
        builder.run(tmp_path / "v13")


def test_v13_input_drift_detection(monkeypatch, tmp_path):
    builder = _history_builder.facts_builder(13)
    real = builder.digest_inputs
    calls = {"n": 0}

    def drifting(repo=builder.ROOT):
        calls["n"] += 1
        result = real(repo)
        if calls["n"] > 1:
            result[builder.REGISTRY] = "changed"
        return result

    monkeypatch.setattr(builder, "digest_inputs", drifting)
    with pytest.raises(ValueError, match="changed"):
        builder.run(tmp_path / "v13")


def test_v10_illusions_added_and_reach_rule_twenty():
    package = ROOT / "knowledge/mechanics/extractions/v10"
    doc = _load_json(package / "facts-v10.json")
    added = {
        "naga_siren_mirror_image",
        "manta",
        "terrorblade_reflection",
        "ringmaster_funhouse_mirror",
        "spectre_haunt",
        "spectre_shadow_step",
        "dark_seer_normal_punch",
    }
    rows = {
        r["subject"]: r
        for r in doc["rows"]
        if r["mechanism"] == "illusions" and r["origin"] == "t5_correction"
    }
    assert set(rows) == added
    assert all(row["basis"] == "user:U80" for row in rows.values())
    assert rows["manta"]["item_status"] == "purchasable"
    evaluation = _load_json(package / "rules-evaluation.json")
    rule = next(item for item in evaluation["rules"] if item["id"] == "R20")
    assert added - {"terrorblade_reflection"} <= set(rule["targets"])
    assert "terrorblade_reflection" not in rule["targets"]


def test_v17_condition_exception_validation():
    doc = _load_json(ROOT / "knowledge/mechanics/extractions/v16/facts-v16.json")
    with pytest.raises(ValueError):
        _facts_history.v17.build_reviewed(
            doc,
            {
                "condition_exceptions": [
                    {"subject": "nonexistent_ability", "mechanism": "stun", "condition": "base"}
                ]
            },
        )


def test_v26_huskar_and_official_wording():
    package = ROOT / "knowledge/mechanics/extractions/v26"
    derived = ROOT / "knowledge/mechanics/profiles/derived-v17"
    doc = _load_json(package / "facts-v26.json")
    immune = [
        r
        for r in doc["rows"]
        if r["subject"] == "huskar_life_break" and r["mechanism"] == "debuff_immunity"
    ]
    pierce = [
        r
        for r in doc["rows"]
        if r["subject"] == "huskar_life_break" and r["mechanism"] == "pierces_debuff_immunity"
    ]
    assert [(r["decision"], r["basis"]) for r in immune] == [("reject", "user:U126")]
    assert [(r["decision"], r["basis"]) for r in pierce] == [("accept", "user:U126")]
    mech = ROOT / "knowledge/mechanics"
    for name in ("vocabulary-v15.json", "enums-v2.json", "rules-v13.json"):
        text = (mech / name).read_text(encoding="utf-8")
        assert "无视减益免疫" in text
        assert "穿透减益免疫" not in text.split("v15：")[0].split("v13：")[0]
    vocabulary = _load_json(mech / "vocabulary-v15.json")
    term = next(t for t in vocabulary["mechanisms"] if t["id"] == "pierces_debuff_immunity")
    assert term["zh"] == "无视减益免疫"
    for path in derived.rglob("*"):
        if path.is_file():
            assert "穿透减益免疫" not in path.read_text(encoding="utf-8"), path
    assert "穿透减益免疫" not in (package / "facts-v26.json").read_text(encoding="utf-8")


def test_v2_text_hits_and_v4_rulings():
    text_hits = _facts_history.rules_v2.text_hits
    assert {m for m, _ in text_hits("Attacks lower enemy movement by -25%.", ())} >= {"slow"}
    assert "stun" not in {
        m for m, _ in text_hits("Morphling can shift attributes while stunned.", ())
    }
    assert "forced_action" not in {
        m for m, _ in text_hits("召唤一群小精灵治疗魅惑魔女以及身边的友方单位。", ("魅惑魔女",))
    }
    doc_v4 = _load_json(ROOT / "knowledge/mechanics/extractions/v4/facts-v4.json")
    assert all(row["item_status"] not in _facts_history.v4.RETIRED for row in doc_v4["rows"])
    assert all(row["item_status"] not in _facts_history.v4.DEFERRED for row in doc_v4["rows"])
    assert doc_v4["open_ai_conflicts"] == []


def test_derived_v10_item_relations():
    doc = _load_json(ROOT / "knowledge/mechanics/profiles/derived-v10/item-profiles.json")
    assert doc["profiles"]
    assert callable(_profiles_history.v4.item_relations)
