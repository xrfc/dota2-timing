"""Audit lane, anonymous slot or resource evidence at 10:00–14:59 in development."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import transition_coverage, transition_player


def _resources(args, parser):
    from dota_items.workflow import transition_resources

    try:
        result = transition_resources.audit_resources(args.workers)
        return transition_resources.verify_resources(result) if args.verify else result
    except (OSError, EOFError):
        parser.error("无法读取登记的开发档案或公开回执，请检查原件是否齐全。")
    except (ValueError, LookupError, TypeError, AttributeError, RuntimeError, ArithmeticError):
        parser.error("资源核查未通过，请核实原开发组、时钟、身份和匿名回执。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    diagnostics = parser.add_mutually_exclusive_group()
    diagnostics.add_argument(
        "--resources",
        action="store_true",
        help="Audit anonymous resource proximity, damage receipts and income by slot",
    )
    diagnostics.add_argument(
        "--player-slots",
        action="store_true",
        help="Count anonymous slot coverage, gaps and entity continuity without inferring roles",
    )
    diagnostics.add_argument(
        "--single-candidate",
        action="store_true",
        help="Cross-check the original coverage, then count visible allies of lone candidates",
    )
    diagnostics.add_argument(
        "--front-evidence",
        action="store_true",
        help="Separate lane visibility, proximity to the original proxy, and pair distance",
    )
    diagnostics.add_argument(
        "--retention",
        action="store_true",
        help="Compare 5/10/20 second continuity with the next proxy without assigning roles",
    )
    parser.add_argument(
        "--verify", action="store_true", help="Compare all counts against the published summary"
    )
    args = parser.parse_args()
    if args.resources:
        sys.stdout.buffer.write(json_bytes(_resources(args, parser)))
        return
    try:
        if args.player_slots:
            result = transition_player.audit_player_slots(args.workers)
            if args.verify:
                result = transition_player.verify_player_slots(result)
        else:
            result = transition_coverage.coverage(
                args.workers,
                single_candidate=args.single_candidate,
                retention=args.retention,
                front_evidence=args.front_evidence,
            )
            if args.verify:
                result = transition_coverage.verify(result)
    except (ValueError, OSError, EOFError, KeyError, TypeError) as exc:
        if args.player_slots and not isinstance(exc, ValueError):
            parser.error("Cannot read or validate the registered player coverage inputs")
        parser.error(str(exc))
    sys.stdout.buffer.write(json_bytes(result))


if __name__ == "__main__":
    main()
