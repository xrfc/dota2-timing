"""Pressure at the alert. Only the observer's visible, pre-update state is admissible."""

from math import dist

from dota_items.contracts.numeric import number
from dota_items.sources.carry_response_replay import BOSS, BUILDINGS, START

from .carry_journey_map import grid, ratio, vitality
from .carry_macro import RADIUS
from .carry_macro_evidence import SIDES
from .decision_case import visible_unit
from .review_study_projection import LANE_CLASSES, world_position

LOOK = 4
NEAR_GOAL = 2000
THREAT = 1200
GOAL_TYPES = dict(zip((*BUILDINGS, BOSS), ("tower", "barracks", "base", "boss"), strict=True))


def _hp_loss(rows):
    """A net HP change with unchanged maximum. Damage attribution is separate."""
    pairs = [vitality(row, "health") for row in rows]
    if len(rows) < 2 or None in pairs or len({p[1] for p in pairs}) != 1:
        return None
    return round((pairs[0][0] - pairs[-1][0]) * 100 / pairs[0][1], 1)


def _hero_positions(frame, team):
    for hero, row in frame["heroes"].items():
        unit = visible_unit(row, SIDES[team], hero=True)
        if unit:
            yield hero, row["team"], unit.position


def _pressure(track, frames, signal):
    t, team, ally, _, point = signal
    latest = frames[t]["heroes"][ally]
    line = track.obs.samples[ally]
    before = max(START, t - LOOK)
    records = []
    for s in range(t, before - 1, -1):
        if line[s].position is None or line[s].entity != line[t].entity:
            break
        records.append(frames[s]["heroes"][ally])
    health = ratio(vitality(latest, "health"))
    loss = _hp_loss(records[::-1]) if len(records) == LOOK + 1 else None
    loss_status = (
        "ok"
        if loss is not None
        else "short"
        if len(records) < LOOK + 1
        else "missing"
        if any(vitality(row, "health") is None for row in records)
        else "capacity"
    )
    attackers = [
        source
        for s in range(t - len(records) + 1, t)
        for source, victim in track.obs.damage.get((team, s), ())
        if victim == ally
    ]
    others = [
        side
        for key, side, pos in _hero_positions(frames[t], team)
        if key not in (ally, track.name) and dist(point, pos) <= RADIUS
    ]
    foes, friends = others.count(5 - team), others.count(team)
    multiple = len(set(attackers)) >= 2
    low = health is not None and health <= 35
    falling = loss is not None and loss >= 20
    if low or falling or multiple:
        severity = "high"
    elif health is None or loss is None:
        severity = "partial"
    elif health <= 60 or loss >= 10 or foes > friends + 1 or len(attackers) >= 3:
        severity = "raised"
    else:
        severity = "watch"
    return dict(
        hp=health,
        loss=loss,
        loss_status=loss_status,
        seconds=len(records) - 1,
        hits=len(attackers),
        attackers=len(set(attackers)),
        foes=foes,
        friends=friends,
        severity=severity,
    )


def _visible_goals(frame, team):
    result = {}
    for g in frame["objectives"]:
        if g["visibility"].get(SIDES[team]) != "visible":
            continue
        key = (g["entity_index"], g["entity_serial"])
        typ = GOAL_TYPES.get(g["class_name"])
        if (
            typ is None
            or (typ == "boss" and g["team"] != 4)
            or (typ != "boss" and g["team"] not in (2, 3))
            or g["life_state"] != 0
            or not number(g["health"])
            or g["health"] <= 0
            or world_position(g) is None
            or None in key
        ):
            continue
        if key in result:
            raise ValueError("Conflicting visible objectives")
        result[key] = g
    return result


def _assault(frame, team, g):
    q = world_position(g)
    hostile = 5 - g["team"] if g["team"] in (2, 3) else None
    heroes = sum(
        (side == hostile if hostile is not None else side != team) and dist(q, p) <= THREAT
        for _, side, p in _hero_positions(frame, team)
    )
    creeps = 0
    if hostile is not None:
        for unit in frame["units"]:
            if unit["team"] == hostile and unit["class_name"] in LANE_CLASSES:
                target = visible_unit(unit, SIDES[team], hero=False)
                if target and dist(target.position, q) <= THREAT:
                    creeps += 1
    return heroes, creeps


def _goals(track, frames, signal):
    t, team, _, _, point = signal
    here = track.point(t)
    history = [_visible_goals(frames[s], team) for s in range(max(START, t - LOOK), t + 1)]
    goals = []
    towers = []
    for key, g in history[-1].items():
        p = world_position(g)
        kind = GOAL_TYPES[g["class_name"]]
        side = "own" if g["team"] == team else "boss" if kind == "boss" else "opposing"
        if side == "own" and kind == "tower":
            towers.append(p)
        same = [
            row[key]
            for row in history
            if key in row
            and row[key]["team"] == g["team"]
            and row[key]["class_name"] == g["class_name"]
        ]
        loss = _hp_loss(same) if len(same) == LOOK + 1 else None
        heroes, creeps = _assault(frames[t], team, g)
        pressure = (
            "losing_hp"
            if loss is not None and loss > 0
            else "nearby"
            if heroes or creeps
            else "unresolved"
            if loss is None
            else "quiet"
        )
        goals.append(
            dict(
                kind=kind,
                side=side,
                hp=ratio(vitality(g, "health")),
                loss=loss,
                pressure=pressure,
                heroes=heroes,
                creeps=creeps,
                near_fight=dist(p, point) <= NEAR_GOAL,
                distance=round(dist(p, point)),
                near_actor=None if here is None else dist(p, here) <= NEAR_GOAL,
                cell=grid(p),
            )
        )
    goals.sort(key=lambda g: (g["distance"], g["side"], g["kind"], g["cell"]))
    return goals, towers


def _actor(track, t):
    if track.point(t) is None:
        return None
    state = track.context(t)
    return {
        k: state[k]
        for k in (
            "cell",
            "hp",
            "mana",
            "near_line",
            "near_wild",
            "threats",
            "last_seen_age",
            "friends",
            "recent_hits",
            "at_fountain",
        )
    }


def visible_context(track, frames, signal):
    t, _, _, _, point = signal
    goals, towers = _goals(track, frames, signal)
    return dict(
        at=t,
        actor=_actor(track, t),
        ally=_pressure(track, frames, signal),
        objectives=goals,
        cell=grid(point),
    ), towers
