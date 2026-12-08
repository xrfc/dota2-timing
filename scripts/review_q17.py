"""Preflight or execute the single authorized Q17 development comparison."""

import argparse
import json

from dota_items.workflow.review_q17 import run_development

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "develop"))
    args = parser.parse_args()
    print(
        json.dumps(
            run_development(preflight_only=args.command == "preflight"),
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
            indent=2,
        )
    )
