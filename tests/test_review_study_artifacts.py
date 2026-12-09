"""Temporary synthetic bundles only; no fitted legacy models or match data."""

import os
import subprocess
import sys
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from dota_items.contracts.artifact_versions import (
    REAL_COMPATIBILITY_MATRIX,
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
    canonical,
    freeze_evaluation,
    parse_json,
    registry_bytes,
    sha256,
)
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    canonical_bytes,
    protocol_spec,
)
from dota_items.modeling.awareness.review_study_artifacts import (
    predict_bundle,
    read_bundle,
    rebind_bundle,
    write_bundle,
)

NOW = datetime(2026, 1, 2, tzinfo=UTC)
DIGEST = "a" * 64
CONTRACT = ContractIdentity("synthetic-contract/1", DIGEST)
CONTEXT = GameContext("synthetic-fixture", 1, "build-confirmed", DIGEST, DIGEST, DIGEST, DIGEST)
RUNTIME = RuntimeIdentity(DIGEST, DIGEST, CONTRACT)
PRESENTATION = PresentationIdentity(CONTRACT, DIGEST, DIGEST, DIGEST)
PROTOCOL_BYTES = canonical_bytes(protocol_spec())
PROTOCOL = ContractIdentity(ENGINEERING_SCHEMA, sha256(PROTOCOL_BYTES))


def sequence_state():
    return {
        "schema": "review-study-state/2",
        "task": "risk_death_30",
        "candidate": "calibrated_sequence",
        "model": {
            "kind": "calibrated_sequence",
            "a": 2.0,
            "b": -1.0,
            "base": {
                "kind": "sequence",
                "output": "probability",
                "condition_on_action": False,
                "static_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
                "sequence_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
                "parameters": [0.0] * 254 + [1.0],
                "target_mean": 0.0,
                "target_scale": 1.0,
            },
        },
    }


def tree_state():
    return {
        "schema": "review-study-state/2",
        "task": "risk_death_30",
        "candidate": "tree",
        "model": {
            "kind": "tree",
            "output": "probability",
            "condition_on_action": False,
            "backend_id": "synthetic-tree",
            "input_columns": [0, 1, 2],
        },
    }


def rows():
    # Intentionally lacks target, fold and outcome fields: pure inference needs none.
    return [SimpleNamespace(static=[0.0] * 7, sequence=[[0.0] * 7] * 3, action=None)]


def write(path, state=None, *, backend_payloads=None, **changes):
    kwargs = {
        "protocol": PROTOCOL,
        "protocol_bytes": PROTOCOL_BYTES,
        "producer_code_sha256": DIGEST,
        "producer_environment_sha256": DIGEST,
        "source_context": CONTEXT,
        "backend_payloads": backend_payloads,
    }
    kwargs.update(changes)
    return write_bundle(path, sequence_state() if state is None else state, **kwargs)


def access(identity, *, runtime=RUNTIME):
    request = CompatibilityRequest(identity, runtime, CONTEXT, "historical-reproduction")
    evidence = canonical(
        {
            "schema": EVIDENCE_SCHEMA,
            "record_id": "synthetic-only",
            "request": asdict(request),
            "protocol": asdict(PROTOCOL),
        }
    )
    record = CompatibilityRecord(
        "synthetic-only",
        request,
        "validated",
        "supported",
        sha256(evidence),
        NOW - timedelta(days=1),
        NOW + timedelta(days=1),
    )
    registry = registry_bytes((ConsumerRegistration(record, PROTOCOL),))
    return {
        "expected_identity": identity,
        "protocol": PROTOCOL,
        "runtime": runtime,
        "presentation": PRESENTATION,
        "consumers": TrustedConsumers(registry, expected_sha256=sha256(registry)),
        "evidence": {sha256(evidence): evidence},
        "as_of": NOW,
    }


def test_load_predict_and_rebind_reuse_exact_bytes_without_any_fit(tmp_path, monkeypatch):
    import scipy.optimize
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

    from dota_items.modeling.awareness import review_study_models
    from dota_items.modeling.awareness.review_study_training import NumericalLearner

    forbidden = Mock(side_effect=AssertionError("No fitting or optimization is authorized"))
    monkeypatch.setattr(scipy.optimize, "minimize", forbidden)
    monkeypatch.setattr(review_study_models, "minimize", forbidden)
    monkeypatch.setattr(review_study_models, "fit_model", forbidden)
    monkeypatch.setattr(HistGradientBoostingClassifier, "fit", forbidden)
    monkeypatch.setattr(HistGradientBoostingRegressor, "fit", forbidden)
    monkeypatch.setattr(NumericalLearner, "fit_component", forbidden)
    monkeypatch.setattr(NumericalLearner, "fit_sigmoid", forbidden)
    path = tmp_path / "model"
    identity = write(path)
    arguments = access(identity)
    bundle = read_bundle(path, **arguments)
    before = {file.name: file.read_bytes() for file in path.iterdir()}
    prediction = predict_bundle(bundle, rows())
    assert prediction == pytest.approx([1 / (1 + np.exp(-1))])
    revised = rebind_bundle(
        bundle,
        replace(PRESENTATION, assets_sha256="b" * 64),
        consumers=arguments["consumers"],
        evidence=arguments["evidence"],
        as_of=NOW,
    )
    assert revised.identity == identity
    assert revised.model_bytes is bundle.model_bytes
    assert revised.protocol_bytes is bundle.protocol_bytes
    assert predict_bundle(revised, rows()) == pytest.approx(prediction)
    assert {file.name: file.read_bytes() for file in path.iterdir()} == before
    assert freeze_evaluation(bundle.composition, evaluation_identity_sha256=DIGEST) != (
        freeze_evaluation(revised.composition, evaluation_identity_sha256=DIGEST)
    )
    forbidden.assert_not_called()
    assert REAL_COMPATIBILITY_MATRIX == ()


def test_tree_bytes_are_not_decoded_until_explicit_prediction(tmp_path):
    path = tmp_path / "tree"
    identity = write(path, tree_state(), backend_payloads={"synthetic-tree": b"opaque tree bytes"})
    decoder = Mock(return_value=np.asarray([0.25]))
    bundle = read_bundle(path, **access(identity))
    decoder.assert_not_called()
    with pytest.raises(ValueError, match="explicit trusted backend"):
        predict_bundle(bundle, rows())
    assert predict_bundle(bundle, rows(), backend_predict=decoder) == pytest.approx([0.25])
    backend_id, contents, design, output = decoder.call_args.args
    assert (backend_id, contents, design.shape, output) == (
        "synthetic-tree",
        b"opaque tree bytes",
        (1, 3),
        "probability",
    )
    # No TOCTOU: authenticated in-memory bytes survive subsequent disk changes.
    next(path.glob("backend-*.bin")).write_bytes(b"replaced on disk")
    predict_bundle(bundle, rows(), backend_predict=decoder)
    assert decoder.call_args.args[1] == b"opaque tree bytes"


def test_two_stage_bundle_authenticates_both_backends_before_composition(tmp_path):
    path = tmp_path / "two-stage"
    leaf = {
        "kind": "tree",
        "condition_on_action": True,
        "input_columns": [0, 1, 2],
    }
    state = {
        "schema": "review-study-state/2",
        "task": "income_neutral_30",
        "candidate": "two_stage_tree",
        "model": {
            "kind": "two_stage_tree",
            "occurrence": {**leaf, "output": "probability", "backend_id": "occurrence"},
            "positive": {**leaf, "output": "income", "backend_id": "positive"},
        },
    }
    identity = write(path, state, backend_payloads={"occurrence": b"0.6", "positive": b"100"})
    bundle = read_bundle(path, **access(identity))
    examples = rows()
    examples[0].action = protocol_spec()["reference_protocol"]["actions"][0]
    callback = Mock(side_effect=lambda name, contents, design, output: [float(contents)])
    assert predict_bundle(bundle, examples, backend_predict=callback) == pytest.approx([60.0])
    assert {call.args[0] for call in callback.call_args_list} == {"occurrence", "positive"}
    callback.reset_mock()
    (path / f"backend-{sha256(b'100')}.bin").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Actual backend bytes"):
        predict_bundle(read_bundle(path, **access(identity)), examples, backend_predict=callback)
    callback.assert_not_called()


@pytest.mark.parametrize("filename", ["manifest.json", "model.json", "protocol.json", "backend"])
def test_every_tampered_file_is_rejected_before_a_decoder_can_run(tmp_path, filename):
    path = tmp_path / "tree"
    identity = write(path, tree_state(), backend_payloads={"synthetic-tree": b"opaque tree bytes"})
    file = next(path.glob("backend-*.bin")) if filename == "backend" else path / filename
    file.write_bytes(file.read_bytes() + b"tampered")
    decoder = Mock(side_effect=AssertionError("Unverified bytes reached a decoder"))
    with pytest.raises(ValueError):
        predict_bundle(read_bundle(path, **access(identity)), rows(), backend_predict=decoder)
    decoder.assert_not_called()


def test_unknown_or_untrusted_consumer_is_rejected_before_predictor(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    arguments = access(identity)
    arguments["runtime"] = replace(RUNTIME, code_sha256="b" * 64)
    with pytest.raises(ValueError, match="unregistered"):
        read_bundle(path, **arguments)
    arguments = access(identity)
    arguments["consumers"] = ()
    with pytest.raises(ValueError, match="TrustedConsumers"):
        read_bundle(path, **arguments)
    arguments = access(identity)
    digest = next(iter(arguments["evidence"]))
    arguments["evidence"][digest] += b" "
    with pytest.raises(ValueError, match="evidence bytes"):
        read_bundle(path, **arguments)


def test_changed_runtime_needs_new_registration_without_rewriting_model(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    arguments = access(identity)
    bundle = read_bundle(path, **arguments)
    runtime = replace(RUNTIME, code_sha256="b" * 64)
    with pytest.raises(ValueError, match="unregistered"):
        rebind_bundle(
            bundle,
            PRESENTATION,
            runtime=runtime,
            consumers=arguments["consumers"],
            evidence=arguments["evidence"],
            as_of=NOW,
        )
    revised_access = access(identity, runtime=runtime)
    revised = rebind_bundle(
        bundle,
        PRESENTATION,
        runtime=runtime,
        consumers=revised_access["consumers"],
        evidence=revised_access["evidence"],
        as_of=NOW,
    )
    assert revised.model_bytes is bundle.model_bytes
    assert revised.identity is bundle.identity
    assert revised.composition.request.runtime == runtime


def test_fake_feature_identity_rejected_even_with_consistent_manifest_and_registration(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    manifest = parse_json((path / "manifest.json").read_bytes())
    manifest["model"]["features"]["sha256"] = "b" * 64
    contents = canonical(manifest)
    (path / "manifest.json").write_bytes(contents)
    counterfeit = replace(
        identity,
        manifest_sha256=sha256(contents),
        features=replace(identity.features, sha256="b" * 64),
    )
    with pytest.raises(ValueError, match="task/features/labels/split"):
        read_bundle(path, **access(counterfeit))


def test_mismatched_payload_and_producer_identities_are_rejected(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    changed = replace(identity, producer_code_sha256="b" * 64)
    with pytest.raises(ValueError, match="Manifest identities"):
        read_bundle(path, **access(changed))
    changed = replace(identity, payload_sha256="b" * 64)
    with pytest.raises(ValueError, match="Manifest identities"):
        read_bundle(path, **access(changed))


def test_state_copy_cannot_mutate_verified_prediction_or_forge_bundle(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    bundle = read_bundle(path, **access(identity))
    bundle.state["model"]["b"] = 100.0
    assert bundle.state["model"]["b"] == -1.0
    with pytest.raises(ValueError, match="verified read_bundle"):
        replace(bundle, model_bytes=b"forged")


def test_existing_directory_is_never_overwritten(tmp_path):
    path = tmp_path / "model"
    write(path)
    original = {file.name: file.read_bytes() for file in path.iterdir()}
    with pytest.raises(FileExistsError):
        write(path)
    assert {file.name: file.read_bytes() for file in path.iterdir()} == original


def test_protocol_is_exact_and_validated_before_creating_directory(tmp_path):
    path = tmp_path / "model"
    changed = protocol_spec()
    changed["reference_protocol"]["static_features"][0] = "future_outcome"
    contents = canonical_bytes(changed)
    with pytest.raises(ValueError, match="exact registered"):
        write(
            path,
            protocol_bytes=contents,
            protocol=ContractIdentity(ENGINEERING_SCHEMA, sha256(contents)),
        )
    assert not path.exists()


@pytest.mark.parametrize(
    "payloads", [{}, {"other": b"data"}, {"synthetic-tree": bytearray(b"data")}]
)
def test_incomplete_or_mutable_backend_inventory_is_rejected(tmp_path, payloads):
    with pytest.raises(ValueError):
        write(tmp_path / "model", tree_state(), backend_payloads=payloads)


def test_extra_files_and_symlink_payloads_are_rejected(tmp_path):
    path = tmp_path / "model"
    identity = write(path)
    (path / "undeclared.bin").write_bytes(b"extra")
    with pytest.raises(ValueError, match="inventory"):
        read_bundle(path, **access(identity))
    (path / "undeclared.bin").unlink()
    contents = (path / "model.json").read_bytes()
    external = tmp_path / "actual-model.json"
    external.write_bytes(contents)
    (path / "model.json").unlink()
    try:
        (path / "model.json").symlink_to(external)
    except OSError:
        pytest.skip("Current platform does not permit symlink creation")
    with pytest.raises(ValueError, match="symlink"):
        read_bundle(path, **access(identity))


def test_reader_runs_without_optional_posix_open_flags(tmp_path, monkeypatch):
    path = tmp_path / "model"
    identity = write(path)
    monkeypatch.delattr(os, "O_NOFOLLOW", raising=False)
    monkeypatch.delattr(os, "O_NONBLOCK", raising=False)
    bundle = read_bundle(path, **access(identity))
    assert predict_bundle(bundle, rows()).shape == (1,)


def test_cold_artifact_import_has_no_training_optimizer_or_sklearn_dependency():
    script = """
import sys
class BlockTraining:
    def find_spec(self, fullname, path=None, target=None):
        blocked = ('sklearn', 'scipy.optimize',
                   'dota_items.modeling.awareness.review_study_models',
                   'dota_items.modeling.awareness.review_study_training')
        if any(fullname == name or fullname.startswith(name + '.') for name in blocked):
            raise AssertionError('Training dependency imported: ' + fullname)
sys.meta_path.insert(0, BlockTraining())
from dota_items.modeling.awareness.review_study_artifacts import predict_bundle, read_bundle
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
