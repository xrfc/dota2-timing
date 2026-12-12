"""Register fresh public matches from the sealed 004 listing and verify opaque replays."""

import argparse
import time
from pathlib import Path

import download_carry_calibration as previous
import download_carry_timing as old
import httpx

from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash, json_bytes, read_json
from dota_items.workflow.carry_calibration import PLAN as PRIOR_SHA256
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new

ROOT = old.REPO / "data/carry-attribution-005"
PLAN = old.REPO / "configs/replay/carry-attribution-plan-005.json"
SCHEMA = "carry-attribution-plan/5"
COUNT = 20


def candidates():
    """Reuse only 004's discovery inputs, never its replay data or validation results."""
    source = previous.ROOT
    if file_hash(previous.PLAN) != PRIOR_SHA256:
        raise ValueError("Fourth cohort registration changed")
    plan = read_json(previous.PLAN)
    if (
        plan["previous_plan_sha256"] != [file_hash(p) for p in previous.PRIOR_PLANS]
        or plan["cloud_smoke_excluded"] != list(previous.CLOUD_IDS)
        or plan["historical_study_closed_at"] != read_json(previous.CLOSED)["checked_at"]
        or plan["discovery_as_of_unix"] != read_json(source / "discovery-cutoff.json")["unix"]
        or plan["sources_sha256"] != file_hash(source / "sources.json")
        or plan["sources"] != read_json(source / "sources.json")
    ):
        raise ValueError("Prior registry, source index or discovery cutoff changed")
    # This also checks each of the seven snapshot digests and excludes 001 through 003.
    ordered = previous.candidates(source)
    if len(ordered) != plan["eligible_before_probe"]:
        raise ValueError("Public candidate list differs from the original discovery")
    used = {row["match_id"] for row in plan["matches"]}
    return plan, [row for row in ordered if row["match_id"] not in used]


def availability(root, row):
    mid = row["match_id"]
    path = root / "availability" / f"{mid}.json"
    meta = root / "metadata" / f"{mid}.json"
    check = read_json(path)
    if check["match_id"] != mid or type(check["available"]) is not bool:
        raise ValueError("Unexpected availability receipt")
    if meta.is_file():
        data = read_json(meta)
        if any(data.get(k) != row[k] for k in previous.PUBLIC_KEYS):
            raise ValueError(f"Metadata differs from the professional listing for {mid}")
        url = old.metadata(None, root, row)
    else:
        url = None
    if check["available"]:
        magic = bytes.fromhex(check["signature_hex"])
        if (
            not url
            or len(magic) != 4
            or not (magic.startswith(b"BZh") or magic == b"\x28\xb5\x2f\xfd")
        ):
            raise ValueError(f"Unverified probe for {mid}")
    elif check["reason"] == "no_advertised_replay_url":
        if not meta.is_file() or url:
            raise ValueError(f"Contradictory availability for {mid}")
    elif check["reason"] not in ("not_available_404", "not_available_410"):
        raise ValueError("Transient errors must not exclude a match")
    return {
        **check,
        "receipt_sha256": file_hash(path),
        "metadata_sha256": file_hash(meta) if meta.is_file() else None,
    }


def proposal(root, client=None):
    """Probe in order if requested. Offline, replay the exact same selection from receipts."""
    prior, ordered = candidates()
    selected, checked = [], []
    for row in ordered:
        if client is not None:
            old.retry(old.probe, client, root, row)
        result = availability(root, row)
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
            "through 004, cloud smoke and U133. Descending start time then match ID. "
            "First 20 available or all when exhausted. Validation only, no replacement."
        ),
        "previous_plan_sha256": [*prior["previous_plan_sha256"], PRIOR_SHA256],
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
        archive = root / "demos" / f"{mid}.dem.bz2"
        record = read_json(receipt)
        with archive.open("rb") as stream:
            signature = stream.read(4).hex()
        if (
            record["match_id"] != mid
            or record["url"] != old.metadata(None, root, row)
            or record["metadata_sha256"] != file_hash(root / "metadata" / f"{mid}.json")
            or record["sha256"] != file_hash(archive)
            or record["size_bytes"] != archive.stat().st_size
            or signature != read_json(root / "availability" / f"{mid}.json")["signature_hex"]
        ):
            raise ValueError(f"Archive or receipt changed for {mid}")
        entries.append(
            {
                "match_id": mid,
                "split": "validation",
                "size_bytes": record["size_bytes"],
                "archive_sha256": record["sha256"],
                "receipt_sha256": file_hash(receipt),
            }
        )
    result = {
        "schema": "carry-attribution-download-inventory/1",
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
