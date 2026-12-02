"""Check B5 task semantics, inspect/prepare existing sources, or run synthetic baselines."""

import argparse
import json
from pathlib import Path

from dota_items.experiments.awareness.b5_experiment import ROOT, check, inspect, prepare, synthetic
from dota_items.modeling.awareness.b5_experiment import TrainingError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "inspect", "prepare", "synthetic"))
    parser.add_argument(
        "--spec", type=Path, default=ROOT / "configs/experiments/b5-farm-risk-v1.json"
    )
    parser.add_argument(
        "--sources", type=Path, default=ROOT / "configs/experiments/b5-farm-risk-sources-v1.json"
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument("--smoke-matches", type=int)
    args = parser.parse_args()
    if args.command != "prepare" and args.smoke_matches is not None:
        parser.error("--smoke-matches is only valid for prepare")
    if args.command != "check" and args.out is None:
        parser.error("--out must name a new output directory")
    try:
        if args.command == "check":
            report = check(args.spec)
        elif args.command == "inspect":
            report = inspect(args.spec, args.sources, args.out)
        elif args.command == "prepare":
            report = prepare(args.spec, args.sources, args.out, smoke_matches=args.smoke_matches)
        else:
            report = synthetic(args.spec, args.out)
    except TrainingError as error:
        diagnostic = json.dumps(error.diagnostics, ensure_ascii=False, allow_nan=False)
        parser.exit(2, f"B5 experiment rejected: {error}\nOptimizer diagnostics: {diagnostic}\n")
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(2, f"B5 experiment rejected: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
