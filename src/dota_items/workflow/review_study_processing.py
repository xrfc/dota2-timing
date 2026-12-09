"""Research capture/admission with retained originals and sealed evaluation data."""

import gzip
import hashlib
import json
import os
import selectors
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

from dota_items.contracts.replay_collection import PatchWindow, validate_match_metadata
from dota_items.contracts.review_study import LIMITS, PATCH, TASK_NAMES
from dota_items.data.review_study_artifacts import (
    ACCOUNTING_RESERVE,
    REPOSITORY,
    BoundedSink,
    reference,
    source_closure,
    verified_reference,
    write_json_bounded,
)
from dota_items.data.review_study_projection import project_capture, validate_hero_roster
from dota_items.data.review_study_registry import (
    digest,
    load,
    read_registry,
    record_event,
    save_registry,
    storage_bytes,
    study_lock,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import file_hash

COMPATIBILITY = REPOSITORY / "data/replay-pilot-2026-10-22/compat-v1"
HERO_REGISTRY = REPOSITORY / "knowledge/hero-capabilities/versions/7.42a/hero-registry.json"
PRODUCERS = (
    "dota_items.workflow.review_study_processing",
    "dota_items.sources.review_study_capture",
    "dota_items.sources.gem_replay",
)
CAPTURE_PRODUCERS = ("dota_items.sources.review_study_capture", "dota_items.sources.gem_replay")


def validate_roster(capture, metadata, hero_registry):
    """Use the current-source hero table for identity only, never mechanics admission."""
    return validate_hero_roster(capture.get("roster"), metadata.get("players"), hero_registry)


def _metadata(root, registry, mid):
    item = registry["matches"][str(mid)]
    metadata = load(verified_reference(item["metadata"], root))
    snapshot = verified_reference(registry["snapshot"], root)
    window = PatchWindow.from_dict(registry["patch_window"])
    actual = PatchWindow.from_snapshot(
        read_source_bytes(snapshot),
        patch=PATCH,
        retrieved_at=window.retrieved_at,
        boundary_buffer_seconds=window.boundary_buffer_seconds,
    )
    if actual != window or validate_match_metadata(
        metadata,
        item["discovery"],
        window,
        bounds=registry["bounds"],
        min_duration=900,
        min_rank=70,
    ):
        raise ValueError("Research metadata no longer meets the registered population")
    if metadata["match_id"] != mid:
        raise ValueError("Research metadata match identity mismatch")
    return metadata


def _frames(path):
    with gzip.open(path, "rb") as stream:
        while line := stream.readline(16 * 1024**2 + 1):
            if len(line) > 16 * 1024**2:
                raise ValueError("Research frame exceeds bounded record size")
            yield parse_source_json(line)


def _save_sources(root, attempt, sources):
    # Preserve the actual producing sources instead of later claiming old hashes
    # describe a newly edited implementation.
    saved = {}
    for name, expected in sources.items():
        contents = read_source_bytes(REPOSITORY / name)
        if file_hash(REPOSITORY / name) != expected:
            raise ValueError("Research producer changed before capture")
        target = attempt / "producer" / name
        available = LIMITS["derived_bytes"] - storage_bytes(root)["derived_bytes"]
        if len(contents) + ACCOUNTING_RESERVE > available:
            raise ValueError("Research source snapshot exceeds storage budget")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(contents)
        saved[name] = reference(target)
    return saved


def _reusable_capture(root, item):
    origin = load(verified_reference(item["reuse_capture"], root))
    expected = source_closure(CAPTURE_PRODUCERS)
    if any(origin["producer"].get(name) != sha for name, sha in expected.items()):
        raise ValueError("Capture producer changed; existing raw frames cannot be reinterpreted")
    for key in ("demo", "metadata", "capture"):
        if origin[key] != item[key]:
            raise ValueError("Reprojection input differs from its original capture")
    for key in ("demo", "metadata", "capture", "frames", "compat_manifest"):
        verified_reference(origin[key], root if key != "compat_manifest" else None)
    if origin["compat_manifest"]["sha256"] != origin["compat_manifest_sha256"]:
        raise ValueError("Reprojection compatibility manifest changed")
    return origin


def _recapture_source(root, registry, mid, item):
    origin_reference = item.get("recapture_origin")
    if origin_reference is None:
        return None
    origin = load(verified_reference(origin_reference, root))
    if (
        item["partition"] != "development"
        or origin.get("schema") != "review-study-preparation/1"
        or origin.get("match_id") != mid
        or origin.get("partition") != "development"
        or origin.get("protocol_sha256") != registry["protocol_sha256"]
        or any(origin.get(key) != item.get(key) for key in ("demo", "metadata"))
    ):
        raise ValueError("Recapture source differs from its original development input")
    return origin_reference


def capture_worker(root, mid, attempt):
    """Called in the registered compatibility process, under its parent's study lock."""
    from dota_items.sources.gem_replay import MAX_DEMO_BYTES, prepared_demo
    from dota_items.sources.review_study_capture import capture_review_study

    root, attempt = Path(root).resolve(), Path(attempt).resolve()
    registry = read_registry(root)
    item = registry["matches"][str(mid)]
    if item.get("processing_attempt") != str(attempt) or item["status"] != "processing":
        raise ValueError("Worker lacks an active registered processing attempt")
    if item["partition"] == "evaluation" and (
        registry["evaluation_state"] != "started"
        or not registry.get("evaluation_token")
        or registry.get("evaluation_scoring_state") != "not_started"
    ):
        raise ValueError("Independent evaluation payload is sealed")
    metadata = _metadata(root, registry, mid)
    demo = verified_reference(item["demo"], root)
    recapture_origin = _recapture_source(root, registry, mid, item)
    sources = source_closure(PRODUCERS)
    saved_sources = _save_sources(root, attempt, sources)
    compatibility_reference = reference(COMPATIBILITY / "manifest.json")
    identity_bytes = read_source_bytes(HERO_REGISTRY)
    identities = parse_source_json(identity_bytes)
    identity_reference = {
        "path": str(HERO_REGISTRY),
        "sha256": hashlib.sha256(identity_bytes).hexdigest(),
    }
    capture_origin = item.get("reuse_capture")
    if capture_origin:
        if item["partition"] != "development":
            raise ValueError("Independent evaluation cannot reuse revised prepared inputs")
        origin = _reusable_capture(root, item)
        captured = origin["capture"]
        capture = parse_source_json(
            read_source_bytes(Path(captured["path"]), max_bytes=256 * 1024**2)
        )
        frame_path = Path(origin["frames"]["path"])
    else:
        available = (
            LIMITS["derived_bytes"]
            - storage_bytes(root)["derived_bytes"]
            - ACCOUNTING_RESERVE
            - MAX_DEMO_BYTES
        )
        if available <= 0:
            raise ValueError("Research derived budget cannot reserve unpacked replay space")
        frame_path = attempt / "frames.jsonl.gz"
        with prepared_demo(demo, attempt / "scratch") as raw:
            with frame_path.open("xb") as output:
                sink = BoundedSink(output, available)
                with gzip.GzipFile(fileobj=sink, mode="wb", mtime=0, compresslevel=3) as frames:

                    def emit(row):
                        frames.write(
                            json.dumps(
                                row, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                            ).encode()
                            + b"\n"
                        )

                    capture = capture_review_study(raw, emit_frame=emit)
                output.flush()
                os.fsync(output.fileno())
        captured = write_json_bounded(root, attempt / "capture.json", capture)
    roster = validate_roster(capture, metadata, identities)
    if capture["compat_manifest_sha256"] != compatibility_reference["sha256"]:
        raise ValueError("Capture compatibility identity changed during preparation")
    if capture["match_id"] != mid:
        raise ValueError("Observed parser match differs from requested match")
    projection = project_capture(
        capture,
        patch=PATCH,
        build=capture["game_build"],
        source_sha256=captured["sha256"],
        duration=metadata["duration"],
        frames=_frames(frame_path),
    )
    projection["protocol_sha256"] = registry["protocol_sha256"]
    prepared = write_json_bounded(root, attempt / "projection.json", projection)
    # Recheck every externally mutable source after the complete operation.
    for ref in (
        item["metadata"],
        item["demo"],
        registry["snapshot"],
        identity_reference,
        compatibility_reference,
    ):
        verified_reference(ref)
    if source_closure(PRODUCERS) != sources:
        raise ValueError("Research producer changed during capture/projection")
    if recapture_origin is not None:
        verified_reference(recapture_origin, root)
    manifest = {
        "schema": "review-study-preparation/1",
        "match_id": mid,
        "patch": PATCH,
        "build": capture["game_build"],
        "partition": item["partition"],
        "protocol_sha256": registry["protocol_sha256"],
        "metadata": item["metadata"],
        "demo": item["demo"],
        "patch_snapshot": registry["snapshot"],
        "hero_identity_source": identity_reference,
        "identity_check": roster,
        "producer": sources,
        "capture_producer": source_closure(CAPTURE_PRODUCERS),
        "capture_origin": capture_origin,
        "recapture_origin": recapture_origin,
        "source_snapshots": saved_sources,
        "compat_manifest_sha256": capture["compat_manifest_sha256"],
        "compat_manifest": compatibility_reference,
        "capture": captured,
        "frames": reference(frame_path),
        "prepared": prepared,
        "coverage": projection["coverage"],
        "admission": "registered_742a_research_only",
        "raw_capture_training_allowed": False,
    }
    write_json_bounded(root, attempt / "manifest.json", manifest)
    return {"match_id": mid, "coverage": projection["coverage"]}


def _run_worker(root, mid, attempt, *, deadline):
    env = dict(
        os.environ, PYTHONPATH=f"{COMPATIBILITY}:{REPOSITORY / 'src'}", PYTHONDONTWRITEBYTECODE="1"
    )
    command = [
        sys.executable,
        "-m",
        "dota_items.workflow.review_study_processing",
        str(root),
        str(mid),
        str(attempt),
    ]
    with (attempt / "worker.log").open("xb") as log:
        available = LIMITS["derived_bytes"] - storage_bytes(root)["derived_bytes"]
        budget = min(1024**2, available - ACCOUNTING_RESERVE)
        with subprocess.Popen(
            command, cwd=REPOSITORY, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        ) as process:
            total = 0
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("Research preparation deadline reached")
                        if not selector.select(min(1.0, remaining)):
                            continue
                        chunk = process.stdout.read1(16 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > budget:
                            raise ValueError("Research worker log exceeds reserved storage")
                        log.write(chunk)
                        log.flush()
                if process.wait() != 0:
                    raise ValueError("Research worker failed; inspect its retained local log")
            except BaseException:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()  # Only this supervisor's own child, after bounded shutdown.
                    process.wait()
                raise


def prepare(
    root,
    *,
    partition="development",
    target=30,
    max_seconds=7200,
    retry_failed=False,
    _recapture_ids=None,
):
    root = Path(root).resolve()
    if partition not in ("development", "evaluation"):
        raise ValueError("Unknown study partition")
    if type(target) is not int or not 0 < target <= LIMITS[f"{partition}_matches"]:
        raise ValueError("Preparation target exceeds its partition quota")
    with study_lock(root):
        registry = read_registry(root)
        if partition == "evaluation" and (
            registry["evaluation_state"] != "started"
            or not registry.get("evaluation_token")
            or registry.get("evaluation_scoring_state") != "not_started"
        ):
            raise ValueError("Independent evaluation must be consumed before opening its payload")
        if partition == "development" and registry["evaluation_state"] != "sealed":
            raise ValueError(
                "Development preparation is frozen after independent evaluation begins"
            )
        if retry_failed and partition != "development":
            raise ValueError("Independent evaluation cannot be revised after opening")
        selected = None if _recapture_ids is None else set(_recapture_ids)
        if selected is not None and (
            partition != "development"
            or registry.get("modeling")
            or any(
                mid not in registry["matches"]
                or registry["matches"][mid]["partition"] != "development"
                or not registry["matches"][mid].get("recapture_pending")
                for mid in selected
            )
        ):
            raise ValueError("Recapture cohort must contain registered pending development inputs")
        deadline = time.monotonic() + max_seconds
        for mid, item in sorted(registry["matches"].items(), key=lambda pair: pair[1]["ordinal"]):
            count = sum(
                value["partition"] == partition
                and value["status"] == "prepared"
                and (selected is None or key in selected)
                for key, value in registry["matches"].items()
            )
            if count >= target or time.monotonic() >= deadline:
                break
            statuses = {"downloaded", "parse_failed"} if retry_failed else {"downloaded"}
            if (
                item["partition"] != partition
                or item["status"] not in statuses
                or (selected is not None and mid not in selected)
            ):
                continue
            attempt = root / "prepared" / mid / uuid.uuid4().hex
            attempt.mkdir(parents=True)
            item.update(status="processing", processing_attempt=str(attempt))
            save_registry(root, registry)
            try:
                _run_worker(root, int(mid), attempt, deadline=deadline)
                manifest_reference = reference(attempt / "manifest.json")
                manifest = load(attempt / "manifest.json")
                if (
                    manifest["match_id"] != int(mid)
                    or manifest["protocol_sha256"] != registry["protocol_sha256"]
                ):
                    raise ValueError("Research worker receipt identity mismatch")
                for key in ("capture", "prepared", "frames"):
                    verified_reference(manifest[key], root)
                item.update(
                    status="prepared",
                    parsed=manifest_reference,
                    capture=manifest["capture"],
                    prepared=manifest["prepared"],
                )
                item.pop("recapture_pending", None)
                save_registry(root, registry)
                record_event(
                    root,
                    "preparation_completed",
                    match_id=int(mid),
                    partition=partition,
                    receipt_sha256=manifest_reference["sha256"],
                )
                print(
                    json.dumps(
                        {
                            "match_id": int(mid),
                            "status": "prepared",
                            "coverage": manifest["coverage"],
                        }
                    ),
                    flush=True,
                )
            except BaseException as error:
                item.update(status="parse_failed", preparation_error=type(error).__name__)
                save_registry(root, registry)
                record_event(
                    root,
                    "preparation_failed",
                    match_id=int(mid),
                    partition=partition,
                    error_type=type(error).__name__,
                )
                print(json.dumps({"match_id": int(mid), "status": "parse_failed"}), flush=True)
                if not isinstance(error, (OSError, ValueError)):
                    raise
                break  # Diagnose the first failure before producing more failed artifacts.
        return {
            "counts": dict(
                Counter(
                    item["status"]
                    for item in registry["matches"].values()
                    if item["partition"] == partition
                )
            ),
            "storage": storage_bytes(root),
        }


def reproject_development(root, *, target=140, max_seconds=7200):
    """Explicit new projections of hash-verified, unchanged captures; preserve old receipts."""
    root = Path(root).resolve()
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Development cannot be revised after independent evaluation begins")
        expected = source_closure(PRODUCERS)
        for mid, item in registry["matches"].items():
            if item["partition"] != "development" or item["status"] != "prepared":
                continue
            origin = load(verified_reference(item["parsed"], root))
            if origin["producer"] == expected:
                continue
            candidate = {**item, "reuse_capture": item["parsed"]}
            _reusable_capture(root, candidate)
            item.update(status="downloaded", reuse_capture=item["parsed"])
            record_event(
                root,
                "development_reprojection_planned",
                match_id=int(mid),
                capture_origin_sha256=item["parsed"]["sha256"],
            )
        save_registry(root, registry)
    return prepare(root, target=target, max_seconds=max_seconds)


def recapture_development(root, *, target=30, max_seconds=7200):
    """Reparse original development bytes after a capture fix; retain old evidence.

    This is unavailable after training or evaluation starts. Unlike reprojection,
    it never reuses old frames, and it invalidates the old pilot acceptance.
    Previously excluded inputs retain their disposition and are not re-admitted.
    """
    if type(target) is not int or not 0 < target <= LIMITS["development_matches"]:
        raise ValueError("Recapture target exceeds the development quota")
    if type(max_seconds) is not int or max_seconds <= 0:
        raise ValueError("Recapture requires a positive time budget")
    root = Path(root).resolve()
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed" or registry.get("modeling"):
            raise ValueError("Recapture requires the pre-training development stage")
        expected = source_closure(CAPTURE_PRODUCERS)
        revisions = []
        for mid, item in registry["matches"].items():
            if item["partition"] != "development" or item["status"] != "prepared":
                continue
            origin = load(verified_reference(item["parsed"], root))
            if origin.get("capture_producer") == expected:
                continue
            if (
                origin.get("schema") != "review-study-preparation/1"
                or origin.get("match_id") != int(mid)
                or origin.get("partition") != "development"
                or origin.get("protocol_sha256") != registry["protocol_sha256"]
                or not origin.get("capture_producer")
            ):
                raise ValueError("Recapture origin identity or producer is incomplete")
            for key in ("demo", "metadata", "capture", "prepared"):
                if origin.get(key) != item.get(key):
                    raise ValueError("Recapture origin differs from registered inputs")
                verified_reference(origin[key], root)
            verified_reference(origin["frames"], root)
            sources, snapshots = origin["producer"], origin["source_snapshots"]
            if set(sources) != set(snapshots) or any(
                sources.get(name) != sha for name, sha in origin["capture_producer"].items()
            ):
                raise ValueError("Recapture origin producer snapshot closure is incomplete")
            for name, saved in snapshots.items():
                verified_reference(saved, root)
                if saved["sha256"] != sources[name]:
                    raise ValueError("Recapture origin source snapshot differs from producer")
            revisions.append((mid, item, item["parsed"]))
        # Verify the complete batch before changing any match's disposition.
        for _, item, origin_reference in revisions:
            item.setdefault("capture_revision_history", []).append(origin_reference)
            item.update(
                status="downloaded", recapture_origin=origin_reference, recapture_pending=True
            )
            item.pop("reuse_capture", None)
        if revisions:
            if registry.get("pilot"):
                registry.setdefault("pilot_history", []).append(registry.pop("pilot"))
            save_registry(root, registry)
            for mid, _, origin_reference in revisions:
                record_event(
                    root,
                    "development_recapture_planned",
                    match_id=int(mid),
                    prior_preparation=origin_reference,
                    replacement_capture_producer=expected,
                )
        cohort = [
            mid
            for mid, item in registry["matches"].items()
            if item["partition"] == "development" and item.get("recapture_pending")
        ]
        if not cohort:
            return {
                "counts": dict(
                    Counter(
                        item["status"]
                        for item in registry["matches"].values()
                        if item["partition"] == "development"
                    )
                ),
                "storage": storage_bytes(root),
            }
    return prepare(
        root,
        target=min(target, len(cohort)),
        max_seconds=max_seconds,
        _recapture_ids=cohort,
    )


def recover_development(root):
    """Recover orphaned attempts only after proving their own worker lock is free."""
    root = Path(root).resolve()
    recovered = []
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Recovery cannot revise an opened independent evaluation")
        for mid, item in registry["matches"].items():
            if item["partition"] != "development" or item["status"] != "processing":
                continue
            attempt = Path(item["processing_attempt"])
            if (
                not attempt.resolve().is_relative_to(root)
                or not (attempt / "worker-lock" / ".study.lock").is_file()
            ):
                raise ValueError("Interrupted legacy worker requires explicit stop evidence")
            with study_lock(attempt / "worker-lock"):
                manifest_path = attempt / "manifest.json"
                if manifest_path.is_file():
                    manifest = load(manifest_path)
                    if (
                        manifest["match_id"] != int(mid)
                        or manifest["protocol_sha256"] != registry["protocol_sha256"]
                    ):
                        raise ValueError("Interrupted worker manifest identity mismatch")
                    for key in ("capture", "frames", "prepared"):
                        verified_reference(manifest[key], root)
                    item.update(
                        status="prepared",
                        parsed=reference(manifest_path),
                        capture=manifest["capture"],
                        prepared=manifest["prepared"],
                    )
                    item.pop("recapture_pending", None)
                else:
                    item.update(status="parse_failed", preparation_error="InterruptedWorker")
                save_registry(root, registry)
                record_event(
                    root, "development_worker_recovered", match_id=int(mid), status=item["status"]
                )
                recovered.append(int(mid))
    return {"recovered": recovered}


def exclude_development(root, *, match_id, reason, evidence):
    """Record an evidenced input-integrity failure; never exclude based on a target."""
    if reason not in ("clock_inconsistent", "identity_unverified", "incomplete_parse"):
        raise ValueError("Unregistered input-integrity exclusion")
    root = Path(root).resolve()
    with study_lock(root):
        registry = read_registry(root)
        item = registry["matches"][str(match_id)]
        if (
            registry["evaluation_state"] != "sealed"
            or item["partition"] != "development"
            or item["status"] != "parse_failed"
            or "prepared" in item
        ):
            raise ValueError("Only failed, never-admitted development inputs may be excluded")
        ref = reference(evidence)
        verified_reference(ref, root)
        audit = load(evidence)
        if (
            audit.get("match_id") != match_id
            or audit.get("reason") != reason
            or audit.get("demo_sha256") != item["demo"]["sha256"]
        ):
            raise ValueError("Exclusion audit differs from the registered failed input")
        item.update(
            status="excluded",
            exclusion={
                "reason": reason,
                "evidence": ref,
                "meaning": "not_admitted_by_current_extractor_not_proven_bad_replay",
            },
        )
        save_registry(root, registry)
        record_event(
            root,
            "development_input_excluded",
            match_id=match_id,
            reason=reason,
            evidence_sha256=ref["sha256"],
        )
        return {"match_id": match_id, "status": "excluded", "reason": reason}


def check_pilot(root):
    """Freeze the first thirty development preparation references, without fitting."""
    root = Path(root).resolve()
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Pilot acceptance precedes independent evaluation")
        candidates = [
            (mid, item)
            for mid, item in sorted(
                registry["matches"].items(), key=lambda pair: pair[1]["ordinal"]
            )
            if item["partition"] == "development" and item["status"] == "prepared"
        ][:30]
        if len(candidates) != LIMITS["pilot_matches"]:
            raise ValueError("Pilot requires thirty prepared development matches")
        tasks = {name: Counter() for name in TASK_NAMES}
        builds, prepared, missing = Counter(), {}, Counter()
        opportunities = 0
        for mid, item in candidates:
            manifest = load(verified_reference(item["parsed"], root))
            if manifest["prepared"] != item["prepared"] or manifest["capture"] != item["capture"]:
                raise ValueError("Pilot preparation lineage changed")
            projection = load(verified_reference(item["prepared"], root))
            if (
                projection["match_id"] != int(mid)
                or projection["patch"] != PATCH
                or projection["protocol_sha256"] != registry["protocol_sha256"]
                or projection["coverage"]["roster"] != 10
            ):
                raise ValueError("Pilot projection identity or roster is incomplete")
            builds[str(projection["build"])] += 1
            prepared[mid] = item["prepared"]
            opportunities += len(projection["cases"])
            for case in projection["cases"]:
                for name in TASK_NAMES:
                    tasks[name]["known" if case["labels"][name] is not None else "unknown"] += 1
                for name, reasons in case["missing_reasons"].items():
                    for reason in reasons if isinstance(reasons, list) else [reasons]:
                        missing[f"{name}:{reason}"] += 1
        # This is an engineering capability check, not a power or quality gate.
        accepted = opportunities > 0 and all(tasks[name]["known"] > 0 for name in TASK_NAMES)
        totals = storage_bytes(root)
        receipt = {
            "schema": "review-study-pilot/1",
            "protocol_sha256": registry["protocol_sha256"],
            "prepared": prepared,
            "matches": 30,
            "builds": dict(builds),
            "opportunities": opportunities,
            "tasks": {k: dict(v) for k, v in tasks.items()},
            "missing_reasons": dict(missing),
            "storage": totals,
            "projected_200_bytes": {k: round(v * 200 / 30) for k, v in totals.items()},
            "accepted": accepted,
            "scope": "field_label_storage_check_only_no_effect_claim",
        }
        path = root / "pilot" / (digest(receipt) + ".json")
        registry["pilot"] = write_json_bounded(root, path, receipt)
        save_registry(root, registry)
        return receipt


if __name__ == "__main__":
    with study_lock(Path(sys.argv[3]) / "worker-lock"):
        print(json.dumps(capture_worker(Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]))))
