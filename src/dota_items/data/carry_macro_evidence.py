"""Project one replay onto each team's observations. No economics-based role inference."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import dist

from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import SLOTS
from dota_items.sources.carry_macro_replay import START, STOP

from .decision_case import visible_unit
from .review_study_projection import LANE_CLASSES, _explicit, _front, world_position
from .transition_receipts import RESOURCES, Receipts, _balance, _gold
from .whole_wave_review import ACCESS

SIDES = {2: "radiant", 3: "dire"}


@dataclass(frozen=True, slots=True)
class Player:
    player_slot: int
    observer_team: int
    resource_index: int

    @classmethod
    def identify(cls, row):
        slot, team, index = row["player_slot"], row["team"], row["resource_index"]
        if (
            type(slot) is not int
            or slot not in SLOTS
            or type(team) is not int
            or team != (2 if slot < 5 else 3)
            or type(index) is not int
            or not 0 <= index < 30
        ):
            raise ValueError("Invalid selected hero roster")
        return cls(slot, team, index)


@dataclass(frozen=True, slots=True)
class Sample:
    entity: tuple | None
    status: str
    position: tuple | None
    counters: dict
    near: frozenset
    front: tuple | None
    enemies_seen: int


def _resources(frame, team):
    targets = {k: [] for k in RESOURCES}
    indices = set()
    side = SIDES[team]
    for row in frame["units"]:
        cls = row["class_name"]
        if cls in LANE_CLASSES and row["team"] == 5 - team:
            kind = "creep"
        elif cls == "CDOTA_BaseNPC_Creep_Neutral" and row["team"] == 4:
            kind = "neutral"
        else:
            continue
        unit = visible_unit(row, side, hero=False)
        if unit is not None:
            index = unit.target.entity[0]
            if index in indices:
                raise ValueError("Repeated visible target")
            indices.add(index)
            targets[kind].append(unit.position)
    return targets


def _sample(frame, name, player, targets, seen):
    row = frame["heroes"].get(name)
    if row is None:
        return Sample(None, "missing", None, {}, frozenset(), None, seen)
    if Player.identify(row) != player:
        raise ValueError("Selected roster changed")
    entity = (row["entity_index"], row["entity_serial"])
    counters = row["counters"]
    for k in RESOURCES:
        value = counters.get(k)
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Invalid cumulative income")
    side = SIDES[player.observer_team]
    own = visible_unit(row, side, hero=True)
    if own is None:
        status = "unobserved"
        if row["visibility"].get(side) == "visible":
            status = {1: "dying", 2: "dead"}.get(row["life_state"], "incomplete")
        return Sample(entity, status, None, counters, frozenset(), None, seen)
    point = own.position
    near = frozenset(
        kind for kind, units in targets.items() if any(dist(point, u) <= ACCESS for u in units)
    )
    front = _front(frame, row)
    contact = (
        front is not None
        and front[0] <= 1000
        and any(dist(point, u) <= 800 and dist(front[2], u) <= 1000 for u in targets["creep"])
    )
    return Sample(entity, "located", point, counters, near, front[2] if contact else None, seen)


def _project(frames):
    if list(frames) != list(range(START, STOP)):
        raise ValueError("Missing or unordered observation seconds")
    roster = {name: Player.identify(row) for name, row in frames[START]["heroes"].items()}
    if (
        len(roster) != len(SLOTS)
        or {p.player_slot for p in roster.values()} != SLOTS
        or len({p.resource_index for p in roster.values()}) != len(roster)
    ):
        raise ValueError("Expected ten distinct, stable player slots")
    samples = {name: {} for name in roster}
    camps = {}
    previous_tick = -1
    for t, frame in frames.items():
        if (
            frame["t"] != t
            or type(frame["tick"]) is not int
            or frame["tick"] <= previous_tick
            or not frame["heroes"].keys() <= roster.keys()
            or len({r["entity_index"] for r in frame["heroes"].values()}) != len(frame["heroes"])
        ):
            raise ValueError("Inconsistent replay sample")
        previous_tick = frame["tick"]
        points = [world_position(row) for row in frame["camps"]]
        camps[t] = () if None in points else tuple(sorted(points))
        for team, side in SIDES.items():
            targets = _resources(frame, team)
            seen = sum(
                visible_unit(row, side, hero=True) is not None
                for row in frame["heroes"].values()
                if row["team"] == 5 - team
            )
            for name, player in roster.items():
                if player.observer_team == team:
                    samples[name][t] = _sample(frame, name, player, targets, seen)
    return roster, samples, camps


def _real(event, who):
    return _explicit(event, who + "_is_hero", True) and _explicit(
        event, who + "_is_illusion", False
    )


def _damage(event, roster):
    attacker = roster.get(event["attacker_name"])
    target = roster.get(event["target_name"])
    return (
        attacker is not None
        and target is not None
        and attacker.observer_team == 5 - target.observer_team
        and event["attacker_team"] == attacker.observer_team
        and event["target_team"] == target.observer_team
        and _real(event, "attacker")
        and _real(event, "target")
        and number(event["value"])
        and event["value"] > 0
    )


class Observations:
    """All indices are local to this window. Heroes and packets never enter a report."""

    def __init__(self, frames, events):
        self.roster, self.samples, self.camps = _project(frames)
        self.damage = defaultdict(list)
        self.deaths = defaultdict(list)
        self.boxes = defaultdict(Receipts)
        self.gold_counts = defaultdict(Counter)
        unbound = set()
        previous = -1
        for event in events:
            t, tick = event["t"], event["tick"]
            if (
                type(t) is not int
                or t not in frames
                or type(tick) is not int
                or tick < previous
                or tick < frames[t]["tick"]
                or (t + 1 in frames and tick >= frames[t + 1]["tick"])
            ):
                raise ValueError("Event disagrees with the native sampling interval")
            previous = tick
            kind = event["log_type"]
            if kind == "GOLD":
                _gold(event, self.roster, self.boxes, self.gold_counts, unbound)
            elif kind == "DAMAGE" and _damage(event, self.roster):
                for team, side in SIDES.items():
                    if event.get("visible_" + side) is True:
                        self.damage[team, t].append((event["attacker_name"], event["target_name"]))
            elif kind == "DEATH" and event["target_name"] in self.roster:
                if not _explicit(event, "target_is_illusion", True):
                    who = event["target_name"]
                    team = self.roster[who].observer_team
                    certain = (
                        _real(event, "target")
                        and not event["will_reincarnate"]
                        and event["target_team"] in (None, 0, team)
                    )
                    self.deaths[who, t].append(certain)
        for kind, t in unbound:
            for player in self.roster.values():
                self.boxes[player.player_slot, kind, t].invalid_gold = True

    def payments(self, name, kind, t, end):
        slot = self.roster[name].player_slot
        return [self.boxes[slot, kind, s] for s in range(t, end)]

    def income(self, name, t, end):
        """Both channels must reconcile. Missing counters or unmatched gains stay unknown."""
        if not START <= t < end < STOP:
            return "truncated", None
        rows = [self.samples[name][s] for s in range(t, end + 1)]
        if rows[0].entity is None or any(r.entity != rows[0].entity for r in rows):
            return "entity_gap", None
        amounts = {}
        for k in RESOURCES:
            boxes = self.payments(name, k, t, end)
            status, delta = _balance(
                [r.counters.get(k) for r in rows],
                [p for box in boxes for p in box.payments],
                any(box.invalid_gold for box in boxes),
            )
            if status not in ("matched", "zero_no_positive_packet"):
                return status, None
            amounts[k] = delta
        return "balanced", amounts

    def life(self, name, t, end):
        if not START <= t < end < STOP:
            return "truncated"
        rows = [self.samples[name][s] for s in range(t, end + 1)]
        if rows[0].status != "located" or any(
            r.entity != rows[0].entity or r.status not in ("located", "dead", "dying") for r in rows
        ):
            return "unconfirmed"
        transitions = [
            t + i
            for i, (a, b) in enumerate(zip(rows[:-1], rows[1:], strict=True))
            if a.status == "located" and b.status in ("dying", "dead")
        ]
        packets = [(s, ok) for s in range(t, end) for ok in self.deaths.get((name, s), ())]
        if len(transitions) != len(packets) or any(
            not ok or abs(s - d) > 1 for (s, ok), d in zip(packets, transitions, strict=True)
        ):
            return "unconfirmed"
        return "death" if transitions else "no_death_record"
