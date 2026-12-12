"""Inspect 006 public coverage, or reproduce motion on the original development archives."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import carry_motion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("public", "development"))
    args = parser.parse_args()
    try:
        report = carry_motion.public() if args.mode == "public" else carry_motion.development()
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write(json_bytes(report))


if __name__ == "__main__":
    main()
