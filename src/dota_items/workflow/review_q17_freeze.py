"""Q17 final-model read-back and complete evaluation binding; no holdout access."""

import pickle
from dataclasses import asdict

import numpy as np

from dota_items.contracts.review_q17 import PROTOCOL_SHA256
from dota_items.contracts.review_study import PRIMARY_TASKS
from dota_items.contracts.review_study_bindings import freeze_evaluation
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness.review_study_inference import predict


def check_final_write(path, artifact, source_state, learner, rows, payloads):
    """Compare the fitted state with the exact locally produced bytes, before registration.

    Only backends just serialized by this fit may be decoded. The pin and example
    population do not come from the bundle. No study or evaluation file discovery.
    """

    def checked(name, digest):
        return read_source_bytes(verified_reference({"path": name, "sha256": digest}, path))

    checked("manifest.json", artifact.manifest_sha256)
    checked("protocol.json", PROTOCOL_SHA256)
    saved = parse_source_json(checked("model.json", artifact.payload_sha256))
    if saved["backends"].keys() != payloads.keys():
        raise ValueError("Final backend inventory differs")
    backends = {}
    for key, original in payloads.items():
        entry = saved["backends"][key]
        encoded = checked(entry["filename"], entry["sha256"])
        if encoded != original:
            raise ValueError("Backend bytes differ from this trusted fit")
        backends[key] = pickle.loads(encoded)

    def decoded_predict(key, design, output):
        backend = backends[key]
        if output == "probability":
            if list(backend.classes_) != [0, 1]:
                raise ValueError("Read-back class ordering differs")
            return backend.predict_proba(design)[:, 1]
        return backend.predict(design)

    known = [r for r in rows if r.target is not None]
    before = predict(source_state, known, backend_predict=learner.predict_backend)
    after = predict(saved["state"], known, backend_predict=decoded_predict)
    if not len(known) or not np.array_equal(before, after):
        raise ValueError("Final read-back predictions differ")
    return {
        "kind": "development_numerical_readback",
        "artifact": asdict(artifact),
        "cases": len(known),
        "matches": len({r.key.match for r in known}),
        "case_keys_sha256": protocol_digest([asdict(r.key) for r in known]),
        "predictions_sha256": protocol_digest(after.tolist()),
        "max_absolute_difference": 0.0,
    }


def evaluation_combination(development, verified_models, parent):
    """Compose separately authenticated review compositions for one parent evaluation.

    The caller supplies AD2 compositions from trusted consumer resolution and
    final artifact identities from hash-verified ledger receipts. This pure
    check cannot spend the one use, register a consumer or open a study.
    """
    if (
        set(verified_models) != set(PRIMARY_TASKS)
        or development["protocol_sha256"] != PROTOCOL_SHA256
    ):
        raise ValueError("Q17 requires the three verified primary models")
    if (
        development["all_final_models_ready"] is not True
        or parent.evaluation_state != "sealed"
        or parent.evaluation_identity != development["parent_evaluation_identity"]
    ):
        raise ValueError("Final models or the original sealed evaluation are unavailable")
    families = {
        "income_creep_30": "sequence",
        "income_neutral_30": "two_stage_tree",
        "risk_death_30": "calibrated_sequence",
    }
    bindings = {}
    presentations = set()
    for task in PRIMARY_TASKS:
        model, composition = verified_models[task]
        request = composition.request
        presentations.add(composition.presentation)
        if (
            model.model_family != families[task]
            or (request.target_context.patch, request.target_context.build) != ("7.42a", 6999)
            or request.artifact != model
            or model.task.version != task
            or request.capability != "research-prediction"
        ):
            raise ValueError("Verified consumer capability, model or task differs")
        if task == "income_creep_30":
            # Original bytes remain a separate lineage. Their adaptation requires
            # its own verified source-to-artifact equivalence before this step.
            original = development["creep_parent_artifact_sha256"]
            if development.get("creep_verified_adapter", {}) != {
                "original_sha256": original,
                "manifest_sha256": model.manifest_sha256,
            }:
                raise ValueError("Original creep source-to-model equivalence is missing")
        else:
            final = development["tasks"][task]
            if (
                final.get("eligible") is not True
                or final.get("final_status") != "completed"
                or final.get("final_manifest_sha256") != model.manifest_sha256
                or composition.protocol.sha256 != PROTOCOL_SHA256
            ):
                raise ValueError("Final candidate differs from its qualified development receipt")
        bindings[task] = freeze_evaluation(
            composition, evaluation_identity_sha256=parent.evaluation_identity
        )
    if len(presentations) != 1:
        raise ValueError("Primary model compositions require one frozen review presentation")
    value = {
        "schema": "review-q17-combination/1",
        "protocol_sha256": PROTOCOL_SHA256,
        "run_identity": development["run_identity"],
        "parent_evaluation": parent.evaluation_identity,
        "creep_original_sha256": development["creep_parent_artifact_sha256"],
        "models": bindings,
    }
    return {"binding": value, "sha256": protocol_digest(value)}
