"""An observer's selected player, independently of role, action or future outcomes."""

import re
from dataclasses import dataclass, field

from .numeric import number
from .review_study import PATCH
from .review_study_versions import require_digest

SCHEMA = "transition-player/1"
START, STOP = 600, 900
SLOTS = frozenset((*range(5), *range(128, 133)))
UNOBSERVED = frozenset(
    (
        "missing_frame",
        "missing_entity_manager",
        "missing_player",
        "hidden",
        "visibility_unknown",
        "entity_unknown",
    )
)
UNLOCATED = frozenset(("life_unknown", "dying", "dead", "health_unconfirmed", "position_unknown"))


@dataclass(frozen=True, slots=True)
class PlayerKey:
    """Source identifies the input cohort/protocol, never a player's external account."""

    match_id: int
    player_slot: int
    hero_id: int
    npc_name: str
    observer_team: int
    patch: str
    build: int
    source_identity: str
    protocol_version: str = field(default=SCHEMA, init=False)

    def __post_init__(self):
        if not (
            type(self.match_id) is int
            and self.match_id > 0
            and type(self.player_slot) is int
            and self.player_slot in SLOTS
            and type(self.hero_id) is int
            and self.hero_id > 0
            and type(self.npc_name) is str
            and re.fullmatch(r"npc_dota_hero_[a-z0-9_]+", self.npc_name)
            and type(self.observer_team) is int
            and self.observer_team == (2 if self.player_slot < 5 else 3)
            and self.patch == PATCH
            and type(self.build) is int
            and self.build == 6999
        ):
            raise ValueError("Invalid transition player, observer or source identity")
        require_digest(self.source_identity, "Transition source")


@dataclass(frozen=True, slots=True)
class PlayerSample:
    """One game second at its first pre-update tick. Positions use world units."""

    player: PlayerKey
    second: int
    tick: int | None
    net_tick: int | None
    status: str
    entity: tuple[int, int] | None = None  # (index, serial) of the selected hero
    position: tuple[float, float] | None = None
    health: float | None = None
    mana: float | None = None
    last_hits: int | None = None

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and type(self.status) is str
            and type(self.second) is int
            and START <= self.second < STOP
        ):
            raise ValueError("Invalid transition player or second")
        for tick in (self.tick, self.net_tick):
            if self.status == "missing_frame":
                if tick is not None:
                    raise ValueError("An absent frame has no observed clock")
            elif type(tick) is not int or tick < 0:
                raise ValueError("Invalid observed clock")
        if self.status in UNOBSERVED:
            if self.entity is not None:
                raise ValueError("Unobserved hero cannot certify an entity")
        elif not (
            type(self.entity) is tuple
            and len(self.entity) == 2
            and all(type(v) is int and v >= 0 for v in self.entity)
        ):
            raise ValueError("Expected a selected hero index and serial")
        if self.status == "located":
            if not (
                type(self.position) is tuple
                and len(self.position) == 2
                and all(number(v) for v in self.position)
            ):
                raise ValueError("Expected a finite world position")
        elif self.status not in UNOBSERVED | UNLOCATED or self.position is not None:
            raise ValueError("Unrecognized status or unexpected hero position")
        if self.status in ("located", "position_unknown"):
            if not (
                number(self.health)
                and self.health > 0
                and (self.mana is None or number(self.mana) and self.mana >= 0)
                and (self.last_hits is None or type(self.last_hits) is int and self.last_hits >= 0)
            ):
                raise ValueError("Invalid living hero state")
        elif any(v is not None for v in (self.health, self.mana, self.last_hits)):
            raise ValueError("Cannot carry state through an unobserved or nonliving hero")
