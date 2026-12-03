"""Current-snapshot method observations and independent source qualification.

These DTOs validate shape and binding, not files or gameplay mechanics. Only the
trusted workflow may issue MethodSourceQualification after authenticating its
sources and engineering receipt. Model eligibility cannot provide this authority.
No target, future event, predicted outcome or route preference is accepted here.
"""

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from types import MappingProxyType

from dota_items.contracts.review_conclusion import ReviewDecision

METHOD_SCHEMA = "review-study-method/1"
METHOD_HEROES = MappingProxyType(
    {
        "antimage_blink": "npc_dota_hero_antimage",
        "juggernaut_blade_fury": "npc_dota_hero_juggernaut",
    }
)
REQUIRED_CERTIFICATIONS = (
    "owner_identity",
    "pre_update_tick",
    "method_identity",
    "level",
    "remaining_cooldown",
    "charge_count",
    "in_phase",
)


def _digest(value, name):
    if (
        type(value) is not str
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError(f"{name} must be a lowercase SHA-256 digest")


def _integer(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")


def _identity(decision, method):
    if type(decision) is not ReviewDecision:
        raise ValueError("Expected exact ReviewDecision")
    if type(method) is not str or method not in METHOD_HEROES:
        raise ValueError("Unregistered exact method name")
    if decision.key.hero != METHOD_HEROES[method]:
        raise ValueError("Method does not belong to the decision's own hero")


@dataclass(frozen=True, slots=True)
class MethodObservation:
    """Own-hero row at the decision's original first pre-update tick.

    hero_index and ability_index are positions in the source frame lists, not
    entity IDs. The current producer has no ability handle/serial in each row;
    no independent ability entity identity is asserted by this DTO.
    source_sha256 is the capture JSON digest also bound by the projection;
    frame_sha256 is the canonical JSON digest of the complete selected frame,
    not the gzip file or the original JSONL line bytes.
    """

    decision: ReviewDecision
    method: str
    observed_at: int
    tick: int
    source_sha256: str
    frame_sha256: str
    hero_entity_index: int
    hero_entity_serial: int
    hero_index: int
    ability_index: int
    level: int | None = None
    cooldown: float | None = None
    charges: int | None = None
    in_phase: bool | None = None

    def __post_init__(self):
        _identity(self.decision, self.method)
        if type(self.observed_at) is not int or self.observed_at != self.decision.key.t:
            raise ValueError("Method observation must use the exact decision second")
        for name in (
            "tick",
            "hero_entity_index",
            "hero_entity_serial",
            "hero_index",
            "ability_index",
        ):
            _integer(getattr(self, name), name)
        if self.hero_index >= 10 or self.ability_index >= 32:
            raise ValueError("Method source list index is out of bounds")
        for name in ("source_sha256", "frame_sha256"):
            _digest(getattr(self, name), name)
        for name in ("level", "charges"):
            value = getattr(self, name)
            if value is not None:
                _integer(value, name)
        if self.cooldown is not None and (
            type(self.cooldown) not in (int, float) or not math.isfinite(self.cooldown)
        ):
            raise ValueError("Cooldown must be finite numeric or explicitly missing")
        if self.in_phase is not None and type(self.in_phase) is not bool:
            raise ValueError("in_phase must be boolean or explicitly missing")


def observation_digest(observation):
    """Domain-separated binding of all observed fields, identity and provenance."""
    if type(observation) is not MethodObservation:
        raise ValueError("Expected exact MethodObservation")
    payload = json.dumps(
        {"schema": METHOD_SCHEMA, "observation": asdict(observation)},
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class MethodSourceQualification:
    """Trusted source-reader result, never accepted directly from an HTTP body.

    Digests are references, not signatures. The workflow verifies actual bytes,
    owner/row binding, source closure and the scope of each certified field. A
    missing configuration dependency or certification leaves the claim unknown.
    """

    decision: ReviewDecision
    method: str
    observation_sha256: str
    source_build: int | None = None
    base_config_sha256: str | None = None
    method_config_sha256: str | None = None
    receipt_sha256: str | None = None
    certified_fields: tuple[str, ...] = ()
    no_charge_config_verified: bool = False

    def __post_init__(self):
        _identity(self.decision, self.method)
        _digest(self.observation_sha256, "observation_sha256")
        if self.source_build is not None:
            if type(self.source_build) is not int or self.source_build <= 0:
                raise ValueError("Source build must be a positive integer or missing")
        for name in ("base_config_sha256", "method_config_sha256", "receipt_sha256"):
            value = getattr(self, name)
            if value is not None:
                _digest(value, name)
        fields = self.certified_fields
        if type(fields) not in (list, tuple) or any(
            type(field) is not str or field not in REQUIRED_CERTIFICATIONS for field in fields
        ):
            raise ValueError("Unregistered method field certification")
        if len(set(fields)) != len(fields):
            raise ValueError("Duplicate method field certification")
        object.__setattr__(self, "certified_fields", tuple(fields))
        if type(self.no_charge_config_verified) is not bool:
            raise ValueError("No-charge verification must be an explicit boolean")
        if (fields or self.no_charge_config_verified) and self.receipt_sha256 is None:
            raise ValueError("Source certifications require an independent receipt")
