"""Run the approved Q17 development study at its single registered location."""

import hashlib
import pickle
from dataclasses import asdict

from threadpoolctl import threadpool_limits

from dota_items.contracts.artifact_versions import ContractIdentity, GameContext
from dota_items.contracts.review_q17 import PROTOCOL_SHA256, SCHEMA
from dota_items.contracts.review_study import task_spec
from dota_items.contracts.review_study_versions import (
    calibration_inner_fold,
    candidate_spec,
    protocol_digest,
)
from dota_items.data.review_q17_ledger import FitLedger
from dota_items.data.review_study_registry import AUTHORIZATION_ANCHOR, atomic, study_lock
from dota_items.data.source_io import read_source_bytes
from dota_items.modeling.awareness.review_study_artifacts import write_bundle
from dota_items.modeling.awareness.review_study_candidates import CandidateFitError, fit_candidate
from dota_items.modeling.awareness.review_study_evaluation import compare, support
from dota_items.modeling.awareness.review_study_inference import predict
from dota_items.modeling.awareness.review_study_training import NumericalLearner
from dota_items.workflow.review_q17_freeze import check_final_write
from dota_items.workflow.review_q17_inputs import OUTPUT, PROTOCOL, ROOT, development_inputs


class AccountedLearner:
    """Persist a charge before every numerical call, including failed fits."""

    def __init__(self, ledger, spec, fold, learner):
        self.ledger, self.spec, self.fold, self.learner = ledger, spec, fold, learner
        self.components = []

    def fit_component(self, rows, task, component, *, seed):
        self.ledger.reserve(self.spec, self.fold, component.role, seed)
        result = self.learner.fit_component(rows, task, component, seed=seed)
        self.components.append({"role": component.role, "seed": seed, "state": result.model})
        return result

    def fit_sigmoid(self, scores, targets, component, *, seed):
        self.ledger.reserve(self.spec, self.fold, component.role, seed)
        return self.learner.fit_sigmoid(scores, targets, component, seed=seed)

    def predict_backend(self, backend_id, design, output):
        return self.learner.predict_backend(backend_id, design, output)


def run_step(spec, rows, baseline, fold, ledger, identity, learner_factory=NumericalLearner):
    saved = ledger.begin(spec, fold)
    if saved is not None:
        return saved
    train = [r for r in rows if r.fold != fold]
    validation = [r for r in rows if r.fold == fold and r.target is not None]
    learner = AccountedLearner(ledger, spec, fold, learner_factory())
    trace = []
    result = {
        "status": "failed",
        "train_cases": len(train),
        "train_unknown": sum(r.target is None for r in train),
        "validation_known_keys": [asdict(r.key) for r in validation],
    }
    if spec.requires_raw_scores:
        result["inner_score_support"] = []
        for j in range(3):
            scoring = [r for r in train if calibration_inner_fold(r.key.match) == j]
            result["inner_score_support"].append(
                {
                    "inner_fold": j,
                    "matches": len({r.key.match for r in scoring}),
                    "known_matches": len({r.key.match for r in scoring if r.target is not None}),
                    "positive": sum(r.target == 1 for r in scoring),
                    "negative": sum(r.target == 0 for r in scoring),
                    "unknown": sum(r.target is None for r in scoring),
                }
            )
    try:
        if fold is not None and not validation:
            raise ValueError("Empty outer validation fold")
        fitted = fit_candidate(spec, train, learner=learner, outer_fold=fold)
        trace = fitted.trace
        # Persist backend bytes so fold model and column/preprocessing identities remain auditable.
        payloads = {
            name: pickle.dumps(obj, protocol=5) for name, obj in learner.learner.backends.items()
        }
        if payloads:
            result["backend_sha256"] = {}
            for name, contents in payloads.items():
                digest = hashlib.sha256(contents).hexdigest()
                with (ledger.output / f"{ledger.key(spec, fold)}-{digest}.bin").open("xb") as f:
                    f.write(contents)
                result["backend_sha256"][name] = digest
        if fold is None:
            context = GameContext(
                "7.42a",
                6999,
                "build-confirmed",
                identity["parent"]["training_prepared_sha256"],
                identity["parser_sha256"],
                identity["map_sha256"],
                identity["mechanics_sha256"],
            )
            artifact = write_bundle(
                ledger.output / (spec.task_name + "-model"),
                fitted.state,
                protocol=ContractIdentity(SCHEMA, PROTOCOL_SHA256),
                protocol_bytes=read_source_bytes(PROTOCOL),
                producer_code_sha256=protocol_digest(identity["producer_sources"]),
                producer_environment_sha256=protocol_digest(identity["runtime"]),
                source_context=context,
                backend_payloads=payloads,
            )
            result["readback"] = check_final_write(
                ledger.output / (spec.task_name + "-model"),
                artifact,
                fitted.state,
                learner,
                train,
                payloads,
            )
            result["artifact"] = asdict(artifact)
        else:
            values = predict(fitted.state, validation, backend_predict=learner.predict_backend)
            result["records"] = [
                {
                    "key": asdict(r.key),
                    "action": r.action,
                    "fold": r.fold,
                    "target": r.target,
                    "predictions": {"mean": baseline[r.key], spec.name: float(v)},
                }
                for r, v in zip(validation, values, strict=True)
            ]
        result.update(status="completed", state=fitted.state)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, CandidateFitError):
            trace = exc.trace
    return ledger.finish(
        spec, fold, {**result, "trace": list(trace), "components": learner.components}
    )


def evaluate_steps(spec, rows, folds):
    known = [r for r in rows if r.target is not None]
    coverage = support(
        [{"key": asdict(r.key), "target": r.target, "action": r.action} for r in known],
        task_spec(spec.task_name),
    )
    result = {
        "task": spec.task_name,
        "candidate": spec.name,
        "support": coverage,
        "total": len(rows),
        "unknown": len(rows) - len(known),
        "eligible": False,
    }
    errors = {str(f["outer_fold"]): f["error"] for f in folds if f["status"] != "completed"}
    if errors:
        return {**result, "fold_errors": errors, "reasons": ["required_fold_failed"]}
    records = [r for fold in folds for r in fold["records"]]
    expected = {(r.key.match, r.key.hero, r.key.t, r.fold, r.target, r.action) for r in known}
    actual = {
        (r["key"]["match"], r["key"]["hero"], r["key"]["t"], r["fold"], r["target"], r["action"])
        for r in records
    }
    if (
        actual != expected
        or len(records) != len(known)
        or [f["outer_fold"] for f in folds] != list(range(5))
    ):
        raise ValueError("Incomplete keyed five-fold coverage")
    # The frozen scorer uses family column names. Receipts identify the composite.
    column = "tree" if spec.name == "two_stage_tree" else "sequence"
    scored = [
        {
            **r,
            "predictions": {"mean": r["predictions"]["mean"], column: r["predictions"][spec.name]},
        }
        for r in records
    ]
    comparison = compare(scored, task_spec(spec.task_name), column)
    return {**result, **comparison, "candidate": spec.name}


def run_development(*, preflight_only=False):
    with study_lock(ROOT / "modeling"), study_lock(ROOT), threadpool_limits(limits=1):
        plan, identity, tasks, baselines = development_inputs()
        if preflight_only:
            return identity
        ledger = FitLedger(
            AUTHORIZATION_ANCHOR.with_name("review-q17-20261208-ledger.json"), OUTPUT, identity
        )
        results = {}
        for name, candidate in plan["candidates"].items():
            spec = candidate_spec(candidate, name)
            folds = [
                run_step(spec, tasks[name], baselines[name], k, ledger, identity) for k in range(5)
            ]
            result = evaluate_steps(spec, tasks[name], folds)
            if result["eligible"]:
                final = run_step(spec, tasks[name], baselines[name], None, ledger, identity)
                result["final_status"] = final["status"]
                if final["status"] == "completed":
                    result["final_manifest_sha256"] = final["artifact"]["manifest_sha256"]
            results[name] = result
        summary = {
            "schema": "review-q17-development-result/1",
            "run_identity": ledger.identity,
            "protocol_sha256": PROTOCOL_SHA256,
            "denominators": identity["denominators"],
            "tasks": results,
            "fit_attempts": {k: len(v["attempts"]) for k, v in ledger.data["steps"].items()},
            "all_final_models_ready": all(
                r.get("final_status") == "completed" for r in results.values()
            ),
            "creep_parent_artifact_sha256": identity["creep"],
            "parent_evaluation_state": identity["evaluation_state"],
            "parent_evaluation_identity": identity["evaluation_identity"],
        }
        atomic(OUTPUT / "development.json", summary, immutable=True)
        return summary
