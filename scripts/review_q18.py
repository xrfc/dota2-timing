"""Q18 registered development preflight, charged run, and fit-free verification."""

import argparse
import json

from dota_items.workflow.review_q18 import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "develop", "verify"))
    args = parser.parse_args()
    result = run(args.mode)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))
    return (
        2
        if args.mode != "verify" and result["status"] in ("preflight_failed", "technical_failure")
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
