"""Front evidence uses only the existing team projection and original distance rules."""

import json
import runpy
import sys

import pytest
from test_carry_transition import frame, history, unit

from dota_items.data import carry_front_coverage as evidence
from dota_items.data import carry_transition as transition
from dota_items.storage import digest
from dota_items.workflow import transition_coverage as audit


@pytest.mark.parametrize("side", [2, 3])
@pytest.mark.parametrize(
    ("own", "enemy", "lane", "local"),
    [
        (6800, 6100, "both", "front"),
        (6800, 6099.99, "both", "separated"),
        (6800.01, 6100.01, "both", "enemy_only"),
        (6800, 6800.01, "both", "own_only"),
        (7000, 7100, "both", "neither"),
        (3000, 3000, "neither", "neither"),
        (3000, 5000, "enemy_only", "enemy_only"),
        (5000, 3000, "own_only", "own_only"),
        (3000, 7000, "enemy_only", "neither"),
        (7000, 3000, "own_only", "neither"),
    ],
)
def test_visibility_lane_and_pair_boundaries(side, own, enemy, lane, local):
    frames = history(side)
    sign = 1 if side == 2 else -1
    frames[-1]["creeps"] = [unit("a", side, sign * own), unit("b", 5 - side, sign * enemy)]
    views = {side: frames, 5 - side: []}
    game = transition.score(1, views, front_evidence=True)
    assert transition.aggregate({1: game}) == transition.aggregate({1: transition.score(1, views)})
    result = evidence.summarize(iter([game]))
    section = result["radiant" if side == 2 else "dire"]
    assert section["inside"][lane][local] == 1
    assert section["by_minute"]["10"]["inside"][lane][local] == 1
    assert section["missing_frame"] == 299 and result["all"]["missing_frame"] == 599
    assert section["by_minute"]["14"]["missing_frame"] == 60
    assert "person" not in game["rows"][0]


def test_off_lane_actor_can_still_be_near_a_pair():
    frames = history()
    frames[-1]["heroes"][0]["x"] = 3000
    frames[-1]["creeps"] = [unit("a", 2, 4000), unit("b", 3, 4700)]
    frames.append(frame(601))
    frames[-1]["heroes"].pop(1)
    game = transition.score(1, {2: frames, 3: [frame(600, 3)]}, front_evidence=True)
    data = evidence.summarize([game])
    assert data["radiant"]["outside"]["both"]["front"] == 1
    # Lone candidate and incomplete history still allow an observable lane.
    assert data["all"]["no_proxy"]["both"] == 2
    assert data["all"]["missing_frame"] == 597
    assert "nearby_sides" not in game["rows"][1]
    assert "nearby_sides" not in game["rows"][300]


@pytest.mark.parametrize(
    "fields",
    [
        dict(team=1),
        dict(team=2.0),
        dict(t=900),
        dict(t=599),
        dict(t=600.0),
        dict(nearby_sides=None),
        dict(nearby_sides="separated"),
        dict(proxy_status="unknown"),
        dict(own_lane_creeps=False),
        dict(enemy_lane_creeps=-1),
        dict(proxy_in_lane=1),
        dict(front=1),
        dict(nearby_sides="own_only"),
        dict(own_lane_creeps=0),
        dict(proxy_status="one_candidate"),
        dict(front=None),
        dict(proxy_status="missing_frame", front=None, proxy_in_lane=None),
    ],
)
def test_impossible_states_are_rejected(fields):
    game = transition.score(1, {2: history(), 3: []}, front_evidence=True)
    game["rows"][0].update(fields)
    with pytest.raises(ValueError):
        evidence.summarize([game])


def test_missing_frame_has_no_location_or_local_observation():
    game = transition.score(1, {2: [], 3: []}, front_evidence=True)
    game["rows"][0]["nearby_sides"] = "neither"
    with pytest.raises(ValueError):
        evidence.summarize([game])


@pytest.mark.parametrize(
    "args", [dict(single_candidate=True), dict(retention=True), dict(front_evidence=1)]
)
def test_front_diagnostic_is_exclusive(args, monkeypatch):
    monkeypatch.setattr(
        audit.native, "load_development_sources", lambda: pytest.fail("read inputs")
    )
    with pytest.raises(ValueError):
        audit.coverage(**{"front_evidence": True, **args})


def test_only_explicit_front_switch_reaches_workflow(monkeypatch, capsys):
    seen = {}

    def fake(workers, **flags):
        seen.update(flags)
        return {"ok": True}

    monkeypatch.setattr(audit, "coverage", fake)
    tool = audit.native.ROOT / "scripts/audit_transition_coverage.py"
    monkeypatch.setattr(sys, "argv", [str(tool), "--front-evidence"])
    runpy.run_path(str(tool), run_name="__main__")
    assert seen == dict(front_evidence=True, retention=False, single_candidate=False)
    assert json.loads(capsys.readouterr().out) == {"ok": True}


def test_front_report_preserves_all_original_denominators():
    def read(label):
        raw = (
            audit.native.ROOT / f"docs/acceptance/carry-transition-{label}-001.json"
        ).read_bytes()
        return json.loads(raw)

    report, baseline = read("front"), read("coverage")
    assert digest(baseline) == "ef0ce2db8e62317734c636b27585635fecf594ebedbc3011f38d94848ca557e5"
    assert report["schema"] == "carry-transition-front/1" and report["development_only"]
    assert report["coverage_sha256"] == digest(baseline)
    assert audit.verify(report)["team_seconds"] == 84000 and report["real_fits"] == 0
    assert report["matches"] == 140

    def row_count(section):
        no_proxy = sum(section["no_proxy"].values())
        inside, outside = [
            sum(sum(v.values()) for v in section[pos].values()) for pos in evidence.POSITIONS
        ]
        front = sum(section[p]["both"]["front"] for p in evidence.POSITIONS)
        both = section["no_proxy"]["both"] + sum(
            sum(section[p]["both"].values()) for p in evidence.POSITIONS
        )
        return {
            "seconds": inside + outside + no_proxy + section["missing_frame"],
            "missing": section["missing_frame"],
            "proxy": inside + outside,
            "proxy_in_lane": inside,
            "front": front,
            "both_lane_creeps": both,
            "both_lane_creeps_without_proxy": section["no_proxy"]["both"],
            "both_lane_creeps_proxy_no_front": both - section["no_proxy"]["both"] - front,
        }

    for name in ("all", "radiant", "dire"):
        totals = row_count(report[name])
        for k, n in totals.items():
            assert n == baseline[name][k]
            assert n == sum(row_count(sec)[k] for sec in report[name]["by_minute"].values())
    for minute, values in report["all"]["by_minute"].items():
        rows = [v for v in baseline["by_second"] if v["t"] // 60 == int(minute)]
        assert len(rows) == 60
        for k, n in row_count(values).items():
            assert n == sum(v[k] for v in rows)
            assert n == sum(
                row_count(report[side]["by_minute"][minute])[k] for side in ("radiant", "dire")
            )
    all_sides = report["all"]
    assert all_sides["outside"]["both"]["front"] == 8
    assert [
        sum(all_sides[pos]["both"][local] for pos in evidence.POSITIONS)
        for local in evidence.LOCAL["both"]
    ] == [12488, 3601, 1887, 1998, 10316]


@pytest.mark.parametrize(
    "other", [{"front_evidence": 1}, {"retention": True, "front_evidence": True}]
)
def test_requested_modes_cannot_be_mixed_even_for_one_game(other):
    with pytest.raises(ValueError, match="transition diagnostic"):
        transition.score(1, {2: [], 3: []}, **other)


def test_eligible_pairs_can_come_from_nonleading_creeps():
    frames = history()
    frames[-1]["creeps"] = [
        unit("a", 2, 3300),
        unit("b", 3, 6700),
        unit("c", 2, 6000),
        unit("d", 3, 3000),
    ]
    game = transition.score(1, {2: frames, 3: []}, front_evidence=True)
    assert evidence.summarize([game])["all"]["inside"]["both"]["front"] == 1
    frames[-1]["creeps"][2]["x"] = 5999
    game = transition.score(1, {2: frames, 3: []}, front_evidence=True)
    assert evidence.summarize([game])["all"]["inside"]["both"]["separated"] == 1


def test_front_table_cannot_bypass_a_mismatched_second(monkeypatch, tmp_path):
    from dota_items.storage import json_bytes

    class Pool:
        def __init__(self, max_workers):
            assert max_workers == 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, fn, bindings):
            assert fn.keywords == dict(retention=False, front_evidence=True)
            return ({"match_id": b["match_id"]} for b in bindings)

    def totals(games, *, single_candidate):
        assert not single_candidate and len(games) == 140
        return {"matches": 140, "all": {"seconds": 84000}, "by_second": [{"t": 600, "front": 1}]}

    matches = [dict(match_id=i + 1, build=6999, partition="development") for i in range(140)]
    monkeypatch.setattr(audit, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(audit.native, "load_development_sources", lambda: matches)
    monkeypatch.setattr(audit.native, "ROOT", tmp_path)
    monkeypatch.setattr(transition, "aggregate", totals)
    monkeypatch.setattr(evidence, "summarize", lambda games: pytest.fail("unverified seconds"))
    folder = tmp_path / "docs" / "acceptance"
    folder.mkdir(parents=True)
    reference = {
        "schema": "carry-transition-coverage/1",
        "development_only": True,
        "source_sha256": audit.native.CLOSEOUT["sha256"],
        "build": 6999,
        "real_fits": 0,
        "start": 600,
        "stop_exclusive": 900,
        **totals(matches, single_candidate=False),
    }
    reference["by_second"][0]["front"] = 2
    (folder / "carry-transition-coverage-001.json").write_bytes(json_bytes(reference))
    with pytest.raises(ValueError, match="differs"):
        audit.coverage(front_evidence=True)
