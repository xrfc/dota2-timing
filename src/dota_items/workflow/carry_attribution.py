"""Bind the 005 proxy rules to 004 development evidence and a disjoint new cohort."""

import hashlib
import json

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_calibration as calibration
from dota_items.workflow import carry_cohort as base
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import write_new

ROOT = base.REPO / "data/carry-attribution-005"
PROTOCOL = "0f4daf30e4a6051aa3fb016d06d4bdd4ce382dc56de316dcdc5c8593f9fd2137"
PLAN = "3f4cb22ba766a4633fc52c1c5360720b2ca954d34becae03ad55458fa91006f8"
CAPABILITIES = calibration.CAPABILITIES


def protocol():
    return base.registered("carry-attribution-protocol-005.json", PROTOCOL)


def _plan():
    plan = base.registered(protocol()["plan"], PLAN)
    excluded = set().union(
        base.matches("engineering"),
        base.matches("development"),
        base.matches("validation"),
        prior.matches("validation"),
        calibration.matches("validation"),
        plan["cloud_smoke_excluded"],
        [9133506103],
    )
    rows = plan["matches"]
    ids = [row["match_id"] for row in rows]
    if (
        plan["schema"] != "carry-attribution-plan/5"
        or len(ids) > 20
        or any(type(m) is not int or m <= 0 or m in excluded or is_holdout(m) for m in ids)
        or len(ids) != len(set(ids))
        or any(r["split"] != "validation" for r in rows)
    ):
        raise ValueError("Expected independent registered 005 validation games")
    return plan


def matches(split):
    if split == "development":
        return base.matches(split)
    if split != "validation":
        raise ValueError("Unknown attribution split")
    return [r["match_id"] for r in _plan()["matches"]]


def original():
    return calibration.original()


def version():
    paths = (
        "scripts/carry_attribution.py",
        "scripts/capture_carry_attribution.py",
        "scripts/download_carry_attribution.py",
        "src/dota_items/data/carry_attribution.py",
        "src/dota_items/data/carry_attribution_metrics.py",
        "src/dota_items/data/carry_credit_gaps.py",
        "src/dota_items/workflow/carry_attribution.py",
    )
    return digest({name: file_hash(base.REPO / name) for name in paths})


def _downloads(root, plan):
    """A short or empty acquisition is valid only when that exact plan was registered."""
    summary = read_json(root / "download-summary.json")
    entries = summary["matches"]
    if (
        file_hash(root / "plan.json") != PLAN
        or summary["schema"] != "carry-attribution-download-inventory/1"
        or summary["plan_sha256"] != PLAN
        or summary["sources_sha256"] != plan["sources_sha256"]
        or [e["match_id"] for e in entries] != [r["match_id"] for r in plan["matches"]]
        or any(e["split"] != "validation" for e in entries)
        or summary["bytes_by_split"] != {"validation": sum(e["size_bytes"] for e in entries)}
        or digest(summary) != file_hash(root / "download-summary.json")
    ):
        raise ValueError("Download inventory does not match the sealed 005 plan")
    return summary


def _check_demo(root, plan, entry):
    mid = entry["match_id"]
    demo = root / "demos" / f"{mid}.dem.bz2"
    receipt = root / "downloads" / f"{mid}.json"
    meta = root / "metadata" / f"{mid}.json"
    availability = root / "availability" / f"{mid}.json"
    record, info = read_json(receipt), read_json(meta)
    [row] = [r for r in plan["matches"] if r["match_id"] == mid]
    [check] = [r for r in plan["availability_checks"] if r["match_id"] == mid]
    with demo.open("rb") as stream:
        signature = stream.read(4).hex()
    if (
        check["available"] is not True
        or file_hash(availability) != check["receipt_sha256"]
        or signature != check["signature_hex"]
        or any(info.get(k) != row[k] for k in ("match_id", "start_time", "duration", "leagueid"))
        or record["match_id"] != mid
        or record["url"] != info["replay_url"]
        or record["metadata_sha256"] != check["metadata_sha256"]
        or file_hash(meta) != record["metadata_sha256"]
        or file_hash(receipt) != entry["receipt_sha256"]
        or record["size_bytes"] != entry["size_bytes"]
        or demo.stat().st_size != record["size_bytes"]
        or record["sha256"] != entry["archive_sha256"]
        or file_hash(demo) != entry["archive_sha256"]
    ):
        raise ValueError(f"Changed 005 archive, receipt or metadata for {mid}")
    return demo


def _identity():
    return {
        "protocol_sha256": PROTOCOL,
        "plan_sha256": PLAN,
        "code_sha256": version(),
        "capture_sha256": base.capture_version(),
        "contact_sha256": calibration.source_version(),
        "calibration_release_sha256": protocol()["calibration_release_sha256"],
    }


def binding(root):
    previous = calibration.load(calibration.ROOT)
    identity = _identity()
    if digest(previous) != identity["calibration_release_sha256"]:
        raise ValueError("Expected the frozen 004 development release")
    plan = _plan()
    summary = _downloads(root, plan)
    for entry in summary["matches"]:
        _check_demo(root, plan, entry)
    # calibration.load has already checked the 002/003 releases, 004 code and
    # all development evidence. No previous validation outcome is needed.
    old = previous["binding"]
    return {
        **identity,
        **{
            k: old[k]
            for k in (
                "capabilities_sha256",
                "v6_release_sha256",
                "prior_release_sha256",
                "development",
            )
        },
        "download_sha256": digest(summary),
        "validation_ids": sorted(r["match_id"] for r in plan["matches"]),
    }


def save(root, report):
    """Freeze the completed development comparison. No new parameters are fitted."""
    current = binding(root)
    if (
        report["schema"] != "carry-attribution-evaluation/1"
        or report["split"] != "development"
        or report.get("frozen_sha256") is not None
        or report["binding"] != current
        or report["receipts"] != current["development"]
        or set(report["matches"]) != set(current["development"])
    ):
        raise ValueError("Incomplete or inconsistent 005 development report")
    release = {
        "schema": "carry-attribution-freeze/1",
        "binding": current,
        "report_sha256": digest(report),
    }
    out = root / "experiment"
    write_new(out / "development.json", report)
    write_new(out / "frozen.json", release)
    write_new(out / "freeze-receipt.json", {"sha256": digest(release)})
    return load(root)


def _release(root):
    out = root / "experiment"
    result = read_json(out / "frozen.json")
    if (
        result["schema"] != "carry-attribution-freeze/1"
        or digest(result) != file_hash(out / "frozen.json")
        or digest(result) != read_json(out / "freeze-receipt.json")["sha256"]
        or result["report_sha256"] != file_hash(out / "development.json")
    ):
        raise ValueError("Changed 005 development report or freeze receipt")
    return result


def load(root):
    result = _release(root)
    if result["binding"] != binding(root):
        raise ValueError("Changed cohort, program or evidence after 005 freeze")
    return result


def _validation_inputs(root, freeze):
    """Check the fast per-game inputs between full pre/post batch integrity checks."""
    release = _release(root)
    locked = release["binding"]
    plan = _plan()
    summary = _downloads(root, plan)
    if (
        freeze != digest(release)
        or any(locked[k] != value for k, value in _identity().items())
        or locked["download_sha256"] != digest(summary)
        or locked["validation_ids"] != sorted(r["match_id"] for r in plan["matches"])
    ):
        raise ValueError("Incorrect 005 freeze or changed validation inputs")
    return plan, summary


def _required(entry, freeze):
    return {
        "match_id": entry["match_id"],
        "split": "validation",
        "protocol_sha256": PROTOCOL,
        "capture_version": base.capture_version(),
        "archive_sha256": entry["archive_sha256"],
        "frozen_model_sha256": freeze,
    }


def archive(root, mid, freeze):
    plan, summary = _validation_inputs(root, freeze)
    entries = [e for e in summary["matches"] if e["match_id"] == mid]
    if type(mid) is not int or len(entries) != 1:
        raise ValueError("Unregistered 005 validation archive")
    demo = _check_demo(root, plan, entries[0])
    return demo, root / "evidence/validation" / f"{mid}.json.zst", _required(entries[0], freeze)


def _receipt(path, required):
    row = read_json(path)
    if (
        row["protocol_sha256"] != PROTOCOL
        or row["binding"] != required
        or row["contact_version"] != calibration.source_version()
    ):
        raise ValueError("Mismatched 005 capture receipt")
    return row


def read_game(root, mid, freeze):
    import zstandard

    if freeze is None:
        return calibration.read_game(calibration.ROOT, mid, None)
    _, lane_path, required = archive(root, mid, freeze)
    contact, path = calibration.paths(root, "validation", mid)
    row = _receipt(path, required)
    lane = prior.read_capture(lane_path, row["lane_sha256"], required)
    raw = contact.read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["contact_sha256"]:
        raise ValueError("Native 005 events changed after capture")
    native = json.loads(zstandard.ZstdDecompressor().decompress(raw))
    calibration.verify_native(native, lane, required)
    return lane, native


def inventory(root, split):
    if split == "development":
        return calibration.inventory(calibration.ROOT, split)
    if split != "validation":
        raise ValueError("Unknown attribution split")
    freeze = digest(_release(root))
    _, summary = _validation_inputs(root, freeze)
    records = {}
    for entry in summary["matches"]:
        mid = entry["match_id"]
        native, path = calibration.paths(root, split, mid)
        lane = native.parent / f"{mid}.json.zst"
        row = _receipt(path, _required(entry, freeze))
        if file_hash(native) != row["contact_sha256"] or file_hash(lane) != row["lane_sha256"]:
            raise ValueError("Capture content does not match the 005 receipt")
        records[str(mid)] = file_hash(path)
    return records
