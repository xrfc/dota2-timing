"""Whole-match out-of-fold comparisons on the same decision-time lane-creep candidates."""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from statistics import mean

FEATURE_GROUPS = {
    "v1": ("hp_fraction",),
    "v2": ("loss15", "loss30", "hits30", "since_hit"),
    "v3": ("incoming", "arriving15", "windups", "own_flight"),
    "v4": ("damage_min", "damage_max", "attack_interval", "armor", "distance"),
    "v5": ("deny_near", "deny_in_range", "own_in_range", "cooldown"),
    "v6": ("enter_s", "exit_s", "window_s", "ready_in_window"),
}
FEATURES = tuple(f for group in FEATURE_GROUPS.values() for f in group)
HP_BOUNDS = (0.125, 0.25, 0.5, 1.0)
TASKS = ("death", "hp", "lh9", "lh15", "lh30")
SLICES = ("all", "melee", "ranged", "unknown")
TREE_SETTINGS = {"max_depth": 4, "min_samples_leaf": 64, "random_state": 0}
SCHEMA = "carry-timing-tree-models/1"


@cache
def _numpy():
    # The core package can import this module without installing its optional data dependencies.
    import numpy

    return numpy


def _versions(task):
    return ("v5", "v6") if task.startswith("lh") else ("v2", "v3", "v4", "v5")


def _names(task):
    return ("constant", "v1", "hp_tree", *_versions(task))


def _width(version):
    if version == "hp_tree":
        return 2
    count = 0
    for key, fields in FEATURE_GROUPS.items():
        count += len(fields)
        if key == version:
            return 2 * count
    raise ValueError("Unknown feature version")


def _digest(value):
    raw = json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


@dataclass
class _Game:
    matrix: object
    hp: object
    labels: dict
    ranged: object


def _prepare(games, *, with_labels=True):
    np = _numpy()
    if not isinstance(games, Mapping) or not games:
        raise ValueError("Provide a non-empty mapping from match ID to candidate rows")
    batches = {}
    for mid, rows in games.items():
        if type(mid) is not int or mid <= 0:
            raise ValueError("Invalid match ID")
        n = len(rows)
        matrix = np.empty((n, 2 * len(FEATURES)), dtype=np.float32)
        health = np.full(n, np.nan)
        forms = np.empty(n, dtype=np.int8)
        labels = {task: np.full(n, np.nan) for task in TASKS} if with_labels else {}
        seen = set()
        for i, row in enumerate(rows):
            if row["match_id"] != mid or type(row["match_id"]) is not int:
                raise ValueError("Candidate row belongs to another match")
            identity = (row["tick"], row["actor_id"], row["target_id"])
            if (
                type(identity[0]) is not int
                or identity[0] < 0
                or any(not isinstance(key, str) or not key for key in identity[1:])
                or identity in seen
            ):
                raise ValueError("Invalid or repeated decision-time candidate")
            seen.add(identity)
            form = row["ranged"]
            if form is not None and type(form) is not bool:
                raise ValueError("Attack form must be boolean or unknown")
            forms[i] = -1 if form is None else int(form)
            for col, name in enumerate(FEATURES):
                x = row["features"].get(name)
                if x is not None and (
                    type(x) not in (bool, float, int) or not math.isfinite(x) or abs(x) > 3.4e38
                ):
                    raise ValueError(f"Invalid decision-time feature {name}")
                # Paired columns retain the distinction between a missing measurement and zero.
                matrix[i, 2 * col] = x if x is not None else 0
                matrix[i, 2 * col + 1] = x is None
                if col == 0 and x is not None:
                    if not 0 < x <= 1:
                        raise ValueError("Anchor HP fraction must describe a living creep")
                    health[i] = x
            for task in labels:
                y = row["labels"][task]
                if y is None:
                    continue
                if (
                    type(y) not in (bool, float, int)
                    or not math.isfinite(y)
                    or not 0 <= y <= 1
                    or task != "hp"
                    and y not in (0, 1)
                ):
                    raise ValueError(f"Invalid outcome for {task}")
                labels[task][i] = y
        batches[mid] = _Game(matrix, health, labels, forms)
    return batches


def _tree(matrix, y, width, regression):
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    np = _numpy()
    x = matrix[:, :width]
    constructor = DecisionTreeRegressor if regression else DecisionTreeClassifier
    estimator = constructor(**TREE_SETTINGS).fit(x, y)
    nodes = estimator.tree_
    leaf_for_row = estimator.apply(x)
    values = [None] * nodes.node_count
    for leaf in np.unique(leaf_for_row):
        outcomes = y[leaf_for_row == leaf]
        values[leaf] = (
            float(np.median(outcomes))
            if regression
            else float((outcomes.sum() + 1) / (len(outcomes) + 2))
        )
    return {
        "feature": nodes.feature.tolist(),
        "threshold": nodes.threshold.tolist(),
        "left": nodes.children_left.tolist(),
        "right": nodes.children_right.tolist(),
        "leaf": values,
        "width": width,
    }


def _fit_task(matrix, hp, labels, task):
    np = _numpy()
    good = np.isfinite(labels) & np.isfinite(hp)
    y = labels[good]
    if not len(y):
        return {"trained": 0}
    x = matrix[good]
    regression = task == "hp"
    state = {
        "trained": len(y),
        "constant": float(np.median(y)) if regression else float((y.sum() + 1) / (len(y) + 2)),
    }
    if not regression:
        groups = np.searchsorted(HP_BOUNDS, hp[good], side="left")
        positive = np.bincount(groups, weights=y, minlength=len(HP_BOUNDS))
        totals = np.bincount(groups, minlength=len(HP_BOUNDS))
        state["v1"] = ((positive + 1) / (totals + 2)).tolist()
    for version in ("hp_tree", *_versions(task)):
        state[version] = _tree(x, y, _width(version), regression)
    return state


def _fit_games(batches, ids):
    np = _numpy()
    matrix = np.concatenate([batches[mid].matrix for mid in ids])
    hp = np.concatenate([batches[mid].hp for mid in ids])
    return {
        task: _fit_task(
            matrix, hp, np.concatenate([batches[mid].labels[task] for mid in ids]), task
        )
        for task in TASKS
    }


def _infer(tree, matrix):
    """Use the original float32 feature and float64 threshold comparison from sklearn."""
    np = _numpy()
    indices = np.zeros(len(matrix), dtype=np.intp)
    features = np.asarray(tree["feature"])
    thresholds = np.asarray(tree["threshold"])
    left, right = np.asarray(tree["left"]), np.asarray(tree["right"])
    for _ in range(TREE_SETTINGS["max_depth"]):
        active = np.flatnonzero(features[indices] >= 0)
        if not len(active):
            break
        nodes = indices[active]
        indices[active] = np.where(
            matrix[active, features[nodes]] <= thresholds[nodes], left[nodes], right[nodes]
        )
    if np.any(features[indices] >= 0):
        raise ValueError("Frozen tree exceeds registered depth")
    return np.asarray(tree["leaf"], dtype=float)[indices]


def _predictions(state, game, task):
    np = _numpy()
    result = {}
    if state["trained"]:
        result["constant"] = np.full(len(game.hp), state["constant"])
        if task != "hp":
            # Missing anchor HP excludes a row from common evaluation support.
            indices = np.searchsorted(HP_BOUNDS, np.nan_to_num(game.hp), side="left")
            result["v1"] = np.asarray(state["v1"])[indices]
        for key in ("hp_tree", *_versions(task)):
            result[key] = _infer(state[key], game.matrix)
    if task == "hp":
        result["v1"] = game.hp
    return result


def _metrics(values, truth, task):
    np = _numpy()
    if task == "hp":
        return {"mae": float(np.mean(np.abs(values - truth)))}
    bucket = np.minimum((values * 5).astype(int), 4)
    residual = np.bincount(bucket, weights=values - truth, minlength=5)
    return {
        "brier": float(np.mean((values - truth) ** 2)),
        "ece": float(np.abs(residual).sum() / len(truth)),
    }


def _assess(model, game):
    np = _numpy()
    result = {}
    hp_known = np.isfinite(game.hp)
    slices = {
        "all": np.ones(len(game.hp), dtype=bool),
        "melee": game.ranged == 0,
        "ranged": game.ranged == 1,
        "unknown": game.ranged == -1,
    }
    for task in TASKS:
        labels = game.labels[task]
        known = np.isfinite(labels)
        predictions = _predictions(model[task], game, task)
        result[task] = {}
        for slice_name, mask in slices.items():
            eligible = mask & hp_known & known
            y = labels[eligible]
            section = {
                "rows": int(mask.sum()),
                "known": int(np.count_nonzero(mask & known)),
                "unknown": int(np.count_nonzero(mask & ~known)),
                "missing_anchor_hp": int(np.count_nonzero(mask & ~hp_known)),
                "scorable": len(y),
                "models": {
                    k: _metrics(v[eligible], y, task) for k, v in predictions.items() if len(y)
                },
            }
            if task != "hp":
                section.update(
                    positive=int(np.count_nonzero(mask & (labels == 1))),
                    negative=int(np.count_nonzero(mask & (labels == 0))),
                )
            if task != "hp":
                section["scorable_positive"] = int(np.count_nonzero(eligible & (labels == 1)))
            if task == "lh15":
                died = mask & (game.labels["death"] == 1)
                section.update(
                    confirmed_deaths=int(np.count_nonzero(died)),
                    classifiable_deaths=int(np.count_nonzero(died & known)),
                    own_last_hits_among_deaths=int(np.count_nonzero(died & (labels == 1))),
                )
            result[task][slice_name] = section
    return result


def _report(by_match):
    summary = {}
    for task in TASKS:
        summary[task] = {}
        for sl in SLICES:
            cases = [v[task][sl] for v in by_match.values()]
            keys = [k for k in cases[0] if k != "models"]
            combined = {k: sum(c[k] for c in cases) for k in keys}
            combined["models"] = {}
            for name in _names(task):
                measured = [c["models"][name] for c in cases if name in c["models"]]
                metrics = ("mae",) if task == "hp" else ("brier", "ece")
                combined["models"][name] = {
                    "matches": len(measured),
                    **{k: mean(v[k] for v in measured) if measured else None for k in metrics},
                }
            summary[task][sl] = combined
    return {"summary": summary, "matches": {str(mid): v for mid, v in sorted(by_match.items())}}


def develop(games):
    """Return per-match cross-fitted scores and JSON-only models refitted on all development."""
    import sklearn

    batches = _prepare(games)
    ids = sorted(batches)
    if len(ids) < 2:
        raise ValueError("At least two development matches are required")
    n_folds = min(5, len(ids))
    fold = {mid: i % n_folds for i, mid in enumerate(ids)}
    evaluated = {}
    for i in range(n_folds):
        model = _fit_games(batches, [mid for mid in ids if fold[mid] != i])
        for mid in ids:
            if fold[mid] == i:
                evaluated[mid] = _assess(model, batches[mid])
    report = _report(evaluated)
    report.update(split="development", folds={str(mid): fold[mid] for mid in ids})
    frozen = {
        "schema": SCHEMA,
        "development_ids": ids,
        "feature_names": list(FEATURES),
        "hp_bounds": list(HP_BOUNDS),
        "tree_settings": dict(TREE_SETTINGS),
        "sklearn_version": sklearn.__version__,
        "numpy_version": _numpy().__version__,
        "tasks": _fit_games(batches, ids),
    }
    frozen["model_sha256"] = _digest(frozen)
    return report, frozen


def _check_frozen(frozen):
    payload = {k: v for k, v in frozen.items() if k != "model_sha256"}
    if (
        frozen.get("schema") != SCHEMA
        or frozen.get("model_sha256") != _digest(payload)
        or frozen.get("feature_names") != list(FEATURES)
        or frozen.get("hp_bounds") != list(HP_BOUNDS)
        or frozen.get("tree_settings") != TREE_SETTINGS
    ):
        raise ValueError("Incompatible or changed carry timing model")


def predict(frozen, rows):
    """Predict each decision-time candidate in input order using only its observed features.

    Each result maps task to registered model name to its probability or remaining HP fraction.
    A missing anchor HP or unavailable fitted model yields None under the same eligibility rule
    used in scoring. Last-hit horizons retain their separately trained, unadjusted estimates.
    """
    _check_frozen(frozen)
    if not rows:
        return []
    mid = rows[0]["match_id"]
    game = _prepare({mid: rows}, with_labels=False)[mid]
    results = [{} for _ in rows]
    hp_known = _numpy().isfinite(game.hp)
    for task in TASKS:
        values = _predictions(frozen["tasks"][task], game, task)
        for i, result in enumerate(results):
            result[task] = {
                key: float(values[key][i]) if hp_known[i] and key in values else None
                for key in _names(task)
            }
    return results


def validate(frozen, games):
    """Score new whole matches from the immutable JSON parameters; no training on these rows."""
    _check_frozen(frozen)
    if set(games).intersection(frozen["development_ids"]):
        raise ValueError("Validation contains a development match")
    batches = _prepare(games)
    report = _report({mid: _assess(frozen["tasks"], batches[mid]) for mid in sorted(batches)})
    report.update(split="validation", model_sha256=frozen["model_sha256"])
    return report


def _paired_contrast(rows, candidate, baseline, task, gate):
    metric = "mae" if task == "hp" else "brier"
    paired = []
    for mid, row in rows.items():
        estimates = row["models"]
        if candidate not in estimates or baseline not in estimates:
            continue
        new, old = estimates[candidate], estimates[baseline]
        gain = old[metric] - new[metric]
        supported = row["scorable"] >= gate["minimum_scored_rows_per_match"] and (
            task == "hp"
            or row["scorable_positive"] >= gate["minimum_positive_events_per_match_for_binary"]
        )
        paired.append(
            {
                "match_id": mid,
                "candidate": new[metric],
                "baseline": old[metric],
                "gain": gain,
                "won": gain > 0,
                "supported": supported,
                "ece_increase": None if task == "hp" else new["ece"] - old["ece"],
            }
        )
    measurable = len(paired)
    wins = sum(r["won"] for r in paired)
    return {
        "candidate": candidate,
        "baseline": baseline,
        "metric": metric,
        "matches": measurable,
        "supported_matches": sum(r["supported"] for r in paired),
        "candidate_mean": mean(r["candidate"] for r in paired) if paired else None,
        "baseline_mean": mean(r["baseline"] for r in paired) if paired else None,
        "mean_gain": mean(r["gain"] for r in paired) if paired else None,
        "wins": wins,
        "win_fraction": wins / measurable if measurable else None,
        "mean_ece_increase": mean(r["ece_increase"] for r in paired)
        if paired and task != "hp"
        else None,
        "per_match": paired,
    }


def _lh15_support(section):
    n, positive, unknown = section["rows"], section["positive"], section["unknown"]
    died, assigned = section["confirmed_deaths"], section["classifiable_deaths"]
    own = section["own_last_hits_among_deaths"]
    return {
        "confirmed_deaths": died,
        "classifiable_deaths": assigned,
        "classifiable_death_fraction": assigned / died if died else None,
        "own_rate_bounds_all": [positive / n, (positive + unknown) / n] if n else None,
        "own_rate_bounds_among_confirmed_deaths": [own / died, (own + died - assigned) / died]
        if died
        else None,
    }


def compare(report, gate):
    """Apply the registered engineering gates to paired per-match metrics without refitting.

    Every measurable match contributes to average gains, ECE differences and win fractions.
    Sample-size/positive-count floors affect support counts only. LH15 credit coverage pools
    confirmed half-second deaths across the partition; per-match support remains inspectable.
    """
    split = report["split"]
    if split not in ("development", "validation"):
        raise ValueError("A scored development or validation partition is required")
    required = gate[f"minimum_supported_{split}_matches"]
    lh15 = {
        **_lh15_support(report["summary"]["lh15"]["all"]),
        "per_match": {mid: _lh15_support(r["lh15"]["all"]) for mid, r in report["matches"].items()},
    }
    primary = {}
    secondary = {}
    for task in TASKS:
        by_slice = {s: {mid: r[task][s] for mid, r in report["matches"].items()} for s in SLICES}
        if task in ("death", "hp", "lh15"):
            candidate = "v6" if task == "lh15" else "v5"
            baselines = ("v5", "hp_tree") if task == "lh15" else ("hp_tree",)
            primary[task] = {}
            for base in baselines:
                result = _paired_contrast(by_slice["all"], candidate, base, task, gate)
                sufficient = result["supported_matches"] >= required
                if task == "lh15":
                    frac = lh15["classifiable_death_fraction"]
                    sufficient = (
                        sufficient
                        and frac is not None
                        and frac >= gate["minimum_fraction_of_classifiable_deaths_for_lh15"]
                    )
                gain_floor = gate[
                    "minimum_macro_hp_mae_reduction"
                    if task == "hp"
                    else "minimum_macro_brier_reduction"
                ]
                improved = (
                    result["matches"] > 0
                    and result["mean_gain"] >= gain_floor
                    and result["win_fraction"] >= gate["minimum_fraction_of_match_wins"]
                    and (
                        task == "hp"
                        or result["mean_ece_increase"] <= gate["maximum_macro_ece_increase"]
                    )
                )
                primary[task][base] = {
                    **result,
                    "support_pass": sufficient,
                    "performance_pass": improved,
                    "status": (
                        "insufficient_support"
                        if not sufficient
                        else "passed"
                        if improved
                        else "not_passed"
                    ),
                }
        secondary[task] = {}
        for s, rows in by_slice.items():
            comparisons = {}
            # No LH V2–V4 candidates were specified. For LH V5 its previous comparator is V1.
            previous = "v1"
            for v in ("v1", *_versions(task)):
                refs = ("constant",) if v == "v1" else dict.fromkeys((previous, "v1", "hp_tree"))
                for base in refs:
                    c = _paired_contrast(rows, v, base, task, gate)
                    # Per-match raw scores are already in the source report.
                    comparisons[f"{v}_vs_{base}"] = {k: x for k, x in c.items() if k != "per_match"}
                previous = v
            secondary[task][s] = comparisons
    return {
        "schema": "carry-timing-comparison/1",
        "split": split,
        "required_supported_matches": required,
        "primary": primary,
        "all_primary_pass": all(
            c["status"] == "passed" for t in primary.values() for c in t.values()
        ),
        "lh15_credit": lh15,
        "descriptive": secondary,
    }
