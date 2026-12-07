"""Read-only, explicitly trusted review-study versions and shared lineage.

The caller supplies the trusted authority file's *byte* SHA-256.  A v2 child
keeps a pinned parent checkpoint and reads the parent's current ledger on every
inspection.  It owns no request counters or holdout eligibility.  These snapshots
are observations, never leases or authorization for fitting or evaluation.
"""

import hashlib
import json
import math
import stat
from dataclasses import dataclass, field
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, partition_for
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    LEGACY_SCHEMA,
    canonical_bytes,
    protocol_digest,
    protocol_spec,
    require_digest,
    resolve_protocol,
)
from dota_items.data.source_io import read_source_bytes

_COUNTER_LIMITS = {
    **{
        name: LIMITS[name] for name in ("metadata_requests", "candidate_pages", "download_attempts")
    },
    "snapshot_requests": 3,
    "anchor_requests": 3,
}
_TRANSITIONS = {
    "sealed": ("sealed", "started", "completed", "failed"),
    "started": ("started", "completed", "failed"),
    "completed": ("completed",),
    "failed": ("failed",),
}


@dataclass(frozen=True, slots=True)
class StudySnapshot:
    root: str
    protocol_version: str
    protocol_sha256: str
    authority_path: str
    authority_sha256: str
    registry_sha256: str
    budget_identity: str
    evaluation_identity: str
    counters: tuple[tuple[str, int], ...]
    evaluation_state: str
    parent_root: str | None = None
    parent_registry_sha256: str | None = None
    read_only: bool = True
    real_training_allowed: bool = False
    independent_evaluation_allowed: bool = False
    registry_bytes: bytes = field(default=b"", repr=False)


def _sha(contents):
    return hashlib.sha256(contents).hexdigest()


def _canonical_path(value, *, directory=False):
    path = Path(value)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Study paths must be absolute, canonical and without symlinks")
    mode = path.stat().st_mode
    if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
        raise ValueError("Study path has the wrong file type")
    return path


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate study JSON field")
        result[key] = value
    return result


def _number(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Nonfinite study JSON number")
    return result


def _constant(_value):
    raise ValueError("Nonfinite study JSON constant")


def _decode(contents):
    value = json.loads(
        contents, object_pairs_hook=_object, parse_float=_number, parse_constant=_constant
    )
    if type(value) is not dict:
        raise ValueError("Study document must be a JSON object")
    return value


def _read(path, reads):
    path = _canonical_path(path)
    contents = read_source_bytes(path)
    previous = reads.setdefault(path, contents)
    if previous != contents:
        raise ValueError("Study documents changed during inspection")
    return _decode(contents), contents


def _exact(value, expected, message):
    if canonical_bytes(value) != canonical_bytes(expected):
        raise ValueError(message)


def _identity(authority_sha256, root, kind):
    return protocol_digest({"authority_sha256": authority_sha256, "root": str(root), "kind": kind})


def _validate_registry(value, protocol_sha256):
    if (
        value.get("schema") != "review-study-registry/1"
        or value.get("protocol_sha256") != protocol_sha256
    ):
        raise ValueError("Legacy ledger protocol mismatch")
    counters = value.get("counters")
    if type(counters) is not dict or set(counters) != set(_COUNTER_LIMITS):
        raise ValueError("Shared request accounting keys are incomplete")
    for name, count in counters.items():
        if type(count) is not int or not 0 <= count <= _COUNTER_LIMITS[name]:
            raise ValueError("Shared request accounting is invalid")
    matches = value.get("matches")
    if type(matches) is not dict:
        raise ValueError("Legacy ledger requires match records")
    for match, item in matches.items():
        if not match.isdecimal() or match != str(int(match)) or int(match) <= 0:
            raise ValueError("Invalid recorded match identity")
        if type(item) is not dict or item.get("partition") != partition_for(int(match)):
            raise ValueError("Recorded match partition differs from the fixed protocol")
    state = value.get("evaluation_state")
    if type(state) is not str or state not in _TRANSITIONS:
        raise ValueError("Invalid evaluation consumption state")
    markers = {key for key in value if key.startswith("evaluation_")} - {"evaluation_state"}
    if state == "sealed" and markers:
        raise ValueError("Sealed ledger has prior holdout consumption markers")
    if state != "sealed":
        require_digest(value.get("evaluation_freeze_sha256"), "evaluation freeze digest")
    if state in ("completed", "failed"):
        require_digest(value.get("evaluation_receipt_sha256"), "evaluation receipt digest")
    if "evaluation_scoring_state" in value and value["evaluation_scoring_state"] not in (
        "not_started",
        "started",
        "completed",
    ):
        raise ValueError("Invalid evaluation scoring state")
    return value


def _read_v1(root, authority_path, authority_sha256, reads):
    root = _canonical_path(root, directory=True)
    authority_path = _canonical_path(authority_path)
    authority, authority_bytes = _read(authority_path, reads)
    if _sha(authority_bytes) != require_digest(authority_sha256, "trusted authority digest"):
        raise ValueError("Trusted authority bytes differ")
    protocol, _ = _read(root / "protocol.json", reads)
    protocol_sha256 = protocol_digest(protocol_spec(LEGACY_SCHEMA))
    if resolve_protocol(protocol, expected_sha256=protocol_sha256) != LEGACY_SCHEMA:
        raise ValueError("Engineering lineage requires an explicit legacy parent")
    _exact(
        authority,
        {
            "schema": "review-study-authorization/1",
            "root": str(root),
            "protocol_sha256": protocol_sha256,
        },
        "Legacy authority root or protocol differs",
    )
    registry, registry_bytes = _read(root / "registry.json", reads)
    _validate_registry(registry, protocol_sha256)
    return StudySnapshot(
        root=str(root),
        protocol_version=LEGACY_SCHEMA,
        protocol_sha256=protocol_sha256,
        authority_path=str(authority_path),
        authority_sha256=authority_sha256,
        registry_sha256=_sha(registry_bytes),
        budget_identity=_identity(authority_sha256, root, "request-budget"),
        evaluation_identity=_identity(authority_sha256, root, "independent-evaluation"),
        counters=tuple(sorted(registry["counters"].items())),
        evaluation_state=registry["evaluation_state"],
        registry_bytes=registry_bytes,
    )


def _parent_reference(parent, checkpoint_sha256):
    return {
        "root": parent.root,
        "authority_path": parent.authority_path,
        "authority_sha256": parent.authority_sha256,
        "protocol_sha256": parent.protocol_sha256,
        "registry_checkpoint_sha256": checkpoint_sha256,
        "budget_identity": parent.budget_identity,
        "evaluation_identity": parent.evaluation_identity,
    }


def engineering_study_documents(root, parent):
    """Return four documents for an engineering fixture; never write any file.

    ``parent`` is an inspected legacy snapshot. A caller may materialize these
    documents only under its existing scope (tests use tmp_path), then pin the
    SHA-256 of ``authority.json`` when calling ``read_versioned_study``. This
    function neither registers an authority nor creates a research study.
    """
    if type(parent) is not StudySnapshot or parent.protocol_version != LEGACY_SCHEMA:
        raise ValueError("An explicit inspected legacy parent is required")
    if _sha(parent.registry_bytes) != parent.registry_sha256:
        raise ValueError("Parent snapshot bytes differ")
    root = Path(root)
    if not root.is_absolute() or root.resolve() != root or str(root) == parent.root:
        raise ValueError("Engineering child needs a distinct canonical absolute root")
    protocol = protocol_spec(ENGINEERING_SCHEMA)
    protocol_sha256 = protocol_digest(protocol)
    reference = _parent_reference(parent, parent.registry_sha256)
    authority = {
        "schema": "review-study-engineering-authorization/2",
        "root": str(root),
        "protocol_sha256": protocol_sha256,
        "purpose": "synthetic-engineering",
        "parent": reference,
    }
    registry = {
        "schema": "review-study-engineering-registry/2",
        "protocol_sha256": protocol_sha256,
        "status": "engineering-only",
        "parent": reference,
    }
    return {
        "authority.json": canonical_bytes(authority),
        "protocol.json": canonical_bytes(protocol),
        "registry.json": canonical_bytes(registry),
        "parent-registry.json": parent.registry_bytes,
    }


def _verify_progress(checkpoint, current):
    if any(current["counters"][key] < count for key, count in checkpoint["counters"].items()):
        raise ValueError("Parent shared budget moved backwards from its checkpoint")
    if not set(checkpoint["matches"]).issubset(current["matches"]):
        raise ValueError("Parent match accounting moved backwards from its checkpoint")
    if current["evaluation_state"] not in _TRANSITIONS[checkpoint["evaluation_state"]]:
        raise ValueError("Parent holdout consumption moved backwards from its checkpoint")
    for key in ("evaluation_freeze_sha256", "evaluation_token", "evaluation_receipt_sha256"):
        if key in checkpoint and canonical_bytes(current.get(key)) != canonical_bytes(
            checkpoint[key]
        ):
            raise ValueError("Parent holdout consumption identity changed")
    scoring = {"not_started": 0, "started": 1, "completed": 2}
    if (
        "evaluation_scoring_state" in checkpoint
        and scoring.get(current.get("evaluation_scoring_state"), -1)
        < scoring[checkpoint["evaluation_scoring_state"]]
    ):
        raise ValueError("Parent holdout scoring consumption moved backwards")


def _read_v2(root, authority_path, authority_sha256, authority, reads):
    protocol, _ = _read(root / "protocol.json", reads)
    protocol_sha256 = protocol_digest(protocol_spec(ENGINEERING_SCHEMA))
    resolve_protocol(protocol, expected_sha256=protocol_sha256)
    reference = authority.get("parent")
    if type(reference) is not dict:
        raise ValueError("Engineering view requires a bound parent authority")
    if not {"root", "authority_path", "authority_sha256"}.issubset(reference):
        raise ValueError("Parent authority reference is incomplete")
    if reference["root"] == str(root):
        raise ValueError("Engineering lineage cannot reference itself")
    parent = _read_v1(
        reference["root"], reference["authority_path"], reference["authority_sha256"], reads
    )
    checkpoint, checkpoint_bytes = _read(root / "parent-registry.json", reads)
    _validate_registry(checkpoint, parent.protocol_sha256)
    expected_reference = _parent_reference(parent, _sha(checkpoint_bytes))
    _exact(reference, expected_reference, "Parent bytes or shared consumption identities differ")
    _exact(
        authority,
        {
            "schema": "review-study-engineering-authorization/2",
            "root": str(root),
            "protocol_sha256": protocol_sha256,
            "purpose": "synthetic-engineering",
            "parent": expected_reference,
        },
        "Engineering authority differs from its fixed lineage",
    )
    registry, registry_bytes = _read(root / "registry.json", reads)
    _exact(
        registry,
        {
            "schema": "review-study-engineering-registry/2",
            "protocol_sha256": protocol_sha256,
            "status": "engineering-only",
            "parent": expected_reference,
        },
        "Engineering child must inherit the single parent ledger",
    )
    _verify_progress(checkpoint, _decode(parent.registry_bytes))
    return StudySnapshot(
        root=str(root),
        protocol_version=ENGINEERING_SCHEMA,
        protocol_sha256=protocol_sha256,
        authority_path=str(authority_path),
        authority_sha256=authority_sha256,
        registry_sha256=_sha(registry_bytes),
        budget_identity=parent.budget_identity,
        evaluation_identity=parent.evaluation_identity,
        counters=parent.counters,
        evaluation_state=parent.evaluation_state,
        parent_root=parent.root,
        parent_registry_sha256=parent.registry_sha256,
        registry_bytes=registry_bytes,
    )


def read_versioned_study(root, *, authority_path, authority_sha256):
    """Inspect an exact v1 or engineering v2 and verify current parent accounting.

    Example: ``read_versioned_study(root, authority_path=trusted_file,
    authority_sha256=trusted_sha256)``. There is no fallback to a new root, no
    default global anchor and no allowance to consume a snapshot's holdout.
    """
    require_digest(authority_sha256, "trusted authority digest")
    root = _canonical_path(root, directory=True)
    authority_path = _canonical_path(authority_path)
    reads = {}
    authority, authority_bytes = _read(authority_path, reads)
    if _sha(authority_bytes) != authority_sha256:
        raise ValueError("Trusted authority bytes differ")
    schema = authority.get("schema")
    if schema == "review-study-authorization/1":
        result = _read_v1(root, authority_path, authority_sha256, reads)
    elif schema == "review-study-engineering-authorization/2":
        result = _read_v2(root, authority_path, authority_sha256, authority, reads)
    else:
        raise ValueError("Unknown review study authority version")
    for path, contents in reads.items():
        if read_source_bytes(_canonical_path(path)) != contents:
            raise ValueError("Study documents changed during inspection")
    return result
