"""Prepare or recover registered development matches in the existing 7.42a study."""

import argparse
import json
from pathlib import Path

from dota_items.workflow.review_study_environment import preflight
from dota_items.workflow.review_study_processing import COMPATIBILITY
from dota_items.workflow.review_study_recovery import prepare_development, recover_development


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    probe = commands.add_parser("preflight", help="inspect the fixed parser without a replay")
    probe.add_argument("--compat", type=Path, default=COMPATIBILITY)
    prepare = commands.add_parser("prepare", help="start bounded development preparation")
    prepare.add_argument("--target", type=int, default=30)
    prepare.add_argument("--max-seconds", type=int, default=7200)
    prepare.add_argument("--retry-failed", action="store_true")
    recover = commands.add_parser("recover", help="reconcile existing attempts without fitting")
    q17 = commands.add_parser("recover-q17", help="close or verify only existing Q17 fit steps")
    for command in (prepare, recover, q17):
        command.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "preflight":
        result = preflight(args.compat)
    elif args.command == "recover-q17":
        from dota_items.workflow.review_q17_recovery import recover_q17

        result = recover_q17(args.root)
    elif args.command == "recover":
        result = recover_development(args.root)
    else:
        result = prepare_development(
            args.root,
            target=args.target,
            max_seconds=args.max_seconds,
            retry_failed=args.retry_failed,
        )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
