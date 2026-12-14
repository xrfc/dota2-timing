"""Read native contact messages and reproduce the frozen lane observation stream in one pass."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.sources.carry_contact import capture
from dota_items.storage import digest, file_hash
from dota_items.workflow import carry_calibration as study
from dota_items.workflow import carry_cohort as base
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import collection_lock, write_new


def extract(mid, *, root, freeze, source, expected):
    demo, lane_path, required = study.archive(root, mid, freeze)
    contact, receipt = study.paths(root, required["split"], mid)
    if source != study.source_version():
        raise ValueError("Native capture changed")
    if receipt.exists():
        if freeze is None and file_hash(lane_path) != expected[str(mid)]:
            raise ValueError("Different 002 archive on resume")
        study.read_game(root, mid, freeze)
    else:
        contact.parent.mkdir(exist_ok=True, parents=True)
        lane, native = capture(demo, mid, contact.parent)
        lane["binding"] = required
        native["binding"] = required
        study.verify_native(native, lane, required)
        if (
            file_hash(demo) != required["archive_sha256"]
            or source != study.source_version()
            or base.capture_version() != required["capture_version"]
            or lane["identity"]["match_id"] != mid
        ):
            raise ValueError("Changed source or unexpected embedded match ID")
        if freeze is None:
            import zstandard

            # Compare the canonical uncompressed bytes without rewriting an old archive.
            payload = json.dumps(
                lane, sort_keys=True, allow_nan=False, separators=(",", ":")
            ).encode()
            if file_hash(lane_path) != expected[str(mid)] or (
                payload != zstandard.ZstdDecompressor().decompress(lane_path.read_bytes())
            ):
                raise ValueError(f"Prior observations changed with contact capture for {mid}")
        else:
            prior.pack(lane_path, lane)
        native_sha = prior.pack(contact, native)
        write_new(
            receipt,
            {
                "protocol_sha256": study.PROTOCOL,
                "binding": required,
                "contact_version": source,
                "lane_sha256": file_hash(lane_path),
                "contact_sha256": native_sha,
            },
        )
    print(mid, "verified", file_hash(receipt), flush=True)


def collect(root, split, workers, selected=None):
    allowed = study.matches(split)
    ids = selected if selected is not None else allowed
    if not ids or len(set(ids)) != len(ids) or set(ids) - set(allowed):
        raise ValueError("Expected distinct registered IDs in one partition")
    old, _ = study.original()
    freeze = digest(study.load(root)) if split == "validation" else None
    job = partial(
        extract,
        root=root,
        freeze=freeze,
        source=study.source_version(),
        expected=old["development_evidence"],
    )
    with (
        collection_lock(root / "evidence" / split),
        ProcessPoolExecutor(max_workers=workers) as pool,
    ):
        list(pool.map(job, ids))
        if freeze is not None and digest(study.load(root)) != freeze:
            raise ValueError("Frozen model changed during capture")
        if set(ids) == set(allowed):
            print(split, len(ids), digest(study.inventory(root, split)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("development", "validation"))
    parser.add_argument("--match", type=int, action="append")
    parser.add_argument("--root", type=Path, default=study.ROOT)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    collect(args.root, args.split, args.workers, args.match)


if __name__ == "__main__":
    main()
