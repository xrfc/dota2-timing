"""Publish a per-match retrospective viewer geometry diagnostic."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import is_holdout
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.viewer_grid import compare_grid
from dota_items.data.viewer_membership import project_membership
from dota_items.data.viewer_wire_io import read_viewer_capture
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.viewer_projectiles import scan_projectiles
from dota_items.storage import file_hash

ROOT = Path(__file__).resolve().parents[4]
REGISTRATION = "docs/acceptance/viewer-wire-20261127.json"
PRODUCERS = (
    "scripts/audit_viewer_grid.py",
    "src/dota_items/experiments/awareness/viewer_grid.py",
    "src/dota_items/data/viewer_grid.py",
    "src/dota_items/data/viewer_membership.py",
    "src/dota_items/sources/viewer_projectiles.py",
)


def _scan(receipt, capture, pins, temporary):
    # Exactly the .py/.json resources already checked by the wire reader. Import
    # in a fresh CLI process, from a private copy without stale bytecode.
    manifest = pins.read(receipt["manifest"])
    anchor_receipt = pins.read(receipt["anchor"]["receipt"])
    compat = Path(pins.read(anchor_receipt["spec"])["compat"])
    archive_refs = [
        ref
        for ref in manifest["identity"]["source_references"]
        if ref["path"].endswith((".dem", ".dem.zst", ".dem.bz2", ".dem.zip"))
    ]
    if (
        len(archive_refs) != 1
        or receipt["used_files"].get(archive_refs[0]["path"]) != archive_refs[0]["sha256"]
    ):
        raise ValueError("Expected one pinned replay archive")
    private = temporary / "parser"
    for name, digest in receipt["used_files"].items():
        source = Path(name)
        if source.is_relative_to(compat / "gem") and source.suffix in (".py", ".json"):
            target = private / source.relative_to(compat)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if file_hash(target) != digest:
                raise ValueError("Private parser digest mismatch")
    if not (private / "gem/__init__.py").is_file():
        raise ValueError("Pinned parser missing")
    sys.path.insert(0, str(private))
    try:
        with prepared_demo(Path(archive_refs[0]["path"]), temporary) as demo:
            if file_hash(demo) != receipt["demo_sha256"]:
                raise ValueError("Decompressed replay digest mismatch")
            rows = scan_projectiles(
                demo,
                match_id=capture["match_id"],
                game_build=capture["game_build"],
                terminal_packet=capture["terminal_packet_ordinal"],
                post_game_tick=capture["post_game_tick"],
            )
            if file_hash(demo) != receipt["demo_sha256"]:
                raise ValueError("Replay changed during scan")
        for name, module in sys.modules.copy().items():
            if name == "gem" or name.startswith("gem."):
                path = Path(module.__file__).resolve()
                if not path.is_relative_to(private):
                    raise ValueError("Unpinned parser import")
                original = compat / path.relative_to(private)
                if receipt["used_files"].get(str(original)) != file_hash(path):
                    raise ValueError("Unregistered parser import")
        return rows
    finally:
        sys.path.remove(str(private))


def run(match_id, output):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    if any(name == "gem" or name.startswith("gem.") for name in sys.modules):
        raise ValueError("Fresh process required")
    pins = EvidencePins()
    registry = pins.read(pins.track(ROOT / REGISTRATION))
    refs = [row["receipt"] for row in registry["captures"] if row["match_id"] == match_id]
    if len(refs) != 1 or is_holdout(match_id):
        raise ValueError("Match outside engineering registration")
    receipt_ref = refs[0]
    receipt = pins.read(receipt_ref)
    capture_ref = {
        "path": str(Path(receipt_ref["path"]).with_name("capture.json")),
        "sha256": receipt["output_sha256"]["capture.json"],
    }
    capture = read_viewer_capture(
        capture_ref,
        receipt_ref,
        pins=pins,
        repository_root=ROOT,
        match_allowed=lambda mid: mid == match_id and not is_holdout(mid),
    )
    visibility = pins.read(receipt["anchor"]["capture"])
    identity = {key: capture[key] for key in ("match_id", "patch", "game_build", "post_game_tick")}
    if identity["patch"] != "7.42" or identity["game_build"] != 6993:
        raise ValueError("Unsupported viewer geometry build")
    for name in PRODUCERS:
        pins.track(ROOT / name)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".viewer-grid-") as tmp:
        tmp = Path(tmp)
        projectiles = _scan(receipt, capture, pins, tmp)
        result = compare_grid({**project_membership(capture), **identity}, visibility, projectiles)
        staging = tmp / "result"
        staging.mkdir()
        path = staging / "grid.json"
        path.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
        record = dict(
            schema="viewer-grid-receipt/1",
            **identity,
            wire_receipt=receipt_ref,
            demo_sha256=receipt["demo_sha256"],
            used_files=pins.inventory,
            output_sha256={"grid.json": file_hash(path)},
            action_review_allowed=False,
            training_allowed=False,
        )
        (staging / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
        pins.verify()
        publish_directory(staging, output)
    return {k: result[k] for k in ("match_id", "hero_counts", "projectile_counts")}
