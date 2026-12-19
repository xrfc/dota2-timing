"""Trace the exact visible cohort and the same teammate forward, only after a decision."""

from math import dist

from .carry_exit_evidence import MOVE, STEP
from .carry_journey_map import JUMP
from .carry_macro import RADIUS
from .carry_relay_camps import separation
from .carry_relay_context import opposite
from .carry_relay_wave import continued, same_tower
from .carry_response_mobility import _speed
from .carry_routes_context import _time
from .whole_wave_review import ACCESS


def _turn(world, start, end, wave):
    """The first sustained approach to the frozen point, before the visible group is lost."""
    tr = world.track
    for a in range(start, end - STEP):
        gaps = [dist(tr.point(u), wave.point) for u in range(a, a + STEP + 1)]
        if (
            gaps[0] <= ACCESS
            or gaps[0] - gaps[-1] < MOVE
            or not all(x > y for x, y in zip(gaps, gaps[1:], strict=False))
        ):
            continue
        raw = world.frames[a]["heroes"][tr.name]["movement"]
        speed = _speed(tr, a, raw["speed"])["reference"]
        walk = _time(gaps[0] - ACCESS, speed)
        left = None
        if wave.eta is not None and walk is not None:
            left = round(wave.eta - (a - start) - walk, 1)
        return dict(at=a, confirmed=a + STEP, gain=round(gaps[0] - gaps[-1]), margin=left)
    return None


def _loss(world, t, end, tower):
    """Net change up to loss of sight of the cohort or tower, with the same max health."""
    if not tower or not tower.health:
        return None
    initial, cap = tower.health
    first = None
    result = None
    for s in range(t + 1, end):
        match = next((a for a in world.boards[s].own if same_tower(a, tower)), None)
        if not match or not match.health or match.health[1] != cap:
            break
        loss = initial - match.health[0]
        if first is None and loss > 0:
            first = s
        result = dict(first=first, through=s, net=round(loss * 100 / cap, 1))
    return result


def _visits(world, t, end, wave, labels):
    """A same-class hit near this cohort is weaker than a victim-linked last hit."""
    group = wave.members
    actors = {world.track.name: 0, **labels}
    visits = {i: dict(label=i, near=None, hit=None, ambiguous=None) for i in actors.values()}
    lead = any_entry = lost = None
    tower_live = True
    outcome = "no_tower" if wave.tower is None else "cut"
    for s in range(t, end):
        b = world.boards[s]
        if s > t:
            group = continued(world.boards[s - 1], b, group)
        if not group:
            lost = s
            if outcome == "cut":
                outcome = "lost"
            break
        if wave.tower and tower_live:
            tower_live = any(same_tower(tower, wave.tower) for tower in b.own)
            if tower_live:
                inside = {k for k in group if dist(b.creeps[k], wave.tower.pos) <= RADIUS}
                if inside and any_entry is None:
                    any_entry = s
                if wave.key in inside and lead is None:
                    lead = s
                    outcome = "seen"
                elif wave.key not in group and outcome == "cut":
                    outcome = "lost"
            elif outcome == "cut":
                outcome = "tower"
        for name, label in actors.items():
            tr = world.people[name]
            here = tr.point(s)
            if here is None or not tr.continuous(t, s):
                continue
            nearby = {k for k, pos in b.creeps.items() if dist(here, pos) <= ACCESS}
            if not (nearby & group):
                continue
            v = visits[label]
            if v["near"] is None:
                v["near"] = s
            if world.hits[name].get(s, {}).get("creep"):
                tag = "hit" if nearby <= group else "ambiguous"
                if v[tag] is None:
                    v[tag] = s
    return dict(
        lead=lead,
        entry=any_entry,
        status=outcome,
        lost=lost,
        turn=_turn(world, t, lost or end, wave),
        tower=_loss(world, t, lost or end, wave.tower),
        visits=[v for v in visits.values() if v["near"] is not None],
    )


def _linked(w, pack, t, s, actual):
    if pack is None:
        return False
    members = pack.members
    for u in range(t + 1, s + 1):
        a, b = w.boards[u - 1].wild, w.boards[u].wild
        members = {k for k in members if k in b and k in a and dist(a[k], b[k]) <= JUMP}
        if not members:
            break
    return bool(members & actual.members)


def _classify(visits, extra, across, first_wild):
    me = next((r["hit"] for r in visits if not r["label"]), None)
    friends = [r["hit"] for r in visits if r["label"] and r["hit"] is not None]
    if me is not None and friends:
        return "both"
    if friends:
        return "split" if across is not None and min(friends) <= across["through"] else "friend"
    if me is not None:
        if extra and extra["at"] < me:
            return "camp"
        if first_wild is not None and first_wild <= me:
            return "mixed"
        return "back"
    if extra:
        return "next"
    return "unconfirmed"


def trace(world, t, end, targets, origin, contacts, labels):
    """Each re-pause owns its current wave and prior visible pack, never a replacement."""
    wave = targets.wave
    result = _visits(world, t, end, wave, labels) if wave else None
    wild_at = next(
        (s for s in range(t, end) if world.hits[world.track.name].get(s, {}).get("neutral")), None
    )
    across = None
    extra = None
    on_side = wave is not None
    for s in range(t, end):
        pos = world.track.point(s)
        on_side = on_side and opposite(pos, wave.point)
        if across is not None and on_side:
            across["through"] = s
        if s not in contacts:
            continue
        current = contacts[s]
        kind = separation(origin, current)
        if kind and extra is None:
            extra = dict(at=s, basis=kind, matched=_linked(world, targets.pack, t, s, current))
        if on_side and across is None and opposite(current.point, wave.point):
            across = dict(at=s, through=s, matched=_linked(world, targets.keep, t, s, current))
    visit = result["visits"] if result else []
    course = _classify(visit, extra, across, wild_at)
    return dict(at=t, wave=result, wild=wild_at, extra=extra, across=across, course=course)


def return_window(rows, targets, result, end):
    """Compare default prompts for the original lead and tower with the actual first approach.

    Re-evaluate after play, not in the recommendation. A new line, lost forecast, changed
    task or renewed coverage ends a return instruction. Do not splice windows together.
    """
    t = result["at"]
    original = targets[t].wave
    if not original or not original.eta or not result["wave"]:
        return None
    turn = result["wave"]["turn"]
    cue = None
    last = None
    for p in rows:
        v, d = p["view"], p["decision"]
        s = v["at"]
        w = targets[s].wave
        if (
            s >= end
            or not w
            or not w.eta
            or w.key != original.key
            or not same_tower(w.tower, original.tower)
            or v["direct"]["already"]
        ):
            break
        if d["call"] != "back":
            if cue or d["call"] not in ("camp", "split", "watch"):
                break
            last = d["ally"]
            continue
        slack = d["clocks"]["1"]["leave"]
        if cue is None:
            prior = next((m["state"] for m in v["allies"] if m["label"] == last), None)
            cue = dict(
                at=s,
                reason=d["reason"],
                leave=slack,
                teammate=last,
                state=prior,
                last_fit=None,
                late=None,
                began=None,
                moving=False,
            )
            if turn and turn["at"] < s:
                cue["moving"] = True
                break
        if slack < 0 and cue["late"] is None:
            cue["late"] = s
        if slack >= 0 and cue["late"] is None:
            cue["last_fit"] = s
        if turn and s == turn["at"]:
            cue["began"] = dict(at=s, lag=s - cue["at"], leave=slack)
            break
    return cue
