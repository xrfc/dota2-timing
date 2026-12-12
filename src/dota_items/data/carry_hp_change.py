"""Half-second remaining HP from a tree fitted to signed change on the existing V5 inputs."""

import math
from statistics import mean

from dota_items.data.carry_timing_models import FEATURE_GROUPS, _digest, _numpy

SCHEMA = "carry-half-second-hp-change/1"
FEATURE_NAMES = tuple(
    name for version in ("v1", "v2", "v3", "v4", "v5") for name in FEATURE_GROUPS[version]
)
SETTINGS = {"criterion": "squared_error", "max_depth": 6, "min_samples_leaf": 64, "random_state": 0}
SLICES = ("all", "melee", "ranged", "unknown", "low_hp", "changed_hp")
MODELS = ("current", "v5", "hp_change")
BASELINES = ("current", "v5")


def _fraction(value, *, anchor=False):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("HP fraction must be a finite number between zero and one")
    if anchor and value == 0:
        raise ValueError("Anchor HP must describe a living target")
    return value


def _matrix(rows):
    """Use the V5 float32 [value, is_missing] layout without reading other row fields."""
    np = _numpy()
    x = np.zeros((len(rows), len(FEATURE_NAMES) * 2), dtype=np.float32)
    for i, row in enumerate(rows):
        fields = row["features"]
        for j, name in enumerate(FEATURE_NAMES):
            value = fields.get(name)
            if value is None:
                x[i, 2 * j + 1] = 1
            else:
                if (
                    type(value) not in (int, float, bool)
                    or not math.isfinite(value)
                    or abs(value) > 3.4e38
                ):
                    raise ValueError(f"Invalid decision-time feature {name}")
                x[i, 2 * j] = value
    return x


def fit(games):
    """Fit on the supplied development matches and return JSON-compatible parameters."""
    from sklearn import __version__ as sklearn_version
    from sklearn.tree import DecisionTreeRegressor

    if not games or any(type(mid) is not int or mid <= 0 for mid in games):
        raise ValueError("Expected positive development match IDs")
    np = _numpy()
    ids = sorted(games)
    used, changes = [], []
    for mid in ids:
        for row in games[mid]:
            if row.get("match_id", mid) != mid:
                raise ValueError("A training row belongs to another game")
            hp = _fraction(row["features"].get("hp_fraction"), anchor=True)
            future = _fraction(row["labels"]["hp"])
            if hp is not None and future is not None:
                used.append(row)
                changes.append(future - hp)
    tree = None
    if used:
        x = _matrix(used)
        y = np.asarray(changes, dtype=np.float64)
        estimator = DecisionTreeRegressor(**SETTINGS).fit(x, y)
        nodes = estimator.tree_
        assignments = estimator.apply(x)
        medians = [None] * nodes.node_count
        for node in np.unique(assignments):
            medians[node] = float(np.median(y[assignments == node]))
        tree = {
            "feature": nodes.feature.tolist(),
            "threshold": nodes.threshold.tolist(),
            "left": nodes.children_left.tolist(),
            "right": nodes.children_right.tolist(),
            "median_change": medians,
        }
    frozen = {
        "schema": SCHEMA,
        "development_ids": ids,
        "settings": dict(SETTINGS),
        "feature_names": list(FEATURE_NAMES),
        "feature_encoding": "float32_value_missing_pairs",
        "trained": len(used),
        "sklearn_version": sklearn_version,
        "tree": tree,
    }
    frozen["model_sha256"] = _digest(frozen)
    return frozen


def predict(frozen, rows):
    """Predict remaining HP in the supplied row order using only the anchor features."""
    if (
        frozen.get("schema") != SCHEMA
        or frozen.get("feature_names") != list(FEATURE_NAMES)
        or frozen.get("settings") != SETTINGS
        or frozen.get("model_sha256")
        != _digest({k: v for k, v in frozen.items() if k != "model_sha256"})
    ):
        raise ValueError("Incompatible or changed HP-change model")
    anchors = [_fraction(r["features"].get("hp_fraction"), anchor=True) for r in rows]
    tree = frozen["tree"]
    if not rows or tree is None:
        return [None] * len(rows)
    np = _numpy()
    x = _matrix(rows)
    indices = np.zeros(len(rows), dtype=np.intp)
    features = np.asarray(tree["feature"])
    threshold = np.asarray(tree["threshold"], dtype=np.float64)
    left, right = np.asarray(tree["left"]), np.asarray(tree["right"])
    for _ in range(SETTINGS["max_depth"]):
        active = np.flatnonzero(features[indices] >= 0)
        if not len(active):
            break
        nodes = indices[active]
        indices[active] = np.where(
            x[active, features[nodes]] <= threshold[nodes], left[nodes], right[nodes]
        )
    if np.any(features[indices] >= 0):
        raise ValueError("Frozen HP-change tree exceeds registered depth")
    medians = tree["median_change"]
    return [
        None if baseline is None else min(1.0, max(0.0, baseline + medians[node]))
        for baseline, node in zip(anchors, indices, strict=True)
    ]


def _compare(candidate, baseline):
    return "win" if candidate < baseline else "loss" if candidate > baseline else "tie"


def _section(rows, known, anchor, v5, predictions, selected):
    np = _numpy()
    common = selected & known & np.isfinite(anchor) & np.isfinite(v5) & np.isfinite(predictions)
    n = int(np.count_nonzero(selected))
    scored = int(np.count_nonzero(common))
    models, wins = {}, {}
    residuals = {}
    for key, values in zip(MODELS, (anchor, v5, predictions), strict=True):
        differences = values[common] - rows[common]
        residuals[key] = np.abs(differences)
        models[key] = {
            "mae": float(residuals[key].mean()) if scored else None,
            "bias": float(differences.mean()) if scored else None,
        }
    for key in BASELINES:
        candidate, base = residuals["hp_change"], residuals[key]
        wins[key] = {
            "win": int((candidate < base).sum()),
            "tie": int((candidate == base).sum()),
            "loss": int((candidate > base).sum()),
        }
    return {
        "rows": n,
        "known": int((selected & known).sum()),
        "scorable": scored,
        "coverage": scored / n if n else None,
        "models": models,
        "wins": wins,
    }


def summarize(rows, predictions, hp_predictions):
    """Compare all three predictions on identical labeled rows in a single match.

    Bias is prediction minus future HP. `changed_hp` conditions on a measured future
    change and is a diagnostic, not a selectable decision-time population.
    """
    if len(rows) != len(predictions) or len(rows) != len(hp_predictions):
        raise ValueError("Wrong number of predictions for the candidate rows")
    if len({r["match_id"] for r in rows}) > 1:
        raise ValueError("Supply rows from a single game")
    np = _numpy()
    y = np.asarray([_fraction(r["labels"]["hp"]) for r in rows], dtype=float)
    hp = np.asarray(
        [_fraction(r["features"].get("hp_fraction"), anchor=True) for r in rows], dtype=float
    )
    v5 = np.asarray([_fraction(p["hp"]["v5"]) for p in predictions], dtype=float)
    candidate = np.asarray([_fraction(v) for v in hp_predictions], dtype=float)
    known = np.isfinite(y)
    form = np.array([r["ranged"] for r in rows], dtype=object)
    if any(v is not None and type(v) is not bool for v in form):
        raise ValueError("Unknown attack form")
    selections = {
        "all": np.ones(len(rows), dtype=bool),
        "melee": np.asarray([v is False for v in form], dtype=bool),
        "ranged": np.asarray([v is True for v in form], dtype=bool),
        "unknown": np.asarray([v is None for v in form], dtype=bool),
        "low_hp": hp <= 0.25,
        "changed_hp": known & np.isfinite(hp) & (hp != y),
    }
    return {k: _section(y, known, hp, v5, candidate, mask) for k, mask in selections.items()}


def macro(by_match):
    """Return equally weighted per-game errors and counts of games won on common support."""
    result = {}
    for key in SLICES:
        slices = [report[key] for report in by_match.values()]
        scored = [s for s in slices if s["scorable"]]
        totals = {field: sum(s[field] for s in slices) for field in ("rows", "known", "scorable")}
        wins = {}
        for base in BASELINES:
            w = dict(win=0, tie=0, loss=0)
            for s in scored:
                w[_compare(s["models"]["hp_change"]["mae"], s["models"][base]["mae"])] += 1
            wins[base] = w
        result[key] = {
            **totals,
            "matches": len(scored),
            "total_matches": len(slices),
            "coverage": totals["scorable"] / totals["rows"] if totals["rows"] else None,
            "models": {
                model: {
                    metric: mean(s["models"][model][metric] for s in scored) if scored else None
                    for metric in ("mae", "bias")
                }
                for model in MODELS
            },
            "wins": wins,
        }
    return result
