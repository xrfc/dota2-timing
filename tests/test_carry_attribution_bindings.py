"""Synthetic 005 capture tests. No replay, validation report or network required."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest

from dota_items.storage import digest, file_hash, read_json, write_json
from dota_items.workflow import carry_attribution as study
from scripts import capture_carry_attribution as cli

DEV = [41, 42]
NEW = [101, 102]


def source(root, mid):
    row = {"match_id": mid, "leagueid": 2, "duration": 1950, "start_time": 69}
    demo = root / "demos" / f"{mid}.dem.bz2"
    demo.parent.mkdir(exist_ok=True, parents=True)
    demo.write_bytes(f"BZh9 synthetic {mid}".encode())
    url = f"https://replay.example.org/{mid}_fixture.dem.bz2"
    meta = root / "metadata" / f"{mid}.json"
    write_json(meta, {**row, "replay_url": url})
    check = {"match_id": mid, "available": True, "signature_hex": b"BZh9".hex()}
    path = root / "availability" / f"{mid}.json"
    write_json(path, check)
    download = root / "downloads" / f"{mid}.json"
    receipt = {
        "match_id": mid,
        "url": url,
        "metadata_sha256": file_hash(meta),
        "sha256": file_hash(demo),
        "size_bytes": demo.stat().st_size,
    }
    write_json(download, receipt)
    return (
        {**row, "split": "validation"},
        {**check, "receipt_sha256": file_hash(path), "metadata_sha256": file_hash(meta)},
        {
            "match_id": mid,
            "split": "validation",
            "archive_sha256": file_hash(demo),
            "receipt_sha256": file_hash(download),
            "size_bytes": receipt["size_bytes"],
        },
    )


def capture(demo, mid, scratch):
    lane = {
        "schema": "carry-lane-evidence/1",
        "identity": {"match_id": mid, "game_build": 999},
        "interval_s": 1 / 30,
        "start_s": 0,
        "compat_sha256": "synthetic-reader",
        "packets": [],
    }
    native = {
        **lane,
        "schema": "carry-native-contact/1",
        "extractor_sha256": study.calibration.source_version(),
        "archive_sha256": file_hash(demo),
        "events": [],
    }
    return lane, native


@pytest.fixture
def root(tmp_path, monkeypatch):
    root, registry = tmp_path / "005", tmp_path / "registry"
    monkeypatch.setattr(study.base, "REGISTRY", registry)
    monkeypatch.setattr(
        study.base,
        "matches",
        {"development": DEV, "engineering": [43], "validation": [44]}.__getitem__,
    )
    monkeypatch.setattr(study.prior, "matches", {"validation": [45]}.__getitem__)
    monkeypatch.setattr(study.calibration, "matches", {"validation": [46]}.__getitem__)
    monkeypatch.setattr(study, "is_holdout", lambda mid: mid == 99)
    monkeypatch.setattr(study.base, "capture_version", lambda: "fixture-capture")
    monkeypatch.setattr(study.calibration, "source_version", lambda: "native-source")
    monkeypatch.setattr(study, "version", lambda: "fixture-code")
    monkeypatch.setattr(cli, "capture", capture)
    monkeypatch.setattr(cli, "ProcessPoolExecutor", ThreadPoolExecutor)
    previous = {
        "binding": {
            "capabilities_sha256": "fixture-capability",
            "v6_release_sha256": "fixture-002",
            "prior_release_sha256": "fixture-003",
            "development": {str(m): digest(m) for m in DEV},
        },
    }
    monkeypatch.setattr(study.calibration, "load", lambda _: deepcopy(previous))
    protocol = {
        "plan": "plan-005.json",
        "calibration_release_sha256": digest(previous),
    }
    write_json(registry / "carry-attribution-protocol-005.json", protocol)
    monkeypatch.setattr(study, "PROTOCOL", digest(protocol))
    rows, checks, entries = zip(*(source(root, m) for m in NEW), strict=True)
    plan = {
        "schema": "carry-attribution-plan/5",
        "sources_sha256": "004-listings",
        "cloud_smoke_excluded": [9133506103],
        "matches": rows,
        "availability_checks": checks,
    }
    write_json(registry / protocol["plan"], plan)
    write_json(root / "plan.json", plan)
    monkeypatch.setattr(study, "PLAN", digest(plan))
    summary = {
        "schema": "carry-attribution-download-inventory/1",
        "plan_sha256": study.PLAN,
        "sources_sha256": plan["sources_sha256"],
        "matches": entries,
        "bytes_by_split": {"validation": sum(r["size_bytes"] for r in entries)},
    }
    write_json(root / "download-summary.json", summary)
    return root


def report(root):
    binding = study.binding(root)
    return {
        "schema": "carry-attribution-evaluation/1",
        "split": "development",
        "frozen_sha256": None,
        "binding": binding,
        "receipts": binding["development"].copy(),
        "matches": {str(m): {} for m in DEV},
    }


def test_development_delegates_to_original_only(root, monkeypatch):
    monkeypatch.setattr(study.calibration, "read_game", lambda *args: args)
    monkeypatch.setattr(study.calibration, "inventory", lambda *args: args)
    assert study.read_game(root, 41, None) == (study.calibration.ROOT, 41, None)
    assert study.inventory(root, "development") == (study.calibration.ROOT, "development")
    assert not (root / "evidence").exists()


@pytest.mark.parametrize("bad", [41, 43, 44, 45, 46, 9133506103, 99, 102, -1, "split", True])
def test_old_evaluation_and_holdout_games_never_eligible_even_if_plan_resealed(
    root, bad, monkeypatch
):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = read_json(path)
    if bad == "split":
        plan["matches"][0]["split"] = "development"
    else:
        plan["matches"][0]["match_id"] = bad
    write_json(path, plan)
    with pytest.raises(ValueError, match="Changed experiment"):
        study.matches("validation")
    monkeypatch.setattr(study, "PLAN", file_hash(path))
    with pytest.raises(ValueError, match="independent"):
        study.matches("validation")


def test_must_freeze_and_select_only_registered_ids_before_worker_dispatch(root, monkeypatch):
    monkeypatch.setattr(cli, "ProcessPoolExecutor", lambda **_: pytest.fail("unexpected dispatch"))
    with pytest.raises(FileNotFoundError):
        cli.collect(root, "validation", 2)
    for selection in ([41], [NEW[0], NEW[0]], [99], [], [101.0]):
        with pytest.raises(ValueError):
            cli.collect(root, "validation", 1, selection)
    with pytest.raises(ValueError):
        cli.collect(root, "development", 2)
    with pytest.raises(FileNotFoundError):
        cli.extract(NEW[0], root=root, freeze="not registered")
    assert not (root / "evidence").exists()


def test_empty_registered_validation_has_no_synthetic_games_or_worker(root, monkeypatch):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = {**read_json(path), "matches": [], "availability_checks": []}
    write_json(path, plan)
    write_json(root / "plan.json", plan)
    monkeypatch.setattr(study, "PLAN", digest(plan))
    summary = root / "download-summary.json"
    write_json(
        summary,
        {
            **read_json(summary),
            "plan_sha256": study.PLAN,
            "matches": [],
            "bytes_by_split": {"validation": 0},
        },
    )
    study.save(root, report(root))
    monkeypatch.setattr(cli, "ProcessPoolExecutor", lambda **_: pytest.fail("unexpected dispatch"))
    cli.collect(root, "validation", 1)
    assert study.inventory(root, "validation") == {}


@pytest.mark.parametrize("bad", ["matches", "receipts", "split", "binding", "frozen_sha256"])
def test_partial_or_cross_partition_reports_rejected_before_writing(root, bad):
    probe = report(root)
    if bad in ("matches", "receipts"):
        del probe[bad][str(DEV[0])]
    elif bad == "binding":
        probe[bad]["development"]["41"] = "changed"
    else:
        probe[bad] = "validation"
    with pytest.raises(ValueError, match="Incomplete"):
        study.save(root, probe)
    assert not (root / "experiment").exists()


@pytest.mark.parametrize(
    "bad",
    [
        "program",
        "capture",
        "contact",
        "prior",
        "archive",
        "metadata",
        "availability",
        "downloads",
        "summary",
        "duplicates",
        "incomplete",
        "local_plan",
        "report",
        "freeze",
    ],
)
def test_changed_inputs_block_recovery_before_any_decode(root, bad, monkeypatch):
    study.save(root, report(root))
    if bad == "program":
        monkeypatch.setattr(study, "version", lambda: "changed-code")
    elif bad == "capture":
        monkeypatch.setattr(study.base, "capture_version", lambda: "changed-capture")
    elif bad == "contact":
        monkeypatch.setattr(study.calibration, "source_version", lambda: "changed-extractor")
    elif bad == "prior":
        monkeypatch.setattr(study.calibration, "load", lambda _: {"binding": {}})
    elif bad == "archive":
        (root / "demos/101.dem.bz2").write_bytes(b"BZh9 synthetic 100")
    elif bad == "local_plan":
        write_json(root / "plan.json", {})
    elif bad in {"metadata", "availability", "downloads"}:
        path = root / bad / "101.json"
        write_json(path, {**read_json(path), "changed": True})
    elif bad in {"summary", "duplicates", "incomplete"}:
        path = root / "download-summary.json"
        payload = read_json(path)
        if bad == "summary":
            payload["sources_sha256"] = "different listings"
        elif bad == "duplicates":
            payload["matches"][0] = payload["matches"][1]
        else:
            payload["matches"].pop()
        write_json(path, payload)
    elif bad == "report":
        write_json(root / "experiment/development.json", {})
    else:
        write_json(root / "experiment/freeze-receipt.json", {"sha256": "changed"})
    monkeypatch.setattr(cli, "capture", lambda *_: pytest.fail("decoded stale inputs"))
    with pytest.raises(ValueError):
        cli.collect(root, "validation", 2)
    assert not (root / "evidence").exists()


def test_capture_roundtrip_partial_resume_and_native_binding(root, monkeypatch):
    original = report(root)
    frozen = study.save(root, original)
    assert study.save(root, original) == study.load(root) == frozen
    stamp = digest(frozen)
    mid = NEW[0]
    cli.collect(root, "validation", 1, [mid])
    with pytest.raises(FileNotFoundError):
        study.inventory(root, "validation")
    lane, native = study.read_game(root, mid, stamp)
    assert lane["binding"] == native["binding"]
    assert lane["binding"]["frozen_model_sha256"] == stamp
    with pytest.raises(ValueError, match="Incorrect"):
        study.read_game(root, mid, digest("another release"))
    cli.collect(root, "validation", 2)
    inventory = study.inventory(root, "validation")
    assert set(inventory) == {str(m) for m in NEW}
    monkeypatch.setattr(cli, "capture", lambda *_: pytest.fail("unexpected second decode"))
    cli.collect(root, "validation", 2)
    assert inventory == study.inventory(root, "validation")
    _, receipt = study.calibration.paths(root, "validation", mid)
    changed = read_json(receipt)
    changed["binding"]["protocol_sha256"] = study.calibration.PROTOCOL
    write_json(receipt, changed)
    with pytest.raises(ValueError, match="receipt"):
        study.inventory(root, "validation")


@pytest.mark.parametrize("bad", ["clock", "embedded_id", "source", "archive"])
def test_changed_sources_or_mismatched_native_capture_never_produce_receipt(root, bad, monkeypatch):
    stamp = digest(study.save(root, report(root)))
    mid = NEW[0]

    def changed(demo, m, scratch):
        lane, native = capture(demo, m, scratch)
        if bad == "clock":
            native["start_s"] += 0.5
        elif bad == "embedded_id":
            native["identity"] = lane["identity"] = {"match_id": NEW[1]}
        elif bad == "source":
            monkeypatch.setattr(study, "version", lambda: "changed-code")
        else:
            demo.write_bytes(b"BZh9 changed")
        return lane, native

    monkeypatch.setattr(cli, "capture", changed)
    with pytest.raises(ValueError):
        cli.extract(mid, root=root, freeze=stamp)
    assert all(not p.exists() for p in study.calibration.paths(root, "validation", mid))


@pytest.mark.parametrize("component", ["lane", "native"])
def test_corrupt_partial_or_complete_outputs_never_reused(root, component):
    stamp = digest(study.save(root, report(root)))
    cli.collect(root, "validation", 1)
    mid = NEW[0]
    contact, receipt = study.calibration.paths(root, "validation", mid)
    lane = root / "evidence/validation/101.json.zst"
    path = lane if component == "lane" else contact
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        study.inventory(root, "validation")
    with pytest.raises(ValueError):
        study.read_game(root, mid, stamp)
    receipt.unlink()
    with pytest.raises(FileExistsError):
        cli.extract(mid, root=root, freeze=stamp)
    assert not receipt.exists()
