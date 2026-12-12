"""Pre-anchor, observer-side alternatives to the frozen whole-wave rules.

Speeds, straight-line reach and stationary residual fights are engineering controls.
They do not establish paths, effective movement, player intent or optimal play.
"""

import math
from statistics import median

from . import whole_wave_review as wave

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
