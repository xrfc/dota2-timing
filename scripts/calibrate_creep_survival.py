"""Evaluate the registered 0.5 second same-creep survival experiment."""

import argparse
import json
from pathlib import Path

from dota_items.data.launch_creep_survival import develop, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("develop", "validate"))
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = (develop if args.stage == "develop" else validate)(args.root)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps({k: v for k, v in report.items() if k != "matches"}, indent=2))


if __name__ == "__main__":
    main()
