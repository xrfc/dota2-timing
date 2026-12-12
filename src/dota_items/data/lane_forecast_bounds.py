"""What #89 and #90 aggregates identify, without reconstructing individual cases.

Bounds are inclusive integer extrema under the published margins and old rules.
They are not confidence intervals. Cells share a free count, so their endpoints
cannot be combined independently. The post-hoc constant uses the scored outcomes.
"""

from .lane_decision_assessment import BASELINE
from .whole_wave_review import ANCHORS

_TOTALS = ["scored", "matches", "rule_correct", "original_correct", "stronger_constant_correct"]
_ORIGINAL = {"access": True, **BASELINE}


def _counts(values, size):
    if len(values) != size or any(type(x) is not int or x < 0 for x in values):
        raise ValueError("Expected nonnegative integer counts with the registered columns")
    return values


def _minus(count, bounds):
    return [count - bounds[1], count - bounds[0]]


def _compare(n, correct, constant, actual, shared):
    """Subtract the same number of joint hits from each classifier's hits."""
    hits = actual[constant]
    return {
        "constant": constant,
        "correct": hits,
        "accuracy": hits / n,
        "net": correct - hits,
        "gain": (correct - hits) / n,
        "fixes": _minus(correct, shared[constant]),
        "breaks": _minus(hits, shared[constant]),
    }


def _meeting(wave, n, correct):
    table = wave["action_by_observed"]
    if wave["columns"] != ["hold", "push", "retreat", "unknown"] or set(table) != {
        "hold",
        "push",
        "pull",
    }:
        raise ValueError("Unexpected wave action table")
    for row in table.values():
        _counts(row, 4)
    hold, push, retreat, unknown = (sum(col) for col in zip(*table.values(), strict=True))
    if hold + push + retreat != n or n + unknown != wave["selected"]:
        raise ValueError("Wave table and scored meeting population disagree")

    # #90 chooses push or pull only when predicting push. Among scored hold
    # actions the forecast must be hold or retreat. The remaining correct calls
    # can be allocated freely between those two observed columns up to capacity.
    forced = table["push"][1] + table["pull"][1]
    free = correct - forced
    h, _, r, _ = table["hold"]
    if not 0 <= free <= h + r:
        raise ValueError("Impossible number of correct meeting forecasts")
    shared = {
        "push": [forced, forced],
        "hold": [max(0, free - r), min(h, free)],
        "retreat": [max(0, free - h), min(r, free)],
    }
    return {"hold": hold, "push": push, "retreat": retreat}, shared


def _binary(n, correct, original, baseline):
    yes = baseline if original == "yes" else n - baseline
    no = n - yes
    # TP + TN = correct. For every integer TN in this range the other three
    # cells are determined, nonnegative and consistent with both actual counts.
    tn = [max(0, correct - yes), min(no, correct)]
    tp = _minus(correct, tn)
    cells = {"tp": tp, "tn": tn, "fp": _minus(no, tn), "fn": _minus(yes, tp)}
    return {"yes": yes, "no": no}, {"yes": tp, "no": tn}, cells


def _task(key, values, protocol):
    n, matches, correct, baseline, best = _counts(values, len(_TOTALS))
    source = protocol["knife" if key in BASELINE else "wave"]
    selected = source["selected"]
    if not (1 <= matches <= n <= selected and max(correct, baseline, best) <= n):
        raise ValueError(f"Inconsistent counts for {key}")
    if matches > (
        source["matches"] if key in BASELINE else source["candidates"] // (2 * len(ANCHORS))
    ):
        raise ValueError(f"Too many matches for {key}")

    result = {
        "scored": n,
        "matches": matches,
        "unknown": selected - n,
        "rule_correct": correct,
        "rule_accuracy": correct / n,
    }
    if key == "meeting":
        original = "hold"
        actual, shared = _meeting(source, n, correct)
    else:
        original = "yes" if _ORIGINAL[key] else "no"
        actual, shared, result["confusion"] = _binary(n, correct, original, baseline)
    strongest = max(actual, key=actual.get)
    if actual[original] != baseline or actual[strongest] != best:
        raise ValueError(f"Constant counts disagree for {key}")
    result["original"] = _compare(n, correct, original, actual, shared)
    result["posthoc"] = _compare(n, correct, strongest, actual, shared)
    return result


def _sensitivity(access, n):
    """Outer envelope if all missing cases could be scored, never label imputation."""
    extra = n - access["scored"]
    yes = access["original"]["correct"]
    net = access["original"]["net"]
    return {
        "n": n,
        "unknown": extra,
        "yes_rate": [yes / n, (yes + extra) / n],
        # A new case changes the candidate minus always-yes count by at most one.
        "net": [net - extra, net + extra],
    }


def audit(protocol: dict) -> dict:
    """Recompute micro accuracies, paired bounds and access sensitivity from public totals.

    No replay or case-level records enter this calculation. Missing meetings
    also lack access checks, since the old rule requires the meeting to score
    access and both forecasts are absent together when the balance is missing.
    """
    if (
        protocol["schema"] != "lane-forecast-protocol/1"
        or protocol["totals_columns"] != _TOTALS
        or set(protocol["totals"]) != {"meeting", *_ORIGINAL}
    ):
        raise ValueError("Unexpected lane forecast protocol")
    wave, knife = protocol["wave"], protocol["knife"]
    _counts([knife["selected"], knife["matches"]], 2)
    candidates, selected, no_actor, no_front, yes, no, missing = _counts(
        [
            wave[k]
            for k in (
                "candidates",
                "selected",
                "no_actor",
                "no_front",
                "access_yes",
                "access_no",
                "access_unknown",
            )
        ],
        7,
    )
    if (
        candidates != selected + no_actor + no_front
        or candidates % (2 * len(ANCHORS))
        or selected != yes + no + missing
    ):
        raise ValueError("Wave screening and access counts disagree")
    tasks = {k: _task(k, v, protocol) for k, v in protocol["totals"].items()}
    meeting, access = tasks["meeting"], tasks["access"]
    if (
        access["original"]["correct"] != yes
        or access["unknown"] != missing
        or access["scored"] > meeting["scored"]
        or access["matches"] > meeting["matches"]
    ):
        raise ValueError("Access checks must be a subset of scored meetings")
    return {
        "tasks": tasks,
        "wave": {
            "selected": selected,
            "candidates": candidates,
            "meeting_unknown": meeting["unknown"],
            "access_only_unknown": missing - meeting["unknown"],
            "access_unknown": missing,
            "sensitivity": {
                "scored_meeting": _sensitivity(access, meeting["scored"]),
                "selected": _sensitivity(access, selected),
            },
        },
    }
