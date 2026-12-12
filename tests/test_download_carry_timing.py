import importlib.util
import json
from pathlib import Path

import httpx
import pytest

from dota_items.data.awareness_split import is_holdout

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(
        "carry_timing_test_cli", SCRIPTS / "download_carry_timing.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_plan_uses_distinct_recent_matches_and_chronology(collector):
    cutoff = 1800010000
    mids = [mid for mid in range(700, 850) if not is_holdout(mid)][:53]
    rows = [
        {"match_id": mid, "start_time": cutoff - 86400 + 10 * i, "duration": 1300}
        for i, mid in enumerate(mids)
    ]
    rows[1]["start_time"] = cutoff - 8 * 86400
    rows[2]["start_time"] = cutoff - 100
    selected = list(reversed(collector.candidates(rows, cutoff, {mids[0]}, 0)))
    assert len(selected) == 50
    plan = {
        "schema": collector.SCHEMA,
        "matches": [
            {**row, "split": split} for row, split in zip(selected, collector.GROUPS, strict=True)
        ],
    }
    assert collector.match_ids(plan) == mids[3:]
    plan["matches"][30]["start_time"] = plan["matches"][29]["start_time"]
    with pytest.raises(ValueError, match="temporal split"):
        collector.match_ids(plan)


def test_probe_and_download_keep_validation_archive_opaque(tmp_path, collector):
    mid = 9133506103
    row = {"match_id": mid, "duration": 1500, "start_time": 1800000000}
    url = f"http://replay272.valve.net/570/{mid}_123.dem.bz2"
    meta = {**row, "replay_url": url}
    signature = b"\x28\xb5\x2f\xfd"
    calls = []

    def serve(request):
        calls.append(request.url.host)
        if request.url.host == "api.opendota.com":
            return httpx.Response(200, json=meta)
        return httpx.Response(200, stream=httpx.ByteStream(signature + b"fixture only"))

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert collector.probe(client, tmp_path, row)
        assert not (tmp_path / "demos").exists()
        assert collector.probe(client, tmp_path, row)
        assert calls == ["api.opendota.com", "replay272.valve.net"]
        collector.fetch(client, tmp_path, mid)
        collector.fetch(client, tmp_path, mid)
        assert len(calls) == 3
    assert (tmp_path / "demos" / f"{mid}.dem.bz2").read_bytes().startswith(signature)


def test_probe_distinguishes_unavailable_identity_conflict_and_outage(collector, tmp_path):
    row = {"match_id": 100, "start_time": 1800000000, "duration": 1000}
    target = f"http://replay272.valve.net/570/{row['match_id']}_123.dem.bz2"

    def serve(request):
        if request.url.host == "api.opendota.com":
            return httpx.Response(200, json={**row, "replay_url": target})
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            collector.probe(client, tmp_path, row)
        assert not (tmp_path / "availability" / "100.json").exists()
        with pytest.raises(ValueError, match="conflicts"):
            collector.metadata(client, tmp_path, {**row, "start_time": 4})
        (tmp_path / "metadata" / "100.json").write_text(json.dumps({**row, "replay_url": None}))
        assert collector.probe(client, tmp_path, row) is False


def test_inventory_verifies_physical_bytes_and_freezes_receipts(collector, tmp_path):
    plan_path = tmp_path / "plan.json"
    plan_path.write_bytes(collector.PLAN.read_bytes())
    rows = json.loads(plan_path.read_bytes())["matches"]
    for row in rows:
        mid = row["match_id"]
        url = f"http://replay272.valve.net/570/{mid}_123.dem.bz2"
        metadata = tmp_path / "metadata" / f"{mid}.json"
        collector.write_new(metadata, {**row, "replay_url": url})
        archive = tmp_path / "demos" / f"{mid}.dem.bz2"
        collector.write_new(archive, b"BZh9fixture", raw=True)
        collector.write_new(
            tmp_path / "downloads" / f"{mid}.json",
            {
                "match_id": mid,
                "url": url,
                "size_bytes": archive.stat().st_size,
                "sha256": collector.file_hash(archive),
                "metadata_sha256": collector.file_hash(metadata),
            },
        )
    result = collector.inventory(tmp_path, plan_path)
    assert result == collector.inventory(tmp_path, plan_path)
    assert len(result["matches"]) == 50
    assert result["bytes_by_split"] == {"development": 330, "validation": 220}
    original = (tmp_path / "download-summary.json").read_bytes()
    archive.write_bytes(b"BZh9changed")
    with pytest.raises(ValueError, match="Unexpected downloaded archive"):
        collector.inventory(tmp_path, plan_path)
    assert (tmp_path / "download-summary.json").read_bytes() == original
