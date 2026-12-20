"""Build a post-contact pause using samples through t and only previously delivered events."""

from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_defense_map import tower_hit
from .carry_exit_actions import FARM_REACH
from .carry_exit_context import TOWER_DANGER
from .carry_exit_evidence import MOVE, STEP, retreating
from .carry_exit_window import local_hits
from .carry_journey_map import JUMP, ratio
from .carry_macro import RADIUS
from .carry_relay_heroes import condition, risk
from .carry_relay_wave import forecast, same_tower
from .carry_response_context import LOOK
from .carry_response_mobility import DETOUR
from .carry_routes_context import _path, _prior, _time, _toward
from .transition_receipts import RESOURCES
from .unit_state import decode
from .whole_wave_review import ACCESS


def locations(board, kind):
    return board.creeps if kind == "creep" else board.wild


def tracked(world, kind, key, start, t):
    """Require the same generation and class, visible at each step, with bounded motion."""
    prev = None
    for u in range(start, t + 1):
        now = locations(world.boards[u], kind).get(key)
        if now is None or (prev is not None and dist(prev, now) > JUMP):
            return False
        prev = now
    return True


def _help(world, t):
    """Retain a recently hit ally just outside local combat range, even after separation."""
    tr = world.track
    samples = range(max(START, t - LOOK), t)
    records = {}
    for u in samples:
        for source, target in tr.obs.damage.get((tr.team, u), ()):
            if target in world.people and target != tr.name:
                records.setdefault(target, []).append((u, source))
    exposed = []
    uncertain = distant = 0
    for key, hits in records.items():
        ally = world.people[key]
        at = hits[-1][0]
        if not ally.continuous(at, t):
            uncertain += 1
            continue
        gap = dist(tr.point(t), ally.point(t))
        involved = any((a, key) in local_hits(tr, u) for u, a in hits)
        if gap > FARM_REACH and not involved:
            distant += 1
            continue
        gain = retreating(tr, key, t)
        exposed.append(
            dict(
                age=t - at,
                hp=ratio(ally.views[t].hp),
                attackers=len({a for _, a in hits}),
                distance=round(gap),
                back=None if gain is None else gain >= MOVE,
            )
        )
    return dict(
        pressure=sorted(exposed, key=lambda p: (p["age"], p["distance"])),
        lost=uncertain,
        distant=distant,
    )


def _times(here, point, rate):
    length = max(0, dist(here, point) - ACCESS)
    return dict(direct=_time(length, rate), detour=_time(length * DETOUR, rate))


def interception(world, t, key):
    """Keep the tower identity internal. Break no tie by an arbitrary entity ID."""
    board = world.boards[t]
    here = world.track.point(t)
    choices = []
    for tower in board.own:
        if t - STEP < START or not all(
            any(same_tower(tower, g) for g in world.boards[u].own) for u in range(t - STEP, t)
        ):
            continue
        projected = forecast(world.boards, t, key, tower)
        if projected is None:
            continue
        eta, place = projected
        choices.append(((eta, not tower.falling, dist(here, place), tower.pos), tower, place))
    if not choices:
        return None
    best = min(choices, key=lambda row: row[0])
    return best if sum(c[0] == best[0] for c in choices) == 1 else None


def _wave(world, t, key, rate, threats):
    """Separate reaching the current resource from reaching its projected tower entry."""
    projection = interception(world, t, key)
    if projection is None:
        return None
    order, tower, place = projection
    here = world.track.point(t)
    end = _toward(here, place, ACCESS)
    return dict(
        eta=order[0],
        falling=tower.falling,
        loss=tower.loss,
        risks=risk(here, end, place, *threats),
        **_times(here, place, rate),
    )


def _shared(world, t, kind, key, point):
    """Another hero's presence and same-class work are not a promise to take this wave."""
    nearby = active = 0
    for name, other in world.people.items():
        if name == world.track.name:
            continue
        pos = other.point(t)
        if pos is None or dist(pos, point) > ACCESS:
            continue
        nearby += 1
        for u in range(t - 1, max(START, t - STEP) - 1, -1):
            if not other.continuous(u, t) or not tracked(world, kind, key, u, t):
                break
            if (
                world.hits[name].get(u, {}).get(kind)
                and dist(other.point(u), locations(world.boards[u], kind)[key]) <= ACCESS
            ):
                active += 1
                break
    return nearby, active


def _nearest(world, t, kind, rate, threats):
    tr = world.track
    board = world.boards[t]
    points = locations(board, kind)
    here = tr.point(t)
    if not points:
        return None, None
    key = min(points, key=lambda key: (dist(here, points[key]), points[key], key))
    pos = points[key]
    distance = dist(pos, here)
    towers = [(g.pos, g.key) for g in board.enemy]
    info = {}
    _path(info, pos, here, rate, tr.views[t], threats[1], towers, push=False)
    nearby, active = _shared(world, t, kind, key, pos)
    why = []
    if distance > FARM_REACH:
        why.append("far")
    if info["walk"] is None:
        why.append("speed")
    if info["threats"]:
        why.append("guarded")
    if info["fog"] is not None and info["fog"] <= LOOK:
        why.append("fog")
    if info["crossing"] or any(dist(g.pos, pos) <= TOWER_DANGER for g in board.enemy):
        why.append("tower")
    if info.get("return_foes") is None:
        why.append("escape")
    elif (
        info["return_foes"]
        or info["return_tower"]
        or (info["return_fog"] is not None and info["return_fog"] <= LOOK)
    ):
        why.append("return")
    if active:
        why.append("shared")
    near = [x for x, p in points.items() if dist(p, here) <= ACCESS]
    prior = t > START and tracked(world, kind, key, t - 1, t)
    tied = sum(dist(a, here) == distance for a in points.values()) > 1
    if tied:
        why.append("tied")
    wave = _wave(world, t, key, rate, threats) if kind == "creep" and not tied else None
    return dict(
        distance=round(distance),
        close=key in near,
        near=len(near),
        continuous=prior,
        tied=tied,
        observed=len(points),
        blocks=why,
        allies=nearby,
        active=active,
        wave=wave,
        relief=kind == "creep" and any(g.falling and dist(g.pos, pos) <= RADIUS for g in board.own),
        **_times(here, pos, rate),
    ), key


def _siege(world, t, threats):
    tr = world.track
    here = tr.point(t)
    b = world.boards[t]
    # Continuing pressure requires an existing wave and either personal work or a partner.
    rows = []
    for g in b.enemy:
        if dist(g.pos, here) > RADIUS:
            continue
        wave = sum(dist(p, g.pos) <= RADIUS for p in b.allied)
        allies = sum(dist(p, g.pos) <= RADIUS for p in tr.views[t].allies)
        hit = any(
            tr.continuous(u, t) and tower_hit(world, u, g) for u in range(max(START, t - LOOK), t)
        )
        foes = any(dist(p, g.pos) <= RADIUS for p in threats[0])
        fog = any(age <= LOOK and dist(p, g.pos) <= RADIUS for age, p in threats[1])
        ready = bool(wave and (hit or (allies and g.falling)) and not foes and not fog)
        rows.append(
            dict(
                distance=round(dist(here, g.pos)),
                wave=wave,
                allies=allies,
                hit=hit,
                loss=g.loss,
                threat=foes or fog,
                ready=ready,
            )
        )
    return min(rows, key=lambda r: (not r["ready"], r["distance"]), default=None)


def freeze(world, origin, t):
    """No receipt, confirmed quiet, future action or eventual target enters this function."""
    tr = world.track
    if (
        not START <= origin < t < STOP
        or not tr.continuous(origin, t)
        or not local_hits(tr, origin)
        or any(local_hits(tr, s) for s in range(origin + 1, t))
    ):
        raise ValueError("Invalid observation clock")
    here = tr.point(t)
    board = world.boards[t]
    view = tr.views[t]
    hits = world.hits[tr.name]
    actor = condition(tr, world.frames, hits, t)
    raw = world.frames[t]["heroes"][tr.name]["movement"]["state"]
    flags = set(decode(raw)) if type(raw) is int and 0 <= raw < 2**64 else set()
    prior = _prior(tr, t)
    threats = view.enemies.values(), prior, board.enemy
    options, ids = {}, {}
    for kind in RESOURCES:
        options[kind], ids[kind] = _nearest(world, t, kind, actor["speed"], threats)
    return dict(
        at=t,
        since=t - origin - 1,
        actor=actor,
        concealed="invisible" in flags,
        invulnerable="invulnerable" in flags,
        enemy=sum(dist(here, p) <= RADIUS for p in threats[0]),
        fog=any(age <= LOOK and dist(here, p) <= RADIUS for age, p in prior),
        exposed=any(
            dist(here, g.pos) <= TOWER_DANGER and all(dist(g.pos, p) > RADIUS for p in board.allied)
            for g in board.enemy
        ),
        home=tr.at_home(t),
        ally=_help(world, t),
        travel=any(u in tr.casts for u in range(max(START, t - LOOK), t)),
        arrival=any(s[0] == t for s in tr.alerts),
        defending=sum(g.falling for g in board.own),
        push=_siege(world, t, threats),
        options=options,
    ), ids
