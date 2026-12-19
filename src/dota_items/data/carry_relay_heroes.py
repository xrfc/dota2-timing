"""Who could cover this wave? Use motion toward a fixed point, never future attendance."""

from math import dist

from dota_items.sources.carry_response_replay import START

from .carry_exit_actions import BURST, LOW_HP
from .carry_exit_context import _vitals
from .carry_exit_evidence import MOVE, STEP
from .carry_macro import RADIUS
from .carry_relay_wave import continued
from .carry_response_context import LOOK
from .carry_response_mobility import BLOCKING, _speed
from .carry_routes_context import _crosses, _gap, _time, _toward
from .unit_state import decode
from .whole_wave_review import ACCESS

READY = ("working", "beside", "stationed", "approaching")


def risk(start, end, target, enemies, lost, towers):
    def close(p):
        return min(_gap(p, start, end), dist(p, target)) <= RADIUS

    why = []
    if any(close(p) for p in enemies):
        why.append("foe")
    if any(age <= LOOK and close(p) for age, p in lost):
        why.append("fog")
    if any(_crosses(tower.pos, start, end) for tower in towers):
        why.append("tower")
    return why


def leg(point, target, speed, danger):
    end = _toward(point, target, ACCESS)
    return dict(
        distance=round(dist(point, target)),
        walk=_time(dist(point, end), speed),
        risks=risk(point, end, target, *danger),
    ), end


def _flags(gear):
    state = gear["state"]
    if type(state) is not int or not 0 <= state < 2**64:
        return None
    return sorted((BLOCKING | {"disarmed"}) & set(decode(state)))


def condition(track, frames, hits, t):
    """Only delivered events. Lack of a state or life estimate is not a green light."""
    who = track.name
    gear = frames[t]["heroes"][who]["movement"]
    status = _vitals(track, frames, who, t)
    speed = _speed(track, t, gear["speed"])
    flags = _flags(gear)
    before = range(max(START, t - LOOK), t)
    damage = sum(b == who for u in before for _, b in track.obs.damage.get((track.team, u), ()))
    fire = sum(hits.get(u, {}).get("tower_in", 0) for u in before)
    why = []
    if status["hp"] is None:
        why.append("life_unknown")
    elif status["hp"] <= LOW_HP:
        why.append("low")
    if fire:
        why.append("fire")
    if damage:
        why.append("burst" if (status["loss"] or 0) >= BURST else "hit")
    if flags is None or flags:
        why.append("control")
    return dict(
        **status,
        speed=speed["reference"],
        recent=bool(speed["recent"]),
        warnings=why,
        tower_hits=fire,
        incoming=damage,
    )


def on_wave(board, wave, p):
    return min(dist(p, board.creeps[k]) for k in wave.members)


def _task(world, tr, t, wave):
    """Has this teammate been working on the same visible wave or doing something else?"""
    hits = world.hits[tr.name]
    busy = False
    compatible = None
    members = wave.members
    for u in range(t - 1, max(START, t - STEP) - 1, -1):
        b = world.boards[u]
        members = continued(world.boards[u + 1], b, members)
        actions = hits.get(u, {})
        if any(actions.get(k) for k in ("neutral", "tower", "travel_cast")) or any(
            a == tr.name for a, _ in tr.obs.damage.get((tr.team, u), ())
        ):
            busy = True
        if actions.get("creep"):
            here = tr.point(u)
            near = {k for k, p in b.creeps.items() if here and dist(here, p) <= ACCESS}
            if not near or not near <= members:
                busy = True
            elif compatible is None:
                compatible = u
    return busy, compatible


def _ally(world, name, t, wave, danger):
    tr = world.people[name]
    point = tr.point(t)
    if point is None:
        return None
    hits = world.hits[name]
    status = condition(tr, world.frames, hits, t)
    trip, _ = leg(point, wave.point, status["speed"], danger)
    gap = on_wave(world.boards[t], wave, point)
    fit = trip["walk"]
    delta = None
    stable = t - STEP >= START and tr.continuous(t - STEP, t)
    if stable:
        delta = round(dist(tr.point(t - STEP), wave.point) - dist(point, wave.point))
    close = gap <= ACCESS
    previous = range(max(START, t - STEP), t)
    busy, prior = _task(world, tr, t, wave)
    if status["warnings"]:
        reason = "unavailable"
    elif not stable:
        reason = "unconfirmed"
    elif delta <= -MOVE:
        reason = "leaving"
    elif busy:
        reason = "busy"
    elif close:
        if risk(point, point, point, *danger):
            reason = "guarded"
        else:
            reason = "working" if prior is not None else "beside"
    elif trip["risks"]:
        reason = "guarded"
    elif wave.eta is None:
        reason = "no_clock"
    elif all(dist(tr.point(s), wave.point) <= ACCESS for s in range(t - STEP, t + 1)):
        reason = "stationed"
    elif fit is None:
        reason = "speed"
    elif fit > wave.eta:
        reason = "late"
    elif delta >= MOVE and all(
        dist(tr.point(s), wave.point) > dist(tr.point(s + 1), wave.point) for s in previous
    ):
        reason = "approaching"
    else:
        reason = "passing"
    return dict(
        **status,
        **trip,
        front=round(gap),
        gain=delta,
        busy=busy,
        previous=prior if stable else None,
        state=reason,
        ready=reason in READY,
        eta=0 if close else fit,
    )


def coverage(world, t, wave, danger, labels):
    """Labels are local to this clip. An unobserved teammate is never substituted."""
    if not wave:
        return []
    rows = []
    for name, label in labels.items():
        candidate = _ally(world, name, t, wave, danger)
        if candidate:
            rows.append(dict(label=label, **candidate))

    def order(r):
        return (
            not r["ready"],
            READY.index(r["state"]) if r["ready"] else len(READY),
            min(r["distance"], r["front"]),
            r["label"],
        )

    return sorted(rows, key=order)
