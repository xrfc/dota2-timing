"""No-network collection tests for quotas, partitions, failure accounting and resume."""

import hashlib
import json
from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from dota_items.contracts.review_study import partition_for
from dota_items.data import review_study_registry
from dota_items.data.awareness_split import is_holdout
from dota_items.data.review_study_registry import initialize, read_registry, save_registry
from dota_items.workflow import review_study_collection as collection


@pytest.fixture(autouse=True)
def isolated_authorization(tmp_path, monkeypatch):
    monkeypatch.setattr(
        review_study_registry, "AUTHORIZATION_ANCHOR", tmp_path / "authorization" / "study.json"
    )


def environment(monkeypatch):
    parts = {"development": [], "evaluation": []}
    mid = 9_100_010_000
    while len(parts["development"]) < 30 or len(parts["evaluation"]) < 10:
        mid += 1
        part = partition_for(mid)
        if not is_holdout(mid) and len(parts[part]) < {"development": 30, "evaluation": 10}[part]:
            parts[part].append(mid)
    ids = sorted(parts["development"] + parts["evaluation"], reverse=True)
    rows = [
        {"match_id": mid, "start_time": 37000, "duration": 1000, "avg_rank_tier": 75} for mid in ids
    ]
    clients = (SimpleNamespace(close=lambda: None), SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(collection, "_clients", lambda route: clients)
    monkeypatch.setattr(collection, "collection_lock", lambda *a, **k: nullcontext())
    monkeypatch.setattr(collection.time, "time", lambda: 50000)
    monkeypatch.setattr(
        collection, "datetime", SimpleNamespace(now=lambda _tz: datetime.fromtimestamp(50000, UTC))
    )
    requests = []

    def get_json(client, url, **kwargs):
        requests.append(url)
        if url == collection.OFFICIAL_PATCH_URL:
            value = {
                "patches": [
                    {"patch_number": "7.42", "patch_timestamp": 20000},
                    {"patch_number": "7.42a", "patch_timestamp": 30000},
                ]
            }
        else:
            mid = int(url.rsplit("/", 1)[-1])
            value = {
                **next(row for row in rows if row["match_id"] == mid),
                "patch": 61,
                "lobby_type": 7,
                "game_mode": 22,
                "replay_url": f"https://replay123.valve.net/{mid}.dem.bz2",
                "players": [
                    {"player_slot": slot, "hero_id": i + 1}
                    for i, slot in enumerate([*range(5), *range(128, 133)])
                ],
            }
        return json.dumps(value).encode(), value

    def explorer(root, client, query, **kwargs):
        value = [{"max_id": max(ids) + 1}] if "max(match_id)" in query else rows
        return json.dumps({"rows": value}).encode(), list(value)

    monkeypatch.setattr(collection.network, "get_json", get_json)
    monkeypatch.setattr(collection, "_explorer", explorer)
    return parts, requests


def test_pilot_does_not_read_evaluation_metadata_and_is_resumable(tmp_path, monkeypatch):
    parts, requests = environment(monkeypatch)
    result = collection.discover(tmp_path)
    assert result["counts"] == {"development": 30, "evaluation": 0}
    assert result["counters"]["metadata_requests"] == 30
    assert result["counters"]["candidate_pages"] == 1
    assert not any(str(mid) in url for mid in parts["evaluation"] for url in requests)
    before = len(requests)
    assert collection.discover(tmp_path) == result
    assert len(requests) == before


def test_metadata_failures_are_charged_before_send(tmp_path, monkeypatch):
    environment(monkeypatch)
    initialize(tmp_path)
    original = collection.network.get_json

    def failed(client, url, **kwargs):
        if url != collection.OFFICIAL_PATCH_URL:
            assert read_registry(tmp_path)["counters"]["metadata_requests"] > 0
            raise ValueError("synthetic rejection")
        return original(client, url, **kwargs)

    monkeypatch.setattr(collection.network, "get_json", failed)
    with pytest.raises(ValueError, match="candidate_pages"):
        collection.discover(tmp_path)
    registry = read_registry(tmp_path)
    assert registry["counters"]["metadata_requests"] == 30
    assert registry["counters"]["candidate_pages"] == 60
    assert registry["matches"] == {}


def test_download_caps_target_and_does_not_touch_other_partition(tmp_path, monkeypatch):
    environment(monkeypatch)
    collection.discover(tmp_path)
    downloaded = []

    def download(client, url, path, **kwargs):
        assert read_registry(tmp_path)["counters"]["download_attempts"] == len(downloaded) + 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"demo")
        downloaded.append(url)
        return {"path": str(path), "sha256": hashlib.sha256(b"demo").hexdigest(), "size_bytes": 4}

    monkeypatch.setattr(collection.network, "download", download)
    result = collection.download(tmp_path, target=2)
    assert result["counts"] == {"development": 2, "evaluation": 0}
    assert result["storage"]["download_bytes"] == 8
    collection.download(tmp_path, target=2)
    assert len(downloaded) == 2


def test_download_failure_retains_partial_and_spends_attempt(tmp_path, monkeypatch):
    environment(monkeypatch)
    collection.discover(tmp_path)
    registry = read_registry(tmp_path)
    registry["counters"]["download_attempts"] = 299
    save_registry(tmp_path, registry)

    def download(client, url, path, **kwargs):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(path.suffix + ".partial").write_bytes(b"partial")
        raise ValueError("synthetic incomplete response")

    monkeypatch.setattr(collection.network, "download", download)
    with pytest.raises(ValueError, match="download_attempts"):
        collection.download(tmp_path)
    registry = read_registry(tmp_path)
    assert registry["counters"]["download_attempts"] == 300
    assert len(list(tmp_path.rglob("*.partial"))) == 1
    first = min(registry["matches"].values(), key=lambda item: item["ordinal"])
    assert first["status"] == "download_failed"


def test_no_collection_after_evaluation(tmp_path, monkeypatch):
    environment(monkeypatch)
    registry = initialize(tmp_path)
    registry["evaluation_state"] = "started"
    save_registry(tmp_path, registry)
    with pytest.raises(ValueError, match="evaluation"):
        collection.discover(tmp_path)
    with pytest.raises(ValueError, match="evaluation"):
        collection.download(tmp_path)
