"""Lock 006 to the original 005 development pairs and a new, unscored cohort."""

import hashlib
import json

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_attribution as attribution
from dota_items.workflow import carry_calibration as calibration
from dota_items.workflow import carry_cohort as base
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import write_new

ROOT = base.REPO / "data/carry-clock-006"
PROTOCOL = "dbbb72904fc09dfebd215ebc27c91a05326477efc279df9b784ec2cc9e20a106"
PLAN = "d66f21a459b4245013783b9e1dc097f7e008222b10cfc4ea31f30d4b5b6218df"


def protocol():
    return base.registered("carry-clock-protocol-006.json", PROTOCOL)


def _plan():
    plan = base.registered(protocol()["plan"], PLAN)
    previous = base.registered(attribution.protocol()["plan"], attribution.PLAN)
    # Exclude all 001 registrations, including the archive that could not be fetched.
    first = base.registered("projectile-flight-plan-001.json", previous["previous_plan_sha256"][0])
    excluded = set().union(
        (r["match_id"] for r in first["matches"]),
        base.matches("development"),
        base.matches("validation"),
        prior.matches("validation"),
        calibration.matches("validation"),
        (r["match_id"] for r in previous["matches"]),
        previous["cloud_smoke_excluded"],
    )
    rows = plan["matches"]
    ids = [r["match_id"] for r in rows]
    if (
        plan["schema"] != "carry-clock-plan/6"
        or plan["previous_plan_sha256"] != [*previous["previous_plan_sha256"], attribution.PLAN]
        or plan["sources_sha256"] != previous["sources_sha256"]
        or plan["cloud_smoke_excluded"] != previous["cloud_smoke_excluded"]
        or len(ids) > 36
        or any(type(m) is not int or m <= 0 or m in excluded or is_holdout(m) for m in ids)
        or len(set(ids)) != len(ids)
        or any(r["split"] != "validation" for r in rows)
    ):
        raise ValueError("Expected independent registered 006 validation games")
    return plan


def matches(split):
    if split == "development":
        return base.matches(split)
    if split != "validation":
        raise ValueError("Unknown 006 split")
    return [r["match_id"] for r in _plan()["matches"]]


def original():
    return calibration.original()


def version():
    paths = (
        "scripts/carry_clock.py",
        "scripts/capture_carry_clock.py",
        "scripts/download_carry_clock.py",
        "src/dota_items/data/carry_clock.py",
        "src/dota_items/data/carry_clock_metrics.py",
        "src/dota_items/workflow/carry_clock.py",
    )
    return digest({name: file_hash(base.REPO / name) for name in paths})


def _development():
    # Pin the reviewed 005 freeze and development report directly. The full 005
    # loader also walks its validation archives, which are unnecessary here.
    previous = attribution._release(attribution.ROOT)
    if digest(previous) != protocol()["attribution_release_sha256"]:
        raise ValueError("Unexpected 005 development release")
    report = read_json(attribution.ROOT / "experiment/development.json")
    old = previous["binding"]
    if (
        report["schema"] != "carry-attribution-evaluation/1"
        or report["split"] != "development"
        or report["binding"] != old
        or report["receipts"] != old["development"]
        or set(report["matches"]) != {str(m) for m in matches("development")}
        or old["code_sha256"] != attribution.version()
    ):
        raise ValueError("Changed 005 program, cohort or development evidence")
    return report


def _endpoint_path(mid):
    return attribution.ROOT / "experiment/endpoints/development" / f"{mid}.json.zst"


def _unpack(path, expected):
    import zstandard

    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Changed compressed evidence: {path.name}")
    return json.loads(zstandard.ZstdDecompressor().decompress(raw))


def development_endpoints(mid):
    """Read only 005's fixed training-side assignments, never old validation outcomes."""
    if type(mid) is not int or mid not in matches("development"):
        raise ValueError("Expected a registered development match")
    ref = _development()["matches"][str(mid)]
    data = _unpack(_endpoint_path(mid), ref["endpoints_sha256"])
    if (
        data["match_id"] != mid
        or data["binding"]["match_id"] != mid
        or data["binding"]["split"] != "development"
    ):
        raise ValueError("Mismatched 005 development endpoint identity")
    return data


def _downloads(root, plan):
    path = root / "download-summary.json"
    summary = read_json(path)
    entries = summary["matches"]
    if (
        file_hash(root / "plan.json") != PLAN
        or summary["schema"] != "carry-clock-download-inventory/1"
        or summary["plan_sha256"] != PLAN
        or summary["sources_sha256"] != plan["sources_sha256"]
        or [e["match_id"] for e in entries] != [r["match_id"] for r in plan["matches"]]
        or any(e["split"] != "validation" or type(e["match_id"]) is not int for e in entries)
        or summary["bytes_by_split"] != {"validation": sum(e["size_bytes"] for e in entries)}
        or digest(summary) != file_hash(path)
    ):
        raise ValueError("Download inventory does not match the sealed 006 plan")
    return summary


def _check_demo(root, plan, entry):
    # Both batches use the same signature, metadata, availability and receipt schema.
    try:
        return attribution._check_demo(root, plan, entry)
    except ValueError as exc:
        raise ValueError(f"Invalid 006 source for {entry['match_id']}") from exc


def _identity():
    return {
        "protocol_sha256": PROTOCOL,
        "plan_sha256": PLAN,
        "code_sha256": version(),
        "capture_sha256": base.capture_version(),
        "contact_sha256": calibration.source_version(),
        "attribution_release_sha256": protocol()["attribution_release_sha256"],
    }


def binding(root):
    report = _development()
    old = report["binding"]
    # Also locks 004's outer-fold offsets, 002/003 releases and native evidence.
    if digest(calibration.load(calibration.ROOT)) != old["calibration_release_sha256"]:
        raise ValueError("Changed 004 development release")
    for mid, game in report["matches"].items():
        if file_hash(_endpoint_path(mid)) != game["endpoints_sha256"]:
            raise ValueError(f"Changed 005 development endpoints for {mid}")
    plan = _plan()
    summary = _downloads(root, plan)
    for entry in summary["matches"]:
        _check_demo(root, plan, entry)
    return {
        **_identity(),
        **{
            k: old[k]
            for k in (
                "capabilities_sha256",
                "v6_release_sha256",
                "prior_release_sha256",
                "calibration_release_sha256",
                "development",
            )
        },
        "download_sha256": digest(summary),
        "validation_ids": sorted(r["match_id"] for r in plan["matches"]),
    }


def save(root, report):
    current = binding(root)
    if (
        report["schema"] != "carry-clock-evaluation/1"
        or report["split"] != "development"
        or report["frozen_sha256"] is not None
        or report["binding"] != current
        or report["receipts"] != current["development"]
        or set(report["matches"]) != set(current["development"])
    ):
        raise ValueError("Incomplete or inconsistent 006 development report")
    release = {
        "schema": "carry-clock-freeze/1",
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
        result["schema"] != "carry-clock-freeze/1"
        or digest(result) != file_hash(out / "frozen.json")
        or digest(result) != read_json(out / "freeze-receipt.json")["sha256"]
        or result["report_sha256"] != file_hash(out / "development.json")
    ):
        raise ValueError("Changed 006 development report or freeze receipt")
    return result


def load(root):
    result = _release(root)
    if result["binding"] != binding(root):
        raise ValueError("Changed cohort, program or evidence after 006 freeze")
    return result


def _validation_inputs(root, freeze):
    """Per-game checks between full pre/post batch checks of development and all demos."""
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
        raise ValueError("Incorrect 006 freeze or changed validation inputs")
    return plan, summary


def _required(entry, freeze):
    return {**attribution._required(entry, freeze), "protocol_sha256": PROTOCOL}


def archive(root, mid, freeze):
    plan, summary = _validation_inputs(root, freeze)
    entries = [e for e in summary["matches"] if e["match_id"] == mid]
    if type(mid) is not int or len(entries) != 1:
        raise ValueError("Unregistered 006 validation archive")
    demo = _check_demo(root, plan, entries[0])
    return demo, root / "evidence/validation" / f"{mid}.json.zst", _required(entries[0], freeze)


def _receipt(path, required):
    row = read_json(path)
    if (
        row["protocol_sha256"] != PROTOCOL
        or row["binding"] != required
        or row["contact_version"] != calibration.source_version()
    ):
        raise ValueError("Mismatched 006 capture receipt")
    return row


def read_game(root, mid, freeze):
    if freeze is None:
        if type(mid) is not int or mid not in matches("development"):
            raise ValueError("Expected a registered development match")
        return calibration.read_game(calibration.ROOT, mid, None)
    _, lane_path, required = archive(root, mid, freeze)
    contact, path = calibration.paths(root, "validation", mid)
    row = _receipt(path, required)
    lane = prior.read_capture(lane_path, row["lane_sha256"], required)
    native = _unpack(contact, row["contact_sha256"])
    calibration.verify_native(native, lane, required)
    return lane, native


def inventory(root, split):
    if split == "development":
        return calibration.inventory(calibration.ROOT, split)
    if split != "validation":
        raise ValueError("Unknown 006 split")
    freeze = digest(_release(root))
    _, summary = _validation_inputs(root, freeze)
    records = {}
    for entry in summary["matches"]:
        mid = entry["match_id"]
        native, path = calibration.paths(root, split, mid)
        lane = native.parent / f"{mid}.json.zst"
        row = _receipt(path, _required(entry, freeze))
        if file_hash(native) != row["contact_sha256"] or file_hash(lane) != row["lane_sha256"]:
            raise ValueError("Capture content does not match the 006 receipt")
        records[str(mid)] = file_hash(path)
    return records
