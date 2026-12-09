"""No-network regressions for the discovery audit's budget and restart failures.

The root-state reset guard is covered by test_review_study_registry. These tests
exercise the complete discover path using its existing synthetic HTTP fixture;
no original replay, real metadata, study root or held-out payload is opened.
"""

import json
from pathlib import Path

import pytest
from test_review_study_collection import environment

from dota_items.contracts.review_study import LIMITS
from dota_items.data import review_study_registry
from dota_items.data.review_study_registry import load, read_registry, storage_bytes
from dota_items.workflow import review_study_collection as collection


class InterruptedDiscovery(RuntimeError):
    """An interrupted process does not reach its next registry commit."""


class EndOfSyntheticCandidates(RuntimeError):
    """Stop after the saved candidates, without consuming real discovery pages."""


@pytest.fixture(autouse=True)
def isolated_authorization(tmp_path, monkeypatch):
    monkeypatch.setattr(
        review_study_registry, "AUTHORIZATION_ANCHOR", tmp_path / "authorization" / "study.json"
    )


@pytest.mark.parametrize(
    "stage,expected_calls,counter",
    [
        ("snapshot", [], "snapshot_requests"),
        ("anchor", ["snapshot"], "anchor_requests"),
        ("page", ["snapshot", "anchor"], "candidate_pages"),
        ("metadata", ["snapshot", "anchor", "page"], "metadata_requests"),
    ],
)
def test_remaining_storage_is_rechecked_before_each_remote_stage(
    tmp_path, monkeypatch, stage, expected_calls, counter
):
    environment(monkeypatch)
    calls = []
    original_json = collection.network.get_json
    original_explorer = collection._explorer
    original_budget = collection.require_storage_budget

    def get_json(client, url, **kwargs):
        calls.append("snapshot" if url == collection.OFFICIAL_PATCH_URL else "metadata")
        return original_json(client, url, **kwargs)

    def explorer(root, client, query, **kwargs):
        calls.append("anchor" if "max(match_id)" in query else "page")
        return original_explorer(root, client, query, **kwargs)

    def remaining(root):
        state = load(Path(root) / "registry.json")
        exhausted = {
            "snapshot": True,
            "anchor": "snapshot" in state,
            "page": state["cursor"] is not None,
            "metadata": "pending_candidates" in state,
        }[stage]
        if exhausted:
            # Metadata, counters and retained diagnostics still need their reserve.
            # Simulating the measured total avoids allocating a 60-GiB test file.
            return {
                "download_bytes": 0,
                "derived_bytes": LIMITS["derived_bytes"] - 2 * 1024**2,
            }
        return original_budget(root)

    monkeypatch.setattr(collection.network, "get_json", get_json)
    monkeypatch.setattr(collection, "_explorer", explorer)
    monkeypatch.setattr(collection, "require_storage_budget", remaining)
    with pytest.raises(ValueError, match="storage exhausted before request"):
        collection.discover(tmp_path)
    assert calls == expected_calls
    assert read_registry(tmp_path)["counters"][counter] == 0


def test_full_discovery_drains_pilot_deferred_candidates_before_requesting_new_page(
    tmp_path, monkeypatch
):
    parts, requests = environment(monkeypatch)
    collection.discover(tmp_path)
    prior = read_registry(tmp_path)
    deferred = {row["match_id"] for row in prior["deferred_candidates"]}
    assert deferred and deferred <= set(parts["evaluation"])
    assert deferred.isdisjoint(prior["seen"])
    for mid in deferred:
        assert not any(url.endswith(f"/matches/{mid}") for url in requests)

    pilot_checks = []

    def accepted_pilot(root, registry):
        # Only this scheduling regression substitutes the pilot acceptance gate.
        # Real pilot lineage/gate behavior has separate processing coverage.
        pilot_checks.append(str(root))
        assert registry["evaluation_state"] == "sealed"

    def next_page(*_args, **_kwargs):
        raise EndOfSyntheticCandidates

    monkeypatch.setattr(collection, "require_pilot", accepted_pilot)
    monkeypatch.setattr(collection, "_explorer", next_page)
    with pytest.raises(EndOfSyntheticCandidates):
        collection.discover(tmp_path, pilot=False)
    resumed = read_registry(tmp_path)
    assert len(pilot_checks) == 1
    assert not resumed.get("deferred_candidates")
    assert not resumed.get("pending_candidates")
    assert {str(mid) for mid in deferred} <= set(resumed["matches"])
    assert resumed["counters"]["metadata_requests"] == 40
    assert resumed["counters"]["candidate_pages"] == prior["counters"]["candidate_pages"] + 1
    for mid in (*parts["development"], *parts["evaluation"]):
        assert sum(url.endswith(f"/matches/{mid}") for url in requests) == 1


def test_orphan_snapshot_is_retained_and_restart_uses_a_new_charged_attempt(tmp_path, monkeypatch):
    _, requests = environment(monkeypatch)
    original_save = collection.save_registry

    def interrupt_after_source_write(root, registry):
        if "snapshot" in registry:
            raise InterruptedDiscovery
        return original_save(root, registry)

    monkeypatch.setattr(collection, "save_registry", interrupt_after_source_write)
    with pytest.raises(InterruptedDiscovery):
        collection.discover(tmp_path)
    orphan = tmp_path / "source-attempts" / "patches-1.json"
    first_bytes = orphan.read_bytes()
    interrupted = read_registry(tmp_path)
    assert interrupted["counters"]["snapshot_requests"] == 1
    assert "snapshot" not in interrupted
    assert interrupted["cursor"] is None

    monkeypatch.setattr(collection, "save_registry", original_save)
    original_json = collection.network.get_json

    def changed_snapshot(client, url, **kwargs):
        raw, value = original_json(client, url, **kwargs)
        if url == collection.OFFICIAL_PATCH_URL:
            value = {**value, "synthetic_response_revision": 2}
            raw = json.dumps(value).encode()
        return raw, value

    monkeypatch.setattr(collection.network, "get_json", changed_snapshot)
    result = collection.discover(tmp_path)
    resumed = read_registry(tmp_path)
    current = Path(resumed["snapshot"]["path"])
    assert orphan.read_bytes() == first_bytes
    assert current == tmp_path / "source-attempts" / "patches-2.json"
    assert current.read_bytes() != first_bytes
    assert result["counters"]["snapshot_requests"] == 2
    assert sum(url == collection.OFFICIAL_PATCH_URL for url in requests) == 2
    assert result["counts"] == {"development": 30, "evaluation": 0}
    assert storage_bytes(tmp_path)["derived_bytes"] >= len(first_bytes) + current.stat().st_size


def test_orphan_anchor_is_retained_and_restart_does_not_reset_source_attempts(
    tmp_path, monkeypatch
):
    _, requests = environment(monkeypatch)
    original_save = collection.save_registry

    def interrupt_before_cursor_commit(root, registry):
        if registry["cursor"] is not None:
            raise InterruptedDiscovery
        return original_save(root, registry)

    monkeypatch.setattr(collection, "save_registry", interrupt_before_cursor_commit)
    with pytest.raises(InterruptedDiscovery):
        collection.discover(tmp_path)
    orphan = tmp_path / "discovery" / "anchor-1.json"
    first_bytes = orphan.read_bytes()
    interrupted = read_registry(tmp_path)
    assert interrupted["counters"]["anchor_requests"] == 1
    assert interrupted["counters"]["snapshot_requests"] == 1
    assert interrupted["cursor"] is None
    assert "snapshot" in interrupted

    monkeypatch.setattr(collection, "save_registry", original_save)
    original_explorer = collection._explorer

    def changed_anchor(root, client, query, **kwargs):
        raw, rows = original_explorer(root, client, query, **kwargs)
        if "max(match_id)" in query:
            rows = [{"max_id": rows[0]["max_id"] + 99}]
            raw = json.dumps({"rows": rows}).encode()
        return raw, rows

    monkeypatch.setattr(collection, "_explorer", changed_anchor)
    result = collection.discover(tmp_path)
    current = tmp_path / "discovery" / "anchor-2.json"
    assert orphan.read_bytes() == first_bytes
    assert current.read_bytes() != first_bytes
    assert result["counters"]["anchor_requests"] == 2
    assert result["counters"]["snapshot_requests"] == 1
    assert sum(url == collection.OFFICIAL_PATCH_URL for url in requests) == 1
    assert result["counts"] == {"development": 30, "evaluation": 0}
    assert read_registry(tmp_path)["cursor"] is not None
    assert storage_bytes(tmp_path)["derived_bytes"] >= len(first_bytes) + current.stat().st_size
