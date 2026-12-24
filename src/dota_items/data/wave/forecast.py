"""Wave observation diagnostics, propagation forecast and access windows."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from statistics import fmean, median

from .. import whole_wave_review as wave

# --- from wave_observation.py ---


def _verify(before, after, index):
    """Reproduce the old decision and grade from the same side and exact cutoff."""
    t, team, frames = before["t"], before["team"], index["frames"]
    if type(t) is not int or t not in wave.ANCHORS or team != index["team"]:
        raise ValueError("Unexpected wave anchor or perspective")
    history = [frames[s] for s in range(t - 29, t + 1) if s in frames]
    if any(
        type(frames[s]["t"]) is not int or frames[s]["t"] != s
        for s in range(t - 29, t + wave.HORIZON + 1)
        if s in frames
    ):
        raise ValueError("Misaligned wave observation clock")
    # Exactly 30 seconds contain only one possible decision second.
    if wave.freeze_match(before["match"], team, history) != [before]:
        raise ValueError("Decision differs from the frozen wave or its source history")
    if wave.grade_wave(before, (), index=index) != after:
        raise ValueError("Mismatched wave identity, follow-up data or original verdict")


def _meeting_gaps(before, after, frames):
    """Identify the first unverifiable bracket, not an inferred reason a unit vanished."""
    if after["meeting"] is not None:
        return []
    own, enemy = (after["cohorts"][side] for side in ("own", "enemy"))
    launch, end = before["launch"], after["end"]
    gaps = []
    if not own:
        gaps.append("own_cohort_unverified")
    if not enemy:
        gaps.append("enemy_cohort_unverified")
    missing = any(s not in frames for s in range(launch, end + 1))
    if gaps:
        return gaps + (["missing_frame"] if missing else [])

    # #90 discards a meeting that has already occurred by the anchor.
    if wave._meeting(frames, launch, end, own, enemy):
        return ["meeting_at_or_before_anchor"]
    last = None
    saw_pair = saw_contact = False
    for s in range(launch + 1, end + 1):
        pair = wave._closest(frames[s], own, enemy) if s in frames else None
        if pair is not None:
            saw_pair = True
            if pair[0] <= wave.CONTACT:
                saw_contact = True
                previous = frames.get(s - 1, {}).get("creeps", ())
                if last is None or any(wave._find(previous, key) is None for key in pair[1:3]):
                    gaps.append("contact_without_prior_separation")
                    break
        last = pair
    if not saw_pair:
        gaps.append("no_joint_observation")
    elif not saw_contact:
        gaps.append("no_contact_observed")
    elif not gaps:
        gaps.append("contact_not_sustained")
    if missing:
        gaps.append("missing_frame")
    return gaps


def _window(before, after, frames, deaths):
    evidence = after["access"]
    if after["meeting"] is None:
        return ["meeting_unverified"], None, None
    actor, foe = before["actor"], 5 - before["team"]
    start, stop = evidence["start"], evidence["end"]
    missing = set()
    if stop - start < 12:
        missing.add("window_truncated")
    for s in range(start, stop + 1):
        if s not in frames:
            missing.add("missing_frame")
            continue
        frame = frames[s]
        hero = wave._find(frame["heroes"], actor)
        dead = deaths is not None and (s, actor) in deaths
        if hero and dead:
            raise ValueError("Dead and living actor at the same sample")
        if not hero:
            missing.add("actor_dead" if dead else "actor_unobserved")
        if not any(
            c["team"] == foe and c["id"] in after["cohorts"]["enemy"] for c in frame["creeps"]
        ):
            missing.add("enemy_unobserved")
    # Fixed reporting priority for overlap. The flags retain every observed gap.
    order = (
        "actor_dead",
        "missing_frame",
        "window_truncated",
        "actor_unobserved",
        "enemy_unobserved",
    )
    return [name for name in order if name in missing], not missing, stop - start


def _diagnosis(check, gaps):
    missing_prediction = check["expected"] is None
    if missing_prediction:
        gaps.append("missing_prediction")
    if check["observed"] is None:
        reason = gaps[0]
    else:
        reason = "missing_prediction" if missing_prediction else None
    if (reason is not None) != (check["verdict"] == "unknown"):
        raise ValueError("Diagnosis and frozen scoring denominator disagree")
    return {"reason": reason, "flags": gaps}


def diagnose(before, after, index, deaths=None):
    """Explain missing labels without converting incomplete windows to negatives.

    Pass the matching prepare_followup index. Optional deaths contains (second,
    actor ID) pairs confirmed dead *at that snapshot*. Absence alone is ambiguous.
    A complete access window has 13 consecutive observations including both ends.
    Incomplete positive observations retain their original positive verdict.
    """
    _verify(before, after, index)
    meeting, access = after["checks"]
    frames = index["frames"]
    gaps, complete, seconds = _window(before, after, frames, deaths)
    return {
        "meeting": _diagnosis(meeting, _meeting_gaps(before, after, frames)),
        "access": {
            **_diagnosis(access, gaps),
            "complete": complete,
            "window_seconds": seconds,
            "touch_t": after["access"]["t"],
            "last_hits": after["access"].get("last_hits"),
        },
    }


# --- from wave_forecast.py ---

MARCH = 325.0
WALK = 300.0
STEP = 0.5
DIRECTIONS = {"hold": 0, "push": 1, "retreat": 2}
KINDS = ("melee", "ranged", "flagbearer", "siege")


def _prefix(before, frames):
    """Read a chronological stream, stopping immediately after the selected second."""
    t = before["t"]
    history = []
    previous = -1
    for f in frames:
        sec = f["t"]
        if type(sec) is not int or sec <= previous:
            raise ValueError("Expected unique ordered opening seconds")
        previous = sec
        if sec > t:
            break
        if sec >= t - 29:
            for field in ("heroes", "creeps"):
                if len({u["id"] for u in f[field]}) != len(f[field]):
                    raise ValueError("Ambiguous unit identity in visible history")
            history.append(f)
        if sec == t:
            break
    # The last 30 seconds contain only one scheduled anchor. Reproduce all of
    # its visible evidence, role, front, old claims and fingerprint before use.
    if wave.freeze_match(before["match"], before["team"], history) != [before]:
        raise ValueError("History differs from the frozen wave anchor")
    return {f["t"]: f for f in history}


def _past(frames, unit, t, lag, field="creeps"):
    """No velocities or health deltas across a missing second or entity change."""
    for second in range(t - 1, t - lag - 1, -1):
        prev = wave._find(frames.get(second, {}).get(field, ()), unit["id"])
        if prev is None or prev["team"] != unit["team"]:
            return None
    return prev


def _composition(group):
    counts = {k: sum(c.get("kind") == k for c in group) for k in KINDS}
    hp = [c["hp"] for c in group]
    fractions = [c["hp"] / c["max_hp"] for c in group if (c.get("max_hp") or 0) > 0]
    return {
        **counts,
        "other_kind": len(group) - sum(counts.values()),
        "count": len(group),
        "total_hp": sum(hp),
        "min_hp": min(hp),
        "median_hp": median(hp),
        "missing_max_hp": len(group) - len(fractions),
        "low_hp": sum(x <= 0.25 for x in fractions) if len(fractions) == len(group) else None,
    }


def _loss(group, frames, t, lag):
    pairs = [(c, _past(frames, c, t, lag)) for c in group]
    losses = [max(0, prev["hp"] - c["hp"]) for c, prev in pairs if prev is not None]
    return len(losses), sum(losses) / lag if losses else None


def _history(before, frames, groups):
    t, team, front = before["t"], before["team"], before["front"]
    stats = {}
    for lag in (2, 6, 12):
        past = []
        for side, units in groups.items():
            lead = wave._find(units, front[side + "_id"])
            past.append(_past(frames, lead, t, lag))
            n, loss = _loss(units, frames, t, lag)
            stats[f"{side}_tracked_{lag}"] = n
            stats[f"{side}_loss_per_s_{lag}"] = loss
            prior = frames.get(t - lag)
            # Change in the observed *population* can include arrivals and
            # visibility changes. It must not be read as a count of deaths.
            stats[f"{side}_count_delta_{lag}"] = (
                len(units) - wave._balance(prior, front, team)[side]["n"] if prior else None
            )
        stats[f"lead_speed_{lag}"] = (
            (wave._progress(front, team) - wave._progress(wave._mid(*past), team)) / lag
            if all(past)
            else None
        )
    return stats


def _movement(actor, frames, t, point):
    prior = _past(frames, actor, t, 2, "heroes")
    closing = speed = velocity = None
    if prior:
        vx, vy = ((actor[k] - prior[k]) / 2 for k in ("x", "y"))
        speed = math.hypot(vx, vy)
        closing = (wave._d(prior, point) - wave._d(actor, point)) / 2
        scale = WALK / max(WALK, speed)
        velocity = (vx * scale, vy * scale)
    f = frames[t]
    enemies = [u for u in f["heroes"] if u["team"] != actor["team"]]
    allies = [u for u in f["heroes"] if u["team"] == actor["team"] and u["id"] != actor["id"]]
    # Some precomputed contacts reach back to the opening. Only actual
    # sightings within this packet's 30-second prefix are inputs.
    last = [
        sec
        for sec, frame in frames.items()
        if any(h["team"] != actor["team"] for h in frame["heroes"])
    ]
    stats = {
        "speed_2": speed,
        "closing_2": closing,
        "hp": actor["hp"],
        "lh": actor["lh"],
        "allies_near": sum(wave._d(actor, u) <= 1800 for u in allies),
        "enemies_near": sum(wave._d(actor, u) <= 1800 for u in enemies),
        "enemy_nearest": min((wave._d(actor, u) for u in enemies), default=None),
        "enemy_last_seen_age": t - max(last) if last else None,
        "visible_seconds": sum(
            wave._find(frame["heroes"], actor["id"]) is not None for frame in frames.values()
        ),
    }
    return stats, velocity


def _axis(p, team):
    # Approximate a side lane as orthogonal segments. A unit of projected
    # travel along x+y corresponds to 1/sqrt(2) in the original shift label.
    return (p["x"] + p["y"]) * (1 if team == 2 else -1)


def _offset(front, team, shift):
    delta = shift * (1 if team == 2 else -1) / math.sqrt(2)
    return {axis: front[axis] + delta for axis in ("x", "y")}


def _reinforcement(frames, before, owner, residual):
    """Infer progress only from visible staging and an unbroken trajectory.

    Opposing units hidden at spawn frequently have no usable estimate. The
    nominal march then serves as an explicit fallback, never as a sighting.
    """
    t, team, start = before["t"], before["team"], before["launch"]
    x, y = wave.ORIGINS[owner, before["lane"]]
    origin = {"x": x, "y": y}
    candidates = {}
    for c in frames[t]["creeps"]:
        if c["team"] != owner:
            continue
        initial = _past(frames, c, t, t - start)
        if not initial or wave._d(initial, origin) > 520:
            continue
        progress = _axis(c, owner) - _axis(origin, owner)
        if progress >= 850:
            candidates[c["id"]] = progress

    progress = median(candidates.values()) if candidates else None
    advance = progress if progress is not None else MARCH * (t - start)
    position = _axis(origin, team) + (advance if team == owner else -advance)
    old = [c for c in residual if c["id"] not in candidates]
    _, loss = _loss(old, frames, t, 2)
    duration = min(wave.HORIZON, sum(c["hp"] for c in old) / loss) if loss else None
    return position, {"tracked": len(candidates), "progress": progress, "block_s": duration}


def _propagate(left, right, center, own_block, enemy_block):
    """March toward contact, waiting at the opposite residual engagement."""
    for half in range(1, int(wave.HORIZON / STEP) + 1):
        t = half * STEP
        # A missing consumption estimate imposes no extra wait.
        limit = center - wave.CONTACT if enemy_block and t <= enemy_block else math.inf
        left = max(left, min(left + STEP * MARCH, limit))
        limit = center + wave.CONTACT if own_block and t <= own_block else -math.inf
        right = min(right, max(right - STEP * MARCH, limit))
        if right - left <= wave.CONTACT:
            return (left + right) / 2, t, 0
    return (left + right) / 2, float(wave.HORIZON), 1


def _margin(actor, point, seconds):
    deadline = min(wave.HORIZON, seconds + 12)
    return deadline - max(0, wave._d(actor, point) - wave.ACCESS) / WALK


def access_rule(geometry, point, seconds, *, dynamic: bool) -> int:
    """Evaluate the same static or reach rule on a supplied relative time and point."""
    if (
        not isinstance(dynamic, bool)
        or type(seconds) not in (int, float)
        or not math.isfinite(seconds)
        or not 0 <= seconds <= wave.HORIZON
    ):
        raise ValueError("Expected a relative encounter time within the scoring horizon")
    actor = geometry["actor"]
    if not math.isfinite(wave._d(actor, point)):
        raise ValueError("Invalid geometry")
    if dynamic:
        return int(_margin(actor, point, seconds) >= 0)
    return int(wave._d(actor, point) <= 950)


def _motion(geometry, velocity, fallback):
    if velocity is None:
        return fallback
    actor, point = geometry["actor"], geometry["point"]
    x, y = (actor[k] - point[k] for k in ("x", "y"))
    u, v = velocity
    speed_sq = u * u + v * v
    start = geometry["seconds"]
    closest = -(x * u + y * v) / speed_sq if speed_sq else start
    dt = min(max(start, closest), start + 12, wave.HORIZON)
    return int(math.hypot(x + dt * u, y + dt * v) <= wave.ACCESS)


def predict(before, frames):
    """Generate features and fixed guesses from one observer's visible prefix."""
    history = _prefix(before, frames)
    t, team, front = before["t"], before["team"], before["front"]
    f = history[t]
    actor = wave._find(f["heroes"], before["actor"])
    balance = before["balance"]
    groups = {
        side: [c for c in f["creeps"] if c["id"] in row["ids"]] for side, row in balance.items()
    }
    own, enemy = (balance[k]["hp_units"] for k in ("own", "enemy"))
    gap = own - enemy if None not in (own, enemy) else None
    old = before["claims"][0]["expected"]
    # If #90 abstains, retain its missing value separately and use the front
    # itself as the fallback reference point for these new controls.
    offset = {wave.MOVE["push"]: 650, wave.MOVE["retreat"]: -650}.get(old, 0)
    point = _offset(front, team, offset)
    state = {
        "time": t,
        "side": team,
        "front_progress": wave._progress(front, team),
        "actor_distance": wave._d(front, actor),
        "static_distance": wave._d(point, actor),
        "hp_gap": gap,
    }
    composition = {
        side + "_" + key: val
        for side, units in groups.items()
        for key, val in _composition(units).items()
    }
    past = _history(before, history, groups)
    hero, velocity = _movement(actor, history, t, point)
    left, a = _reinforcement(history, before, team, groups["own"])
    right, b = _reinforcement(history, before, 5 - team, groups["enemy"])
    center = _axis(front, team)
    seconds = min(float(wave.HORIZON), max(0.0, (right - left - wave.CONTACT) / (2 * MARCH)))
    meeting, eta, censored = _propagate(left, right, center, a["block_s"], b["block_s"])
    shift = (meeting - center) / math.sqrt(2)
    aim = _offset(front, team, shift)
    geometry = {
        "actor": wave._position(actor),
        "point": point,
        "seconds": seconds,
        "mechanism_point": aim,
        "mechanism_seconds": eta,
    }
    reach = access_rule(geometry, point, seconds, dynamic=True)
    mechanism = {
        **{"own_" + k: v for k, v in a.items()},
        **{"enemy_" + k: v for k, v in b.items()},
        "free_eta": seconds,
        "own_distance": center - left,
        "enemy_distance": right - center,
        "free_margin": _margin(actor, point, seconds),
        "shift": shift,
        "blocked_eta": eta,
        "censored": censored,
        "blocked_margin": _margin(actor, aim, eta),
    }
    features = {
        label: {label + "_" + k: value for k, value in section.items()}
        for label, section in (
            ("state", state),
            ("composition", composition),
            ("history", past),
            ("hero", hero),
            ("mechanism", mechanism),
        )
    }
    if any(v is not None and not math.isfinite(v) for g in features.values() for v in g.values()):
        raise ValueError("Non-finite visible feature")
    trend = (past["lead_speed_2"] or 0.0) * seconds
    guesses = {
        "meeting": {
            "hold": 0,
            "trend": DIRECTIONS[wave._direction(trend)],
            "mechanism": DIRECTIONS[wave._direction(shift)],
        },
        "access": {
            "static": access_rule(geometry, point, seconds, dynamic=False),
            "reach": reach,
            "motion": _motion(geometry, velocity, reach),
            "mechanism": access_rule(geometry, aim, eta, dynamic=True),
        },
    }
    return {"features": features, "guesses": guesses, "geometry": geometry}


# --- from wave_access.py ---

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
