"""Publish new protocol lifecycle evidence under the existing engineering-only scope."""

import json
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import is_holdout
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.viewer_lifecycle import project_lifecycle
from dota_items.data.viewer_lifecycle_io import read_inputs, receipt_for
from dota_items.storage import file_hash

ROOT = Path(__file__).resolve().parents[4]


def run(capture_ref, receipt_ref, output):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    pins = EvidencePins()
    capture = read_inputs(
        capture_ref,
        receipt_ref,
        pins=pins,
        repository_root=ROOT,
        match_allowed=lambda mid: not is_holdout(mid),
    )
    result = project_lifecycle(capture)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".viewer-lifecycle-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        path = staging / "lifecycle.json"
        path.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
        receipt = receipt_for(capture_ref, receipt_ref, file_hash(path), pins.inventory)
        (staging / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        pins.verify()
        publish_directory(staging, output)
    return {"match_id": result["match_id"], "counts": result["counts"]}
