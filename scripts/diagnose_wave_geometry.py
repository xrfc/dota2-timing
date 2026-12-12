"""Verify public 30-game counts and scores or the separate 140-game wave diagnostics."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import wave_geometry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="cohort", required=True)
    public_modes = {"public": wave_geometry.public, "metrics": wave_geometry.metrics}
    historical_modes = {
        "historical": wave_geometry.historical,
        "stops": wave_geometry.stops,
        "thresholds": wave_geometry.thresholds,
        "clocks": wave_geometry.clocks,
        "members": wave_geometry.members,
        "access": wave_geometry.access,
        "windows": wave_geometry.windows,
        "directions": wave_geometry.directions,
        "axis": wave_geometry.axis,
    }
    for key in (*public_modes, *historical_modes):
        mode = modes.add_parser(key)
        mode.add_argument("--verify", action="store_true", help="Compare against published report")
        if key in historical_modes:
            mode.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    try:
        if args.cohort in public_modes:
            result = public_modes[args.cohort]()
        else:
            result = historical_modes[args.cohort](args.workers)
        if args.verify:
            result = wave_geometry.verify(args.cohort, result)
    except (ValueError, OSError, TypeError, LookupError, ArithmeticError):
        if args.cohort in public_modes:
            parser.error("请核对原 30 场开发组的公开报告与摘要。")
        parser.error("请核对原 140 场开发档案、发布包与汇总。")
    sys.stdout.buffer.write(json_bytes(result))


if __name__ == "__main__":
    main()
