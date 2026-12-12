"""Synthetic boundary checks. No original roster, clock or frames required."""

import pytest
from test_whole_wave_inputs import ROSTER, frame, make_hero, make_unit

from dota_items.workflow import transition_coverage as audit


def _clock(rows):
    return [[row[k] for k in ("t", "tick", "net_tick")] for row in rows]


def test_projection_never_reads_a_later_hero_or_counter():
    rows = [
        frame(t, [make_hero("npc_dota_hero_b", dire="visible")], [make_unit()])
        for t in (570, 571, 599, 600, 899)
    ]
    clock = _clock(rows + [frame(900)])
    rows[0].pop("heroes")
    rows[2]["status"] = "missing_entity_manager"

    def examples():
        yield from rows
        pytest.fail("Read a future frame")

    views = audit._project(examples(), clock, ROSTER)
    for side in views:
        assert [f["t"] for f in views[side]] == [571, 600, 899]
        for record in views[side]:
            assert set(record) == {"t", "tick", "heroes", "creeps"}
            assert len(record["creeps"]) == int(side == 2)
            assert record["heroes"][0]["lh"] == (5 if side == 3 else None)


def test_clock_or_bound_archive_failure_is_not_a_missing_observation():
    row = frame(600)
    clock = _clock([row])
    with pytest.raises(ValueError):
        audit._project([], clock, ROSTER)
    with pytest.raises(ValueError, match="clock"):
        audit._project([{**row, "net_tick": 23}], clock, ROSTER)
    with pytest.raises(ValueError, match="status"):
        audit._project([{**row, "status": "unrecognized"}], clock, ROSTER)


def test_no_read_for_partial_or_out_of_scope_inputs(monkeypatch):
    rows = [dict(match_id=i, build=6999, partition="development") for i in range(140)]
    monkeypatch.setattr(audit.native, "load_development_sources", lambda: rows)
    rows[5]["partition"] = "validation"
    with pytest.raises(ValueError, match="original development"):
        audit.coverage()
    rows.pop(5)
    with pytest.raises(ValueError, match="original development"):
        audit.coverage()
    for n in (0, True, 5):
        with pytest.raises(ValueError, match="workers"):
            audit.coverage(n)


@pytest.mark.parametrize("end", [898, 899, 900, 930])
def test_authenticated_synthetic_capture_projects_visibility_and_excludes_900(
    tmp_path, monkeypatch, end
):
    import gzip
    import json

    from test_review_study_projection import bind_clock, capture

    from dota_items.data.review_study_artifacts import reference

    source = capture()
    source["parser_evidence"]["post_game_tick"] = 30 * end + 1
    source["parser_evidence"]["duration_s"] = end
    source["parser_evidence"]["post_game_seconds"] = end
    bind_clock(source)
    frames = source.pop("frames")
    meta = tmp_path / "capture.json"
    meta.write_text(json.dumps(source), encoding="utf-8")
    stream = tmp_path / "frames.gz"
    with gzip.open(stream, "wb") as f:
        for raw in frames[:900]:
            f.write(json.dumps({**raw, "status": "observed"}).encode() + b"\n")
        # A future frame must never be parsed, even though the full file is authenticated.
        f.write(b"unreadable future\n")
    manifest = {
        "match_id": 100,
        "capture": reference(meta),
        "frames": reference(stream),
        "compat_manifest_sha256": source["compat_manifest_sha256"],
        "identity_check": {
            "players": [
                {"npc_name": hero["hero"], "player_slot": hero["player_slot"]}
                for hero in source["roster"]
            ]
        },
    }
    monkeypatch.setattr(audit.native, "_registered", lambda row: (tmp_path, manifest))
    result = audit._measure({"match_id": 100})
    stats = result["summary"]
    n = min(900, end) - 600
    assert stats["all"]["seconds"] == 600
    assert stats["all"]["observed"] == stats["all"]["proxy"] == 2 * n
    assert stats["all"]["missing"] == 600 - 2 * n
    assert stats["radiant"]["front"] == n and stats["dire"]["front"] == 0
    assert stats["radiant"]["counts"]["enemy_lane_heroes"]["zero"] == n
    manifest["identity_check"]["players"][0]["npc_name"] = "unknown"
    with pytest.raises(ValueError, match="roster"):
        audit._measure({"match_id": 100})
    with meta.open("ab") as f:
        f.write(b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        audit._measure({"match_id": 100})


def test_verification_checks_each_second_even_if_totals_do_not_change(tmp_path, monkeypatch):
    from dota_items.storage import json_bytes

    monkeypatch.setattr(audit.native, "ROOT", tmp_path)
    published = tmp_path / "docs/acceptance/carry-transition-coverage-001.json"
    published.parent.mkdir(parents=True)
    report = {
        "matches": 1,
        "real_fits": 0,
        "all": {"seconds": 600},
        "by_second": [{"t": 600, "missing": 1}, {"t": 601, "missing": 0}],
    }
    published.write_bytes(json_bytes(report))
    assert audit.verify(report)["team_seconds"] == 600
    report["by_second"][0]["missing"] = 0
    report["by_second"][1]["missing"] = 1
    with pytest.raises(ValueError, match="differs"):
        audit.verify(report)


def test_public_table_reconciles_each_second_without_opening_private_replays():
    from dota_items.data.source_io import parse_source_json, read_source_bytes

    path = audit.native.ROOT / "docs/acceptance/carry-transition-coverage-001.json"
    result = parse_source_json(read_source_bytes(path))
    assert result["source_sha256"] == audit.native.CLOSEOUT["sha256"]
    assert result["matches"] == 140 and result["build"] == 6999
    assert result["development_only"] and result["real_fits"] == 0
    rows = result["by_second"]
    assert [r["t"] for r in rows] == list(range(600, 900))
    assert all(r["seconds"] == 280 for r in rows)
    total, radiant, dire = (result[k] for k in ("all", "radiant", "dire"))
    assert (total["seconds"], total["proxy"], total["front"]) == (84000, 38418, 10316)
    for r in [*rows, total, radiant, dire]:
        assert sum(r["proxy_statuses"].values()) == r["seconds"]
        assert r["history_complete"] + r["history_incomplete"] == r["observed"]
        assert r["observed"] + r["missing"] == r["seconds"]
        assert r["front"] + r["front_absent_in_view"] == r["proxy"]
        assert r["front_unassessed"] == r["proxy_unknown"] == r["seconds"] - r["proxy"]
        assert r["balance"] + r["balance_missing_health"] == r["front"]
        assert r["both_lane_creeps_without_proxy"] <= r["proxy_unknown"]
        assert r["both_lane_creeps_proxy_no_front"] <= r["front_absent_in_view"]
        assert r["both_lane_creeps"] == (
            r["both_lane_creeps_without_proxy"] + r["both_lane_creeps_proxy_no_front"] + r["front"]
        )
    for key, value in total.items():
        if isinstance(value, int):
            assert value == radiant[key] + dire[key] == sum(r[key] for r in rows)
    for name, count in total["proxy_statuses"].items():
        assert count == sum(r["proxy_statuses"].get(name, 0) for r in rows)
