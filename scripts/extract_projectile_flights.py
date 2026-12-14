"""Extract one complete replay's observable ranged attacks into a private JSON file."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from dota_items.sources.projectile_flights import observations
from dota_items.storage import file_hash
from dota_items.workflow.projectile_producer import producer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--match", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--compare", type=Path, help="Verify a previous observation file by re-decoding"
    )
    args = parser.parse_args()
    path = args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        parser.error("output already exists")
    with tempfile.TemporaryDirectory(dir=path.parent) as d:
        engine = producer(__file__)
        result = observations(args.archive, Path(d), args.match)
        if producer(__file__) != engine:
            raise ValueError("Projectile producer changed during extraction")
        if args.compare:
            baseline = json.loads(args.compare.read_bytes())
            if {k: v for k, v in baseline.items() if k != "producer"} != result:
                raise ValueError("Reconstructed observation differs from the saved file")
            result = {
                "schema": "projectile-flight-reproduction/1",
                "match_id": args.match,
                "build": result["build"],
                "archive_sha256": result["archive_sha256"],
                "observation_sha256": file_hash(args.compare),
                "coverage": result["coverage"],
            }
        result["producer"] = engine
        tmp = Path(d) / "records.json"
        tmp.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")))
        os.link(tmp, path)
        print(json.dumps(result["coverage"]))


if __name__ == "__main__":
    main()
