"""Team-visible lane groups and a single interception point shared by all three plans."""

from dataclasses import dataclass
from math import dist

from dota_items.sources.carry_response_replay import START

from .carry_exit_evidence import STEP
from .carry_journey_map import JUMP, ratio, vitality
from .carry_macro import PERIOD, RADIUS
from .carry_macro_evidence import SIDES
from .carry_response_context import GOAL_TYPES, LOOK, _hp_loss, _visible_goals
from .carry_routes_context import _arrival
from .decision_case import visible_unit
from .review_study_projection import LANE_CLASSES, _lane, world_position
from .whole_wave_review import ACCESS


@dataclass(frozen=True, slots=True)
class Tower:
    key: tuple
    pos: tuple
    hp: int | float | None
    loss: float | None
    health: tuple | None

    @property
    def falling(self):
        return self.loss is not None and self.loss > 0


@dataclass(frozen=True, slots=True)
class Wave:
    """Private, ephemeral links. Only distances, timing and direction leave the data layer."""

    members: frozenset
    key: tuple
    lead: tuple
    point: tuple
    tower: Tower | None
    eta: float | None

    def view(self, here):
        return dict(
            count=len(self.members),
            lane=_lane(self.point),
            distance=round(dist(here, self.lead)),
            catch=round(dist(here, self.point)),
            eta=self.eta,
            tower=None
            if not self.tower
            else dict(
                hp=self.tower.hp,
                loss=self.tower.loss,
                distance=round(dist(self.lead, self.tower.pos)),
            ),
        )


@dataclass(frozen=True, slots=True)
class Board:
    creeps: dict
    wild: dict
    allied: tuple
    own: tuple
    enemy: tuple
    sites: tuple


def _towers(frames, team, t):
    history = [_visible_goals(frames[s], team) for s in range(max(START, t - LOOK), t + 1)]
    own, enemy = [], []
    for key, row in history[-1].items():
        if GOAL_TYPES[row["class_name"]] != "tower":
            continue
        p = world_position(row)
        rows = [
            group[key]
            for group in history
            if key in group
            and group[key]["class_name"] == row["class_name"]
            and group[key]["team"] == row["team"]
            and world_position(group[key]) == p
        ]
        loss = _hp_loss(rows) if len(rows) == LOOK + 1 else None
        side = own if row["team"] == team else enemy
        pair = vitality(row, "health")
        side.append(Tower(key, p, ratio(pair), loss, pair))
    return tuple(own), tuple(enemy)


def board(frames, team, t):
    frame = frames[t]
    creeps, wild, allied = {}, {}, []
    seen = set()
    for row in frame["units"]:
        lane = row["class_name"] in LANE_CLASSES and row["team"] in (2, 3)
        neutral = row["class_name"] == "CDOTA_BaseNPC_Creep_Neutral" and row["team"] == 4
        if not (lane or neutral):
            continue
        unit = visible_unit(row, SIDES[team], hero=False)
        if unit is None:
            continue
        key = unit.target.entity, row["class_name"]
        if key[0][0] in seen:
            raise ValueError("Duplicate observable entity")
        seen.add(key[0][0])
        if lane and row["team"] == team:
            allied.append(unit.position)
        else:
            (wild if neutral else creeps)[key] = unit.position
    own, enemy = _towers(frames, team, t)
    sites = tuple(world_position(s) for s in frame["camps"])
    if None in sites or len(set(sites)) != len(sites):
        sites = ()
    return Board(creeps, wild, tuple(allied), own, enemy, sites)


def forecast(boards, t, key, tower):
    """Incoming now, advancing at constant velocity, or insufficient history."""
    point = boards[t].creeps[key]
    if dist(point, tower.pos) <= RADIUS:
        return 0, point
    if t - STEP < START:
        return None
    points = [boards[s].creeps.get(key) for s in range(t - STEP, t + 1)]
    eta = _arrival(points, tower.pos)
    if eta is None or eta > PERIOD:
        return None
    target = tuple(b + (b - a) * eta / STEP for a, b in zip(points[0], point, strict=True))
    return eta, target


def group(boards, t, here):
    """Consider the most pressing observed tower first. Never fabricate an unseen spawn."""
    now = boards[t]
    if not now.creeps:
        return None
    candidates = []
    for tower in now.own:
        for key, p in now.creeps.items():
            if result := forecast(boards, t, key, tower):
                eta, target = result
                order = (
                    not tower.falling,
                    eta,
                    dist(p, tower.pos),
                    dist(here, target),
                    tower.pos,
                    p,
                    key,
                )
                candidates.append((order, p, target, tower, eta))
    if candidates:
        order, lead, target, tower, eta = min(candidates, key=lambda c: c[0])
        key = order[-1]
    else:
        key = min(now.creeps, key=lambda k: (dist(here, now.creeps[k]), now.creeps[k], k))
        lead = now.creeps[key]
        target, tower, eta = lead, None, None
    members = frozenset(k for k, p in now.creeps.items() if dist(lead, p) <= ACCESS)
    return Wave(members, key, lead, target, tower, eta)


def continued(previous, current, members):
    """Follow only uninterrupted observed generations, including after they leave the lead."""
    return frozenset(
        k
        for k in members
        if k in current.creeps
        and k in previous.creeps
        and dist(previous.creeps[k], current.creeps[k]) <= JUMP
    )


def same_tower(a, b):
    return (a is None and b is None) or (
        a is not None and b is not None and a.key == b.key and a.pos == b.pos
    )
