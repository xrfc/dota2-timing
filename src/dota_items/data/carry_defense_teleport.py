"""Conditional TP routes. Every proxy landing and the walk after it are audited separately."""

from math import dist

from .carry_macro import RADIUS
from .carry_relay_heroes import risk
from .carry_relay_wave import same_tower
from .carry_response_mobility import DETOUR, _moves
from .carry_routes_context import _time, _toward
from .review_study_projection import _lane
from .whole_wave_review import ACCESS


def scroll(world, t):
    moves = _moves(world.track, world.frames, t)
    rows = world.frames[t]["heroes"][world.track.name]["movement"]["moves"]
    entries = [o for o in rows if o["family"] == "scroll"]
    gates = [o for o in moves["options"] if o["family"] == "scroll"]
    why = []
    item = None
    if moves["scroll_unknown"]:
        why.append("slot_unknown")
    if not entries:
        if not why:
            why.append("absent")
    elif (
        len(entries) != 1
        or not entries[0]["item"]
        or sum(o["item"] and o["slot"] == 15 for o in rows) > 1
    ):
        why.append("ambiguous")
    else:
        item = gates[0]
        why.extend(item["reasons"])
    if moves["recent_scroll"] is not None:
        why.append("pending")
    return dict(
        ready=not why,
        blocks=why,
        item=item,
        mana=moves["mana"],
        recent=moves["recent_scroll"],
        boots=any(o["family"] == "travel" for o in moves["options"]),
        speed=moves["speed"],
    )


def _tower_key(tower):
    return tower.key, tower.pos


def anchors(board, wave, danger, speed, labels):
    """Number towers when first observed, keyed by generation *and* position in memory."""
    output = []
    rate = speed["reference"]
    slower = min(rate, speed["field"]) if rate and speed["field"] else rate
    for g in sorted(
        board.own,
        key=lambda x: (
            not same_tower(x, wave.tower),
            dist(x.pos, wave.point),
            x.pos,
            x.key,
        ),
    ):
        label = labels.setdefault(_tower_key(g), len(labels) + 1)
        end = _toward(g.pos, wave.point, ACCESS)
        gap = max(0, dist(g.pos, wave.point) - ACCESS)
        arrival = risk(g.pos, g.pos, g.pos, *danger)
        path = risk(g.pos, end, wave.point, *danger)
        blocks = []
        if g.hp is None or g.loss is None:
            blocks.append("history")
        elif g.falling and g.hp <= g.loss:
            blocks.append("fragile")
        if arrival:
            blocks.append("landing")
        if path:
            blocks.append("path")
        if gap and not rate:
            blocks.append("speed")
        output.append(
            dict(
                label=label,
                goal=same_tower(g, wave.tower),
                lane=_lane(g.pos),
                hp=g.hp,
                loss=g.loss,
                near=sum(dist(p, g.pos) <= RADIUS for p in danger[0]),
                risks=arrival,
                route=path,
                blocks=blocks,
                distance=round(gap),
                walk=_time(gap, rate),
                slow=_time(gap * DETOUR, slower),
            )
        )
    if sum(a["goal"] for a in output) != 1:
        raise ValueError("Lost the wave's tower")
    return output


def timing(anchor, eta, channel, delay, detour):
    walk = anchor["slow" if detour else "walk"]
    if walk is None:
        return dict(time=None, spare=None)
    total = round(channel + walk + delay, 1)
    return dict(time=total, spare=round(eta - total, 1))
