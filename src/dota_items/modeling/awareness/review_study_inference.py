"""Validated numerical study states and prediction; no training or artifact I/O.

This module accepts an already authenticated state. Tree backends are explicit
identifiers resolved by the artifact caller, never objects embedded in JSON.
Legacy conversion is an in-memory engineering operation, not a compatibility
registration or permission to use a real frozen model with a new consumer.
"""

import math
from numbers import Real

import numpy as np
from scipy.special import expit

from dota_items.contracts.review_study import ACTIONS, task_spec

SCHEMA = "review-study-state/2"
FAMILIES = ("mean", "tree", "sequence", "two_stage_tree", "calibrated_sequence")


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names):
        raise ValueError("Model state fields differ from its schema")


def _number(value, *, positive=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError("Model state requires finite real numbers")
    result = float(value)
    if not math.isfinite(result) or positive and result <= 0:
        raise ValueError("Model state number is outside its range")
    return result


def _vector(value, size, *, positive=False):
    if type(value) is not list or len(value) != size:
        raise ValueError("Model state vector has an invalid shape")
    return [_number(item, positive=positive) for item in value]


def _scale(value):
    _fields(value, ("median", "scale"))
    return {
        "median": _vector(value["median"], 7),
        "scale": _vector(value["scale"], 7, positive=True),
    }


def _leaf(value, output, conditioned, *, kinds):
    if type(value) is not dict or value.get("kind") not in kinds:
        raise ValueError("Unexpected component model kind")
    kind = value["kind"]
    common = {"kind", "output", "condition_on_action"}
    if value.get("output") != output or type(value.get("condition_on_action")) is not bool:
        raise ValueError("Component output semantics differ")
    if value["condition_on_action"] != conditioned:
        raise ValueError("Component action conditioning differs")
    result = {"kind": kind, "output": output, "condition_on_action": conditioned}
    if kind == "mean":
        _fields(value, common | {"means"})
        expected = set(ACTIONS) if conditioned else {"all"}
        _fields(value["means"], expected)
        result["means"] = {name: _number(value["means"][name]) for name in sorted(expected)}
        values = list(result["means"].values())
    elif kind == "constant":
        _fields(value, common | {"value"})
        result["value"] = _number(value["value"])
        values = [result["value"]]
    elif kind == "tree":
        _fields(value, common | {"backend_id", "input_columns"})
        backend_id = value["backend_id"]
        columns = value["input_columns"]
        if type(backend_id) is not str or not backend_id or backend_id != backend_id.strip():
            raise ValueError("Tree backend requires an explicit identifier")
        if type(columns) is not list or not columns or any(type(x) is not int for x in columns):
            raise ValueError("Tree columns must be explicit integers")
        if columns != sorted(set(columns)) or min(columns) < 0 or max(columns) >= 28 + conditioned:
            raise ValueError("Tree column mask differs from the feature contract")
        result.update(backend_id=backend_id, input_columns=list(columns))
        values = []
    else:
        _fields(
            value,
            common
            | {"static_scale", "sequence_scale", "parameters", "target_mean", "target_scale"},
        )
        result.update(
            static_scale=_scale(value["static_scale"]),
            sequence_scale=_scale(value["sequence_scale"]),
            parameters=_vector(value["parameters"], 255 + conditioned),
            target_mean=_number(value["target_mean"]),
            target_scale=_number(value["target_scale"], positive=True),
        )
        if output == "probability" and (result["target_mean"], result["target_scale"]) != (
            0.0,
            1.0,
        ):
            raise ValueError("Binary sequence state cannot scale its target")
        values = []
    if any(x < 0 or output == "probability" and x > 1 for x in values):
        raise ValueError("Component state value is outside its output range")
    return result


def validate_state(state):
    """Return a detached JSON-compatible state, rejecting extra fields and bad shapes."""
    _fields(state, ("schema", "task", "candidate", "model"))
    if (
        state["schema"] != SCHEMA
        or type(state["candidate"]) is not str
        or state["candidate"] not in FAMILIES
    ):
        raise ValueError("Unregistered study state schema or candidate")
    task = task_spec(state["task"])
    candidate = state["candidate"]
    model = state["model"]
    output = "income" if task.kind == "income" else "probability"
    if candidate == "two_stage_tree":
        if task.name != "income_neutral_30":
            raise ValueError("Two-stage candidate is only registered for neutral30")
        _fields(model, ("kind", "occurrence", "positive"))
        if model["kind"] != candidate:
            raise ValueError("Composite candidate kind differs")
        parsed = {
            "kind": candidate,
            "occurrence": _leaf(model["occurrence"], "probability", True, kinds=("tree",)),
            "positive": _leaf(model["positive"], "income", True, kinds=("tree",)),
        }
    elif candidate == "calibrated_sequence":
        if task.name != "risk_death_30":
            raise ValueError("Calibrated candidate is only registered for risk30")
        _fields(model, ("kind", "base", "a", "b"))
        if model["kind"] != candidate:
            raise ValueError("Composite candidate kind differs")
        parsed = {
            "kind": candidate,
            "base": _leaf(model["base"], "probability", False, kinds=("sequence",)),
            "a": _number(model["a"]),
            "b": _number(model["b"]),
        }
    else:
        kinds = ("mean",) if candidate == "mean" else (candidate, "constant")
        parsed = _leaf(model, output, task.condition_on_action, kinds=kinds)
    return {"schema": SCHEMA, "task": task.name, "candidate": candidate, "model": parsed}


def make_state(task_name, candidate, model):
    return validate_state(
        {"schema": SCHEMA, "task": task_name, "candidate": candidate, "model": model}
    )


def from_legacy_component(state, *, output, condition_on_action, backend_id=None):
    """Explicitly convert trusted, fitted v1 component values; never deserialize or fit."""
    if output not in ("income", "probability") or type(condition_on_action) is not bool:
        raise ValueError("Legacy component output semantics are invalid")
    if type(state) is not dict or type(state.get("diagnostics")) is not dict:
        raise ValueError("Legacy component must have successful fit diagnostics")
    diagnostics = state["diagnostics"]
    if (
        diagnostics.get("eligible") is not True
        or diagnostics.get("success", True) is not True
        or diagnostics.get("converged") is False
    ):
        raise ValueError("Legacy component must have successful fit diagnostics")
    kind = state.get("kind")
    value = {"kind": kind, "output": output, "condition_on_action": condition_on_action}
    if kind == "sequence":
        value.update(
            static_scale={k: np.asarray(v).tolist() for k, v in state["static_scale"].items()},
            sequence_scale={k: np.asarray(v).tolist() for k, v in state["sequence_scale"].items()},
            parameters=np.asarray(state["parameters"]).tolist(),
            target_mean=state["target_mean"],
            target_scale=state["target_scale"],
        )
    elif kind == "tree":
        if backend_id is None or "backend" not in state:
            raise ValueError("Legacy tree conversion requires a separately bound backend")
        value.update(backend_id=backend_id, input_columns=list(state["input_columns"]))
    elif kind == "constant":
        value["value"] = state["value"]
    elif kind == "mean":
        value["means"] = dict(state["means"])
    return _leaf(value, output, condition_on_action, kinds=("mean", "tree", "sequence", "constant"))


def from_legacy_state(state, task, *, backend_id=None):
    if type(state) is not dict or task != task_spec(task.name) or state.get("task") != task.name:
        raise ValueError("Legacy state/task identity differs")
    if state.get("family") not in ("mean", "tree", "sequence"):
        raise ValueError("Legacy family is unknown")
    leaf = from_legacy_component(
        state,
        output="income" if task.kind == "income" else "probability",
        condition_on_action=task.condition_on_action,
        backend_id=backend_id,
    )
    return make_state(task.name, state["family"], leaf)


def backend_ids(state):
    state = validate_state(state)
    model = state["model"]
    leaves = (
        (model["occurrence"], model["positive"])
        if state["candidate"] == "two_stage_tree"
        else (model,)
    )
    return tuple(sorted({leaf["backend_id"] for leaf in leaves if leaf["kind"] == "tree"}))


def _features(examples, conditioned):
    def frame(values):
        if len(values) != 7:
            raise ValueError("Prediction feature width differs")
        return [np.nan if value is None else _number(value) for value in values]

    static, sequence, actions = [], [], []
    for example in examples:
        static.append(frame(example.static))
        if len(example.sequence) != 3:
            raise ValueError("Prediction requires three historical frames")
        sequence.append([frame(values) for values in example.sequence])
        if conditioned:
            if example.action not in ACTIONS:
                raise ValueError("Prediction requires a recognized proposed action")
            actions.append(ACTIONS.index(example.action))
    return np.asarray(static), np.asarray(sequence), np.asarray(actions)[:, None]


def _transform(values, scale):
    median, spread = np.asarray(scale["median"]), np.asarray(scale["scale"])
    missing = ~np.isfinite(values)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            z = (np.where(missing, median, values) - median) / spread
    except FloatingPointError as exc:
        raise ValueError("Non-finite sequence feature transformation") from exc
    return np.concatenate((np.clip(z, -10, 10), missing), axis=-1)


def _sequence_scores(model, arrays):
    static, sequence, actions = arrays
    static = _transform(static, model["static_scale"])
    frames = _transform(sequence, model["sequence_scale"])
    if model["condition_on_action"]:
        static = np.column_stack((static, actions))
    previous = np.concatenate((np.zeros_like(frames[:, :1]), frames[:, :-1]), axis=1)
    windows = np.concatenate((previous, frames), axis=2)
    parameters = np.asarray(model["parameters"])
    kernels = parameters[:224].reshape(28, 8)
    bias = parameters[224:232]
    head = parameters[232:]
    try:
        with np.errstate(over="raise", invalid="raise"):
            activations = np.tanh(windows @ kernels + bias)
            features = np.column_stack((activations.mean(axis=1), static, np.ones(len(static))))
            scores = features @ head
    except FloatingPointError as exc:
        raise ValueError("Non-finite sequence computation") from exc
    if not np.isfinite(scores).all():
        raise ValueError("Raw logits must be finite")
    return scores


def _finite_values(values, size):
    values = np.asarray(values, dtype=float)
    if values.shape != (size,) or not np.isfinite(values).all():
        raise ValueError("Prediction must be one finite number per input")
    return values


def _check_prediction(values, size, output):
    values = _finite_values(values, size)
    if np.any(values < 0) or output == "probability" and np.any(values > 1):
        raise ValueError("Prediction is outside its output range")
    return values


def _predict_leaf(model, examples, arrays, backend_predict):
    kind = model["kind"]
    if kind == "constant":
        result = np.full(len(examples), model["value"])
    elif kind == "mean":
        result = [
            model["means"][row.action if model["condition_on_action"] else "all"]
            for row in examples
        ]
    elif kind == "tree":
        if backend_predict is None:
            raise ValueError("Tree prediction requires an authenticated backend resolver")
        static, sequence, actions = arrays
        design = np.column_stack((static, sequence.reshape(len(examples), -1)))
        if model["condition_on_action"]:
            design = np.column_stack((design, actions))
        result = backend_predict(
            model["backend_id"], design[:, model["input_columns"]], model["output"]
        )
        if model["output"] == "income":
            result = np.maximum(0, _finite_values(result, len(examples)))
    else:
        score = _sequence_scores(model, arrays)
        if model["output"] == "income":
            try:
                with np.errstate(over="raise", invalid="raise"):
                    amount = model["target_mean"] + model["target_scale"] * score
            except FloatingPointError as exc:
                raise ValueError("Non-finite sequence income scaling") from exc
            result = np.maximum(0, _finite_values(amount, len(examples)))
        else:
            result = expit(score)
    return _check_prediction(result, len(examples), model["output"])


def raw_scores(state, examples):
    """Return the base sequence's original logit, before any fitted calibration."""
    state = validate_state(state)
    model = state["model"]
    if state["candidate"] == "calibrated_sequence":
        model = model["base"]
    if model["kind"] != "sequence" or model["output"] != "probability":
        raise ValueError("Raw logits require a fitted binary sequence component")
    rows = list(examples)
    if not rows:
        return np.array([], dtype=float)
    result = _sequence_scores(model, _features(rows, model["condition_on_action"]))
    if result.shape != (len(rows),) or not np.isfinite(result).all():
        raise ValueError("Raw logits must be finite")
    return result


def predict(state, examples, *, backend_predict=None):
    """Read decision fields only; target, fold and outcomes are never inspected."""
    state = validate_state(state)
    rows = list(examples)
    if not rows:
        return np.array([], dtype=float)
    task = task_spec(state["task"])
    arrays = _features(rows, task.condition_on_action)
    model = state["model"]
    if state["candidate"] == "two_stage_tree":
        p = _predict_leaf(model["occurrence"], rows, arrays, backend_predict)
        positive = _predict_leaf(model["positive"], rows, arrays, backend_predict)
        return _check_prediction(p * positive, len(rows), "income")
    if state["candidate"] == "calibrated_sequence":
        score = _sequence_scores(model["base"], arrays)
        try:
            with np.errstate(over="raise", invalid="raise"):
                logits = model["a"] * score + model["b"]
        except FloatingPointError as exc:
            raise ValueError("Non-finite calibration logits") from exc
        result = expit(logits)
        return _check_prediction(result, len(rows), "probability")
    return _predict_leaf(model, rows, arrays, backend_predict)
