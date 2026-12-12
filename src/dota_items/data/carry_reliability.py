"""Paired reliability diagnostics for the original and calibrated cumulative last-hit risks."""

from collections import Counter
from collections.abc import Mapping
from math import fsum, isfinite
from statistics import mean

from dota_items.data.carry_cumulative import HORIZONS, SLICES

CANDIDATES = ("before", "after")
BIN_EDGES = (0, 0.2, 0.4, 0.6, 0.8, 1)
HIGH_THRESHOLD = 0.8
COUNTS = (
    "rows",
    "known",
    "positive",
    "unknown",
    "common",
    "scored",
    "positive_scored",
    "missing_before",
    "missing_after",
)


def _ratio(n, d):
    return n / d if d else None


def _bounds(positive, unknown, total):
    return [positive / total, (positive + unknown) / total] if total else None


def _coverage(scores):
    total = scores["rows"]
    scores["paired_coverage"] = _ratio(scores["scored"], total)
    scores["observed_frequency"] = _ratio(scores["positive"], scores["known"])
    scores["frequency_bounds"] = _bounds(scores["positive"], scores["unknown"], total)
    return scores


def _cell(rows, index, name):
    """One bin in a candidate's own forecast coordinates, from common-prediction rows."""
    known = sum(y is not None for _, _, y, _ in rows)
    positive = sum(y == 1 for _, _, y, _ in rows)
    total = len(rows)
    score_index = CANDIDATES.index(name)
    return {
        "lower": BIN_EDGES[index],
        "upper": BIN_EDGES[index + 1],
        "upper_inclusive": index == 4,
        "rows": total,
        "known": known,
        "positive": positive,
        "unknown": total - known,
        "unknown_reasons": dict(Counter(reason for _, _, y, reason in rows if y is None)),
        "mean_probability": _ratio(fsum(r[score_index] for r in rows), total),
        "mean_probability_known": _ratio(
            fsum(r[score_index] for r in rows if r[2] is not None), known
        ),
        "observed_frequency": _ratio(positive, known),
        "frequency_bounds": _bounds(positive, total - known, total),
    }


def _section(rows, high=False):
    known = positive = common = scored = positive_scored = missing_before = missing_after = 0
    unknown_reasons, unscored = Counter(), Counter()
    errors = [[], []]
    bins = [[[] for _ in range(5)] for _ in CANDIDATES] if not high else None
    for r in rows:
        b, a, y, reason = r
        known += y is not None
        positive += y == 1
        missing_before += b is None
        missing_after += a is None
        if y is None:
            unknown_reasons[reason] += 1
        if b is not None and a is not None:
            common += 1
            if bins is not None:
                for i, p in enumerate((b, a)):
                    bins[i][min(4, int(p * 5))].append(r)
            if y is not None:
                scored += 1
                positive_scored += y == 1
                errors[0].append(b - y)
                errors[1].append(a - y)
                continue
        missing = []
        if b is None:
            missing.append("missing_before")
        if a is None:
            missing.append("missing_after")
        if y is None:
            missing.append("label:" + reason)
        unscored["+".join(missing)] += 1
    result = _coverage(
        {
            "rows": len(rows),
            "known": known,
            "positive": positive,
            "unknown": len(rows) - known,
            "common": common,
            "scored": scored,
            "positive_scored": positive_scored,
            "missing_before": missing_before,
            "missing_after": missing_after,
            "unknown_reasons": dict(unknown_reasons),
            "unscored_reasons": dict(unscored),
            "scores": {},
        }
    )
    if bins is not None:
        result["bins"] = {}
    for i, name in enumerate(CANDIDATES):
        err = errors[i]
        metrics = {"brier": _ratio(fsum(v * v for v in err), scored)}
        if high:
            metrics["absolute_bias"] = _ratio(abs(fsum(err)), scored)
        else:
            cells = [_cell(values, j, name) for j, values in enumerate(bins[i])]
            result["bins"][name] = cells
            metrics["ece"] = _ratio(
                fsum(
                    c["known"] * abs(c["mean_probability_known"] - c["observed_frequency"])
                    for c in cells
                    if c["known"]
                ),
                scored,
            )
        result["scores"][name] = metrics
    return result


def _triple(values):
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("Expected three horizon probabilities")
    if any(
        p is not None and (type(p) not in (float, int) or not isfinite(p) or not 0 <= p <= 1)
        for p in values
    ):
        raise ValueError("Expected finite probabilities or missing values")
    return tuple(values)


def summarize(rows, before, after):
    """One match; score known labels on identical per-horizon model support within each slice."""
    groups = {
        s: {
            "rows": 0,
            "complete_before": 0,
            "complete_after": 0,
            "inversions_before": 0,
            "inversions_after": 0,
            "horizons": {k: [] for k in HORIZONS},
        }
        for s in SLICES
    }
    match = None
    for row, b, a in zip(rows, before, after, strict=True):
        mid = row["match_id"]
        if type(mid) is not int or mid <= 0 or (match is not None and mid != match):
            raise ValueError("Expected rows belonging to one match")
        match = mid
        b, a = _triple(b), _triple(a)
        form = row["ranged"]
        if form is not None and type(form) is not bool:
            raise ValueError("Invalid attack form")
        model_rows = []
        for h, p, q in zip(HORIZONS, b, a, strict=True):
            y = row["labels"][h]
            if y is not None and (type(y) not in (int, bool, float) or y not in (0, 1)):
                raise ValueError("Invalid last-hit outcome")
            reason = row.get("reasons", {}).get(h) or "unspecified"
            model_rows.append((p, q, y, reason))
        for s in ("all", "unknown" if form is None else "ranged" if form else "melee"):
            section = groups[s]
            section["rows"] += 1
            for name, triple in zip(CANDIDATES, (b, a), strict=True):
                if None not in triple:
                    section["complete_" + name] += 1
                    section["inversions_" + name] += not triple[0] <= triple[1] <= triple[2]
            for h, model_row in zip(HORIZONS, model_rows, strict=True):
                section["horizons"][h].append(model_row)
    for section in groups.values():
        for h, values in section["horizons"].items():
            summary = _section(values)
            # Preserve eligibility based on original probability even if calibrated p is missing.
            summary["high"] = _section(
                [r for r in values if r[0] is not None and r[0] >= HIGH_THRESHOLD], high=True
            )
            section["horizons"][h] = summary
    return groups


def _reasons(records, field):
    merged = Counter()
    for r in records:
        merged.update(r[field])
    return dict(merged)


def _pool_bin(records):
    result = {k: sum(r[k] for r in records) for k in ("rows", "known", "unknown", "positive")}
    result.update({k: records[0][k] for k in ("lower", "upper", "upper_inclusive")})
    for metric, weight in (("mean_probability", "rows"), ("mean_probability_known", "known")):
        result[metric] = _ratio(
            fsum(r[metric] * r[weight] for r in records if r[weight]), result[weight]
        )
    result["unknown_reasons"] = _reasons(records, "unknown_reasons")
    result["observed_frequency"] = _ratio(result["positive"], result["known"])
    result["frequency_bounds"] = _bounds(result["positive"], result["unknown"], result["rows"])
    return result


def _aggregate(records, high=False):
    combined = _coverage({k: sum(r[k] for r in records) for k in COUNTS})
    measured = [r for r in records if r["scored"]]
    combined.update(
        matches=len(records),
        matches_with_rows=sum(bool(r["rows"]) for r in records),
        matches_scored=len(measured),
        unknown_reasons=_reasons(records, "unknown_reasons"),
        unscored_reasons=_reasons(records, "unscored_reasons"),
        scores={},
    )
    for k in ("brier", "absolute_bias" if high else "ece"):
        pairs = [(r["scores"]["before"][k], r["scores"]["after"][k]) for r in measured]
        combined["scores"][k] = {
            "matches": len(pairs),
            "before": mean(p for p, q in pairs) if pairs else None,
            "after": mean(q for p, q in pairs) if pairs else None,
            "gain": mean(p - q for p, q in pairs) if pairs else None,
            "wins": sum(q < p for p, q in pairs),
            "ties": sum(q == p for p, q in pairs),
            "losses": sum(q > p for p, q in pairs),
        }
    if not high:
        combined["bins"] = {
            name: [_pool_bin([r["bins"][name][j] for r in records]) for j in range(5)]
            for name in CANDIDATES
        }
        combined["high"] = _aggregate([r["high"] for r in records], high=True)
    return combined


def macro(by_match):
    """Pool bin counts across rows and give each measurable match equal weight in paired scores."""
    if not isinstance(by_match, Mapping) or not by_match:
        raise ValueError("Expected one summary per match")
    result = {}
    for sl in SLICES:
        sections = [m[sl] for m in by_match.values()]
        combined = {k: sum(r[k] for r in sections) for k in sections[0] if k != "horizons"}
        combined["matches"] = len(sections)
        combined["horizons"] = {
            h: _aggregate([r["horizons"][h] for r in sections]) for h in HORIZONS
        }
        result[sl] = combined
    return result
