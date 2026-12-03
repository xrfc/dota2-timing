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
    # Exercise real lock behavior without touching the user's active network lock.
    monkeypatch.setattr(
        "dota_items.workflow.replay_collection.RUNTIME", tmp_path / "network-runtime"
    )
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


def historical_captures(root):
    registry = read_registry(root)
    snapshot = write_json_bounded(root, root / "old-source.json", {"producer": "old"})
    sources = {"src/old_capture.py": snapshot["sha256"]}
    for mid, item in registry["matches"].items():
        if item["status"] != "prepared":
            continue
        item["demo"] = write_json_bounded(root, root / f"demo-{mid}.json", {"demo": mid})
        item["metadata"] = write_json_bounded(root, root / f"meta-{mid}.json", {"id": mid})
        origin = load(verified_reference(item["parsed"], root))
        origin.update(
            schema="review-study-preparation/1",
            partition="development",
            capture_producer=sources,
            producer=sources,
            source_snapshots={"src/old_capture.py": snapshot},
            demo=item["demo"],
            metadata=item["metadata"],
        )
        item["parsed"] = write_json_bounded(root, root / f"old-manifest-{mid}.json", origin)
        item["reuse_capture"] = item["parsed"]
    registry["pilot"] = write_json_bounded(root, root / "old-pilot.json", {"old": True})
    registry["counters"]["download_attempts"] = 7
    save_registry(root, registry)
    return registry


def test_recapture_preserves_originals_and_counts_but_requires_new_pilot(tmp_path, monkeypatch):
    root = registered(tmp_path, count=3)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root, target=2)
    before = historical_captures(root)
    untouched_id = next(
        mid for mid, item in before["matches"].items() if item["status"] == "downloaded"
    )
    before["matches"][untouched_id]["status"] = "excluded"
    save_registry(root, before)
    observed = []

    def new_worker(root, mid, attempt, **kwargs):
        current = read_registry(root)
        item = current["matches"][str(mid)]
        assert "reuse_capture" not in item
        assert item["recapture_origin"] == before["matches"][str(mid)]["parsed"]
        verified_reference(item["recapture_origin"], root)
        assert "pilot" not in current
        observed.append(mid)
        worker(root, mid, attempt, **kwargs)

    monkeypatch.setattr(processing, "_run_worker", new_worker)
    assert processing.recapture_development(root, target=2)["counts"] == {
        "prepared": 2,
        "excluded": 1,
    }
    after = read_registry(root)
    assert len(observed) == 2
    assert after["counters"] == before["counters"]
    assert after["pilot_history"] == [before["pilot"]]
    assert after["matches"][untouched_id] == before["matches"][untouched_id]
    for mid in map(str, observed):
        assert after["matches"][mid]["parsed"] != before["matches"][mid]["parsed"]
        assert after["matches"][mid]["capture_revision_history"] == [
            before["matches"][mid]["parsed"]
        ]
        for field in ("demo", "metadata", "parsed", "capture", "prepared"):
            verified_reference(before["matches"][mid][field], root)
    with pytest.raises(ValueError, match="reference"):
        require_pilot(root, after)


@pytest.mark.parametrize("stage", ["training", "evaluation"])
def test_recapture_cannot_revise_started_research(tmp_path, monkeypatch, stage):
    root = registered(tmp_path)
    registry = read_registry(root)
    if stage == "training":
        registry["modeling"] = {"runs": ["started"]}
        save_registry(root, registry)
    else:
        registry_io.begin_evaluation(root, freeze_sha256="a" * 64)
    before = (root / "registry.json").read_bytes()
    monkeypatch.setattr(processing, "prepare", lambda *a, **kw: pytest.fail("prepared inputs"))
    with pytest.raises(ValueError, match="pre-training"):
        processing.recapture_development(root)
    assert (root / "registry.json").read_bytes() == before


def test_recapture_verifies_entire_batch_before_mutating_any_match(tmp_path, monkeypatch):
    root = registered(tmp_path, count=2)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root)
    before = historical_captures(root)
    last = list(before["matches"].values())[-1]
    origin = load(verified_reference(last["parsed"], root))
    verified_reference(origin["frames"], root).write_bytes(b"changed")
    original_registry = (root / "registry.json").read_bytes()
    with pytest.raises(ValueError, match="SHA-256"):
        processing.recapture_development(root)
    assert (root / "registry.json").read_bytes() == original_registry


def test_recapture_does_not_open_sealed_evaluation_sources(tmp_path, monkeypatch):
    root = registered(tmp_path, partition="evaluation")
    before = (root / "registry.json").read_bytes()
    monkeypatch.setattr(processing, "verified_reference", lambda *a: pytest.fail("opened holdout"))
    assert processing.recapture_development(root)["counts"] == {}
    assert (root / "registry.json").read_bytes() == before


def test_recapture_never_prepares_unrelated_downloads_before_its_cohort(tmp_path, monkeypatch):
    root = registered(tmp_path, count=2)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root, target=1)
    before = historical_captures(root)
    prepared_id = next(
        mid for mid, item in before["matches"].items() if item["status"] == "prepared"
    )
    downloaded_id = next(
        mid for mid, item in before["matches"].items() if item["status"] == "downloaded"
    )
    before["matches"][prepared_id]["ordinal"] = 1
    before["matches"][downloaded_id]["ordinal"] = 0
    save_registry(root, before)
    seen = []

    def recapture_worker(root, mid, attempt, **kwargs):
        seen.append(str(mid))
        worker(root, mid, attempt, **kwargs)

    monkeypatch.setattr(processing, "_run_worker", recapture_worker)
    processing.recapture_development(root, target=1)
    after = read_registry(root)
    assert seen == [prepared_id]
    assert after["matches"][downloaded_id] == before["matches"][downloaded_id]
    assert not after["matches"][prepared_id].get("recapture_pending")


def test_recapture_with_no_revisions_does_not_start_fresh_downloads(tmp_path, monkeypatch):
    root = registered(tmp_path)
    before = (root / "registry.json").read_bytes()
    monkeypatch.setattr(processing, "_run_worker", lambda *a, **kw: pytest.fail("fresh parse"))
    assert processing.recapture_development(root)["counts"] == {"downloaded": 1}
    assert (root / "registry.json").read_bytes() == before


def test_resumed_recapture_rechecks_its_origin_before_opening_capture(tmp_path, monkeypatch):
    root = registered(tmp_path)
    monkeypatch.setattr(processing, "_run_worker", worker)
    processing.prepare(root)
    before = historical_captures(root)
    monkeypatch.setattr(processing, "prepare", lambda *a, **kw: {"deferred": True})
    processing.recapture_development(root)
    registry = read_registry(root)
    mid, item = next(iter(registry["matches"].items()))
    attempt = root / "resumed"
    attempt.mkdir()
    item.update(status="processing", processing_attempt=str(attempt))
    save_registry(root, registry)
    verified_reference(before["matches"][mid]["parsed"], root).write_text("{}")
    monkeypatch.setattr(processing, "_metadata", lambda *a: {"match_id": int(mid)})
    monkeypatch.setattr(processing, "_save_sources", lambda *a: pytest.fail("capture started"))
    with pytest.raises(ValueError, match="SHA-256"):
        processing.capture_worker(root, int(mid), attempt)
