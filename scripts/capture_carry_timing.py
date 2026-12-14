"""Bind one or more registered demos to the native carry-timing evidence stream."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.sources.carry_lane import capture
from dota_items.storage import file_hash
from dota_items.workflow import carry_cohort as cohort
from dota_items.workflow.replay_collection import write_new


def extract(mid, root, split, expected, freeze):
    import zstandard

    demo, receipt = cohort.sources(split, mid, root)
    out = cohort.evidence_path(root, split, mid)
    binding = {
        "match_id": mid,
        "split": split,
        "capture_version": expected,
        "archive_sha256": receipt["sha256"],
        "protocol_sha256": cohort.PROTOCOL,
        "frozen_model_sha256": freeze,
    }
    if out.exists():
        evidence = json.loads(zstandard.ZstdDecompressor().decompress(out.read_bytes()))
        if evidence["binding"] != binding:
            raise ValueError(f"Different capture already exists for {mid}")
    else:
        out.parent.mkdir(exist_ok=True, parents=True)
        evidence = capture(demo, mid, out.parent)
        if expected != cohort.capture_version() or file_hash(demo) != receipt["sha256"]:
            raise ValueError("Capture source changed while reading")
        evidence["binding"] = binding
        raw = json.dumps(evidence, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        write_new(out, zstandard.ZstdCompressor(level=3).compress(raw), raw=True)
    print(mid, "capture verified", file_hash(out), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("engineering", "development", "validation"))
    parser.add_argument("--root", type=Path, default=cohort.ROOT)
    parser.add_argument("--match", type=int, action="append")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    cohort.protocol()
    allowed = cohort.matches(args.split)
    ids = args.match or allowed
    if len(ids) != len(set(ids)) or set(ids) - set(allowed):
        parser.error("Expected distinct registered matches from one partition")
    freeze = None
    if args.split == "validation":
        freeze = cohort.frozen_model(args.root)["model"]["model_sha256"]
    job = partial(
        extract,
        root=args.root,
        split=args.split,
        expected=cohort.capture_version(),
        freeze=freeze,
    )
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(job, ids))


if __name__ == "__main__":
    main()
