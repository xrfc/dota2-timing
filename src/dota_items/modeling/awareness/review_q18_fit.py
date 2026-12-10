"""The one registered inner occurrence learner and nonnegative, zero-intercept slope."""

from dataclasses import asdict, replace

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from dota_items.contracts.review_study import task_spec
from dota_items.modeling.awareness.review_q18 import occurrence_forward, score_inner_pool
from dota_items.modeling.awareness.review_study_models import _raw_design, fit_model

TASK = task_spec("income_neutral_30")


def selected_columns(rows):
    columns = np.flatnonzero(np.isfinite(_raw_design(rows, TASK)).any(axis=0)).tolist()
    if not columns:
        raise ValueError("No observed training inputs")
    return columns


def check_tree(model, parameters, columns, seed):
    actual = model.get_params(deep=False)
    expected = {**parameters, "random_state": seed}
    if actual != expected or model.n_features_in_ != len(columns) or model.n_iter_ != 100:
        raise ValueError(
            f"Occurrence/amount tree parameters, width or iterations differ at seed {seed}"
        )


def fit_inner(pool, parameters, columns):
    diagnostics = {}

    def fit(training, seed):
        state = fit_model(training, replace(TASK, kind="risk"), "tree", seed=seed, max_iter=100)
        if state["kind"] != "tree" or state["input_columns"] != columns:
            raise ValueError("Inner tree differs from training-only input column selection")
        model = state["backend"]
        check_tree(model, parameters, columns, seed)
        diagnostics.update(state["diagnostics"])

        def forward(scoring):
            z, _ = occurrence_forward(model, _raw_design(scoring, TASK)[:, columns])
            return z

        return forward

    batch = score_inner_pool(pool, fit)
    return {**asdict(batch), "diagnostics": diagnostics}


def fit_slope(inputs, settings):
    """Only keyed inner OOF logits and binary labels reach this optimizer."""
    z = np.array([score for _, score, _ in inputs], dtype=float)
    y = np.array([target for _, _, target in inputs], dtype=float)
    if not np.isfinite(z).all() or set(y.tolist()) != {0.0, 1.0}:
        raise ValueError("Expected finite inner scores and both binary outcomes")

    def objective(parameter):
        logits = parameter[0] * z
        loss = np.logaddexp(0, np.where(y == 1, -logits, logits)).mean()
        gradient = np.mean((expit(logits) - y) * z)
        return float(loss), np.array([gradient])

    result = minimize(
        objective,
        [settings["initial_a"]],
        jac=True,
        method=settings["optimizer"],
        bounds=[tuple(settings["bounds"])],
        options={k: settings[k] for k in ("maxiter", "ftol", "gtol")},
    )
    a = float(result.x[0])
    loss, gradient = objective([a])
    if (
        not result.success
        or result.x.shape != (1,)
        or not 0 <= result.nit <= settings["maxiter"]
        or a < 0
        or not np.isfinite([a, loss, gradient[0], result.fun, *result.jac]).all()
        or not np.isfinite(a * z).all()
    ):
        raise ValueError(f"Slope optimizer failed ({result.status}, {result.message}, a={a})")
    return {
        "slope": a,
        "at_lower_bound": a == 0,
        "converged": True,
        "status": int(result.status),
        "message": str(result.message),
        "iterations": int(result.nit),
        "evaluations": int(result.nfev),
        "loss": loss,
        "gradient": float(gradient[0]),
    }
