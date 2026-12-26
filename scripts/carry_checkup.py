"""CLI for lightweight 7.42a Position 1 post-match checkup and Stage C replay pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dota_items.workflow.carry_checkup import (
    run_batch_checkup,
    run_f2_evaluation,
    run_single_checkup,
    run_synthetic_demo,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run offline synthetic demo (zero real data)")
    p_demo.add_argument("--output", type=Path, help="Optional directory to write JSON/HTML")

    p_one = sub.add_parser("checkup", help="Run one match checkup with optional local .dem replay")
    p_one.add_argument("--match", type=Path, required=True, help="OpenDota match JSON path")
    p_one.add_argument("--account-id", type=int, help="32-bit Dota account_id")
    p_one.add_argument("--player-slot", type=int, help="Player slot (0-4 or 128-132)")
    p_one.add_argument("--replay", type=Path, help="Optional local .dem/.dem.bz2/.dem.zst replay")
    p_one.add_argument(
        "--parser-python",
        type=Path,
        help="Optional external Python executable (e.g. .venv-replay-latest/bin/python)",
    )
    p_one.add_argument("--items-json", type=Path, help="Optional OpenDota items.json constants")
    p_one.add_argument("--heroes-json", type=Path, help="Optional OpenDota heroes.json constants")
    p_one.add_argument("--output", type=Path, help="Optional directory to write checkup JSON/HTML")

    p_batch = sub.add_parser("batch", help="Run batch checkup over a directory of match JSONs")
    p_batch.add_argument("--matches-dir", type=Path, required=True, help="Directory of *.json")
    p_batch.add_argument("--account-id", type=int, required=True, help="32-bit Dota account_id")
    p_batch.add_argument("--items-json", type=Path, help="Optional OpenDota items.json constants")
    p_batch.add_argument("--heroes-json", type=Path, help="Optional OpenDota heroes.json constants")
    p_batch.add_argument("--output", type=Path, help="Optional directory to write batch JSON/HTML")

    p_f2 = sub.add_parser(
        "evaluate-f2",
        help="Run or verify zero-fitting F2 mistake selector evaluation on 140 dev matches",
    )
    p_f2.add_argument(
        "--book-dir",
        type=Path,
        default=Path("reports/review-casebook-20261210/book-v2"),
        help="Verified book-v2 directory for the 140 development matches",
    )
    p_f2.add_argument("--output", type=Path, help="Optional local reports directory")
    p_f2.add_argument(
        "--public-summary",
        type=Path,
        help="Optional tracked aggregate summary JSON path (no match/account IDs)",
    )
    p_f2.add_argument(
        "--verify",
        action="store_true",
        help="Read-only recompute and verify existing summary bytes",
    )

    args = parser.parse_args()
    if args.command == "demo":
        payload = run_synthetic_demo(args.output)
    elif args.command == "checkup":
        payload = run_single_checkup(
            args.match,
            account_id=args.account_id,
            player_slot=args.player_slot,
            replay_path=args.replay,
            parser_python=args.parser_python,
            items_json=args.items_json,
            heroes_json=args.heroes_json,
            output_dir=args.output,
        )
    elif args.command == "evaluate-f2":
        payload = run_f2_evaluation(
            args.book_dir,
            output_dir=args.output,
            public_summary_path=args.public_summary,
            verify=args.verify,
        )
    else:
        files = sorted(args.matches_dir.glob("*.json"))
        payload = run_batch_checkup(
            files,
            account_id=args.account_id,
            items_json=args.items_json,
            heroes_json=args.heroes_json,
            output_dir=args.output,
        )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
