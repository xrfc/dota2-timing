"""Publish a new source-ID projection without changing frozen parser outputs."""

import json
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import is_holdout
from dota_items.data.daynight_source import project_daynight_source
from dota_items.data.daynight_source_io import make_receipt, read_legacy_source
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.storage import file_hash

ROOT = Path(__file__).resolve().parents[4]


def run(capture_ref, receipt_ref, output):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    pins = EvidencePins()
    capture = read_legacy_source(
        capture_ref,
        receipt_ref,
        pins=pins,
        repository_root=ROOT,
        match_allowed=lambda mid: not is_holdout(mid),
    )
    result = project_daynight_source(capture)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".daynight-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        path = staging / "daynight.json"
        path.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
        receipt = make_receipt(
            capture_ref, receipt_ref, {"sha256": file_hash(path)}, pins.inventory
        )
        (staging / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        pins.verify()
        publish_directory(staging, output)
    return {"match_id": result["match_id"], "counts": result["counts"]}
