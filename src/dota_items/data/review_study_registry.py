"""Durable study accounting and pre-observation partitions; no network or model I/O."""

import fcntl
import hashlib
import json
import os
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, experiment_spec, partition_for
from dota_items.data.source_io import parse_source_json, read_source_bytes

AUTHORIZATION_ANCHOR = (
    Path(__file__).resolve().parents[3] / "data" / "review-studies" / "review-study-742a-v1.json"
)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def load(path):
    return parse_source_json(read_source_bytes(Path(path)))


def atomic(path, value, *, immutable=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical(value)
    if immutable and path.exists():
        if read_source_bytes(path) != data:
            raise FileExistsError("Immutable research artifact differs")
        return
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if immutable:
            os.link(temp, path)
        else:
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def initialize(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    protocol = experiment_spec()
    with study_lock(AUTHORIZATION_ANCHOR.parent), study_lock(root):
        previously_authorized = AUTHORIZATION_ANCHOR.exists()
        authorization = {
            "schema": "review-study-authorization/1",
            "root": str(root),
            "protocol_sha256": digest(protocol),
        }
        atomic(AUTHORIZATION_ANCHOR, authorization, immutable=True)
        if previously_authorized and not all(
            (root / name).is_file() for name in ("protocol.json", "registry.json")
        ):
            raise ValueError("Authorized study state is missing; refusing to reset its budget")
        existing_protocol = (root / "protocol.json").exists()
        atomic(root / "protocol.json", protocol, immutable=True)
        if not (root / "registry.json").exists():
            if existing_protocol:
                raise ValueError("Existing study registry is missing; refusing to reset its budget")
            atomic(
                root / "registry.json",
                {
                    "schema": "review-study-registry/1",
                    "protocol_sha256": digest(protocol),
                    "created_at": datetime.now(UTC).isoformat(),
                    "matches": {},
                    "counters": {
                        "metadata_requests": 0,
                        "candidate_pages": 0,
                        "download_attempts": 0,
                        "snapshot_requests": 0,
                        "anchor_requests": 0,
                    },
                    "cursor": None,
                    "seen": [],
                    "evaluation_state": "sealed",
                },
                immutable=True,
            )
        return read_registry(root)


@contextmanager
def study_lock(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".study.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Research study is already being modified") from None
        yield


def read_registry(root):
    root = Path(root).resolve()
    authorization = load(AUTHORIZATION_ANCHOR)
    if authorization != {
        "schema": "review-study-authorization/1",
        "root": str(root),
        "protocol_sha256": digest(experiment_spec()),
    }:
        raise ValueError("Study root differs from the single registered authorization")
    protocol = load(root / "protocol.json")
    if protocol != experiment_spec():
        raise ValueError("Research protocol differs from the registered implementation")
    registry = load(root / "registry.json")
    if registry.get("schema") != "review-study-registry/1" or registry.get(
        "protocol_sha256"
    ) != digest(protocol):
        raise ValueError("Research registry protocol mismatch")
    expected_counters = {
        "metadata_requests",
        "candidate_pages",
        "download_attempts",
        "snapshot_requests",
        "anchor_requests",
    }
    if set(registry["counters"]) != expected_counters:
        raise ValueError("Research request accounting keys are incomplete")
    for name, count in registry["counters"].items():
        limit = LIMITS.get(name, {"snapshot_requests": 3, "anchor_requests": 3}.get(name))
        if type(count) is not int or count < 0 or limit is None or count > limit:
            raise ValueError("Research request accounting is invalid")
    for mid, item in registry["matches"].items():
        if item["partition"] != partition_for(int(mid)):
            raise ValueError("Recorded partition differs from pre-observation assignment")
    if registry["evaluation_state"] not in ("sealed", "started", "completed", "failed"):
        raise ValueError("Invalid evaluation consumption state")
    return registry


def save_registry(root, registry):
    atomic(Path(root) / "registry.json", registry)


def reserve(root, registry, name):
    limit = LIMITS.get(name, {"snapshot_requests": 3, "anchor_requests": 3}.get(name))
    if limit is None or registry["counters"].get(name, 0) >= limit:
        raise ValueError(f"Study budget exhausted: {name}")
    registry["counters"][name] += 1
    save_registry(root, registry)  # Commit the attempt before any HTTP request.


def record_event(root, kind, **fields):
    value = {"kind": kind, "at": datetime.now(UTC).isoformat(), **fields}
    atomic(Path(root) / "events" / (uuid.uuid4().hex + ".json"), value, immutable=True)


def storage_bytes(root):
    """Logical stored bytes, unique inode; partial downloads consume the budget too."""
    totals = {"download_bytes": 0, "derived_bytes": 0}
    seen = set()
    for path in Path(root).rglob("*"):
        if path.is_symlink():
            raise ValueError("Research storage must not use symlinks")
        if not path.is_file():
            continue
        stat = path.stat()
        inode = (stat.st_dev, stat.st_ino)
        if inode in seen:
            continue
        seen.add(inode)
        category = (
            "download_bytes" if "downloads" in path.relative_to(root).parts else "derived_bytes"
        )
        totals[category] += stat.st_size
    return totals


def require_storage_budget(root):
    totals = storage_bytes(root)
    if any(totals[name] >= LIMITS[name] for name in totals):
        raise ValueError("Research storage budget exhausted")
    return totals


def begin_evaluation(root, *, freeze_sha256):
    """Reserve the one evaluation use before opening any held-out outcome payload."""
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Independent evaluation has already been consumed")
        if (
            type(freeze_sha256) is not str
            or len(freeze_sha256) != 64
            or any(char not in "0123456789abcdef" for char in freeze_sha256)
        ):
            raise ValueError("A frozen manifest SHA-256 is required")
        registry.update(evaluation_state="started", evaluation_freeze_sha256=freeze_sha256)
        save_registry(root, registry)
        record_event(root, "evaluation_started", freeze_sha256=freeze_sha256)


def finish_evaluation(root, *, success, receipt_sha256):
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "started":
            raise ValueError("Evaluation must have been reserved before finalization")
        registry.update(
            evaluation_state="completed" if success else "failed",
            evaluation_receipt_sha256=receipt_sha256,
        )
        save_registry(root, registry)
