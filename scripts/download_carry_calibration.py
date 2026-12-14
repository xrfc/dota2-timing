"""Register an independent public professional replay cohort and verify the opaque archives."""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import download_carry_followup as followup
import download_carry_timing as old
import httpx

from dota_items.data.awareness_split import is_holdout
from dota_items.sources import replay_collection_io as net
from dota_items.sources.opendota_budget import RequestBudget
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import BUDGETS, collection_lock, write_new

ROOT = old.REPO / "data/carry-calibration-004"
PLAN = old.REPO / "configs/replay/carry-calibration-plan-004.json"
PRIOR_PLANS = (old.PREVIOUS, old.PLAN, followup.PLAN)
CLOSED = old.OLD_COHORT
CLOUD_IDS = (9133506103,)
CACHED = {
    "timing": followup.SNAPSHOT,
    "projectile": old.REPO / "data/projectile-calibration-001/pro-matches.json",
    "smoke": old.REPO / "data/cloud-replay-smoke/pro-matches.json",
}
SCHEMA = "carry-calibration-plan/4"
PUBLIC_KEYS = ("match_id", "start_time", "duration", "leagueid")
TRANSIENT = {500, 502, 503, 504, 520, 521, 522, 523, 524}
COUNT = 20


def read(path):
    return json.loads(path.read_bytes())


def close_time():
    return datetime.fromisoformat(read(CLOSED)["checked_at"]).timestamp()


def cutoff_time(root):
    path = root / "discovery-cutoff.json"
    if not path.exists():
        write_new(path, {"unix": int(time.time())})
    return read(path)["unix"]


def selectable(rows, cutoff):
    previous_ids = {r["match_id"] for p in PRIOR_PLANS for r in read(p)["matches"]}
    previous_ids.update(CLOUD_IDS)
    by_id = {}
    closed = close_time()
    for row in rows:
        mid, start, duration, league = (row.get(k) for k in PUBLIC_KEYS)
        if any(type(value) is not int or value <= 0 for value in (mid, start, duration)):
            raise ValueError("Invalid match identity or public time")
        if type(league) is not int or league <= 0:
            continue
        identity = {k: row[k] for k in PUBLIC_KEYS}
        if mid in by_id and identity != by_id[mid]:
            raise ValueError(f"Conflicting public listing for {mid}")
        if (
            mid not in previous_ids
            and not is_holdout(mid)
            and start > closed
            and (duration >= 900 and start + duration <= cutoff - 7200)
        ):
            by_id[mid] = identity
    return sorted(by_id.values(), key=lambda r: (r["start_time"], r["match_id"]), reverse=True)


def public_json(client, url, params):
    for i in range(3):
        try:
            return net.get_json(client, url, params=params)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in TRANSIENT or i == 2:
                raise
        except httpx.TransportError:
            if i == 2:
                raise
        time.sleep(2**i)


def supplemental_leagues(client, root, sources, failures):
    rows = [r for source in sources for r in read(root / source["file"])]
    eligible = selectable(rows, cutoff_time(root))
    if len(eligible) >= COUNT:
        return
    league_ids = list(dict.fromkeys(row["leagueid"] for row in eligible))
    for league_id in league_ids[:3]:
        base = net.API + f"/leagues/{league_id}"
        identity = root / f"league-{league_id}-identity.json"
        listing = root / f"league-{league_id}.json"
        url = base
        try:
            if not identity.is_file():
                raw, _ = public_json(client, base, {})
                write_new(identity, raw, raw=True)
            info = read(identity)
            if info.get("leagueid") != league_id or info.get("tier") not in {
                "professional",
                "premium",
            }:
                continue
            url = base + "/matches"
            if not listing.is_file():
                raw, _ = public_json(client, url, {})
                write_new(listing, raw, raw=True)
            league_rows = read(listing)
            if any(row.get("leagueid") != league_id for row in league_rows):
                raise ValueError("League listing contains a different league identity")
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if isinstance(
                exc, httpx.HTTPStatusError
            ) and exc.response.status_code not in TRANSIENT | {404}:
                raise
            failures.append({"url": url, "params": {}, "error": str(exc)})
            continue
        sources.append(
            {
                "kind": "registered_professional_league",
                "match_list_url": url,
                "file": listing.name,
                "sha256": file_hash(listing),
                "identity_url": base,
                "identity_file": identity.name,
                "identity_sha256": file_hash(identity),
                "leagueid": league_id,
                "name": info["name"],
                "tier": info["tier"],
            }
        )
        rows.extend(league_rows)
        if len(selectable(rows, cutoff_time(root))) >= COUNT:
            return


def collect_sources(client, root):
    cutoff_time(root)
    index = root / "sources.json"
    if index.exists():
        return read(index)
    sources, failures = [], []
    for name, path in CACHED.items():
        if not path.is_file():
            continue
        local = root / f"cached-{name}.json"
        write_new(local, path.read_bytes(), raw=True)
        sources.append(
            {"file": local.name, "sha256": file_hash(local), "kind": "archived_proMatches"}
        )
    cursor = None
    url = net.API + "/proMatches"
    for i in range(1, 51):
        local = root / f"pro-matches-{i:02}.json"
        params = {"less_than_match_id": cursor} if cursor is not None else {}
        try:
            if not local.exists():
                raw, _ = public_json(client, url, params)
                write_new(local, raw, raw=True)
            rows = read(local)
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code not in TRANSIENT:
                raise
            failures.append({"url": url, "params": params, "error": str(exc)})
            if i == 1 and sources:
                # When page one is down, continue older paging from the last public snapshot.
                cursor = min(r["match_id"] for r in read(root / sources[0]["file"]))
                continue
            break
        ids = [r["match_id"] for r in rows]
        if len(set(ids)) != len(ids) or (cursor is not None and any(mid >= cursor for mid in ids)):
            raise ValueError("Invalid public proMatches cursor or page identities")
        sources.append(
            {
                "file": local.name,
                "sha256": file_hash(local),
                "kind": "live_proMatches",
                "less_than_match_id": cursor,
            }
        )
        if not rows or max(r["start_time"] for r in rows) <= close_time():
            break
        cursor = min(ids)
    else:
        raise ValueError("Public proMatches pages did not reach historical closure")
    if not sources:
        raise ValueError("No public professional discovery sources")
    supplemental_leagues(client, root, sources, failures)
    report = {"source": url, "sources": sources, "unavailable_queries": failures}
    write_new(index, report)
    return report


def candidates(root):
    index = read(root / "sources.json")
    rows = []
    for source in index["sources"]:
        file = root / source["file"]
        if file.parent != root or file_hash(file) != source["sha256"]:
            raise ValueError("Public professional source changed")
        source_rows = read(file)
        if source["kind"] == "registered_professional_league":
            identity = root / source["identity_file"]
            if identity.parent != root or file_hash(identity) != source["identity_sha256"]:
                raise ValueError("Professional league registry changed")
            info = read(identity)
            if (
                info["tier"] not in {"professional", "premium"}
                or any(info[k] != source[k] for k in ("leagueid", "name", "tier"))
                or any(r.get("leagueid") != info["leagueid"] for r in source_rows)
            ):
                raise ValueError("League identity or professional tier changed")
        elif source["kind"] not in {"archived_proMatches", "live_proMatches"}:
            raise ValueError("Unrecognized professional discovery source")
        rows.extend(source_rows)
    return selectable(rows, read(root / "discovery-cutoff.json")["unix"])


def probe_sources(client, root):
    proposal = root / "proposal.json"
    if proposal.exists():
        return read(proposal)
    ordered = candidates(root)
    checked, selected = [], []
    for row in ordered:
        mid = row["match_id"]
        available = old.retry(old.probe, client, root, row)
        path = root / "availability" / f"{mid}.json"
        record = read(path)
        if available and read(root / "metadata" / f"{mid}.json").get("leagueid") != row["leagueid"]:
            raise ValueError(f"Match detail disagrees with professional league identity for {mid}")
        checked.append({**record, "receipt_sha256": file_hash(path)})
        if available:
            selected.append({**row, "split": "validation"})
        print(mid, "available" if available else record["reason"], flush=True)
        if len(selected) == COUNT:
            break
    plan = {
        "schema": SCHEMA,
        "selection": "Newest public professional starts then highest match_id, after historical "
        "closure, duration >=900s, finished >=2h before discovery. Exclude all three "
        "prior plans, cloud smoke and U133. First 20 available or all when exhausted. "
        "All validation; no post-lock replacement.",
        "previous_plan_sha256": [file_hash(p) for p in PRIOR_PLANS],
        "cloud_smoke_excluded": list(CLOUD_IDS),
        "historical_study_closed_at": read(CLOSED)["checked_at"],
        "discovery_as_of_unix": read(root / "discovery-cutoff.json")["unix"],
        "sources": read(root / "sources.json"),
        "sources_sha256": file_hash(root / "sources.json"),
        "eligible_before_probe": len(ordered),
        "availability_checks": checked,
        "matches": list(reversed(selected)),
    }
    write_new(proposal, plan)
    return plan


def verify_selection(root, plan):
    if (
        plan["schema"] != SCHEMA
        or plan["previous_plan_sha256"] != [file_hash(p) for p in PRIOR_PLANS]
        or plan["historical_study_closed_at"] != read(CLOSED)["checked_at"]
        or plan["cloud_smoke_excluded"] != list(CLOUD_IDS)
        or plan["discovery_as_of_unix"] != read(root / "discovery-cutoff.json")["unix"]
        or plan["sources_sha256"] != file_hash(root / "sources.json")
        or plan["sources"] != read(root / "sources.json")
    ):
        raise ValueError("Selection or prior cohort identity changed")
    ordered = candidates(root)
    checked = plan["availability_checks"]
    if plan["eligible_before_probe"] != len(ordered) or not 0 < len(checked) <= len(ordered):
        raise ValueError("Incomplete study proposal")
    selected = []
    for check, row in zip(checked, ordered, strict=False):
        mid = row["match_id"]
        path = root / "availability" / f"{mid}.json"
        record = read(path)
        if check != {**record, "receipt_sha256": file_hash(path)} or check["match_id"] != mid:
            raise ValueError("Candidate order or availability receipt changed")
        if check["available"] is True:
            selected.append({**row, "split": "validation"})
    if (
        plan["matches"] != list(reversed(selected))
        or not 0 < len(selected) <= COUNT
        or (len(selected) < COUNT and len(checked) != len(ordered))
        or (len(selected) == COUNT and not checked[-1]["available"])
    ):
        raise ValueError("Incorrect or incomplete validation cohort")


def freeze(root, destination):
    plan = read(root / "proposal.json")
    verify_selection(root, plan)
    write_new(destination, plan)
    return plan


def download(client, root, plan_path):
    plan = read(plan_path)
    verify_selection(root, plan)
    write_new(root / "plan.json", plan_path.read_bytes(), raw=True)
    failed = []
    for row in plan["matches"]:
        mid = row["match_id"]
        try:
            if not old.retry(old.metadata, client, root, row):
                raise ValueError("Missing advertised replay URL")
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
    plan = read(plan_path)
    verify_selection(root, plan)
    if file_hash(plan_path) != file_hash(root / "plan.json"):
        raise ValueError("Local plan differs from frozen plan")
    entries = []
    for row in plan["matches"]:
        mid = row["match_id"]
        meta = root / "metadata" / f"{mid}.json"
        receipt = root / "downloads" / f"{mid}.json"
        archive = root / "demos" / f"{mid}.dem.bz2"
        record = read(receipt)
        with archive.open("rb") as stream:
            signature = stream.read(4).hex()
        if not meta.is_file() or any(read(meta).get(k) != row[k] for k in PUBLIC_KEYS):
            raise ValueError(f"Professional match metadata disagrees for {mid}")
        if (
            record["match_id"] != mid
            or record["url"] != old.metadata(None, root, row)
            or record["metadata_sha256"] != file_hash(meta)
            or record["sha256"] != file_hash(archive)
            or record["size_bytes"] != archive.stat().st_size
            or signature != read(root / "availability" / f"{mid}.json")["signature_hex"]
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
        "schema": "carry-calibration-download-inventory/1",
        "plan_sha256": file_hash(plan_path),
        "sources_sha256": plan["sources_sha256"],
        "matches": entries,
        "bytes_by_split": {"validation": sum(e["size_bytes"] for e in entries)},
    }
    write_new(root / "download-summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("discover", "probe", "freeze", "download", "verify"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args()
    network = args.command in {"discover", "probe", "download"}
    with collection_lock(args.root, network_access=network):
        if args.command == "freeze":
            print(len(freeze(args.root, args.plan)["matches"]), file_hash(args.plan))
        elif args.command == "verify":
            print(verify(args.root, args.plan)["bytes_by_split"])
        else:
            budget = RequestBudget(BUDGETS["direct"])
            hooks = {"request": [budget.before], "response": [budget.after]}
            with httpx.Client(event_hooks=hooks, timeout=60, follow_redirects=False) as client:
                if args.command == "discover":
                    collect_sources(client, args.root)
                    print(len(candidates(args.root)), "eligible candidates")
                elif args.command == "probe":
                    print(len(probe_sources(client, args.root)["matches"]), "available matches")
                else:
                    download(client, args.root, args.plan)


if __name__ == "__main__":
    main()
