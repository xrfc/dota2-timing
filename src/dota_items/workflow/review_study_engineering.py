"""Synthetic integration of the new review interfaces; never opens a study ledger.

The example registration is local to a constructed fixture. It is not a real
compatibility registration, a fitted model, or evidence of prediction quality.
"""

import platform
from dataclasses import asdict, replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from dota_items.contracts import (
    artifact_versions,
    review_study,
    review_study_bindings,
    review_study_versions,
)
from dota_items.contracts.artifact_versions import (
    CompatibilityRecord,
    CompatibilityRequest,
    ContractIdentity,
    GameContext,
    RuntimeIdentity,
)
from dota_items.contracts.review_study import CaseKey, Example, fold_for
from dota_items.contracts.review_study_bindings import (
    EVIDENCE_SCHEMA,
    ConsumerRegistration,
    PresentationIdentity,
    TrustedConsumers,
    canonical,
    freeze_evaluation,
    registry_bytes,
    sha256,
)
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    canonical_bytes,
    protocol_digest,
    protocol_spec,
)
from dota_items.modeling.awareness import review_study_artifacts as artifacts
from dota_items.modeling.awareness import review_study_inference as inference


def _identity(label):
    return ContractIdentity(label, sha256(label.encode()))


def _code_digest(paths):
    return sha256(canonical({Path(p).name: sha256(Path(p).read_bytes()) for p in paths}))


def synthetic_check(destination):
    """Publish a constructed-state round trip to a new directory, without fitting.

    This command never accepts a model/study/source path. All cases, states,
    compatibility records and timestamps below belong to this synthetic fixture.
    """
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    spec = protocol_spec()
    protocol_bytes = canonical_bytes(spec)
    protocol = ContractIdentity(ENGINEERING_SCHEMA, protocol_digest(spec))
    environment = canonical(
        {"python": platform.python_version(), "numpy": version("numpy"), "scipy": version("scipy")}
    )
    consumer_sources = tuple(
        module.__file__
        for module in (
            artifacts,
            inference,
            artifact_versions,
            review_study,
            review_study_bindings,
            review_study_versions,
        )
    )
    code = _code_digest((__file__, *consumer_sources))
    context = GameContext(
        "synthetic-fixture",
        1,
        "build-confirmed",
        sha256(b"synthetic-context"),
        sha256(b"synthetic-parser"),
        sha256(b"synthetic-map"),
        sha256(b"synthetic-mechanics"),
    )
    base = {
        "kind": "sequence",
        "output": "probability",
        "condition_on_action": False,
        "static_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "sequence_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "parameters": [0.0] * 254 + [0.5],
        "target_mean": 0.0,
        "target_scale": 1.0,
    }
    state = inference.make_state(
        "risk_death_30",
        "calibrated_sequence",
        {"kind": "calibrated_sequence", "base": base, "a": 1.0, "b": -0.5},
    )
    identity = artifacts.write_bundle(
        destination / "model",
        state,
        protocol=protocol,
        protocol_bytes=protocol_bytes,
        producer_code_sha256=code,
        producer_environment_sha256=sha256(environment),
        source_context=context,
    )
    runtime = RuntimeIdentity(
        _code_digest(consumer_sources),
        sha256(environment),
        _identity("synthetic-review-consumer/1"),
    )
    presentation = PresentationIdentity(
        _identity("synthetic-review-presentation/1"),
        sha256(b"synthetic-renderer"),
        sha256(b"synthetic-copy-a"),
        sha256(b"synthetic-conclusion-rules"),
    )
    request = CompatibilityRequest(identity, runtime, context, "historical-reproduction")
    record_id = "synthetic-constructed-state-only"
    evidence_bytes = canonical(
        {
            "schema": EVIDENCE_SCHEMA,
            "record_id": record_id,
            "request": asdict(request),
            "protocol": asdict(protocol),
        }
    )
    evidence = {sha256(evidence_bytes): evidence_bytes}
    as_of = datetime(2026, 12, 7, tzinfo=UTC)
    record = CompatibilityRecord(
        record_id,
        request,
        "validated",
        "supported",
        sha256(evidence_bytes),
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2027, 1, 1, tzinfo=UTC),
    )
    registry = registry_bytes((ConsumerRegistration(record, protocol),))
    # This pin comes from this known fixture builder, never from the model bundle.
    consumers = TrustedConsumers(registry, expected_sha256=sha256(registry))
    bundle = artifacts.read_bundle(
        destination / "model",
        expected_identity=identity,
        protocol=protocol,
        runtime=runtime,
        presentation=presentation,
        consumers=consumers,
        evidence=evidence,
        as_of=as_of,
    )
    example = Example(
        CaseKey(1, "synthetic-hero", 900),
        fold_for(1),
        (0.0,) * 7,
        ((0.0,) * 7,) * 3,
        None,
    )
    predictions = artifacts.predict_bundle(bundle, [example]).tolist()
    revised = artifacts.rebind_bundle(
        bundle,
        replace(presentation, assets_sha256=sha256(b"synthetic-copy-b")),
        consumers=consumers,
        evidence=evidence,
        as_of=as_of,
    )
    unchanged_predictions = artifacts.predict_bundle(revised, [replace(example, target=1)]).tolist()
    evaluation_id = sha256(b"synthetic-evaluation-identity-not-a-holdout")
    before = freeze_evaluation(bundle.composition, evaluation_identity_sha256=evaluation_id)
    after = freeze_evaluation(revised.composition, evaluation_identity_sha256=evaluation_id)
    refused = False
    try:
        artifacts.rebind_bundle(
            bundle,
            presentation,
            consumers=consumers,
            evidence=evidence,
            as_of=as_of,
            runtime=replace(runtime, code_sha256=sha256(b"unregistered-consumer")),
        )
    except ValueError:
        refused = True
    checks = {
        "constructed_prediction": predictions == [0.5],
        "presentation_preserves_model_bytes": bundle.model_bytes == revised.model_bytes,
        "presentation_preserves_artifact_identity": bundle.identity == revised.identity,
        "presentation_and_target_do_not_change_prediction": predictions == unchanged_predictions,
        "complete_evaluation_binding_changes": before["sha256"] != after["sha256"],
        "unregistered_consumer_rejected": refused,
    }
    if not all(checks.values()):
        raise ValueError("Synthetic review integration check failed")
    receipt = {
        "schema": "review-study-engineering-check/1",
        "status": "engineering-only",
        "checks": checks,
        "predictions": predictions,
        "artifact": asdict(identity),
        "protocol": asdict(protocol),
        "registry_sha256": consumers.digest,
        "original_composition": before,
        "revised_composition": after,
        "real_training_runs": 0,
        "real_models_loaded": 0,
        "study_ledgers_opened": 0,
        "real_compatibility_registrations_added": 0,
    }
    for name, contents in (
        ("environment.json", environment),
        ("synthetic-consumers.json", registry),
        ("synthetic-evidence.json", evidence_bytes),
        ("receipt.json", canonical(receipt)),
    ):
        (destination / name).write_bytes(contents)
    return receipt
