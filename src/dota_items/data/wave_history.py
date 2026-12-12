"""Paired, descriptive audit of #90 openings and already computed #94 controls."""

import math
from collections import Counter
from dataclasses import dataclass
from statistics import fmean

from . import whole_wave_review as wave

_SIDES = {2: "radiant", 3: "dire"}
_CLASSES = ("hold", "push", "retreat")
_CODE = {wave.MOVE[key]: i for i, key in enumerate(_CLASSES)}
# Same nominal midpoint as the pilot. A projected coordinate is not path length.
_CENTER = {
    team: (1 if team == 2 else -1)
    * sum(sum(wave.ORIGINS[owner, lane]) for owner in _SIDES)
    / (2 * math.sqrt(2))
    for team, lane in wave.LANES.items()
}


@dataclass(frozen=True, slots=True)
class _Row:
    match: int
    team: int
    t: int
    band: str
    legacy: int | None
    mechanism: int
    own_tracked: bool
    enemy_tracked: bool
    actual: int | None
    front_offset: float
    meeting_offset: float | None


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite coordinate or displacement")
    return value


def _tracked(features, owner):
    count = features[f"mechanism_{owner}_tracked"]
    progress = features[f"mechanism_{owner}_progress"]
    if type(count) is not int or count < 0 or (progress is None) != (count == 0):
        raise ValueError("Inconsistent reinforcement coverage")
    if progress is not None and _number(progress) < 850:
        raise ValueError("Insufficient reinforcement displacement")
    return count > 0


def _row(before, after, prediction):
    mid, team, t = (before[k] for k in ("match", "team", "t"))
    if (
        any(type(v) is not int for v in (mid, team, t))
        or mid <= 0
        or team not in _SIDES
        or t not in wave.ANCHORS
        or before["lane"] != wave.LANES[team]
        or before["id"] != f"{mid}-{team}-{t}"
    ):
        raise ValueError("Invalid historical wave anchor")
    front = _number(wave._progress(before["front"], team))
    center = _CENTER[team]
    band = "near"
    if front < center - wave.SHIFT:
        band = "behind"
    elif front > center + wave.SHIFT:
        band = "ahead"
    state, mechanism = (prediction["features"][k] for k in ("state", "mechanism"))
    guess = prediction["guesses"]["meeting"]["mechanism"]
    shift = _number(mechanism["mechanism_shift"])
    if (
        (state["state_side"], state["state_time"]) != (team, t)
        or _number(state["state_front_progress"]) != front
        or type(guess) is not int
        or guess != _CLASSES.index(wave._direction(shift))
    ):
        raise ValueError("Control differs from the decision-time state")
    own, enemy = (_tracked(mechanism, side) for side in ("own", "enemy"))
    claim = before["claims"][0]
    legacy = _CODE[claim["expected"]] if claim["expected"] is not None else None

    # Only now inspect the follow-up. Geometry is diagnostic, never a predictor.
    check = after["checks"][0]
    if (
        any(before[k] != after[k] for k in ("id", "match", "team", "fingerprint"))
        or (after["start"], after["end"]) != (t, t + wave.HORIZON)
        or not claim["key"] == check["key"] == "meeting"
        or check["expected"] != claim["expected"]
    ):
        raise ValueError("Unpaired historical follow-up")
    meeting = after["meeting"]
    actual = offset = None
    if meeting is not None:
        # The next sample must confirm contact before this observation ends.
        if type(meeting["t"]) is not int or not t < meeting["t"] < after["end"]:
            raise ValueError("Invalid follow-up time")
        position = _number(wave._progress(meeting, team))
        offset = position - center
        # Use unrounded coordinates, not the rounded display shift.
        actual = _CLASSES.index(wave._direction(position - front))
    verdict = "unknown"
    if actual is not None and legacy is not None:
        verdict = "supported" if actual == legacy else "contradicted"
    observed = wave.MOVE[_CLASSES[actual]] if actual is not None else None
    if check["observed"] != observed or check["verdict"] != verdict:
        raise ValueError("Meeting disagrees with the published verdict")
    return _Row(mid, team, t, band, legacy, guess, own, enemy, actual, front - center, offset)


def _distance(rows):
    observed = [r for r in rows if r.meeting_offset is not None]
    changes = [abs(r.meeting_offset) - abs(r.front_offset) for r in observed]
    crossed = [
        change
        for r, change in zip(observed, changes, strict=True)
        if r.front_offset * r.meeting_offset < 0
    ]
    # Remove only floating point noise around a zero distance change.
    eps = 1e-9
    return {
        "observed": len(observed),
        "closer": sum(d < -eps for d in changes),
        "equal": sum(abs(d) <= eps for d in changes),
        "farther": sum(d > eps for d in changes),
        "crossed": len(crossed),
        "crossed_farther": sum(d > eps for d in crossed),
        "mean_front": fmean(abs(r.front_offset) for r in observed) if observed else None,
        "mean_meeting": fmean(abs(r.meeting_offset) for r in observed) if observed else None,
        "mean_change": fmean(changes) if observed else None,
    }


def _paired(rows):
    return {
        "both_correct": sum(r.legacy == r.actual == r.mechanism for r in rows),
        "both_wrong": sum(r.legacy != r.actual != r.mechanism for r in rows),
        "fixed": sum(r.legacy != r.actual == r.mechanism for r in rows),
        "broken": sum(r.legacy == r.actual != r.mechanism for r in rows),
    }


def _stats(rows):
    # Common mask includes only the original scorable outcomes and forecasts.
    known = [r for r in rows if r.actual is not None and r.legacy is not None]
    counts = Counter(r.match for r in known)
    actual = Counter(r.actual for r in known)
    models, hits = {}, {}
    for key in ("legacy", "mechanism"):
        matrix = [[0] * 3 for _ in _CLASSES]
        correct = Counter()
        for row in known:
            guess = getattr(row, key)
            matrix[row.actual][guess] += 1
            correct[row.match] += int(guess == row.actual)
        hits[key] = correct
        models[key] = {
            "confusion": matrix,
            "correct": correct.total(),
            "micro_accuracy": correct.total() / len(known) if known else None,
            "macro_accuracy": fmean(correct[k] / n for k, n in counts.items()) if counts else None,
            "retreat_as_hold": matrix[2][0],
        }
    gains = [(hits["mechanism"][k] - hits["legacy"][k]) / n for k, n in counts.items()]
    retreats = [r for r in known if r.actual == 2]
    return {
        "selected": len(rows),
        "selected_matches": len({r.match for r in rows}),
        "scored": len(known),
        "scored_matches": len(counts),
        "unknown": len(rows) - len(known),
        "missing_meeting": sum(r.actual is None for r in rows),
        "missing_legacy": sum(r.legacy is None for r in rows),
        "actual": [actual[k] for k in range(3)],
        "models": models,
        "paired": {
            **_paired(known),
            "macro_accuracy_gain": fmean(gains) if gains else None,
            "improved": sum(d > 0 for d in gains),
            "tied": sum(d == 0 for d in gains),
            "worse": sum(d < 0 for d in gains),
        },
        "retreat_paired": {
            **_paired(retreats),
            "correct_to_hold": sum(r.legacy == 2 and r.mechanism == 0 for r in retreats),
            "hold_to_correct": sum(r.legacy == 0 and r.mechanism == 2 for r in retreats),
            "both_hold": sum(r.legacy == r.mechanism == 0 for r in retreats),
        },
        "distance": _distance(rows),
        "retreat_distance": _distance(retreats),
        "reinforcement": {
            "own_observed": sum(r.own_tracked for r in rows),
            "enemy_observed": sum(r.enemy_tracked for r in rows),
        },
    }


def _strata(rows):
    return {
        "bands": {k: _stats([r for r in rows if r.band == k]) for k in ("behind", "near", "ahead")},
        "phases": {str(i): _stats([r for r in rows if r.t // 200 == i]) for i in range(3)},
    }


def summarize(records):
    """Summarize verified (before, after, prediction) triples without emitting IDs.

    Comparisons are mechanism vs legacy. Rows of each matrix are observed classes.
    Reinforcement coverage counts eligible prefixes with a tracked trajectory.
    Distance uses all observed meetings, including any with missing legacy forecasts.
    """
    rows = []
    for triple in records:
        try:
            rows.append(_row(*triple))
        except (KeyError, IndexError, TypeError, OverflowError) as exc:
            raise ValueError("Malformed historical wave record") from exc
    if not rows or len({(r.match, r.team, r.t) for r in rows}) != len(rows):
        raise ValueError("Missing or duplicated historical anchors")
    sides = {}
    for team, name in _SIDES.items():
        subset = [r for r in rows if r.team == team]
        sides[name] = {**_stats(subset), **_strata(subset)}
    return {
        "schema": "wave-history/1",
        "classes": list(_CLASSES),
        "nominal_progress": {name: _CENTER[team] for team, name in _SIDES.items()},
        "overall": _stats(rows),
        "sides": sides,
        **_strata(rows),
    }
