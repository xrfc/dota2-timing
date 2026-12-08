import hashlib
from dataclasses import replace

import pytest
from test_review_study_candidates import FakeLearner, population

from dota_items.contracts.review_q17 import PROTOCOL_SHA256, approved_protocol, fit_slots
from dota_items.contracts.review_study_versions import candidate_spec
from dota_items.data.review_q17_ledger import FitLedger
from dota_items.modeling.awareness.review_study_artifacts import _contracts
from dota_items.workflow.review_q17 import evaluate_steps, run_step
from dota_items.workflow.review_q17_inputs import PROTOCOL


class Spy(FakeLearner):
    backends = {}


@pytest.fixture
def ledger(tmp_path):
    return FitLedger(
        tmp_path / "ledger.json", tmp_path / "output", {"fixture": "Q17 synthetic only"}
    )


@pytest.mark.parametrize(
    "name,task,counts",
    [
        ("two_stage_tree", "income_neutral_30", (10, 2)),
        ("calibrated_sequence", "risk_death_30", (25, 5)),
    ],
)
def test_budget_and_keyed_comparison(ledger, name, task, counts):
    spec = candidate_spec(name, task)
    rows = population(income=name == "two_stage_tree")
    rows = [replace(r, target=None) if i % 31 == 0 else r for i, r in enumerate(rows)]
    baseline = {r.key: 0.5 for r in rows}
    spy = Spy()
    folds = [run_step(spec, rows, baseline, k, ledger, {}, lambda: spy) for k in range(5)]
    assert all(f["status"] == "completed" for f in folds)
    assert len(spy.calls) == counts[0]
    assert len(fit_slots(spec, None)) == counts[1]
    result = evaluate_steps(spec, rows, folds)
    assert result["support"]["samples"] == sum(r.target is not None for r in rows)
    assert result["paired"]["bootstrap_replicates"] == 5000
    assert result["candidate"] == name
    restored = FitLedger(ledger.path, ledger.output, {"fixture": "Q17 synthetic only"})
    for k in range(5):
        assert (
            run_step(spec, rows, baseline, k, restored, {}, lambda: pytest.fail("fit on resume"))[
                "status"
            ]
            == "completed"
        )
    bad = [*folds[:-1], folds[0]]
    with pytest.raises(ValueError, match="coverage"):
        evaluate_steps(spec, rows, bad)


def test_failure_receipt_and_denominators(ledger):
    spec = candidate_spec("two_stage_tree", "income_neutral_30")
    rows = population(income=True)
    failure = run_step(spec, rows, {}, 0, ledger, {}, lambda: Spy(fail_role="positive"))
    assert (
        failure["status"] == "failed"
        and len(failure["attempts"]) == 2
        and failure["trace"][-1]["error"]
    )
    result = evaluate_steps(spec, rows, [failure])
    assert not result["eligible"] and result["support"]["samples"] == len(rows)
    assert ledger.begin(spec, 0)["error"] == failure["error"]


def test_interruption_cannot_issue_another_fit_or_change_identity(ledger):
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    ledger.begin(spec, 0)
    ledger.reserve(spec, 0, "base", 196)
    with pytest.raises(ValueError):
        ledger.reserve(spec, 0, "base", 196)
    with pytest.raises(ValueError):
        ledger.reserve(spec, 0, "base", 999)
    assert ledger.begin(spec, 0)["error"] == "interrupted_step_no_retry"
    with pytest.raises(ValueError):
        ledger.reserve(spec, 0, "base", 197)
    with pytest.raises(ValueError):
        FitLedger(ledger.path, ledger.output, {"different": "source"})
    with pytest.raises(ValueError):
        FitLedger(
            ledger.path, ledger.output.with_name("new-run"), {"fixture": "Q17 synthetic only"}
        )
    receipt = ledger.output / "risk_death_30-0-interrupted.json"
    receipt.write_text("{}")
    with pytest.raises(ValueError, match="SHA"):
        ledger.begin(spec, 0)


def test_q17_accepts_only_exact_approved_candidates():
    contents = PROTOCOL.read_bytes()
    plan = approved_protocol(contents)
    assert hashlib.sha256(contents).hexdigest() == PROTOCOL_SHA256
    with pytest.raises(ValueError):
        approved_protocol(contents + b" ")
    for name, candidate in plan["candidates"].items():
        assert _contracts(plan, {"candidate": candidate, "task": name})
    with pytest.raises(ValueError):
        _contracts(plan, {"candidate": "sequence", "task": "income_creep_30"})


def test_final_bundle_checked_before_reuse(ledger):
    from threadpoolctl import threadpool_limits

    from dota_items.modeling.awareness.review_study_training import NumericalLearner

    spec = candidate_spec("two_stage_tree", "income_neutral_30")
    identity = {k: "a" * 64 for k in ("parser_sha256", "map_sha256", "mechanics_sha256")}
    identity.update(parent={"training_prepared_sha256": "a" * 64}, producer_sources={}, runtime={})
    with threadpool_limits(limits=1):
        step = run_step(spec, population(income=True), {}, None, ledger, identity, NumericalLearner)
    assert step["status"] == "completed" and step["artifact"]["model_family"] == "two_stage_tree"
    assert step["readback"]["max_absolute_difference"] == 0.0
    assert step["readback"]["cases"] == len(population(income=True))
    assert len(step["attempts"]) == 2 and ledger.begin(spec, None)["artifact"] == step["artifact"]
    (ledger.output / "income_neutral_30-model" / "model.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA"):
        ledger.begin(spec, None)


def test_partial_models_cannot_bind_evaluation():
    from dota_items.workflow.review_q17_freeze import evaluation_combination

    with pytest.raises(ValueError, match="three verified"):
        evaluation_combination({}, {}, None)


def test_three_bound_compositions_and_single_parent_identity():
    from types import SimpleNamespace

    from test_review_study_bindings import ARTIFACT, CONTRACT, REQUEST, approved_fixture, bind

    from dota_items.workflow.review_q17_freeze import evaluation_combination

    plan = approved_protocol(PROTOCOL.read_bytes())
    models = {}
    original = "f" * 64
    parent = SimpleNamespace(evaluation_state="sealed", evaluation_identity="a" * 64)
    dev = {
        "tasks": {},
        "protocol_sha256": PROTOCOL_SHA256,
        "all_final_models_ready": True,
        "creep_parent_artifact_sha256": original,
        "run_identity": "b" * 64,
        "parent_evaluation_identity": parent.evaluation_identity,
    }
    context = replace(ARTIFACT.source_context, patch="7.42a", build=6999)
    for index, (task, family) in enumerate(
        {"income_creep_30": "sequence", **plan["candidates"]}.items()
    ):
        model = replace(
            ARTIFACT,
            task=replace(CONTRACT, version=task),
            model_family=family,
            source_context=context,
            manifest_sha256=str(index) * 64,
        )
        request = replace(
            REQUEST, artifact=model, capability="research-prediction", target_context=context
        )
        protocol = replace(CONTRACT, sha256=PROTOCOL_SHA256)
        target_bytes = b"validated synthetic target fixture"
        target_digest = hashlib.sha256(target_bytes).hexdigest()
        registry, evidence = approved_fixture(
            request, protocol=protocol, target_evidence_sha256=target_digest
        )
        evidence[target_digest] = target_bytes
        models[task] = model, bind(registry, evidence, request, protocol)
        if index == 0:
            dev["creep_verified_adapter"] = {
                "original_sha256": original,
                "manifest_sha256": model.manifest_sha256,
            }
        else:
            dev["tasks"][task] = {
                "eligible": True,
                "final_status": "completed",
                "final_manifest_sha256": model.manifest_sha256,
            }
    assert len(evaluation_combination(dev, models, parent)["binding"]["models"]) == 3
    parent.evaluation_state = "failed"
    with pytest.raises(ValueError, match="sealed"):
        evaluation_combination(dev, models, parent)
    parent.evaluation_state = "sealed"
    dev["tasks"]["risk_death_30"]["eligible"] = False
    with pytest.raises(ValueError, match="qualified"):
        evaluation_combination(dev, models, parent)
