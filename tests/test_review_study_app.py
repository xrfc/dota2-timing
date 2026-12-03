"""Synthetic adapter checks; trusted loader boundaries are doubled, never trained."""

from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import pytest
from test_review_study_report import projection

from dota_items.contracts.review_study import ACTIONS, fold_for, partition_for
from dota_items.data import review_study_registry as registry_io
from dota_items.data.review_study_artifacts import reference, verified_reference
from dota_items.data.review_study_registry import (
    atomic,
    initialize,
    load,
    read_registry,
    save_registry,
    storage_bytes,
    study_lock,
)
from dota_items.workflow import review_study_app as app


def _json(path, value):
    atomic(path, value)
    return reference(path)


def _match(root, partition="development", start=100):
    registry = read_registry(root)
    mid = next(
        mid
        for mid in range(start, start + 1000)
        if partition_for(mid) == partition and str(mid) not in registry["matches"]
    )
    value = projection()
    value.update(match_id=mid, protocol_sha256=registry["protocol_sha256"])
    value["cases"][0]["key"]["match"] = mid
    value["cases"][0]["fold"] = fold_for(mid)
    folder = root / "prepared" / str(mid)
    prepared = _json(folder / "projection.json", value)
    parsed = _json(folder / "manifest.json", {"synthetic": True, "prepared": prepared})
    registry["matches"][str(mid)] = dict(
        partition=partition,
        status="prepared",
        ordinal=mid,
        prepared=prepared,
        parsed=parsed,
    )
    save_registry(root, registry)
    return mid


@pytest.fixture
def study(tmp_path, monkeypatch):
    root = tmp_path / "study"
    monkeypatch.setattr(registry_io, "AUTHORIZATION_ANCHOR", tmp_path / "authorization.json")
    initialize(root)
    _match(root)
    validated = []

    def validate_prepared(registered_root, registry, mid, item):
        assert registered_root == root
        assert read_registry(root) == registry
        with pytest.raises(ValueError, match="already being modified"):
            with study_lock(root):
                pass
        assert item["status"] == "prepared"
        validated.append(int(mid))
        verified_reference(item["parsed"], root)
        value = load(verified_reference(item["prepared"], root))
        return {"projection": value, "binding": dict(match_id=int(mid), **item)}

    def must_not_load(_root):
        raise AssertionError("Diagnostic reports must not load a model")

    monkeypatch.setattr(app.trusted_models, "validate_prepared_match", validate_prepared)
    monkeypatch.setattr(app.trusted_models, "load_frozen_bundle", must_not_load)
    monkeypatch.setattr(app.trusted_methods, "load_method_qualification", lambda _root: None)
    monkeypatch.setattr(app.trusted_methods, "revalidate_method_qualification", lambda token: None)

    def read_methods(registered_root, registry, mid, item, *, qualification):
        assert qualification is None
        return {
            "prepared": validate_prepared(registered_root, registry, mid, item),
            "pairs": (),
            "unknown": (),
            "audit": {"match_id": int(mid), "scope": "synthetic_method_boundary"},
        }

    monkeypatch.setattr(app.trusted_methods, "read_prepared_methods", read_methods)
    return root, validated


def _frozen(study, monkeypatch):
    root, _ = study
    registry = read_registry(root)
    training = [
        int(mid) for mid, item in registry["matches"].items() if item["partition"] == "development"
    ]
    names = ("income_creep_30", "income_neutral_30", "risk_death_30")
    models = {
        name: dict(task=name, freeze_id=f"synthetic-{name}", training_matches=training)
        for name in names
    }
    producer = {"synthetic": "pipeline-binding"}
    manifest = {
        "producer_binding": producer,
        "models": {
            name: {"artifact": _json(root / "modeling" / f"{name}.json", models[name])}
            for name in names
        },
    }
    frozen_reference = _json(root / "modeling" / "freeze.json", manifest)
    registry["modeling"] = {"active_freeze": frozen_reference}
    save_registry(root, registry)
    bundle = dict(
        models=models,
        manifest=manifest,
        reference=frozen_reference,
        evaluation=None,
        evaluation_reference=None,
        evaluation_state=registry["evaluation_state"],
    )

    def trusted_bundle(registered_root):
        assert registered_root == root
        # The real loader owns this lock too: a nested adapter lock must fail this test.
        with study_lock(root):
            verified_reference(frozen_reference, root)
        return deepcopy(bundle)

    calls = []

    def predict(state, examples):
        assert all(row.target is None for row in examples)
        if not examples:
            return []
        actions = {row.action for row in examples}
        assert len(actions) == 1
        action = next(iter(actions))
        if state["task"].startswith("risk_"):
            assert action is None
            value = 0.2
        else:
            assert action in ACTIONS
            value = 20.0 if action == "move_to_jungle" else 10.0
        calls.append((state["task"], action, deepcopy(examples)))
        return [
            dict(
                key=asdict(row.key),
                task=state["task"],
                freeze_id=state["freeze_id"],
                input_sha256="d" * 64,
                support=True,
                candidate=value,
                reasons=[],
            )
            for row in examples
        ]

    monkeypatch.setattr(app.trusted_models, "load_frozen_bundle", trusted_bundle)
    monkeypatch.setattr(app.trusted_models, "producer_binding", lambda: producer)
    monkeypatch.setattr(app.modeling, "predict", predict)
    return bundle, calls


def _finish(root, bundle, state):
    registry = read_registry(root)
    receipt = dict(
        schema=(
            "review-study-final-evaluation/1"
            if state == "completed"
            else "review-study-evaluation-failure/1"
        ),
        status=state,
        evaluation_consumed=True,
        tasks={name: {"eligible": False} for name in bundle["models"]},
    )
    ref = _json(root / "modeling" / "final.json", receipt)
    registry.update(
        evaluation_state=state,
        evaluation_receipt_sha256=ref["sha256"],
        evaluation_freeze_sha256=bundle["reference"]["sha256"],
    )
    registry["evaluation_receipt" if state == "completed" else "evaluation_failure_receipt"] = ref
    save_registry(root, registry)
    bundle["evaluation_state"] = state
    if state == "completed":
        bundle.update(evaluation=receipt, evaluation_reference=ref)
    return ref


def test_diagnostic_export_binds_prepared_sources_and_records_no_model(study):
    root, validated = study
    destination = root / "reports" / "diagnostic"
    receipt = app.export_study_report(root, destination)
    assert receipt["matches"] == receipt["cases"] == 1
    assert receipt["sample_matches"] == validated
    assert receipt["sample_partition"] == "development"
    assert receipt["validation_status"] == "no_frozen_model"
    assert receipt["training_sample_review"] is False
    assert receipt["product_advice_admitted"] is False
    assert receipt["conditional_plan_scope"] == "explicit_premises_not_current_feasibility"
    assert receipt["conditional_plan_coverage"] == {
        "total_cases": 1,
        "anchored_cases": 1,
        "insufficient_anchor_cases": 0,
        "plans_by_action": {"stay_lane": 1, "move_to_jungle": 1},
    }
    assert (
        "src/dota_items/data/review_study_plans.py" in receipt["conditional_plan_rule"]["producer"]
    )
    assert receipt["conditional_plan_rule"]["training_allowed"] is False
    assert receipt["method_evidence"] == [
        {"match_id": validated[0], "scope": "synthetic_method_boundary"}
    ]
    assert receipt["model_artifacts"] == {}
    saved = load(verified_reference(receipt["receipt"], root))
    assert saved == {key: value for key, value in receipt.items() if key != "receipt"}
    clip = load(destination / "review.json")["clips"][0]
    assert clip["model_readings"] == []
    assert clip["preferred_action"] is None
    assert clip["eligibility"]["capability"] == "unavailable"
    assert any("尚无可信冻结模型，仅展示条件诊断" in note for note in clip["limits"])
    assert storage_bytes(root)["derived_bytes"] < app.LIMITS["derived_bytes"]


def test_only_prepared_matches_are_opened_and_limit_is_applied(study):
    root, validated = study
    first = next(iter(read_registry(root)["matches"]))
    _match(root, start=1000)
    rejected = _match(root, start=2000)
    registry = read_registry(root)
    registry["matches"][str(rejected)].update(status="parse_failed", prepared={"invalid": True})
    save_registry(root, registry)
    result = app.export_study_report(root, root / "reports" / "limited", max_matches=1)
    assert result["sample_matches"] == validated == [int(first)]
    result = app.export_study_report(root, root / "reports" / "all-prepared")
    assert len(result["sample_matches"]) == 2
    assert rejected not in validated


@pytest.mark.parametrize("all_empty", [False, True])
def test_model_context_keeps_prepared_matches_with_no_opportunities(study, monkeypatch, all_empty):
    root, _ = study
    empty_mid = _match(root, start=1000)
    registry = read_registry(root)
    for mid, item in registry["matches"].items():
        if int(mid) == empty_mid or all_empty:
            value = load(item["prepared"]["path"])
            value["cases"] = []
            item["prepared"] = _json(Path(item["prepared"]["path"]), value)
    save_registry(root, registry)
    _frozen(study, monkeypatch)
    destination = root / "reports" / "empty-opportunities"
    receipt = app.export_study_report(root, destination)
    assert receipt["matches"] == 2
    assert receipt["cases"] == (0 if all_empty else 1)
    assert empty_mid in receipt["training_matches_in_report"]
    clips = load(destination / "review.json")["clips"]
    assert len(clips) == receipt["cases"]
    assert all(any("开发样本回看" in note for note in clip["limits"]) for clip in clips)


def test_prediction_calls_never_use_observed_action_or_labels(study, monkeypatch):
    root, _ = study
    bundle, calls = _frozen(study, monkeypatch)
    first_dir = root / "reports" / "first"
    receipt = app.export_study_report(root, first_dir)
    assert receipt["training_sample_review"] is True
    assert receipt["validation_status"] == "development_qualified_only"
    assert receipt["product_advice_admitted"] is False
    assert len(calls) == 5
    assert {(task, action) for task, action, _ in calls} == {
        *(
            (task, action)
            for task in ("income_creep_30", "income_neutral_30")
            for action in ACTIONS
        ),
        ("risk_death_30", None),
    }
    public = load(first_dir / "review.json")
    clip = public["clips"][0]
    assert clip["preferred_action"] is None
    assert clip["eligibility"]["capability"] == "research-prediction"
    assert clip["eligibility"]["receipt_sha256"] == bundle["reference"]["sha256"]
    assert any("开发样本回看，不能作为独立泛化验证" in note for note in clip["limits"])
    assert any("独立验证尚未完成" in note for note in clip["limits"])
    assert any("未完成独立验收" in note for note in clip["limits"])
    assert len(clip["model_readings"]) == 5
    for reading in clip["model_readings"]:
        assert (
            reading["artifact_sha256"]
            == bundle["manifest"]["models"][reading["task"]]["artifact"]["sha256"]
        )
    assert all(
        row["numerical_inputs_sha256"] != row["report_inputs_sha256"]
        for row in receipt["prediction_input_bindings"]
    )
    registry = read_registry(root)
    mid, item = next(iter(registry["matches"].items()))
    value = load(item["prepared"]["path"])
    expected = app.report.decision_for_case(
        value, value["cases"][0], protocol_sha256=registry["protocol_sha256"]
    )
    assert clip["input_sha256"] == expected.input_sha256
    case = value["cases"][0]
    case["action"] = case["observed"]["action"] = "move_to_jungle"
    case["observed"]["route_reason"] = "committed_departure"
    case["labels"]["behavior_route"] = 1
    case["labels"]["risk_death_30"] = case["observed"]["risk"]["30"]["target"] = 1
    case["observed"]["risk"]["30"]["death_seconds"] = [912]
    registry["matches"][mid]["prepared"] = _json(Path(item["prepared"]["path"]), value)
    save_registry(root, registry)
    second_dir = root / "reports" / "different-future"
    app.export_study_report(root, second_dir)
    assert load(second_dir / "review.json") == public
    assert calls[:5] == calls[5:]


@pytest.mark.parametrize("state", ["sealed", "started"])
def test_evaluation_not_opened_until_finalized(study, state):
    root, validated = study
    _match(root, "evaluation")
    registry = read_registry(root)
    registry["evaluation_state"] = state
    save_registry(root, registry)
    destination = root / "reports" / state
    with pytest.raises(ValueError, match="completed or failed"):
        app.export_study_report(root, destination, partition="evaluation")
    assert validated == []
    assert not destination.exists()


@pytest.mark.parametrize("state", ["completed", "failed"])
def test_final_evaluation_review_is_not_training_or_product_admission(study, monkeypatch, state):
    root, validated = study
    mid = _match(root, "evaluation")
    bundle, _ = _frozen(study, monkeypatch)
    final = _finish(root, bundle, state)
    receipt = app.export_study_report(root, root / "reports" / state, partition="evaluation")
    assert receipt["sample_matches"] == validated == [mid]
    assert receipt["sample_partition"] == "evaluation"
    assert receipt["validation_status"] == f"independent_{state}"
    assert receipt["evaluation_receipt"] == final
    assert receipt["training_sample_review"] is False
    assert receipt["product_advice_admitted"] is False
    assert all(
        value is (False if state == "completed" else None)
        for value in receipt["task_validation"].values()
    )
    clip = load(root / "reports" / state / "review.json")["clips"][0]
    assert not any("开发样本回看" in note for note in clip["limits"])
    assert any(
        ("独立验收未通过" if state == "completed" else "独立验证流程失败") in note
        for note in clip["limits"]
    )
    assert clip["preferred_action"] is None
    assert clip["eligibility"]["capability"] == "research-prediction"


@pytest.mark.parametrize("partition", ["development", "evaluation"])
def test_finalized_status_without_receipt_cannot_be_claimed(study, monkeypatch, partition):
    root, validated = study
    _match(root, "evaluation")
    bundle, _ = _frozen(study, monkeypatch)
    _finish(root, bundle, "failed")
    registry = read_registry(root)
    del registry["evaluation_failure_receipt"]
    save_registry(root, registry)
    with pytest.raises(ValueError, match="finalized receipt"):
        app.export_study_report(root, root / "reports" / "missing", partition=partition)
    assert validated == []


def test_completed_validation_reference_is_retained_for_training_sample_review(study, monkeypatch):
    root, _ = study
    bundle, _ = _frozen(study, monkeypatch)
    ref = _finish(root, bundle, "completed")
    receipt = app.export_study_report(root, root / "reports" / "development-after-evaluation")
    assert receipt["training_sample_review"] is True
    assert receipt["evaluation_receipt"] == ref
    assert receipt["validation_status"] == "independent_completed"
    clip = load(root / "reports" / "development-after-evaluation" / "review.json")["clips"][0]
    assert any("开发样本回看" in note for note in clip["limits"])
    assert any("独立验收未通过" in note for note in clip["limits"])


def test_failed_evaluation_must_refer_to_the_loaded_freeze(study, monkeypatch):
    root, _ = study
    _match(root, "evaluation")
    bundle, _ = _frozen(study, monkeypatch)
    _finish(root, bundle, "failed")
    registry = read_registry(root)
    registry["evaluation_freeze_sha256"] = "0" * 64
    save_registry(root, registry)
    with pytest.raises(ValueError, match="Evaluation freeze differs"):
        app.export_study_report(root, root / "reports" / "wrong-freeze", partition="evaluation")


def test_untrusted_frozen_model_is_never_downgraded_to_diagnostic(study, monkeypatch):
    root, _ = study
    _frozen(study, monkeypatch)

    def untrusted(_root):
        raise ValueError("Frozen producer changed")

    monkeypatch.setattr(app.trusted_models, "load_frozen_bundle", untrusted)
    destination = root / "reports" / "untrusted"
    with pytest.raises(ValueError, match="Frozen producer changed"):
        app.export_study_report(root, destination)
    assert not destination.exists()


def test_registry_change_between_locks_aborts_export(study, monkeypatch):
    root, _ = study
    bundle, _ = _frozen(study, monkeypatch)

    def changed(_root):
        registry = read_registry(root)
        registry["cursor"] = "changed"
        save_registry(root, registry)
        return bundle

    monkeypatch.setattr(app.trusted_models, "load_frozen_bundle", changed)
    with pytest.raises(ValueError, match="Study changed"):
        app.export_study_report(root, root / "reports" / "drift")


@pytest.mark.parametrize("changed", ["pipeline", "artifact", "prepared"])
def test_source_drift_during_inference_aborts_before_publication(study, monkeypatch, changed):
    root, _ = study
    bundle, _ = _frozen(study, monkeypatch)
    original = app.modeling.predict

    def drift(state, examples):
        result = original(state, examples)
        if changed == "pipeline":
            monkeypatch.setattr(app.trusted_models, "producer_binding", lambda: {"changed": True})
        else:
            ref = (
                bundle["manifest"]["models"][state["task"]]["artifact"]
                if changed == "artifact"
                else next(iter(read_registry(root)["matches"].values()))["prepared"]
            )
            Path(ref["path"]).write_bytes(b"changed bytes")
        return result

    monkeypatch.setattr(app.modeling, "predict", drift)
    destination = root / "reports" / "drift"
    with pytest.raises(ValueError, match="changed|SHA-256"):
        app.export_study_report(root, destination)
    assert not destination.exists()


@pytest.mark.parametrize("invalid", ["outside", "root", "downloads", "symlink"])
def test_destination_must_be_new_derived_storage_inside_study(study, tmp_path, invalid):
    root, _ = study
    if invalid == "symlink":
        (root / "reports").mkdir()
        (root / "reports" / "link").symlink_to(tmp_path, target_is_directory=True)
    destination = {
        "outside": tmp_path / "outside",
        "root": root / "reports",
        "downloads": root / "reports" / "downloads" / "report",
        "symlink": root / "reports" / "link" / "report",
    }[invalid]
    with pytest.raises(ValueError):
        app.export_study_report(root, destination)


def test_storage_budget_accounts_for_report_and_audit_before_creating_directory(study, monkeypatch):
    root, _ = study
    used = storage_bytes(root)["derived_bytes"]
    monkeypatch.setattr(app, "LIMITS", {"derived_bytes": used + app.ACCOUNTING_RESERVE + 1})
    destination = root / "reports" / "too-large"
    with pytest.raises(ValueError, match="storage budget"):
        app.export_study_report(root, destination)
    assert not destination.exists()


@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_max_matches_is_positive_integer(study, value):
    root, _ = study
    with pytest.raises(ValueError, match="positive integer"):
        app.export_study_report(root, root / "reports" / "invalid", max_matches=value)
