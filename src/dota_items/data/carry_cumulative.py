"""Equal-weight isotonic projection and paired evaluation of three cumulative last-hit risks."""

from collections.abc import Mapping
from math import isfinite
from statistics import mean

HORIZONS = ("lh9", "lh15", "lh30")
SLICES = ("all", "melee", "ranged", "unknown")


def project(values):
    """Return the Euclidean projection onto p9 <= p15 <= p30; incomplete input stays intact."""
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("Expected three last-hit probabilities in horizon order")
    if any(
        p is not None and (type(p) not in (int, float) or not isfinite(p) or not 0 <= p <= 1)
        for p in values
    ):
        raise ValueError("A last-hit probability must be finite in [0, 1] or None")
    if None in values:
        return tuple(values)
    # Each block stores its total and number of original horizons (all have unit weight).
    blocks = []
    for p in values:
        blocks.append((float(p), 1))
        while len(blocks) >= 2:
            left, nl = blocks[-2]
            right, nr = blocks[-1]
            if left / nl <= right / nr:
                break
            blocks[-2:] = [(left + right, nl + nr)]
    return tuple(total / n for total, n in blocks for _ in range(n))


def _score_state():
    return {"squared_error": 0.0, "bin_residuals": [0.0] * 5}


def _record(state, p, label):
    error = p - label
    state["squared_error"] += error * error
    state["bin_residuals"][min(4, int(p * 5))] += error


def _metrics(state, n):
    if n == 0:
        return {"brier": None, "ece": None}
    return {"brier": state["squared_error"] / n, "ece": sum(map(abs, state["bin_residuals"])) / n}


def _slice_state():
    return {
        "rows": 0,
        "complete": 0,
        "missing": 0,
        "inversions": 0,
        "adjacent_inversions": [0, 0],
        "projected_inversions": 0,
        "changed": 0,
        "horizons": {
            h: {
                "known_labels": 0,
                "available_raw": 0,
                "raw_scorable": 0,
                "scored": 0,
                "positive_scored": 0,
                "changed": 0,
                "raw": _score_state(),
                "projected": _score_state(),
            }
            for h in HORIZONS
        },
        "joint": {"scored": 0, "raw": 0.0, "projected": 0.0},
    }


def summarize(rows, predictions):
    """One match. Paired scores use a complete triple and known label at the scored horizon.

    The joint score is the average of the three Brier losses on rows with all three known
    labels. Separate counters retain known outcomes and scorable raw estimates on partial rows.
    """
    result = {s: _slice_state() for s in SLICES}
    match = None
    for row, values in zip(rows, predictions, strict=True):
        mid = row["match_id"]
        if type(mid) is not int or mid <= 0 or (match is not None and mid != match):
            raise ValueError("summarize requires candidate rows from one match")
        match = mid
        raw = tuple(values[h]["v6"] for h in HORIZONS)
        projected = project(raw)
        complete = None not in raw
        labels = tuple(row["labels"][h] for h in HORIZONS)
        if any(
            y is not None and (type(y) not in (bool, int, float) or y not in (0, 1)) for y in labels
        ):
            raise ValueError("Expected binary last-hit labels or None")
        form = row["ranged"]
        if form is not None and type(form) is not bool:
            raise ValueError("Unknown attack form encoding")
        form_name = "unknown" if form is None else "ranged" if form else "melee"
        for s in ("all", form_name):
            state = result[s]
            state["rows"] += 1
            state["complete" if complete else "missing"] += 1
            if complete:
                left, right = raw[0] > raw[1], raw[1] > raw[2]
                state["inversions"] += left or right
                state["adjacent_inversions"][0] += left
                state["adjacent_inversions"][1] += right
                state["projected_inversions"] += not projected[0] <= projected[1] <= projected[2]
                state["changed"] += raw != projected
            for h, p, q, y in zip(HORIZONS, raw, projected, labels, strict=True):
                acc = state["horizons"][h]
                acc["known_labels"] += y is not None
                acc["available_raw"] += p is not None
                acc["raw_scorable"] += p is not None and y is not None
                acc["changed"] += p != q
                if complete and y is not None:
                    acc["scored"] += 1
                    acc["positive_scored"] += int(y)
                    _record(acc["raw"], p, y)
                    _record(acc["projected"], q, y)
            if complete and None not in labels:
                joint = state["joint"]
                joint["scored"] += 1
                for key, probs in (("raw", raw), ("projected", projected)):
                    joint[key] += sum((p - y) ** 2 for p, y in zip(probs, labels, strict=True)) / 3
    for section in result.values():
        for acc in section["horizons"].values():
            for name in ("raw", "projected"):
                acc[name] = _metrics(acc[name], acc["scored"])
        joint = section["joint"]
        n = joint["scored"]
        for name in ("raw", "projected"):
            joint[name] = {"brier": joint[name] / n if n else None}
    return result


def _comparison(records, metric):
    pairs = [(r["raw"][metric], r["projected"][metric]) for r in records if r["scored"]]
    count = len(pairs)
    return {
        "matches": count,
        "raw": mean(a for a, b in pairs) if count else None,
        "projected": mean(b for a, b in pairs) if count else None,
        "gain": mean(a - b for a, b in pairs) if count else None,
        "wins": sum(b < a for a, b in pairs),
        "ties": sum(b == a for a, b in pairs),
        "losses": sum(b > a for a, b in pairs),
    }


def macro(by_match):
    """Micro-count coverage, then macro-average paired losses and count strict match wins."""
    if not isinstance(by_match, Mapping) or not by_match:
        raise ValueError("Provide one summary per match")
    result = {}
    for key in SLICES:
        sections = [m[key] for m in by_match.values()]
        counts = ("rows", "complete", "missing", "inversions", "projected_inversions", "changed")
        section = {k: sum(s[k] for s in sections) for k in counts}
        section["matches"] = len(sections)
        section["adjacent_inversions"] = [
            sum(s["adjacent_inversions"][i] for s in sections) for i in range(2)
        ]
        section["horizons"] = {}
        for h in HORIZONS:
            records = [s["horizons"][h] for s in sections]
            counts = [k for k in records[0] if k not in ("raw", "projected")]
            section["horizons"][h] = {
                **{k: sum(r[k] for r in records) for k in counts},
                **{metric: _comparison(records, metric) for metric in ("brier", "ece")},
            }
        joint = [s["joint"] for s in sections]
        section["joint"] = {
            "scored": sum(r["scored"] for r in joint),
            "brier": _comparison(joint, "brier"),
        }
        result[key] = section
    return result
