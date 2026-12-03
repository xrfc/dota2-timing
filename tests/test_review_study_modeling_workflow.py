"""Synthetic-only workflow tests: provenance, authenticated loading and consumption."""

import hashlib
from pathlib import Path

import numpy as np
import pytest

from dota_items.contracts.review_study import (
    ACTIONS,
    LIMITS,
    PATCH,
    PRIMARY_TASKS,
    TASK_NAMES,
    fold_for,
    partition_for,
)
from dota_items.data import review_study_registry as registry_io
from dota_items.data.review_study_artifacts import reference
from dota_items.data.review_study_registry import (
    atomic,
    initialize,
    load,
    read_registry,
    save_registry,
)
from dota_items.modeling.awareness import review_study as modeling
from dota_items.modeling.awareness import review_study_models as numerical
from dota_items.storage import file_hash
from dota_items.workflow import review_study_modeling as workflow


class ControlledSignalBackend:
    """A deterministic synthetic test double, not a trained research model."""

    def predict(self, design):
        return design[:, 1].copy()

    def predict_proba(self, design):
        p = design[:, 2]
        return np.column_stack((1 - p, p))


def _json(path, value):
    atomic(path, value)
    return reference(path)


def _source_closure(repository, modules):
    return {
        "src/" + name.replace(".", "/") + ".py": file_hash(
            repository / "src" / (name.replace(".", "/") + ".py")
        )
        for name in modules
    }


def _prepare_matches(root, partition):
    registry = read_registry(root)
    if partition == "evaluation":
        assert registry["evaluation_state"] == "started"
        assert registry.get("evaluation_token")
    sources = workflow.source_closure(workflow.PRODUCERS)
    hero_ref = reference(workflow.REPOSITORY / "heroes.json")
    compat_ref = reference(workflow.REPOSITORY / "compat.json")
    for index, (mid, item) in enumerate(
        sorted(registry["matches"].items(), key=lambda pair: int(pair[0]))
    ):
        if item["partition"] != partition:
            continue
        destination = root / "prepared" / mid
        capture = _json(destination / "capture.json", {"match_id": int(mid), "game_build": 6999})
        frames = _json(destination / "frames.json", {"synthetic": True})
        cases = []
        for second in range(4):
            action = ACTIONS[second % 2]
            income = float(index % 7 + second * 10 + 1)
            labels = {
                name: (income if name.startswith("income") else float(second % 2))
                for name in TASK_NAMES
            }
            cases.append(
                {
                    "key": {"match": int(mid), "hero": "hero", "t": 900 + second},
                    "fold": fold_for(int(mid)),
                    "static": [900 + second, income, second % 2, 0.7, 40, None, 0],
                    "sequence": [[1, None, second + frame, 2, 10, frame, 10] for frame in range(3)],
                    "action": action,
                    "labels": labels,
                    "missing_reasons": {},
                }
            )
        coverage = {
            "frames": 1000,
            "roster": 10,
            "position_one": 2,
            "opportunities": len(cases),
            "tasks": {name: {"known": len(cases), "unknown": 0} for name in TASK_NAMES},
        }
        projection = {
            "schema": "review-study-cases/1",
            "patch": PATCH,
            "build": 6999,
            "source_sha256": capture["sha256"],
            "protocol_sha256": registry["protocol_sha256"],
            "match_id": int(mid),
            "cases": cases,
            "coverage": coverage,
            "training_allowed": False,
        }
        prepared = _json(destination / "projection.json", projection)
        snapshots = {}
        for name in sources:
            target = destination / "producer" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((workflow.REPOSITORY / name).read_bytes())
            snapshots[name] = reference(target)
        manifest = {
            "schema": "review-study-preparation/1",
            "match_id": int(mid),
            "patch": PATCH,
            "build": 6999,
            "partition": partition,
            "protocol_sha256": registry["protocol_sha256"],
            "metadata": item["metadata"],
            "demo": item["demo"],
            "patch_snapshot": registry["snapshot"],
            "hero_identity_source": hero_ref,
            "compat_manifest": compat_ref,
            "compat_manifest_sha256": compat_ref["sha256"],
            "identity_check": {
                "scope": "hero_identity_only",
                "mechanics_admitted": False,
                "players": [
                    {
                        "player_slot": slot,
                        "hero_id": index + 1,
                        "npc_name": f"synthetic_hero_{index}",
                    }
                    for index, slot in enumerate((*range(5), *range(128, 133)))
                ],
            },
            "producer": sources,
            "capture_producer": workflow.source_closure(workflow.CAPTURE_PRODUCERS),
            "capture_origin": None,
            "source_snapshots": snapshots,
            "capture": capture,
            "frames": frames,
            "prepared": prepared,
            "coverage": coverage,
            "admission": "registered_742a_research_only",
            "raw_capture_training_allowed": False,
        }
        item.update(
            status="prepared",
            parsed=_json(destination / "manifest.json", manifest),
            capture=capture,
            prepared=prepared,
        )
    save_registry(root, registry)


@pytest.fixture
def study(tmp_path, monkeypatch):
    root, repository = tmp_path / "study", tmp_path / "repository"
    monkeypatch.setattr(registry_io, "AUTHORIZATION_ANCHOR", tmp_path / "authorization.json")
    monkeypatch.setattr(workflow, "REPOSITORY", repository)
    monkeypatch.setattr(
        workflow,
        "PRODUCERS",
        (
            "dota_items.workflow.review_study_processing",
            "dota_items.sources.review_study_capture",
        ),
    )
    monkeypatch.setattr(workflow, "CAPTURE_PRODUCERS", ("dota_items.sources.review_study_capture",))
    modules = (
        *workflow.PRODUCERS,
        "dota_items.workflow.review_study_modeling",
        "dota_items.workflow.review_study_report",
        "dota_items.data.review_study_conclusions",
    )
    monkeypatch.setattr(workflow, "PIPELINE_MODULES", modules)
    for module in modules:
        path = repository / "src" / (module.replace(".", "/") + ".py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('"""Synthetic producer fixture."""\n')
    assets = repository / workflow.ASSET_DIRECTORY
    assets.mkdir(parents=True)
    (assets / "index.html").write_text("synthetic template")
    (repository / "scripts/review_study.py").write_text("# synthetic CLI fixture\n")
    _json(repository / workflow.METHOD_QUALIFICATION_ASSET, {"synthetic": "method qualification"})
    _json(repository / "heroes.json", {"synthetic": True})
    _json(repository / "compat.json", {"synthetic": True})
    monkeypatch.setattr(
        workflow, "source_closure", lambda names: _source_closure(repository, names)
    )
    registry = initialize(root)
    registry["snapshot"] = _json(root / "snapshot.json", {"synthetic": True, "patch": PATCH})
    counts = {"development": 0, "evaluation": 0}
    mid = 100
    while any(counts[name] < LIMITS[f"{name}_matches"] for name in counts):
        partition = partition_for(mid)
        if counts[partition] < LIMITS[f"{partition}_matches"]:
            meta = _json(root / "metadata" / f"{mid}.json", {"match_id": mid, "synthetic": True})
            demo = root / "downloads" / f"{mid}.dem.bz2"
            demo.parent.mkdir(parents=True, exist_ok=True)
            demo.write_bytes(b"synthetic compressed-replay placeholder; never parsed")
            registry["matches"][str(mid)] = {
                "partition": partition,
                "status": "downloaded",
                "ordinal": mid,
                "metadata": meta,
                "demo": reference(demo),
            }
            counts[partition] += 1
        mid += 1
    save_registry(root, registry)
    _prepare_matches(root, "development")
    original = numerical.fit_model

    def synthetic_fit(train, task, family, *, seed, max_iter):
        if family == "mean":
            return original(train, task, family, seed=seed, max_iter=max_iter)
        assert max_iter == (100 if family == "tree" else 1000)
        return {
            "task": task.name,
            "family": family,
            "kind": "tree",
            "backend": ControlledSignalBackend(),
            "input_columns": list(range(29 if task.condition_on_action else 28)),
            "diagnostics": {"status": "synthetic_test_double", "eligible": family == "tree"},
        }

    monkeypatch.setattr(modeling, "fit_model", synthetic_fit)
    return root


@pytest.fixture
def trained(study):
    receipt = workflow.train_development(study)
    assert receipt["status"] == "frozen"
    assert receipt["matches"] == 140
    return study, receipt


def test_full_development_gate_and_source_hashes_are_checked_before_any_fit(study, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Fit ran before validating all prepared development data")

    monkeypatch.setattr(modeling, "cross_validate", forbidden)
    registry = read_registry(study)
    mid = next(
        mid for mid, item in registry["matches"].items() if item["partition"] == "development"
    )
    item = registry["matches"][mid]
    item["status"] = "downloaded"
    save_registry(study, registry)
    with pytest.raises(ValueError, match="exactly 140 prepared"):
        workflow.train_development(study)
    item["status"] = "prepared"
    save_registry(study, registry)
    Path(item["prepared"]["path"]).write_text("tampered")
    with pytest.raises(ValueError, match="SHA-256"):
        workflow.train_development(study)


def test_freeze_preserves_all_tasks_and_uses_only_three_primary_candidates(trained):
    root, receipt = trained
    assert set(receipt["tasks"]) == set(TASK_NAMES)
    assert {name for name, task in receipt["tasks"].items() if task["frozen"]} == set(PRIMARY_TASKS)
    manifest = load(receipt["freeze"]["path"])
    assert len(manifest["training_prepared"]) == 140
    assert manifest["producer_binding"]["template_assets"]
    assert manifest["source_snapshots"]
    method_asset = workflow.METHOD_QUALIFICATION_ASSET
    assert manifest["producer_binding"]["template_assets"][method_asset] == file_hash(
        Path(manifest["source_snapshots"][method_asset]["path"])
    )
    assert set(workflow.load_frozen_models(root)) == set(PRIMARY_TASKS)
    assert read_registry(root)["evaluation_state"] == "sealed"


def test_joblib_bytes_must_match_before_deserialization(trained, monkeypatch):
    root, receipt = trained
    manifest = load(receipt["freeze"]["path"])
    artifact = Path(manifest["models"][PRIMARY_TASKS[0]]["artifact"]["path"])
    artifact.write_bytes(artifact.read_bytes() + b"tampered")

    def forbidden(*args, **kwargs):
        raise AssertionError("Unauthenticated pickle reached joblib.load")

    monkeypatch.setattr(workflow.joblib, "load", forbidden)
    with pytest.raises(ValueError, match="SHA-256"):
        workflow.load_frozen_models(root)


def test_template_change_blocks_begin_without_consuming_holdout(trained):
    root, _ = trained
    asset = workflow.REPOSITORY / workflow.ASSET_DIRECTORY / "index.html"
    asset.write_text("changed after model freeze")
    with pytest.raises(ValueError, match="templates or environment changed"):
        workflow.begin_final_evaluation(root)
    assert read_registry(root)["evaluation_state"] == "sealed"


def test_producer_change_and_preprocessed_holdout_block_before_consumption(trained):
    root, _ = trained
    registry = read_registry(root)
    mid = next(
        mid for mid, item in registry["matches"].items() if item["partition"] == "evaluation"
    )
    registry["matches"][mid]["prepared"] = {"path": "must-not-open", "sha256": "a" * 64}
    save_registry(root, registry)
    with pytest.raises(ValueError, match="processed before"):
        workflow.begin_final_evaluation(root)
    assert read_registry(root)["evaluation_state"] == "sealed"


def test_begin_does_not_open_evaluation_cases_and_token_precedes_preparation(trained, monkeypatch):
    root, _ = trained
    original = workflow._prepared_match

    def guarded(root, registry, mid, item, expected):
        assert item["partition"] == "development"
        return original(root, registry, mid, item, expected)

    monkeypatch.setattr(workflow, "_prepared_match", guarded)
    token = workflow.begin_final_evaluation(root)
    assert token["outcome_records_opened"] is False
    assert len(token["evaluation_sources"]) == 60
    registry = read_registry(root)
    assert registry["evaluation_state"] == "started"
    assert registry["evaluation_scoring_state"] == "not_started"
    assert load(registry["evaluation_token"]["path"]) == token
    with pytest.raises(ValueError, match="consumed"):
        workflow.begin_final_evaluation(root)
    _prepare_matches(root, "evaluation")
    registry = read_registry(root)
    mid = next(
        mid for mid, item in registry["matches"].items() if item["partition"] == "evaluation"
    )
    with pytest.raises(ValueError, match="unavailable before finalization"):
        workflow.validate_prepared_match(root, registry, mid, registry["matches"][mid])


@pytest.mark.parametrize("missing_task", PRIMARY_TASKS)
def test_partial_freeze_stays_diagnostic_without_reading_or_consuming_holdout(
    study, monkeypatch, missing_task
):
    original = modeling.fit_model

    def partial_fit(train, task, family, **kwargs):
        state = original(train, task, family, **kwargs)
        if task.name == missing_task and family != "mean":
            state["diagnostics"]["eligible"] = False
        return state

    monkeypatch.setattr(modeling, "fit_model", partial_fit)
    receipt = workflow.train_development(study)
    assert receipt["status"] == "frozen"
    assert receipt["tasks"][missing_task]["frozen"] is False
    bundle = workflow.load_frozen_bundle(study)
    assert set(bundle["models"]) == set(PRIMARY_TASKS) - {missing_task}
    assert bundle["evaluation"] is None

    def forbidden(*args, **kwargs):
        raise AssertionError("Partial freeze must not read or consume sealed evaluation sources")

    monkeypatch.setattr(workflow, "_sealed_evaluation", forbidden)
    monkeypatch.setattr(workflow, "begin_evaluation", forbidden)
    before = read_registry(study)
    with pytest.raises(ValueError, match="all three development-qualified primary tasks"):
        workflow.begin_final_evaluation(study)
    assert read_registry(study) == before
    assert before["evaluation_state"] == "sealed"
    assert "evaluation_token" not in before
    assert "evaluation_scoring_state" not in before


def test_finish_scores_only_frozen_models_and_cannot_be_repeated(trained):
    root, _ = trained
    token = workflow.begin_final_evaluation(root)
    _prepare_matches(root, "evaluation")
    receipt = workflow.finish_final_evaluation(root, token)
    assert receipt["matches"] == 60
    assert receipt["cases"] == 240
    assert set(receipt["admitted_tasks"]) == set(PRIMARY_TASKS)
    assert not receipt["causal_effect_verified"] and not receipt["action_recommendation_verified"]
    registry = read_registry(root)
    assert registry["evaluation_state"] == "completed"
    bundle = workflow.load_frozen_bundle(root)
    assert bundle["evaluation"] == receipt
    assert bundle["evaluation_reference"] == registry["evaluation_receipt"]
    with pytest.raises(ValueError, match="started token"):
        workflow.finish_final_evaluation(root, token)
    with pytest.raises(ValueError, match="closed after"):
        workflow.train_development(root)


def test_scoring_error_consumes_evaluation_permanently(trained, monkeypatch):
    root, _ = trained
    token = workflow.begin_final_evaluation(root)
    _prepare_matches(root, "evaluation")

    def fail(*args, **kwargs):
        raise ValueError("Synthetic scoring failure")

    monkeypatch.setattr(modeling, "evaluate_frozen", fail)
    with pytest.raises(ValueError, match="Synthetic scoring failure"):
        workflow.finish_final_evaluation(root, token)
    assert read_registry(root)["evaluation_state"] == "failed"
    with pytest.raises(ValueError, match="consumed"):
        workflow.begin_final_evaluation(root)


def test_incomplete_preparation_or_crash_marker_cannot_reopen_scoring(trained):
    root, _ = trained
    token = workflow.begin_final_evaluation(root)
    registry = read_registry(root)
    registry["evaluation_scoring_state"] = "started"
    save_registry(root, registry)
    with pytest.raises(ValueError, match="already started"):
        workflow.finish_final_evaluation(root, token)
    assert read_registry(root)["evaluation_state"] == "failed"


def test_changed_evaluation_source_fails_and_is_not_replaced(trained):
    root, _ = trained
    token = workflow.begin_final_evaluation(root)
    _prepare_matches(root, "evaluation")
    registry = read_registry(root)
    mid = next(
        mid for mid, item in registry["matches"].items() if item["partition"] == "evaluation"
    )
    registry["matches"][mid]["demo"] = registry["matches"][mid]["metadata"]
    save_registry(root, registry)
    with pytest.raises(ValueError, match="source changed"):
        workflow.finish_final_evaluation(root, token)
    assert read_registry(root)["evaluation_state"] == "failed"


def test_no_development_qualified_candidate_does_not_spend_holdout(study, monkeypatch):
    original = modeling.cross_validate

    def no_candidate(*args, **kwargs):
        result = original(*args, **kwargs)
        for comparison in result["comparisons"].values():
            comparison["eligible"] = False
            comparison["reasons"].append("synthetic_no_candidate_case")
        return result

    monkeypatch.setattr(modeling, "cross_validate", no_candidate)
    receipt = workflow.train_development(study)
    assert receipt["status"] == "no_qualified_candidate"
    assert receipt["freeze"] is None
    with pytest.raises(ValueError, match="No frozen"):
        workflow.begin_final_evaluation(study)
    assert read_registry(study)["evaluation_state"] == "sealed"


def test_failed_quality_gate_is_a_completed_evaluation_not_a_retry(trained, monkeypatch):
    root, _ = trained
    token = workflow.begin_final_evaluation(root)
    _prepare_matches(root, "evaluation")
    original = modeling.evaluate_frozen

    def not_better(*args, **kwargs):
        result = original(*args, **kwargs)
        result.update(eligible=False, reasons=["synthetic_quality_failure"])
        result["comparison"].update(eligible=False, reasons=["synthetic_quality_failure"])
        return result

    monkeypatch.setattr(modeling, "evaluate_frozen", not_better)
    receipt = workflow.finish_final_evaluation(root, token)
    assert receipt["admitted_tasks"] == []
    assert read_registry(root)["evaluation_state"] == "completed"
    assert workflow.load_frozen_bundle(root)["evaluation"]["admitted_tasks"] == []
    with pytest.raises(ValueError, match="consumed"):
        workflow.begin_final_evaluation(root)


def test_modeling_bytes_are_checked_again_in_memory_before_joblib(study, monkeypatch):
    path = study / "example.bin"
    path.write_bytes(b"original")
    ref = reference(path)
    original = workflow.read_source_bytes

    def changed_after_hash(value):
        if value == path:
            return b"different"
        return original(value)

    monkeypatch.setattr(workflow, "read_source_bytes", changed_after_hash)
    with pytest.raises(ValueError, match="between verification and reading"):
        workflow._bytes(ref, study)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"]


def test_reprojection_preserves_historical_producer_identity_and_rejects_changed_capture(study):
    registry = read_registry(study)
    mid = next(
        mid for mid, item in registry["matches"].items() if item["partition"] == "development"
    )
    item = registry["matches"][mid]
    original = load(item["parsed"]["path"])
    historical = load(item["parsed"]["path"])
    projection_source = "src/dota_items/workflow/review_study_processing.py"
    old_code = study / "historical-projection.py"
    old_code.write_text("# preserved old projection producer\n")
    historical["producer"][projection_source] = file_hash(old_code)
    historical["source_snapshots"][projection_source] = reference(old_code)
    origin = _json(study / "historical-manifest.json", historical)
    original["capture_origin"] = origin
    item["parsed"] = _json(study / "reprojected-manifest.json", original)
    save_registry(study, registry)
    rows, _ = workflow._prepared_match(
        study,
        registry,
        mid,
        item,
        workflow.source_closure(workflow.PRODUCERS),
    )
    assert len(rows) == 4
    capture_source = "src/dota_items/sources/review_study_capture.py"
    historical["producer"][capture_source] = "0" * 64
    original["capture_origin"] = _json(study / "changed-capture-origin.json", historical)
    item["parsed"] = _json(study / "bad-reprojection.json", original)
    save_registry(study, registry)
    with pytest.raises(ValueError, match="Original capture producer"):
        workflow._prepared_match(
            study,
            registry,
            mid,
            item,
            workflow.source_closure(workflow.PRODUCERS),
        )


def test_public_prepared_reader_allows_pilot_without_full_training_quota(study):
    registry = read_registry(study)
    matches = [
        (mid, item)
        for mid, item in registry["matches"].items()
        if item["partition"] == "development"
    ]
    mid, item = matches[0]
    for _, other in matches[1:]:
        other["status"] = "downloaded"
    save_registry(study, registry)
    result = workflow.validate_prepared_match(study, registry, mid, item)
    assert result["projection"]["match_id"] == int(mid)
    assert len(result["projection"]["cases"]) == 4
    assert result["binding"]["prepared"] == item["prepared"]
    registry["matches"][mid]["prepared"] = {"path": "untrusted", "sha256": "a" * 64}
    with pytest.raises(ValueError, match="current registered"):
        workflow.validate_prepared_match(study, registry, mid, item)
