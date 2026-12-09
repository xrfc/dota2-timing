"""Separate study model, consumer and presentation identities; standard-library only.

The registry digest is an independently trusted input, never read from a model
bundle. Authenticating a registry/evidence snapshot checks its binding, not the
truth of arbitrary claimed validation results or permission to start research.
The application must obtain that digest from its approved registration source.
No real compatibility registration is installed by this module.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, fields
from datetime import datetime

from dota_items.contracts.artifact_versions import (
    ArtifactIdentity,
    CompatibilityRecord,
    CompatibilityRequest,
    ContractIdentity,
    GameContext,
    RuntimeIdentity,
    resolve,
    validate_matrix,
)

REGISTRY_SCHEMA = "review-study-consumers/1"
EVIDENCE_SCHEMA = "review-study-consumer-evidence/1"
COMPOSITION_SCHEMA = "review-study-composition/1"


def sha256(contents):
    if type(contents) is not bytes:
        raise ValueError("Expected immutable bytes")
    return hashlib.sha256(contents).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def parse_json(contents):
    if type(contents) is not bytes:
        raise ValueError("Expected immutable JSON bytes")
    try:
        value = json.loads(
            contents,
            object_pairs_hook=_unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")),
        )
        canonical(value)
        return value
    except (UnicodeError, json.JSONDecodeError, TypeError, OverflowError) as error:
        raise ValueError("Malformed JSON document") from error


def exact(value, names, name):
    if type(value) is not dict or set(value) != set(names):
        raise ValueError(f"Invalid {name} fields")
    return dict(value)


def _digest(value):
    ContractIdentity("digest", value)


def _typed(value, expected):
    if type(value) is not expected:
        raise ValueError(f"Expected {expected.__name__}")


def identity_from_value(value, kind):
    """Strict reconstruction of existing identity contracts, never arbitrary types."""
    allowed = {
        ContractIdentity,
        GameContext,
        ArtifactIdentity,
        RuntimeIdentity,
        CompatibilityRequest,
        CompatibilityRecord,
    }
    if kind not in allowed:
        raise ValueError("Unsupported identity contract")
    row = exact(value, (field.name for field in fields(kind)), kind.__name__)
    nested = {
        ArtifactIdentity: {
            "task": ContractIdentity,
            "features": ContractIdentity,
            "labels": ContractIdentity,
            "split": ContractIdentity,
            "source_context": GameContext,
        },
        RuntimeIdentity: {"contract": ContractIdentity},
        CompatibilityRequest: {
            "artifact": ArtifactIdentity,
            "runtime": RuntimeIdentity,
            "target_context": GameContext,
        },
        CompatibilityRecord: {"request": CompatibilityRequest},
    }.get(kind, {})
    for name, child in nested.items():
        row[name] = identity_from_value(row[name], child)
    if kind is CompatibilityRecord:
        for name in ("starts_at", "review_by"):
            if type(row[name]) is not str:
                raise ValueError("Expected explicit support time")
            try:
                row[name] = datetime.fromisoformat(row[name])
            except ValueError as error:
                raise ValueError("Invalid support time") from error
    return kind(**row)


def record_value(record):
    _typed(record, CompatibilityRecord)
    row = asdict(record)
    row["starts_at"] = record.starts_at.isoformat()
    row["review_by"] = record.review_by.isoformat()
    return row


@dataclass(frozen=True, slots=True)
class ConsumerRegistration:
    record: CompatibilityRecord
    protocol: ContractIdentity

    def __post_init__(self):
        _typed(self.record, CompatibilityRecord)
        _typed(self.protocol, ContractIdentity)


def registry_bytes(registrations):
    """Encode a registry for independent approval; encoding does not approve it."""
    if type(registrations) is not tuple:
        raise ValueError("Registrations must be an immutable tuple")
    for registration in registrations:
        _typed(registration, ConsumerRegistration)
    validate_matrix(tuple(item.record for item in registrations))
    return canonical(
        {
            "schema": REGISTRY_SCHEMA,
            "registrations": [
                {"record": record_value(item.record), "protocol": asdict(item.protocol)}
                for item in registrations
            ],
        }
    )


@dataclass(frozen=True, slots=True, init=False)
class TrustedConsumers:
    """Registry bytes pinned by a separately trusted digest, not bundle metadata.

    A caller-provided bare CompatibilityRecord is deliberately insufficient.
    This wrapper does not discover, install or approve any real registrations.
    """

    _registrations: tuple[ConsumerRegistration, ...]
    _sha256: str

    def __init__(self, contents, *, expected_sha256):
        _digest(expected_sha256)
        if sha256(contents) != expected_sha256:
            raise ValueError("Consumer registry bytes do not match the trusted digest")
        row = exact(parse_json(contents), ("schema", "registrations"), "consumer registry")
        if row["schema"] != REGISTRY_SCHEMA or type(row["registrations"]) is not list:
            raise ValueError("Unsupported consumer registry")
        registrations = []
        for item in row["registrations"]:
            item = exact(item, ("record", "protocol"), "consumer registration")
            registrations.append(
                ConsumerRegistration(
                    identity_from_value(item["record"], CompatibilityRecord),
                    identity_from_value(item["protocol"], ContractIdentity),
                )
            )
        validate_matrix(tuple(item.record for item in registrations))
        object.__setattr__(self, "_registrations", tuple(registrations))
        object.__setattr__(self, "_sha256", expected_sha256)

    @property
    def digest(self):
        return self._sha256

    def resolve(self, request, protocol, *, evidence, as_of):
        _typed(protocol, ContractIdentity)
        record = resolve(tuple(item.record for item in self._registrations), request, as_of=as_of)
        registration = next(item for item in self._registrations if item.record == record)
        if registration.protocol != protocol:
            raise ValueError("Consumer registration belongs to another study protocol")
        if type(evidence) is not dict:
            raise ValueError("Expected independently supplied evidence bytes")
        for expected in {record.evidence_sha256, record.target_evidence_sha256} - {None}:
            if expected not in evidence or sha256(evidence[expected]) != expected:
                raise ValueError("Consumer evidence bytes do not match registration")
        claim = exact(
            parse_json(evidence[record.evidence_sha256]),
            ("schema", "record_id", "request", "protocol"),
            "consumer evidence binding",
        )
        if (
            claim["schema"] != EVIDENCE_SCHEMA
            or claim["record_id"] != record.record_id
            or identity_from_value(claim["request"], CompatibilityRequest) != request
            or identity_from_value(claim["protocol"], ContractIdentity) != protocol
        ):
            raise ValueError("Consumer evidence refers to another model or protocol")
        return record


@dataclass(frozen=True, slots=True)
class PresentationIdentity:
    contract: ContractIdentity
    code_sha256: str
    assets_sha256: str
    rules_sha256: str

    def __post_init__(self):
        _typed(self.contract, ContractIdentity)
        for value in (self.code_sha256, self.assets_sha256, self.rules_sha256):
            _digest(value)


@dataclass(frozen=True, slots=True)
class ReviewComposition:
    request: CompatibilityRequest
    protocol: ContractIdentity
    presentation: PresentationIdentity
    registry_sha256: str
    record_id: str
    evidence_sha256: str

    def __post_init__(self):
        _typed(self.request, CompatibilityRequest)
        _typed(self.protocol, ContractIdentity)
        _typed(self.presentation, PresentationIdentity)
        _digest(self.registry_sha256)
        _digest(self.evidence_sha256)
        if type(self.record_id) is not str or not self.record_id.strip():
            raise ValueError("Missing consumer registration identity")


def bind_review(request, protocol, presentation, *, consumers, evidence, as_of):
    _typed(consumers, TrustedConsumers)
    _typed(presentation, PresentationIdentity)
    record = consumers.resolve(request, protocol, evidence=evidence, as_of=as_of)
    return ReviewComposition(
        request, protocol, presentation, consumers.digest, record.record_id, record.evidence_sha256
    )


def rebind_presentation(previous, presentation, *, consumers, evidence, as_of, runtime=None):
    """Reuse the exact model/protocol; a changed consumer needs exact registration."""
    _typed(previous, ReviewComposition)
    old = previous.request
    request = CompatibilityRequest(
        old.artifact,
        old.runtime if runtime is None else runtime,
        old.target_context,
        old.capability,
    )
    return bind_review(
        request,
        previous.protocol,
        presentation,
        consumers=consumers,
        evidence=evidence,
        as_of=as_of,
    )


def require_same_model(previous, revised):
    _typed(previous, ReviewComposition)
    _typed(revised, ReviewComposition)
    if (
        previous.request.artifact != revised.request.artifact
        or previous.protocol != revised.protocol
        or previous.request.target_context != revised.request.target_context
        or previous.request.capability != revised.request.capability
    ):
        raise ValueError("Model/protocol/context changes are not presentation revisions")


def freeze_evaluation(composition, *, evaluation_identity_sha256):
    """Bind the complete combination without opening or granting an evaluation."""
    _typed(composition, ReviewComposition)
    _digest(evaluation_identity_sha256)
    value = {
        "schema": COMPOSITION_SCHEMA,
        "review": asdict(composition),
        "evaluation_identity_sha256": evaluation_identity_sha256,
    }
    return {"binding": value, "sha256": sha256(canonical(value))}
