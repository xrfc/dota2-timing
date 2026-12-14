"""Summaries for the frozen outer-fold camp-distance diagnostic, without model fitting."""

from collections import Counter, defaultdict
from math import fsum, isfinite
from statistics import fmean, median

from dota_items.contracts.review_study import ACTIONS

BINS = ("near", "far", "unknown")
FOLDS = range(5)


def _support(rows):
    return {"cases": len(rows), "matches": len({r["match_id"] for r in rows})}


def _by_value(rows, column):
    groups = defaultdict(list)
    for row in rows:
        groups[row[column]].append(row)
    return {value: _support(group) for value, group in sorted(groups.items())}


def _coverage(rows):
    recognized = [r for r in rows if r["route"] in ACTIONS]
    unrecognized = [r for r in rows if r["route"] == "unknown"]
    known = [r for r in rows if r["target"] is not None]
    missing = [r for r in rows if r["target"] is None]
    return {
        **_support(rows),
        "distance_missing": _support([r for r in rows if r["distance"] is None]),
        "missing_training_cutoff_only": _support(
            [r for r in rows if r["bin"] == "unknown" and r["distance"] is not None]
        ),
        "recognized": _support(recognized),
        "route_recognition_rate": len(recognized) / len(rows) if rows else None,
        "routes": _by_value(rows, "route"),
        "route_reasons": _by_value(rows, "reason"),
        "unknown_route_reasons": _by_value(unrecognized, "reason"),
        "known_income": _support(known),
        "income_missing": _by_value(missing, "missing"),
        "truncated": _support([r for r in missing if r["missing"] == "truncated"]),
    }


def _residual(rows):
    # First average within each contributing match in this group, then across matches.
    games = defaultdict(list)
    for row in rows:
        games[row["match_id"]].append(row["target"] - row["amount"])
    return fmean(fmean(values) for values in games.values()) if games else None


def _difference(near, far):
    return None if near is None or far is None else near - far


def _describe(rows):
    groups = {"all": rows, **{b: [r for r in rows if r["bin"] == b] for b in BINS}}
    positive = [r for r in rows if r["target"] is not None and r["target"] > 0]
    residuals = {}
    for route in ("all", *ACTIONS):
        eligible = [r for r in positive if route == "all" or r["route"] == route]
        parts = {}
        for name in groups:
            part = [r for r in eligible if name == "all" or r["bin"] == name]
            parts[name] = {**_support(part), "mean_residual": _residual(part)}
        parts["near_minus_far"] = _difference(
            parts["near"]["mean_residual"], parts["far"]["mean_residual"]
        )
        residuals[route] = parts
    return {
        "coverage": {name: _coverage(part) for name, part in groups.items()},
        "positive_amount": residuals,
    }


def _jackknife(rows):
    # The held-out predictions and fold-specific cutoffs stay fixed during deletion.
    rows = [r for r in rows if r["route"] == "move_to_jungle" and (r["target"] or 0) > 0]
    matches = {r["match_id"] for r in rows}
    near = [r for r in rows if r["bin"] == "near"]
    far = [r for r in rows if r["bin"] == "far"]
    values = []
    for match in sorted(matches):
        gap = _difference(
            _residual([r for r in near if r["match_id"] != match]),
            _residual([r for r in far if r["match_id"] != match]),
        )
        if gap is not None:
            values.append(gap)
    return {
        "matches_deleted_individually": len(matches),
        "comparable_deletions": len(values),
        "min_gap": min(values, default=None),
        "max_gap": max(values, default=None),
        "all_strictly_positive": bool(values) and len(values) == len(matches) and min(values) > 0,
    }


def _mae_changes(rows):
    known = [r for r in rows if r["target"] is not None]
    counts = Counter(r["match_id"] for r in known)

    def contribution(part):
        weights = [1.0 / (len(counts) * counts[r["match_id"]]) for r in part]
        weighted_delta = fsum(
            weight * (abs(r["new_product"] - r["target"]) - abs(r["old_product"] - r["target"]))
            for r, weight in zip(part, weights, strict=True)
        )
        weight = fsum(weights)
        return {
            **_support(part),
            "weight": weight,
            "paired_mae_delta": weighted_delta / weight if weight else None,
            "contribution_to_total_mae_delta": weighted_delta,
        }

    groups = {}
    for route in ACTIONS:
        part = [r for r in known if r["route"] == route]
        groups[route] = {
            "zero": contribution([r for r in part if r["target"] == 0]),
            "positive": contribution([r for r in part if r["target"] > 0]),
        }
    return {"all": contribution(known), **groups}


def _validate(rows):
    match_folds = {}
    for row in rows:
        fold, match = row["outer"], row["match_id"]
        if (
            type(fold) is not int
            or fold not in FOLDS
            or match_folds.setdefault(match, fold) != fold
        ):
            raise ValueError("Outer fold mismatch for match")
        if row["route"] not in (*ACTIONS, "unknown") or not row["reason"]:
            raise ValueError("Missing route identity or route reason")
        target, distance = row["target"], row["distance"]
        if distance is not None and (not isfinite(distance) or distance < 0):
            raise ValueError("Invalid observed distance")
        if target is None:
            if not row.get("missing"):
                raise ValueError("Missing income must carry its original reason")
        elif (
            row["route"] not in ACTIONS
            or row.get("missing") is not None
            or any(
                row[key] is None or not isfinite(row[key]) or row[key] < 0
                for key in ("target", "amount", "old_product", "new_product")
            )
        ):
            raise ValueError("Known income needs its recognized route and frozen predictions")


def summarize(rows):
    """Use other folds' known positive cases for the median and retain every opportunity.

    Each row has match_id, outer, route, reason, distance, target, amount (clipped head),
    old_product and new_product. Unknown targets also carry the registered missing reason.
    Case identities, source membership and component pairing are checked by the caller.
    """
    rows = list(rows)
    _validate(rows)
    folds, held_out = [], []
    for fold in FOLDS:
        training = [
            r
            for r in rows
            if r["outer"] != fold and (r["target"] or 0) > 0 and r["distance"] is not None
        ]
        cutoff = median(r["distance"] for r in training) if training else None
        part = []
        for row in rows:
            if row["outer"] != fold:
                continue
            group = "unknown"
            if cutoff is not None and row["distance"] is not None:
                group = "near" if row["distance"] <= cutoff else "far"
            part.append({**row, "bin": group})
        folds.append(
            {
                "outer": fold,
                "training_support": _support(training),
                "training_positive_median": cutoff,
                **_describe(part),
            }
        )
        held_out.extend(part)
    gaps = [f["positive_amount"]["move_to_jungle"]["near_minus_far"] for f in folds]
    positive_folds = sum(g is not None and g > 0 for g in gaps)
    deletion = _jackknife(held_out)
    return {
        "folds": folds,
        **_describe(held_out),
        "move_to_jungle_positive": {
            "comparable_folds": sum(g is not None for g in gaps),
            "positive_folds": positive_folds,
            "leave_one_match_out": deletion,
            "passes_direction_screen": positive_folds >= 3 and deletion["all_strictly_positive"],
        },
        "mae_delta_contributions": _mae_changes(held_out),
    }
