"""Fixed tabular ladder and inner-fold controls for retrospective lane forecasts."""

from collections import Counter, defaultdict
from statistics import fmean

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from . import lane_forecast_warnings as warnings

BLOCKS = ("state", "composition", "history", "hero", "mechanism")
FIXED = dict(meeting=0, access=1, farm=1, pressure=0, partner_alive=1, self_alive=1, separation=0)
EVENTS = {"self_alive", "partner_alive", "access"}
WARN = ("shrunk", "lr_mechanism")
PRIMARY = "lr_mechanism"


def partition(matches):
    if (
        len(set(matches)) != len(matches)
        or len(matches) < 5
        or any(type(mid) is not int or mid <= 0 for mid in matches)
    ):
        raise ValueError("Invalid match roster")
    return {mid: i % 5 for i, mid in enumerate(sorted(matches))}


def _hot(value, k):
    if type(value) is not int or value not in range(k):
        raise ValueError("Invalid class")
    return [int(i == value) for i in range(k)]


def _band(row):
    return row["team"], row["t"] // 200


def _simple(task, train, test, k):
    counts = Counter(r["observed"] for r in train)
    prevalence = [counts[c] / len(train) for c in range(k)]
    local = defaultdict(Counter)
    for row in train:
        local[_band(row)][row["observed"]] += 1
    for row in test:
        cell = local[_band(row)]
        prior = [(cell[c] + 20 * p) / (cell.total() + 20) for c, p in enumerate(prevalence)]
        yield {
            "fixed": _hot(FIXED[task], k),
            "legacy": _hot(row["expected"], k),
            "frequency": prevalence,
            "shrunk": prior,
            **{name: _hot(y, k) for name, y in sorted(row["guesses"].items())},
        }


def _matrix(train, test, stop):
    # Derive schema from the training fold, including missingness indicators
    # for each declared input. No imputation across a fold boundary.
    columns = [
        (group, name) for group in BLOCKS[:stop] for name in sorted(train[0]["features"][group])
    ]

    def build(rows):
        return np.array(
            [[r["features"][g][name] for g, name in columns] for r in rows], dtype=np.float64
        )

    x, z = build(train), build(test)
    if not columns or np.isinf(x).any() or np.isinf(z).any():
        raise ValueError("Invalid feature matrix")
    available = ~np.isnan(x).all(axis=0)
    x, z = x[:, available], z[:, available]
    med = np.nanmedian(x, axis=0) if x.shape[1] else np.zeros(0)

    def fill(values):
        missing = np.isnan(values)
        return np.column_stack((np.where(missing, med, values), missing))

    return fill(x), fill(z)


def _hinges(x, z):
    # One additive linear spline per continuous input. Repeated knots must
    # not change the effective L2 penalty on binary indicators.
    knots = [
        (j, q)
        for j, col in enumerate(x.T)
        if len(np.unique(col)) > 2
        for q in np.unique(np.quantile(col, [0.25, 0.5, 0.75]))
        if col.min() < q < col.max()
    ]

    def expand(a):
        return np.column_stack([a] + [np.maximum(0, a[:, j] - q) for j, q in knots])

    return expand(x), expand(z)


def _fit(x, z, y, k, method):
    if not x.shape[1] or len(set(y)) == 1:
        return [(np.bincount(y, minlength=k) / len(y)).tolist()] * len(z)
    if method == "tree":
        model = HistGradientBoostingClassifier(
            max_iter=40,
            max_leaf_nodes=7,
            min_samples_leaf=20,
            learning_rate=0.07,
            l2_regularization=1,
            early_stopping=False,
            random_state=742,
        )
    else:
        if method == "additive":
            x, z = _hinges(x, z)
        scaler = StandardScaler().fit(x)
        x, z = scaler.transform(x), scaler.transform(z)
        model = LogisticRegression(max_iter=2000)  # default L2 strength 1 (C=1)
    model.fit(x, y)
    probabilities = np.zeros((len(z), k))
    probabilities[:, model.classes_] = model.predict_proba(z)
    return probabilities.tolist()


def _learn(train, test, k, *, warn_only=False):
    y = [r["observed"] for r in train]
    for i, block in enumerate(BLOCKS, 1):
        if warn_only and block != "mechanism":
            continue
        x, z = _matrix(train, test, i)
        yield "lr_" + block, _fit(x, z, y, k, "lr")
        if not warn_only and block in ("hero", "mechanism"):
            for method in ("additive", "tree"):
                yield method + "_" + block, _fit(x, z, y, k, method)


def _score(p, y):
    loss = (p[1] - y) ** 2 if len(p) == 2 else sum((v - (i == y)) ** 2 for i, v in enumerate(p))
    return int(p.index(max(p)) == y), loss


def _alert(row, p):
    return {"match": row["match"], "observed": row["observed"], "probability": p[0]}


def _choose(task, rows, k):
    values = defaultdict(lambda: defaultdict(list))
    alarms = defaultdict(list)
    for fold in sorted({r["fold"] for r in rows}):
        train = [r for r in rows if r["fold"] != fold]
        val = [r for r in rows if r["fold"] == fold]
        for r, ps in zip(val, _simple(task, train, val, k), strict=True):
            for name, p in ps.items():
                values[name][r["match"]].append(_score(p, r["observed"]))
            if task in EVENTS:
                alarms["shrunk"].append(_alert(r, ps["shrunk"]))
        if task in EVENTS:
            for name, probs in _learn(train, val, k, warn_only=True):
                alarms[name].extend(_alert(r, p) for r, p in zip(val, probs, strict=True))
    macro = {
        name: {
            metric: fmean(fmean(v[j] for v in group) for group in games.values())
            for j, metric in enumerate(("accuracy", "brier"))
        }
        for name, games in values.items()
    }
    return {
        "inner_macro": macro,
        "accuracy": max(macro, key=lambda n: macro[n]["accuracy"]),
        "brier": min(macro, key=lambda n: macro[n]["brier"]),
        "thresholds": {name: warnings.threshold(group) for name, group in alarms.items()},
    }


def predict_oof(task, rows, matches):
    """One target. All rows must already be in the original common scoring mask."""
    roster = partition(matches)
    k = 3 if task == "meeting" else 2
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate decision")
    ordered = sorted(rows, key=lambda r: r["id"])
    grouped = []
    for r in ordered:
        _hot(r["observed"], k)
        _hot(r["expected"], k)
        if (
            type(r["match"]) is not int
            or type(r["team"]) is not int
            or type(r["t"]) is not int
            or r["match"] not in roster
            or r["team"] not in (2, 3)
            or not 0 <= r["t"] < 600
        ):
            raise ValueError("Unregistered match or anchor")
        if (
            not set(r["guesses"]).issubset(
                {"mechanism", "hold", "trend", "reach", "static", "motion"}
            )
            or set(r["guesses"]) != set(ordered[0]["guesses"])
            or any(set(r["features"][g]) != set(ordered[0]["features"][g]) for g in BLOCKS)
        ):
            raise ValueError("Inconsistent feature or forecast schema")
        grouped.append({**r, "fold": roster[r["match"]]})
    if len({r["fold"] for r in grouped}) < 3:
        raise ValueError("Insufficient distinct folds for nested validation")
    choices, forecasts = [], []
    with threadpool_limits(limits=1):
        for fold in range(5):
            train = [r for r in grouped if r["fold"] != fold]
            test = [r for r in grouped if r["fold"] == fold]
            if not test:
                continue
            inner = _choose(task, train, k)
            choices.append(
                {
                    "fold": fold,
                    "train_matches": len({r["match"] for r in train}),
                    "train_counts": [sum(r["observed"] == c for r in train) for c in range(k)],
                    **inner,
                }
            )
            simple = list(_simple(task, train, test, k))
            learned = dict(_learn(train, test, k))
            for i, (r, ps) in enumerate(zip(test, simple, strict=True)):
                forecasts.append(
                    {
                        **{key: r[key] for key in ("id", "match", "fold", "team", "t", "observed")},
                        "thresholds": inner["thresholds"],
                        "scores": {
                            **ps,
                            "simple_accuracy": ps[inner["accuracy"]],
                            "simple_brier": ps[inner["brier"]],
                            **{name: p[i] for name, p in learned.items()},
                        },
                    }
                )
    return choices, forecasts
