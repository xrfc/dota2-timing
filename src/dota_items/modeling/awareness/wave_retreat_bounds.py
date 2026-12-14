"""What the public wave ablation tables identify about observed retreats.

Bounds are inclusive integer counts under the stated pair of confusion matrices
and their all-class paired totals. No independence assumption, imputation, or
case-level reconstruction. Different extrema need not occur simultaneously.
"""

from math import isclose

_SIDES = ("radiant", "dire")
_BANDS = ("behind", "near", "ahead")
_PAIRS = (("A3", "A0"), ("A0", "simple"), ("A3", "simple"))
_COUNTS = ("selected", "scored", "unknown")
_PAIRED = ("both_correct", "both_wrong", "broken", "fixed")


def _count(n):
    if type(n) is not int or n < 0:
        raise ValueError("Expected nonnegative integer counts")
    return n


def _three(values):
    if not isinstance(values, list) or len(values) != 3:
        raise ValueError("Expected three direction counts")
    return [_count(x) for x in values]


def _coverage(row):
    counts = {k: _count(row[k]) for k in _COUNTS}
    actual = _three(row["actual"])
    if counts["scored"] != sum(actual) or counts["selected"] != sum(actual) + counts["unknown"]:
        raise ValueError("Inconsistent meeting denominator")
    return {**counts, "actual": actual, "true_retreat": actual[2]}


def _matrix(record, actual):
    table = [_three(row) for row in record["confusion"]]
    if [sum(row) for row in table] != actual:
        raise ValueError("Confusion rows differ from the observed directions")
    return table


def _hits(table):
    return sum(row[i] for i, row in enumerate(table))


def _transitions(base, candidate, paired):
    """Bound a transition conditional on true retreat, not on predicted retreat."""
    n = sum(map(sum, base))
    a, b = _hits(base), _hits(candidate)
    joint = _count(paired["both_correct"])
    expected = dict(
        both_correct=joint, both_wrong=n - a - b + joint, broken=a - joint, fixed=b - joint
    )
    if {k: _count(paired[k]) for k in _PAIRED} != expected:
        raise ValueError("Inconsistent paired totals")

    # In each actual class, two correct subsets can intersect in any integer
    # between the Frechet bounds. Their three sizes must add up to joint.
    lows, highs = [], []
    for i, (r, s) in enumerate(zip(base, candidate, strict=True)):
        if sum(r) != sum(s):
            raise ValueError("Inconsistent class totals")
        lows.append(max(0, r[i] + s[i] - sum(r)))
        highs.append(min(r[i], s[i]))
    lo = max(lows[2], joint - sum(highs[:2]))
    hi = min(highs[2], joint - sum(lows[:2]))
    if lo > hi:
        raise ValueError("Impossible paired overlap across directions")

    # Conditional on x joint hits, the a-x newly missed retreats can fill
    # at most q reported pushes. Remaining cases must be reported holds.
    h, p, a = base[2]
    k, q, b = candidate[2]
    n = a + h + p
    return {
        "net_missed": a - b,
        "both_correct": [lo, hi],
        "both_wrong": [n - a - b + lo, n - a - b + hi],
        "broken": [a - hi, a - lo],
        "fixed": [b - hi, b - lo],
        "correct_to_hold": [max(0, a - hi - q), min(k, a - lo)],
        "hold_to_correct": [max(0, b - hi - p), min(h, b - lo)],
        # The two hold sets fit inside the n-x cases without a joint hit.
        "both_hold": [max(0, h + k - n + lo), min(h, k, n - a - b + hi)],
    }


def _within(bounds, n, m):
    """An event in n retreats, restricted to an unlinked band of m retreats."""
    lo, hi = bounds
    return [max(0, lo - (n - m)), min(hi, m)]


def _band_transitions(pair, n, m):
    result = {k: _within(v, n, m) for k, v in pair.items() if k != "net_missed"}
    # At minimum overlap, broken (+1) and fixed (-1) are simultaneously
    # maximal. Pack the m positions with -1,0,+1 or in the opposite order.
    net = pair["net_missed"]
    result["net_missed"] = [
        max(-m, -pair["fixed"][1], net - (n - m)),
        min(m, pair["broken"][1], net + (n - m)),
    ]
    return result


def _add(a, b):
    """Combine disjoint count tables, summing lower and upper endpoints separately."""
    if isinstance(a, dict):
        return {k: _add(v, b[k]) for k, v in a.items()}
    if isinstance(a, list):
        return [_add(x, y) for x, y in zip(a, b, strict=True)]
    return a + b


def _side(summary, name):
    side = summary["diagnostics"]["sides"][name]
    result = _coverage(side)
    actual = result["actual"]
    candidates = 18 * summary["matches"]
    if (
        result["selected"] > candidates
        or _count(side["scored_matches"]) != summary["matches"]
        or sum(_count(x) for x in side["reasons"].values()) != result["unknown"]
    ):
        raise ValueError("Inconsistent side screening or unknown counts")
    result.update(candidates=candidates, excluded=candidates - result["selected"])

    models = side["models"]
    tables = {"simple": _matrix(models["simple_accuracy"], actual)}
    if tables["simple"] != _matrix(models["mechanism"], actual):
        raise ValueError("Different simple classification reference")
    for key in ("A0", "A3"):
        tables[key] = _matrix(summary["arms"][key][name], actual)
    if tables["A0"] != _matrix(models["lr_state"], actual):
        raise ValueError("Different six-variable reference")
    comparisons, pairs = {}, {}
    for candidate, base in _PAIRS:
        key = f"{candidate}_vs_{base}"
        paired = summary["arms"][candidate][name]["vs_" + base]["paired"]
        comparisons[key] = _transitions(tables[base], tables[candidate], paired)
        pairs[key] = {k: paired[k] for k in _PAIRED}
    result["comparisons"] = comparisons
    result["models"] = {
        key: dict(correct=a, missed=h + p, as_hold=h, as_push=p)
        for key, (_, _, (h, p, a)) in tables.items()
    }
    bands = side["bands"]
    if set(bands) != set(_BANDS):
        raise ValueError("Expected the three nominal position bands")
    groups = {k: _coverage(bands[k]) for k in _BANDS}
    if _add(_add(groups["behind"], groups["near"]), groups["ahead"]) != _coverage(side):
        raise ValueError("Band counts do not partition the side")
    for group in groups.values():
        n, m = actual[2], group["true_retreat"]
        group["models"] = {
            key: {field: _within([v, v], n, m) for field, v in row.items()}
            for key, row in result["models"].items()
        }
        group["comparisons"] = {
            key: _band_transitions(pair, n, m) for key, pair in comparisons.items()
        }
    result["bands"] = groups
    return result, tables, pairs


def _audit(summary):
    diagnostics = summary["diagnostics"]
    if (
        summary["schema"] != "wave-state-ablation-report/1"
        or summary["development_only"] is not True
        or _count(summary["matches"]) != 30
        or diagnostics["classes"] != ["hold", "push", "retreat"]
        or set(diagnostics["sides"]) != set(_SIDES)
    ):
        raise ValueError("Expected the two sides of the registered development pilot")
    sides, tables, pairs = {}, {}, {}
    for name in _SIDES:
        sides[name], tables[name], pairs[name] = _side(summary, name)
    overall = _add(sides["radiant"], sides["dire"])
    if any(_count(summary[k]) != overall[k] for k in ("selected", "scored")):
        raise ValueError("Overall counts disagree with the sides")
    tables["overall"] = _add(tables["radiant"], tables["dire"])
    combined = _add(pairs["radiant"], pairs["dire"])
    for candidate, base in _PAIRS:
        paired = summary["arms"][candidate]["overall"]["vs_" + base]["paired"]
        if {k: _count(paired[k]) for k in _PAIRED} != combined[f"{candidate}_vs_{base}"]:
            raise ValueError("Overall paired counts disagree with the sides")
    for name, group in {**sides, "overall": overall}.items():
        for key in ("A0", "A3"):
            arm = summary["arms"][key][name]
            table = tables[name][key]
            if (
                _count(arm["matches"]) != summary["matches"]
                or _count(arm["rows"]) != group["scored"]
                or not group["scored"]
                or _matrix(arm, group["actual"]) != table
                or not isclose(arm["micro"]["accuracy"], _hits(table) / group["scored"])
            ):
                raise ValueError("Inconsistent arm confusion or accuracy")
        for row in group["models"].values():
            n = group["true_retreat"]
            row["recall"] = row["correct"] / n if n else None
    return {
        "schema": "wave-retreat-bounds/1",
        "matches": summary["matches"],
        "sides": sides,
        "overall": overall,
    }


def diagnose(summary: dict) -> dict:
    """Analyze #95 public counts only. The simple reference is for classification.

    All transitions go from reference to candidate. Positive net_missed means
    more missed retreats. Bands refer to the original nominal spawn midpoint.
    """
    try:
        return _audit(summary)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("Malformed public wave ablation summary") from exc
