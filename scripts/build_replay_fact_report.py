"""Generate offline engineering facts from explicit verified 7.42a replay references."""

import argparse
import json
from pathlib import Path

from dota_items.workflow.replay_fact_report import publish_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--spec-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = publish_report(
        {"path": str(Path(args.spec).absolute()), "sha256": args.spec_sha256},
        args.output,
        repository_root=Path(__file__).resolve().parents[1],
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
