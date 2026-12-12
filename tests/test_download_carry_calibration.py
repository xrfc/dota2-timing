import importlib
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import write_json

REPO = Path(__file__).resolve().parents[1]
CUTOFF = 1800000000


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    return importlib.import_module("download_carry_calibration")


def listing_row(mid, *, age=86400, duration=1800, league=123):
    return {
        "match_id": mid,
        "start_time": CUTOFF - age,
        "duration": duration,
        "leagueid": league,
    }


@pytest.fixture
def sources(tmp_path, monkeypatch, collector):
    ordinary = [i for i in range(800, 860) if not is_holdout(i)]
    priors = []
    cached = {}
    for index, mid in enumerate(ordinary[15:18], start=1):
        prior = tmp_path / f"prior-{index}.json"
        write_json(prior, {"matches": [{"match_id": mid}]})
        priors.append(prior)
        archive = tmp_path / f"cache-{index}.json"
        write_json(archive, [listing_row(mid)])
        cached[f"source-{index}"] = archive
    close = tmp_path / "closed.json"
    closed_at = datetime.fromtimestamp(CUTOFF - 5 * 86400, UTC).isoformat()
    write_json(close, {"checked_at": closed_at})
    monkeypatch.setattr(collector, "PRIOR_PLANS", tuple(priors))
    monkeypatch.setattr(collector, "CACHED", cached)
    monkeypatch.setattr(collector, "CLOSED", close)
    return ordinary


class ReplaySource:
    """In-memory listing, metadata and replay CDN with independently switchable availability."""

    def __init__(self, rows, page_size):
        self.rows = {row["match_id"]: row for row in rows}
        self.details = {mid: row.copy() for mid, row in self.rows.items()}
        self.page_size = page_size
        self.unavailable = set()
        self.leagues = {}
        self.league_matches = {}
        self.league_requests = []
        self.cursors = []
        self.metadata = []
        self.archives = []

    def __call__(self, request):
        if request.url.path == "/api/proMatches":
            cursor = request.url.params.get("less_than_match_id")
            cursor = int(cursor) if cursor is not None else None
            self.cursors.append(cursor)
            ids = sorted(self.rows, reverse=True)
            page = [mid for mid in ids if cursor is None or mid < cursor][: self.page_size]
            return httpx.Response(200, json=[self.rows[mid] for mid in page])
        if request.url.path.startswith("/api/leagues/"):
            self.league_requests.append(request.url.path)
            parts = request.url.path.split("/")
            league = int(parts[3])
            if parts[4:] == ["matches"]:
                return httpx.Response(200, json=self.league_matches.get(league, []))
            assert not parts[4:]
            return httpx.Response(200, json=self.leagues.get(league, {"leagueid": league}))
        if request.url.host == "api.opendota.com":
            assert request.url.path.startswith("/api/matches/")
            mid = int(request.url.path.rsplit("/", 1)[-1])
            self.metadata.append(mid)
            url = f"https://replay272.valve.net/570/{mid}_123.dem.bz2"
            return httpx.Response(200, json={**self.details[mid], "replay_url": url})
        assert request.url.host == "replay272.valve.net"
        mid = int(request.url.path.rsplit("/", 1)[-1].split("_")[0])
        self.archives.append(mid)
        if mid in self.unavailable:
            return httpx.Response(404)
        return httpx.Response(200, stream=httpx.ByteStream(f"BZh9fixture-{mid}".encode()))


def test_selectable_requires_league_and_excludes_previous_matches_and_times(collector, sources):
    reserved = next(i for i in range(800, 860) if is_holdout(i))
    rows = [
        *(listing_row(mid) for mid in sources[15:18]),
        listing_row(reserved),
        listing_row(collector.CLOUD_IDS[0]),
        listing_row(sources[0], age=9000),
        listing_row(sources[1], age=8999),
        listing_row(sources[2], age=5 * 86400),
        listing_row(sources[3], age=5 * 86400 - 1),
        listing_row(sources[4], league=0),
        listing_row(sources[5], league=None),
        listing_row(sources[6], duration=899),
        listing_row(sources[7], age=-1),
    ]
    assert [row["match_id"] for row in collector.selectable(rows, CUTOFF)] == [
        sources[0],
        sources[3],
    ]


def test_freeze_requires_membership_in_public_listing_and_stops_at_twenty(
    tmp_path, collector, sources
):
    root = tmp_path / "collection"
    plan_path = tmp_path / "plan-004.json"
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    ids = sources[18:40]
    source = ReplaySource([listing_row(mid, age=86400 + i) for i, mid in enumerate(ids)], 5)
    absent = sources[4]
    source.details[absent] = listing_row(absent)
    with httpx.Client(transport=httpx.MockTransport(source)) as client:
        collector.collect_sources(client, root)
        proposal = collector.probe_sources(client, root)
    assert [r["match_id"] for r in proposal["matches"]] == list(reversed(ids[:20]))
    assert source.metadata == ids[:20]
    assert not source.league_requests
    proposal["matches"][0]["match_id"] = absent
    write_json(root / "proposal.json", proposal)
    with pytest.raises(ValueError):
        collector.freeze(root, plan_path)
    assert not plan_path.exists()


@pytest.mark.parametrize(
    ("tier", "eligible"),
    [("professional", True), ("premium", True), ("amateur", False), (None, False)],
)
def test_only_registered_professional_leagues_expand_the_public_listing(
    tmp_path, collector, sources, tier, eligible
):
    root = tmp_path / "collection"
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    league = 123
    listed, extra = sources[:2]
    source = ReplaySource([listing_row(listed, league=league)], 10)
    source.leagues[league] = {"leagueid": league, "name": "Fixture League", "tier": tier}
    extra_row = listing_row(extra, age=86300, league=league)
    source.league_matches[league] = [extra_row]
    source.details[extra] = extra_row
    with httpx.Client(transport=httpx.MockTransport(source)) as client:
        collector.collect_sources(client, root)
        proposal = collector.probe_sources(client, root)
    assert "/api/leagues/123" in source.league_requests
    assert ("/api/leagues/123/matches" in source.league_requests) is eligible
    assert [row["match_id"] for row in proposal["matches"]] == (
        [listed, extra] if eligible else [listed]
    )
    assert (extra in source.metadata) is eligible
    if eligible:
        path = root / "league-123-identity.json"
        write_json(path, {**source.leagues[league], "tier": "amateur"})
        with pytest.raises(ValueError, match="registry changed"):
            collector.freeze(root, tmp_path / "plan-004.json")


def test_league_id_must_match_between_pro_listing_and_match_details(tmp_path, collector, sources):
    root = tmp_path / "collection"
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    mid = sources[0]
    source = ReplaySource([listing_row(mid)], 1)
    source.details[mid]["leagueid"] = 987
    with httpx.Client(transport=httpx.MockTransport(source)) as client:
        collector.collect_sources(client, root)
        with pytest.raises(ValueError, match="league"):
            collector.probe_sources(client, root)
    assert not (root / "proposal.json").exists()


def test_registered_league_schedule_cannot_introduce_other_leagues(tmp_path, collector, sources):
    root = tmp_path / "collection"
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    listed, unrelated = sources[:2]
    source = ReplaySource([listing_row(listed, league=123)], 10)
    source.leagues[123] = {"leagueid": 123, "tier": "professional"}
    source.league_matches[123] = [listing_row(unrelated, league=987)]
    with httpx.Client(transport=httpx.MockTransport(source)) as client:
        with pytest.raises(ValueError, match="league"):
            collector.collect_sources(client, root)
    assert unrelated not in source.metadata


def test_closed_pool_keeps_fixed_ids_when_a_download_temporarily_disappears(
    tmp_path, collector, sources
):
    root = tmp_path / "collection"
    plan_path = tmp_path / "plan-004.json"
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    retained, later_missing, unavailable = sources[:3]
    source = ReplaySource(
        [listing_row(mid, age=86400 + i * 30) for i, mid in enumerate(sources[:3])],
        page_size=2,
    )
    source.unavailable.add(unavailable)
    with httpx.Client(transport=httpx.MockTransport(source)) as client:
        collector.collect_sources(client, root)
        collector.probe_sources(client, root)
        assert source.cursors[:2] == [None, later_missing]
        assert not plan_path.exists()
        collector.freeze(root, plan_path)
        locked = plan_path.read_bytes()
        plan = json.loads(locked)
        assert len(plan["matches"]) == 2
        assert {r["split"] for r in plan["matches"]} == {"validation"}
        source.unavailable.clear()
        source.unavailable.add(later_missing)
        first_download = len(source.archives)
        with pytest.raises(ValueError):
            collector.download(client, root, plan_path)
        assert set(source.archives[first_download:]) == {retained, later_missing}
        assert plan_path.read_bytes() == locked
        assert not (root / "downloads" / f"{unavailable}.json").exists()
        source.unavailable.clear()
        collector.download(client, root, plan_path)
        remaining_requests = len(source.archives)
        collector.download(client, root, plan_path)
        assert len(source.archives) == remaining_requests
    summary = collector.verify(root, plan_path)
    assert sorted(r["match_id"] for r in summary["matches"]) == [retained, later_missing]
    archive = root / "demos" / f"{retained}.dem.bz2"
    original = archive.read_bytes()
    archive.write_bytes(original[:-1] + b"x")
    with pytest.raises(ValueError):
        collector.verify(root, plan_path)
