"""Register independent clock validation games from the sealed professional listings."""

import argparse
import time
from pathlib import Path

import download_carry_attribution as previous
import download_carry_timing as old
import httpx

from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash, json_bytes, read_json
from dota_items.workflow import carry_attribution as attribution
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new

ROOT = old.REPO / "data/carry-clock-006"
PLAN = old.REPO / "configs/replay/carry-clock-plan-006.json"
SCHEMA = "carry-clock-plan/6"
COUNT = 36


def candidates():
    """Verify 001–005 registrations and discovery inputs without reading any outcomes."""
    if file_hash(previous.PLAN) != attribution.PLAN:
        raise ValueError("Fifth cohort registration changed")
    plan = read_json(previous.PLAN)
    fourth, rows = previous.candidates()
    if (
        plan["schema"] != previous.SCHEMA
        or plan["previous_plan_sha256"] != [*fourth["previous_plan_sha256"], previous.PRIOR_SHA256]
        or plan["eligible_before_probe"] != len(rows)
        or any(
            plan[k] != fourth[k]
            for k in (
                "cloud_smoke_excluded",
                "historical_study_closed_at",
                "discovery_as_of_unix",
                "sources_sha256",
            )
        )
    ):
        raise ValueError("Prior registry or discovery inputs changed")
    used = {row["match_id"] for row in plan["matches"]}
    return plan, [row for row in rows if row["match_id"] not in used]


def proposal(root, client=None):
    """Probe in order if requested. Offline, replay the exact same selection from receipts."""
    prior, ordered = candidates()
    selected, checked = [], []
    for row in ordered:
        if client is not None:
            old.retry(old.probe, client, root, row)
        result = previous.availability(root, row)
        checked.append(result)
        if result["available"]:
            selected.append({**row, "split": "validation"})
        if client is not None:
            print(row["match_id"], result.get("reason", "available"), flush=True)
        if len(selected) == COUNT:
            break
    return {
        "schema": SCHEMA,
        "selection": (
            "Reuse the sealed 004 snapshots and cutoff. Require a public pro match after "
            "historical closure, duration >=900s, ended >=2h before discovery. Exclude 001 "
            "through 005, cloud smoke and U133. Descending start time then match ID. "
            "First 36 available or all when exhausted. Validation only, no replacement."
        ),
        "previous_plan_sha256": [*prior["previous_plan_sha256"], attribution.PLAN],
        "cloud_smoke_excluded": prior["cloud_smoke_excluded"],
        "historical_study_closed_at": prior["historical_study_closed_at"],
        "discovery_as_of_unix": prior["discovery_as_of_unix"],
        "sources_sha256": prior["sources_sha256"],
        "eligible_before_probe": len(ordered),
        "availability_checks": checked,
        "matches": list(reversed(selected)),
    }


def verify_selection(root, plan):
    if json_bytes(plan) != json_bytes(proposal(root)):
        raise ValueError("Discovery, receipt, selection order or registration changed")


def probe_sources(client, root):
    path = root / "proposal.json"
    if path.exists():
        plan = read_json(path)
        verify_selection(root, plan)
    else:
        plan = proposal(root, client)
        write_new(path, plan)
    return plan


def freeze(root, destination):
    plan = read_json(root / "proposal.json")
    verify_selection(root, plan)
    write_new(destination, plan)
    return plan


def download(client, root, plan_path):
    plan = read_json(plan_path)
    verify_selection(root, plan)
    write_new(root / "plan.json", plan_path.read_bytes(), raw=True)
    failed = []
    for row in plan["matches"]:
        mid = row["match_id"]
        try:
            old.retry(old.fetch, client, root, mid)
        except (ValueError, httpx.HTTPError) as exc:
            write_new(
                root / "failures" / f"{mid}-{time.time_ns()}.json",
                {"match_id": mid, "error": str(exc)},
            )
            failed.append(mid)
        else:
            print(mid, "downloaded", flush=True)
    if failed:
        raise ValueError(f"Unavailable fixed IDs: {failed}")


def verify(root, plan_path):
    plan = read_json(plan_path)
    verify_selection(root, plan)
    if file_hash(plan_path) != file_hash(root / "plan.json"):
        raise ValueError("Local plan differs from frozen plan")
    entries = []
    for row in plan["matches"]:
        mid = row["match_id"]
        receipt = root / "downloads" / f"{mid}.json"
        record = read_json(receipt)
        entry = {
            "match_id": mid,
            "split": "validation",
            "size_bytes": record["size_bytes"],
            "archive_sha256": record["sha256"],
            "receipt_sha256": file_hash(receipt),
        }
        # Same archive, metadata and signature contract as 005.
        try:
            attribution._check_demo(root, plan, entry)
        except ValueError as exc:
            raise ValueError(f"Archive or receipt changed for {mid}") from exc
        entries.append(entry)
    result = {
        "schema": "carry-clock-download-inventory/1",
        "plan_sha256": file_hash(plan_path),
        "sources_sha256": plan["sources_sha256"],
        "matches": entries,
        "bytes_by_split": {"validation": sum(e["size_bytes"] for e in entries)},
    }
    write_new(root / "download-summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("probe", "freeze", "download", "verify"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args()
    with collection_lock(args.root, network_access=args.command in ("probe", "download")):
        if args.command == "freeze":
            print(len(freeze(args.root, args.plan)["matches"]), file_hash(args.plan))
        elif args.command == "verify":
            print(verify(args.root, args.plan)["bytes_by_split"])
        else:
            budget = RequestBudget(BUDGETS["direct"])
            hooks = {"request": [budget.before], "response": [budget.after]}
            with httpx.Client(event_hooks=hooks, timeout=60, follow_redirects=False) as client:
                if args.command == "probe":
                    print(len(probe_sources(client, args.root)["matches"]), "available matches")
                else:
                    download(client, args.root, args.plan)


if __name__ == "__main__":
    main()
