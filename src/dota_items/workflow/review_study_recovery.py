"""Development preparation and orphan recovery under the original study authority."""

import hashlib
import re
import time
import uuid
from collections import Counter
from pathlib import Path

from dota_items.contracts.review_study import LIMITS
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_registry import (
    read_registry,
    save_registry,
    study_lock,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow.review_study_environment import preflight
from dota_items.workflow.review_study_processing import COMPATIBILITY, _run_worker


def _attempt_path(root, mid, value):
    """Accept only the registered worker layout, including attempts made by v1."""
    path = Path(value)
    if (
        path.parent != root / "prepared" / mid
        or not re.fullmatch("[0-9a-f]{32}", path.name)
        or path != path.resolve()
        or not path.is_dir()
    ):
        raise ValueError("Preparation attempt differs from its registered match directory")
    return path


def _receipt_path(ref, directory, filename):
    # Check the location before reading any bytes, including those in other partitions.
    if not isinstance(ref, dict) or ref.get("path") != str(directory / filename):
        raise ValueError(f"Unexpected preparation artifact location: {filename}")
    return verified_reference(ref, directory)


def _manifest_result(root, registry, mid, item, attempt):
    path = attempt / "manifest.json"
    if path.is_symlink():
        raise ValueError("Preparation manifest must not be a symlink")
    if not path.exists():
        return {"status": "parse_failed", "preparation_error": "IncompleteWorker"}
    raw = read_source_bytes(path)
    manifest = parse_source_json(raw)
    expected = {
        "schema": "review-study-preparation/1",
        "match_id": int(mid),
        "partition": "development",
        "protocol_sha256": registry["protocol_sha256"],
        "demo": item["demo"],
        "metadata": item["metadata"],
        "patch_snapshot": registry["snapshot"],
    }
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("match_id")) is not int
        or any(k not in manifest or manifest[k] != v for k, v in expected.items())
        or manifest.get("capture_origin") != item.get("reuse_capture")
        or manifest.get("recapture_origin") != item.get("recapture_origin")
    ):
        raise ValueError("Preparation manifest differs from its registered inputs")

    _receipt_path(manifest.get("prepared"), attempt, "projection.json")
    if item.get("reuse_capture"):
        # A reprojection writes a fresh projection but keeps the original capture/frames.
        ref = item["reuse_capture"]
        prior = _attempt_path(root, mid, Path(ref["path"]).parent)
        origin = parse_source_json(read_source_bytes(_receipt_path(ref, prior, "manifest.json")))
        if (
            origin["match_id"] != int(mid)
            or origin["partition"] != "development"
            or origin["protocol_sha256"] != registry["protocol_sha256"]
            or any(origin[k] != manifest[k] for k in ("demo", "metadata", "frames", "capture"))
            or origin["capture"] != item["capture"]
        ):
            raise ValueError("Reprojection differs from its registered capture")
        capture_dir = _attempt_path(root, mid, Path(origin["capture"]["path"]).parent)
    else:
        capture_dir = attempt
    _receipt_path(manifest.get("frames"), capture_dir, "frames.jsonl.gz")
    _receipt_path(manifest.get("capture"), capture_dir, "capture.json")
    return {
        "status": "prepared",
        "parsed": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()},
        "prepared": manifest["prepared"],
        "capture": manifest["capture"],
    }


def _finish_attempt(root, registry, mid, item):
    attempt = _attempt_path(root, mid, item["processing_attempt"])
    lock_dir = attempt / "worker-lock"
    lock = lock_dir / ".study.lock"
    if lock != lock.resolve() or not lock.is_file():
        raise ValueError("Missing original worker lock; worker termination is unverified")
    with study_lock(lock_dir):
        result = _manifest_result(root, registry, mid, item, attempt)
        # The audit entry and the terminal status share one atomic registry replacement.
        item.setdefault("preparation_history", []).append({"attempt": str(attempt), **result})
        item.update(result)
        if item["status"] == "prepared":
            item.pop("recapture_pending", None)
            item.pop("preparation_error", None)
        save_registry(root, registry)
    return result["status"]


def _sealed_registry(root):
    registry = read_registry(root)
    if registry["evaluation_state"] != "sealed" or any(
        key.startswith("evaluation_") and key != "evaluation_state" for key in registry
    ):
        raise ValueError("Development recovery is closed after independent evaluation consumption")
    return registry


def _pending(registry):
    return [
        (mid, item)
        for mid, item in registry["matches"].items()
        if item["partition"] == "development" and item["status"] == "processing"
    ]


def recover_development(root):
    """Reconcile already registered attempts. Never dispatch a worker or a learner."""
    root = Path(root).resolve(strict=True)
    with study_lock(root):
        registry = _sealed_registry(root)
        modeling = registry.get("modeling") or {}
        pending = _pending(registry)
        recovered = {}
        if not modeling:
            for mid, item in pending:
                recovered[mid] = _finish_attempt(root, registry, mid, item)
        return {
            "recovered": recovered,
            "blocked_attempts": [mid for mid, _ in pending if mid not in recovered],
            "modeling_state": modeling.get("state"),
            "modeling_run_id": modeling.get("run_id"),
            "counters": registry["counters"],
            "evaluation_state": registry["evaluation_state"],
        }


def prepare_development(root, *, target=30, max_seconds=7200, retry_failed=False):
    """Prepare new development inputs only after all pending attempts have been reconciled."""
    if type(target) is not int or not 0 < target <= LIMITS["development_matches"]:
        raise ValueError("Preparation target exceeds the development quota")
    if type(max_seconds) is not int or max_seconds <= 0:
        raise ValueError("A positive preparation time limit is required")
    root = Path(root).resolve(strict=True)
    with study_lock(root):
        registry = _sealed_registry(root)
        if registry.get("modeling"):
            raise ValueError("Development preparations are closed after modeling has started")
        pending = _pending(registry)
        if pending:
            raise ValueError("Run recover before preparing further development attempts")
        items = sorted(
            ((m, i) for m, i in registry["matches"].items() if i["partition"] == "development"),
            key=lambda pair: pair[1]["ordinal"],
        )
        counts = Counter(item["status"] for _, item in items)
        deadline = time.monotonic() + max_seconds
        for mid, item in items:
            if counts["prepared"] >= target or time.monotonic() >= deadline:
                break
            previous = item["status"]
            if previous != "downloaded" and not (retry_failed and previous == "parse_failed"):
                continue
            preflight(COMPATIBILITY)
            if time.monotonic() >= deadline:
                break
            attempt = root / "prepared" / mid / uuid.uuid4().hex
            if attempt != attempt.resolve():
                raise ValueError("Preparation directory must not use symlinks")
            attempt.mkdir(parents=True)
            # Publish the same lock that the frozen worker acquires before it reads the registry.
            with study_lock(attempt / "worker-lock"):
                item.update(status="processing", processing_attempt=str(attempt))
                save_registry(root, registry)
            try:
                _run_worker(root, int(mid), attempt, deadline=deadline)
            except (OSError, ValueError):
                # A worker can exit after publishing a complete manifest. Use its durable evidence.
                pass
            status = _finish_attempt(root, registry, mid, item)
            counts[previous] -= 1
            counts[status] += 1
            if status == "parse_failed":
                break
        return {"counts": dict(+counts), "counters": registry["counters"]}
