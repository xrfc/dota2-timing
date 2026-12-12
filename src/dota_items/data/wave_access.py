"""Post-reveal audit of the original access rule and its missed arrivals."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import fmean

from . import whole_wave_review as wave

OUTCOMES = ("reached", "outside", "access_unknown", "meeting_unknown")
RULES = ("static", "reach", "motion", "mechanism", "observed_static", "observed_reach")


@dataclass(frozen=True)
class Access:
    key: tuple[int, int, int]
    expected: int
    outcome: str
    complete: bool | None
    reason: str | None
    controls: tuple
    boundary: bool
    # Only populated for the static rule's false negatives.
    delay: int | None = None
    required: float | None = None
    displacement: float | None = None


def _point(frame, layer, key, side):
    matches = [p for p in frame[layer] if p["id"] == key]
    if len(matches) != 1 or matches[0]["team"] != side:
        raise ValueError("Missing, repeated or mismatched access participant")
    p = matches[0]
    if any(type(p[k]) not in (int, float) or not math.isfinite(p[k]) for k in ("x", "y")):
        raise ValueError("Invalid access position")
    return p


def _check_window(after, result):
    """Reconcile the labelled time span before grouping either hits or misses."""
    meeting, access = after["meeting"], after["access"]
    if meeting is None:
        if result["window_seconds"] is not None or access["t"] is not None:
            raise ValueError("Unexpected entry evidence without a meeting")
        return
    start, stop = access["start"], access["end"]
    if (
        not all(
            type(t) is int
            for t in (start, stop, meeting["t"], after["end"], result["window_seconds"])
        )
        or start != meeting["t"]
        or stop != min(after["end"], start + 12)
        or stop < start
        or result["window_seconds"] != stop - start
        or (result["complete"] and stop - start != 12)
    ):
        raise ValueError("Inconsistent access interval")
    touch = access["t"]
    if touch is not None and (
        type(touch) is not int or type(result["touch_t"]) is not int or not start <= touch <= stop
    ):
        raise ValueError("Invalid access sample second")


def measure(packet, after, result):
    """Consume only a reproduced decision and its verified original follow-up."""
    before, geometry = packet["before"], packet["geometry"]
    team, t, actor = before["team"], before["t"], before["actor"]
    anchor = before["frames"][-1]
    origin = _point(anchor, "heroes", actor, team)
    distance = wave._d(origin, geometry["point"])
    guesses = packet["guesses"]["access"]
    expected, observed = result["expected"], result["observed"]
    if (
        anchor["t"] != t
        or after["id"] != before["id"]
        or before["fingerprint"] != after["fingerprint"]
        or geometry["actor"] != wave._position(origin)
        or not math.isfinite(distance)
        or type(guesses["static"]) is not int
        or type(expected) is not int
        or expected != int(distance <= 950)
        or guesses["static"] != expected
    ):
        raise ValueError("Different decision or static access prediction")
    meeting = after["meeting"]
    _check_window(after, result)
    complete, reason = result["complete"], result["reason"]
    touch = result["touch_t"]
    if (
        (meeting is None) != (result["oracle"] is None)
        or (meeting is None) != (complete is None)
        or (meeting is None) != (reason == "meeting_unverified")
        or (meeting is not None and type(complete) is not bool)
        or (observed is None) != (reason is not None)
        or (observed == 1) != (touch is not None)
        or touch != after["access"]["t"]
    ):
        raise ValueError("Inconsistent access evidence")
    if observed is None:
        if complete or reason not in {
            "meeting_unverified",
            "actor_dead",
            "actor_unobserved",
            "missing_frame",
            "window_truncated",
            "enemy_unobserved",
        }:
            raise ValueError("Invalid evidence for missing access label")
        outcome = "access_unknown" if meeting else "meeting_unknown"
        controls = ()
    else:
        if type(observed) is not int or observed not in (0, 1) or (not observed and not complete):
            raise ValueError("Expected observed entry or complete outside evidence")
        outcome = "reached" if observed else "outside"
        controls = tuple(guesses[k] for k in RULES[:4]) + tuple(
            result["oracle"][k] for k in ("static", "reach")
        )
        if any(type(x) is not int or x not in (0, 1) for x in controls):
            raise ValueError("Invalid access control")
    key = before["match"], team, t
    row = (key, expected, outcome, complete, reason, controls, round(distance) == 950)
    if not observed:
        return Access(*row)
    access = after["access"]
    enemy = access["enemy_id"]
    delay = touch - meeting["t"]
    frames = [f for f in after["frames"] if f["t"] == touch]
    if (
        enemy not in after["cohorts"]["enemy"]
        or len(frames) != 1
        or type(frames[0]["t"]) is not int
    ):
        raise ValueError("Missing or different entry sample")
    hero = _point(frames[0], "heroes", actor, team)
    creep = _point(frames[0], "creeps", enemy, 5 - team)
    if wave._d(hero, creep) > wave.ACCESS:
        raise ValueError("Registered entry outside the original radius")
    if expected:
        return Access(*row)
    # Fix this one observed creep position at the recorded second. The distance
    # to its disk is a lower bound on displacement, not a shortest game path.
    required = max(0.0, wave._d(origin, creep) - wave.ACCESS)
    moved = wave._d(origin, hero)
    if required > moved + 1e-8:
        raise ValueError("Entry contradicts the geometric bound")
    return Access(*row, delay, required, moved)


def _count(rows):
    return {"cases": len(rows), "matches": len({r.key[0] for r in rows})}


def _bounds(rows):
    group = _count(rows)
    return {
        **group,
        "original_position_in_radius": sum(r.required == 0 for r in rows),
        "mean_required": round(fmean(r.required for r in rows), 6) if rows else None,
        "mean_displacement": round(fmean(r.displacement for r in rows), 6) if rows else None,
    }


def _paired(rows, index):
    """The baseline always predicts arrival. Each game contributes one accuracy difference."""
    by_match = defaultdict(list)
    for row in rows:
        change = 0 if row.controls[index] else 1 if row.outcome == "outside" else -1
        by_match[row.key[0]].append(change)
    changes = Counter(x for values in by_match.values() for x in values)
    differences = [fmean(values) for values in by_match.values()]
    return {
        "corrected_outside": changes[1],
        "lost_reached": changes[-1],
        "accuracy_delta_match_mean": round(fmean(differences), 8) if rows else None,
        "better_tied_worse": [
            sum(x > 0 for x in differences),
            differences.count(0),
            sum(x < 0 for x in differences),
        ],
    }


def summarize(rows):
    if len(rows) != len({r.key for r in rows}):
        raise ValueError("Repeated wave decision")
    scored = [r for r in rows if r.controls]
    missed = [r for r in scored if r.delay is not None]
    by_status = {k: [r for r in rows if r.outcome == k] for k in OUTCOMES}
    return {
        "eligible": _count(rows),
        "scored": _count(scored),
        "observed": {k: _count(group) for k, group in by_status.items()},
        "predictions": {
            name: {
                k: _count([r for r in group if r.expected == expected])
                for k, group in by_status.items()
            }
            for expected, name in enumerate(("outside", "reached"))
        },
        "shown_as_950": {
            name: sum(r.boundary and r.expected == expected for r in rows)
            for expected, name in enumerate(("outside", "reached"))
        },
        "paired_to_always_reached": {name: _paired(scored, i) for i, name in enumerate(RULES)},
        "reached_with_incomplete_window": _count(
            [r for r in by_status["reached"] if not r.complete]
        ),
        "unknown_reasons": dict(Counter(r.reason for r in rows if r.reason)),
        "missed": {
            "all": _bounds(missed),
            "at_meeting": _bounds([r for r in missed if not r.delay]),
            "later": _bounds([r for r in missed if r.delay]),
        },
    }
