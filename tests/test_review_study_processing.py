"""Preparation isolation, real lineage and quota gates without replay/network I/O."""

import io
import subprocess
import sys
import time

import pytest

from dota_items.contracts.review_study import TASK_NAMES, partition_for
from dota_items.data import review_study_registry as registry_io
from dota_items.data.review_study_artifacts import (
    BoundedSink,
    reference,
    require_pilot,
    source_closure,
    verified_reference,
    write_json_bounded,
)
from dota_items.data.review_study_registry import initialize, load, read_registry, save_registry
from dota_items.workflow import review_study_collection as collection
from dota_items.workflow import review_study_processing as processing


@pytest.fixture(autouse=True)
def authorization(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_io, "AUTHORIZATION_ANCHOR", tmp_path / "authorization.json")


def registered(tmp_path, partition="development", count=1):
    root = tmp_path / "study"
    registry = initialize(root)
    mid = 100
    while len(registry["matches"]) < count:
        mid += 1
        if partition_for(mid) == partition:
            registry["matches"][str(mid)] = {
                "partition": partition,
                "status": "downloaded",
                "ordinal": len(registry["matches"]),
            }
    save_registry(root, registry)
    return root


def worker(root, mid, attempt, **kwargs):
    registry = read_registry(root)
    capture = write_json_bounded(root, attempt / "capture.json", {"training_allowed": False})
    projection = {
        "schema": "review-study-cases/1",
        "match_id": mid,
        "patch": "7.42a",
        "build": 6999,
        "protocol_sha256": registry["protocol_sha256"],
        "source_sha256": capture["sha256"],
        "coverage": {"roster": 10},
        "cases": [{"labels": {name: 0 for name in TASK_NAMES}, "missing_reasons": {}}],
    }
    prepared = write_json_bounded(root, attempt / "projection.json", projection)
    frames = attempt / "frames.jsonl.gz"
    frames.write_bytes(b"synthetic frames")
    write_json_bounded(
        root,
        attempt / "manifest.json",
        {
            "match_id": mid,
            "protocol_sha256": registry["protocol_sha256"],
            "capture": capture,
            "prepared": prepared,
            "frames": reference(frames),
            "coverage": {"roster": 10},
        },
    )


def test_evaluation_payload_stays_sealed(tmp_path, monkeypatch):
    root = registered(tmp_path, "evaluation")
    monkeypatch.setattr(processing, "_run_worker", lambda *args: pytest.fail("opened holdout"))
    with pytest.raises(ValueError, match="consumed"):
        processing.prepare(root, partition="evaluation")
    assert read_registry(root)["evaluation_state"] == "sealed"


def test_prepared_references_are_bound_and_resumption_does_not_repeat(tmp_path, monkeypatch):
    root = registered(tmp_path, count=2)
    monkeypatch.setattr(processing, "_run_worker", worker)
    assert processing.prepare(root)["counts"] == {"prepared": 2}
    for item in read_registry(root)["matches"].values():
        projection = load(verified_reference(item["prepared"], root))
        assert projection["source_sha256"] == item["capture"]["sha256"]
        assert load(verified_reference(item["capture"], root))["training_allowed"] is False
    monkeypatch.setattr(processing, "_run_worker", lambda *args: pytest.fail("reran completed"))
    assert processing.prepare(root)["counts"] == {"prepared": 2}


def test_first_failure_is_retained_and_requires_explicit_dev_retry(tmp_path, monkeypatch):
    root = registered(tmp_path, count=2)

    def broken(*args, **kwargs):
        raise ValueError("incomplete capture")

    monkeypatch.setattr(processing, "_run_worker", broken)
    assert processing.prepare(root)["counts"] == {"parse_failed": 1, "downloaded": 1}
    monkeypatch.setattr(processing, "_run_worker", worker)
    assert processing.prepare(root)["counts"] == {"parse_failed": 1, "prepared": 1}
    assert processing.prepare(root, retry_failed=True)["counts"] == {"prepared": 2}
    assert len(list((root / "prepared").glob("*/*"))) == 3


def test_development_cannot_change_after_final_start(tmp_path, monkeypatch):
    root = registered(tmp_path)
    registry_io.begin_evaluation(root, freeze_sha256="a" * 64)
    with pytest.raises(ValueError, match="frozen"):
        processing.prepare(root)
    registry = read_registry(root)
    registry.update(evaluation_token={"path": "not_opened"}, evaluation_scoring_state="not_started")
    save_registry(root, registry)
    with pytest.raises(ValueError, match="cannot be revised"):
        processing.prepare(root, partition="evaluation", retry_failed=True)


def test_pilot_uses_thirty_bound_dev_matches_only(tmp_path, monkeypatch):
    root = registered(tmp_path, count=30)
    with pytest.raises(ValueError, match="thirty"):
        processing.check_pilot(root)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root)
    receipt = processing.check_pilot(root)
    assert receipt["accepted"] and receipt["matches"] == 30
    assert receipt["tasks"]["income_creep_30"]["known"] == 30
    registry = read_registry(root)
    assert require_pilot(root, registry) == receipt
    assert registry["evaluation_state"] == "sealed"
    first = next(iter(registry["matches"].values()))
    first["prepared"]["sha256"] = "f" * 64
    with pytest.raises(ValueError, match="binding"):
        require_pilot(root, registry)


def test_pilot_does_not_accept_all_missing_labels(tmp_path, monkeypatch):
    root = registered(tmp_path, count=30)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root)
    registry = read_registry(root)
    for item in registry["matches"].values():
        path = verified_reference(item["prepared"], root)
        projection = load(path)
        projection["cases"][0]["labels"] = {name: None for name in TASK_NAMES}
        item["prepared"] = write_json_bounded(root, path, projection, immutable=False)
        manifest_path = verified_reference(item["parsed"], root)
        manifest = load(manifest_path)
        manifest["prepared"] = item["prepared"]
        item["parsed"] = write_json_bounded(root, manifest_path, manifest, immutable=False)
    save_registry(root, registry)
    assert processing.check_pilot(root)["accepted"] is False
    with pytest.raises(ValueError, match="accepted"):
        require_pilot(root, read_registry(root))


def test_full_discovery_and_evaluation_download_require_pilot(tmp_path, monkeypatch):
    root = registered(tmp_path)
    monkeypatch.setattr(collection, "_clients", lambda *args: pytest.fail("network opened"))
    with pytest.raises(ValueError, match="reference"):
        collection.discover(root, pilot=False)
    with pytest.raises(ValueError, match="reference"):
        collection.download(root, target=140)
    with pytest.raises(ValueError, match="reference"):
        collection.download(root, partition="evaluation", target=60)


def test_identity_join_does_not_admit_unverified_capabilities():
    slots = [*range(5), *range(128, 133)]
    heroes = [{"hero_id": n + 1, "npc_name": f"npc_dota_hero_{n}"} for n in range(10)]
    metadata = {
        "players": [{"hero_id": n + 1, "player_slot": slot} for n, slot in enumerate(slots)]
    }
    capture = {
        "roster": [
            {"hero": heroes[n]["npc_name"], "player_slot": slot, "team": 2 if slot < 5 else 3}
            for n, slot in enumerate(slots)
        ]
    }
    identity = {
        "heroes": heroes,
        "patch_verified": False,
        "schema": "draft-hero-capability-registry/1",
        "target_patch": "7.42a",
    }
    assert processing.validate_roster(capture, metadata, identity)["mechanics_admitted"] is False
    capture["roster"][0]["hero"] = "npc_dota_hero_unknown"
    with pytest.raises(ValueError, match="disagrees"):
        processing.validate_roster(capture, metadata, identity)


def test_reference_rejects_changed_bytes_symlinks_and_external_paths(tmp_path):
    source = tmp_path / "file.json"
    source.write_text("{}")
    ref = reference(source)
    assert verified_reference(ref, tmp_path) == source
    link = tmp_path / "alias.json"
    link.symlink_to(source)
    with pytest.raises(ValueError, match="symlink"):
        verified_reference({**ref, "path": str(link)}, tmp_path)
    with pytest.raises(ValueError, match="escapes"):
        verified_reference(ref, tmp_path / "other")
    source.write_text("[]")
    with pytest.raises(ValueError, match="SHA-256"):
        verified_reference(ref, tmp_path)


def test_bounded_sink_keeps_partial_bytes_but_refuses_overrun():
    output = io.BytesIO()
    sink = BoundedSink(output, 4)
    assert sink.write(b"123") == 3
    with pytest.raises(ValueError, match="storage"):
        sink.write(b"45")
    assert output.getvalue() == b"123"
    sink.write(b"4")
    assert sink.tell() == 4


def test_source_closure_includes_indirect_relative_imports():
    closure = source_closure(("dota_items.sources.review_study_capture",))
    assert "src/dota_items/sources/review_study_capture.py" in closure
    assert "src/dota_items/sources/gem_camp_evidence.py" in closure
    assert "src/dota_items/sources/gem_capture.py" in closure
    assert "src/dota_items/storage.py" in closure
    assert all(len(value) == 64 for value in closure.values())


def test_worker_deadline_stops_only_owned_process_and_retains_partial_log(tmp_path, monkeypatch):
    root = registered(tmp_path)
    attempt = root / "timeout-attempt"
    attempt.mkdir()
    original, processes = subprocess.Popen, []

    def stalled(_command, **kwargs):
        command = [
            sys.executable,
            "-u",
            "-c",
            "import time; print('partial capture'); time.sleep(30)",
        ]
        process = original(command, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(processing.subprocess, "Popen", stalled)
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="deadline"):
        processing._run_worker(root, 1, attempt, deadline=start + 0.5)
    assert time.monotonic() - start < 5
    assert processes[0].poll() is not None
    assert b"partial capture" in (attempt / "worker.log").read_bytes()


def test_keyboard_interrupt_records_failed_attempt_before_propagating(tmp_path, monkeypatch):
    root = registered(tmp_path)

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(processing, "_run_worker", interrupted)
    with pytest.raises(KeyboardInterrupt):
        processing.prepare(root)
    item = next(iter(read_registry(root)["matches"].values()))
    assert item["status"] == "parse_failed"
    assert item["preparation_error"] == "KeyboardInterrupt"


def test_recovery_never_takes_an_active_workers_attempt(tmp_path):
    root = registered(tmp_path)
    registry = read_registry(root)
    item = next(iter(registry["matches"].values()))
    attempt = root / "active-attempt"
    item.update(status="processing", processing_attempt=str(attempt))
    save_registry(root, registry)
    with registry_io.study_lock(attempt / "worker-lock"):
        with pytest.raises(ValueError, match="already being modified"):
            processing.recover_development(root)
        assert next(iter(read_registry(root)["matches"].values()))["status"] == "processing"
    assert len(processing.recover_development(root)["recovered"]) == 1
    assert next(iter(read_registry(root)["matches"].values()))["status"] == "parse_failed"


def test_exclusion_requires_failed_never_admitted_input_and_bound_evidence(tmp_path):
    root = registered(tmp_path)
    registry = read_registry(root)
    mid, item = next(iter(registry["matches"].items()))
    item.update(status="parse_failed", demo={"sha256": "a" * 64})
    save_registry(root, registry)
    evidence = root / "clock-audit.json"
    write_json_bounded(
        root,
        evidence,
        {"match_id": int(mid), "reason": "clock_inconsistent", "demo_sha256": "b" * 64},
    )
    with pytest.raises(ValueError, match="differs"):
        processing.exclude_development(
            root, match_id=int(mid), reason="clock_inconsistent", evidence=evidence
        )
    write_json_bounded(
        root,
        evidence,
        {"match_id": int(mid), "reason": "clock_inconsistent", "demo_sha256": "a" * 64},
        immutable=False,
    )
    result = processing.exclude_development(
        root, match_id=int(mid), reason="clock_inconsistent", evidence=evidence
    )
    assert result["status"] == "excluded"
    recorded = read_registry(root)
    assert recorded["matches"][mid]["demo"] == {"sha256": "a" * 64}
    assert recorded["counters"] == registry["counters"]
    assert recorded["evaluation_state"] == "sealed"
