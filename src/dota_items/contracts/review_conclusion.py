"""Immutable, predecision-only DTOs for the 7.42a review presentation boundary.

These objects validate shape and binding, never authenticate files or admit a
model. Only the trusted workflow may construct ReviewEligibility after checking
its manifest and evidence bytes. A prediction cannot grant itself eligibility.
"""

import math
from dataclasses import dataclass
from types import MappingProxyType

from dota_items.contracts.review_study import ACTIONS, PATCH, CaseKey, task_spec

CONCLUSION_SCHEMA = "review-study-conclusion/2"
REPORT_SCHEMA = "review-study-report/2"
ACTION_SCHEMA = "review-study-after-action/1"
OUTCOME_SCHEMA = "review-study-after-outcome/1"
LEVELS = ("conditional_tendency", "tradeoff", "insufficient_evidence")
CAPABILITIES = ("unavailable", "research-prediction", "product-advice")
REQUIRED_CONDITIONS = MappingProxyType(
    {
        "stay_lane": (
            "lane_resource_present",
            "lane_accessible",
            "lane_clearance_feasible",
            "lane_exit_feasible",
        ),
        "move_to_jungle": (
            "camp_resource_present",
            "jungle_route_reachable",
            "camp_clearance_feasible",
            "jungle_exit_feasible",
        ),
    }
)


def _text(value, name):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be nonempty trimmed text")


def _digest(value, name):
    if (
        type(value) is not str
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError(f"{name} must be a lowercase SHA-256 digest")


def _key(value):
    if type(value) is not CaseKey:
        raise ValueError("Expected an exact CaseKey")


def _context(patch, build):
    if patch != PATCH or type(patch) is not str:
        raise ValueError("Review conclusions require exact patch 7.42a")
    if type(build) is not int or build <= 0:
        raise ValueError("Review conclusions require an explicit positive build")


def _tuple(value, item_type, name):
    if type(value) not in (list, tuple) or any(type(x) is not item_type for x in value):
        raise ValueError(f"{name} has unexpected entries")
    return tuple(value)


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    key: CaseKey
    patch: str
    build: int
    protocol_sha256: str
    input_sha256: str

    def __post_init__(self):
        _key(self.key)
        _context(self.patch, self.build)
        _digest(self.protocol_sha256, "protocol_sha256")
        _digest(self.input_sha256, "input_sha256")


@dataclass(frozen=True, slots=True)
class ReviewPrediction:
    key: CaseKey
    task: str
    artifact_sha256: str
    protocol_sha256: str
    input_sha256: str
    patch: str
    build: int
    value: float | None
    action: str | None = None
    missing_reason: str | None = None

    def __post_init__(self):
        _key(self.key)
        _context(self.patch, self.build)
        spec = task_spec(self.task)
        for name in ("artifact_sha256", "protocol_sha256", "input_sha256"):
            _digest(getattr(self, name), name)
        if spec.condition_on_action:
            if self.action not in ACTIONS:
                raise ValueError("Income prediction requires an explicit route condition")
        elif self.action is not None:
            raise ValueError("Behavior and observational risk are not action-conditioned")
        if self.value is None:
            _text(self.missing_reason, "missing_reason")
        elif (
            type(self.value) not in (int, float)
            or not math.isfinite(self.value)
            or self.value < 0
            or (spec.kind in ("behavior", "risk") and self.value > 1)
            or self.missing_reason is not None
        ):
            raise ValueError("Invalid prediction value or missingness")


@dataclass(frozen=True, slots=True)
class ReviewEligibility:
    """Trusted workflow result, not a DTO accepted from a prediction/HTTP body.

    The receipt digest is an audit binding, not a signature. The caller must check
    the actual manifest, protocol, input, support period and requested capability.
    """

    decision: ReviewDecision
    capability: str
    admitted_models: tuple[tuple[str, str], ...] = ()
    receipt_sha256: str | None = None
    reason_codes: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.decision) is not ReviewDecision or self.capability not in CAPABILITIES:
            raise ValueError("Invalid trusted eligibility result")
        if type(self.admitted_models) not in (tuple, list):
            raise ValueError("Expected explicit task/artifact eligibility pairs")
        admitted = []
        for pair in self.admitted_models:
            if type(pair) not in (tuple, list) or len(pair) != 2:
                raise ValueError("Invalid task/artifact eligibility pair")
            task_spec(pair[0])
            _digest(pair[1], "admitted artifact")
            admitted.append(tuple(pair))
        if len(admitted) != len(set(admitted)):
            raise ValueError("Duplicate admitted model")
        object.__setattr__(self, "admitted_models", tuple(admitted))
        reasons = _tuple(self.reason_codes, str, "reason_codes")
        for reason in reasons:
            _text(reason, "reason code")
        object.__setattr__(self, "reason_codes", reasons)
        if self.capability == "unavailable":
            if admitted or not reasons:
                raise ValueError("Unavailable eligibility requires reasons and no models")
        elif not admitted or self.receipt_sha256 is None or reasons:
            raise ValueError("Admitted eligibility requires models, receipt and no rejections")
        if self.receipt_sha256 is not None:
            _digest(self.receipt_sha256, "eligibility receipt")


@dataclass(frozen=True, slots=True)
class Evidence:
    key: CaseKey
    code: str
    text: str
    observed_at: int
    source_sha256: str
    kind: str = "visible"

    def __post_init__(self):
        _key(self.key)
        _text(self.code, "evidence code")
        _text(self.text, "evidence text")
        _digest(self.source_sha256, "evidence source")
        if type(self.observed_at) is not int or not 0 <= self.observed_at <= self.key.t:
            raise ValueError("Evidence must be observed within the game at or before the decision")
        if self.kind not in ("visible", "derived"):
            raise ValueError("Only visible or explicitly derived predecision evidence is accepted")


@dataclass(frozen=True, slots=True)
class ActionCondition:
    action: str
    name: str
    status: str
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self):
        if self.action not in ACTIONS or self.name not in REQUIRED_CONDITIONS[self.action]:
            raise ValueError("Unregistered action condition")
        if self.status not in ("met", "unmet", "unknown"):
            raise ValueError("Condition status must preserve unknown explicitly")
        evidence = _tuple(self.evidence, Evidence, "condition evidence")
        if self.status != "unknown" and not evidence:
            raise ValueError("A known condition requires predecision evidence")
        object.__setattr__(self, "evidence", evidence)


@dataclass(frozen=True, slots=True)
class ActionReason:
    action: str
    direction: str
    evidence: Evidence

    def __post_init__(self):
        if self.action not in ACTIONS or self.direction not in ("supports", "opposes"):
            raise ValueError("Invalid directional action evidence")
        if type(self.evidence) is not Evidence:
            raise ValueError("Expected exact Evidence")


@dataclass(frozen=True, slots=True)
class ActionEvidence:
    decision: ReviewDecision
    conditions: tuple[ActionCondition, ...] = ()
    reasons: tuple[ActionReason, ...] = ()
    tradeoffs: tuple[Evidence, ...] = ()
    change_conditions: tuple[str, ...] = ()
    retreat_conditions: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.decision) is not ReviewDecision:
            raise ValueError("Expected exact ReviewDecision")
        for name, item_type in (
            ("conditions", ActionCondition),
            ("reasons", ActionReason),
            ("tradeoffs", Evidence),
            ("change_conditions", str),
            ("retreat_conditions", str),
        ):
            object.__setattr__(self, name, _tuple(getattr(self, name), item_type, name))
        for text in (*self.change_conditions, *self.retreat_conditions):
            _text(text, "condition text")
        identities = [(c.action, c.name) for c in self.conditions]
        if len(identities) != len(set(identities)):
            raise ValueError("Duplicate action condition")
        evidence = (
            *(e for condition in self.conditions for e in condition.evidence),
            *(reason.evidence for reason in self.reasons),
            *self.tradeoffs,
        )
        if any(e.key != self.decision.key for e in evidence):
            raise ValueError("Evidence belongs to another decision")
