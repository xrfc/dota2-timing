"""Three post-fight alternatives from one pre-update view. Coordinates stay in memory."""

from math import dist, hypot, sqrt

from dota_items.sources.carry_response_replay import START

from .carry_exit_actions import danger
from .carry_exit_context import TOWER_DANGER, TOWER_REVIEW
from .carry_exit_evidence import STEP
from .carry_journey_map import AREA, JUMP, SIGHT, grid
from .carry_macro import RADIUS
from .carry_macro_evidence import SIDES
from .carry_response_context import GOAL_TYPES, LOOK, _assault, _hp_loss, _visible_goals
from .carry_response_mobility import _seconds, _speed
from .decision_case import visible_unit
from .review_study_projection import LANE_CLASSES, world_position
from .whole_wave_review import ACCESS


def _toward(start, end, radius):
    length = dist(start, end)
    if length <= radius:
        return start
    return tuple(b + (a - b) * radius / length for a, b in zip(start, end, strict=True))


def _gap(point, a, b):
    """Distance to a closed segment, including a zero-length one."""
    x, y = b[0] - a[0], b[1] - a[1]
    if not (x or y):
        return dist(point, a)
    u = ((point[0] - a[0]) * x + (point[1] - a[1]) * y) / (x * x + y * y)
    u = min(1, max(0, u))
    return hypot(point[0] - a[0] - u * x, point[1] - a[1] - u * y)


def _arrival(points, tower):
    """When would the *same* advancing unit enter the pressure circle at constant velocity?"""
    if len(points) != STEP + 1 or None in points:
        return None
    for a, b in zip(points, points[1:], strict=False):
        if dist(a, b) > JUMP or dist(b, tower) >= dist(a, tower):
            return None
    x, y = points[-1][0] - tower[0], points[-1][1] - tower[1]
    dx, dy = (points[-1][0] - points[0][0]) / STEP, (points[-1][1] - points[0][1]) / STEP
    dot = dx * x + dy * y
    vv = dx * dx + dy * dy
    outside = x * x + y * y - RADIUS**2
    disc = dot * dot - vv * outside
    if dot >= 0 or disc < 0 or outside <= 0:
        return None
    return _seconds(outside / (-dot + sqrt(disc)))


def _wave(frame, team):
    result = {}
    for row in frame["units"]:
        if row["team"] != team or row["class_name"] not in LANE_CLASSES:
            continue
        unit = visible_unit(row, SIDES[team], hero=False)
        if unit is not None:
            key = unit.target.entity, row["class_name"]
            if key in result:
                raise ValueError("Ambiguous allied wave")
            result[key] = unit.position
    return result


def _advance(frames, team, t, tower):
    if t - STEP < START:
        return {}
    history = [_wave(frames[s], team) for s in range(t - STEP, t + 1)]
    return {
        key: eta
        for key in history[-1]
        if (eta := _arrival([row.get(key) for row in history], tower)) is not None
    }


def _eta(frames, team, t, tower):
    return min(_advance(frames, team, t, tower).values(), default=None)


def _time(length, rate):
    return 0 if length <= 0 else None if not rate else _seconds(length / rate)


def _option(gap, threats):
    return dict(
        distance=gap,
        threats=threats,
        walk=None,
        fog=None,
        crossing=None,
        return_foes=None,
        return_fog=None,
        return_tower=None,
        support=None,
        via=None,
    )


def _tower(goal):
    return dict(
        **_option(goal["gap"], goal["defenders"]),
        wave=goal["creeps"],
        eta=0 if goal["creeps"] else None,
        edge=None,
        inside=None,
        teammates=max(0, goal["heroes"] - int(goal["gap"] <= RADIUS)),
        exit_allies=None,
        hp=goal["hp"],
        loss=goal["loss"],
    )


def _falling(goal):
    return not goal["opposing"] and goal["loss"] is not None and goal["loss"] > 0


def _prior(track, t):
    seen = {}
    for s in range(max(START, t - SIGHT), t):
        for who, point in track.views[s].enemies.items():
            seen[who] = (t - s, point)
    return [p for who, p in seen.items() if who not in track.views[t].enemies]


def _goals(track, frames, t):
    """Keep nearby tower selection consistent with the exit view. Check distant pressure too."""
    history = [_visible_goals(frames[s], track.team) for s in range(max(START, t - LOOK), t + 1)]
    here = track.point(t)
    enemy, own, distant = [], [], 0
    for key, goal in history[-1].items():
        if GOAL_TYPES[goal["class_name"]] != "tower":
            continue
        pos = world_position(goal)
        if goal["team"] != track.team:
            enemy.append((pos, key))
            continue
        records = [
            r[key]
            for r in history
            if key in r
            and r[key]["team"] == track.team
            and r[key]["class_name"] == goal["class_name"]
            and world_position(r[key]) == pos
        ]
        loss = _hp_loss(records) if len(records) == LOOK + 1 else None
        if loss is not None and loss > 0:
            if dist(pos, here) <= TOWER_REVIEW:
                own.append(pos)
            else:
                distant += 1
    enemy.sort(key=lambda z: (dist(z[0], here) > TOWER_REVIEW, round(dist(z[0], here)), grid(z[0])))
    return enemy, own, distant


def _crosses(tower, start, finish):
    """Already inside? Only movement away for the *whole* segment counts as retreat."""
    gap = _gap(tower, start, finish)
    initial = dist(start, tower)
    return gap <= TOWER_DANGER and (
        initial > TOWER_DANGER or gap < initial or dist(finish, tower) <= initial
    )


def _path(info, target, here, speed, view, unseen, towers, *, push):
    approach = _toward(here, target, ACCESS)
    # Withdrawal retraces to the departure point then goes one area toward home.
    # A direction, never a prediction of terrain, TP, vision or reachability.
    home = view.fountain
    back = None if not home else _toward(here, home, max(0, dist(here, home) - AREA))
    info.update(
        walk=_time(dist(here, approach), speed),
        threats=sum(
            min(dist(p, target), _gap(p, here, approach)) <= RADIUS for p in view.enemies.values()
        ),
        support=sum(dist(target, p) <= RADIUS for p in view.allies),
        fog=min(
            (age for age, p in unseen if min(dist(p, target), _gap(p, here, approach)) <= RADIUS),
            default=None,
        ),
        crossing=any(
            _crosses(pos, here, approach) for pos, _ in towers if not push or pos != target
        ),
    )
    if back is not None:
        if push:
            # A nearby ally can indicate another exit direction. Do not use this
            # to clear a warning on the direct line or infer a willingness to help.
            info["exit_allies"] = sum(
                dist(here, q) <= RADIUS
                and dist(q, home) < dist(here, home)
                and all(
                    dist(q, g) > TOWER_DANGER and not _crosses(g, approach, q) for g, _ in towers
                )
                and all(_gap(p, approach, q) > RADIUS for p in view.enemies.values())
                and all(age > LOOK or _gap(p, approach, q) > RADIUS for age, p in unseen)
                for q in view.allies
            )

        def retreat_gap(p):
            return min(_gap(p, approach, here), _gap(p, here, back))

        info.update(
            return_foes=sum(retreat_gap(p) <= RADIUS for p in view.enemies.values()),
            return_fog=min((age for age, p in unseen if retreat_gap(p) <= RADIUS), default=None),
            return_tower=any(
                (approach != here and _crosses(pos, approach, here)) or _crosses(pos, here, back)
                for pos, _ in towers
            ),
        )
    return approach


class Map:
    """Optional precise geometry for constructed examples or separately authorized observations."""

    def __init__(self, track, frames):
        self.track, self.frames = track, frames

    def tower_key(self, t):
        towers, _, _ = _goals(self.track, self.frames, t)
        if towers and dist(self.track.point(t), towers[0][0]) <= TOWER_REVIEW:
            return towers[0]
        return None

    def left(self, start, t):
        return (
            self.track.continuous(start, t)
            and dist(self.track.point(start), self.track.point(t)) > AREA
        )

    def wave_at(self, target, t):
        pos, key = target
        goal = _visible_goals(self.frames[t], self.track.team).get(key)
        if (
            goal
            and GOAL_TYPES[goal["class_name"]] == "tower"
            and world_position(goal) == pos
            and goal["team"] != self.track.team
        ):
            return _assault(self.frames[t], self.track.team, goal)[1]
        return None

    def fill(self, v):
        t, track = v["at"], self.track
        here, world = track.point(t), track.views[t]
        raw = self.frames[t]["heroes"][track.name]["movement"]
        rate = _speed(track, t, raw["speed"])
        towers, own, distant = _goals(track, self.frames, t)
        if len(own) != v["defend"]:
            raise ValueError("Inconsistent tower pressure")
        v.update(rate=rate, distant=distant)
        seen = _prior(track, t)
        nearest = {
            k: min(ps, key=lambda p: (dist(here, p), p), default=None)
            for k, ps in world.landmarks.items()
        }
        options = v["options"]
        if (tower := options["tower"]) is not None:
            pos = towers[0][0]
            if (
                round(dist(here, pos)) != tower["distance"]
                or self.wave_at(towers[0], t) != tower["wave"]
            ):
                raise ValueError("Inconsistent tower")
            tower["teammates"] = sum(dist(pos, p) <= RADIUS for p in world.allies)
            tower["edge"] = _time(dist(here, pos) - TOWER_DANGER, rate["reference"])
            tower["inside"] = _time(min(dist(here, pos), TOWER_DANGER) - ACCESS, rate["reference"])
            nearest["tower"] = pos
            if not tower["wave"]:
                tower["eta"] = _eta(self.frames, track.team, t, pos)
        for key, point in nearest.items():
            info = options[key]
            if info is None and point is None:
                continue
            if point is None or not info or round(dist(here, point)) != info["distance"]:
                raise ValueError("Inconsistent resource")
            if key == "creep":
                info["relief"] = any(dist(p, point) <= RADIUS for p in own)
            stance = _path(
                info, point, here, rate["reference"], world, seen, towers, push=key == "tower"
            )
            wild = nearest["neutral"]
            if wild is not None and key != "neutral":
                onward = _toward(stance, wild, ACCESS)
                info["via"] = _time(max(0, dist(stance, wild) - ACCESS), rate["reference"])
                info["via_risk"] = (
                    any(
                        min(dist(wild, p), _gap(p, stance, onward)) <= RADIUS
                        for p in world.enemies.values()
                    )
                    or any(
                        age <= LOOK and min(dist(wild, p), _gap(p, stance, onward)) <= RADIUS
                        for age, p in seen
                    )
                    or any(_crosses(pos, stance, onward) for pos, _ in towers)
                )


def freeze(pause, geometry=None):
    """Read only the current exit pause. In compact archives, leave missing distances unknown."""
    actor, recent = pause["actor"], pause["recent"]
    goals = pause["towers"]
    options = {"tower": next((_tower(g) for g in goals if g["opposing"]), None)}
    for key in ("creep", "neutral"):
        row = actor["nearest"][key]
        options[key] = None if not row else _option(row["distance"], row["threats"])
    if options["creep"]:
        options["creep"]["relief"] = None
    v = dict(
        at=pause["at"],
        hp=actor["hp"],
        mana=actor["mana"],
        friends=actor["friends"],
        foes=actor["foes"],
        fog=actor["last_seen_age"],
        near_line=actor["near_line"],
        near_wild=actor["near_wild"],
        fire=recent["tower_in"],
        exposed=any(g["opposing"] and g["gap"] <= TOWER_DANGER and not g["creeps"] for g in goals),
        pushing=recent["tower_out"],
        danger=danger(pause),
        controlled=actor["control"] is None
        or bool(actor["control"])
        or actor["disarmed"] is not False,
        recent_scroll=actor["movement"]["recent_scroll"],
        defend=sum(_falling(g) for g in goals),
        distant=None,
        rate=None,
        options=options,
    )
    if geometry:
        geometry.fill(v)
    return v
