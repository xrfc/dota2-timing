import importlib
import json
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import file_hash, write_json

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "configs" / "replay"
CUTOFF = 1800000000


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    return importlib.import_module("download_carry_followup")


def source_row(mid, age=86400, duration=1800):
    return {"match_id": mid, "start_time": CUTOFF - age, "duration": duration}


def test_selectable_excludes_prior_and_reserved_ids_and_uses_end_time(collector):
    previous = [
        json.loads((CONFIG / name).read_bytes())["matches"][0]["match_id"]
        for name in ("projectile-flight-plan-001.json", "carry-timing-plan-002.json")
    ]
    reserved = next(i for i in range(800, 900) if is_holdout(i))
    eligible = [i for i in range(800, 900) if not is_holdout(i)]
    rows = [
        source_row(previous[0]),
        source_row(previous[1]),
        source_row(reserved),
        source_row(eligible[0], 7 * 86400 + 1),
        source_row(eligible[1], 9000, 1801),
        source_row(eligible[2], 9000, 1800),
        source_row(eligible[3], 7 * 86400),
        source_row(eligible[4], 86400, 899),
        source_row(eligible[5], 86400, 900),
    ]
    found = collector.selectable(rows, CUTOFF)
    assert [r["match_id"] for r in found] == [eligible[2], eligible[5], eligible[3]]


def test_source_rejects_duplicate_even_when_identity_fields_agree(collector):
    row = source_row(next(i for i in range(800, 900) if not is_holdout(i)))
    with pytest.raises(ValueError):
        list(collector.selectable([row, row.copy()], CUTOFF))


def test_starts_must_follow_prior_study_closure(collector):
    closed = json.loads(collector.previous.OLD_COHORT.read_bytes())["checked_at"]
    boundary = int(datetime.fromisoformat(closed).timestamp())
    mids = [i for i in range(800, 900) if not is_holdout(i)][:3]
    rows = [
        {"match_id": mid, "start_time": boundary + offset, "duration": 1500}
        for offset, mid in enumerate(mids, start=-1)
    ]
    assert collector.selectable(rows, boundary + 86400) == rows[-1:]


@pytest.mark.parametrize("alter", ["short", "duplicate", "swap", "development", "old"])
def test_locked_validation_plan_rejects_invalid_assignments(collector, alter):
    plan = json.loads((CONFIG / "carry-followup-plan-003.json").read_bytes())
    collector.validate_plan(plan)
    rows = plan["matches"]
    assert len(rows) == 20
    assert {row["split"] for row in rows} == {"validation"}
    if alter == "short":
        rows.pop()
    elif alter == "duplicate":
        rows[1] = rows[0].copy()
    elif alter == "swap":
        rows[0], rows[1] = rows[1], rows[0]
    elif alter == "development":
        rows[0]["split"] = "development"
    else:
        old = json.loads((CONFIG / "carry-timing-plan-002.json").read_bytes())
        rows[0]["match_id"] = old["matches"][0]["match_id"]
    with pytest.raises(ValueError):
        collector.validate_plan(plan)


def test_followup_download_rechecks_snapshot_receipts_and_physical_bytes(
    tmp_path, monkeypatch, collector
):
    root = tmp_path / "collection"
    plan_path = tmp_path / "locked.json"
    source = tmp_path / "listing.json"
    ids = [i for i in range(800, 900) if not is_holdout(i)][:25]
    listing = {mid: source_row(mid, 86400 + 30 * i) for i, mid in enumerate(ids)}
    write_json(source, list(reversed(listing.values())))
    write_json(root / "discovery-cutoff.json", {"unix": CUTOFF})
    references = {
        "PREVIOUS": {"matches": [listing[ids[0]]]},
        "PLAN": {
            "matches": [listing[ids[1]]],
            "source": "https://api.opendota.com/api/proMatches",
            "source_sha256": file_hash(source),
            "discovery_as_of_unix": CUTOFF - 7200,
        },
        "OLD_COHORT": {"checked_at": "2026-12-03T12:00:00+00:00"},
    }
    for name, value in references.items():
        path = tmp_path / f"{name}.json"
        write_json(path, value)
        monkeypatch.setattr(collector.previous, name, path)
    requests = []

    def serve(request):
        requests.append(request.url)
        if request.url.host == "api.opendota.com":
            mid = int(request.url.path.split("/")[-1])
            url = f"https://replay272.valve.net/570/{mid}_123.dem.bz2"
            return httpx.Response(200, json={**listing[mid], "replay_url": url})
        mid = int(request.url.path.split("/")[-1].split("_")[0])
        if mid == ids[3]:
            return httpx.Response(404)
        return httpx.Response(200, stream=httpx.ByteStream(f"BZh9fixture-{mid}".encode()))

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        collector.prepare(client, root, plan_path, source)
        plan = json.loads(plan_path.read_bytes())
        expected = [ids[2], *ids[4:23]]
        assert [row["match_id"] for row in plan["matches"]] == expected[::-1]
        unavailable = [r for r in plan["availability_checks"] if not r["available"]]
        assert [(r["match_id"], r["reason"]) for r in unavailable] == [
            (ids[3], "not_available_404")
        ]
        collector.download(client, root, plan_path)
        count = len(requests)
        collector.download(client, root, plan_path)
        assert len(requests) == count
    summary = collector.verify(root, plan_path)
    assert len(summary["matches"]) == 20
    assert {r["split"] for r in summary["matches"]} == {"validation"}
    assert summary == collector.verify(root, plan_path)
    archive = root / "demos" / f"{ids[2]}.dem.bz2"
    archive.write_bytes(archive.read_bytes()[:-1] + b"x")
    with pytest.raises(ValueError, match="verification failed"):
        collector.verify(root, plan_path)
    snapshot = root / "pro-matches-01.json"
    snapshot.write_bytes(snapshot.read_bytes() + b" ")
    with pytest.raises(ValueError, match="snapshot changed"):
        collector.verify(root, plan_path)
