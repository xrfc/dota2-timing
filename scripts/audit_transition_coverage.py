"""Recompute visible opening-lane evidence between 10:00 and 14:59 for 140 development games."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import transition_coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument(
        "--single-candidate",
        action="store_true",
        help="Cross-check the original coverage, then count visible allies of lone candidates",
    )
    parser.add_argument(
        "--verify", action="store_true", help="Compare all counts against the published summary"
    )
    args = parser.parse_args()
    try:
        result = transition_coverage.coverage(args.workers, single_candidate=args.single_candidate)
        if args.verify:
            result = transition_coverage.verify(result)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write(json_bytes(result))


if __name__ == "__main__":
    main()
