"""Keep the engineering replays, development folds and sealed matches disjoint."""

import json
from pathlib import Path

from dota_items.storage import digest, file_hash, read_json

REPO = Path(__file__).resolve().parents[3]
REGISTRY = REPO / "configs/replay"
PLAN = "35e1cd6fdc35160df79a22f58b31425c793d7d2b24f7e24410a9a6760b5d040e"
PROTOCOL = "3c5f82894f670b04808d392897d1f2366ec55669ac8f7ea4d1c3848d8074669f"
PILOT = "e9dc251a2f989d098eddaa901c814e733c0b0fb6a26b1b15202917fb39970644"
ROOT = REPO / "data/carry-timing-002"


def registered(name, sha):
    path = REGISTRY / name
    if file_hash(path) != sha:
        raise ValueError(f"Changed experiment registration: {name}")
    return read_json(path)


def protocol():
    return registered("carry-timing-protocol-002.json", PROTOCOL)


def matches(split):
    if split == "engineering":
        old = registered("launch-creep-survival-v1.json", PILOT)
        return old["development_ids"] + old["validation_ids"]
    if split not in ("development", "validation"):
        raise ValueError("Invalid cohort")
    rows = registered("carry-timing-plan-002.json", PLAN)["matches"]
    return [row["match_id"] for row in rows if row["split"] == split]


def sources(split, mid, root):
    if mid not in matches(split):
        raise ValueError(f"Match {mid} outside registered {split} cohort")
    batch = root if split != "engineering" else root.parent / "projectile-calibration-001"
    if split != "engineering" and file_hash(batch / "plan.json") != PLAN:
        raise ValueError("Acquired cohort differs from the registration")
    receipt = read_json(batch / "downloads" / f"{mid}.json")
    demo = batch / "demos" / f"{mid}.dem.bz2"
    meta = batch / "metadata" / f"{mid}.json"
    if (
        receipt["match_id"] != mid
        or file_hash(demo) != receipt["sha256"]
        or file_hash(meta) != receipt["metadata_sha256"]
        or read_json(meta)["match_id"] != mid
    ):
        raise ValueError(f"Source identity mismatch for {mid}")
    return demo, receipt


def capture_version():
    files = [
        "sources/carry_lane.py",
        "sources/carry_attacks.py",
        "sources/carry_credit.py",
        "sources/carry_heroes.py",
        "sources/gem_capture_v3.py",
        "sources/gem_camp_evidence.py",
        "sources/gem_replay.py",
        "sources/review_study_clock.py",
        "sources/projectile_flights.py",
    ]
    return digest({f: file_hash(REPO / "src/dota_items" / f) for f in files})


def model_version():
    files = [
        "src/dota_items/data/carry_timing_models.py",
        "src/dota_items/data/carry_timing.py",
        "src/dota_items/data/carry_outcomes.py",
        "src/dota_items/workflow/carry_cohort.py",
        "scripts/evaluate_carry_timing.py",
    ]
    return digest({f: file_hash(REPO / f) for f in files})


def frozen_model(root):
    path = root / "experiment/frozen.json"
    bound = json.loads(path.read_bytes())
    if (
        bound["plan_sha256"] != PLAN
        or bound["protocol_sha256"] != PROTOCOL
        or bound["capture_version"] != capture_version()
        or bound["model_version"] != model_version()
        or bound["model"]["development_ids"] != sorted(matches("development"))
        or bound["report_sha256"] != file_hash(root / "experiment/development.json")
        or bound["development_evidence"] != evidence_hashes(root, "development")
    ):
        raise ValueError("Frozen parameters or development evidence differ")
    if digest(bound) != read_json(root / "experiment/freeze-receipt.json")["sha256"]:
        raise ValueError("Model or release record changed after freeze")
    return bound


def evidence_path(root, split, mid):
    return root / "evidence" / capture_version() / split / f"{mid}.json.zst"


def evidence_hashes(root, split):
    return {str(mid): file_hash(evidence_path(root, split, mid)) for mid in matches(split)}
