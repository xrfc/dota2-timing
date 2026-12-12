"""Report or verify the 30-game public bounds or the separate 140-game wave audit."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import wave_geometry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="cohort", required=True)
    for key in ("public", "historical", "stops", "members"):
        mode = modes.add_parser(key)
        mode.add_argument("--verify", action="store_true", help="Compare against published report")
        if key != "public":
            mode.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    try:
        if args.cohort == "public":
            result = wave_geometry.public()
        elif args.cohort == "historical":
            result = wave_geometry.historical(args.workers)
        elif args.cohort == "stops":
            result = wave_geometry.stops(args.workers)
        else:
            result = wave_geometry.members(args.workers)
        if args.verify:
            result = wave_geometry.verify(args.cohort, result)
    except (ValueError, OSError, TypeError, LookupError, ArithmeticError):
        if args.cohort == "public":
            parser.error("请核对原 30 场开发组的公开报告与摘要。")
        parser.error("请核对原 140 场开发档案、发布包与汇总。")
    sys.stdout.buffer.write(json_bytes(result))


if __name__ == "__main__":
    main()
