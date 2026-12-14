"""Lock a chronological public replay cohort by availability, then download the fixed IDs."""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from download_projectile_replays import fetch

from dota_items.data.awareness_split import is_holdout
from dota_items.sources import replay_collection_io as net
from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "data/carry-timing-002"
PLAN = REPO / "configs/replay/carry-timing-plan-002.json"
PREVIOUS = REPO / "configs/replay/projectile-flight-plan-001.json"
OLD_COHORT = REPO / "docs/acceptance/review-study-collection-20261203.json"
SCHEMA = "carry-timing-plan/2"
GROUPS = ["development"] * 30 + ["validation"] * 20


def candidates(rows, cutoff, previous, old_close):
    valid = []
    seen = set()
    for row in rows:
        mid, start, duration = (row[k] for k in ("match_id", "start_time", "duration"))
        if any(type(v) is not int or v <= 0 for v in (mid, start, duration)) or mid in seen:
            raise ValueError("Invalid or duplicate public match listing")
        seen.add(mid)
        if (
            mid not in previous
            and not is_holdout(mid)
            and max(cutoff - 7 * 86400, old_close + 1) <= start
            and start + duration <= cutoff - 7200
            and duration >= 900
        ):
            valid.append(row)
    return sorted(valid, key=lambda r: (r["start_time"], r["match_id"]), reverse=True)


def match_ids(plan):
    if plan["schema"] != SCHEMA or [r["split"] for r in plan["matches"]] != GROUPS:
        raise ValueError("Expected the frozen 30 development/20 validation assignments")
    rows = plan["matches"]
    starts = [(r["start_time"], r["match_id"]) for r in rows]
    ids = [r["match_id"] for r in rows]
    if (
        len(set(ids)) != len(rows)
        or any(type(i) is not int or i <= 0 or is_holdout(i) for i in ids)
        or starts != sorted(starts)
        or rows[29]["start_time"] >= rows[30]["start_time"]
    ):
        raise ValueError("Invalid identities or temporal split")
    previous = {r["match_id"] for r in json.loads(PREVIOUS.read_bytes())["matches"]}
    close = datetime.fromisoformat(json.loads(OLD_COHORT.read_bytes())["checked_at"]).timestamp()
    if previous.intersection(ids) or any(type(t) is not int or t <= close for t, _ in starts):
        raise ValueError("Prior cohort overlaps the fresh cohort")
    return ids


def metadata(client, root, row):
    mid = row["match_id"]
    path = root / "metadata" / f"{mid}.json"
    if path.is_file():
        value = json.loads(path.read_bytes())
    else:
        raw, value = net.get_json(client, f"{net.API}/matches/{mid}")
        if value.get("match_id") != mid:
            raise ValueError(f"Missing match identity {mid}")
        write_new(path, raw, raw=True)
    if any(value.get(k) != row[k] for k in ("match_id", "start_time", "duration")):
        raise ValueError(f"Metadata conflicts with the public listing for {mid}")
    url = value.get("replay_url")
    if url is None:
        return None
    if not net.replay_url_allowed(url) or not Path(urlsplit(url).path).name.startswith(f"{mid}_"):
        raise ValueError(f"Unrecognized source or match ID in replay URL for {mid}")
    return url


def probe(client, root, row):
    mid = row["match_id"]
    saved = root / "availability" / f"{mid}.json"
    if saved.is_file():
        return json.loads(saved.read_bytes())["available"]
    try:
        url = metadata(client, root, row)
        if url:
            # Read a signature only; a full-body response is closed before reading the replay.
            with client.stream(
                "GET", url, headers={"Accept-Encoding": "identity"}, timeout=45
            ) as r:
                r.raise_for_status()
                prefix = next(r.iter_raw(chunk_size=4), b"")
                if r.status_code != 200 or not (
                    prefix.startswith(b"BZh") or prefix == b"\x28\xb5\x2f\xfd"
                ):
                    raise ValueError(f"Unexpected replay response for {mid}")
            result = {"available": True, "signature_hex": prefix.hex()}
        else:
            result = {"available": False, "reason": "no_advertised_replay_url"}
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code not in (404, 410):
            raise
        result = {"available": False, "reason": f"not_available_{exc.response.status_code}"}
    write_new(saved, {"match_id": mid, **result})
    return result["available"]


def prepare(client, root, destination):
    if destination.exists():
        raise FileExistsError("The plan already exists; use download to resume")
    snapshot = root / "pro-matches-01.json"
    if not snapshot.is_file():
        raw, _ = net.get_json(client, f"{net.API}/proMatches")
        write_new(snapshot, raw, raw=True)
    cutoff_file = root / "discovery-cutoff.json"
    if not cutoff_file.exists():
        write_new(cutoff_file, {"unix": int(snapshot.stat().st_mtime)})
    cutoff = json.loads(cutoff_file.read_bytes())["unix"]
    previous = {r["match_id"] for r in json.loads(PREVIOUS.read_bytes())["matches"]}
    close = int(
        datetime.fromisoformat(json.loads(OLD_COHORT.read_bytes())["checked_at"]).timestamp()
    )
    selected = []
    for row in candidates(json.loads(snapshot.read_bytes()), cutoff, previous, close):
        available = retry(probe, client, root, row)
        print(row["match_id"], "available" if available else "unavailable", flush=True)
        if available:
            selected.append({k: row[k] for k in ("match_id", "start_time", "duration")})
        if len(selected) == len(GROUPS):
            break
    if len(selected) < len(GROUPS):
        raise ValueError(f"Only {len(selected)} eligible downloadable matches; no plan frozen")
    rows = [{**r, "split": split} for r, split in zip(reversed(selected), GROUPS, strict=True)]
    plan = {
        "schema": SCHEMA,
        "source": f"{net.API}/proMatches",
        "source_sha256": file_hash(snapshot),
        "discovery_as_of_unix": cutoff,
        "population": "recent public proMatches; no rank or role filter",
        "selection": (
            "Newest available by start_time, match_id; duration >= 900s, within 7 days of "
            "snapshot and ended >= 2 hours earlier. First 4 bytes must be compressed replay "
            "magic. Omit prior engineering IDs, U133 holdout and starts at/before historical "
            "study closure. No post-lock replacements."
        ),
        "prior_study_closed_at_unix": close,
        "previous_engineering_plan_sha256": file_hash(PREVIOUS),
        "availability_exclusions": [
            {"match_id": v["match_id"], "reason": v["reason"]}
            for f in sorted((root / "availability").glob("*.json"))
            if not (v := json.loads(f.read_bytes()))["available"]
        ],
        "matches": rows,
    }
    match_ids(plan)
    write_new(destination, plan)
    print(destination, file_hash(destination), flush=True)


def retry(operation, *args):
    for attempt in range(3):
        try:
            return operation(*args)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (500, 502, 503, 504) or attempt == 2:
                raise
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(2**attempt)


def inventory(root, plan_path):
    """Read back metadata, receipts and archived bytes without decompressing any replay."""
    plan = json.loads(plan_path.read_bytes())
    match_ids(plan)
    if file_hash(root / "plan.json") != file_hash(plan_path):
        raise ValueError("Downloaded cohort is bound to a different plan")
    entries = []
    sizes = {"development": 0, "validation": 0}
    for row in plan["matches"]:
        mid = row["match_id"]
        receipt = root / "downloads" / f"{mid}.json"
        record = json.loads(receipt.read_bytes())
        meta_path = root / "metadata" / f"{mid}.json"
        meta = json.loads(meta_path.read_bytes())
        archive = root / "demos" / f"{mid}.dem.bz2"
        with archive.open("rb") as stream:
            magic = stream.read(4)
        if not (magic.startswith(b"BZh") or magic == b"\x28\xb5\x2f\xfd"):
            raise ValueError(f"Invalid downloaded compression signature for {mid}")
        if (
            record["match_id"] != mid
            or any(meta[k] != row[k] for k in ("match_id", "start_time", "duration"))
            or record["url"] != meta["replay_url"]
            or not net.replay_url_allowed(record["url"])
            or record["metadata_sha256"] != file_hash(meta_path)
            or record["sha256"] != file_hash(archive)
            or record["size_bytes"] != archive.stat().st_size
        ):
            raise ValueError(f"Unexpected downloaded archive, metadata or receipt for {mid}")
        sizes[row["split"]] += record["size_bytes"]
        entries.append(
            {
                "match_id": mid,
                "split": row["split"],
                "size_bytes": record["size_bytes"],
                "archive_sha256": record["sha256"],
                "receipt_sha256": file_hash(receipt),
            }
        )
    result = {
        "schema": "carry-timing-download-inventory/1",
        "plan_sha256": file_hash(plan_path),
        "matches": entries,
        "bytes_by_split": sizes,
        "source": "opaque compressed archive verification",
    }
    write_new(root / "download-summary.json", result)
    return result


def download(client, root, plan_path):
    plan = json.loads(plan_path.read_bytes())
    match_ids(plan)
    write_new(root / "plan.json", plan_path.read_bytes(), raw=True)
    failures = []
    for row in plan["matches"]:
        mid = row["match_id"]
        try:
            if not retry(metadata, client, root, row):
                raise ValueError(f"Missing replay URL for {mid}")
            retry(fetch, client, root, mid)
            with (root / "demos" / f"{mid}.dem.bz2").open("rb") as stream:
                signature = stream.read(4)
            if not (signature.startswith(b"BZh") or signature == b"\x28\xb5\x2f\xfd"):
                raise ValueError(
                    f"Downloaded replay has an unexpected compression signature for {mid}"
                )
        except (ValueError, httpx.HTTPError) as exc:
            failures.append(mid)
            write_new(
                root / "failures" / f"{mid}-{time.time_ns()}.json",
                {"match_id": mid, "error": str(exc)},
            )
            print(mid, str(exc), flush=True)
        else:
            print(mid, "verified", row["split"], flush=True)
    if failures:
        raise ValueError(f"Unavailable fixed IDs: {failures}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "download", "verify"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args()
    if args.command == "verify":
        with collection_lock(args.root):
            totals = inventory(args.root, args.plan)["bytes_by_split"]
            print(json.dumps(totals))
        return
    with collection_lock(args.root, network_access=True):
        budget = RequestBudget(BUDGETS["direct"])
        hooks = {"request": [budget.before], "response": [budget.after]}
        with httpx.Client(event_hooks=hooks, timeout=60, follow_redirects=False) as client:
            if args.command == "prepare":
                prepare(client, args.root, args.plan)
            else:
                download(client, args.root, args.plan)


if __name__ == "__main__":
    main()
