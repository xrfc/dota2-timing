"""Synthetic 006 selection and acquisition, reusing the 004/005 snapshot fixtures."""

import importlib

import httpx
import pytest
from test_download_carry_attribution import IDS, PublicServer, row
from test_download_carry_attribution import collector as collector
from test_download_carry_attribution import stage as stage

from dota_items.data.awareness_split import is_holdout
from dota_items.storage import file_hash, read_json, write_json


@pytest.fixture
def study(tmp_path, monkeypatch, stage):
    clock = importlib.import_module("download_carry_clock")
    previous = clock.previous

    def arrange(count=3):
        # Twenty newer matches were registered in 005. Among the rest the newest
        # starts have smaller IDs, and simultaneous starts test the tiebreaker.
        remaining = [row(mid, age=10000 + i // 2) for i, mid in enumerate(IDS[4 : 4 + count])]
        rows = [
            *[row(i) for i in IDS[:4]],
            *[row(i, age=9000) for i in IDS[-20:]],
            *remaining,
            row(next(i for i in range(1200, 1300) if is_holdout(i))),
            row(previous.previous.CLOUD_IDS[0]),
        ]
        source, registry = stage(rows)
        service = PublicServer(rows)
        with service.client() as client:
            previous.probe_sources(client, source)
        previous.freeze(source, registry)
        monkeypatch.setattr(previous, "PLAN", registry)
        monkeypatch.setattr(clock.attribution, "PLAN", file_hash(registry))
        ordered = sorted(remaining, key=lambda r: (-r["start_time"], -r["match_id"]))
        return (
            clock,
            tmp_path / "sixth",
            tmp_path / "plan-006.json",
            PublicServer(remaining),
            [r["match_id"] for r in ordered],
        )

    return arrange


def test_first_36_available_from_51_excluding_all_old_cohorts(study):
    clock, root, plan, server, ids = study(51)
    prior, ordered = clock.candidates()
    assert len(ids) == 51
    assert [r["match_id"] for r in ordered] == ids
    server.no_url.add(ids[0])
    server.status[ids[2]] = 410
    with server.client() as client:
        proposed = clock.probe_sources(client, root)
        server.no_url.clear()
        server.status.clear()
        assert proposed == clock.probe_sources(client, root)
        assert server.metadata_requests == ids[:38]
        frozen = clock.freeze(root, plan)
        assert proposed == frozen == read_json(plan)
        assert frozen["schema"] == "carry-clock-plan/6"
        assert frozen["previous_plan_sha256"] == [
            *prior["previous_plan_sha256"],
            file_hash(clock.previous.PLAN),
        ]
        expected = list(reversed([ids[1], *ids[3:38]]))
        assert [r["match_id"] for r in frozen["matches"]] == expected
        assert {r["split"] for r in frozen["matches"]} == {"validation"}
        server.archive_requests.clear()
        server.status[ids[1]] = 404
        with pytest.raises(ValueError, match="Unavailable fixed"):
            clock.download(client, root, plan)
        assert server.archive_requests == expected
        server.status.clear()
        server.archive_requests.clear()
        clock.download(client, root, plan)
        clock.download(client, root, plan)
        assert server.archive_requests == [ids[1]]
    summary = clock.verify(root, plan)
    assert summary == read_json(root / "download-summary.json")
    assert summary["schema"] == "carry-clock-download-inventory/1"
    assert summary["plan_sha256"] == file_hash(plan)
    assert [r["match_id"] for r in summary["matches"]] == expected
    assert summary["bytes_by_split"]["validation"] == sum(
        r["size_bytes"] for r in summary["matches"]
    )


@pytest.mark.parametrize("available", [0, 1, 3])
def test_exhaustion_counts_every_unavailable_before_freeze(study, available):
    clock, root, plan, server, ids = study()
    server.status = dict.fromkeys(ids[available:], 404)
    with server.client() as client:
        proposal = clock.probe_sources(client, root)
        assert len(proposal["availability_checks"]) == len(ids)
        assert len(proposal["matches"]) == available
        clock.freeze(root, plan)
        clock.download(client, root, plan)
    assert len(clock.verify(root, plan)["matches"]) == available


def test_rate_limited_candidate_is_retried_without_resampling(study):
    clock, root, _, server, ids = study()
    server.status[ids[1]] = 429
    with server.client() as client:
        with pytest.raises(httpx.HTTPStatusError):
            clock.probe_sources(client, root)
        assert not (root / "proposal.json").exists()
        server.status.clear()
        assert len(clock.probe_sources(client, root)["matches"]) == 3
        assert server.archive_requests == [ids[0], ids[1], ids[1], ids[2]]


@pytest.mark.parametrize(
    "change",
    ["snapshot", "fourth", "fifth", "metadata", "receipt", "order", "truncation", "split"],
)
def test_freeze_replays_full_chain(study, change):
    clock, root, plan, server, ids = study()
    with server.client() as client:
        proposed = clock.probe_sources(client, root)
    if change in {"snapshot", "fourth", "fifth", "metadata", "receipt"}:
        path = {
            "snapshot": clock.previous.previous.ROOT / "public-6.json",
            "fourth": clock.previous.previous.PLAN,
            "fifth": clock.previous.PLAN,
            "metadata": root / "metadata" / f"{ids[0]}.json",
            "receipt": root / "availability" / f"{ids[0]}.json",
        }[change]
        path.write_bytes(path.read_bytes() + b" ")
    else:
        if change == "order":
            proposed["matches"].reverse()
        elif change == "truncation":
            proposed["matches"].pop(0)
            proposed["availability_checks"].pop()
        else:
            proposed["matches"][0]["split"] = "development"
        write_json(root / "proposal.json", proposed)
    with pytest.raises(ValueError):
        clock.freeze(root, plan)
    assert not plan.exists()


@pytest.mark.parametrize("change", ["plan", "archive", "url", "size_bytes", "metadata_sha256"])
def test_verify_checks_registered_plan_and_every_archive(study, change):
    clock, root, plan, server, ids = study()
    with server.client() as client:
        clock.probe_sources(client, root)
        clock.freeze(root, plan)
        clock.download(client, root, plan)
    if change == "plan":
        (root / "plan.json").write_bytes(plan.read_bytes() + b" ")
    elif change == "archive":
        (root / "demos" / f"{ids[0]}.dem.bz2").write_bytes(b"BZh9-bad")
    else:
        path = root / "downloads" / f"{ids[0]}.json"
        write_json(path, {**read_json(path), change: 1})
    with pytest.raises(ValueError):
        clock.verify(root, plan)
    assert not (root / "download-summary.json").exists()
