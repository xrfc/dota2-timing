"""After the choice only: match one compatible jump and observe the same wave and towers."""

from math import dist

from dota_items.sources.carry_response_replay import STOP

from .carry_defense_map import tower_hit
from .carry_defense_teleport import _tower_key
from .carry_exit_window import local_hits
from .carry_macro import PERIOD, RADIUS
from .carry_relay_wave import continued, same_tower
from .carry_response_mobility import CHANNELS
from .teleports import MAX_WAIT, MIN_JUMP
from .whole_wave_review import ACCESS


def _bridge(world, start, jump, labels):
    """One recent TP-family cast, stationary vicinity, one large step, one stable anchor.

    A compatible trajectory is still *not* proof of the mechanism or intended target.
    The parent records the jump only for a living, uninterrupted hero of the same entity.
    """
    track = world.track
    if track.breaks.get(jump) != "jump" or not track.continuous(start, jump - 1):
        raise ValueError("Only a single position break can be considered")
    length = dist(track.point(jump - 1), track.point(jump))
    result = dict(at=jump, distance=round(length), cast=None, anchor=None, gap=None, linked=False)
    times = [u for u in track.casts if 0 < jump - u <= MAX_WAIT and track.continuous(u, jump - 1)]
    if len(times) != 1 or times[0] < start:
        return dict(**result, reason="cast")
    cast = result["cast"] = times[0]
    if length < MIN_JUMP or jump - cast < min(CHANNELS):
        return dict(**result, reason="step")
    actions = world.hits[track.name]
    if sum(actions.get(t, {}).get("travel_cast", 0) for t in range(cast, jump)) != 1:
        return dict(**result, reason="competing")
    if any(dist(track.point(cast), track.point(u)) > ACCESS for u in range(cast + 1, jump)):
        return dict(**result, reason="moved")
    matches = [g for g in world.boards[jump].own if dist(g.pos, track.point(jump)) <= ACCESS]
    if len(matches) != 1:
        return dict(**result, reason="overlap" if matches else "distant")
    g = matches[0]
    if not all(any(same_tower(h, g) for h in world.boards[t].own) for t in range(cast, jump)):
        return dict(**result, reason="changed")
    label = labels.get(_tower_key(g))
    if label is None:
        return dict(**result, reason="unlisted")
    result.update(
        reason="compatible", anchor=label, gap=round(dist(track.point(jump), g.pos)), linked=True
    )
    return result


def window(world, source, start, next_start, labels):
    """Stay inside the parent rotation's 30 seconds even when a single TP is compatible."""
    tr = world.track
    limit = min(source["at"] + PERIOD, STOP, next_start)
    alerts = {a[0] for a in tr.alerts}
    jump = None
    for t in range(start, limit):
        reason = tr.breaks.get(t)
        if reason == "jump" and not jump:
            jump = _bridge(world, start, t, labels)
            if jump["linked"]:
                reason = None
        if reason:
            return t, reason, jump
        if t in alerts:
            return t, "alert", jump
        if local_hits(tr, t):
            return t, "battle", jump
    if limit == source["at"] + PERIOD:
        return limit, "complete", jump
    return limit, "truncated" if limit == STOP else "next", jump


def _change(world, start, end, tower, own):
    if not tower or not tower.health:
        return None
    initial, cap = tower.health
    first = strike = None
    result = None
    for t in range(start, end):
        b = world.boards[t]
        match = next((g for g in (b.own if own else b.enemy) if same_tower(tower, g)), None)
        if not match or not match.health or match.health[1] != cap:
            break
        if not own and strike is None and tower_hit(world, t, tower):
            strike = t
        loss = initial - match.health[0]
        if first is None and loss > 0:
            first = t
        result = dict(
            first=first,
            through=t,
            hit=strike,
            net=round(loss * 100 / cap, 1) if t > start else None,
        )
    return result


def _visits(world, row, end, wave, labels):
    """Only the preselected members. Follow the carry across an accepted step only.

    window() already truncated on every other break. Teammates never inherit this
    exception. Multiple nearby groups make a same-class hit ambiguous.
    """
    t, members = row["at"], row["cohort"]
    actors = {world.track.name: 0, **labels}
    visits = {
        i: dict(label=i, catch=None, near=None, hit=None, ambiguous=None) for i in actors.values()
    }
    lead = entry = lost = None
    status = "cut"
    for s in range(t, end):
        b = world.boards[s]
        if s > t:
            members = continued(world.boards[s - 1], b, members)
        if not members or not any(same_tower(a, wave.tower) for a in b.own):
            lost = s
            status = "wave" if not members else "tower"
            break
        inside = {k for k in members if dist(b.creeps[k], wave.tower.pos) <= RADIUS}
        if inside and entry is None:
            entry = s
        if wave.key in inside and lead is None:
            lead = s
        for name, label in actors.items():
            tr = world.people[name]
            here = tr.point(s)
            if not here or (label and not tr.continuous(t, s)):
                continue
            v = visits[label]
            if v["catch"] is None and dist(here, wave.point) <= ACCESS:
                v["catch"] = s
            nearby = {k for k, pos in b.creeps.items() if dist(here, pos) <= ACCESS}
            if not nearby & members:
                continue
            if v["near"] is None:
                v["near"] = s
            if world.hits[name].get(s, {}).get("creep"):
                tag = "hit" if nearby <= members else "ambiguous"
                if v[tag] is None:
                    v[tag] = s
    return dict(lead=lead, entry=entry, status=status, lost=lost, visits=list(visits.values()))


def observe(world, row, end, wave, building, labels):
    t = row["at"]
    return dict(
        **_visits(world, row, end, wave, labels),
        own=_change(world, t, end, wave.tower, True),
        enemy=_change(world, t, end, building, False),
    )
