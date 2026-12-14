"""Refit only registered subsets of the six #94 decision-time meeting inputs."""

import math
import warnings
from collections import Counter

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from . import lane_forecast_metrics as metrics
from .wave_ablation_sides import diagnose

_FOLDS = range(5)
_SIDES = {"overall": None, "radiant": 2, "dire": 3}


def _eligible(rows):
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate decision")
    folds = {}
    for r in rows:
        if r["fold"] not in _FOLDS or folds.setdefault(r["match"], r["fold"]) != r["fold"]:
            raise ValueError("Match crosses folds")
    known = sorted((r for r in rows if r["observed"] is not None), key=lambda r: r["id"])
    if {r["fold"] for r in known} != set(_FOLDS):
        raise ValueError("Need five nonempty scoring folds")
    return known


def _reference_error(known, predictions, tolerance):
    errors = []
    for row in known:
        p = predictions[row["id"]]
        old = row["scores"]["lr_state"]
        if p.index(max(p)) != old.index(max(old)):
            raise ValueError("A0 class differs from #94")
        errors.extend(abs(a - b) for a, b in zip(p, old, strict=True))
    if not all(math.isfinite(x) and x <= tolerance for x in errors):
        raise ValueError("A0 probabilities differ from #94")
    return max(errors)


def _one_fold(train, test, columns, max_iter):
    # The locked cloud02 population has complete state. Preserve even the
    # zero missingness columns so A0 has the same numerical shape as #94.
    def matrix(records):
        data = np.asarray([[r["state"][key] for key in columns] for r in records], dtype=float)
        if not np.isfinite(data).all():
            raise ValueError("A registered decision input is missing or nonfinite")
        return np.column_stack((data, np.zeros_like(data)))

    x = matrix(train)
    scaler = StandardScaler().fit(x)
    y = [r["observed"] for r in train]
    if set(y) != {0, 1, 2}:
        raise ValueError("Expected all three meeting classes in each training fold")
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        model = LogisticRegression(max_iter=max_iter).fit(scaler.transform(x), y)
    p = model.predict_proba(scaler.transform(matrix(test)))
    if model.classes_.tolist() != [0, 1, 2] or not np.isfinite(p).all():
        raise ValueError("Invalid probability columns")
    return p.tolist(), int(model.n_iter_.max())


def _arms(plan):
    groups, fit = plan["groups"], plan["fit"]
    if (
        fit["primary"] != "A0"
        or len(groups) * 5 != fit["budget"]
        or len({tuple(v) for v in groups.values()}) != len(groups)
        or any(
            not v or v != sorted(set(v)) or not set(v) <= set(groups["A0"]) for v in groups.values()
        )
    ):
        raise ValueError("Invalid subset inventory")
    return ["A0", *sorted(set(groups) - {"A0"})]


def cross_fit(rows, plan):
    """Stop before the first ablation if the original held-out predictions drift."""
    known = _eligible(rows)
    predictions, fits = {}, []
    with threadpool_limits(limits=1):
        for name in _arms(plan):
            estimates = {}
            for fold in _FOLDS:
                train = [r for r in known if r["fold"] != fold]
                test = [r for r in known if r["fold"] == fold]
                probs, iterations = _one_fold(
                    train, test, plan["groups"][name], plan["fit"]["max_iter"]
                )
                estimates.update((r["id"], p) for r, p in zip(test, probs, strict=True))
                fits.append(
                    {
                        "arm": name,
                        "fold": fold,
                        "iterations": iterations,
                        "train": len(train),
                        "test": len(test),
                    }
                )
            if name == "A0":
                _reference_error(known, estimates, plan["fit"]["probability_tolerance"])
            predictions[name] = estimates
    return {"predictions": predictions, "fits": fits}


def _compare(rows, candidate, reference, options):
    records = [
        {
            "match": r["match"],
            "fold": r["fold"],
            "observed": r["observed"],
            "baseline": reference[r["id"]],
            "candidate": candidate[r["id"]],
        }
        for r in rows
    ]
    return metrics.compare(records, classes=3, **options)


def _contrast(accuracy, brier):
    # Only the classification reference supplies fixed/broken decisions.
    result = {"paired": accuracy["paired"]}
    for key, report in (("accuracy", accuracy), ("brier", brier)):
        result[key] = {
            "gain": report["gain"][key],
            "interval": report["ci95"][key],
            "wins": report["wins"][key],
            "threshold_met": report["gates"][key],
            "folds": [f[key + "_gain"] for f in report["folds"]],
        }
    result["brier"]["relative_gain"] = brier["gain"]["relative_brier"]
    result["accuracy"]["micro_gain"] = accuracy["gain"]["micro_accuracy"]
    return result


def _report(rows, name, estimates, options):
    subset = estimates[name]
    a0 = _compare(rows, subset, estimates["A0"], options)
    model = a0["candidate"]
    references = {}
    for metric in ("accuracy", "brier"):
        ref = {r["id"]: r["scores"]["simple_" + metric] for r in rows}
        references[metric] = _compare(rows, subset, ref, options)
    result = {
        "matches": a0["matches"],
        "rows": a0["rows"],
        "macro": model["macro"],
        "micro": model["micro"],
        "confusion": model["confusion"],
        "calibration": model["calibration"],
        "vs_A0": _contrast(a0, a0),
        "vs_simple": _contrast(**references),
    }
    if name == "A3":
        for base in ("A1", "A2"):
            control = _compare(rows, subset, estimates[base], options)
            result["vs_" + base] = _contrast(control, control)
    return result


def summarize(rows, plan, run):
    """Recalculate every comparison from stored out-of-fold probabilities without fitting."""
    known = _eligible(rows)
    ids = {r["id"] for r in known}
    names = _arms(plan)
    estimates = run["predictions"]
    if set(estimates) != set(names) or any(set(p) != ids for p in estimates.values()):
        raise ValueError("Unmatched scoring rows or missing arm")
    sizes = Counter(r["fold"] for r in known)
    if len(run["fits"]) != plan["fit"]["budget"]:
        raise ValueError("Unexpected fit count")
    slots = ((arm, f) for arm in names for f in _FOLDS)
    for (arm, fold), record in zip(slots, run["fits"], strict=True):
        if (
            record["arm"] != arm
            or record["fold"] != fold
            or record["test"] != sizes[fold]
            or record["train"] != len(known) - sizes[fold]
            or not 0 < record["iterations"] <= plan["fit"]["max_iter"]
        ):
            raise ValueError("Unexpected fold or optimizer receipt")
    error = _reference_error(known, estimates["A0"], plan["fit"]["probability_tolerance"])
    options = {k: plan["evaluation"][k] for k in ("draws", "seed")}
    subgroups = {
        key: [r for r in known if side is None or r["team"] == side] for key, side in _SIDES.items()
    }
    return {
        "replication": {
            "rows": len(ids),
            "max_abs_probability_error": error,
            "fits": len(run["fits"]),
            "max_iterations": max(r["iterations"] for r in run["fits"]),
        },
        "arms": {
            arm: {
                key: _report(subset, arm, estimates, options) for key, subset in subgroups.items()
            }
            for arm in names
        },
        "diagnostics": diagnose(rows, **options),
    }
