"""Cohort, capture receipts and model freeze for the fourth carry study."""

import hashlib
import json

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_cohort as base
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import write_new

ROOT = base.REPO / "data/carry-calibration-004"
CAPABILITIES = "3baaf0d5fadb3b311c26b088ec5d4acd672a5bcac8d92f1a76f0490266d92eeb"
PROTOCOL = "f7ddf1c87d5e3a9faca7d341b8ada5a4832294d8dadc462ab3b62192aa015cd3"
PLAN = "eb4eb9b44bc01176f82b5872337c3b678e9a67754e3fb0662dd6284ebeef5941"


def protocol():
    return base.registered("carry-calibration-protocol-004.json", PROTOCOL)


def matches(split):
    if split == "development":
        return base.matches(split)
    if split != "validation":
        raise ValueError("Unknown split")
    rows = base.registered(protocol()["plan"], PLAN)["matches"]
    previous = set().union(
        base.matches("engineering"),
        base.matches("development"),
        base.matches("validation"),
        prior.matches("validation"),
    )
    ids = [r["match_id"] for r in rows]
    if (
        len(ids) > 20
        or len(set(ids)) != len(ids)
        or previous.intersection(ids)
        or any(r["split"] != split or is_holdout(r["match_id"]) for r in rows)
    ):
        raise ValueError("Ineligible independent matches")
    return ids


def original():
    spec = protocol()
    old = prior.baseline()
    follow = prior.load(prior.ROOT)
    if digest(old) != spec["v6_release_sha256"] or digest(follow) != spec["prior_release_sha256"]:
        raise ValueError("Prior release mismatch")
    return old, follow


def source_version():
    return file_hash(base.REPO / "src/dota_items/sources/carry_contact.py")


def version():
    paths = [
        "scripts/audit_carry_contact.py",
        "scripts/carry_calibration.py",
        "scripts/capture_carry_contact.py",
        "src/dota_items/workflow/carry_calibration.py",
        "src/dota_items/data/carry_calibration.py",
        "src/dota_items/data/carry_calibrator.py",
        "src/dota_items/data/carry_reliability.py",
        "src/dota_items/data/carry_contact.py",
    ]
    return digest({name: file_hash(base.REPO / name) for name in paths})


def archive(root, mid, freeze):
    if freeze is None:
        return prior.archive(None, mid, None)
    if mid not in matches("validation") or file_hash(root / "plan.json") != PLAN:
        raise ValueError("Invalid independent archive")
    demo = root / "demos" / f"{mid}.dem.bz2"
    info = root / "metadata" / f"{mid}.json"
    path = root / "downloads" / f"{mid}.json"
    receipt = read_json(path)
    inventory = read_json(root / "download-summary.json")
    entries = [r for r in inventory["matches"] if r["match_id"] == mid]
    if (
        inventory["plan_sha256"] != PLAN
        or len(entries) != 1
        or entries[0]["receipt_sha256"] != file_hash(path)
        or entries[0]["archive_sha256"] != receipt["sha256"]
        or read_json(info)["match_id"] != mid
        or receipt["match_id"] != mid
        or file_hash(demo) != receipt["sha256"]
        or file_hash(info) != receipt["metadata_sha256"]
    ):
        raise ValueError("Archive receipt mismatch")
    binding = {
        "match_id": mid,
        "split": "validation",
        "protocol_sha256": PROTOCOL,
        "capture_version": base.capture_version(),
        "archive_sha256": receipt["sha256"],
        "frozen_model_sha256": freeze,
    }
    return demo, root / "evidence/validation" / f"{mid}.json.zst", binding


def paths(root, split, mid):
    directory = root / "evidence" / split
    return directory / f"{mid}.contact.json.zst", directory / f"{mid}.receipt.json"


def verify_native(native, lane, required):
    if (
        native["schema"] != "carry-native-contact/1"
        or native["identity"] != lane["identity"]
        or native["interval_s"] != lane["interval_s"]
        or native["start_s"] != lane["start_s"]
        or native["compat_sha256"] != lane["compat_sha256"]
        or native["archive_sha256"] != required["archive_sha256"]
        or native["extractor_sha256"] != source_version()
        or native["binding"] != required
    ):
        raise ValueError("Native contact capture belongs to another source or version")


def read_game(root, mid, freeze):
    import zstandard

    _, path, required = archive(root, mid, freeze)
    contact_path, receipt_path = paths(root, required["split"], mid)
    receipt = read_json(receipt_path)
    if (
        receipt["protocol_sha256"] != PROTOCOL
        or receipt["binding"] != required
        or receipt["contact_version"] != source_version()
    ):
        raise ValueError("Inconsistent capture receipt")
    lane = prior.read_capture(path, receipt["lane_sha256"], required)
    raw = contact_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["contact_sha256"]:
        raise ValueError("Native events changed since capture")
    native = json.loads(zstandard.ZstdDecompressor().decompress(raw))
    verify_native(native, lane, required)
    return lane, native


def inventory(root, split):
    records = {}
    for mid in matches(split):
        native, path = paths(root, split, mid)
        record = read_json(path)
        lane = (
            base.evidence_path(base.ROOT, split, mid)
            if split == "development"
            else native.parent / f"{mid}.json.zst"
        )
        if (
            file_hash(native) != record["contact_sha256"]
            or file_hash(lane) != record["lane_sha256"]
            or record["contact_version"] != source_version()
            or record["protocol_sha256"] != PROTOCOL
            or record["binding"]["match_id"] != mid
            or record["binding"]["split"] != split
        ):
            raise ValueError("Capture inventory changed")
        records[str(mid)] = file_hash(path)
    return records


def binding(root):
    old, follow = original()
    if file_hash(root / "protobuf-capabilities.json") != CAPABILITIES:
        raise ValueError("Native schema audit differs from the reviewed descriptor report")
    return {
        "capabilities_sha256": CAPABILITIES,
        "plan_sha256": PLAN,
        "protocol_sha256": PROTOCOL,
        "code_sha256": version(),
        "capture_sha256": base.capture_version(),
        "contact_sha256": source_version(),
        "v6_release_sha256": digest(old),
        "prior_release_sha256": digest(follow),
        "development": inventory(root, "development"),
        "validation_ids": sorted(matches("validation")),
    }


def check_release(root, release):
    ids = sorted(matches("development"))
    if (
        release["schema"] != "carry-calibration-freeze/1"
        or release["binding"] != binding(root)
        or release["calibrator"]["development_ids"] != ids
    ):
        raise ValueError("Incompatible training cohort, code, evidence or prior release")


def load(root):
    output = root / "experiment"
    release = read_json(output / "frozen.json")
    check_release(root, release)
    if (
        digest(release) != read_json(output / "freeze-receipt.json")["sha256"]
        or file_hash(output / "development.json") != release["report_sha256"]
    ):
        raise ValueError("Changed calibration or development report since freeze")
    return release


def save(root, report, calibrator):
    if report["split"] != "development" or set(report["matches"]) != set(
        report["binding"]["development"]
    ):
        raise ValueError("Incomplete development report")
    release = {
        "schema": "carry-calibration-freeze/1",
        "binding": report["binding"],
        "report_sha256": digest(report),
        "calibrator": calibrator,
    }
    check_release(root, release)
    output = root / "experiment"
    write_new(output / "development.json", report)
    write_new(output / "frozen.json", release)
    write_new(output / "freeze-receipt.json", {"sha256": digest(release)})
    return load(root)
