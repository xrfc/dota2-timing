"""Paired, out-of-fold lane forecast scores. All gains favor the candidate when positive."""

import math
from collections import Counter, defaultdict
from statistics import fmean

import numpy as np

_MODELS = ("baseline", "candidate")
_FOLDS = range(5)
_METRICS = ("accuracy", "brier")
_EPS = 1e-12


def _inputs(records, classes):
    if type(classes) is not int or classes not in (2, 3):
        raise ValueError("Expected two or three classes")
    folds = {}
    rows = []
    for r in records:
        mid, fold, y = r["match"], r["fold"], r["observed"]
        if type(mid) is not int or mid <= 0 or type(fold) is not int or fold not in _FOLDS:
            raise ValueError("Invalid match identity or fold")
        if folds.setdefault(mid, fold) != fold:
            raise ValueError("Same match in multiple folds")
        if type(y) is not int or y not in range(classes):
            raise ValueError("Expected known labels in the common scoring set")
        for key in _MODELS:
            p = r[key]
            if (
                not isinstance(p, (tuple, list))
                or len(p) != classes
                or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in p)
                or not math.isclose(math.fsum(p), 1, rel_tol=0, abs_tol=1e-9)
            ):
                raise ValueError("Invalid class probability vector")
        rows.append((mid, fold, y, tuple(r["baseline"]), tuple(r["candidate"])))
    # Bootstrap identities and floating-point reductions must not depend on input order.
    return sorted(rows)


def _mean(values):
    return fmean(values) if values else None


def _ratio(num, den):
    return num / den if den else None


def _decision(y, p):
    # The first maximum wins ties. Binary Brier counts the class-1 error once.
    label = max(range(len(p)), key=p.__getitem__)
    brier = (p[1] - y) ** 2 if len(p) == 2 else sum((v - (i == y)) ** 2 for i, v in enumerate(p))
    return label, brier


def _paired(a, b):
    if a:
        return "both_correct" if b else "broken"
    return "fixed" if b else "both_wrong"


def _pairs(counts):
    return {k: counts[k] for k in ("fixed", "broken", "both_correct", "both_wrong")}


def _games(rows):
    games = defaultdict(list)
    for mid, fold, y, a, b in rows:
        games[mid, fold].append((y, _decision(y, a), _decision(y, b)))
    results = []
    for (mid, fold), items in games.items():
        n = len(items)
        pairs = Counter(_paired(a == y, b == y) for y, (a, _), (b, _) in items)
        results.append(
            {
                "match": mid,
                "fold": fold,
                "rows": n,
                "paired": _pairs(pairs),
                "baseline": {
                    "accuracy": (pairs["both_correct"] + pairs["broken"]) / n,
                    "brier": fmean(a for _, (_, a), _ in items),
                },
                "candidate": {
                    "accuracy": (pairs["both_correct"] + pairs["fixed"]) / n,
                    "brier": fmean(b for _, _, (_, b) in items),
                },
                "accuracy_gain": (pairs["fixed"] - pairs["broken"]) / n,
                "brier_gain": fmean(a - b for _, (_, a), (_, b) in items),
            }
        )
    return results


def per_match(records, *, classes):
    """Return match-level rates and paired verdict counts, sorted by match ID."""
    return _games(_inputs(records, classes))


def _calibration(cells, event, matches, rows):
    """Five bins on [0, 1]. Weights give each game equal total mass."""
    bins = []
    ece = micro = 0.0
    for i, cell in enumerate(cells):
        mass = math.fsum(w for w, _, _ in cell)
        forecast = math.fsum(w * p for w, p, _ in cell)
        actual = math.fsum(w * y for w, _, y in cell)
        ece += abs(forecast - actual)
        micro += abs(math.fsum(p - y for _, p, y in cell))
        bins.append(
            {
                "lower": i / 5,
                "upper": (i + 1) / 5,
                "rows": len(cell),
                "match_weight": _ratio(mass, matches),
                "predicted": _ratio(forecast, mass),
                "observed": _ratio(actual, mass),
            }
        )
    return {
        "target": "top_label" if event is None else event,
        "bins": bins,
        "ece": _ratio(ece, matches),
        "micro_ece": _ratio(micro, rows),
    }


def _event(matrix, event, matches):
    if event is None:
        return None
    tp = matrix[event][event]
    fp = sum(row[event] for row in matrix) - tp
    fn = sum(matrix[event]) - tp
    tn = sum(map(sum, matrix)) - tp - fp - fn
    return {
        "index": event,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "recall": _ratio(tp, tp + fn),
        "precision": _ratio(tp, tp + fp),
        "false_positive_rate": _ratio(fp, fp + tn),
        "false_alarms_per_match": _ratio(fp, matches),
    }


def _model(key, rows, games, classes, event):
    matrix = [[0] * classes for _ in range(classes)]
    cells = [[] for _ in range(5)]
    weights = {g["match"]: 1 / g["rows"] for g in games}
    index = _MODELS.index(key)
    target = 1 if classes == 2 and event is None else event
    for mid, _, y, *predictions in rows:
        p = predictions[index]
        label = max(range(classes), key=p.__getitem__)
        matrix[y][label] += 1
        k = label if target is None else target
        cells[min(int(p[k] * 5), 4)].append((weights[mid], p[k], y == k))
    return {
        "micro": {
            m: _ratio(math.fsum(g[key][m] * g["rows"] for g in games), len(rows)) for m in _METRICS
        },
        "macro": {m: _mean([g[key][m] for g in games]) for m in _METRICS},
        "confusion": matrix,
        "calibration": _calibration(cells, target, len(games), len(rows)),
        "event": _event(matrix, event, len(games)),
    }


def _fold(games, fold):
    subset = [g for g in games if g["fold"] == fold]
    return {
        "fold": fold,
        "matches": len(subset),
        "rows": sum(g["rows"] for g in subset),
        **{f"{m}_gain": _mean([g[f"{m}_gain"] for g in subset]) for m in _METRICS},
    }


def _intervals(games, draws, seed):
    if len(games) < 2:
        return dict.fromkeys(_METRICS)
    # One paired draw per game, carrying both forecasts and every correlated window.
    rng = np.random.default_rng(seed)
    indices = rng.integers(len(games), size=(draws, len(games)))
    intervals = {}
    for m in _METRICS:
        gain = np.asarray([g[f"{m}_gain"] for g in games])
        means = gain[indices].mean(axis=1)
        intervals[m] = np.quantile(means, [0.025, 0.975]).tolist()
    return intervals


def compare(records, *, classes, event=None, draws=2000, seed=742):
    """Compare both forecasts on common known rows. Confusion rows are observed labels.

    For binary forecasts calibration uses the requested event, defaulting to class 1.
    With multiple classes and no event, calibration measures top-label correctness.
    The bootstrap resamples held-out game differences without refitting the forecasts.
    """
    rows = _inputs(records, classes)
    if event is not None and (type(event) is not int or event not in range(classes)):
        raise ValueError("Invalid event index")
    if type(draws) is not int or draws < 1 or type(seed) is not int or seed < 0:
        raise ValueError("Invalid bootstrap parameters")
    games = _games(rows)
    models = {k: _model(k, rows, games, classes, event) for k in _MODELS}
    paired = Counter()
    for g in games:
        paired.update(g["paired"])
    gain = {m: _mean([g[f"{m}_gain"] for g in games]) for m in _METRICS}
    gain["micro_accuracy"] = _ratio(paired["fixed"] - paired["broken"], len(rows))
    gain["relative_brier"] = _ratio(gain["brier"], models["baseline"]["macro"]["brier"])
    folds = [_fold(games, f) for f in _FOLDS]
    wins = {m: sum(f["matches"] > 0 and f[f"{m}_gain"] > _EPS for f in folds) for m in _METRICS}
    ci = _intervals(games, draws, seed)
    complete = all(f["matches"] for f in folds)
    gates = {m: complete and wins[m] >= 4 and ci[m][0] > _EPS for m in _METRICS}
    gates["accuracy"] = (
        gates["accuracy"] and gain["accuracy"] >= 0.02 - _EPS and gain["micro_accuracy"] >= 0
    )
    gates["brier"] = (
        gates["brier"]
        and gain["relative_brier"] is not None
        and gain["relative_brier"] >= 0.05 - _EPS
    )
    return {
        "rows": len(rows),
        "matches": len(games),
        "paired": _pairs(paired),
        **models,
        "gain": gain,
        "ci95": ci,
        "folds": folds,
        "wins": wins,
        "gates": gates,
    }
