"""After reveal only: replay a one-second steering policy with the original speed inputs."""

from math import dist

from .carry_macro import RADIUS
from .carry_response_context import GOAL_TYPES, _visible_goals
from .carry_response_mobility import CHANNELS, DELAYS, DETOUR
from .review_study_projection import world_position


def _anchor(frame, team, point):
    anchors = []
    for key, g in _visible_goals(frame, team).items():
        if g["team"] == team and GOAL_TYPES[g["class_name"]] == "tower":
            p = world_position(g)
            anchors.append((dist(p, point), p, key))
    return min(anchors, default=None)


def _towards(here, target, speed):
    length = dist(here, target)
    if length <= speed:
        return target
    return tuple(x + (y - x) * speed / length for x, y in zip(here, target, strict=True))


def _follow(here, targets, speed, wait, anchor, lost, hit):
    """At u, step towards the observed teammate at u. Only then compare to u+1."""
    start = min(targets)
    finish = start + wait + (max(CHANNELS) if anchor else 0)
    first = gap = None
    inside = None
    for u, target in targets.items():
        if anchor and u == finish:
            if lost is not None and lost <= u:
                return dict(first=None, gap=None, inside=None, invalid=True)
            here = anchor[1]
        distance = dist(here, target)
        if first is None and distance <= RADIUS:
            first = u
        if u == hit:
            gap = round(distance)
            inside = distance <= RADIUS
        if u >= finish:
            here = _towards(here, target, speed)
    return dict(first=first, gap=gap, inside=inside, invalid=False)


def simulate(track, frames, signal, view, actual):
    """No new target selection, no effect on choice or assessment. Teammate path held fixed."""
    travel = view["travel"]
    if travel is None or travel["trip"]["via"] not in ("walk", "tower"):
        return None
    speed = travel["speed"]
    if speed["reference"] is None:
        return None
    rates = {
        "normal": speed["reference"],
        "field": speed["field"],
        "slow": min(x for x in (speed["field"], speed["reference"]) if x) / DETOUR,
    }
    at = view["at"]
    team, friend = signal[1:3]
    rows = track.obs.samples[friend]
    anchor = None
    if travel["trip"]["via"] == "tower":
        anchor = _anchor(frames[at], team, rows[at].position)
        if anchor is None or round(anchor[0]) != travel["trip"]["scroll"]["distance"]:
            raise ValueError("Different tower in the retrospective comparison")
    motion = actual["motion"]
    targets = {}
    lost = None
    for s in range(at, motion["end"] + 1):
        if (
            rows[s].position is None
            or rows[s].entity != rows[at].entity
            or track.point(s) is None
            or track.rows[s].entity != track.rows[at].entity
        ):
            break
        if anchor and lost is None:
            g = _visible_goals(frames[s], team).get(anchor[2])
            if (
                not g
                or g["team"] != team
                or GOAL_TYPES[g["class_name"]] != "tower"
                or world_position(g) != anchor[1]
            ):
                lost = s
        targets[s] = rows[s].position
    hit = max((s for s in actual["ally"]["follow_up"] if s in targets), default=None)
    gap = None if hit is None else dist(track.point(hit), targets[hit])
    rows = []
    for wait in DELAYS:
        result = {
            k: _follow(track.point(at), targets, v, wait, anchor, lost, hit)
            for k, v in rates.items()
            if v
        }
        rows.append(dict(wait=wait, **result))
    return dict(
        at=at,
        end=max(targets),
        via=travel["trip"]["via"],
        hit=hit,
        gap=None if gap is None else round(gap),
        inside=None if gap is None else gap <= RADIUS,
        rows=rows,
    )
