"""Match-equal evaluation for the registered 7.42a study; no I/O or fitting."""

import math

import numpy as np

from dota_items.contracts.review_study import ACTIONS, PRIMARY_TASKS, SEED, Task, task_spec

BOOTSTRAPS = 5000
ALPHA = 0.05 / 3


def _validate_records(records, task, families):
    if type(task) is not Task or task != task_spec(task.name):
        raise ValueError("Task differs from the registered study")
    seen = set()
    for row in records:
        key = row["key"]
        identity = (key["match"], key["hero"], key["t"])
        if identity in seen:
            raise ValueError("Duplicate prediction identity")
        seen.add(identity)
        if type(key["match"]) is not int or key["match"] <= 0:
            raise ValueError("Invalid match identity")
        value = row["target"]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Evaluation requires finite observed targets")
        if task.kind != "income" and value not in (0, 1):
            raise ValueError("Binary evaluation requires zero or one")
        if task.condition_on_action and row.get("action") not in ACTIONS:
            raise ValueError("Income evaluation requires a recognized route")
        for family in families:
            prediction = row["predictions"][family]
            if (
                type(prediction) not in (int, float)
                or not math.isfinite(prediction)
                or prediction < 0
                or (task.kind != "income" and prediction > 1)
            ):
                raise ValueError("Invalid prediction")


def support(records, task):
    """Count all valid cases; a failed support gate never removes a case."""
    matches = {row["key"]["match"] for row in records}
    reasons = []
    result = {"samples": len(records), "matches": len(matches)}
    if len(matches) < 20:
        reasons.append("fewer_than_20_matches")
    if task.kind == "risk":
        positive = [row for row in records if row["target"] == 1]
        positive_matches = {row["key"]["match"] for row in positive}
        result.update(
            positive_samples=len(positive),
            positive_matches=len(positive_matches),
            negative_samples=len(records) - len(positive),
        )
        if len(positive) < 30:
            reasons.append("fewer_than_30_positive_cases")
        if len(positive_matches) < 10:
            reasons.append("fewer_than_10_positive_matches")
        if not any(row["target"] == 0 for row in records):
            reasons.append("no_negative_cases")
    if task.condition_on_action:
        result["routes"] = {}
        for action in ACTIONS:
            rows = [row for row in records if row["action"] == action]
            games = {row["key"]["match"] for row in rows}
            result["routes"][action] = {"samples": len(rows), "matches": len(games)}
            if len(rows) < 20:
                reasons.append(f"{action}:fewer_than_20_cases")
            if len(games) < 5:
                reasons.append(f"{action}:fewer_than_5_matches")
    return {**result, "eligible": not reasons, "reasons": reasons}


def _weighted_quantile(values, weights, probability):
    order = np.argsort(values, kind="stable")
    cumulative = np.cumsum(weights[order])
    index = np.searchsorted(cumulative, probability * cumulative[-1], side="left")
    return float(values[order[min(int(index), len(order) - 1)]])


def metrics(records, task, family):
    """Each represented match has total weight 1/M, including P90 and ECE."""
    records = tuple(records)
    _validate_records(records, task, (family,))
    if not records:
        return {"samples": 0, "matches": 0, "by_match": {}, "primary": None}
    games = np.asarray([row["key"]["match"] for row in records])
    target = np.asarray([row["target"] for row in records], dtype=float)
    prediction = np.asarray([row["predictions"][family] for row in records], dtype=float)
    matches = sorted(set(games.tolist()))
    weights = np.empty(len(records))
    error = abs(target - prediction) if task.kind == "income" else (target - prediction) ** 2
    by_match = {}
    for match in matches:
        mask = games == match
        weights[mask] = 1 / (len(matches) * int(mask.sum()))
        by_match[str(match)] = {"samples": int(mask.sum()), "primary": float(error[mask].mean())}
    primary = float(np.mean([row["primary"] for row in by_match.values()]))
    result = {
        "samples": len(records),
        "matches": len(matches),
        "by_match": by_match,
        "primary": primary,
        "weighting": "equal_matches; equal_cases_within_match",
    }
    if task.kind == "income":
        return {
            **result,
            "mae": primary,
            "p90_absolute_error": _weighted_quantile(error, weights, 0.9),
            "p90_definition": "match_weighted_empirical_inverse_cdf",
        }
    clipped = np.clip(prediction, 1e-12, 1 - 1e-12)
    loss = -(target * np.log(clipped) + (1 - target) * np.log1p(-clipped))
    assignments = np.minimum((prediction * 5).astype(int), 4)
    calibration, ece = [], 0.0
    for index in range(5):
        mask = assignments == index
        weight = float(weights[mask].sum())
        predicted = float(np.average(prediction[mask], weights=weights[mask])) if weight else None
        observed = float(np.average(target[mask], weights=weights[mask])) if weight else None
        if weight:
            ece += weight * abs(predicted - observed)
        calibration.append(
            {
                "lower": index / 5,
                "upper": (index + 1) / 5,
                "upper_inclusive": index == 4,
                "samples": int(mask.sum()),
                "match_weight": weight,
                "predicted": predicted,
                "observed": observed,
            }
        )
    return {
        **result,
        "brier": primary,
        "log_loss": float(np.sum(weights * loss)),
        "ece": float(ece),
        "calibration": calibration,
    }


def compare(
    records,
    task,
    candidate,
    *,
    fit_eligible=True,
    complete=True,
    seed=SEED,
    bootstrap_replicates=BOOTSTRAPS,
    synthetic=False,
):
    """Apply fixed gates; positive delta is worse than the mean baseline."""
    if candidate not in ("tree", "sequence"):
        raise ValueError("Only tree or sequence can be a new candidate")
    if type(seed) is not int or seed < 0:
        raise ValueError("Invalid bootstrap seed")
    if type(bootstrap_replicates) is not int or bootstrap_replicates < 1:
        raise ValueError("Invalid bootstrap replicate count")
    if not synthetic and (bootstrap_replicates != BOOTSTRAPS or seed != SEED):
        raise ValueError("Registered evaluation requires 5000 replicates and seed 191")
    records = sorted(
        records, key=lambda row: tuple(row["key"][field] for field in ("match", "hero", "t"))
    )
    _validate_records(records, task, ("mean", candidate))
    baseline, proposed = metrics(records, task, "mean"), metrics(records, task, candidate)
    coverage = support(records, task)
    reasons = list(coverage["reasons"])
    if task.name not in PRIMARY_TASKS:
        reasons.append("diagnostic_task_only")
    if synthetic:
        reasons.append("synthetic_only")
    if not complete:
        reasons.append("incomplete_five_fold_or_evaluation_predictions")
    if not fit_eligible:
        reasons.append("candidate_fit_not_eligible")
    matches = sorted(baseline["by_match"], key=int)
    delta = relative = upper = None
    if matches:
        differences = np.asarray(
            [
                proposed["by_match"][match]["primary"] - baseline["by_match"][match]["primary"]
                for match in matches
            ]
        )
        delta = float(differences.mean())
        rng = np.random.default_rng(seed)
        samples = rng.integers(len(matches), size=(bootstrap_replicates, len(matches)))
        upper = float(np.quantile(differences[samples].mean(axis=1), 1 - ALPHA))
        if baseline["primary"] > 0:
            relative = (baseline["primary"] - proposed["primary"]) / baseline["primary"]
        else:
            reasons.append("zero_baseline_error")
        if relative is None or relative < 0.05:
            reasons.append("relative_improvement_below_5_percent")
        if upper >= 0:
            reasons.append("bonferroni_upper_bound_not_below_zero")
        secondary = ("p90_absolute_error",) if task.kind == "income" else ("log_loss", "ece")
        for name in secondary:
            if proposed[name] > baseline[name]:
                reasons.append(f"secondary_regression:{name}")
    else:
        reasons.append("no_evaluable_cases")
    return {
        "candidate": candidate,
        "baseline": "mean",
        "metric": "mae" if task.kind == "income" else "brier",
        "candidate_metrics": proposed,
        "baseline_metrics": baseline,
        "support": coverage,
        "paired": {
            "delta": delta,
            "definition": "candidate_minus_baseline",
            "relative_improvement": relative,
            "upper_one_sided_bound": upper,
            "alpha": ALPHA,
            "family_alpha": 0.05,
            "primary_comparisons": 3,
            "bootstrap_replicates": bootstrap_replicates,
            "seed": seed,
            "unit": "match",
        },
        "eligible": not reasons,
        "reasons": reasons,
        "causal_effect_verified": False,
        "action_recommendation_verified": False,
    }
