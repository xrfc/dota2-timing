"""Fold-local B5 research comparisons; no file access or artifact admission.

Behavior, conditional income and decision-time risk have separate targets. Risk
and behavior encoders never inspect an observed action. All estimators in a task
receive the same training/validation identities and decision-time input fields.
"""

import hashlib
import json
from dataclasses import asdict
from itertools import combinations

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from dota_items.contracts.b5_experiment import ACTIONS, Task, task_spec, validate_example
from dota_items.modeling.awareness.action_features import FeatureScale

FAMILIES = ("mean", "tree", "sequence")
FILTERS = 8
BOOTSTRAPS = 200


class TrainingError(ValueError):
    """An abnormal fit cannot be published as a completed experiment."""

    def __init__(self, message, diagnostics):
        super().__init__(message)
        self.diagnostics = diagnostics


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def _key(example):
    return asdict(example.key)


def _identity(example):
    key = example.key
    return key.match, key.hero, key.t


def _arrays(examples):
    return (
        np.asarray([example.static for example in examples], dtype=float),
        np.asarray([example.sequence for example in examples], dtype=float),
    )


def _fit_scale(values):
    median = np.zeros(values.shape[-1])
    scale = np.ones(values.shape[-1])
    for index, column in enumerate(values.T):
        known = column[np.isfinite(column)]
        if known.size:
            median[index] = float(np.median(known))
            scale[index] = float(known.std()) or 1.0
    return FeatureScale(median, scale)


def _scale_record(state):
    values = {"median": state.median.tolist(), "scale": state.scale.tolist()}
    return {**values, "sha256": _digest(values)}


def _encode(examples, task, static_scale, sequence_scale):
    static, sequence = _arrays(examples)
    # HGB keeps its native missing-value handling and the unclipped three-frame baseline.
    flattened = np.column_stack((static, sequence.reshape(len(examples), -1)))
    static = static_scale.transform(static)
    frames = sequence_scale.transform(sequence)
    # This branch is the only action access in numerical feature construction.
    if task.condition_on_action:
        actions = np.asarray([ACTIONS.index(example.action) for example in examples])[:, None]
        static = np.column_stack((static, actions))
        flattened = np.column_stack((flattened, actions))
    previous = np.concatenate((np.zeros_like(frames[:, :1]), frames[:, :-1]), axis=1)
    windows = np.concatenate((previous, frames), axis=2)
    return static, windows, flattened


def _unpack(parameters, window_width, static_width):
    offset = window_width * FILTERS
    kernels = parameters[:offset].reshape(window_width, FILTERS)
    bias = parameters[offset : offset + FILTERS]
    head = parameters[offset + FILTERS :]
    if head.size != FILTERS + static_width + 1:
        raise ValueError("sequence parameter width mismatch")
    return kernels, bias, head


def _forward(parameters, static, windows):
    kernels, bias, head = _unpack(parameters, windows.shape[-1], static.shape[-1])
    activations = np.tanh(windows @ kernels + bias)
    features = np.column_stack((activations.mean(axis=1), static, np.ones(len(static))))
    return features @ head, activations, features


def _objective(parameters, static, windows, target, binary):
    output, activations, features = _forward(parameters, static, windows)
    kernels, _, head = _unpack(parameters, windows.shape[-1], static.shape[-1])
    if binary:
        loss = np.mean(np.logaddexp(0, output) - target * output)
        delta = (expit(output) - target) / len(target)
    else:
        residual = output - target
        loss = np.mean(0.5 * residual**2)
        delta = residual / len(target)
    hidden = delta[:, None, None] * head[None, None, :FILTERS]
    hidden = hidden * (1 - activations**2) / windows.shape[1]
    penalty = 0.01
    kernel_gradient = windows.reshape(-1, windows.shape[-1]).T @ hidden.reshape(-1, FILTERS)
    head_gradient = features.T @ delta
    head_gradient[:-1] += penalty * head[:-1]
    gradient = np.concatenate(
        ((kernel_gradient + penalty * kernels).ravel(), hidden.sum(axis=(0, 1)), head_gradient)
    )
    loss += 0.5 * penalty * (np.sum(kernels**2) + np.sum(head[:-1] ** 2))
    return float(loss), gradient


def _fit_sequence(train_design, test_design, target, binary, seed, max_iter):
    static, windows, _ = train_design
    test_static, test_windows, _ = test_design
    mean = 0.0 if binary else float(target.mean())
    scale = 1.0 if binary else float(target.std()) or 1.0
    learned_target = (target - mean) / scale
    width = windows.shape[-1] * FILTERS + FILTERS + FILTERS + static.shape[-1] + 1
    initial = np.random.default_rng(seed).normal(0, 0.1, width)
    diagnostics = {"optimizer": "L-BFGS-B", "max_iter": max_iter}
    try:
        result = minimize(
            _objective,
            initial,
            args=(static, windows, learned_target, binary),
            method="L-BFGS-B",
            jac=True,
            options={"maxiter": max_iter, "ftol": 1e-8},
        )
    except Exception as error:
        diagnostics.update(status="error", converged=False, exception=type(error).__name__)
        raise TrainingError("sequence optimization raised an exception", diagnostics) from error
    finite = (
        np.isfinite(result.fun) and np.isfinite(result.x).all() and np.isfinite(result.jac).all()
    )
    diagnostics.update(
        success=bool(result.success),
        optimizer_status=int(result.status),
        message=str(result.message),
        iterations=int(result.nit),
        evaluations=int(result.nfev),
        final_loss=float(result.fun) if np.isfinite(result.fun) else None,
        gradient_norm=float(np.linalg.norm(result.jac, ord=np.inf)) if finite else None,
        converged=bool(result.success) and bool(finite),
        target_mean=mean,
        target_scale=scale,
    )
    if not finite:
        diagnostics["status"] = "non_finite"
        raise TrainingError("non-finite sequence fit", diagnostics)
    if result.success:
        diagnostics["status"] = "converged"
    elif result.status == 1:
        diagnostics["status"] = "budget_exhausted"
    else:
        diagnostics["status"] = "error"
        raise TrainingError("sequence optimization failed", diagnostics)
    diagnostics["parameters_sha256"] = _digest(result.x.tolist())
    prediction = _forward(result.x, test_static, test_windows)[0]
    prediction = expit(prediction) if binary else np.maximum(0, mean + scale * prediction)
    return prediction, diagnostics


def _fit_estimators(train, test, task, seed, max_iter):
    raw_static, raw_sequence = _arrays(train)
    static_scale = _fit_scale(raw_static)
    sequence_scale = _fit_scale(raw_sequence.reshape(-1, raw_sequence.shape[-1]))
    train_design = _encode(train, task, static_scale, sequence_scale)
    test_design = _encode(test, task, static_scale, sequence_scale)
    target = np.asarray([example.target for example in train], dtype=float)
    binary = task.kind != "income"
    scales = {
        "applies_to": "sequence",
        "tree_preprocessing": "unscaled_native_missing_values",
        "static": _scale_record(static_scale),
        "sequence": _scale_record(sequence_scale),
    }
    if (target == target[0]).all():
        values = {family: np.full(len(test), target[0]) for family in FAMILIES}
        diagnostics = {
            family: {"status": "constant", "converged": None, "value": float(target[0])}
            for family in FAMILIES
        }
        return values, diagnostics, scales
    if task.condition_on_action:
        means = {
            action: float(np.mean([row.target for row in train if row.action == action]))
            for action in {row.action for row in train}
        }
        baseline = np.asarray([means[row.action] for row in test])
    else:
        means = {"all": float(target.mean())}
        baseline = np.full(len(test), target.mean())
    estimator = HistGradientBoostingClassifier if binary else HistGradientBoostingRegressor
    tree = estimator(
        max_iter=max_iter,
        max_leaf_nodes=15,
        learning_rate=0.1,
        min_samples_leaf=20,
        early_stopping=False,
        random_state=seed,
    )
    try:
        tree.fit(train_design[2], target)
        tree_prediction = (
            tree.predict_proba(test_design[2])[:, 1]
            if binary
            else np.maximum(0, tree.predict(test_design[2]))
        )
    except Exception as error:
        raise TrainingError(
            "tree fit failed", {"status": "error", "exception": type(error).__name__}
        ) from error
    sequence, sequence_diagnostics = _fit_sequence(
        train_design, test_design, target, binary, seed, max_iter
    )
    values = {"mean": baseline, "tree": tree_prediction, "sequence": sequence}
    diagnostics = {
        "mean": {"status": "closed_form", "converged": None, "means": means},
        "tree": {
            "status": "fixed_budget_completed",
            "converged": None,
            "iterations": int(tree.n_iter_),
            "max_iter": max_iter,
            "early_stopping": False,
        },
        "sequence": sequence_diagnostics,
    }
    if any(not np.isfinite(prediction).all() for prediction in values.values()):
        raise TrainingError("non-finite predictions", {"status": "non_finite"})
    return values, diagnostics, scales


def _metrics(target, prediction, binary):
    if not len(target):
        return {"samples": 0}
    if not binary:
        return {"samples": len(target), "mae": float(np.mean(abs(target - prediction)))}
    clipped = np.clip(prediction, 1e-12, 1 - 1e-12)
    calibration = []
    bins = np.minimum((prediction * 5).astype(int), 4)
    for index in range(5):
        mask = bins == index
        calibration.append(
            {
                "lower": index / 5,
                "upper": (index + 1) / 5,
                "samples": int(mask.sum()),
                "predicted": float(prediction[mask].mean()) if mask.any() else None,
                "observed": float(target[mask].mean()) if mask.any() else None,
            }
        )
    return {
        "samples": len(target),
        "brier": float(np.mean((target - prediction) ** 2)),
        "log_loss": float(-np.mean(target * np.log(clipped) + (1 - target) * np.log1p(-clipped))),
        "calibration": calibration,
    }


def _evaluate(records, binary, seed):
    models = {}
    matches = sorted({record["key"]["match"] for record in records})
    target = np.asarray([record["target"] for record in records])
    for family in FAMILIES:
        prediction = np.asarray([record["predictions"][family] for record in records])
        by_match = {}
        for match in matches:
            mask = np.asarray([record["key"]["match"] == match for record in records])
            by_match[str(match)] = _metrics(target[mask], prediction[mask], binary)
        metric = "brier" if binary else "mae"
        models[family] = {
            "pooled": _metrics(target, prediction, binary),
            "by_match": by_match,
            "match_mean_error": float(np.mean([row[metric] for row in by_match.values()]))
            if by_match
            else None,
        }
    paired = []
    for first, second in combinations(FAMILIES, 2):
        metric = "brier" if binary else "mae"
        differences = np.asarray(
            [
                models[first]["by_match"][str(match)][metric]
                - models[second]["by_match"][str(match)][metric]
                for match in matches
            ]
        )
        rng = np.random.default_rng(seed)
        bootstrap = (
            [
                float(rng.choice(differences, size=len(differences), replace=True).mean())
                for _ in range(BOOTSTRAPS)
            ]
            if len(differences)
            else []
        )
        paired.append(
            {
                "first": first,
                "second": second,
                "metric": metric,
                "matches": len(matches),
                "mean_difference": float(differences.mean()) if len(differences) else None,
                "bootstrap_interval_95": np.quantile(bootstrap, (0.025, 0.975)).tolist()
                if bootstrap
                else None,
                "bootstrap_replicates": BOOTSTRAPS,
                "diagnostic_only": True,
            }
        )
    return models, paired


def cross_validate(examples, task, *, seed=191, max_iter=100):
    """Run the registered task without changing folds or promoting a fitted model."""
    if type(task) is not Task or task_spec(task.name) != task:
        raise ValueError("task differs from the registered experiment")
    if type(seed) is not int or seed < 0 or type(max_iter) is not int or max_iter < 1:
        raise ValueError("seed and optimization budget must be nonnegative/positive integers")
    examples = tuple(examples)
    seen = set()
    for example in examples:
        validate_example(example, task)
        identity = _identity(example)
        if identity in seen:
            raise ValueError("duplicate experiment identity")
        seen.add(identity)
    eligible = sorted((row for row in examples if row.target is not None), key=_identity)
    records, folds, unavailable = [], [], []
    budget_stops = 0
    with threadpool_limits(limits=1):
        for fold in range(5):
            train = [row for row in eligible if row.fold != fold]
            test = [row for row in eligible if row.fold == fold]
            row = {
                "fold": fold,
                "train_keys": [_key(example) for example in train],
                "test_keys": [_key(example) for example in test],
                "training_samples": len(train),
                "validation_samples": len(test),
            }
            folds.append(row)
            if not test:
                row["status"] = "empty_validation"
                continue
            reason = "no_training_samples" if not train else None
            if train and task.condition_on_action:
                supported = {example.action for example in train}
                if any(example.action not in supported for example in test):
                    reason = "unseen_conditioning_action"
            if reason:
                row.update(status="unavailable", reason=reason)
                unavailable.append(fold)
                continue
            try:
                values, diagnostics, scales = _fit_estimators(
                    train, test, task, seed + fold, max_iter
                )
            except TrainingError as error:
                error.diagnostics.update(fold=fold, task=task.name)
                raise
            row.update(status="evaluated", models=diagnostics, scaling=scales)
            budget_stops += diagnostics["sequence"]["status"] == "budget_exhausted"
            for index, example in enumerate(test):
                records.append(
                    {
                        "key": _key(example),
                        "fold": fold,
                        "target": example.target,
                        "predictions": {
                            family: float(values[family][index]) for family in FAMILIES
                        },
                    }
                )
    records.sort(key=lambda row: (row["key"]["match"], row["key"]["hero"], row["key"]["t"]))
    models, paired = _evaluate(records, task.kind != "income", seed)
    complete = bool(eligible) and not unavailable and len(records) == len(eligible)
    return {
        "schema": "b5-experiment-results/1",
        "task": asdict(task),
        "seed": seed,
        "max_iter": max_iter,
        "counts": {
            "all": len(examples),
            "eligible": len(eligible),
            "missing_target": len(examples) - len(eligible),
            "evaluated": len(records),
        },
        "folds": folds,
        "predictions": records,
        "models": models,
        "paired_comparisons": paired,
        "budget_stops": budget_stops,
        "status": "unavailable"
        if not complete
        else "completed_with_budget_stops"
        if budget_stops
        else "completed",
        "engineering_run_complete": complete,
        "research_only": True,
        "model_admitted": False,
    }
