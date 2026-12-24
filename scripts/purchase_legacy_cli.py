"""Consolidated legacy Track A purchase-log maintenance CLI.

Merges nine standalone historical scripts (audit/collect/diagnose/prepare/run/
summarize/train) into one subcommand dispatcher. Track A remains paused (U166).
"""

import sys


def _cmd_audit_cohorts():
    import argparse
    from pathlib import Path

    from dota_items.data.cohort_handoff import build_audit
    from dota_items.storage import json_bytes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--old-root", type=Path, required=True)
        parser.add_argument("--new-root", type=Path, required=True)
        parser.add_argument("--summary", type=Path, required=True)
        parser.add_argument("--snapshot", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument(
            "--allow-producer-migration",
            action="store_true",
            help="Explicit public-reader/1 compatibility replay; not ignore-hashes",
        )
        args = parser.parse_args()
        options = {"allow_producer_migration": True} if args.allow_producer_migration else {}
        if args.output.exists():
            raise FileExistsError(args.output)
        report = build_audit(args.old_root, args.new_root, args.summary, args.snapshot, **options)
        with args.output.open("xb") as stream:
            stream.write(json_bytes(report))
        print(
            {k: {n: v for n, v in g.items() if n != "groups"} for k, g in report["graphs"].items()}
        )

    main()


def _cmd_audit_observations():
    import argparse
    from collections import Counter
    from pathlib import Path

    from dota_items.data.purchase_observation import observe_purchases
    from dota_items.storage import file_hash, json_bytes, read_json

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--summary", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        summary = read_json(args.summary)
        config = summary["audit"]["config"]
        items = config["candidate_items"]
        package = Path("knowledge/recommendation/7.41f-v1")
        knowledge = read_json(package / "knowledge.json")
        mappings = []
        for key in items:
            receipt = next(s for s in knowledge["sources"] if s["source_id"] == "item-" + key)
            path = package / receipt["file"]
            if file_hash(path) != receipt["sha256"]:
                raise ValueError("Item evidence changed")
            item = read_json(path)["result"]["data"]["items"][0]
            if item["name"] != "item_" + key:
                raise ValueError("Item name mismatch")
            mappings.append(
                {
                    "item_key": key,
                    "id": item["id"],
                    "name": item["name_loc"],
                    "source_sha256": receipt["sha256"],
                    "source_url": receipt["url"],
                }
            )
        rows, counts, comparisons, conflicts = [], Counter(), Counter(), []
        for source, audit in zip(summary["sources"], summary["audit"]["results"], strict=True):
            path = Path(source["path"])
            if file_hash(path) != source["sha256"] or source["match_id"] != audit["match_id"]:
                raise ValueError("Match source mismatch")
            raw = read_json(path)
            if raw["match_id"] != source["match_id"]:
                raise ValueError("Payload identity mismatch")
            target = next(p for p in raw["players"] if p["player_slot"] == audit["target_slot"])
            observed = observe_purchases(
                target, items, start=config["window_start"], end=config["window_end"]
            )
            counts["matches"] += 1
            counts["log_with_post_window_event"] += observed["has_event_at_or_after_window_end"]
            counts["empty_logs"] += observed["valid_event_count"] == 0
            semantics = audit["semantic_review"]
            counts["role_" + semantics["role_evidence"]["status"]] += 1
            counts["inventory_" + semantics["inventory_log_status"]] += 1
            others_bkb = any(
                any(
                    e.get("key") == "black_king_bar"
                    and type(e.get("time")) in (int, float)
                    and 0 <= e["time"] < 1800
                    for e in (p.get("purchase_log") or [])
                    if isinstance(e, dict)
                )
                for p in raw["players"]
                if p["player_slot"] != audit["target_slot"]
            )
            counts["other_players_bkb_matches_in_window"] += others_bkb
            for comparison in semantics["aggregate_comparisons"]:
                for field in ("purchase_time", "first_purchase_time", "item_usage"):
                    result = comparison[field]
                    comparisons[field + ":" + result["status"]] += 1
                    if result["status"] == "inconsistent":
                        conflicts.append(
                            {
                                "match_id": raw["match_id"],
                                "item_key": comparison["item_key"],
                                "field": field,
                                **result,
                            }
                        )
            rows.append(
                {
                    "match_id": raw["match_id"],
                    "source_sha256": source["sha256"],
                    "role_hint": semantics["role_evidence"]["status"],
                    "observation": observed,
                }
            )
        report = {
            "schema_version": "purchase-observation-audit/1",
            "training_allowed": False,
            "summary_sha256": file_hash(args.summary),
            "knowledge_sha256": file_hash(package / "knowledge.json"),
            "implementation_sha256": {
                "script": file_hash(Path(__file__)),
                "observation": file_hash(Path("src/dota_items/data/purchase_observation.py")),
            },
            "item_mappings": mappings,
            "counts": dict(counts),
            "aggregate_comparisons": dict(comparisons),
            "aggregate_conflicts": conflicts,
            "samples": rows,
            "limitations": [
                (
                    "Log absence is not behavior absence; "
                    "source observation targets are a distinct task."
                ),
                "Post-window events and derived fields do not establish continuous coverage.",
                (
                    "Item snapshots identify keys/IDs, "
                    "not deployed parser or complete versioned recipes."
                ),
                "Role hints remain estimates, never pregame features.",
            ],
        }
        with args.output.open("xb") as stream:
            stream.write(json_bytes(report))
        print(report["counts"])
        print(report["aggregate_comparisons"])

    main()


def _cmd_collect_guarded():
    import fcntl
    import os
    import runpy
    from pathlib import Path

    import httpx

    from dota_items.sources.opendota_budget import BudgetPaused, RequestBudget

    def main():
        if os.environ.get("OPENDOTA_API_KEY"):
            raise RuntimeError("This wrapper is anonymous-only; paid API usage is not authorized")
        directory = Path("reports/collection-runtime")
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "request-budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            budget = RequestBudget(directory / "request-budget.json")
            original_client = httpx.Client

            class GuardedClient(original_client):
                def __init__(self, *args, **kwargs):
                    kwargs["event_hooks"] = {"request": [budget.before], "response": [budget.after]}
                    super().__init__(*args, **kwargs)

            httpx.Client = GuardedClient
            try:
                runpy.run_path("scripts/collect_purchase_candidates.py", run_name="__main__")
            except BudgetPaused as error:
                print(str(error), flush=True)
                raise SystemExit(75) from None
            finally:
                httpx.Client = original_client

    main()


def _cmd_diagnose_baseline():
    import argparse
    import json
    from pathlib import Path

    from dota_items.data.purchase_snapshot import verify_snapshot
    from dota_items.modeling.purchase_diagnostics import diagnose
    from dota_items.storage import file_hash, json_bytes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        for name in ("summary", "snapshot", "baseline", "output"):
            parser.add_argument(f"--{name}", type=Path, required=True)
        args = parser.parse_args()
        if args.output.exists():
            parser.error("Refusing to overwrite existing diagnostic evidence")
        baseline = json.loads(args.baseline.read_text())
        for name in ("snapshot", "summary"):
            if baseline["provenance"][f"{name}_sha256"] != file_hash(getattr(args, name)):
                parser.error(f"Baseline {name} hash mismatch")
        snapshot = verify_snapshot(args.snapshot, args.summary)
        result = diagnose(snapshot, baseline)
        result["provenance"] = {
            "inputs": {
                name: file_hash(getattr(args, name)) for name in ("summary", "snapshot", "baseline")
            },
            "source_reconstruction_verified": True,
            "implementation": {
                str(p): file_hash(p)
                for p in (Path(__file__), Path("src/dota_items/modeling/purchase_diagnostics.py"))
            },
        }
        with args.output.open("xb") as stream:
            stream.write(json_bytes(result))
        print(json.dumps({i: r["validation"]["brier_delta"] for i, r in result["items"].items()}))

    main()


def _cmd_prepare_preview():
    import argparse
    from pathlib import Path

    from dota_items.data.lineup_preflight import encode_lineup, fit_vocabulary, lineup_features
    from dota_items.storage import file_hash, json_bytes, read_json

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--summary", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        report = read_json(args.summary)
        if report["schema_version"] != "purchase-collection-summary/1":
            raise ValueError("Expected collection summary")
        sources = {s["match_id"]: s for s in report["sources"]}
        rows = report["audit"]["results"]
        if len(sources) != len(rows) or {r["match_id"] for r in rows} != set(sources):
            raise ValueError("Source / audit identity mismatch")
        for row in rows:
            source = sources[row["match_id"]]
            if (
                file_hash(Path(source["path"])) != source["sha256"]
                or row["sha256"] != source["sha256"]
            ):
                raise ValueError("Source hash mismatch")
        split_for = {mid: name for name, ids in report["splits"].items() for mid in ids}
        if sum(map(len, report["splits"].values())) != len(rows) or set(split_for) != set(sources):
            raise ValueError("Invalid split membership")
        features = {row["match_id"]: lineup_features(row) for row in rows}
        vocabulary = fit_vocabulary([features[mid] for mid in report["splits"]["train"]])
        items = report["audit"]["config"]["candidate_items"]
        samples = [
            {
                "match_id": row["match_id"],
                "source_sha256": row["sha256"],
                "split": split_for[row["match_id"]],
                "features": features[row["match_id"]],
                "encoded_features": encode_lineup(features[row["match_id"]], vocabulary),
                "observations": row["candidates"],
                "labels": [None] * len(items),
                "label_mask": [False] * len(items),
                "training_allowed": False,
            }
            for row in rows
        ]
        output = {
            "schema_version": "purchase-collection-preview/1",
            "training_allowed": False,
            "summary_sha256": file_hash(args.summary),
            "implementation_sha256": {
                "exporter": file_hash(Path(__file__)),
                "lineup_preflight": file_hash(Path("src/dota_items/data/lineup_preflight.py")),
            },
            "candidate_items": items,
            "vocabulary_fit_split": "train",
            "hero_vocabulary": vocabulary,
            "columns": [
                column
                for side in ("ally", "enemy")
                for column in [*[f"{side}_hero_{h}" for h in vocabulary], f"{side}_unknown_count"]
            ],
            "splits": report["splits"],
            "samples": samples,
            "limitations": [
                "Exploratory splits have known player overlap; not independent evaluation.",
                "Purchase observations are not verified labels; absent events remain unknown.",
                "Role, patch, rank and log coverage evidence remains incomplete.",
            ],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as stream:
            stream.write(json_bytes(output))
        print(
            {"samples": len(samples), "columns": len(output["columns"]), "training_allowed": False}
        )

    main()


def _cmd_prepare_snapshot():
    import argparse
    from pathlib import Path

    from dota_items.contracts.tasks import TASK_ID
    from dota_items.data.purchase_snapshot import build_snapshot, verify_snapshot
    from dota_items.data.task_snapshot import build_task_snapshot, verify_task_snapshot
    from dota_items.storage import json_bytes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--summary", required=True, type=Path)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--output", type=Path)
        mode.add_argument("--verify", type=Path)
        parser.add_argument(
            "--task-id", choices=[TASK_ID], help="Opt in to task-bound /2 snapshots"
        )
        parser.add_argument(
            "--allow-producer-migration",
            action="store_true",
            help="Explicit public-reader/1 compatibility replay; not ignore-hashes",
        )
        args = parser.parse_args()
        options = {"allow_producer_migration": True} if args.allow_producer_migration else {}
        build, verify = build_snapshot, verify_snapshot
        if args.task_id:
            build, verify = build_task_snapshot, verify_task_snapshot
            options["task_id"] = args.task_id
        snapshot = (
            verify(args.verify, args.summary, **options)
            if args.verify
            else build(args.summary, **options)
        )
        if args.output:
            with args.output.open("xb") as stream:
                stream.write(json_bytes(snapshot))
        print(
            {
                "samples": len(snapshot["samples"]),
                "splits": {k: len(v) for k, v in snapshot["splits"].items()},
                "player_disjoint": snapshot["player_overlap"]["player_disjoint_verified"],
                "train_model_items": snapshot["train_model_items"],
                "training_executed": False,
            }
        )

    main()


def _cmd_run_additional():
    import fcntl
    import os
    import runpy
    import time
    from pathlib import Path

    import httpx

    from dota_items.sources.opendota_budget import BudgetPaused, RequestBudget
    from dota_items.storage import json_bytes

    def main():
        if os.environ.get("OPENDOTA_API_KEY"):
            raise RuntimeError("Anonymous collection only; no paid API requests")
        directory = Path("reports/collection-runtime")
        directory.mkdir(parents=True, exist_ok=True)
        status = directory / "additional-status.json"
        route = os.environ.get("DOTA_COLLECTION_ROUTE", "direct")
        if route not in ("direct", "proxy"):
            raise ValueError("Unknown collection route")
        # Keep the proxy trial's existing accounting; never reset it on handoff.
        budget_path = (
            Path("data/purchase-proxy-trial-2026-10-15/request-budget.json")
            if route == "proxy"
            else directory / "request-budget.json"
        )
        if route == "proxy" and not budget_path.exists():
            raise ValueError("Existing proxy budget required")

        def record(state, **details):
            value = dict(
                state=state, route=route, pid=os.getpid(), updated_at=time.time(), **details
            )
            temp = status.with_suffix(".tmp")
            temp.write_bytes(json_bytes(value))
            temp.replace(status)
            print(value, flush=True)

        with (directory / "request-budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            budget = RequestBudget(budget_path)
            original = httpx.Client

            class GuardedClient(original):
                def __init__(self, *args, **kwargs):
                    kwargs["event_hooks"] = {"request": [budget.before], "response": [budget.after]}
                    kwargs["trust_env"] = False
                    if route == "proxy":
                        kwargs["proxy"] = "http://127.0.0.1:7890"
                    super().__init__(*args, **kwargs)

            httpx.Client = GuardedClient
            try:
                while True:
                    resume = budget.state.get("blocked_until", 0)
                    if resume > time.time():
                        record("waiting_for_budget", resume_at=resume)
                        while time.time() < resume:
                            time.sleep(min(30, resume - time.time()))
                    record("collecting")
                    try:
                        runpy.run_path(
                            "scripts/collect_purchase_additional.py", run_name="__main__"
                        )
                    except BudgetPaused:
                        if budget.state.get("blocked_until", 0) <= time.time():
                            raise RuntimeError("Budget pause without future resume time") from None
                        continue
                    except SystemExit as result:
                        if result.code not in (None, 0):
                            raise
                    record("done")
                    return
            except BaseException as error:
                record("stopped", error_type=type(error).__name__)
                raise
            finally:
                httpx.Client = original

    main()


def _cmd_summarize_collection():
    import argparse
    from pathlib import Path

    from dota_items.data.feasibility import AuditConfig, audit_paths
    from dota_items.data.lineup_preflight import (
        PreflightConfig,
        split_matches,
        summarize_purchase_support,
    )
    from dota_items.data.patch_time import load_patch_window
    from dota_items.data.player_overlap import audit_player_overlap
    from dota_items.storage import file_hash, json_bytes, read_json

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        progress = read_json(args.root / "progress.json")
        rules = read_json(args.root / "collection.json")
        receipt = Path("knowledge/evidence/feasibility-2026-10-13/receipt.json")
        if file_hash(receipt) != rules["patch_receipt_sha256"]:
            raise ValueError("Patch evidence changed")
        candidates = progress["candidates"]
        ids = [row["match_id"] for row in candidates]
        if len(ids) != len(set(ids)) or len(ids) != progress["retained_candidates"]:
            raise ValueError("Duplicate candidate or inconsistent progress count")
        paths = {}
        for row in candidates:
            path = Path(row["path"])
            path.resolve().relative_to(args.root.resolve())
            if file_hash(path) != row["sha256"]:
                raise ValueError("Retained source changed")
            paths[row["match_id"]] = path
        config = AuditConfig.model_validate(rules["audit_config"])
        audit = audit_paths(
            list(paths.values()),
            config,
            patch_window=load_patch_window(receipt, config.requested_patch),
            expected_ids={path: mid for mid, path in paths.items()},
        )
        for row in audit["results"]:
            if (
                row["status"] != "inspectable"
                or row.get("patch_time_check") != "time_consistent"
                or not row["window_complete_in_duration"]
                or row["purchase_log_status"] != "present"
                or row["invalid_purchase_rows"]
                or row["synthetic_marker_present"]
            ):
                raise ValueError("Retained candidate no longer passes preflight conditions")
        splits = split_matches(ids, PreflightConfig())
        report = {
            "schema_version": "purchase-collection-summary/1",
            "training_allowed": False,
            "attempted": progress["attempted"],
            "retained_candidates": len(ids),
            "target_candidates": progress["target"],
            "target_reached": len(ids) >= progress["target"],
            "training_admitted_matches": 0,
            "retained_raw_bytes": sum(p.stat().st_size for p in paths.values()),
            "collection_config_sha256": file_hash(args.root / "collection.json"),
            "implementation_sha256": {
                **audit["implementation_sha256"],
                "summary_script": file_hash(Path(__file__)),
                "data/lineup_preflight.py": file_hash(
                    Path("src/dota_items/data/lineup_preflight.py")
                ),
                "data/player_overlap.py": file_hash(Path("src/dota_items/data/player_overlap.py")),
            },
            "splits": splits,
            "player_overlap": audit_player_overlap(audit["results"], paths, splits),
            "purchase_support": summarize_purchase_support(
                audit["results"], audit["results"], splits, config.candidate_items
            ),
            "sources": candidates,
            "audit": audit,
            "limitations": rules["limitations"]
            + [
                "Global splits are diagnostic only, not an independent final evaluation.",
                "Deleted rejected raw files cannot be reproduced from hashes alone.",
            ],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as stream:
            stream.write(json_bytes(report))
        print(
            {
                k: report[k]
                for k in (
                    "attempted",
                    "retained_candidates",
                    "target_reached",
                    "training_admitted_matches",
                    "retained_raw_bytes",
                )
            }
        )

    main()


def _cmd_train_baseline():
    import argparse
    import platform
    from pathlib import Path

    import numpy as np
    import sklearn

    from dota_items.data.purchase_snapshot import verify_snapshot
    from dota_items.modeling.purchase_baseline import run_experiment
    from dota_items.storage import file_hash, json_bytes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--summary", type=Path, required=True)
        parser.add_argument("--snapshot", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--bootstrap", type=int, default=500)
        args = parser.parse_args()
        if args.output.exists():
            parser.error("Refusing to overwrite existing experiment evidence")
        snapshot = verify_snapshot(args.snapshot, args.summary)
        result = run_experiment(snapshot, repeats=args.bootstrap)
        result["provenance"] = {
            "snapshot_sha256": file_hash(args.snapshot),
            "summary_sha256": file_hash(args.summary),
            "source_reconstruction_verified": True,
            "implementation_sha256": {
                str(p): file_hash(p)
                for p in (Path(__file__), Path("src/dota_items/modeling/purchase_baseline.py"))
            },
            "versions": {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "scikit_learn": sklearn.__version__,
            },
        }
        with args.output.open("xb") as stream:
            stream.write(json_bytes(result))
        print(result["macro"]["test"]["all"])

    main()


COMMANDS = {
    "audit-cohorts": _cmd_audit_cohorts,
    "audit-observations": _cmd_audit_observations,
    "collect-guarded": _cmd_collect_guarded,
    "diagnose-baseline": _cmd_diagnose_baseline,
    "prepare-preview": _cmd_prepare_preview,
    "prepare-snapshot": _cmd_prepare_snapshot,
    "run-additional": _cmd_run_additional,
    "summarize-collection": _cmd_summarize_collection,
    "train-baseline": _cmd_train_baseline,
}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print("Usage: purchase_legacy_cli.py <command> [args...]")
        print("Commands: " + ", ".join(sorted(COMMANDS)))
        return 0
    cmd, rest = args[0], args[1:]
    if cmd not in COMMANDS:
        raise SystemExit(f"Unknown command: {cmd}. Choose from: {sorted(COMMANDS)}")
    sys.argv = [f"{sys.argv[0]} {cmd}", *rest]
    return COMMANDS[cmd]()


if __name__ == "__main__":
    raise SystemExit(main())
