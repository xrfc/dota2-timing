"""Collect an independent carry follow-up from the archived public proMatches listing."""

import argparse
import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import download_carry_timing as previous
import httpx

from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new

ROOT = previous.REPO / "data/carry-followup-003"
PLAN = previous.REPO / "configs/replay/carry-followup-plan-003.json"
SNAPSHOT = previous.ROOT / "pro-matches-01.json"
SCHEMA = "carry-followup-plan/3"
COUNT = 20


def read(path):
    return json.loads(path.read_bytes())


def selectable(rows, cutoff):
    excluded = {
        row["match_id"]
        for path in (previous.PREVIOUS, previous.PLAN)
        for row in read(path)["matches"]
    }
    closed = datetime.fromisoformat(read(previous.OLD_COHORT)["checked_at"])
    return previous.candidates(rows, cutoff, excluded, int(closed.timestamp()))


def validate_plan(plan):
    prior = read(previous.PLAN)
    if (
        plan["schema"] != SCHEMA
        or plan["source"] != prior["source"]
        or plan["historical_study_closed_at"] != read(previous.OLD_COHORT)["checked_at"]
        or plan["source_sha256"] != prior["source_sha256"]
        or plan["previous_plan_sha256"] != [file_hash(previous.PREVIOUS), file_hash(previous.PLAN)]
        or plan["source_snapshot_as_of_unix"] != prior["discovery_as_of_unix"]
        or plan["discovery_as_of_unix"] < plan["source_snapshot_as_of_unix"]
    ):
        raise ValueError("Follow-up sources disagree with the prior collection")
    rows = plan["matches"]
    if len(rows) != COUNT or any(row["split"] != "validation" for row in rows):
        raise ValueError("Expected twenty independent validation matches")
    if rows != list(reversed(selectable(rows, plan["discovery_as_of_unix"]))):
        raise ValueError("Invalid, overlapping or unordered follow-up cohort")
    valid = [r["match_id"] for r in plan["availability_checks"] if r["available"]]
    if valid != [r["match_id"] for r in reversed(rows)]:
        raise ValueError("Selection disagrees with registered availability checks")


def verify_selection(root, plan):
    validate_plan(plan)
    snapshot = root / "pro-matches-01.json"
    if file_hash(snapshot) != plan["source_sha256"]:
        raise ValueError("Original public discovery snapshot changed")
    ordered = selectable(read(snapshot), plan["discovery_as_of_unix"])
    checks = plan["availability_checks"]
    expected = [r["match_id"] for r in ordered[: len(checks)]]
    if (
        plan["eligible_before_probe"] != len(ordered)
        or expected != [r["match_id"] for r in checks]
        or not checks[-1]["available"]
    ):
        raise ValueError("Probes do not follow the original candidate ordering")
    by_id = {row["match_id"]: row for row in ordered}
    for row in plan["matches"]:
        original = by_id[row["match_id"]]
        if any(row[k] != original[k] for k in ("start_time", "duration")):
            raise ValueError("Selected match differs from its original listing")
    for check in checks:
        saved = root / "availability" / f"{check['match_id']}.json"
        record = read(saved)
        if (
            file_hash(saved) != check["receipt_sha256"]
            or record["match_id"] != check["match_id"]
            or record["available"] is not check["available"]
            or record.get("reason") != check.get("reason")
        ):
            raise ValueError("Availability receipt changed")


def prepare(client, root, destination, source):
    if destination.exists():
        raise FileExistsError("The plan is already frozen; use download or verify")
    prior = read(previous.PLAN)
    if file_hash(source) != prior["source_sha256"]:
        raise ValueError("Discovery source does not match the previously archived snapshot")
    snapshot = root / "pro-matches-01.json"
    write_new(snapshot, source.read_bytes(), raw=True)
    cutoff_file = root / "discovery-cutoff.json"
    if not cutoff_file.exists():
        write_new(cutoff_file, {"unix": int(time.time())})
    cutoff = read(cutoff_file)["unix"]
    ordered = selectable(read(snapshot), cutoff)
    selected, checks = [], []
    for row in ordered:
        mid = row["match_id"]
        available = previous.retry(previous.probe, client, root, row)
        receipt = root / "availability" / f"{mid}.json"
        check = {"match_id": mid, "available": available, "receipt_sha256": file_hash(receipt)}
        if available:
            selected.append({k: row[k] for k in ("match_id", "start_time", "duration")})
        else:
            check["reason"] = read(receipt)["reason"]
        checks.append(check)
        print(mid, "available" if available else check["reason"], flush=True)
        if len(selected) == COUNT:
            break
    if len(selected) < COUNT:
        raise ValueError(f"Only {len(selected)} independent matches available; no plan frozen")
    starts = [r["start_time"] for r in prior["matches"]]
    relation = Counter(
        "before"
        if r["start_time"] < min(starts)
        else "after"
        if r["start_time"] > max(starts)
        else "within"
        for r in selected
    )
    plan = {
        "schema": SCHEMA,
        "source": prior["source"],
        "source_sha256": file_hash(snapshot),
        "source_snapshot_as_of_unix": prior["discovery_as_of_unix"],
        "previous_plan_sha256": [file_hash(previous.PREVIOUS), file_hash(previous.PLAN)],
        "historical_study_closed_at": read(previous.OLD_COHORT)["checked_at"],
        "discovery_as_of_unix": cutoff,
        "selection": (
            "Use the original 002 proMatches snapshot. Exclude prior engineering and 002 IDs, "
            "reserved U133 matches and starts at/before historical cohort closure. Require "
            "duration >= 900s, start within 7 days and public end >= 2h before this discovery. "
            "Check newest start_time then highest match_id first. Take the first 20 with a "
            "replay URL and CDN archive signature. All are validation; no post-lock replacements."
        ),
        "eligible_before_probe": len(ordered),
        "relative_to_002_start_range": dict(relation),
        "availability_checks": checks,
        "matches": [{**row, "split": "validation"} for row in reversed(selected)],
    }
    verify_selection(root, plan)
    write_new(destination, plan)
    print(destination, file_hash(destination), flush=True)


def download(client, root, plan_path):
    plan = read(plan_path)
    validate_plan(plan)
    if (root / "pro-matches-01.json").is_file():
        verify_selection(root, plan)
    write_new(root / "plan.json", plan_path.read_bytes(), raw=True)
    failed = []
    for row in plan["matches"]:
        mid = row["match_id"]
        try:
            if not previous.retry(previous.metadata, client, root, row):
                raise ValueError("No advertised replay URL after cohort lock")
            previous.retry(previous.fetch, client, root, mid)
        except (ValueError, httpx.HTTPError) as error:
            failed.append(mid)
            write_new(
                root / "failures" / f"{mid}-{time.time_ns()}.json",
                {"match_id": mid, "error": str(error)},
            )
            print(mid, error, flush=True)
        else:
            print(mid, "downloaded", flush=True)
    if failed:
        raise ValueError(f"Unavailable fixed IDs: {failed}")


def verify(root, plan_path):
    plan = read(plan_path)
    verify_selection(root, plan)
    if file_hash(root / "plan.json") != file_hash(plan_path):
        raise ValueError("Downloads do not match the registered plan")
    entries = []
    for row in plan["matches"]:
        mid = row["match_id"]
        meta = root / "metadata" / f"{mid}.json"
        receipt = root / "downloads" / f"{mid}.json"
        archive = root / "demos" / f"{mid}.dem.bz2"
        saved = read(receipt)
        with archive.open("rb") as stream:
            signature = stream.read(4).hex()
        if not meta.is_file():
            raise ValueError(f"Missing archive metadata for {mid}")
        if (
            saved["match_id"] != mid
            or saved["url"] != previous.metadata(None, root, row)
            or saved["metadata_sha256"] != file_hash(meta)
            or saved["sha256"] != file_hash(archive)
            or saved["size_bytes"] != archive.stat().st_size
            or signature != read(root / "availability" / f"{mid}.json")["signature_hex"]
        ):
            raise ValueError(f"Archive, identity or receipt verification failed for {mid}")
        entries.append(
            {
                "match_id": mid,
                "split": row["split"],
                "size_bytes": saved["size_bytes"],
                "archive_sha256": saved["sha256"],
                "receipt_sha256": file_hash(receipt),
            }
        )
    summary = {
        "schema": "carry-followup-download-inventory/1",
        "plan_sha256": file_hash(plan_path),
        "source_sha256": plan["source_sha256"],
        "matches": entries,
        "bytes_by_split": {"validation": sum(e["size_bytes"] for e in entries)},
    }
    write_new(root / "download-summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "download", "verify"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    args = parser.parse_args()
    with collection_lock(args.root, network_access=args.command != "verify"):
        if args.command == "verify":
            print(verify(args.root, args.plan)["bytes_by_split"])
            return
        budget = RequestBudget(BUDGETS["direct"])
        hooks = {"request": [budget.before], "response": [budget.after]}
        with httpx.Client(event_hooks=hooks, timeout=60, follow_redirects=False) as client:
            if args.command == "prepare":
                prepare(client, args.root, args.plan, args.snapshot)
            else:
                download(client, args.root, args.plan)


if __name__ == "__main__":
    main()
