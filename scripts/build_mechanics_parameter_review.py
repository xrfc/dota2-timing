"""Build the registered 7.42a cooldown/mana parameter source review."""

import argparse
import json
from pathlib import Path

from dota_items.data.mechanics_parameter_review_io import publish_parameter_review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--spec-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = publish_parameter_review(
        {"path": str(Path(args.spec).absolute()), "sha256": args.spec_sha256},
        args.output,
        repository_root=Path(__file__).resolve().parents[1],
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
