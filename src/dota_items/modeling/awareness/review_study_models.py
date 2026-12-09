"""Single-task fitted states for 7.42a; numerical fitting/prediction without I/O."""

import hashlib
import pickle

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

from dota_items.contracts.review_study import ACTIONS
from dota_items.modeling.awareness.action_features import FeatureScale

FILTERS = 8
FAMILIES = ("mean", "tree", "sequence")


class TrainingError(ValueError):
    """A candidate has no publishable fitted state; other candidates may continue."""

    def __init__(self, message, diagnostics):
        super().__init__(message)
        self.diagnostics = diagnostics


def state_digest(state):
    """Fingerprint trusted in-memory numerical state; never deserialize input here."""
    return hashlib.sha256(pickle.dumps(state, protocol=5)).hexdigest()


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


def _raw_design(examples, task):
    static, sequence = _arrays(examples)
    flattened = np.column_stack((static, sequence.reshape(len(examples), -1)))
    if task.condition_on_action:
        action = np.asarray([ACTIONS.index(example.action) for example in examples])[:, None]
        flattened = np.column_stack((flattened, action))
    return flattened


def _sequence_design(examples, task, static_scale, sequence_scale):
    static, sequence = _arrays(examples)
    static, frames = static_scale.transform(static), sequence_scale.transform(sequence)
    if task.condition_on_action:
        action = np.asarray([ACTIONS.index(example.action) for example in examples])[:, None]
        static = np.column_stack((static, action))
    previous = np.concatenate((np.zeros_like(frames[:, :1]), frames[:, :-1]), axis=1)
    return static, np.concatenate((previous, frames), axis=2)


def _unpack(parameters, window_width, static_width):
    offset = window_width * FILTERS
    kernels = parameters[:offset].reshape(window_width, FILTERS)
    bias = parameters[offset : offset + FILTERS]
    head = parameters[offset + FILTERS :]
    if head.size != FILTERS + static_width + 1:
        raise ValueError("Sequence parameter width mismatch")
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
        loss, delta = np.mean(0.5 * residual**2), residual / len(target)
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


def _sequence_fit(train, task, target, seed, max_iter):
    static, sequence = _arrays(train)
    static_scale = _fit_scale(static)
    sequence_scale = _fit_scale(sequence.reshape(-1, sequence.shape[-1]))
    static, windows = _sequence_design(train, task, static_scale, sequence_scale)
    binary = task.kind != "income"
    mean = 0.0 if binary else float(target.mean())
    scale = 1.0 if binary else float(target.std()) or 1.0
    width = windows.shape[-1] * FILTERS + 2 * FILTERS + static.shape[-1] + 1
    initial = np.random.default_rng(seed).normal(0, 0.1, width)
    diagnostics = {"optimizer": "L-BFGS-B", "max_iter": max_iter, "ftol": 1e-8}
    try:
        result = minimize(
            _objective,
            initial,
            args=(static, windows, (target - mean) / scale, binary),
            method="L-BFGS-B",
            jac=True,
            options={"maxiter": max_iter, "ftol": 1e-8},
        )
    except Exception as error:
        diagnostics.update(status="error", eligible=False, exception=type(error).__name__)
        raise TrainingError("Sequence optimization raised an exception", diagnostics) from error
    finite = (
        np.shape(result.x) == initial.shape
        and np.shape(result.jac) == initial.shape
        and np.isfinite(result.fun)
        and np.isfinite(result.x).all()
        and np.isfinite(result.jac).all()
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
        eligible=bool(result.success) and bool(finite),
    )
    if not finite:
        diagnostics.update(status="non_finite", eligible=False)
        raise TrainingError("Non-finite or invalid sequence fit", diagnostics)
    if result.success:
        diagnostics["status"] = "converged"
    elif result.status == 1:
        diagnostics["status"] = "budget_exhausted"
    else:
        diagnostics["status"] = "error"
        raise TrainingError("Sequence optimization failed", diagnostics)
    return {
        "kind": "sequence",
        "static_scale": static_scale.to_state(),
        "sequence_scale": sequence_scale.to_state(),
        "parameters": result.x.copy(),
        "target_mean": mean,
        "target_scale": scale,
        "diagnostics": diagnostics,
    }


def fit_model(train, task, family, *, seed, max_iter):
    """Fit exactly one family using already validated training examples."""
    if family not in FAMILIES or not train:
        raise ValueError("Fitting requires a known family and nonempty training examples")
    target = np.asarray([example.target for example in train], dtype=float)
    if not np.isfinite(target).all():
        raise ValueError("Fit targets must all be known and finite")
    if family == "mean":
        if task.condition_on_action:
            means = {
                action: float(np.mean([row.target for row in train if row.action == action]))
                for action in ACTIONS
                if any(row.action == action for row in train)
            }
        else:
            means = {"all": float(target.mean())}
        state = {
            "kind": "mean",
            "means": means,
            "diagnostics": {"status": "closed_form", "eligible": True, "converged": None},
        }
    elif (target == target[0]).all():
        state = {
            "kind": "constant",
            "value": float(target[0]),
            "diagnostics": {"status": "constant", "eligible": True, "converged": None},
        }
    elif family == "sequence":
        state = _sequence_fit(train, task, target, seed, max_iter)
    else:
        design = _raw_design(train, task)
        columns = np.flatnonzero(np.isfinite(design).any(axis=0)).tolist()
        if not columns:
            return {
                "task": task.name,
                "family": family,
                "kind": "constant",
                "value": float(target.mean()),
                "diagnostics": {
                    "status": "no_observed_training_features",
                    "eligible": True,
                    "converged": None,
                },
            }
        estimator = (
            HistGradientBoostingRegressor
            if task.kind == "income"
            else HistGradientBoostingClassifier
        )
        backend = estimator(
            max_iter=max_iter,
            max_leaf_nodes=15,
            min_samples_leaf=20,
            learning_rate=0.1,
            early_stopping=False,
            random_state=seed,
        )
        try:
            backend.fit(design[:, columns], target)
        except Exception as error:
            raise TrainingError(
                "Tree fitting failed",
                {"status": "error", "eligible": False, "exception": type(error).__name__},
            ) from error
        state = {
            "kind": "tree",
            "backend": backend,
            "input_columns": columns,
            "diagnostics": {
                "status": "fixed_budget_completed",
                "eligible": True,
                "converged": None,
                "iterations": int(backend.n_iter_),
                "max_iter": max_iter,
                "early_stopping": False,
                "input_columns": columns,
                "all_missing_columns_removed": design.shape[1] - len(columns),
            },
        }
    return {**state, "task": task.name, "family": family}


def predict_model(state, examples, task):
    """Never inspect target; actual action is used only by conditional income."""
    if state["task"] != task.name or state["family"] not in FAMILIES:
        raise ValueError("Model state differs from the requested task")
    if not examples:
        return np.array([], dtype=float)
    if state["kind"] == "mean":
        prediction = np.asarray(
            [
                state["means"][example.action if task.condition_on_action else "all"]
                for example in examples
            ]
        )
    elif state["kind"] == "constant":
        prediction = np.full(len(examples), state["value"])
    elif state["kind"] == "tree":
        design = _raw_design(examples, task)[:, state["input_columns"]]
        prediction = (
            np.maximum(0, state["backend"].predict(design))
            if task.kind == "income"
            else state["backend"].predict_proba(design)[:, 1]
        )
    elif state["kind"] == "sequence":
        static, windows = _sequence_design(
            examples,
            task,
            FeatureScale.from_state(state["static_scale"]),
            FeatureScale.from_state(state["sequence_scale"]),
        )
        output = _forward(state["parameters"], static, windows)[0]
        prediction = (
            np.maximum(0, state["target_mean"] + state["target_scale"] * output)
            if task.kind == "income"
            else expit(output)
        )
    else:
        raise ValueError("Unregistered fitted state")
    if prediction.shape != (len(examples),) or not np.isfinite(prediction).all():
        raise TrainingError(
            "Non-finite model prediction", {"status": "non_finite", "eligible": False}
        )
    if np.any(prediction < 0) or (task.kind != "income" and np.any(prediction > 1)):
        raise TrainingError(
            "Prediction outside task range", {"status": "invalid_range", "eligible": False}
        )
    return prediction
