"""Synthetic identities only: these tests install no real compatibility rows."""

from dataclasses import FrozenInstanceError, asdict, replace
from datetime import UTC, datetime, timedelta

import pytest

from dota_items.contracts.artifact_versions import (
    REAL_COMPATIBILITY_MATRIX,
    ArtifactIdentity,
    CompatibilityRecord,
    CompatibilityRequest,
    ContractIdentity,
    GameContext,
    RuntimeIdentity,
)
from dota_items.contracts.review_study_bindings import (
    EVIDENCE_SCHEMA,
    ConsumerRegistration,
    PresentationIdentity,
    TrustedConsumers,
    bind_review,
    canonical,
    freeze_evaluation,
    parse_json,
    rebind_presentation,
    registry_bytes,
    require_same_model,
    sha256,
)

NOW = datetime(2026, 1, 2, tzinfo=UTC)
DIGEST = "a" * 64
CONTRACT = ContractIdentity("synthetic-contract/1", DIGEST)
CONTEXT = GameContext("synthetic-fixture", 1, "build-confirmed", DIGEST, DIGEST, DIGEST, DIGEST)
ARTIFACT = ArtifactIdentity(
    "synthetic-artifact/1",
    DIGEST,
    DIGEST,
    "mean",
    DIGEST,
    DIGEST,
    CONTRACT,
    CONTRACT,
    CONTRACT,
    CONTRACT,
    CONTEXT,
)
RUNTIME = RuntimeIdentity(DIGEST, DIGEST, CONTRACT)
REQUEST = CompatibilityRequest(ARTIFACT, RUNTIME, CONTEXT, "historical-reproduction")
PRESENTATION = PresentationIdentity(CONTRACT, DIGEST, DIGEST, DIGEST)


def approved_fixture(request=REQUEST, *, protocol=CONTRACT, claim_change=None, **record_changes):
    claim = {
        "schema": EVIDENCE_SCHEMA,
        "record_id": "synthetic-only",
        "request": asdict(request),
        "protocol": asdict(protocol),
    }
    if claim_change:
        claim_change(claim)
    evidence_bytes = canonical(claim)
    evidence_digest = sha256(evidence_bytes)
    record = CompatibilityRecord(
        "synthetic-only",
        request,
        "validated",
        "supported",
        evidence_digest,
        NOW - timedelta(days=1),
        NOW + timedelta(days=1),
    )
    record = replace(record, **record_changes)
    contents = registry_bytes((ConsumerRegistration(record, protocol),))
    # A deliberately independent test trust pin; production must obtain approval.
    registry = TrustedConsumers(contents, expected_sha256=sha256(contents))
    return registry, {evidence_digest: evidence_bytes}


def bind(registry, evidence, request=REQUEST, protocol=CONTRACT, presentation=PRESENTATION):
    return bind_review(
        request, protocol, presentation, consumers=registry, evidence=evidence, as_of=NOW
    )


def test_complete_composition_changes_when_presentation_changes_but_not_model():
    registry, evidence = approved_fixture()
    original = bind(registry, evidence)
    revised = rebind_presentation(
        original,
        replace(PRESENTATION, assets_sha256="b" * 64),
        consumers=registry,
        evidence=evidence,
        as_of=NOW,
    )
    require_same_model(original, revised)
    assert original.request.artifact is revised.request.artifact
    assert original.registry_sha256 == revised.registry_sha256
    first = freeze_evaluation(original, evaluation_identity_sha256="c" * 64)
    second = freeze_evaluation(revised, evaluation_identity_sha256="c" * 64)
    assert first["sha256"] != second["sha256"]
    assert first["sha256"] == sha256(canonical(first["binding"]))
    assert REAL_COMPATIBILITY_MATRIX == ()


def test_changed_consumer_requires_its_own_explicit_registration():
    registry, evidence = approved_fixture()
    original = bind(registry, evidence)
    runtime = replace(RUNTIME, code_sha256="b" * 64)
    with pytest.raises(ValueError, match="unregistered"):
        rebind_presentation(
            original,
            PRESENTATION,
            runtime=runtime,
            consumers=registry,
            evidence=evidence,
            as_of=NOW,
        )
    new_registry, new_evidence = approved_fixture(replace(REQUEST, runtime=runtime))
    revised = rebind_presentation(
        original,
        PRESENTATION,
        runtime=runtime,
        consumers=new_registry,
        evidence=new_evidence,
        as_of=NOW,
    )
    require_same_model(original, revised)
    assert revised.request.runtime == runtime
    assert revised.request.artifact == original.request.artifact


@pytest.mark.parametrize(
    "change",
    [
        {"producer_code_sha256": "b" * 64},
        {"payload_sha256": "b" * 64},
        {"features": replace(CONTRACT, sha256="b" * 64)},
        {"labels": replace(CONTRACT, sha256="b" * 64)},
        {"split": replace(CONTRACT, sha256="b" * 64)},
    ],
)
def test_model_or_research_changes_cannot_masquerade_as_presentation(change):
    registry, evidence = approved_fixture()
    original = bind(registry, evidence)
    changed = replace(original, request=replace(REQUEST, artifact=replace(ARTIFACT, **change)))
    with pytest.raises(ValueError, match="not presentation"):
        require_same_model(original, changed)
    with pytest.raises(ValueError, match="unregistered"):
        bind(registry, evidence, request=changed.request)


def test_protocol_change_is_rejected_by_consumer_and_presentation_gates():
    registry, evidence = approved_fixture()
    original = bind(registry, evidence)
    protocol = replace(CONTRACT, sha256="b" * 64)
    with pytest.raises(ValueError, match="another study protocol"):
        bind(registry, evidence, protocol=protocol)
    with pytest.raises(ValueError, match="not presentation"):
        require_same_model(original, replace(original, protocol=protocol))


def test_bare_records_and_unpinned_or_modified_registries_are_not_authority():
    registry, evidence = approved_fixture()
    with pytest.raises(ValueError, match="TrustedConsumers"):
        bind((), evidence)
    with pytest.raises(ValueError, match="trusted digest"):
        TrustedConsumers(registry_bytes(()), expected_sha256=registry.digest)
    with pytest.raises(FrozenInstanceError):
        registry._registrations = ()
    empty = registry_bytes(())
    with pytest.raises(ValueError, match="unregistered"):
        bind(TrustedConsumers(empty, expected_sha256=sha256(empty)), evidence)


@pytest.mark.parametrize("mode", ["missing", "corrupted", "mutable"])
def test_actual_evidence_bytes_are_required(mode):
    registry, evidence = approved_fixture()
    digest = next(iter(evidence))
    if mode == "missing":
        evidence.clear()
    elif mode == "corrupted":
        evidence[digest] += b" "
    else:
        evidence[digest] = bytearray(evidence[digest])
    with pytest.raises(ValueError):
        bind(registry, evidence)


@pytest.mark.parametrize("field", ["schema", "record_id", "request", "protocol"])
def test_matching_digest_cannot_hide_evidence_for_a_different_binding(field):
    changes = {
        "schema": "unknown",
        "record_id": "different",
        "request": asdict(replace(REQUEST, runtime=replace(RUNTIME, code_sha256="b" * 64))),
        "protocol": asdict(replace(CONTRACT, sha256="b" * 64)),
    }
    registry, evidence = approved_fixture(
        claim_change=lambda claim: claim.update({field: changes[field]})
    )
    with pytest.raises(ValueError, match="another model or protocol"):
        bind(registry, evidence)


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"revoked": True}, "record_revoked"),
        ({"validation_state": "candidate"}, "unvalidated_record"),
        ({"support_state": "retired"}, "retired_record"),
        ({"review_by": NOW}, "outside_support_window"),
    ],
)
def test_existing_compatibility_lifecycle_remains_mandatory(changes, reason):
    registry, evidence = approved_fixture(**changes)
    with pytest.raises(ValueError, match=reason):
        bind(registry, evidence)


def test_prediction_capability_requires_target_evidence_bytes():
    request = replace(REQUEST, capability="research-prediction")
    target = b"synthetic target validation"
    registry, evidence = approved_fixture(request, target_evidence_sha256=sha256(target))
    with pytest.raises(ValueError, match="evidence bytes"):
        bind(registry, evidence, request=request)
    evidence[sha256(target)] = target
    assert bind(registry, evidence, request=request).request.capability == "research-prediction"


@pytest.mark.parametrize("contents", [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}', b"\xff"])
def test_strict_json_never_accepts_ambiguous_or_nonfinite_claims(contents):
    with pytest.raises(ValueError):
        parse_json(contents)
