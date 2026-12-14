"""Opening-wave read boundaries are fixed by the frozen cohort and native replay clock."""

import gzip
import json

import pytest

from dota_items.contracts.review_study import partition_for
from dota_items.data.review_study_artifacts import reference
from dota_items.sources.review_study_clock import pass_receipt, seal_clock
from dota_items.workflow import lane_trade_sources as sources


def write_json(path, value):
    path.write_text(json.dumps(value))
    return reference(path)


def test_only_exact_registered_development_set_is_admitted(tmp_path, monkeypatch):
    count = 140
    ids = [m for m in range(1, 400) if partition_for(m) == "development"][:count]
    prepared = [dict(match_id=m, partition="development", build=6999) for m in ids]
    receipt = dict(
        schema="review-study-app-export/1",
        sample_partition="development",
        evaluation_state="sealed",
        evaluation_receipt=None,
        matches=count,
        prepared=list(reversed(prepared)),
        sample_matches=ids,
        protocol_sha256="p",
    )
    path = tmp_path / "study-receipt.json"
    monkeypatch.setattr(sources, "REPO", tmp_path)
    monkeypatch.setattr(sources, "REPORT", path)
    monkeypatch.setattr(sources, "CLOSEOUT", "closeout.json")

    def bind():
        ref = dict(write_json(path, receipt), path=path.name)
        frozen = write_json(tmp_path / "closeout.json", {"report": {"study_receipt": ref}})
        monkeypatch.setattr(sources, "CLOSEOUT_SHA256", frozen["sha256"])

    bind()
    assert sources.load_development_sources() == prepared
    with pytest.raises(ValueError, match="Unregistered"):
        sources.read_opening({**prepared[0], "parsed": {"path": "/different/input"}})
    # Even a perfectly hash-matched list with a duplicated match must fail.
    receipt["prepared"][0] = receipt["prepared"][1]
    bind()
    with pytest.raises(ValueError, match="140 development"):
        sources.load_development_sources()


def test_reads_only_observed_prefix_and_checks_full_archive(tmp_path, monkeypatch):
    mid = 123
    directory = tmp_path / "prepared" / str(mid)
    directory.mkdir(parents=True)
    monkeypatch.setattr(sources, "STUDY", tmp_path)
    monkeypatch.setattr(sources, "END_SECOND", 3)
    # The first observable sample is second one. Do not backfill zero.
    starts = [[tick, tick + 3014] for tick in (1, 31, 61)]
    ends = [[tick, net, [False, 0, 0, 100.0]] for tick, net in starts]
    parser = dict(
        match_id=mid,
        game_build=6999,
        game_start_tick=1,
        post_game_tick=61,
        duration_s=3,
        parse_error=None,
        truncated_at_tick=None,
    )
    clock = seal_clock(
        starts,
        ends,
        parser,
        [["DAMAGE", 31, None, None], ["DAMAGE", 61, None, None]],
        replay_sha256="a" * 64,
        compat_manifest_sha256="b" * 64,
    )
    events = [
        dict(
            log_type="DAMAGE",
            t=t,
            tick=tick,
            wire_game_time_s=None,
            wire_timestamp_s=None,
            native_minus_wire_seconds=None,
        )
        for t, tick in [(2, 31), (3, 61)]
    ]
    roster = [
        {"hero": f"hero_{slot}", "player_slot": slot, "team": 2 if slot < 5 else 3}
        for slot in [*range(5), *range(128, 133)]
    ]
    capture = dict(
        schema=sources.CAPTURE_SCHEMA,
        match_id=mid,
        game_build=6999,
        coordinates=sources.COORDINATES,
        sampling="first_tick_start_before_entity_updates",
        event_time_basis="reception_tick",
        parser_evidence=clock["parser"],
        compat_manifest_sha256="b" * 64,
        clock=clock,
        second_pass=pass_receipt(clock),
        events=events,
        roster=roster,
    )
    frames_path = directory / "frames.gz"
    with gzip.open(frames_path, "wt") as stream:
        for t, (tick, net) in enumerate(starts, 1):
            frame = dict(t=t, tick=tick, net_tick=net, status="observed", heroes=[], units=[])
            stream.write(json.dumps(frame) + "\n")
    binding = dict(
        match_id=mid,
        partition="development",
        build=6999,
        capture=write_json(directory / "capture.json", capture),
        demo={},
        prepared={},
        metadata={},
    )
    manifest = dict(
        binding,
        schema="review-study-preparation/1",
        protocol_sha256="p",
        patch="7.42a",
        frames=reference(frames_path),
        compat_manifest_sha256="b" * 64,
        identity_check={
            "players": [dict(npc_name=h["hero"], player_slot=h["player_slot"]) for h in roster]
        },
    )
    binding["parsed"] = write_json(directory / "manifest.json", manifest)
    monkeypatch.setattr(sources, "_cohort", lambda: ({mid: binding}, "p"))
    frames, events, names, proof = sources.read_opening(binding)
    assert [f["t"] for f in frames] == [1, 2]
    assert [e["t"] for e in events] == [2]
    assert names["hero_129"] == (3, 129)
    assert (proof["first_second"], proof["last_second"], proof["opening_frames"]) == (1, 2, 2)
    with frames_path.open("ab") as stream:
        stream.write(b"tail")
    with pytest.raises(ValueError, match="SHA-256"):
        sources.read_opening(binding)


def test_frame_clock_or_roster_drift_rejected(monkeypatch):
    frame = dict(
        t=1,
        tick=100,
        net_tick=200,
        status="observed",
        heroes=[dict(hero="x", team=2, player_slot=0)],
        units=[],
    )
    monkeypatch.setattr(sources, "_frames", lambda path: iter([frame]))
    with pytest.raises(ValueError, match="clock"):
        list(sources._opening_frames(None, [[1, 101, 200]], {}))
    with pytest.raises(ValueError, match="roster"):
        list(sources._opening_frames(None, [[1, 100, 200]], {"x": (3, 129)}))
