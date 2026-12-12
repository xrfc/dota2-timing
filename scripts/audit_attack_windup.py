"""Audit the registered 20 pending swings and reproduce their 68 comparison anchors."""

import argparse
import json
from pathlib import Path

from dota_items.workflow.attack_arrival_book import DEFAULT, atomic_folder, encode
from dota_items.workflow.attack_windup import audit, required_inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arrival-root", type=Path, default=DEFAULT)
    parser.add_argument(
        "--output", type=Path, required=True, help="New directory for private audit"
    )
    args = parser.parse_args()
    missing = [str(p) for p in required_inputs(args.arrival_root) if not p.is_file()]
    if missing:
        parser.exit(2, "Missing registered 6999 local input(s):\n" + "\n".join(missing) + "\n")
    result = audit(args.arrival_root)

    def write(stage):
        (stage / "audit.json").write_bytes(encode(result))

    atomic_folder(args.output, write)
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
