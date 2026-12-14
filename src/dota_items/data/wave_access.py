"""Post-reveal audit of the original access rule and its missed arrivals."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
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


def _gap(a, b, n, m):
    return round(float(100 * (Fraction(a, n) - Fraction(b, m))), 6)


def window_bounds(predicted_outside, predicted_reached, incomplete_reached):
    """In each prediction group use counts of outside, reached, access-unknown.

    The stricter complete-window subset and the missing-outcome envelope
    are separate sensitivity checks. Never allocate rows without a meeting.
    """
    a, b, u = predicted_outside
    c, d, v = predicted_reached
    p = incomplete_reached
    if (
        any(type(x) is not int or x < 0 for x in (a, b, c, d, u, v, p))
        or p > b + d
        or min(a, c) == 0
    ):
        raise ValueError("Expected valid counts with confirmed non-arrivals in both groups")
    n, m = a + b, c + d
    # x counts incomplete positive windows among the b missed arrivals.
    lo, hi = max(0, p - d), min(b, p)
    return {
        "scored": {
            "cases": n + m,
            "outside_among_predicted_outside": [a, n],
            "outside_among_predicted_reached": [c, m],
            "outside_gap_pp": _gap(a, c, n, m),
            "net_correct_vs_always_reached": a - b,
        },
        "known_meeting_outer_bounds": {
            "cases": n + m + u + v,
            "outside_among_predicted_outside": [[a, n + u], [a + u, n + u]],
            "outside_among_predicted_reached": [[c, m + v], [c + v, m + v]],
            "outside_gap_pp": [_gap(a, c + v, n + u, m + v), _gap(a + u, c, n + u, m + v)],
            "net_correct_vs_always_reached": [a - b - u, a - b + u],
        },
        "complete_windows_outer_bounds": {
            "cases": n + m - p,
            "incomplete_among_missed": [lo, hi],
            "outside_among_predicted_outside": [[a, n - lo], [a, n - hi]],
            "outside_among_predicted_reached": [[c, m - p + hi], [c, m - p + lo]],
            "outside_gap_pp": [_gap(a, c, n - lo, m - p + lo), _gap(a, c, n - hi, m - p + hi)],
            "net_correct_vs_always_reached": [a - b + lo, a - b + hi],
        },
    }


def summarize_windows(rows, original):
    """Audit the existing observation flags. No new outcome, imputation or forecast."""
    rows = list(rows)
    for r in rows:
        if (
            r.outcome not in OUTCOMES
            or type(r.expected) is not int
            or r.expected not in (0, 1)
            or (r.outcome == "meeting_unknown") != (r.complete is None)
            or (r.complete is not None and type(r.complete) is not bool)
            or (r.outcome == "outside" and not r.complete)
            or (r.outcome == "access_unknown" and r.complete)
            or (r.outcome in {"reached", "outside"}) != bool(r.controls)
            or (r.controls and (len(r.controls) != len(RULES) or r.controls[0] != r.expected))
            or any(type(x) is not int or x not in (0, 1) for x in r.controls)
        ):
            raise ValueError("Inconsistent access or window state")
    table = summarize(rows)
    if any(original[k] != v for k, v in table.items()):
        raise ValueError("Different original access table")
    predictions = table["predictions"]
    known = [r for r in rows if r.outcome in {"reached", "outside"}]
    full = [r for r in known if r.complete]
    partial = [r for r in known if not r.complete]

    def counts(name):
        return tuple(
            predictions[name][k]["cases"] for k in ("outside", "reached", "access_unknown")
        )

    limits = window_bounds(counts("outside"), counts("reached"), len(partial))
    affected = {r.key[0] for r in rows if r.outcome == "access_unknown" and r.expected == 0}
    worse = table["paired_to_always_reached"]["static"]["better_tied_worse"][2]
    limits["known_meeting_outer_bounds"]["matches_still_worse_at_least"] = max(
        0, worse - len(affected)
    )
    # Report only the original two guesses. No outcome of an unobserved second
    # is filled in, even when its possible effect on counts can be bounded.
    missed_partial = [r for r in partial if r.expected == 0]
    return {
        "complete": {
            **_count(full),
            "outside": _count([r for r in full if r.outcome == "outside"]),
            "reached": _count([r for r in full if r.outcome == "reached"]),
            "static_vs_always_reached": _paired(full, 0),
        },
        "incomplete_reached": {
            **_count(partial),
            "missed_by_static": _count(missed_partial),
            "predicted_by_static": _count([r for r in partial if r.expected == 1]),
        },
        "meeting_unknown_excluded": table["observed"]["meeting_unknown"]["cases"],
        "from_original_counts": limits,
    }
