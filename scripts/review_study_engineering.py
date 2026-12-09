"""Inspect registered protocols or verify constructed review states; no research execution."""

import argparse
import json
from pathlib import Path

from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    LEGACY_SCHEMA,
    protocol_spec,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    protocol = sub.add_parser("protocol", help="Print an exact registered description")
    protocol.add_argument(
        "--version", choices=(LEGACY_SCHEMA, ENGINEERING_SCHEMA), default=ENGINEERING_SCHEMA
    )
    check = sub.add_parser(
        "self-check", help="Write synthetic integration evidence to a NEW directory"
    )
    check.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "protocol":
        result = protocol_spec(args.version)
    else:
        from dota_items.workflow.review_study_engineering import synthetic_check

        result = synthetic_check(args.destination)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
