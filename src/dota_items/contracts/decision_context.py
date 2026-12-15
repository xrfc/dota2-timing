"""Additional evidence available at a practice decision. No outcome or answer fields."""

from dataclasses import dataclass
from math import dist

from .decision_case import DecisionPoint, Position
from .numeric import number
from .review_study_versions import require_digest
from .transition_player import START, STOP

# The original synthetic observer is sealed independently of the UI projection.
PRACTICE_SOURCE = "synthetic-review-center/1"
CENTER = "synthetic-review-center/2"


@dataclass(frozen=True, slots=True)
class Situation:
    """A time-bound synthetic observation, independent of future readers.

    An ETA is an estimate made now. It never certifies stock, a route or an arrival.
    The role comes only from the invented pre-game assignment, not a learned label.
    """

    case_id: str
    recorded_second: int
    role: str
    tower: Position | None
    retreat: Position | None
    flank: Position | None
    speed: float | None
    next_wave_eta: int | None
    refresh_eta: int | None
    camp_seen: int | None
    support_departed: int | None
    objective_eta: int | None
    escape_slot: int | None
    items: tuple[tuple[int, str], ...] | None

    def __post_init__(self):
        require_digest(self.case_id, "Situation")
        if type(self.recorded_second) is not int or not START <= self.recorded_second < STOP:
            raise ValueError("Invalid decision clock")
        if self.role not in ("assigned_carry", "no_assignment", "disputed_assignment"):
            raise ValueError("Unknown role basis")
        for xy in (self.tower, self.retreat, self.flank):
            if xy is not None and not (
                type(xy) is tuple and len(xy) == 2 and all(number(i) for i in xy)
            ):
                raise ValueError("Invalid landmark")
        for eta in (self.next_wave_eta, self.refresh_eta, self.objective_eta):
            if eta is not None and not (type(eta) is int and 0 <= eta < 2**53):
                raise ValueError("Invalid estimate")
        for when in (self.camp_seen, self.support_departed):
            if when is not None and not (type(when) is int and 0 <= when <= self.recorded_second):
                raise ValueError("Expected a current or past observation")
        if self.speed is not None and not (number(self.speed) and self.speed > 0):
            raise ValueError("Invalid movement speed")
        if self.escape_slot is not None and not (
            type(self.escape_slot) is int and 0 <= self.escape_slot < 2**53
        ):
            raise ValueError("Invalid skill slot")
        if self.items is not None and not (
            type(self.items) is tuple
            and all(
                type(item) is tuple
                and len(item) == 2
                and type(item[0]) is int
                and 0 <= item[0] < 2**53
                and item[1] in ("boots", "wand", "tp", "treads", "band")
                for item in self.items
            )
            and len({i for i, _ in self.items}) == len(self.items)
        ):
            raise ValueError("Invalid equipment observation")

    def bind(self, point: DecisionPoint):
        if type(point) is not DecisionPoint:
            raise ValueError("Expected a decision point")
        ready = point.readiness
        if self.case_id != point.case_id or self.recorded_second != point.actor.second:
            raise ValueError("Situation does not describe the selected observation")
        if self.items is not None and (
            not ready or tuple(i for i, _ in self.items) != ready.equipped_slots
        ):
            raise ValueError("Equipment does not match observed slots")
        if self.escape_slot is not None and (not ready or ready.skill_slot != self.escape_slot):
            raise ValueError("No matching observed skill")
        seen = point.camp and any(
            u.target.kind == "neutral" and dist(u.position, point.camp.center) <= point.camp.radius
            for u in point.units
        )
        if (
            self.camp_seen is not None
            and point.camp is None
            or (self.camp_seen == self.recorded_second) != bool(seen)
        ):
            raise ValueError("Inconsistent last camp contact")
