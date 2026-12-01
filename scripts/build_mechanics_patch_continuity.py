"""Build the pinned 7.42 to 7.42a mechanics source-continuity review."""

import argparse
import json
from pathlib import Path

from dota_items.data.mechanics_patch_continuity_io import publish_continuity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--spec-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = publish_continuity(
        {"path": str(Path(args.spec).absolute()), "sha256": args.spec_sha256},
        args.output,
        repository_root=Path(__file__).resolve().parents[1],
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
