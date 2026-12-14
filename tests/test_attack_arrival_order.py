"""Synthetic native messages against the recorded Juggernaut attack point."""

from copy import deepcopy
from itertools import permutations

import pytest

from dota_items.data import attack_arrival as frozen
from dota_items.data.attack_arrival_order import AMBIGUOUS_WINDUP, analyze


def _start(tick, **fields):
    return {
        "tick": tick,
        "dt": (tick - 200) / 10,
        "kind": "animation",
        "source_id": "10-2",
        "activity": 1503,
        "castpoint": 0.33,
        "playbackrate": 1.0,
        **fields,
    }


def _end(tick, source="10-2"):
    return dict(tick=tick, dt=(tick - 200) / 10, kind="animation_end", source_id=source)


def _scene(*events, death_tick=220, state=0):
    actor = dict(
        x=0,
        y=0,
        yaw=0,
        hp=900,
        life=0,
        last_attack_time=9.33,
        bat=1,
        attack_cap=1,
        unit_state=state,
    )
    target = dict(x=100, y=0, hp=30, life=0)
    key = dict(case_id="test", match=1, team=2, actor="npc_dota_hero_juggernaut", t=100)
    key["target"] = "213-7"
    creep = dict(target, id=key["target"], status="in_range", hp_band="within_low", range=150)
    anchor = dict(key, snapshot={"actor": actor}, creep={**creep, "distance": 100})
    frames = []
    for tick in range(185, 223):
        dt = (tick - 200) / 10
        unit = dict(target) if tick < death_tick else dict(target, hp=0, life=1)
        frames.append(dict(tick=tick, dt=dt, raw_time=10 + dt, actor=dict(actor), creep=unit))
    native = dict(
        key, anchor_tick=200, actor_id="10-2", frames=frames, events=[_start(190), *events]
    )
    return anchor, native


@pytest.mark.parametrize(
    ("death", "old_verdict"), [(220, "conditional_before"), (201, "conditional_late")]
)
def test_conflicting_tick_has_one_unknown_result_in_both_orders(death, old_verdict):
    reports = []
    for events in permutations([_start(199), _end(199)]):
        scene = _scene(*events, death_tick=death)
        original = deepcopy(scene)
        old = frozen.analyze(*scene)
        assert old["verdict"] == (
            old_verdict if events[-1]["kind"] == "animation_end" else "unknown"
        )
        report = analyze(*scene)
        assert scene == original
        assert report["verdict"] == "unknown" and "证据不足" in report["headline"]
        assert report["detail"] == report["ongoing_attack_or_control"] == AMBIGUOUS_WINDUP
        arrival = report["components"]["arrival"]
        assert arrival["status"] == "unknown" and arrival["lo"] is arrival["hi"] is None
        assert arrival["detail"] == AMBIGUOUS_WINDUP
        assert [r for r in report["timeline"] if r["kind"] == "arrival"] == [arrival]
        mark = next(r for r in report["timeline"] if r["kind"] == "anchor")
        assert mark["detail"].endswith(AMBIGUOUS_WINDUP)
        assert report["components"]["death"] == old["components"]["death"]
        assert report["evidence_counts"] == old["evidence_counts"]
        reports.append(report)
    assert reports[0] == reports[1]


@pytest.mark.parametrize(
    ("events", "verdict"),
    [
        ([], "conditional_before"),
        ([_start(199)], "unknown"),
        ([_start(198), _end(199)], "conditional_before"),
        ([_start(198), _end(198), _end(199)], "conditional_before"),
        ([_start(198), _end(198), _start(199)], "unknown"),
        ([_start(195), _end(195)], "conditional_before"),
        ([_start(199, source_id="10-3"), _end(199)], "conditional_before"),
        ([_start(199), _end(199, "10-3")], "unknown"),
        ([_start(199, activity=0), _end(199)], "conditional_before"),
        ([_start(199, playbackrate=None), _end(199)], "conditional_before"),
        ([_start(200), _end(200)], "conditional_before"),
    ],
)
def test_no_live_conflict_retains_entire_frozen_result(events, verdict):
    scene = _scene(*events)
    report = analyze(*scene)
    assert report["verdict"] == verdict
    assert report == frozen.analyze(*scene)


def test_later_unrelated_events_do_not_clear_conflict():
    scene = _scene(_start(198), _end(198), _end(199, "10-3"), _start(199, activity=0), _end(200))
    assert analyze(*scene)["detail"] == AMBIGUOUS_WINDUP


@pytest.mark.parametrize("state", [2, 32, 64])
def test_control_evidence_retains_priority_in_either_order(state):
    for events in permutations([_start(199), _end(199)]):
        scene = _scene(*events, state=state)
        report = analyze(*scene)
        assert "控制" in report["detail"]
        assert report == frozen.analyze(*scene)


def test_ambiguity_never_skips_entity_verification():
    anchor, native = _scene(_start(199), _end(199))
    with pytest.raises(ValueError, match="different target"):
        analyze(anchor, {**native, "target": "213-8"})
