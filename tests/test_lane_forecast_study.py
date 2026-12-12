"""Exercise the CLI workflow without consulting registered data or other partitions."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from test_lane_forecast import decision, followup, seal
from test_whole_wave_review import original

from dota_items.modeling.awareness.lane_forecast_evaluation import evaluate_task
from dota_items.storage import file_hash, read_json, write_json
from dota_items.workflow import lane_forecast_study as study
from dota_items.workflow.lane_forecast_summary import summary


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "OUTPUT", tmp_path)
    monkeypatch.setattr(study.archive, "historical_matches", lambda: pytest.fail("wrong cohort"))
    monkeypatch.setattr(study.pilot, "matches", lambda: list(range(1, 11)))

    def read(mid):
        frames = original()
        if mid % 3:
            for f in frames[52:]:
                for c in f["creeps"][2:]:
                    c["x"] += 1500 if mid % 3 == 1 else -1500
        return {2: frames, 3: frames}, {"match_id": mid, "build": 7011}, set()

    monkeypatch.setattr(study.pilot, "read", read)
    return study.freeze("pilot", "tiny")


def test_public_receipt_never_needs_a_real_study(monkeypatch):
    monkeypatch.setattr(study.archive, "historical_matches", lambda: pytest.fail())
    monkeypatch.setattr(study.pilot, "matches", lambda: pytest.fail())
    assert study.public() == read_json(study.ROOT / "docs/acceptance/lane-forecast-001.json")


def test_complete_immutable_run_and_blind_aggregate_export(pilot):
    assert pilot["screening"]["eligible"] == 20
    out = study.evaluate("pilot", "tiny", pilot["sha256"])
    assert out["scored"] == {"meeting": 10, "access": 10}
    result = read_json(Path(out["path"]))
    assert result["builds"] == {"7011": 10}
    for task in result["tasks"].values():
        assert len(task["oof"]) == 10
        assert len(task["choices"]) == 5
        assert task["coverage"]["unknown"] == 10
        assert all(sum(map(sum, m["scores"]["confusion"])) == 10 for m in task["methods"].values())
        assert len(task["controls"]) == 10
    a = result["tasks"]["access"]
    assert a["access_diagnostics"]["posthoc_only"]["observed_static"]["micro"]["accuracy"] == 1
    assert a["methods"]["reach"]["scores"] == a["methods"]["fixed"]["scores"]
    assert a["warnings"]["lr_mechanism"]["events"] == 7
    export = summary("pilot", "tiny", out["sha256"])
    assert export["matches"] == 10
    primary = export["tasks"]["meeting"]["strata"]["team_2"]["primary"]
    assert primary["reference"] == "simple_accuracy" and "brier" not in json.dumps(primary)
    assert "1-2-40" not in json.dumps(export)
    posthoc = export["pilot_posthoc"]["meeting_lr_state_vs_simple_accuracy"]
    assert posthoc["all"]["matches"] == posthoc["team_2"]["matches"] == 10
    assert posthoc["all"]["accuracy_gain"] == pytest.approx(
        export["tasks"]["meeting"]["methods"]["lr_state"]["accuracy"]["gain"]
    )
    with pytest.raises(ValueError, match="Results SHA"):
        summary("pilot", "tiny", "0" * 64)
    with pytest.raises(FileExistsError):
        study.evaluate("pilot", "tiny", pilot["sha256"])
    with pytest.raises(FileExistsError):
        study.freeze("pilot", "tiny")


def test_verify_scope_and_sha_before_contact_or_fit(pilot, monkeypatch):
    monkeypatch.setattr(study, "_reveal", lambda data: pytest.fail("revealed"))
    with pytest.raises(ValueError, match="SHA"):
        study.evaluate("pilot", "tiny", "wrong")
    source = Path(pilot["path"])
    data = read_json(source)
    data["header"]["scope"] = "wave"
    write_json(source, data)
    with pytest.raises(ValueError, match="Invalid freeze"):
        study.evaluate("pilot", "tiny", file_hash(source))
    with pytest.raises(ValueError):
        study.freeze("pilot", "../other")


def test_even_an_updated_digest_cannot_replace_blind_guesses(pilot):
    source = Path(pilot["path"])
    data = read_json(source)
    data["packets"][0]["guesses"]["access"]["static"] = 0
    write_json(source, data)
    with pytest.raises(ValueError, match="blind predictions"):
        study.evaluate("pilot", "tiny", file_hash(source))


def test_posthoc_oracle_changes_diagnostics_only(pilot):
    frozen = read_json(Path(pilot["path"]))
    labels = study._reveal(frozen)

    def score(targets):
        return evaluate_task("access", frozen["packets"], targets, frozen["header"]["matches"])

    first = score(labels)
    changed = deepcopy(labels)
    for case in changed.values():
        if oracle := case["access"]["oracle"]:
            oracle["static"] = 1 - oracle["static"]
    second = score(changed)
    assert first.pop("access_diagnostics") != second.pop("access_diagnostics")
    assert first == second


def test_all_knife_masks_and_historical_drift():
    before = seal(decision())
    sample = study.cases.blind_knife(before)
    reference = study.cases.reveal_knife(before, followup(before))
    packets, labels = [], {}
    for mid in range(1, 11):
        key = f"{mid}-2-125"
        packets.append({**sample, "id": key, "match": mid})
        labels[key] = deepcopy(reference)
    labels["1-2-125"]["pressure"].update(observed=None, reason="missing")
    for task in study.KNIFE:
        result = evaluate_task(task, packets, labels, list(range(1, 11)))
        assert result["coverage"]["scored"] == 10 - int(task == "pressure")
        with pytest.raises(ValueError, match="count mismatch"):
            study._check_totals(task, result)
    with pytest.raises(ValueError, match="drift"):
        study._screen("wave", {"eligible": 2726})
