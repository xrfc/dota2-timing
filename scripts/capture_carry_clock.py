"""Decode only registered 006 validation games after freezing the clock comparison."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.sources.carry_contact import capture
from dota_items.storage import digest, file_hash
from dota_items.workflow import carry_calibration as calibration
from dota_items.workflow import carry_clock as study
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import collection_lock, write_new


def extract(mid, *, root, freeze):
    demo, lane_path, required = study.archive(root, mid, freeze)
    contact, receipt = calibration.paths(root, "validation", mid)
    if receipt.exists():
        study.read_game(root, mid, freeze)
    else:
        contact.parent.mkdir(exist_ok=True, parents=True)
        lane, native = capture(demo, mid, contact.parent)
        lane["binding"] = required
        native["binding"] = required
        calibration.verify_native(native, lane, required)
        if (
            lane["schema"] != "carry-lane-evidence/1"
            or type(lane["identity"]["match_id"]) is not int
            or lane["identity"]["match_id"] != mid
            or study.archive(root, mid, freeze) != (demo, lane_path, required)
        ):
            raise ValueError("Changed 006 source or mismatched embedded match identity")
        # Receipt last. If interrupted after either write, only byte-identical
        # captures are permitted to complete this match on restart.
        write_new(
            receipt,
            {
                "protocol_sha256": study.PROTOCOL,
                "binding": required,
                "contact_version": native["extractor_sha256"],
                "lane_sha256": prior.pack(lane_path, lane),
                "contact_sha256": prior.pack(contact, native),
            },
        )
    print(mid, "verified", file_hash(receipt), flush=True)


def collect(root, split, workers, selected=None):
    if split != "validation" or workers < 1:
        raise ValueError("Expected 006 validation and a positive worker count")
    allowed = study.matches(split)
    ids = selected if selected is not None else allowed
    if (
        any(type(m) is not int or m not in allowed for m in ids)
        or len(set(ids)) != len(ids)
        or (selected is not None and not ids)
    ):
        raise ValueError("Expected distinct registered 006 validation IDs")
    with collection_lock(root):
        freeze = digest(study.load(root))
        if ids:
            job = partial(extract, root=root, freeze=freeze)
            with ProcessPoolExecutor(max_workers=workers) as pool:
                list(pool.map(job, ids))
        if digest(study.load(root)) != freeze:
            raise ValueError("006 clock release changed during capture")
        if set(ids) == set(allowed):
            print(split, len(ids), digest(study.inventory(root, split)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("validation",))
    parser.add_argument("--match", type=int, action="append")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--root", type=Path, default=study.ROOT)
    args = parser.parse_args()
    collect(args.root, args.split, args.workers, args.match)


if __name__ == "__main__":
    main()
