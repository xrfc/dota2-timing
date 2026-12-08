"""Immutable study bundles and explicit consumer binding, without fitting.

The writer publishes the manifest last and refuses existing directories. Readers
pin actual bytes to an independently supplied model identity, then resolve an
independently authenticated consumer registry. JSON holds numerical states only;
tree backend bytes reach a caller-supplied decoder/predictor only after every
payload and binding check succeeds. No pickle/joblib loading happens here.

This is a separate engineering format. Existing frozen v1 readers and artifacts
are neither relaxed, rewritten nor automatically registered for new consumers.
"""

import os
import stat
from dataclasses import InitVar, asdict, dataclass, replace
from pathlib import Path

from dota_items.contracts import review_q17
from dota_items.contracts.artifact_versions import (
    ArtifactIdentity,
    CompatibilityRequest,
    ContractIdentity,
)
from dota_items.contracts.review_study_bindings import (
    ReviewComposition,
    bind_review,
    canonical,
    exact,
    identity_from_value,
    parse_json,
    rebind_presentation,
    sha256,
)
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    candidate_spec,
    resolve_protocol,
)
from dota_items.modeling.awareness.review_study_inference import (
    backend_ids,
    predict,
    validate_state,
)

SCHEMA = "review-study-artifact/2"
PAYLOAD_SCHEMA = "review-study-payload/2"
_VERIFIED = object()


def _contract(version, value):
    return ContractIdentity(version, sha256(canonical(value)))


def _protocol(contents, identity):
    if type(identity) is not ContractIdentity or sha256(contents) != identity.sha256:
        raise ValueError("Protocol bytes differ from the expected identity")
    if identity.version == review_q17.SCHEMA:
        return review_q17.approved_protocol(contents)
    value = parse_json(contents)
    version = resolve_protocol(value, expected_sha256=identity.sha256)
    if version != identity.version:
        raise ValueError("Protocol version differs from the expected identity")
    return value


def _contracts(protocol, state):
    reference = protocol.get("original_design", protocol.get("reference_protocol", protocol))
    candidate_spec(state["candidate"], state["task"])
    if protocol["schema"] == review_q17.SCHEMA:
        if protocol["candidates"].get(state["task"]) != state["candidate"]:
            raise ValueError("Candidate is not part of the approved Q17 study")
    elif protocol["schema"] != ENGINEERING_SCHEMA and state["candidate"] not in reference["models"]:
        raise ValueError("Candidate is not part of this exact study protocol")
    task = next(row for row in reference["tasks"] if row["name"] == state["task"])
    features = {
        name: reference[name]
        for name in ("static_features", "sequence_features", "history_offsets", "actions")
    }
    labels = {
        "task": task,
        "income": reference["income"],
        "risk": reference["risk"],
        "unknown": reference["unknown"],
    }
    split = {name: reference[name] for name in ("partition", "split", "seed")}
    if protocol["schema"] in (ENGINEERING_SCHEMA, review_q17.SCHEMA):
        split.update(
            calibration_split=protocol["calibration_split"], seed_rules=protocol["seed_rules"]
        )
    return {
        "task": _contract(task["name"], task),
        "features": _contract("review-study-features/1", features),
        "labels": _contract("review-study-labels/1", labels),
        "split": _contract(reference["split"]["id"], split),
    }


def _identity(manifest, manifest_sha256):
    row = exact(manifest, ("schema", "model", "protocol"), "model manifest")
    if row["schema"] != SCHEMA or type(row["model"]) is not dict:
        raise ValueError("Unsupported study bundle manifest")
    if "manifest_sha256" in row["model"]:
        raise ValueError("Manifest may not declare its own digest")
    identity = identity_from_value(
        {**row["model"], "manifest_sha256": manifest_sha256}, ArtifactIdentity
    )
    if identity.schema != SCHEMA:
        raise ValueError("Unsupported study artifact schema")
    return identity, identity_from_value(row["protocol"], ContractIdentity)


def write_bundle(
    path,
    state,
    *,
    protocol,
    protocol_bytes,
    producer_code_sha256,
    producer_environment_sha256,
    source_context,
    backend_payloads=None,
):
    """Write a new bundle from already fitted/constructed state; never overwrite.

    Protocol-derived task/features/labels/split identities cannot be supplied or
    changed independently. Backend bytes are opaque and are never deserialized.
    An interrupted write lacks a valid manifest and cannot be read as a bundle.
    """
    state = validate_state(state)
    specification = _protocol(protocol_bytes, protocol)
    payloads = {} if backend_payloads is None else backend_payloads
    if type(payloads) is not dict or set(payloads) != set(backend_ids(state)):
        raise ValueError("Backend payload inventory differs from model references")
    inventory = {}
    files = {"protocol.json": protocol_bytes}
    for backend_id, contents in sorted(payloads.items()):
        digest = sha256(contents)
        filename = f"backend-{digest}.bin"
        inventory[backend_id] = {"filename": filename, "sha256": digest}
        files[filename] = contents
    model_bytes = canonical({"schema": PAYLOAD_SCHEMA, "state": state, "backends": inventory})
    identity = ArtifactIdentity(
        schema=SCHEMA,
        manifest_sha256="0" * 64,
        payload_sha256=sha256(model_bytes),
        model_family=state["candidate"],
        producer_code_sha256=producer_code_sha256,
        producer_environment_sha256=producer_environment_sha256,
        source_context=source_context,
        **_contracts(specification, state),
    )
    model_identity = asdict(identity)
    del model_identity["manifest_sha256"]
    manifest_bytes = canonical(
        {"schema": SCHEMA, "model": model_identity, "protocol": asdict(protocol)}
    )
    identity = replace(identity, manifest_sha256=sha256(manifest_bytes))
    files["model.json"] = model_bytes
    files["manifest.json"] = manifest_bytes
    destination = Path(path)
    destination.mkdir()  # exclusive reservation; never replace another directory
    for filename, contents in files.items():
        with (destination / filename).open("xb") as stream:
            stream.write(contents)
    return identity


def _read_bytes(path):
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Bundle payload must be a regular file, not a symlink")
        flags = os.O_RDONLY
        for name in ("O_NOFOLLOW", "O_NONBLOCK", "O_BINARY"):
            flags |= getattr(os, name, 0)
        descriptor = os.open(path, flags)
    except OSError as error:
        raise ValueError("Bundle requires an existing regular file, without symlinks") from error
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (
            opened.st_dev,
            opened.st_ino,
        ):
            raise ValueError("Bundle file changed while opening")
        return stream.read()


@dataclass(frozen=True, slots=True)
class LoadedBundle:
    """Read-only authenticated bytes; use read_bundle to construct this result."""

    identity: ArtifactIdentity
    protocol: ContractIdentity
    composition: ReviewComposition
    model_bytes: bytes
    protocol_bytes: bytes
    backend_payloads: tuple[tuple[str, bytes], ...]
    _verified: InitVar[object] = None

    def __post_init__(self, _verified):
        if _verified is not _VERIFIED:
            raise ValueError("LoadedBundle must come from verified read_bundle")

    @property
    def state(self):
        return parse_json(self.model_bytes)["state"]

    def backend_bytes(self, backend_id):
        for name, contents in self.backend_payloads:
            if name == backend_id:
                return contents
        raise ValueError("Backend is not part of the verified bundle")


def read_bundle(
    path,
    *,
    expected_identity,
    protocol,
    runtime,
    presentation,
    consumers,
    evidence,
    as_of,
    target_context=None,
    capability="historical-reproduction",
):
    """Verify bytes and exact consumer evidence before returning any model state.

    expected_identity, protocol and the registry trust pin must be supplied by
    trusted caller configuration, never copied from a bundle's own digest claims.
    Presentation is explicitly bound to this consumer/model in the returned
    composition; freeze_evaluation can additionally pin a complete evaluation.
    """
    if type(expected_identity) is not ArtifactIdentity:
        raise ValueError("An independent model identity is required")
    source = Path(path)
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Bundle root must be a directory, without symlinks")
    manifest_bytes = _read_bytes(source / "manifest.json")
    if sha256(manifest_bytes) != expected_identity.manifest_sha256:
        raise ValueError("Actual manifest bytes differ from the pinned model")
    actual, actual_protocol = _identity(parse_json(manifest_bytes), sha256(manifest_bytes))
    if actual != expected_identity or actual_protocol != protocol:
        raise ValueError("Manifest identities differ from the requested model/protocol")
    model_bytes = _read_bytes(source / "model.json")
    if sha256(model_bytes) != actual.payload_sha256:
        raise ValueError("Actual model bytes differ from the pinned payload")
    protocol_bytes = _read_bytes(source / "protocol.json")
    specification = _protocol(protocol_bytes, protocol)
    request = CompatibilityRequest(
        actual,
        runtime,
        actual.source_context if target_context is None else target_context,
        capability,
    )
    composition = bind_review(
        request, protocol, presentation, consumers=consumers, evidence=evidence, as_of=as_of
    )
    payload = exact(parse_json(model_bytes), ("schema", "state", "backends"), "model payload")
    if payload["schema"] != PAYLOAD_SCHEMA or type(payload["backends"]) is not dict:
        raise ValueError("Unsupported study model payload")
    state = validate_state(payload["state"])
    if state["candidate"] != actual.model_family:
        raise ValueError("Model family differs from the immutable artifact identity")
    for name, value in _contracts(specification, state).items():
        if getattr(actual, name) != value:
            raise ValueError("Model task/features/labels/split differ from the exact protocol")
    if set(payload["backends"]) != set(backend_ids(state)):
        raise ValueError("Backend inventory differs from model references")
    payloads = []
    expected_files = {"model.json", "manifest.json", "protocol.json"}
    for backend_id, reference in sorted(payload["backends"].items()):
        reference = exact(reference, ("filename", "sha256"), "backend reference")
        digest = ContractIdentity("backend", reference["sha256"]).sha256
        filename = f"backend-{digest}.bin"
        if reference["filename"] != filename:
            raise ValueError("Backend filename is not its registered safe filename")
        contents = _read_bytes(source / filename)
        if sha256(contents) != digest:
            raise ValueError("Actual backend bytes differ from the pinned payload")
        payloads.append((backend_id, contents))
        expected_files.add(filename)
    if {entry.name for entry in source.iterdir()} != expected_files:
        raise ValueError("Bundle file inventory differs from the manifest")
    return LoadedBundle(
        actual, protocol, composition, model_bytes, protocol_bytes, tuple(payloads), _VERIFIED
    )


def predict_bundle(bundle, examples, *, backend_predict=None):
    """Predict without fitting; explicit backend callback receives verified bytes.

    backend_predict(backend_id, immutable_bytes, design, output) owns any trusted
    backend decoding. Neither this function nor read_bundle imports a loader.
    Bytes are retained in memory so later disk changes cannot change prediction.
    """
    if type(bundle) is not LoadedBundle:
        raise ValueError("Prediction requires a verified study bundle")

    def callback(backend_id, design, output):
        if backend_predict is None:
            raise ValueError("Tree prediction requires an explicit trusted backend predictor")
        return backend_predict(backend_id, bundle.backend_bytes(backend_id), design, output)

    return predict(bundle.state, examples, backend_predict=callback)


def rebind_bundle(bundle, presentation, *, consumers, evidence, as_of, runtime=None):
    """Reuse identical model bytes with an explicitly verified consumer/presentation."""
    if type(bundle) is not LoadedBundle:
        raise ValueError("Rebinding requires a verified study bundle")
    composition = rebind_presentation(
        bundle.composition,
        presentation,
        consumers=consumers,
        evidence=evidence,
        as_of=as_of,
        runtime=runtime,
    )
    return replace(bundle, composition=composition, _verified=_VERIFIED)
