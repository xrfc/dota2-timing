"""Provenance for the third carry study. Keep the frozen V1–V6 workflow unchanged."""

import json
from pathlib import Path

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_cohort as base
from dota_items.workflow.replay_collection import write_new

PLAN = "13c72050c39ca1790b68458d8b7ac59403d4b9f668f6db3a118dd5745f915670"
PROTOCOL = "7fb8091c6e56b132d72d43346831647be23c7a8f29e4453bce47c1536d771948"
ROOT = base.REPO / "data/carry-followup-003"


def protocol():
    return base.registered("carry-followup-protocol-003.json", PROTOCOL)


def matches(split):
    if split == "development":
        return base.matches(split)
    if split != "validation":
        raise ValueError("Unknown follow-up partition")
    rows = base.registered(protocol()["plan"], PLAN)["matches"]
    ids = [r["match_id"] for r in rows]
    previous = set().union(*(base.matches(s) for s in ("engineering", "development", "validation")))
    if (
        len(ids) != 20
        or len(set(ids)) != len(ids)
        or previous.intersection(ids)
        or any(r["split"] != split or is_holdout(r["match_id"]) for r in rows)
    ):
        raise ValueError("Unexpected or overlapping follow-up cohort")
    return ids


def baseline():
    spec = protocol()
    frozen = base.frozen_model(base.ROOT)
    if (
        file_hash(base.ROOT / "experiment/frozen.json") != spec["base_frozen_sha256"]
        or frozen["model"]["model_sha256"] != spec["base_model_sha256"]
    ):
        raise ValueError("Expected the original frozen 002 model")
    return frozen


def version():
    files = [
        "scripts/carry_followup.py",
        "src/dota_items/workflow/carry_followup.py",
        "src/dota_items/data/carry_arrival.py",
        "src/dota_items/data/carry_hp_change.py",
        "src/dota_items/data/carry_cumulative.py",
        "src/dota_items/data/carry_comparison.py",
    ]
    return digest({name: file_hash(base.REPO / name) for name in files})


def binding():
    frozen = baseline()
    return {
        "plan_sha256": PLAN,
        "protocol_sha256": PROTOCOL,
        "model_version": version(),
        "capture_version": frozen["capture_version"],
        "base_model_version": frozen["model_version"],
        "base_frozen_sha256": protocol()["base_frozen_sha256"],
        "development_evidence": frozen["development_evidence"],
        "validation_ids": sorted(matches("validation")),
    }


def save(root, report, parameters):
    ids = sorted(matches("development"))
    if (
        report["binding"] != binding()
        or parameters["hp_change"]["development_ids"] != ids
        or parameters["arrival"]["train_ids"] != ids
        or set(parameters) != {"hp_change", "arrival"}
    ):
        raise ValueError("Incorrect sources or training IDs before freeze")
    out = root / "experiment"
    write_new(out / "development.json", report)
    frozen = {
        "schema": "carry-followup-models/1",
        "binding": report["binding"],
        "development_sha256": file_hash(out / "development.json"),
        **parameters,
    }
    write_new(out / "frozen.json", frozen)
    write_new(out / "freeze-receipt.json", {"sha256": digest(frozen)})
    return load(root)


def load(root):
    out = root / "experiment"
    frozen = read_json(out / "frozen.json")
    ids = sorted(matches("development"))
    if (
        frozen["schema"] != "carry-followup-models/1"
        or frozen["binding"] != binding()
        or frozen["hp_change"]["development_ids"] != ids
        or frozen["arrival"]["train_ids"] != ids
        or frozen["development_sha256"] != file_hash(out / "development.json")
        or digest(frozen) != read_json(out / "freeze-receipt.json")["sha256"]
    ):
        raise ValueError("Changed parameters, code, partitions or evidence after freeze")
    return frozen


def pack(path, value):
    import zstandard

    raw = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    write_new(path, zstandard.ZstdCompressor(level=3).compress(raw), raw=True)
    return file_hash(path)


def archive(root, mid, freeze):
    """Resolve the registered archive and its expected capture binding."""
    if freeze is None:
        demo, receipt = base.sources("development", mid, base.ROOT)
        out = base.evidence_path(base.ROOT, "development", mid)
    else:
        if mid not in matches("validation") or file_hash(root / "plan.json") != PLAN:
            raise ValueError("Not a registered validation archive")
        demo = root / "demos" / f"{mid}.dem.bz2"
        out = root / "evidence" / f"{mid}.json.zst"
        receipt_path = root / "downloads" / f"{mid}.json"
        receipt = read_json(receipt_path)
        meta = root / "metadata" / f"{mid}.json"
        inventory = read_json(root / "download-summary.json")
        entry = [r for r in inventory["matches"] if r["match_id"] == mid]
        if (
            inventory["plan_sha256"] != PLAN
            or len(entry) != 1
            or entry[0]["archive_sha256"] != receipt["sha256"]
            or entry[0]["receipt_sha256"] != file_hash(receipt_path)
            or file_hash(demo) != receipt["sha256"]
            or file_hash(meta) != receipt["metadata_sha256"]
            or read_json(meta)["match_id"] != mid
            or receipt["match_id"] != mid
        ):
            raise ValueError(f"Invalid validation source identity for {mid}")
    required = {
        "match_id": mid,
        "split": "development" if freeze is None else "validation",
        "capture_version": base.capture_version(),
        "archive_sha256": receipt["sha256"],
        "protocol_sha256": base.PROTOCOL if freeze is None else PROTOCOL,
        "frozen_model_sha256": freeze,
    }
    return demo, out, required


def read_capture(path: Path, expected, required):
    import zstandard

    if file_hash(path) != expected:
        raise ValueError("Changed evidence since capture")
    data = json.loads(zstandard.ZstdDecompressor().decompress(path.read_bytes()))
    if (
        data["schema"] != "carry-lane-evidence/1"
        or data["binding"] != required
        or data["identity"]["match_id"] != required["match_id"]
    ):
        raise ValueError("Capture identity or model binding mismatch")
    return data
