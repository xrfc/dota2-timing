"""Synthetic orchestration verifies publication and isolation, never real replay fitting."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.contracts.b5_experiment import TASK_NAMES, experiment_spec
from dota_items.experiments.awareness import b5_experiment as flow
from dota_items.storage import file_hash

SPEC = Path(__file__).resolve().parents[1] / "configs/experiments/b5-farm-risk-v1.json"


def test_synthetic_end_to_end_is_reproducible_and_cannot_admit_a_model(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    a = flow.synthetic(SPEC, first)
    b = flow.synthetic(SPEC, second)
    assert a == b
    assert a["coverage"]["opportunities"] == 80
    assert a["coverage"]["tasks"]["risk_death_30"]["eligible"] == 80
    assert a["coverage"]["tasks"]["behavior_route"]["eligible"] < 80
    for path in first.rglob("*.json"):
        assert path.read_bytes() == (second / path.relative_to(first)).read_bytes()
    receipt = json.loads((first / "receipt.json").read_text())
    assert not receipt["real_training_executed"]
    assert not receipt["model_admitted"]
    assert not receipt["recommendation_available"]
    for name, sha in receipt["outputs_sha256"].items():
        assert file_hash(first / name) == sha
    assert len(list((first / "results").glob("*.json"))) == len(TASK_NAMES)
    with pytest.raises(ValueError, match="new directory"):
        flow.synthetic(SPEC, first)


def test_unregistered_protocol_rejected_before_fitting(tmp_path, monkeypatch):
    spec = deepcopy(experiment_spec())
    spec["tasks"][-1]["horizon"] = 99
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec))
    monkeypatch.setattr(flow, "cross_validate", lambda *a, **k: pytest.fail("fit opened"))
    with pytest.raises(ValueError, match="protocol differs"):
        flow.synthetic(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_failed_fit_never_publishes_partial_experiment(tmp_path, monkeypatch):
    count = 0

    def fit(*args, **kwargs):
        nonlocal count
        count += 1
        return {"engineering_run_complete": count == 1, "budget_stops": 0}

    monkeypatch.setattr(flow, "cross_validate", fit)
    with pytest.raises(ValueError, match="unavailable folds"):
        flow.synthetic(SPEC, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_producer_drift_is_checked_before_publication(tmp_path, monkeypatch):
    def changed(_self):
        raise ValueError("producer changed")

    monkeypatch.setattr(flow.EvidencePins, "verify", changed)
    monkeypatch.setattr(
        flow,
        "cross_validate",
        lambda *a, **k: {
            "engineering_run_complete": True,
            "budget_stops": 0,
        },
    )
    with pytest.raises(ValueError, match="producer changed"):
        flow.synthetic(SPEC, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_inspection_is_metadata_only_and_does_not_fit(tmp_path, monkeypatch):
    class Context:
        matches = {1: {}}
        source_rows = [object()]
        inventory = {}
        summary = {}

        def verify(self):
            pass

    sources = tmp_path / "sources.json"
    sources.write_text("{}")
    monkeypatch.setattr(flow, "inspect_sources", lambda *a, **k: Context())
    monkeypatch.setattr(flow, "read_match", lambda *a, **k: pytest.fail("body opened"))
    monkeypatch.setattr(flow, "cross_validate", lambda *a, **k: pytest.fail("fit opened"))
    report = flow.inspect(SPEC, sources, tmp_path / "out")
    assert report["replay_bodies_read"] == 0
    assert not report["real_training_ready"]


def test_cli_retains_optimizer_failure_diagnostics(tmp_path, monkeypatch, capsys):
    import runpy
    import sys

    from dota_items.modeling.awareness.b5_experiment import TrainingError

    diagnostics = {"status": "abnormal_stop", "iterations": 9, "message": "test failure"}

    def fail(*args, **kwargs):
        raise TrainingError("optimizer failed", diagnostics)

    monkeypatch.setattr(flow, "cross_validate", fail)
    monkeypatch.setattr(
        sys, "argv", ["b5_experiment.py", "synthetic", "--out", str(tmp_path / "out")]
    )
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(flow.ROOT / "scripts/b5_experiment.py"), run_name="__main__")
    assert stopped.value.code == 2
    assert json.dumps(diagnostics) in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
