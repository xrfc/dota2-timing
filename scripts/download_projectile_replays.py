"""Fetch the public replays in a preregistered flight-calibration plan."""

import argparse
import json
import os
from pathlib import Path
from time import time_ns
from uuid import uuid4

import httpx

from dota_items.data.awareness_split import is_holdout
from dota_items.sources import replay_collection_io as net
from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new


def match_ids(plan):
    if plan.get("schema") != "projectile-flight-plan/1":
        raise ValueError("Unknown plan format")
    rows = plan["matches"]
    ids = [row["match_id"] for row in rows]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Expected one entry per match")
    for row in rows:
        mid = row["match_id"]
        if type(mid) is not int or mid <= 0 or is_holdout(mid):
            raise ValueError("Invalid or reserved match")
        if row["split"] not in {"development", "validation"}:
            raise ValueError("Unknown split")
    return ids


def fetch(client, root, mid):
    meta_path = root / "metadata" / f"{mid}.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_bytes())
    else:
        raw, meta = net.get_json(client, f"{net.API}/matches/{mid}")
        if meta.get("match_id") != mid or not net.replay_url_allowed(meta.get("replay_url")):
            raise ValueError(f"No approved replay URL for {mid}")
        write_new(meta_path, raw, raw=True)
    url = meta.get("replay_url")
    if meta.get("match_id") != mid or not net.replay_url_allowed(url):
        raise ValueError(f"Invalid cached metadata for {mid}")
    archive = root / "demos" / f"{mid}.dem.bz2"
    receipt = root / "downloads" / f"{mid}.json"
    record = None
    if receipt.exists():
        record = json.loads(receipt.read_bytes())
        if (
            record["url"] != url
            or record["match_id"] != mid
            or file_hash(meta_path) != record["metadata_sha256"]
        ):
            raise ValueError(f"Archive or metadata changed for {mid}")
        if archive.is_file():
            if (
                archive.stat().st_size != record["size_bytes"]
                or file_hash(archive) != record["sha256"]
            ):
                raise ValueError(f"Archive changed for {mid}")
            return
    # Each retry uses its own temporary name. Keep failed attempts for diagnosis.
    archive.parent.mkdir(parents=True, exist_ok=True)
    attempt = archive.with_name(f"{mid}-{uuid4().hex}.download")
    result = net.download(client, url, attempt, max_bytes=256 * 1024**2)
    if record is not None and (
        result["sha256"] != record["sha256"] or result["size_bytes"] != record["size_bytes"]
    ):
        raise ValueError(f"Re-downloaded archive differs from receipt for {mid}")
    if archive.exists():
        if file_hash(archive) != result["sha256"]:
            raise ValueError(f"Conflicting archive already exists for {mid}")
    else:
        os.link(attempt, archive)
    write_new(
        receipt,
        {
            "match_id": mid,
            "url": url,
            "sha256": result["sha256"],
            "size_bytes": result["size_bytes"],
            "metadata_sha256": file_hash(meta_path),
        },
    )
    attempt.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    plan_bytes = args.plan.read_bytes()
    ids = match_ids(json.loads(plan_bytes))
    with collection_lock(args.root, network_access=True):
        write_new(args.root / "plan.json", plan_bytes, raw=True)
        budget = RequestBudget(BUDGETS["direct"])
        hooks = {"request": [budget.before], "response": [budget.after]}
        with httpx.Client(event_hooks=hooks, timeout=60) as client:
            failures = []
            for mid in ids:
                try:
                    fetch(client, args.root, mid)
                except (httpx.HTTPError, ValueError) as error:
                    failures.append(mid)
                    diagnostic = {"match_id": mid, "error": str(error)}
                    write_new(args.root / "failures" / f"{mid}-{time_ns()}.json", diagnostic)
                    print(mid, error, flush=True)
                else:
                    print(mid, "verified download", flush=True)
            if failures:
                parser.exit(1, f"Unavailable planned matches: {failures}\n")


if __name__ == "__main__":
    main()
