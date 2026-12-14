"""No-network replay of 005 discovery against synthetic, immutable 004 snapshots."""

import importlib
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import file_hash, read_json, write_json

CUTOFF = 1800000000
CLOSED = CUTOFF - 86400 * 5
IDS = [i for i in range(1200, 1300) if not is_holdout(i)]


def row(mid, age=86400, duration=1800, league=9):
    return {"match_id": mid, "start_time": CUTOFF - age, "duration": duration, "leagueid": league}


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("download_carry_attribution")


@pytest.fixture
def stage(tmp_path, monkeypatch, collector):
    previous = collector.previous
    source = tmp_path / "fourth"
    registry = source / "plan-004.json"
    closed = source / "historical.json"
    close = datetime.fromtimestamp(CLOSED, UTC).isoformat()
    write_json(closed, {"checked_at": close})
    old = [source / f"plan-{i}.json" for i in range(3)]
    for mid, path in zip(IDS[:3], old, strict=True):
        write_json(path, {"matches": [row(mid)]})
    write_json(source / "discovery-cutoff.json", {"unix": CUTOFF})
    monkeypatch.setattr(previous, "ROOT", source)
    monkeypatch.setattr(previous, "PLAN", registry)
    monkeypatch.setattr(previous, "PRIOR_PLANS", tuple(old))
    monkeypatch.setattr(previous, "CLOSED", closed)

    def create(rows):
        snapshots = []
        for i in range(7):
            path = source / f"public-{i}.json"
            write_json(path, rows[i::7])
            snapshots.append(
                {"kind": "archived_proMatches", "file": path.name, "sha256": file_hash(path)}
            )
        sources = {"sources": snapshots}
        write_json(source / "sources.json", sources)
        write_json(
            registry,
            {
                "matches": [row(IDS[3])],
                "historical_study_closed_at": close,
                "discovery_as_of_unix": CUTOFF,
                "previous_plan_sha256": [file_hash(p) for p in old],
                "sources_sha256": file_hash(source / "sources.json"),
                "sources": sources,
                "cloud_smoke_excluded": list(previous.CLOUD_IDS),
                "eligible_before_probe": len(previous.selectable(rows, CUTOFF)),
            },
        )
        monkeypatch.setattr(collector, "PRIOR_SHA256", file_hash(registry))
        return tmp_path / "fifth", tmp_path / "plan-005.json"

    return create


class PublicServer:
    def __init__(self, rows):
        self.meta = {r["match_id"]: r.copy() for r in rows}
        self.metadata_requests = []
        self.archive_requests = []
        self.no_url = set()
        self.status = {}

    def __call__(self, request):
        name = request.url.path.rsplit("/", 1)[-1]
        if request.url.host == "api.opendota.com":
            assert request.url.path.startswith("/api/matches/")
            mid = int(name)
            self.metadata_requests.append(mid)
            data = self.meta[mid].copy()
            if mid not in self.no_url:
                data["replay_url"] = f"https://replay272.valve.net/570/{mid}_9.dem.bz2"
            return httpx.Response(200, json=data)
        assert request.url.host == "replay272.valve.net"
        mid = int(name.split("_")[0])
        self.archive_requests.append(mid)
        return httpx.Response(
            self.status.get(mid, 200), stream=httpx.ByteStream(f"BZh9-{mid}".encode())
        )

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self))


def test_selection_excludes_all_four_prior_plans_cloud_smoke_holdout_and_time_edges(
    collector, stage
):
    reserved = next(i for i in range(1200, 1300) if is_holdout(i))
    stage(
        [
            *(row(mid) for mid in IDS[:4]),
            row(collector.previous.CLOUD_IDS[0]),
            row(reserved),
            row(IDS[4], age=9000),
            row(IDS[5], age=8999),
            row(IDS[6], age=CUTOFF - CLOSED),
            row(IDS[7], age=CUTOFF - CLOSED - 1),
            row(IDS[8], duration=899),
            row(IDS[9], league=0),
            row(IDS[10], duration=900),
            row(IDS[10], duration=900),
        ]
    )
    assert [r["match_id"] for r in collector.candidates()[1]] == [IDS[4], IDS[10], IDS[7]]


@pytest.mark.parametrize(
    "file",
    [
        "plan-004.json",
        "plan-1.json",
        "public-6.json",
        "discovery-cutoff.json",
        "sources.json",
        "historical.json",
    ],
)
def test_source_drift_prevents_using_saved_proposal(collector, stage, file):
    rows = [row(IDS[6])]
    root, plan = stage(rows)
    with PublicServer(rows).client() as client:
        collector.probe_sources(client, root)
    write_json(collector.previous.ROOT / file, {"checked_at": "changed", "unix": CUTOFF + 1})
    with pytest.raises(ValueError):
        collector.freeze(root, plan)
    assert not plan.exists()


def test_first_twenty_available_cannot_be_replaced_or_resampled(collector, stage):
    ids = list(reversed(IDS[4:29]))
    rows = [row(i) for i in ids]
    root, plan = stage(rows)
    service = PublicServer(rows)
    service.no_url.add(ids[0])
    service.status[ids[2]] = 410
    with service.client() as client:
        proposed = collector.probe_sources(client, root)
        assert service.metadata_requests == ids[:22]
        service.no_url.clear()
        service.status.clear()
        assert collector.probe_sources(client, root) == proposed
        assert service.metadata_requests == ids[:22]
        locked = collector.freeze(root, plan)
        expected = [ids[1], *ids[3:22]]
        assert locked["matches"] == [{**row(i), "split": "validation"} for i in reversed(expected)]
        service.archive_requests.clear()
        service.status[ids[1]] = 404
        with pytest.raises(ValueError, match="Unavailable fixed"):
            collector.download(client, root, plan)
        assert service.archive_requests == list(reversed(expected))
        service.status.clear()
        service.archive_requests.clear()
        collector.download(client, root, plan)
        collector.download(client, root, plan)
        assert service.archive_requests == [ids[1]]
    assert read_json(plan) == proposed
    result = collector.verify(root, plan)
    assert result["plan_sha256"] == file_hash(plan)
    assert result["bytes_by_split"]["validation"] == sum(r["size_bytes"] for r in result["matches"])
    archive = root / "demos" / f"{ids[1]}.dem.bz2"
    archive.write_bytes(b"BZh9-bad")
    with pytest.raises(ValueError, match="Archive"):
        collector.verify(root, plan)


@pytest.mark.parametrize("available", [0, 1, 3])
def test_exhaustion_can_report_insufficient_or_zero_matches(collector, stage, available):
    rows = [row(i) for i in IDS[5:9]]
    root, plan = stage(rows)
    service = PublicServer(rows)
    service.status = {r["match_id"]: 404 for r in rows[available:]}
    with service.client() as client:
        proposed = collector.probe_sources(client, root)
        assert len(proposed["availability_checks"]) == len(rows)
        assert len(proposed["matches"]) == available
        collector.freeze(root, plan)
        collector.download(client, root, plan)
    assert len(collector.verify(root, plan)["matches"]) == available


def test_transient_probe_failure_keeps_prior_receipts_and_retries_same_candidate(collector, stage):
    ids = IDS[8:11]
    rows = [row(i, age=10000 + n) for n, i in enumerate(ids)]
    root, _ = stage(rows)
    service = PublicServer(rows)
    service.status[ids[1]] = 429
    with service.client() as client:
        with pytest.raises(httpx.HTTPStatusError):
            collector.probe_sources(client, root)
        assert not (root / "proposal.json").exists()
        assert service.metadata_requests == ids[:2]
        service.status.clear()
        assert len(collector.probe_sources(client, root)["matches"]) == 3
    assert service.archive_requests == [ids[0], ids[1], ids[1], ids[2]]
    assert service.metadata_requests == ids


@pytest.mark.parametrize("change", ["metadata", "receipt", "league", "order", "truncation"])
def test_freeze_requires_unmodified_receipts_metadata_and_selection(collector, stage, change):
    rows = [row(mid) for mid in IDS[9:12]]
    root, plan = stage(rows)
    with PublicServer(rows).client() as client:
        proposed = collector.probe_sources(client, root)
    if change in ("metadata", "receipt", "league"):
        folder = "availability" if change == "receipt" else "metadata"
        path = root / folder / f"{IDS[10]}.json"
        record = read_json(path)
        if change == "league":
            record["leagueid"] += 1
        else:
            record["extra"] = 1
        write_json(path, record)
    else:
        if change == "order":
            proposed["matches"].reverse()
        else:
            proposed["matches"].pop()
            proposed["availability_checks"].pop()
        write_json(root / "proposal.json", proposed)
    with pytest.raises(ValueError):
        collector.freeze(root, plan)
    assert not plan.exists()
