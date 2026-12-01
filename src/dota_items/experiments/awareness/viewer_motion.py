"""Audit projectile motion against registered, previously verified viewer segments."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import is_holdout
from dota_items.data.map_capture_environment import prepare_capture_environment
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.projectile_entity_anchor import compare_entity_anchors
from dota_items.data.viewer_motion import compare_motion
from dota_items.data.viewer_wire_io import read_viewer_capture
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.viewer_projectile_motion import scan_projectile_motion
from dota_items.storage import file_hash

ROOT = Path(__file__).resolve().parents[4]
# Exact independent audit registered in PR #59, including output AND receipt pins.
LIFECYCLE_COMMIT = "cc5dacc1f8ec870b4f5e9a0a5c477fed1bd1bf50"
AUDIT_SHA = "071b1cfe48f773c2e9369b38013f3fe0aa0b6aab04e040ff8267f62666eeeb34"
HISTORICAL_PRODUCERS = (
    "src/dota_items/data/viewer_lifecycle.py",
    "src/dota_items/data/viewer_lifecycle_io.py",
    "src/dota_items/experiments/awareness/viewer_lifecycle.py",
    "scripts/build_viewer_lifecycle.py",
)
PRODUCERS = (
    "src/dota_items/data/projectile_entity_anchor.py",
    "src/dota_items/data/viewer_motion.py",
    "src/dota_items/sources/viewer_projectile_motion.py",
    "src/dota_items/experiments/awareness/viewer_motion.py",
    "scripts/audit_viewer_motion.py",
)


def _historical_sources(expected):
    verified = {}
    for name in HISTORICAL_PRODUCERS:
        contents = subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "blob", f"{LIFECYCLE_COMMIT}:{name}"],
            cwd=ROOT,
        )
        digest = hashlib.sha256(contents).hexdigest()
        if expected.get(str(ROOT / name)) != digest:
            raise ValueError("Historical lifecycle producer mismatch")
        verified[name] = digest
    return verified


def _read_sources(match_id, pins):
    registration = pins.read(pins.track(ROOT / "docs/acceptance/viewer-wire-20261127.json"))
    wire_refs = [r["receipt"] for r in registration["captures"] if r["match_id"] == match_id]
    if len(wire_refs) != 1 or is_holdout(match_id):
        raise ValueError("Match outside registered engineering sources")

    audit = pins.read(
        {
            "path": str(ROOT / "reports/viewer-lifecycle-20261130/independent-audit.json"),
            "sha256": AUDIT_SHA,
        }
    )
    (record,) = (r for r in audit["matches"] if r["match_id"] == match_id)
    lifecycle_receipt = pins.read(record["receipt"])
    if lifecycle_receipt["capture_receipt"] != wire_refs[0]:
        raise ValueError("Lifecycle and wire inputs differ")
    wire_receipt = pins.read(wire_refs[0])
    wire = read_viewer_capture(
        lifecycle_receipt["capture"],
        wire_refs[0],
        pins=pins,
        repository_root=ROOT,
        match_allowed=lambda mid: mid == match_id and not is_holdout(mid),
    )
    if wire["patch"] != "7.42" or wire["game_build"] != 6993:
        raise ValueError("Unsupported viewer motion build")

    # Four producer files live at their original Git revision. Every other
    # source in this particular archived receipt must still verify on disk.
    historical = _historical_sources(lifecycle_receipt["used_files"])
    historical_paths = {str(ROOT / p) for p in historical}
    for path, digest in lifecycle_receipt["used_files"].items():
        if path not in historical_paths:
            pins.add({"path": path, "sha256": digest})
    if lifecycle_receipt["output_sha256"] != {"lifecycle.json": record["output"]["sha256"]}:
        raise ValueError("Lifecycle output pin differs")
    lifecycle = pins.read(record["output"])
    horizon = lifecycle["capture_horizon"]
    if (
        any(lifecycle[k] != wire[k] for k in ("match_id", "patch", "game_build"))
        or horizon["packet_ordinal"] != wire["terminal_packet_ordinal"]
        or horizon["tick"] != wire["post_game_tick"]
    ):
        raise ValueError("Lifecycle identity or horizon differs")
    return wire, wire_receipt, lifecycle, record, historical


def _scan(wire, receipt, pins, scratch):
    runtime_spec = pins.read(receipt["anchor"]["receipt"])["spec"]
    _, _, _, archive, compat, files, _ = prepare_capture_environment(
        Path(runtime_spec["path"]),
        pins,
        match_allowed=lambda mid: mid == wire["match_id"] and not is_holdout(mid),
    )
    private = scratch / "parser"
    for name, digest in files.items():
        target = private / "gem" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(compat / "gem" / name, target)
        if file_hash(target) != digest:
            raise ValueError("Private parser source mismatch")

    sys.path.insert(0, str(private))
    try:
        with prepared_demo(archive, scratch) as demo:
            if file_hash(demo) != receipt["demo_sha256"]:
                raise ValueError("Original replay digest mismatch")
            rows = scan_projectile_motion(
                demo,
                match_id=wire["match_id"],
                game_build=wire["game_build"],
                terminal_packet=wire["terminal_packet_ordinal"],
                post_game_tick=wire["post_game_tick"],
            )
            if file_hash(demo) != receipt["demo_sha256"]:
                raise ValueError("Replay changed during scan")
        for name, module in sys.modules.copy().items():
            if name == "gem" or name.startswith("gem."):
                path = Path(module.__file__).resolve()
                rel = path.relative_to(private / "gem").as_posix()
                if files.get(rel) != file_hash(path):
                    raise ValueError("Imported parser file differs")
        return rows
    finally:
        sys.path.remove(str(private))


def run(match_id, output):
    if type(match_id) is not int or match_id <= 0:
        raise ValueError("Positive integer match ID required")
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    if any(name == "gem" or name.startswith("gem.") for name in sys.modules):
        raise ValueError("Fresh process required")
    pins = EvidencePins()
    wire, receipt, lifecycle, record, historical = _read_sources(match_id, pins)
    for name in PRODUCERS:
        pins.track(ROOT / name)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".viewer-motion-") as tmp:
        scratch = Path(tmp)
        projectiles = _scan(wire, receipt, pins, scratch)
        result = compare_motion(lifecycle, projectiles)
        visibility = pins.read(receipt["anchor"]["capture"])
        if any(
            visibility[k] != wire[k] for k in ("match_id", "patch", "game_build", "post_game_tick")
        ):
            raise ValueError("Projectile and hero capture identity mismatch")
        result["entity_anchors"] = compare_entity_anchors(projectiles, visibility)
        staging = scratch / "result"
        staging.mkdir()
        path = staging / "motion.json"
        path.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
        output_hashes = {path.name: file_hash(path)}
        manifest = dict(
            schema="viewer-motion-receipt/1",
            match_id=match_id,
            patch=wire["patch"],
            game_build=wire["game_build"],
            demo_sha256=receipt["demo_sha256"],
            lifecycle=record["output"],
            lifecycle_receipt=record["receipt"],
            historical_commit=LIFECYCLE_COMMIT,
            historical_producers=historical,
            used_files=pins.inventory,
            output_sha256=output_hashes,
            training_allowed=False,
            action_review_allowed=False,
        )
        (staging / "receipt.json").write_text(json.dumps(manifest, indent=2) + "\n")
        pins.verify()
        publish_directory(staging, output)
    return {
        "match_id": match_id,
        "projectile_creates": len(projectiles),
        "output_sha256": output_hashes,
    }
