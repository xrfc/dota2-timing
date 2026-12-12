"""Class-0 warnings at a fixed budget of one false alarm per ten scored games."""

from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter

import numpy as np

_GAMES_PER_FALSE_ALARM = 10
_RATES = ("recall", "precision", "false_alarms_per_match")


def _probability(value):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError("Expected a probability in [0, 1]")
    return float(value)


def _validate(row):
    if type(row["match"]) is not int or row["match"] <= 0:
        raise ValueError("Expected a positive match ID")
    if type(row["observed"]) is not int or row["observed"] not in (0, 1):
        raise ValueError("Expected an observed binary label")
    return _probability(row["probability"])


def threshold(rows) -> float | None:
    """Fit the largest tied-score prefix within budget on inner held-out games only.

    Return the lowest included event probability, or None to suppress every warning.
    """
    matches = set()
    scores = []
    for row in rows:
        scores.append((_validate(row), row["observed"]))
        matches.add(row["match"])
    remaining = len(matches) // _GAMES_PER_FALSE_ALARM
    cutoff = None
    for score, group in groupby(sorted(scores, reverse=True), key=itemgetter(0)):
        # Label 1 means the adverse event did not occur.
        remaining -= sum(observed for _, observed in group)
        if remaining < 0:
            break
        cutoff = score
    return cutoff


def _intervals(games, draws, seed):
    if len(games) < 2:
        return dict.fromkeys(_RATES), dict.fromkeys(_RATES, 0)
    # Keep each game's thresholds fixed. Resample whole games, then recompute ratios.
    counts = np.array([[games[m][k] for k in ("tp", "fp", "fn")] for m in sorted(games)])
    rng = np.random.default_rng(seed)
    sample = rng.integers(len(games), size=(draws, len(games)))
    tp, fp, fn = counts[sample].sum(axis=1).T
    limits, valid = {}, {}
    for key, numerator, denominator in (
        ("recall", tp, tp + fn),
        ("precision", tp, tp + fp),
        ("false_alarms_per_match", fp, np.full(draws, len(games))),
    ):
        defined = denominator > 0
        rates = numerator[defined] / denominator[defined]
        valid[key] = len(rates)
        limits[key] = np.quantile(rates, [0.025, 0.975]).tolist() if len(rates) else None
    return limits, valid


def alerts(rows, *, draws=2000, seed=742) -> dict:
    """Score outer-fold warnings using each row's already fitted cutoff.

    Recall and precision pool clips. The false alarm denominator includes all scored
    games, even those without warnings. Intervals omit resamples with undefined rates.
    """
    if type(draws) is not int or draws < 1 or type(seed) is not int or seed < 0:
        raise ValueError("Invalid bootstrap parameters")
    games = defaultdict(Counter)
    for row in rows:
        probability = _validate(row)
        cutoff = row["threshold"]
        warn = cutoff is not None and probability >= _probability(cutoff)
        if row["observed"] == 0:
            cell = "tp" if warn else "fn"
        else:
            cell = "fp" if warn else "tn"
        games[row["match"]][cell] += 1
    totals = Counter()
    for counts in games.values():
        totals.update(counts)
    tp, fp, tn, fn = (totals[k] for k in ("tp", "fp", "tn", "fn"))
    matches = len(games)
    limits, valid = _intervals(games, draws, seed)
    return {
        "rows": totals.total(),
        "matches": matches,
        "events": tp + fn,
        "alerts": tp + fp,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "recall": tp / (tp + fn) if tp + fn else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "false_alarms_per_match": fp / matches if matches else None,
        "budget_met": fp * _GAMES_PER_FALSE_ALARM <= matches if matches else None,
        "ci95": limits,
        "valid_draws": valid,
    }
