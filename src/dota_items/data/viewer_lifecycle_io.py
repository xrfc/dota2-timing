"""Strict source closure for protocol lifecycle derivations from frozen wire evidence."""

import json
from pathlib import Path

from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.viewer_lifecycle import project_lifecycle
from dota_items.data.viewer_wire_io import read_viewer_capture

PRODUCER_FILES = (
    "src/dota_items/data/viewer_membership.py",
    "src/dota_items/data/viewer_lifecycle.py",
    "src/dota_items/data/viewer_lifecycle_io.py",
    "src/dota_items/experiments/awareness/viewer_lifecycle.py",
    "scripts/build_viewer_lifecycle.py",
)


def read_inputs(capture_ref, receipt_ref, *, pins, repository_root, match_allowed):
    capture = read_viewer_capture(
        capture_ref,
        receipt_ref,
        pins=pins,
        repository_root=repository_root,
        match_allowed=match_allowed,
    )
    for name in PRODUCER_FILES:
        pins.track(Path(repository_root) / name)
    return capture


def receipt_for(capture_ref, receipt_ref, digest, inventory):
    return {
        "schema": "viewer-protocol-lifecycle-receipt/1",
        "capture": capture_ref,
        "capture_receipt": receipt_ref,
        "used_files": inventory,
        "output_sha256": {"lifecycle.json": digest},
        "derivation": "completed-packet-membership-with-raw-reset-boundaries/1",
        "training_allowed": False,
        "action_review_allowed": False,
    }


def read_lifecycle(output_ref, receipt_ref, *, pins, repository_root, match_allowed):
    receipt = pins.read(receipt_ref)
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema") != "viewer-protocol-lifecycle-receipt/1"
    ):
        raise ValueError("Invalid lifecycle receipt")
    inputs = EvidencePins()
    capture = read_inputs(
        receipt["capture"],
        receipt["capture_receipt"],
        pins=inputs,
        repository_root=repository_root,
        match_allowed=match_allowed,
    )
    expected = receipt_for(
        receipt["capture"], receipt["capture_receipt"], output_ref["sha256"], inputs.inventory
    )
    if json.dumps(receipt, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Lifecycle producer/derivation mismatch")
    doc = pins.read(output_ref)
    if json.dumps(doc, sort_keys=True) != json.dumps(project_lifecycle(capture), sort_keys=True):
        raise ValueError("Lifecycle body differs from registered derivation")
    for path, digest in inputs.inventory.items():
        pins.add({"path": path, "sha256": digest})
    pins.verify()
    return doc
