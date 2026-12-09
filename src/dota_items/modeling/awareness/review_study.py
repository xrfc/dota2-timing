"""7.42a development selection, frozen fitting and evaluation; no file access.

The workflow owns durable one-use holdout authorization and artifact byte checks.
This layer enforces registered budgets, task separation, case identity, match
partitioning and development/evaluation disjointness. No API provides causal
action recommendations.
"""

import hashlib
import json
from dataclasses import asdict

from threadpoolctl import threadpool_limits

from dota_items.contracts.review_study import (
    ACTIONS,
    PRIMARY_TASKS,
    SEED,
    Example,
    Task,
    experiment_spec,
    partition_for,
    task_spec,
    validate_example,
)
from dota_items.modeling.awareness import review_study_evaluation as evaluation
from dota_items.modeling.awareness.review_study_models import (
    FAMILIES,
    TrainingError,
    fit_model,
    predict_model,
    state_digest,
)


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def _key(example):
    return asdict(example.key)


def _identity(example):
    return example.key.match, example.key.hero, example.key.t


def _record_identity(row):
    return tuple(row["key"][name] for name in ("match", "hero", "t"))


def _protocol_digest():
    return _digest(experiment_spec())


def _validate_task(task):
    if type(task) is not Task or task != task_spec(task.name):
        raise ValueError("Task differs from the registered study")


def _validated(examples, task, *, partition=None, inputs_only=False):
    _validate_task(task)
    rows, seen = [], set()
    for example in examples:
        if type(example) is not Example:
            raise ValueError("Expected a review Example")
        if inputs_only:
            # Do not even read the target. Unconditional tasks do not read action.
            action = example.action if task.condition_on_action else None
            row = Example(example.key, example.fold, example.static, example.sequence, None, action)
        else:
            row = example
        validate_example(row, task)
        identity = _identity(row)
        if identity in seen:
            raise ValueError("Duplicate study identity")
        seen.add(identity)
        if partition is not None and partition_for(row.key.match) != partition:
            raise ValueError(f"Match is outside the {partition} partition")
        rows.append(row)
    return sorted(rows, key=_identity)


def _examples_digest(examples, task):
    values = []
    for row in examples:
        value = {
            "key": _key(row),
            "fold": row.fold,
            "static": row.static,
            "sequence": row.sequence,
            "target": row.target,
        }
        if task.condition_on_action:
            value["action"] = row.action
        values.append(value)
    return _digest(values)


def _input_digest(example, task):
    value = {
        "key": _key(example),
        "fold": example.fold,
        "static": example.static,
        "sequence": example.sequence,
    }
    if task.condition_on_action:
        value["action"] = example.action
    return _digest(value)


def _budgets(seed, tree_max_iter, sequence_max_iter, bootstrap_replicates, synthetic):
    if type(synthetic) is not bool:
        raise ValueError("Synthetic mode must be explicit boolean")
    values = (seed, tree_max_iter, sequence_max_iter, bootstrap_replicates)
    if any(type(value) is not int for value in values) or seed < 0 or min(values[1:]) < 1:
        raise ValueError("Invalid seed or optimization/evaluation budget")
    if not synthetic and values != (SEED, 100, 1000, evaluation.BOOTSTRAPS):
        raise ValueError("Real study mode requires the fixed registered budgets and seed")


def cross_validate(
    examples,
    task,
    *,
    seed=SEED,
    tree_max_iter=100,
    sequence_max_iter=1000,
    bootstrap_replicates=evaluation.BOOTSTRAPS,
    synthetic=False,
):
    """Compare all families on matching folds; low-budget synthetic runs never qualify."""
    _budgets(seed, tree_max_iter, sequence_max_iter, bootstrap_replicates, synthetic)
    rows = _validated(examples, task, partition=None if synthetic else "development")
    eligible = [row for row in rows if row.target is not None]
    records, folds = [], []
    family_fit_ok = dict.fromkeys(FAMILIES, True)
    with threadpool_limits(limits=1):
        for fold in range(5):
            train = [row for row in eligible if row.fold != fold]
            test = [row for row in eligible if row.fold == fold]
            entry = {
                "fold": fold,
                "train_keys": [_key(row) for row in train],
                "validation_keys": [_key(row) for row in test],
                "training_samples": len(train),
                "validation_samples": len(test),
                "training_sha256": _examples_digest(train, task),
                "models": {},
            }
            folds.append(entry)
            if not test:
                entry["status"] = "empty_validation"
                for family in FAMILIES:
                    family_fit_ok[family] = False
                continue
            reason = "no_training_samples" if not train else None
            if train and task.condition_on_action:
                actions = {row.action for row in train}
                if any(row.action not in actions for row in test):
                    reason = "unseen_conditioning_action"
            output = []
            for example in test:
                record = {
                    "key": _key(example),
                    "fold": fold,
                    "target": float(example.target),
                    "predictions": dict.fromkeys(FAMILIES),
                }
                if task.condition_on_action:
                    record["action"] = example.action
                output.append(record)
            records.extend(output)
            if reason:
                entry.update(status="unavailable", reason=reason)
                for family in FAMILIES:
                    family_fit_ok[family] = False
                continue
            entry["status"] = "evaluated"
            for family in FAMILIES:
                budget = sequence_max_iter if family == "sequence" else tree_max_iter
                try:
                    state = fit_model(train, task, family, seed=seed + fold, max_iter=budget)
                    predictions = predict_model(state, test, task)
                except TrainingError as error:
                    entry["models"][family] = dict(error.diagnostics)
                    family_fit_ok[family] = False
                    continue
                diagnostic = {**state["diagnostics"], "state_sha256": state_digest(state)}
                if state["kind"] == "sequence":
                    diagnostic["scaling"] = {
                        name: {field: array.tolist() for field, array in state[name].items()}
                        for name in ("static_scale", "sequence_scale")
                    }
                entry["models"][family] = diagnostic
                family_fit_ok[family] &= bool(state["diagnostics"]["eligible"])
                for record, value in zip(output, predictions, strict=True):
                    record["predictions"][family] = float(value)
    records.sort(key=_record_identity)
    all_folds = all(row["status"] == "evaluated" for row in folds)
    comparisons, model_metrics = {}, {}
    for family in FAMILIES:
        available = [row for row in records if row["predictions"][family] is not None]
        model_metrics[family] = evaluation.metrics(available, task, family)
        if family == "mean":
            continue
        paired = [row for row in available if row["predictions"]["mean"] is not None]
        comparisons[family] = evaluation.compare(
            paired,
            task,
            family,
            fit_eligible=family_fit_ok[family],
            complete=all_folds and len(paired) == len(eligible),
            seed=seed,
            bootstrap_replicates=bootstrap_replicates,
            synthetic=synthetic,
        )
    complete = (
        bool(eligible)
        and all_folds
        and all(all(value is not None for value in row["predictions"].values()) for row in records)
    )
    return {
        "schema": "review-study-development/1",
        "task": task.name,
        "protocol_sha256": _protocol_digest(),
        "development_sha256": _examples_digest(rows, task),
        "synthetic_only": synthetic,
        "seed": seed,
        "budgets": {
            "tree": tree_max_iter,
            "sequence": sequence_max_iter,
            "bootstrap": bootstrap_replicates,
        },
        "counts": {
            "all": len(rows),
            "eligible": len(eligible),
            "missing_target": len(rows) - len(eligible),
        },
        "folds": folds,
        "predictions": records,
        "models": model_metrics,
        "comparisons": comparisons,
        "family_fit_eligible": family_fit_ok,
        "complete_five_folds": all_folds,
        "engineering_run_complete": complete,
        "status": (
            "incomplete"
            if not complete
            else "completed_with_ineligible_fits"
            if not all(family_fit_ok.values())
            else "completed"
        ),
        "model_admitted": False,
    }


def select_candidate(development_result):
    """Select one development-qualified family; diagnostics cannot become winners."""
    result = development_result
    if result.get("schema") != "review-study-development/1":
        raise ValueError("Not a registered development result")
    task = task_spec(result["task"])
    if result["protocol_sha256"] != _protocol_digest():
        raise ValueError("Development protocol differs from the current registered protocol")
    reasons, selected = [], None
    if result["synthetic_only"]:
        reasons.append("synthetic_only")
    if task.name not in PRIMARY_TASKS:
        reasons.append("diagnostic_task_only")
    if not result["complete_five_folds"]:
        reasons.append("incomplete_five_folds")
    candidates = [
        family for family in ("tree", "sequence") if result["comparisons"][family]["eligible"]
    ]
    if not reasons and candidates:
        selected = min(
            candidates,
            key=lambda family: (
                result["comparisons"][family]["candidate_metrics"]["primary"],
                family != "tree",
            ),
        )
    elif not candidates:
        reasons.append("no_development_qualified_candidate")
    selection = {
        "schema": "review-study-selection/1",
        "task": task.name,
        "protocol_sha256": result["protocol_sha256"],
        "development_sha256": result["development_sha256"],
        "development_result_sha256": _digest(result),
        "selected_family": selected,
        "eligible": selected is not None,
        "reasons": reasons,
        "synthetic_only": result["synthetic_only"],
        "candidate_reasons": {
            family: result["comparisons"][family]["reasons"] for family in ("tree", "sequence")
        },
        "development_gate": result["comparisons"][selected] if selected else None,
    }
    return {**selection, "selection_sha256": _digest(selection)}


def fit_frozen(examples, task, selection):
    """Refit the selected family and baseline on development data, or refuse freezing."""
    rows = _validated(examples, task, partition="development")
    expected = {key: value for key, value in selection.items() if key != "selection_sha256"}
    if selection.get("selection_sha256") != _digest(expected):
        raise ValueError("Selection fingerprint mismatch")
    if (
        selection.get("schema") != "review-study-selection/1"
        or selection["task"] != task.name
        or task.name not in PRIMARY_TASKS
        or selection["synthetic_only"]
        or not selection["eligible"]
        or selection["selected_family"] not in ("tree", "sequence")
        or not selection["development_gate"]["eligible"]
    ):
        raise ValueError("No qualified primary candidate to freeze")
    if selection["protocol_sha256"] != _protocol_digest():
        raise ValueError("Selection protocol mismatch")
    if selection["development_sha256"] != _examples_digest(rows, task):
        raise ValueError("Development cases changed after candidate selection")
    eligible = [row for row in rows if row.target is not None]
    coverage_records = [
        {
            "key": _key(row),
            "target": row.target,
            **({"action": row.action} if task.condition_on_action else {}),
        }
        for row in eligible
    ]
    if not evaluation.support(coverage_records, task)["eligible"]:
        raise ValueError("Development support is insufficient for freezing")
    family = selection["selected_family"]
    with threadpool_limits(limits=1):
        baseline = fit_model(eligible, task, "mean", seed=SEED, max_iter=100)
        candidate = fit_model(
            eligible,
            task,
            family,
            seed=SEED,
            max_iter=1000 if family == "sequence" else 100,
        )
        predict_model(baseline, eligible, task)
        predict_model(candidate, eligible, task)
    if not candidate["diagnostics"]["eligible"]:
        raise TrainingError("Final development fit cannot be frozen", candidate["diagnostics"])
    identity = {
        "schema": "review-study-frozen/1",
        "task": task.name,
        "selected_family": family,
        "protocol_sha256": _protocol_digest(),
        "selection_sha256": selection["selection_sha256"],
        "development_sha256": selection["development_sha256"],
        "training_keys": [_key(row) for row in eligible],
        "training_matches": sorted({row.key.match for row in rows}),
        "candidate_state_sha256": state_digest(candidate),
        "baseline_state_sha256": state_digest(baseline),
        "synthetic_only": False,
    }
    return {
        **identity,
        "freeze_id": _digest(identity),
        "candidate_state": candidate,
        "baseline_state": baseline,
        "support": evaluation.support(coverage_records, task),
    }


def _check_frozen(frozen):
    if frozen.get("schema") != "review-study-frozen/1" or frozen.get("synthetic_only") is not False:
        raise ValueError("Expected a frozen real-study candidate")
    task = task_spec(frozen["task"])
    if task.name not in PRIMARY_TASKS or frozen["protocol_sha256"] != _protocol_digest():
        raise ValueError("Frozen task or protocol mismatch")
    if frozen["selected_family"] not in ("tree", "sequence"):
        raise ValueError("Invalid frozen candidate family")
    for name, family in (("candidate", frozen["selected_family"]), ("baseline", "mean")):
        state = frozen[f"{name}_state"]
        if state["task"] != task.name or state["family"] != family:
            raise ValueError("Frozen model identity mismatch")
        if not state["diagnostics"]["eligible"]:
            raise ValueError("Frozen model did not complete an eligible fit")
    identity = {
        key: value
        for key, value in frozen.items()
        if key not in ("freeze_id", "candidate_state", "baseline_state", "support")
    }
    if frozen["freeze_id"] != _digest(identity):
        raise ValueError("Frozen identity fingerprint mismatch")
    # Actual artifact bytes, including sklearn state, are verified by the loader.
    return task


def predict(frozen, examples):
    """Return keyed prediction/support only, without reading observed targets."""
    task = _check_frozen(frozen)
    rows = _validated(examples, task, inputs_only=True)
    output, supported = [], []
    for row in rows:
        reasons = []
        if task.condition_on_action and row.action not in ACTIONS:
            reasons.append("unknown_conditioning_action")
        elif task.condition_on_action and row.action not in frozen["baseline_state"]["means"]:
            reasons.append("unseen_conditioning_action")
        record = {
            "task": task.name,
            "key": _key(row),
            "fold": row.fold,
            "freeze_id": frozen["freeze_id"],
            "input_sha256": _input_digest(row, task),
            "candidate": None,
            "baseline": None,
            "support": not reasons,
            "reasons": reasons,
        }
        output.append(record)
        if not reasons:
            supported.append((row, record))
    with threadpool_limits(limits=1):
        selected = [row for row, _ in supported]
        candidates = predict_model(frozen["candidate_state"], selected, task)
        baselines = predict_model(frozen["baseline_state"], selected, task)
    for (_, record), candidate, baseline in zip(supported, candidates, baselines, strict=True):
        record.update(candidate=float(candidate), baseline=float(baseline))
    return output


def evaluate_frozen(frozen, predictions, observed):
    """Join independent labels by exact key; one-use authorization is external."""
    task = _check_frozen(frozen)
    rows = _validated(observed, task, partition="evaluation")
    if {row.key.match for row in rows} & set(frozen["training_matches"]):
        raise ValueError("Training and evaluation matches overlap")
    indexed = {}
    for record in predictions:
        identity = _record_identity(record)
        if identity in indexed:
            raise ValueError("Duplicate prediction identity")
        if record["task"] != task.name or record["freeze_id"] != frozen["freeze_id"]:
            raise ValueError("Prediction identity differs from the frozen task")
        indexed[identity] = record
    if set(indexed) != {_identity(row) for row in rows}:
        raise ValueError("Prediction/observation identities differ")
    records, unavailable = [], []
    for row in rows:
        prediction = indexed[_identity(row)]
        if prediction["fold"] != row.fold:
            raise ValueError("Prediction/observation fold mismatch")
        if prediction["input_sha256"] != _input_digest(row, task):
            raise ValueError("Decision inputs changed after prediction")
        if row.target is None:
            continue
        if not prediction["support"]:
            unavailable.append({"key": _key(row), "reasons": prediction["reasons"]})
            continue
        record = {
            "key": _key(row),
            "target": float(row.target),
            "predictions": {
                "mean": prediction["baseline"],
                frozen["selected_family"]: prediction["candidate"],
            },
        }
        if task.condition_on_action:
            record["action"] = row.action
        records.append(record)
    comparison = evaluation.compare(
        records,
        task,
        frozen["selected_family"],
        complete=not unavailable,
    )
    return {
        "schema": "review-study-evaluation/1",
        "task": task.name,
        "freeze_id": frozen["freeze_id"],
        "protocol_sha256": _protocol_digest(),
        "counts": {
            "all": len(rows),
            "eligible": sum(row.target is not None for row in rows),
            "missing_target": sum(row.target is None for row in rows),
            "evaluated": len(records),
        },
        "comparison": comparison,
        "eligible": comparison["eligible"],
        "reasons": comparison["reasons"],
        "unavailable": unavailable,
        "evaluation_keys": [_key(row) for row in rows],
        "one_use_authorization": "enforced_by_workflow_receipt",
        "causal_effect_verified": False,
        "action_recommendation_verified": False,
    }
