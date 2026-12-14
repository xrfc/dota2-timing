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


@pytest.mark.parametrize("channel", ["heroes", "units"])
@pytest.mark.parametrize("t", [599, 600, 899])
@pytest.mark.parametrize("state", [False, 0.0, -0.0])
def test_transitional_visibility_rejects_zero_aliases(channel, t, state):
    row = frame(t, [make_hero("npc_dota_hero_a")], [make_unit()])
    record = row[channel][0]
    record["life_state"] = state
    with pytest.raises(ValueError, match="zero life state"):
        audit._project([row], _clock([row]), ROSTER)
    record["visibility"]["radiant"] = "hidden"
    views = audit._project([row], _clock([row]), ROSTER)
    field = "heroes" if channel == "heroes" else "creeps"
    assert not any(v[0][field] for v in views.values())


@pytest.mark.parametrize("state, count", [(0, 1), (1, 0), (None, 0)])
def test_transition_preserves_integer_states_and_missing_evidence(state, count):
    row = frame(600, [make_hero("npc_dota_hero_a")], [make_unit()])
    for record in row["heroes"] + row["units"]:
        record["life_state"] = state
    visible = audit._project([row], _clock([row]), ROSTER)[2][0]
    assert len(visible["heroes"]) == len(visible["creeps"]) == count


def test_life_state_check_only_covers_positions_used_by_the_native_projection():
    unit = make_unit(kind="CDOTA_BaseNPC_Tower", radiant="hidden", dire="visible")
    unit["life_state"] = False
    row = frame(571, [], [unit])
    audit._project([row], _clock([row]), ROSTER)
    unit.update(class_name=audit.native.NEUTRAL_CLASS, team=4)
    with pytest.raises(ValueError, match="zero life state"):
        audit._project([row], _clock([row]), ROSTER)


def test_native_prefix_units_are_checked_before_projection():
    row = frame(599)
    del row["units"]
    with pytest.raises(ValueError, match="unit channels"):
        audit._project([row], _clock([row]), ROSTER)
    row["units"] = [make_unit(), make_unit()]
    with pytest.raises(ValueError, match="Repeated native creep"):
        audit._project([row], _clock([row]), ROSTER)


def test_clock_or_bound_archive_failure_is_not_a_missing_observation():
    row = frame(600)
    clock = _clock([row])
    with pytest.raises(ValueError):
        audit._project([], clock, ROSTER)
    with pytest.raises(ValueError, match="clock"):
        audit._project([{**row, "net_tick": 23}], clock, ROSTER)
    with pytest.raises(ValueError, match="status"):
        audit._project([{**row, "status": "unrecognized"}], clock, ROSTER)


@pytest.mark.parametrize(
    "change",
    [
        lambda f: f.update(heroes={}),
        lambda f: f.update(units={}),
        lambda f: f.update(net_tick=float(f["net_tick"])),
        lambda f: f["heroes"][0].update(player_slot=False),
        lambda f: f["heroes"][0].update(team=2.0),
        lambda f: f["heroes"][0]["counters"].update(last_hits=True),
        lambda f: f["heroes"][0]["counters"].update(last_hits=4),
    ],
)
def test_corrupt_channels_clocks_and_counters_are_not_zero_observations(change):
    rows = [frame(t, [make_hero("npc_dota_hero_a")]) for t in (599, 600, 601)]
    clock = _clock(rows)
    rows[1]["heroes"][0]["counters"]["last_hits"] = None
    assert audit._project(rows, clock, ROSTER)[2][1]["heroes"][0]["lh"] is None
    change(rows[-1])
    with pytest.raises(ValueError):
        audit._project(rows, clock, ROSTER)
    assert audit._project([frame(600)], [clock[1]], ROSTER)[2][0]["heroes"] == []


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.update(frame_count=1),
        lambda c: c.update(last_observed_second=0),
        lambda c: c.update(omniscient=False),
        lambda c: c.update(decoder_evidence=None),
        lambda c: c["second_pass_decoder_evidence"].update(schema_game_build=6993),
        lambda c: c["second_pass_decoder_evidence"].update(send_tables_sha256="a" * 64),
        lambda c: c["roster"][0].update(player_slot=False),
    ],
)
def test_rebound_metadata_must_still_match_both_passes_and_full_clock(
    tmp_path, change, monkeypatch
):
    from test_review_study_projection import bind_clock, capture

    from dota_items.data.review_study_artifacts import reference
    from dota_items.storage import json_bytes

    source = bind_clock(capture())
    source.pop("frames")
    manifest = {
        "match_id": 100,
        "compat_manifest_sha256": source["compat_manifest_sha256"],
        "identity_check": {
            "players": [
                {"npc_name": hero["hero"], "player_slot": hero["player_slot"]}
                for hero in source["roster"]
            ]
        },
    }
    change(source)
    path = tmp_path / "capture.json"
    path.write_bytes(json_bytes(source))
    manifest["capture"] = reference(path)
    monkeypatch.setattr(audit.native, "_registered", lambda _: (tmp_path, manifest))
    with pytest.raises(ValueError):
        audit._measure({"match_id": 100})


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


def test_public_candidate_counts_are_nested_in_the_original_coverage():
    from itertools import product

    from dota_items.data.source_io import parse_source_json, read_source_bytes
    from dota_items.storage import digest

    folder = audit.native.ROOT / "docs/acceptance"
    old = parse_source_json(read_source_bytes(folder / "carry-transition-coverage-001.json"))
    result = parse_source_json(read_source_bytes(folder / "carry-transition-candidates-001.json"))
    assert result["coverage_sha256"] == digest(old)
    assert result["schema"] == "carry-transition-candidates/1"
    for key in (
        "source_sha256",
        "build",
        "matches",
        "start",
        "stop_exclusive",
        "real_fits",
        "development_only",
    ):
        assert result[key] == old[key]
    assert audit.verify(result)["team_seconds"] == old["all"]["seconds"]
    assert result["matches_with_either_side"] == 140 and result["matches_with_both_sides"] == 136
    assert result["all"]["with_one_candidate"] == 276
    assert result["all"]["seconds_per_team_match"] == {"min": 0, "median": 129.5, "max": 300}
    assert result["all"]["joint"]["inside"]["zero"]["both_visible"] == 22930

    def buckets(table):
        return [
            table[a][b][c]
            for a, b, c in product(
                ("inside", "outside"),
                ("zero", "one", "multiple"),
                ("both_visible", "not_both_visible"),
            )
        ]

    for name in ("all", "radiant", "dire"):
        table = result[name]
        columns = [buckets(row) for row in table["by_minute"].values()]
        assert [sum(group) for group in zip(*columns, strict=True)] == buckets(table["joint"])
        assert (
            sum(buckets(table["joint"]))
            == table["seconds"]
            == old[name]["proxy_statuses"]["one_candidate"]
        )
    for m in range(10, 15):
        a, r, d = (buckets(result[k]["by_minute"][str(m)]) for k in ("all", "radiant", "dire"))
        assert a == [x + y for x, y in zip(r, d, strict=True)]
        assert sum(a) == sum(
            row["proxy_statuses"].get("one_candidate", 0)
            for row in old["by_second"]
            if row["t"] // 60 == m
        )


def test_candidate_mode_requires_an_unchanged_original_report_and_verifies_separately(
    tmp_path, monkeypatch
):
    from dota_items.storage import json_bytes

    class Pool:
        def __init__(self, max_workers):
            assert max_workers == 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, func, rows):
            return ({"match_id": row["match_id"]} for row in rows)

    def aggregate(games, *, single_candidate):
        assert len(games) == 140
        base = {"matches": 140, "all": {"seconds": 84000, "proxy_statuses": {"one_candidate": 7}}}
        if single_candidate:
            base["single_candidate"] = {"all": {"seconds": 7}}
        return base

    rows = [dict(match_id=i + 1, build=6999, partition="development") for i in range(140)]
    monkeypatch.setattr(audit, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(audit.native, "load_development_sources", lambda: rows)
    monkeypatch.setattr(audit.native, "ROOT", tmp_path)
    monkeypatch.setattr(audit.transition, "aggregate", aggregate)
    directory = tmp_path / "docs/acceptance"
    directory.mkdir(parents=True)
    baseline = directory / "carry-transition-coverage-001.json"
    baseline.write_bytes(json_bytes(audit.coverage()))
    report = audit.coverage(single_candidate=True)
    assert report["all"]["seconds"] == 7
    with pytest.raises(FileNotFoundError):
        audit.verify(report)
    candidates = directory / "carry-transition-candidates-001.json"
    candidates.write_bytes(json_bytes(report))
    assert audit.verify(report)["team_seconds"] == 84000
    with pytest.raises(ValueError, match="only one"):
        audit.coverage(retention=True, single_candidate=True)
    candidates.write_bytes(b"{}")
    with pytest.raises(ValueError, match="differs"):
        audit.coverage(retention=True)
    baseline.write_bytes(b"{}")
    with pytest.raises(ValueError, match="differs"):
        audit.coverage(single_candidate=True)
