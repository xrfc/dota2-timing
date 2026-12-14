"""Clock comparison from synthetic captured rows, including recovery and tamper checks."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from test_carry_clock import game

from dota_items.storage import digest, read_json, write_json
from scripts import carry_clock as app


def setup(tmp_path, monkeypatch, empty=False):
    freeze = {"binding": {"protocol_sha256": app.study.PROTOCOL}}
    monkeypatch.setattr(app.study, "load", lambda root: freeze)
    monkeypatch.setattr(app, "ProcessPoolExecutor", ThreadPoolExecutor)
    captured = {}
    for split, mid in (("development", 41), ("validation", 42)):
        lane, native = game()
        for obj in (lane, native):
            obj["identity"].update(match_id=mid, game_build=7000)
            obj["binding"].update(match_id=mid, split=split)
            if split == "validation":
                obj["binding"].update(
                    protocol_sha256=app.study.PROTOCOL, frozen_model_sha256=digest(freeze)
                )
        captured[mid] = lane, native
    prior = app.carry_attribution.observe(*captured[41])
    monkeypatch.setattr(app.study, "development_endpoints", lambda mid: prior)
    monkeypatch.setattr(app.study, "read_game", lambda root, mid, stamp: captured[mid])

    def matches(split):
        return [41] if split == "development" else ([] if empty else [42])

    monkeypatch.setattr(app.study, "matches", matches)
    monkeypatch.setattr(
        app.study, "inventory", lambda root, s: {str(m): "receipt" for m in matches(s)}
    )
    monkeypatch.setattr(app.old, "ROOT", tmp_path / "004")
    offset = {"schema": "carry-arrival-calibration/1", "train_ids": [41], "bias_s": -0.05}
    monkeypatch.setattr(app.study, "original", lambda: ({}, {"arrival": offset}))
    write_json(
        app.old.ROOT / "experiment/development.json",
        {
            "matches": {"41": {"fold": 0}},
            "outer_fits": {"0": {"arrival": {**offset, "train_ids": []}}},
        },
    )
    write_json(tmp_path / "download-summary.json", {"bytes_by_split": {"validation": 100}})
    return captured, freeze, offset


@pytest.mark.parametrize("change", ["none", "empty", "row", "clock", "report", "offset", "inputs"])
def test_synthetic_validation_and_repeat_from_evidence(tmp_path, monkeypatch, change):
    data, freeze, offset = setup(tmp_path, monkeypatch, empty=change == "empty")
    out = tmp_path / "experiment"
    dev = app._evaluate(tmp_path, "development", freeze["binding"], None, 1)
    write_json(out / "development.json", dev)
    app.evaluate(tmp_path, "validation", 1)
    app.evaluate(tmp_path, "validation", 1)
    val = read_json(out / "validation.json")
    assert val["frozen_sha256"] == digest(freeze)
    assert val["summary"]["groups"]["all"]["scored"] == int(change != "empty")
    if change in ("none", "empty"):
        app.summary(tmp_path, 1)
        app.summary(tmp_path, 1)
        report = read_json(out / "acceptance.json")
        assert report["passed"] == {"all": False, "carry": False}
        assert report["development"]["groups"]["carry"]["scored"] == 1
        assert report["validation"]["matches"] == int(change != "empty")
        return
    if change == "row":
        write_json(out / "rows/validation/42.json", {})
    elif change == "clock":
        data[42][1]["events"][1]["wire_s"] += 1 / 30
    elif change == "report":
        val["summary"]["groups"]["all"]["count"] += 1
        write_json(out / "validation.json", val)
    elif change == "offset":
        offset["train_ids"].append(42)
    elif change == "inputs":
        offset["bias_s"] = -0.6
    with pytest.raises(ValueError):
        app.summary(tmp_path, 1)
    assert not (out / "acceptance.json").exists()


def test_fold_release_and_evidence_membership_must_match(tmp_path, monkeypatch):
    _, freeze, _ = setup(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="release"):
        app._games(tmp_path, "validation", None, 1, verify=False)
    with pytest.raises(ValueError, match="release"):
        app._games(tmp_path, "development", digest(freeze), 1, verify=False)
    monkeypatch.setattr(app.study, "inventory", lambda root, split: {})
    with pytest.raises(ValueError, match="Incomplete"):
        app.evaluate(tmp_path, "validation", 1)
    path = app.old.ROOT / "experiment/development.json"
    write_json(path, {"matches": {"41": {"fold": 1}}})
    with pytest.raises(ValueError, match="fold"):
        app.offsets("development")
