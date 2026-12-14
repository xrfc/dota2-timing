"""Immutable decision and two independently supplied observations for the synthetic reader."""

from dataclasses import asdict, dataclass, field
from itertools import pairwise

from .numeric import number
from .review_study_versions import protocol_digest, require_digest
from .transition_player import PlayerKey, PlayerSample

SCHEMA = "transition-decision/2"
# Demonstration windows only. No change to the original route or outcome protocols.
ORDER_SECONDS = 3
Entity = tuple[int, int]
Position = tuple[float, float]


def require_consistent_clocks(records):
    """Cross-check already typed anchors without inferring clock rates or filling gaps."""
    # Independent facts can share a stamp. A received tick fixes both other
    # clocks, but multiple received ticks can share a network tick or game second.
    # A present PlayerSample marks the very first tick of that game second.
    stamps, first_ticks = set(), set()
    for record in records:
        if record.tick is not None:
            stamps.add((record.tick, record.second, record.net_tick))
            if type(record) is PlayerSample:
                first_ticks.add(record.tick)
    for (tick, second, net), (later, game_time, network_time) in pairwise(sorted(stamps)):
        if (
            tick == later
            or second > game_time
            or net > network_time
            or (second == game_time and later in first_ticks)
        ):
            raise ValueError("Conflicting native, game or network clocks")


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
        if type(self.team) is not int or self.team not in (2, 3, 4):
            raise ValueError("Invalid unit team")
        if (
            type(self.kind) is not str
            or self.kind not in ("lane", "siege", "hero", "neutral")
            or (self.kind == "neutral") != (self.team == 4)
        ):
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
class Camp:
    """Registered synthetic area in world units, not proof of inventory or a path."""

    site: int
    center: Position
    radius: float

    def __post_init__(self):
        _position(self.center)
        if (
            type(self.site) is not int
            or self.site < 0
            or not number(self.radius)
            or self.radius <= 0
        ):
            raise ValueError("Invalid camp geometry")


@dataclass(frozen=True, slots=True)
class Readiness:
    """Only an observed skill slot, equipment slots and current attack state. No effect inferred."""

    equipped_slots: tuple[int, ...] | None = None
    skill_slot: int | None = None
    learned: bool | None = None
    cooldown_s: float | None = None
    mana_cost: float | None = None
    attack_ready: bool | None = None

    def __post_init__(self):
        slots = self.equipped_slots
        if slots is not None and not (
            type(slots) is tuple
            and all(type(s) is int and s >= 0 for s in slots)
            and slots == tuple(sorted(set(slots)))
        ):
            raise ValueError("Invalid observed equipment slots")
        if self.skill_slot is None:
            if any(v is not None for v in (self.learned, self.cooldown_s, self.mana_cost)):
                raise ValueError("Missing skill slot")
        elif type(self.skill_slot) is not int or self.skill_slot < 0:
            raise ValueError("Invalid skill slot")
        if any(v is not None and type(v) is not bool for v in (self.learned, self.attack_ready)):
            raise ValueError("Expected an explicit readiness flag")
        if any(
            v is not None and (not number(v) or v < 0) for v in (self.cooldown_s, self.mana_cost)
        ):
            raise ValueError("Invalid skill resource observation")


@dataclass(frozen=True, slots=True)
class LastSeen:
    """A past visible hero position. Never presented as a current location."""

    target: Target
    position: Position
    second: int
    tick: int
    net_tick: int

    def __post_init__(self):
        if type(self.target) is not Target or self.target.kind != "hero":
            raise ValueError("Invalid historical hero")
        _position(self.position)
        if any(type(n) is not int or n < 0 for n in (self.second, self.tick, self.net_tick)):
            raise ValueError("Invalid contact clock")


@dataclass(frozen=True, slots=True)
class DecisionPoint:
    """One tick-start snapshot. Its ID deliberately has no link to a future file or event."""

    actor: PlayerSample
    units: tuple[VisibleUnit, ...]
    focus: Target | None
    wave: tuple[Target, ...] = ()
    camp: Camp | None = None
    readiness: Readiness | None = None
    last_seen: tuple[LastSeen, ...] = ()
    unit_feed: bool = True
    schema: str = field(default=SCHEMA, init=False)
    decision_type: str = field(default="transition_snapshot", init=False)

    def __post_init__(self):
        if type(self.actor) is not PlayerSample or type(self.units) is not tuple:
            raise ValueError("Expected a player sample and immutable observations")
        if self.actor.entity is not None:
            _entity(self.actor.entity)
        if self.actor.status in ("missing_frame", "missing_entity_manager") and (
            self.units or self.unit_feed
        ):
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
        if type(self.unit_feed) is not bool or (
            not self.unit_feed and any(u.target.kind != "hero" for u in self.units)
        ):
            raise ValueError("Unit evidence contradicts feed availability")
        if self.camp is not None and type(self.camp) is not Camp:
            raise ValueError("Invalid observation geometry")
        if self.readiness is not None and (
            type(self.readiness) is not Readiness or self.actor.health is None
        ):
            raise ValueError("Unknown player state cannot certify readiness")
        if not (
            type(self.wave) is tuple
            and all(
                type(t) is Target
                and t.kind in ("lane", "siege")
                and t.team != self.actor.player.observer_team
                and any(u.target == t for u in self.units)
                for t in self.wave
            )
            and self.wave == tuple(sorted(set(self.wave), key=lambda t: t.entity))
        ):
            raise ValueError("The registered wave must be made up of current enemy lane units")
        if not (
            type(self.last_seen) is tuple
            and all(
                type(seen) is LastSeen
                and seen.target.team != self.actor.player.observer_team
                and seen.second < self.actor.second
                and self.actor.tick is not None
                and seen.tick < self.actor.tick
                and seen.net_tick <= self.actor.net_tick
                and seen.target.entity[0] not in indices
                and (self.actor.entity is None or seen.target.entity[0] != self.actor.entity[0])
                for seen in self.last_seen
            )
        ):
            raise ValueError("Historical contact conflicts with the current clock or entity")
        previous_indices = [seen.target.entity[0] for seen in self.last_seen]
        if previous_indices != sorted(set(previous_indices)):
            raise ValueError("Duplicate or unordered last sightings")
        require_consistent_clocks(self.last_seen)

    @property
    def case_id(self):
        """Context digest. Source identity describes protocol and roster, never future bytes."""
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
class EvidenceLink:
    """One later module's native anchor and closed interval of recorded seconds."""

    reference: str
    module: str
    player: PlayerKey
    actor_entity: Entity
    second: int
    tick: int
    net_tick: int
    start: int
    end: int
    target: Target | None = None
    members: tuple[Target, ...] = ()

    def __post_init__(self):
        require_digest(self.reference, "Linked observation")
        _entity(self.actor_entity)
        if not (
            type(self.player) is PlayerKey
            and self.module in ("whole_wave", "assessment", "last_hit", "arrival")
            and all(
                type(i) is int and i >= 0
                for i in (self.second, self.tick, self.net_tick, self.start, self.end)
            )
            and self.start <= self.second <= self.end
            and (self.target is None or type(self.target) is Target)
            and type(self.members) is tuple
            and all(type(u) is Target and u.kind in ("lane", "siege") for u in self.members)
        ):
            raise ValueError("Invalid module, identity or recorded interval")
        indices = [u.entity[0] for u in self.members]
        if indices != sorted(set(indices)):
            raise ValueError("Ambiguous wave members")
