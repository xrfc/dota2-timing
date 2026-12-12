"""Synthetic release, acquisition and native-contact bindings for carry study 004."""

import json
from copy import deepcopy

import pytest
import zstandard

from dota_items.storage import digest, file_hash, read_json, write_json
from dota_items.workflow import carry_calibration as study
from scripts import capture_carry_contact as cli

DEV = [41, 42]
NEW = [101, 102]


def source(root, mid):
    demo = root / "demos" / f"{mid}.dem.bz2"
    demo.parent.mkdir(exist_ok=True, parents=True)
    demo.write_bytes(f"synthetic {mid}".encode())
    meta = root / "metadata" / f"{mid}.json"
    write_json(meta, {"match_id": mid})
    download = root / "downloads" / f"{mid}.json"
    write_json(
        download, {"match_id": mid, "metadata_sha256": file_hash(meta), "sha256": file_hash(demo)}
    )
    return demo, {
        "match_id": mid,
        "archive_sha256": file_hash(demo),
        "receipt_sha256": file_hash(download),
        "size_bytes": demo.stat().st_size,
    }


def capture(demo, mid, scratch):
    lane = {
        "schema": "carry-lane-evidence/1",
        "identity": {"match_id": mid, "game_build": 987},
        "interval_s": 1 / 30,
        "start_s": 3.5,
        "compat_sha256": "synthetic-compat",
        "packets": [],
    }
    native = {
        **lane,
        "schema": "carry-native-contact/1",
        "extractor_sha256": study.source_version(),
        "archive_sha256": file_hash(demo),
        "events": [],
    }
    return lane, native


@pytest.fixture
def root(tmp_path, monkeypatch):
    root, old, registry = (tmp_path / d for d in ("004", "002", "registry"))
    schema = root / "protobuf-capabilities.json"
    write_json(schema, {"test": "pinned descriptor report"})
    monkeypatch.setattr(study, "CAPABILITIES", file_hash(schema))
    oldplan = old / "plan.json"
    write_json(oldplan, {"test": "002"})
    monkeypatch.setattr(study.base, "PLAN", file_hash(oldplan))
    monkeypatch.setattr(study.base, "ROOT", old)
    monkeypatch.setattr(study.base, "REGISTRY", registry)
    monkeypatch.setattr(
        study.base,
        "matches",
        {"development": DEV, "engineering": [43], "validation": [44]}.__getitem__,
    )
    monkeypatch.setattr(study.prior, "matches", {"validation": [45]}.__getitem__)
    monkeypatch.setattr(study, "is_holdout", lambda mid: mid == 99)
    monkeypatch.setattr(study.base, "capture_version", lambda: "old-capture")
    for name, method in (("source_version", "contact-source"), ("version", "model-source")):
        path = tmp_path / method
        path.write_bytes(method.encode())
        monkeypatch.setattr(study, name, lambda path=path: file_hash(path))
    monkeypatch.setattr(cli, "capture", capture)
    plan = {"matches": [{"match_id": m, "split": "validation"} for m in NEW]}
    plan_name = "synthetic-plan.json"
    write_json(registry / plan_name, plan)
    write_json(root / "plan.json", plan)
    monkeypatch.setattr(study, "PLAN", file_hash(registry / plan_name))

    hashes = {}
    for mid in DEV:
        demo, _ = source(old, mid)
        _, path, required = study.archive(root, mid, None)
        lane, _ = capture(demo, mid, tmp_path)
        hashes[str(mid)] = study.prior.pack(path, {**lane, "binding": required})
    frozen_002 = {"development_evidence": hashes}
    frozen_003 = {"test": "003 frozen"}
    monkeypatch.setattr(study.prior, "baseline", lambda: frozen_002)
    monkeypatch.setattr(study.prior, "load", lambda _: frozen_003)
    spec = {
        "plan": plan_name,
        "v6_release_sha256": digest(frozen_002),
        "prior_release_sha256": digest(frozen_003),
    }
    proto = registry / "carry-calibration-protocol-004.json"
    write_json(proto, spec)
    monkeypatch.setattr(study, "PROTOCOL", file_hash(proto))
    inventory = [source(root, m)[1] for m in NEW]
    write_json(root / "download-summary.json", {"matches": inventory, "plan_sha256": study.PLAN})
    return root


def extract(root, mid, freeze=None, expected=None):
    if expected is None:
        expected = study.original()[0]["development_evidence"]
    cli.extract(mid, root=root, freeze=freeze, source=study.source_version(), expected=expected)


@pytest.mark.parametrize(
    "change", ["wrong_digest", "same_json_different_bytes", "different_packets"]
)
def test_first_development_contact_requires_both_frozen_digest_and_exact_original_bytes(
    root, change, monkeypatch
):
    mid = DEV[0]
    _, lane_path, _ = study.archive(root, mid, None)
    expected = study.original()[0]["development_evidence"].copy()
    if change == "wrong_digest":
        expected[str(mid)] = digest("another source")
    elif change == "same_json_different_bytes":
        raw = zstandard.ZstdDecompressor().decompress(lane_path.read_bytes())
        altered = b" " + raw
        assert json.loads(altered) == json.loads(raw)
        lane_path.write_bytes(zstandard.ZstdCompressor().compress(altered))
        expected[str(mid)] = file_hash(lane_path)
    else:

        def different(demo, mid, scratch):
            lane, native = capture(demo, mid, scratch)
            lane["packets"] = [{"tick": 20}]
            return lane, native

        monkeypatch.setattr(cli, "capture", different)
    before = lane_path.read_bytes()
    with pytest.raises(ValueError):
        extract(root, mid, expected=expected)
    assert lane_path.read_bytes() == before
    assert all(not p.exists() for p in study.paths(root, "development", mid))


def test_native_contact_roundtrip_retry_and_rehashed_native_from_another_clock(root, monkeypatch):
    mid = DEV[0]
    _, old, _ = study.archive(root, mid, None)
    initial = old.read_bytes()
    extract(root, mid)
    contact, receipt = study.paths(root, "development", mid)
    lane, native = study.read_game(root, mid, None)
    assert native["binding"] == lane["binding"] and lane["binding"]["split"] == "development"
    assert old.read_bytes() == initial
    hashes = [file_hash(p) for p in (old, contact, receipt)]
    monkeypatch.setattr(cli, "capture", lambda *_: pytest.fail("Unexpected decoder invocation"))
    extract(root, mid)
    with pytest.raises(ValueError, match="002 archive on resume"):
        extract(root, mid, expected={str(mid): digest("different 002 archive")})
    assert [file_hash(p) for p in (old, contact, receipt)] == hashes
    # Both hashes match the replacement file, so the clock identity itself must reject it.
    native["start_s"] += 1
    contact.unlink()
    changed = read_json(receipt)
    changed["contact_sha256"] = study.prior.pack(contact, native)
    write_json(receipt, changed)
    with pytest.raises(ValueError):
        study.read_game(root, mid, None)


@pytest.mark.parametrize("bad", [41, 43, 44, 45, 99, 102, "wrong_split"])
def test_even_registered_validation_plan_refuses_cross_group_holdout_and_duplicate(
    root, monkeypatch, bad
):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = read_json(path)
    if bad == "wrong_split":
        plan["matches"][0]["split"] = "development"
    else:
        plan["matches"][0]["match_id"] = bad
    write_json(path, plan)
    with pytest.raises(ValueError):
        study.matches("validation")
    monkeypatch.setattr(study, "PLAN", file_hash(path))
    with pytest.raises(ValueError):
        study.matches("validation")


def test_validation_collect_never_dispatches_without_release_or_for_wrong_split(root, monkeypatch):
    monkeypatch.setattr(
        cli, "ProcessPoolExecutor", lambda **kw: pytest.fail("Dispatched before checking release")
    )
    with pytest.raises(FileNotFoundError):
        cli.collect(root, "validation", 1)
    with pytest.raises(ValueError):
        cli.collect(root, "development", 1, [NEW[0]])
    with pytest.raises(ValueError):
        cli.collect(root, "validation", 1, [DEV[0]])
    with pytest.raises(ValueError):
        study.archive(root, NEW[0], None)
    with pytest.raises(ValueError):
        study.archive(root, DEV[0], "synthetic freeze")
    assert not (root / "evidence/validation").exists()


@pytest.mark.parametrize(
    "broken",
    [
        "archive",
        "metadata",
        "receipt",
        "summary_receipt",
        "summary_archive",
        "summary_plan",
        "summary_missing_entry",
        "summary_duplicate",
        "local_plan",
    ],
)
def test_validation_source_rechecks_exact_download_inventory_on_disk(root, broken):
    mid = NEW[0]
    demo, path, binding = study.archive(root, mid, "synthetic freeze")
    assert path == root / "evidence/validation" / f"{mid}.json.zst"
    assert binding["frozen_model_sha256"] == "synthetic freeze"
    assert binding["split"] == "validation" and binding["archive_sha256"] == file_hash(demo)
    summary_path = root / "download-summary.json"
    summary = read_json(summary_path)
    entry = summary["matches"][0]
    if broken == "archive":
        demo.write_bytes(b"changed")
    elif broken == "metadata":
        write_json(root / "metadata" / f"{mid}.json", {"match_id": mid, "changed": 1})
    elif broken == "receipt":
        path = root / "downloads" / f"{mid}.json"
        write_json(path, {**read_json(path), "changed": True})
    elif broken == "summary_receipt":
        entry["receipt_sha256"] = digest("other receipt")
    elif broken == "summary_archive":
        entry["archive_sha256"] = digest("other archive")
    elif broken == "summary_plan":
        summary["plan_sha256"] = digest("other plan")
    elif broken == "summary_missing_entry":
        summary["matches"].remove(entry)
    elif broken == "summary_duplicate":
        summary["matches"].append(entry)
    else:
        write_json(root / "plan.json", {})
    write_json(summary_path, summary)
    with pytest.raises(ValueError):
        study.archive(root, mid, "synthetic freeze")


@pytest.fixture
def release_inputs(root):
    for mid in DEV:
        extract(root, mid)
    report = {
        "split": "development",
        "binding": study.binding(root),
        "matches": {str(m): {} for m in DEV},
    }
    return report, {"development_ids": DEV.copy(), "parameters": "synthetic"}


def test_contact_capabilities_must_still_match_on_release(root, release_inputs):
    study.save(root, *release_inputs)
    write_json(root / "protobuf-capabilities.json", {"test": "new fields"})
    with pytest.raises(ValueError, match="descriptor report"):
        study.load(root)


@pytest.mark.parametrize("field", ["missing_report", "extra_report", "split", "ids", "binding"])
def test_partial_or_cross_group_development_never_creates_freeze(root, release_inputs, field):
    report, cal = deepcopy(release_inputs)
    if field == "missing_report":
        del report["matches"][str(DEV[0])]
    elif field == "extra_report":
        report["matches"][str(NEW[0])] = {}
    elif field == "split":
        report["split"] = "validation"
    elif field == "ids":
        cal["development_ids"] = [DEV[0], NEW[0]]
    else:
        report["binding"]["plan_sha256"] = digest("other")
    with pytest.raises(ValueError):
        study.save(root, report, cal)
    assert not (root / "experiment/frozen.json").exists()
    assert study.save(root, *release_inputs) == study.load(root)


@pytest.mark.parametrize(
    "changed",
    [
        "contact_source",
        "model_source",
        "native_bytes",
        "old_lane_bytes",
        "receipt",
        "report",
        "freeze_receipt",
        "prior_release",
    ],
)
def test_frozen_parameters_fail_closed_on_source_evidence_or_receipt_change(
    root, release_inputs, changed, monkeypatch
):
    release = study.save(root, *release_inputs)
    assert study.save(root, *release_inputs) == release
    assert study.load(root) == release
    mid = DEV[0]
    contact, receipt = study.paths(root, "development", mid)
    if changed in {"contact_source", "model_source"}:
        (root.parent / changed.replace("_", "-")).write_bytes(b"different source")
    elif changed == "native_bytes":
        contact.write_bytes(contact.read_bytes() + b"different")
    elif changed == "old_lane_bytes":
        _, old, _ = study.archive(root, mid, None)
        old.write_bytes(old.read_bytes() + b"different")
    elif changed == "receipt":
        write_json(receipt, {**read_json(receipt), "producer_notes": "not frozen"})
    elif changed == "report":
        write_json(root / "experiment/development.json", {"matches": {}})
    elif changed == "freeze_receipt":
        write_json(root / "experiment/freeze-receipt.json", {"sha256": digest("other")})
    else:
        monkeypatch.setattr(study.prior, "load", lambda _: {"test": "different 003 release"})
    with pytest.raises(ValueError):
        study.load(root)


def test_validation_contact_receipt_is_specific_to_verified_model_and_match(root, release_inputs):
    freeze = digest(study.save(root, *release_inputs))
    mid = NEW[0]
    extract(root, mid, freeze)
    lane, native = study.read_game(root, mid, freeze)
    assert lane["binding"] == native["binding"] and lane["binding"]["frozen_model_sha256"] == freeze
    with pytest.raises(ValueError):
        study.read_game(root, mid, digest("another checkpoint"))
    _, receipt = study.paths(root, "validation", mid)
    previous = read_json(receipt)
    previous["binding"]["match_id"] = NEW[1]
    write_json(receipt, previous)
    with pytest.raises(ValueError):
        study.read_game(root, mid, freeze)


@pytest.mark.parametrize("change", ["archive", "native_source", "embedded_match"])
def test_mid_capture_source_or_identity_change_leaves_no_native_receipt(root, monkeypatch, change):
    mid = DEV[0]

    def changed(demo, match, scratch):
        lane, native = capture(demo, match, scratch)
        if change == "archive":
            demo.write_bytes(demo.read_bytes() + b"changed during capture")
        elif change == "native_source":
            (root.parent / "contact-source").write_bytes(b"changed producer")
        else:
            lane["identity"]["match_id"] = match + 1
            native["identity"] = lane["identity"].copy()
        return lane, native

    monkeypatch.setattr(cli, "capture", changed)
    with pytest.raises(ValueError):
        extract(root, mid)
    assert all(not p.exists() for p in study.paths(root, "development", mid))
