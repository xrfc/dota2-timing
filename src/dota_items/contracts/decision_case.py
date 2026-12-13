"""Immutable decision and two independently supplied observations for the synthetic reader."""

from dataclasses import asdict, dataclass, field

from .numeric import number
from .review_study_versions import protocol_digest, require_digest
from .transition_player import PlayerKey, PlayerSample

SCHEMA = "transition-decision/1"
# Demonstration windows only. No change to the original route or outcome protocols.
ORDER_SECONDS = 3
END_OFFSET = 8
Entity = tuple[int, int]
Position = tuple[float, float]


def _entity(value):
    if not (
        type(value) is tuple
        and len(value) == 2
        and all(type(v) is int and v >= 0 for v in value)
        and value[0] < 1 << 14
        and value[1] < 1 << 18
    ):
        raise ValueError("Expected an entity index and serial")


def _position(value):
    if not (type(value) is tuple and len(value) == 2 and all(map(number, value))):
        raise ValueError("Expected a finite world position")


@dataclass(frozen=True, slots=True)
class Target:
    entity: Entity
    team: int
    kind: str

    def __post_init__(self):
        _entity(self.entity)
        if type(self.team) is not int or self.team not in (2, 3):
            raise ValueError("Invalid unit team")
        if type(self.kind) is not str or self.kind not in ("lane", "siege", "hero"):
            raise ValueError("Invalid visible unit type")


@dataclass(frozen=True, slots=True)
class VisibleUnit:
    target: Target
    position: Position
    health: float

    def __post_init__(self):
        if type(self.target) is not Target or not number(self.health) or self.health <= 0:
            raise ValueError("Expected a living visible unit")
        _position(self.position)


@dataclass(frozen=True, slots=True)
class DecisionPoint:
    """One tick-start snapshot. Its ID deliberately has no link to a future file or event."""

    actor: PlayerSample
    units: tuple[VisibleUnit, ...]
    focus: Target | None
    schema: str = field(default=SCHEMA, init=False)
    decision_type: str = field(default="lane_contact", init=False)

    def __post_init__(self):
        if type(self.actor) is not PlayerSample or type(self.units) is not tuple:
            raise ValueError("Expected a player sample and immutable observations")
        if self.actor.entity is not None:
            _entity(self.actor.entity)
        if self.actor.status in ("missing_frame", "missing_entity_manager") and self.units:
            raise ValueError("Unavailable frame cannot attest to units")
        if any(type(u) is not VisibleUnit for u in self.units):
            raise ValueError("Unexpected observation")
        indices = [u.target.entity[0] for u in self.units]
        if indices != sorted(set(indices)) or (
            self.actor.entity is not None and self.actor.entity[0] in indices
        ):
            raise ValueError("Duplicate or unordered observation entities")
        if self.focus is not None and not (
            type(self.focus) is Target
            and self.actor.position is not None
            and self.focus.kind in ("lane", "siege")
            and self.focus.team != self.actor.player.observer_team
            and any(u.target == self.focus for u in self.units)
        ):
            raise ValueError("Focus must be a current, visible enemy lane unit")

    @property
    def case_id(self):
        return protocol_digest(asdict(self))


@dataclass(frozen=True, slots=True)
class RecordedOrder:
    """One observed player order, not a claim that it executed or achieved its aim."""

    case_id: str
    player: PlayerKey
    entity: Entity
    second: int
    tick: int
    net_tick: int
    kind: str
    target: Target | None = None
    destination: Position | None = None

    def __post_init__(self):
        require_digest(self.case_id, "Order case")
        _entity(self.entity)
        if type(self.player) is not PlayerKey or not all(
            type(n) is int and n >= 0 for n in (self.second, self.tick, self.net_tick)
        ):
            raise ValueError("Invalid order identity or clock")
        if type(self.kind) is not str:
            raise ValueError("Invalid order type")
        if self.kind == "move" and self.target is None:
            _position(self.destination)
        elif not (
            self.kind == "attack" and type(self.target) is Target and self.destination is None
        ):
            raise ValueError("Expected a single explicit attack target or movement destination")


@dataclass(frozen=True, slots=True)
class EndObservation:
    """A single later sample. The unplayed alternative has no observation."""

    case_id: str
    sample: PlayerSample

    def __post_init__(self):
        require_digest(self.case_id, "Outcome case")
        if type(self.sample) is not PlayerSample:
            raise ValueError("Expected an end-of-window observation")
        if self.sample.entity is not None:
            _entity(self.sample.entity)
