"""Match-weighted calibration of already ordered cumulative last-hit probabilities."""

import math
from collections import Counter
from collections.abc import Mapping

from .carry_cumulative import HORIZONS, project
from .carry_timing_models import _digest

SCHEMA = "carry-horizon-logit-calibration/1"
SETTINGS = {
    "clip": 1e-6,
    "total_weight_per_match_per_horizon": 1000,
    "penalty": 10,
    "optimizer": "L-BFGS-B",
}
OPTIONS = {"ftol": 1e-14, "gtol": 1e-8, "maxiter": 500, "maxls": 50}


def _triple(values):
    ordered = project(values)
    if ordered != tuple(values):
        raise ValueError("Expected probabilities after the 003 cumulative projection")
    return ordered


def _counts(games, ids):
    weighted = {h: Counter() for h in HORIZONS}
    support = {h: {} for h in HORIZONS}
    for mid in ids:
        rows, triples = games[mid]
        bins = {h: Counter() for h in HORIZONS}
        total = complete = 0
        for row, values in zip(rows, triples, strict=True):
            if type(row["match_id"]) is not int or row["match_id"] != mid:
                raise ValueError("Training row belongs to a different match")
            triple = _triple(values)
            total += 1
            if None in triple:
                continue
            complete += 1
            for h, p in zip(HORIZONS, triple, strict=True):
                y = row["labels"][h]
                if y is None:
                    continue
                if type(y) not in (int, float, bool) or y not in (0, 1):
                    raise ValueError(f"Invalid binary label for {h}")
                bins[h][p, int(y)] += 1
        for h in HORIZONS:
            known = bins[h].total()
            positive = sum(n for (_, y), n in bins[h].items() if y)
            support[h][str(mid)] = {
                "rows": total,
                "complete": complete,
                "known": known,
                "positive": positive,
                "negative": known - positive,
            }
            # Equal inputs and labels have identical losses. Combining identical terms leaves
            # the original per-row objective and its analytic derivative unchanged.
            for key, count in bins[h].items():
                weighted[h][key] += SETTINGS["total_weight_per_match_per_horizon"] * count / known
    return weighted, support


def _fit_horizon(weights, by_match):
    import numpy as np
    from scipy.optimize import minimize
    from scipy.special import expit, logit

    known = sum(s["known"] for s in by_match.values())
    positive = sum(s["positive"] for s in by_match.values())
    matches = sum(s["known"] > 0 for s in by_match.values())
    state = {
        "a": 0.0,
        "b": 1.0,
        "matches": matches,
        "known": known,
        "positive": positive,
        "negative": known - positive,
        "by_match": by_match,
    }
    if positive in (0, known):
        state["status"] = "single_class" if known else "no_labels"
        return state

    grid = sorted({p for p, _ in weights})
    eps = SETTINGS["clip"]
    x = logit(np.clip(grid, eps, 1 - eps))
    neg = np.asarray([weights[p, 0] for p in grid])
    pos = np.asarray([weights[p, 1] for p in grid])
    penalty = SETTINGS["penalty"]

    def objective(params):
        a, b = params
        z = a + b * x
        # This split form also keeps the gradient accurate on nearly certain positive rows.
        loss = neg @ np.logaddexp(0, z) + pos @ np.logaddexp(0, -z)
        residual = neg * expit(z) - pos * expit(-z)
        loss += 0.5 * penalty * (a * a + (b - 1) ** 2)
        grad = np.array([residual.sum() + penalty * a, residual @ x + penalty * (b - 1)])
        return loss, grad

    opt = minimize(
        objective,
        (0.0, 1.0),
        method=SETTINGS["optimizer"],
        jac=True,
        bounds=((None, None), (0, None)),
        options=OPTIONS,
    )
    a, b = map(float, opt.x)
    loss, grad = objective(opt.x)
    if not opt.success or not all(math.isfinite(v) for v in (a, b, loss, *grad)) or b < 0:
        raise ValueError(f"Logit calibration failed to converge within bounds: {opt.message}")
    # At b=0, a nonnegative slope derivative satisfies the first-order bound condition.
    slope_residual = b - max(0.0, b - grad[1])
    weight = matches * SETTINGS["total_weight_per_match_per_horizon"]
    if max(abs(grad[0]), abs(slope_residual)) > 1e-7 * weight:
        raise ValueError("Fitted logit calibration failed its projected-gradient check")
    return {**state, "status": "fitted", "a": a, "b": b}


def fit(games):
    """Fit three horizon mappings from the caller’s out-of-fold 003 probabilities."""
    import scipy

    if (
        not isinstance(games, Mapping)
        or not games
        or any(type(mid) is not int or mid <= 0 for mid in games)
    ):
        raise ValueError("Expected a nonempty mapping of positive development match IDs")
    ids = sorted(games)
    weights, support = _counts(games, ids)
    frozen = {
        "schema": SCHEMA,
        "settings": dict(SETTINGS),
        "optimizer_options": dict(OPTIONS),
        "scipy_version": scipy.__version__,
        "development_ids": ids,
        "horizons": {h: _fit_horizon(weights[h], support[h]) for h in HORIZONS},
    }
    frozen["model_sha256"] = _digest(frozen)
    return frozen


def predict(frozen, triples):
    """Apply the frozen horizon maps and project complete triples. Requires no outcome data."""
    import numpy as np
    from scipy.special import expit, logit

    if (
        frozen.get("schema") != SCHEMA
        or frozen.get("settings") != SETTINGS
        or frozen.get("optimizer_options") != OPTIONS
        or frozen.get("model_sha256")
        != _digest({k: v for k, v in frozen.items() if k != "model_sha256"})
        or set(frozen["horizons"]) != set(HORIZONS)
    ):
        raise ValueError("Incompatible or changed horizon calibrator")
    result = [_triple(t) for t in triples]
    indices = [i for i, row in enumerate(result) if None not in row]
    matrix = np.asarray([result[i] for i in indices], dtype=np.float64).reshape(-1, 3)
    eps = SETTINGS["clip"]
    for j, h in enumerate(HORIZONS):
        s = frozen["horizons"][h]
        a, b = s["a"], s["b"]
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (a, b)) or b < 0:
            raise ValueError("Invalid frozen calibration parameters")
        if s["status"] == "fitted":
            # Clip only for the fitted logit. An unsupported horizon keeps even exact 0 and 1.
            matrix[:, j] = expit(a + b * logit(np.clip(matrix[:, j], eps, 1 - eps)))
        elif s["status"] not in ("no_labels", "single_class") or (a, b) != (0.0, 1.0):
            raise ValueError("Invalid identity calibration mapping")
    for i, row in zip(indices, matrix.tolist(), strict=True):
        result[i] = project(row)
    return result
