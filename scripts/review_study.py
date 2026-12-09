"""Explicit 7.42a research stages; persistent budgets and independent evaluation."""

import argparse
import json
import uuid
from pathlib import Path

from dota_items.data.review_study_registry import initialize, read_registry, storage_bytes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "init",
        "status",
        "discover",
        "download",
        "prepare",
        "reproject",
        "recapture",
        "pilot",
        "recover",
        "exclude",
        "train",
        "begin-evaluation",
        "evaluate",
        "report",
        "serve",
    ):
        command = sub.add_parser(name)
        command.add_argument("--root", type=Path, required=True)
        if name in ("discover", "download"):
            command.add_argument("--route", choices=("proxy", "direct"), default="proxy")
            command.add_argument("--max-seconds", type=int, default=900)
        if name == "discover":
            command.add_argument("--full", action="store_true")
        if name in ("download", "prepare", "reproject", "recapture"):
            command.add_argument(
                "--partition", choices=("development", "evaluation"), default="development"
            )
            command.add_argument("--target", type=int, default=30)
        if name in ("prepare", "reproject", "recapture"):
            command.add_argument("--max-seconds", type=int, default=7200)
            command.add_argument("--retry-failed", action="store_true")
        if name == "exclude":
            command.add_argument("--match-id", type=int, required=True)
            command.add_argument(
                "--reason",
                choices=("clock_inconsistent", "identity_unverified", "incomplete_parse"),
                required=True,
            )
            command.add_argument("--evidence", type=Path, required=True)
        if name == "report":
            command.add_argument(
                "--partition", choices=("development", "evaluation"), default="development"
            )
            command.add_argument("--destination", type=Path)
            command.add_argument("--max-matches", type=int)
        if name == "serve":
            command.add_argument("--port", type=int, default=18742)
    args = parser.parse_args(argv)
    if args.command == "init":
        registry = initialize(args.root)
        result = {"protocol_sha256": registry["protocol_sha256"], "status": "initialized"}
    elif args.command == "status":
        registry = read_registry(args.root)
        counts = {}
        for item in registry["matches"].values():
            key = item["partition"] + ":" + item["status"]
            counts[key] = counts.get(key, 0) + 1
        result = {
            "counts": counts,
            "counters": registry["counters"],
            "evaluation_state": registry["evaluation_state"],
            "storage": storage_bytes(args.root),
        }
    elif args.command == "discover":
        from dota_items.workflow.review_study_collection import discover

        result = discover(
            args.root, route=args.route, pilot=not args.full, max_seconds=args.max_seconds
        )
    elif args.command == "download":
        from dota_items.workflow.review_study_collection import download

        result = download(
            args.root,
            route=args.route,
            partition=args.partition,
            target=args.target,
            max_seconds=args.max_seconds,
        )
    elif args.command == "prepare":
        from dota_items.workflow.review_study_processing import prepare

        result = prepare(
            args.root,
            partition=args.partition,
            target=args.target,
            max_seconds=args.max_seconds,
            retry_failed=args.retry_failed,
        )
    elif args.command == "reproject":
        from dota_items.workflow.review_study_processing import reproject_development

        if args.partition != "development" or args.retry_failed:
            parser.error("Reprojection is only available for completed development captures")
        result = reproject_development(args.root, target=args.target, max_seconds=args.max_seconds)
    elif args.command == "recapture":
        from dota_items.workflow.review_study_processing import recapture_development

        if args.partition != "development" or args.retry_failed:
            parser.error("Recapture only replaces previously prepared development captures")
        result = recapture_development(args.root, target=args.target, max_seconds=args.max_seconds)
    elif args.command == "pilot":
        from dota_items.workflow.review_study_processing import check_pilot

        result = check_pilot(args.root)
    elif args.command == "recover":
        from dota_items.workflow.review_study_processing import recover_development

        result = recover_development(args.root)
    elif args.command == "exclude":
        from dota_items.workflow.review_study_processing import exclude_development

        result = exclude_development(
            args.root, match_id=args.match_id, reason=args.reason, evidence=args.evidence
        )
    elif args.command in ("train", "begin-evaluation", "evaluate"):
        from dota_items.workflow.review_study_modeling import (
            begin_final_evaluation,
            finish_final_evaluation,
            train_development,
        )

        function = {
            "train": train_development,
            "begin-evaluation": begin_final_evaluation,
            "evaluate": finish_final_evaluation,
        }[args.command]
        result = function(args.root)
    elif args.command == "report":
        from dota_items.workflow.review_study_app import export_study_report

        destination = args.destination or args.root / "reports" / uuid.uuid4().hex
        result = export_study_report(
            args.root, destination, partition=args.partition, max_matches=args.max_matches
        )
    else:
        from dota_items.workflow.review_study_report import make_server

        with make_server(args.root, port=args.port) as server:
            print(f"http://127.0.0.1:{server.server_address[1]}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
