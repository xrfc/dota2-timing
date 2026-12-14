"""Source bindings, complete decisions and post-decision missingness for the casebook."""

import hashlib
import json
from pathlib import Path

import pytest
from test_review_study_report import PROTOCOL, projection

from dota_items.contracts.review_study import fold_for, partition_for
from dota_items.workflow import review_casebook_evidence as evidence
from dota_items.workflow import review_study_report as report


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def sample(tmp_path, monkeypatch):
    root = tmp_path / "reports" / "development"
    monkeypatch.setattr(evidence, "REPORT_ROOT", root)
    monkeypatch.setattr(evidence, "REPO", tmp_path)
    p = projection()
    mid = next(mid for mid in range(1, 50) if partition_for(mid) == "development")
    p.update(match_id=mid, protocol_sha256=PROTOCOL)
    case = p["cases"][0]
    case["key"].update(match=mid, hero="npc_dota_hero_antimage")
    case["fold"] = fold_for(mid)
    case["action"] = case["observed"]["action"] = "unknown"
    case["observed"]["route_reason"] = "ambiguous_geometry"
    for task in case["labels"]:
        if not task.startswith("risk"):
            case["labels"][task] = None
    for window in case["observed"]["income"].values():
        window["neutral"].update(counter=0, event=0)
    risk = case["observed"]["risk"]["20"]
    risk.update(target=None, reason="event_state_conflict", death_seconds=[920])
    case["observed"]["risk"]["30"].update(target=1, death_seconds=[920])
    case["labels"]["risk_death_20"] = None
    case["labels"]["risk_death_30"] = 1

    path = tmp_path / "prepared" / str(mid) / "generation" / "projection.json"
    binding = {
        "match_id": mid,
        "build": 6999,
        "partition": "development",
        "prepared": {"path": str(path), "sha256": _write(path, p)},
        "capture": {"sha256": p["source_sha256"]},
    }
    bundle = report.build_report([p], protocol_sha256=PROTOCOL)
    report.export_report(bundle, root)
    clip = bundle.public["clips"][0]
    manifest = json.loads((root / "export-manifest.json").read_bytes())
    return root, binding, clip, manifest


def test_keeps_actual_zero_and_known_income_with_an_unknown_route(sample):
    _, binding, clip, manifest = sample
    raw, original = evidence.read_case_evidence(clip, manifest)
    assert all(set(row) == {"task", "value"} for row in original["observations"])
    result = evidence.read_match_evidence(binding, [clip], manifest)
    action, outcome = result[clip["clip_id"]]
    assert action == raw
    assert action["action"] is None
    assert action["missing_reason"] == "ambiguous_geometry"
    assert outcome["unchosen_outcomes"] == "unknown"
    rows = {row["task"]: (row["value"], row["missing_reason"]) for row in outcome["observations"]}
    assert rows == {
        "income_creep_30": (120, None),
        "income_neutral_30": (0, None),
        "risk_death_30": (1, None),
        "income_creep_20": (120, None),
        "income_neutral_20": (0, None),
        "risk_death_20": (None, "event_state_conflict"),
    }


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ("file", "file differs"),
        ("identity", "identity/source mismatch"),
        ("incomplete", "missing a registered observation"),
        ("value", "observation differs"),
        ("action", "observation differs"),
        ("roster", "coverage differs"),
        ("prepared", "SHA-256 mismatch"),
        ("partition", "development matches"),
    ],
)
def test_rejects_source_or_stage_drift(sample, change, error):
    root, binding, clip, manifest = sample
    clips = [clip]
    kind = "action" if change == "action" else "outcome"
    name = f"after-{kind}/{clip['clip_id']}.json"
    data = json.loads((root / name).read_bytes())
    if change == "roster":
        clips *= 2
    elif change == "partition":
        binding["partition"] = "evaluation"
    elif change == "prepared":
        Path(binding["prepared"]["path"]).write_bytes(b"{}")
    elif change == "file":
        (root / name).write_bytes(b"{}")
    else:
        if change == "identity":
            data["decision_key"]["t"] += 1
        elif change == "incomplete":
            data["observations"].pop()
        elif change == "value":
            data["observations"][0]["value"] = 0
        else:
            data.update(action="move_to_jungle", missing_reason=None)
        manifest["files"][name] = _write(root / name, data)
    with pytest.raises(ValueError, match=error):
        evidence.read_match_evidence(binding, clips, manifest)


def test_public_assets_and_match_lists_are_bound_to_the_registered_closeout(sample, monkeypatch):
    root, binding, clip, manifest = sample
    mid = binding["match_id"]
    original = manifest["files"]["review.json"]
    manifest_sha = hashlib.sha256((root / "export-manifest.json").read_bytes()).hexdigest()
    receipt = {
        "schema": "review-study-app-export/1",
        "sample_partition": "development",
        "training_sample_review": True,
        "evaluation_state": "sealed",
        "evaluation_receipt": None,
        "product_advice_admitted": False,
        "cases": 1,
        "matches": 1,
        "sample_matches": [mid],
        "prepared": [binding],
        "protocol_sha256": PROTOCOL,
        "export": {
            "clips": 1,
            "schema": report.EXPORT_SCHEMA,
            "manifest_sha256": manifest_sha,
            "public_sha256": original,
        },
    }
    source = {
        "root": root.relative_to(evidence.REPO).as_posix(),
        "matches": 1,
        "cases": 1,
        "model_predictions_are_out_of_fold": False,
    }
    closeout = evidence.REPO / "registered.json"
    monkeypatch.setattr(evidence, "CLOSEOUT", closeout)
    monkeypatch.setattr(evidence, "LIMITS", {"development_matches": 1})

    def register():
        for field, name, sha in [
            ("public", "review.json", original),
            ("export_manifest", "export-manifest.json", manifest_sha),
            ("study_receipt", "study-receipt.json", _write(root / "study-receipt.json", receipt)),
        ]:
            source[field] = {
                "path": (root / name).relative_to(evidence.REPO).as_posix(),
                "sha256": sha,
            }
        monkeypatch.setattr(evidence, "CLOSEOUT_SHA256", _write(closeout, {"report": source}))

    register()
    public, names, _, _ = evidence.load_development_evidence()
    assert public["clips"] == [clip]
    assert names["npc_dota_hero_antimage"] == "敌法师"
    receipt["sample_matches"] = [mid + 1]
    register()
    with pytest.raises(ValueError, match="cohort"):
        evidence.load_development_evidence()
    receipt["sample_matches"] = [mid]
    register()
    (root / "app.js").write_text("changed display names")
    with pytest.raises(ValueError, match="file differs: app.js"):
        evidence.load_development_evidence()
