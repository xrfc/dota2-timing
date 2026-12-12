"""Report or verify the 30-game public bounds or the separate 140-game wave audit."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import wave_geometry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="cohort", required=True)
    for key in ("public", "historical"):
        mode = modes.add_parser(key)
        mode.add_argument("--verify", action="store_true", help="Compare against published report")
        if key == "historical":
            mode.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    try:
        result = (
            wave_geometry.public()
            if args.cohort == "public"
            else wave_geometry.historical(args.workers)
        )
        if args.verify:
            result = wave_geometry.verify(args.cohort, result)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write(json_bytes(result))


if __name__ == "__main__":
    main()
