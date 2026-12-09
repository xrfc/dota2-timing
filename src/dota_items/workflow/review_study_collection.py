"""Approved 7.42a research collection with cumulative budgets and sealed partitions."""

import hashlib
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx

from dota_items.contracts.replay_collection import (
    OFFICIAL_PATCH_URL,
    PatchWindow,
    validate_match_metadata,
)
from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.awareness_split import is_holdout
from dota_items.data.review_study_artifacts import require_pilot
from dota_items.data.review_study_registry import (
    atomic,
    canonical,
    initialize,
    load,
    read_registry,
    record_event,
    require_storage_budget,
    reserve,
    save_registry,
    study_lock,
)
from dota_items.data.source_io import read_source_bytes
from dota_items.sources import replay_collection_io as network
from dota_items.sources.opendota_budget import BudgetPaused, RequestBudget
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import BUDGETS, collection_lock

# Already used engineering observations must not be relabelled as independent research.
EXCLUDED_ENGINEERING_MATCHES = frozenset((9113015077, 9113015048, 9113014938))


def _clients(route):
    if route not in ("direct", "proxy") or os.environ.get("OPENDOTA_API_KEY"):
        raise ValueError("Study uses the approved anonymous direct/proxy routes only")
    return network.clients(
        RequestBudget(BUDGETS[route]), proxy="http://127.0.0.1:7890" if route == "proxy" else None
    )


def _safe_error(error):
    result = {"type": type(error).__name__}
    if isinstance(error, httpx.HTTPStatusError):
        result["status_code"] = error.response.status_code
    elif isinstance(error, (ValueError, BudgetPaused)):
        # Do not expose replay URLs, player metadata or HTTP response bodies.
        result["message"] = str(error)[:250] if "http" not in str(error) else "Request failed"
    return result


def _source_limit(root, maximum=64 * 1024**2):
    available = LIMITS["derived_bytes"] - require_storage_budget(root)["derived_bytes"]
    if available <= 2 * 1024**2:
        raise ValueError("Research derived storage exhausted before request")
    return min(maximum, available - 2 * 1024**2)


def _explorer(root, client, query, *, deadline):
    raw, value = network.get_json(
        client,
        network.API + "/explorer",
        params={"sql": query},
        max_bytes=_source_limit(root),
        deadline=deadline,
    )
    if type(value) is not dict or value.get("err") or not isinstance(value.get("rows"), list):
        raise ValueError("Invalid discovery response")
    return raw, value["rows"]


def _write_source(root, path, contents):
    if len(contents) > _source_limit(root):
        raise ValueError("Source response exceeds remaining derived storage")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())


def _snapshot(root, registry, plain, deadline):
    if "snapshot" not in registry:
        limit = _source_limit(root, 4 * 1024**2)
        reserve(root, registry, "snapshot_requests")
        raw, _ = network.get_json(plain, OFFICIAL_PATCH_URL, max_bytes=limit, deadline=deadline)
        path = (
            root / "source-attempts" / f"patches-{registry['counters']['snapshot_requests']}.json"
        )
        _write_source(root, path, raw)
        window = PatchWindow.from_snapshot(
            raw, patch=PATCH, retrieved_at=datetime.now(UTC).isoformat()
        )
        registry["snapshot"] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
        registry["patch_window"] = window.to_dict()
        registry["bounds"] = window.discovery_bounds(now=int(time.time()))
        save_registry(root, registry)
    path = Path(registry["snapshot"]["path"])
    if file_hash(path) != registry["snapshot"]["sha256"]:
        raise ValueError("Pinned official patch snapshot changed")
    window = PatchWindow.from_dict(registry["patch_window"])
    if (
        PatchWindow.from_snapshot(
            read_source_bytes(path),
            patch=PATCH,
            retrieved_at=window.retrieved_at,
            boundary_buffer_seconds=window.boundary_buffer_seconds,
        )
        != window
    ):
        raise ValueError("Registered exact patch window changed")
    return window


def _counts(registry, status=None):
    return {
        part: sum(
            item["partition"] == part and (status is None or item["status"] in status)
            for item in registry["matches"].values()
        )
        for part in ("development", "evaluation")
    }


def discover(root, *, route="proxy", pilot=True, max_seconds=900):
    """Persist identity/partition before downloading; no replay payload is read here."""
    root = Path(root).resolve()
    initialize(root)
    with study_lock(root), collection_lock(root / "network-lock", network_access=True):
        registry = read_registry(root)
        require_storage_budget(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Cannot expand a study after evaluation has started")
        if not pilot:
            require_pilot(root, registry)
        deadline = time.monotonic() + max_seconds
        api, plain = _clients(route)
        targets = {"development": 30 if pilot else 140, "evaluation": 0 if pilot else 60}
        try:
            window = _snapshot(root, registry, plain, deadline)
            if registry["cursor"] is None:
                _source_limit(root)
                reserve(root, registry, "anchor_requests")
                raw, anchor = _explorer(
                    root,
                    api,
                    "SELECT max(match_id) AS max_id FROM public_matches",
                    deadline=deadline,
                )
                atomic(
                    root / "discovery" / f"anchor-{registry['counters']['anchor_requests']}.json",
                    {
                        "response_sha256": hashlib.sha256(raw).hexdigest(),
                        "rows": anchor,
                    },
                    immutable=True,
                )
                if (
                    not anchor
                    or type(anchor[0].get("max_id")) is not int
                    or anchor[0]["max_id"] <= 0
                ):
                    raise ValueError("Invalid discovery anchor")
                registry["cursor"] = anchor[0]["max_id"] - int(
                    max(0, time.time() - registry["bounds"]["start_upper"]) / 3600 * 52_000
                )
                save_registry(root, registry)
            pending = registry.get("pending_candidates", [])
            if not pilot:
                pending = registry.pop("deferred_candidates", []) + pending
                registry["pending_candidates"] = pending
                save_registry(root, registry)
            while time.monotonic() < deadline:
                counts = _counts(registry, {"planned", "downloaded", "parsed", "prepared"})
                if all(counts[p] >= targets[p] for p in targets):
                    break
                if not pending:
                    _source_limit(root)
                    reserve(root, registry, "candidate_pages")
                    query = network.discovery_sql(
                        registry["bounds"], registry["cursor"], min_duration=900
                    )
                    raw, pending = _explorer(root, api, query, deadline=deadline)
                    if any(
                        type(row) is not dict
                        or type(row.get("match_id")) is not int
                        or row["match_id"] <= 0
                        for row in pending
                    ):
                        raise ValueError("Invalid candidate identity")
                    page_value = {
                        "query": query,
                        "response_sha256": hashlib.sha256(raw).hexdigest(),
                        "rows": pending,
                    }
                    _write_source(
                        root,
                        root
                        / "discovery"
                        / f"page-{registry['counters']['candidate_pages']:03}.json",
                        canonical(page_value),
                    )
                    registry["cursor"] = (
                        min(row["match_id"] for row in pending)
                        if pending
                        else max(1, registry["cursor"] - 999_999)
                    )
                    registry["pending_candidates"] = pending
                    save_registry(root, registry)
                    if not pending:
                        continue
                row = pending.pop(0)
                registry["pending_candidates"] = pending
                mid = row["match_id"]
                if mid in registry["seen"]:
                    save_registry(root, registry)
                    continue
                part = partition_for(mid)
                # Preserve unexamined held-out metadata candidates during the development pilot.
                if counts[part] >= targets[part]:
                    deferred = registry.setdefault("deferred_candidates", [])
                    if mid not in {candidate["match_id"] for candidate in deferred}:
                        deferred.append(row)
                    save_registry(root, registry)
                    continue
                registry["seen"].append(mid)
                save_registry(root, registry)
                if is_holdout(mid) or mid in EXCLUDED_ENGINEERING_MATCHES:
                    record_event(
                        root, "candidate_excluded", match_id=mid, reason="prior_reservation"
                    )
                    continue
                reasons = window.match_time_reasons(
                    row.get("start_time"), row.get("duration"), registry["bounds"]
                )
                if reasons:
                    record_event(root, "candidate_excluded", match_id=mid, reasons=reasons)
                    continue
                limit = _source_limit(root)
                reserve(root, registry, "metadata_requests")
                try:
                    raw, meta = network.get_json(
                        api, network.API + f"/matches/{mid}", max_bytes=limit, deadline=deadline
                    )
                    path = root / "metadata" / f"{mid}.json"
                    _write_source(root, path, raw)
                    reasons = validate_match_metadata(
                        meta, row, window, bounds=registry["bounds"], min_duration=900, min_rank=70
                    )
                    if not network.replay_url_allowed(meta.get("replay_url")):
                        reasons.append("no_replay_url")
                    if reasons:
                        record_event(root, "metadata_rejected", match_id=mid, reasons=reasons)
                        continue
                    registry["matches"][str(mid)] = {
                        "partition": part,
                        "status": "planned",
                        "discovery": row,
                        "metadata": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()},
                        "ordinal": len(registry["matches"]),
                    }
                    save_registry(root, registry)
                except BudgetPaused:
                    raise
                except (httpx.HTTPError, OSError, ValueError) as error:
                    record_event(root, "metadata_failed", match_id=mid, error=_safe_error(error))
            return {
                "counts": _counts(registry),
                "counters": registry["counters"],
                "targets": targets,
                "phase": "pilot" if pilot else "full",
            }
        except (BudgetPaused, httpx.HTTPError, OSError, ValueError) as error:
            record_event(root, "discovery_stopped", error=_safe_error(error))
            raise
        finally:
            api.close()
            plain.close()


def release_deferred_candidates(root):
    """Start full discovery only after the caller has accepted the development pilot."""
    with study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Evaluation has already started")
        require_pilot(root, registry)
        registry["pending_candidates"] = registry.pop("deferred_candidates", []) + registry.get(
            "pending_candidates", []
        )
        save_registry(root, registry)


def download(root, *, route="proxy", partition="development", target=30, max_seconds=1800):
    root = Path(root).resolve()
    if partition not in ("development", "evaluation"):
        raise ValueError("Unknown study partition")
    quota = LIMITS[f"{partition}_matches"]
    if type(target) is not int or target <= 0 or target > quota:
        raise ValueError("Target exceeds the registered partition quota")
    with study_lock(root), collection_lock(root / "network-lock", network_access=True):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Cannot download after independent evaluation starts")
        if target > LIMITS["pilot_matches"] or partition == "evaluation":
            require_pilot(root, registry)
        deadline = time.monotonic() + max_seconds
        api, plain = _clients(route)
        try:
            for mid, item in sorted(
                registry["matches"].items(), key=lambda pair: pair[1]["ordinal"]
            ):
                if time.monotonic() >= deadline:
                    break
                if _counts(registry, {"downloaded", "parsed", "prepared"})[partition] >= target:
                    break
                if item["partition"] != partition or item["status"] != "planned":
                    continue
                totals = require_storage_budget(root)
                metadata = item["metadata"]
                if file_hash(Path(metadata["path"])) != metadata["sha256"]:
                    raise ValueError("Registered metadata changed")
                meta = load(metadata["path"])
                reserve(root, registry, "download_attempts")
                path = root / "downloads" / mid / (uuid.uuid4().hex + ".dem.bz2")
                item["status"] = "download_started"
                save_registry(root, registry)
                try:
                    reference = network.download(
                        plain,
                        meta["replay_url"],
                        path,
                        max_bytes=min(
                            512 * 1024**2, LIMITS["download_bytes"] - totals["download_bytes"]
                        ),
                        deadline=deadline,
                    )
                    item.update(status="downloaded", demo=reference)
                    save_registry(root, registry)
                    record_event(
                        root,
                        "download_completed",
                        match_id=int(mid),
                        partition=partition,
                        bytes=reference["size_bytes"],
                    )
                except BudgetPaused:
                    raise
                except (httpx.HTTPError, OSError, ValueError, TimeoutError) as error:
                    item["status"] = "download_failed"
                    save_registry(root, registry)
                    record_event(
                        root, "download_failed", match_id=int(mid), error=_safe_error(error)
                    )
            return {
                "counts": _counts(registry, {"downloaded", "parsed", "prepared"}),
                "counters": registry["counters"],
                "storage": require_storage_budget(root),
            }
        finally:
            api.close()
            plain.close()
