"""Publish and strictly reread diagnostic patch deltas without granting compatibility."""

import json
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.patch_source_delta import build_delta
from dota_items.storage import file_hash

PRODUCER_FILES = (
    "src/dota_items/__init__.py",
    "src/dota_items/data/__init__.py",
    "src/dota_items/data/atomic_directory.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/mechanics_candidate.py",
    "src/dota_items/data/patch_source_delta.py",
    "src/dota_items/data/patch_source_delta_io.py",
    "src/dota_items/storage.py",
    "scripts/build_patch_source_delta.py",
)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _build(spec_ref, repository_root):
    source = EvidencePins()
    spec = source.read(spec_ref)
    doc, pins, candidate = build_delta(spec, repository_root=repository_root)
    for path, digest in source.inventory.items():
        pins.add({"path": path, "sha256": digest})
    for name in PRODUCER_FILES:
        pins.track(Path(repository_root) / name)
    return doc, pins, candidate


def _receipt(spec_ref, doc, output_sha256, inventory):
    return {
        "schema": "patch-source-delta-receipt/1",
        "target_patch": doc["target_patch"],
        "spec": spec_ref,
        "used_files": inventory,
        "output_sha256": {"delta.json": output_sha256},
        "purpose": "source_inspection",
        "mechanics_admission": False,
        "action_review": False,
        "training": False,
    }


def publish_delta(spec_ref, output, *, repository_root):
    """Publish into a new directory only after all input inventories pass again."""
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    doc, pins, candidate = _build(spec_ref, repository_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".patch-delta-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        path = staging / "delta.json"
        path.write_text(_canonical(doc) + "\n", encoding="utf-8")
        receipt = _receipt(spec_ref, doc, file_hash(path), pins.inventory)
        (staging / "receipt.json").write_text(_canonical(receipt) + "\n", encoding="utf-8")
        candidate.verify_unchanged()
        pins.verify()
        publish_directory(staging, output)
    return {
        "target_patch": doc["target_patch"],
        "output": str(output),
        "purpose": "source_inspection",
    }


def read_delta(
    output_ref, receipt_ref, *, target_patch, repository_root, purpose="source_inspection"
):
    """Rebuild from pinned inputs and compare every field, including producer closure."""
    if purpose != "source_inspection":
        raise ValueError("Patch source deltas cannot admit mechanics, action review or training")
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if not isinstance(receipt, dict) or receipt.get("schema") != "patch-source-delta-receipt/1":
        raise ValueError("Invalid patch source delta receipt")
    if receipt.get("target_patch") != target_patch:
        raise ValueError("Exact target patch mismatch")
    doc, pins, candidate = _build(receipt.get("spec"), repository_root)
    expected = _receipt(receipt["spec"], doc, output_ref["sha256"], pins.inventory)
    if _canonical(receipt) != _canonical(expected):
        raise ValueError("Patch source delta receipt or producer closure mismatch")
    actual = outer.read(output_ref)
    if _canonical(actual) != _canonical(doc):
        raise ValueError("Patch source delta differs from deterministic reconstruction")
    candidate.verify_unchanged()
    pins.verify()
    outer.verify()
    return actual
