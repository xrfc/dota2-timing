"""Side diagnostics on #94's frozen meeting forecasts. No refitting or label changes."""

import math
from collections import Counter
from statistics import fmean

import numpy as np

from .lane_forecast_metrics import per_match

# Signed (x + y) / sqrt(2) at the midpoint of the two staging points in #90.
# These are nominal geometric references, not measured expected meetings.
NOMINAL = {
    2: (-3648 - 6112 + 6272 + 3648) / (2 * math.sqrt(2)),
    3: -(-6608 - 4064 + 3168 + 5792) / (2 * math.sqrt(2)),
}
SHIFT = 425
_METHODS = ("legacy", "fixed", "mechanism", "simple_accuracy", "simple_brier", "lr_state")
_REASONS = {
    "own_cohort_unverified",
    "enemy_cohort_unverified",
    "meeting_at_or_before_anchor",
    "contact_without_prior_separation",
    "no_joint_observation",
    "no_contact_observed",
    "contact_not_sustained",
    "missing_frame",
    "missing_prediction",
}


def _split(rows):
    sides = {2: [], 3: []}
    ids, anchors, folds = set(), set(), {}
    for row in rows:
        mid, team, t, fold = (row[k] for k in ("match", "team", "t", "fold"))
        if (
            any(type(v) is not int for v in (mid, team, t, fold))
            or mid <= 0
            or team not in sides
            or fold not in range(5)
            or folds.setdefault(mid, fold) != fold
            or row["id"] in ids
            or (mid, team, t) in anchors
        ):
            raise ValueError("Invalid side, fold, or duplicate anchor")
        state = row["state"]
        progress = state["state_front_progress"]
        if (
            state["state_side"] != team
            or type(progress) not in (int, float)
            or not math.isfinite(progress)
        ):
            raise ValueError("Inconsistent side or invalid front")
        if row["observed"] is None:
            if row["scores"] is not None or row["reason"] not in _REASONS:
                raise ValueError("Expected an unscored meeting and a known reason")
        elif row["reason"] is not None or row["scores"] is None:
            raise ValueError("Expected a scored meeting with no missing reason")
        sides[team].append(row)
        ids.add(row["id"])
        anchors.add((mid, team, t))
    return sides


def _counts(rows):
    actual = Counter(r["observed"] for r in rows)
    return {
        "selected": len(rows),
        "scored": len(rows) - actual[None],
        "unknown": actual[None],
        "actual": [actual[y] for y in range(3)],
    }


def _bands(rows, center):
    groups = {"behind": [], "near": [], "ahead": []}
    for row in rows:
        p = row["state"]["state_front_progress"]
        band = "behind" if p < center - SHIFT else "ahead" if p > center + SHIFT else "near"
        groups[band].append(row)
    result = {}
    for name, group in groups.items():
        stats = _counts(group)
        hold, push, retreat = stats["actual"]
        # The label gives a direction only. An overshoot can still finish
        # farther from the reference, and near-center anchors have no sign.
        direction = None
        if name != "near":
            toward, away = (push, retreat) if name == "behind" else (retreat, push)
            direction = {"toward": toward, "hold": hold, "away": away}
        result[name] = {**stats, "direction": direction}
    return result


def _side(rows, center):
    scored = [r for r in rows if r["observed"] is not None]
    models, games = {}, {}
    for name in _METHODS:
        pairs = [
            {
                **{k: r[k] for k in ("match", "fold", "observed")},
                "candidate": r["scores"]["lr_state"],
                "baseline": r["scores"][name],
            }
            for r in scored
        ]
        # Use exactly the scoring convention and probability checks of #94.
        by_match = per_match(pairs, classes=3)
        matrix = [[0] * 3 for _ in range(3)]
        for pair in pairs:
            p = pair["baseline"]
            matrix[pair["observed"]][p.index(max(p))] += 1
        models[name] = {
            "confusion": matrix,
            "recall": [row[i] / sum(row) if sum(row) else None for i, row in enumerate(matrix)],
            "macro": {
                k: fmean(g["baseline"][k] for g in by_match) if by_match else None
                for k in ("accuracy", "brier")
            },
        }
        if name in ("simple_accuracy", "simple_brier"):
            metric = name.removeprefix("simple_")
            games[metric] = {g["match"]: g[metric + "_gain"] for g in by_match}

    return {
        **_counts(rows),
        "scored_matches": len(games["accuracy"]),
        "reasons": dict(Counter(r["reason"] for r in rows if r["reason"])),
        "nominal_progress": center,
        "bands": _bands(rows, center),
        "models": models,
    }, games


def _paired(radiant, dire, draws, seed):
    matches = sorted(radiant["accuracy"].keys() & dire["accuracy"].keys())
    n = len(matches)
    result = {"matches": n}
    if n >= 2:
        # Co-sample both sides and both metrics, preserving each game's windows.
        indices = np.random.default_rng(seed).integers(n, size=(draws, n))
    for metric in ("accuracy", "brier"):
        a = [radiant[metric][m] for m in matches]
        b = [dire[metric][m] for m in matches]
        diff = [y - x for x, y in zip(a, b, strict=True)]
        ci = None
        if n >= 2:
            values = np.asarray(diff)[indices].mean(axis=1)
            ci = np.quantile(values, [0.025, 0.975]).tolist()
        result[metric] = {
            "radiant_gain": fmean(a) if n else None,
            "dire_gain": fmean(b) if n else None,
            "dire_minus_radiant": fmean(diff) if n else None,
            "ci95": ci,
        }
    return result


def diagnose(rows, *, draws=2000, seed=742):
    """Summarize all anchors per side, pairing only games scorable on both sides.

    Rows of each confusion matrix are true classes. Columns are predictions.
    Paired effects compare lr_state to each metric's own inner-fold reference.
    """
    if type(draws) is not int or draws < 1 or type(seed) is not int or seed < 0:
        raise ValueError("Invalid bootstrap parameters")
    sides = _split(rows)
    radiant, a = _side(sides[2], NOMINAL[2])
    dire, b = _side(sides[3], NOMINAL[3])
    return {
        "classes": ["hold", "push", "retreat"],
        "sides": {"radiant": radiant, "dire": dire},
        "paired": _paired(a, b, draws, seed),
    }
