"""Registered legacy-input migration to new day/night source evidence only."""

import json
from copy import deepcopy
from pathlib import Path

from dota_items.data.daynight_source import project_daynight_source
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.patch_evidence_io import read_evidence_capture

REGISTERED_RECEIPTS = {
    9103393259: "270a3d5a715e792721a69e7b35532d210a61c6f4db8100cde1aab44bde7f27a2",
    9103393854: "2fbd60ef3431e0d7519f71510e831df572c15dd847b5c41652c13f8cff169e0d",
    9103395615: "d5563ed6e2373207164fb7908b1edf68aa510ec63f9e5e679e4336cdadf24842",
    9103406291: "24e3cfa0a8195a62feea33a57c4d05624a90369dead0deba7cb2b42d534072f9",
    9103406692: "49664b0c3b50321656236fd1e090fc5d45826a07587b5744321350ccf8427773",
    9103406760: "7776a8b3c64f49d7c3ebee2832704677ddaf6c4235cfebbbca4592753ab18fbc",
    9103407326: "9bd4f9598f8c67cfc69fd90498438283faf17f112f6cfe22ce2c77a2a3fe0c18",
    9103408009: "c520faf8451fa0284690a268d8f78b3f8e237e80aba3206b715b8d7cb79aae1c",
}
LEGACY_DECODERS = {
    "schema/field_decoder/type_resolver.py": (
        "98e12772ae5f2cecdaf5160950c2c5e4bc02e82d32b898547460da212356968d"
    ),
    "schema/field_decoder/scalar_codecs.py": (
        "1a561887e08a9535f9d75eb91b39a16364a124885c1c9e7ba57f75778ccc405e"
    ),
}
MIGRATION = {
    "id": "legacy-daynight-hero-id/1",
    "mode": "new-derived-output-only",
    "input_schema": "map-vision-evidence/1",
    "output_schema": "daynight-source-evidence/1",
    "field": "m_pGameRules.m_nTemporaryDayNightSource",
    "from": "legacy-default-varuint32",
    "to": "signed-zigzag-int32",
    "old_output_relabeling_allowed": False,
    "global_parser_changed": False,
}
PRODUCER_FILES = (
    "src/dota_items/data/daynight_source.py",
    "src/dota_items/data/daynight_source_io.py",
    "src/dota_items/experiments/__init__.py",
    "src/dota_items/experiments/awareness/__init__.py",
    "src/dota_items/experiments/awareness/daynight_source.py",
    "scripts/build_daynight_source.py",
)


def read_legacy_source(capture_ref, receipt_ref, *, pins, repository_root, match_allowed):
    root = Path(repository_root).resolve()
    matches = [
        mid
        for mid, digest in REGISTERED_RECEIPTS.items()
        if receipt_ref
        == {
            "path": str(root / f"reports/patch742-evidence-20261127/vision-r1/{mid}/receipt.json"),
            "sha256": digest,
        }
    ]
    if len(matches) != 1:
        raise ValueError("Unregistered legacy day/night receipt")
    mid = matches[0]
    old = pins.read(receipt_ref)
    if (
        type(old.get("match_id")) is not int
        or old["match_id"] != mid
        or old.get("kind") != "vision"
        or capture_ref
        != {
            "path": str(Path(receipt_ref["path"]).with_name("capture.json")),
            "sha256": old.get("output_sha256", {}).get("capture.json"),
        }
    ):
        raise ValueError("Legacy day/night identity/output mismatch")
    compat = root / "data/replay-pilot-2026-10-22/compat-v1/gem"
    if any(
        old.get("used_files", {}).get(str(compat / name)) != digest
        for name, digest in LEGACY_DECODERS.items()
    ):
        raise ValueError("Unregistered legacy HeroID decoder")

    def permitted(actual):
        if type(actual) is not int or actual != mid:
            raise ValueError("Legacy day/night real match identity mismatch")
        return match_allowed(actual)

    capture = read_evidence_capture(
        capture_ref, receipt_ref, pins=pins, repository_root=root, match_allowed=permitted
    )
    if type(capture.get("match_id")) is not int or capture["match_id"] != mid:
        raise ValueError("Legacy day/night capture identity mismatch")
    for name in PRODUCER_FILES:
        pins.track(root / name)
    return capture


def make_receipt(capture_ref, receipt_ref, output_ref, inventory):
    return {
        "schema": "daynight-source-receipt/1",
        "migration": deepcopy(MIGRATION),
        "capture": capture_ref,
        "capture_receipt": receipt_ref,
        "used_files": inventory,
        "output_sha256": {"daynight.json": output_ref["sha256"]},
        "training_allowed": False,
        "action_review_allowed": False,
    }


def read_daynight_source(output_ref, receipt_ref, *, pins, repository_root, match_allowed):
    receipt = pins.read(receipt_ref)
    if not isinstance(receipt, dict) or receipt.get("schema") != "daynight-source-receipt/1":
        raise ValueError("Invalid day/night derived receipt")
    # Separate the new receipt itself from its declared producer/input closure.
    inputs = EvidencePins()
    capture = read_legacy_source(
        receipt["capture"],
        receipt["capture_receipt"],
        pins=inputs,
        repository_root=repository_root,
        match_allowed=match_allowed,
    )
    expected = make_receipt(
        receipt["capture"], receipt["capture_receipt"], output_ref, inputs.inventory
    )
    if json.dumps(receipt, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Day/night migration/producer closure mismatch")
    doc = pins.read(output_ref)
    # Exact deterministic re-derivation checks all unchanged identity/time/flag fields.
    if json.dumps(doc, sort_keys=True) != json.dumps(
        project_daynight_source(capture), sort_keys=True
    ):
        raise ValueError("Day/night output differs from registered derivation")
    for path, digest in inputs.inventory.items():
        pins.add({"path": path, "sha256": digest})
    pins.verify()
    return doc
