"""End-to-end scoring on a single synthetic validation game and an empty cohort."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_carry_attribution import example, frozen

from dota_items.storage import digest, read_json, write_json
from scripts import carry_attribution as app


@pytest.mark.parametrize("tamper", ["summary", "forecast", "endpoint", "receipt", "freeze", "none"])
def test_validation_rechecks_derived_files_and_replays_macro_counts(tmp_path, monkeypatch, tamper):
    zstandard = pytest.importorskip("zstandard")
    lane, native = example()
    lane["identity"]["game_build"] = 7111
    native["identity"]["game_build"] = 7111
    stamp = {"binding": {"protocol_sha256": app.study.PROTOCOL}}
    lane["binding"].update(
        split="validation", protocol_sha256=app.study.PROTOCOL, frozen_model_sha256=digest(stamp)
    )
    receipts = {"41": "locked"}
    monkeypatch.setattr(app.study, "read_game", lambda root, mid, freeze: (lane, native))
    monkeypatch.setattr(app.study, "load", lambda root: stamp)
    monkeypatch.setattr(app.study, "inventory", lambda root, split: receipts)
    monkeypatch.setattr(app.study, "matches", lambda split: [41])
    monkeypatch.setattr(app.study, "original", lambda: ({"model": {}}, {"arrival": frozen()}))
    monkeypatch.setattr(app, "ProcessPoolExecutor", ThreadPoolExecutor)
    row = {
        "match_id": 41,
        "actor_id": "a",
        "target_id": "t",
        "tick": 43,
        "ranged": True,
        "features": {"hp_fraction": 0.8},
        "labels": {"lh15": 1},
        "reasons": {"lh15": None},
    }
    monkeypatch.setattr(
        app.credit, "prepare", lambda lane: ([row], {"match_id": 41, "unknown": {}})
    )
    monkeypatch.setattr(app.credit, "validation_probabilities", lambda model, rows: [0.85])
    app.evaluate(tmp_path, "validation", 1)
    app.evaluate(tmp_path, "validation", 1)
    out = tmp_path / "experiment"
    report = read_json(out / "validation.json")
    assert report["summary"]["contact"]["groups"]["all"]["endpoints"]["extended"]["paired"] == 1
    assert report["summary"]["credit"]["all_high"]["positive"] == 1
    path = out / "predictions/validation/41.json.zst"
    [saved] = json.loads(zstandard.ZstdDecompressor().decompress(path.read_bytes()))
    assert set(saved) == {
        "match_id",
        "actor_id",
        "target_id",
        "tick",
        "ranged",
        "features",
        "p_lh15",
    }
    assert app._checked(tmp_path, "validation", stamp)["builds"] == {"7111": 1}
    if tamper == "none":
        return
    if tamper == "forecast":
        path.write_bytes(b"changed")
    if tamper == "endpoint":
        (out / "endpoints/validation/41.json.zst").write_bytes(b"changed")
    if tamper == "receipt":
        receipts["41"] = "other"
    if tamper == "freeze":
        stamp["changed"] = True
    if tamper == "summary":
        report["summary"]["gate"]["status"] = "passed"
        write_json(out / "validation.json", report)
    with pytest.raises(ValueError):
        app._checked(tmp_path, "validation", stamp)


def test_empty_validation_cannot_become_a_success(tmp_path, monkeypatch):
    stamp = {"binding": {}}
    monkeypatch.setattr(app.study, "load", lambda root: stamp)
    monkeypatch.setattr(app.study, "inventory", lambda root, split: {})
    monkeypatch.setattr(app.study, "matches", lambda split: [])
    monkeypatch.setattr(app.study, "original", lambda: ({}, {}))
    app.evaluate(tmp_path, "validation", 1)
    assert app._checked(tmp_path, "validation", stamp)["gate"]["status"] == "insufficient_support"
