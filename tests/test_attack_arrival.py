import json
import shutil
import subprocess
from copy import deepcopy

import pytest

from dota_items.data import attack_arrival as timing
from dota_items.workflow import arrival_blind


@pytest.fixture
def scene(monkeypatch):
    monkeypatch.setattr(
        timing, "_hero_reference", lambda _: {"AttackAnimationPoint": 0.3, "ProjectileSpeed": 1000}
    )
    actor = dict(
        x=0,
        y=0,
        yaw=0,
        hp=900,
        life=0,
        last_attack_time=9.3,
        bat=1.0,
        attack_cap=1,
        unit_state=0,
        lh=4,
    )
    target = dict(x=100, y=0, hp=30, life=0)
    anchor = dict(
        case_id="test",
        match=1,
        team=2,
        actor="test_hero",
        t=100,
        target="213-7",
        snapshot={"actor": actor},
        creep={
            **target,
            "id": "213-7",
            "status": "in_range",
            "hp_band": "within_low",
            "range": 150,
            "distance": 100,
        },
    )
    frames = []
    for i in range(-15, 23):
        dt = i / 10
        creep = dict(target) if i < 20 else dict(target, hp=0, life=1)
        frames.append(dict(tick=i + 200, dt=dt, raw_time=10 + dt, actor=dict(actor), creep=creep))
    e = dict(
        tick=190,
        dt=-1.0,
        kind="animation",
        source_id="10-2",
        activity=1503,
        castpoint=0.3,
        playbackrate=1.0,
    )
    native = {k: anchor[k] for k in ("case_id", "match", "team", "actor", "t", "target")}
    native.update(anchor_tick=200, actor_id="10-2", frames=frames, events=[e])
    return anchor, native


def test_charge_cooldown_from_start_and_compare_same_creep(scene):
    anchor, n = scene
    r = timing.analyze(anchor, n)
    assert r["verdict"] == "conditional_before" and r["held_in_range_until_release"]
    assert r["components"]["ready"]["duration_s"] == 0
    assert r["components"]["windup"]["duration_s"] == 0.3
    assert r["components"]["flight"]["duration_s"] == 0
    assert r["components"]["flight"]["lo"] is None
    assert r["components"]["arrival"]["lo"] == pytest.approx(0.3)
    assert r["components"]["arrival"]["hi"] == pytest.approx(0.5)
    assert (r["components"]["death"]["lo"], r["components"]["death"]["hi"]) == (1.9, 2.0)
    assert r["components"]["previous_attack"]["lo"] == pytest.approx(-0.7)
    assert r["components"]["previous_attack"]["origin"] == {"x": 0, "y": 0}


def test_observed_early_death_or_overlap_with_release(scene):
    a, n = scene
    for f in n["frames"]:
        if f["dt"] >= 0.1:
            f["creep"].update(life=1, hp=0)
    assert timing.analyze(a, n)["verdict"] == "conditional_late"
    for f in n["frames"]:
        if f["dt"] < 0.4:
            f["creep"].update(life=0, hp=30)
    assert timing.analyze(a, n)["verdict"] == "unknown"


def test_three_different_life_inputs_have_the_same_published_bound(scene):
    anchor, sample = scene
    endpoints = []
    for state, hp in [(1, 7), (2, 7), (0, 0)]:
        native = deepcopy(sample)
        for frame in native["frames"]:
            if frame["dt"] >= 0.1:
                frame["creep"].update(life=state, hp=hp)
        event = timing.analyze(anchor, native)
        assert event["verdict"] == "conditional_late"
        endpoints.append(event["components"]["death"])
        original = deepcopy(event)
        feedback = arrival_blind.feedback_view(event)
        assert "晚于生命记录终点" in feedback["headline"]
        assert "零血、濒死或死亡" in feedback["detail"]
        assert "已核实这只兵死亡" not in str(feedback)
        assert "死亡区间" not in str(feedback)
        assert event == original
    assert endpoints[0] == endpoints[1] == endpoints[2]


def test_blind_feedback_matches_current_map_for_synthetic_frozen_rows(scene):
    node = shutil.which("node")
    if not node:
        pytest.skip("Map comparison requires Node.js")
    anchor, sample = scene
    events = []
    for change in ("late", "before", "overlap", "absent", "lower", "range", "control"):
        native = deepcopy(sample)
        for frame in native["frames"]:
            t = frame["dt"]
            if change == "late" and t >= 0.1 or change == "overlap" and t >= 0.4:
                frame["creep"].update(life=1, hp=1)
            if change == "absent" and t >= 0.3 or change == "lower" and t > 1:
                frame["creep"] = None
            if change == "range" and t > 0.1:
                frame["creep"]["x"] = 200
            if change == "control" and t == 0:
                frame["actor"]["unit_state"] = 32
        events.append(timing.analyze(anchor, native))
    # Keep the page's initial fetch pending. Only the pure functions see these fixtures.
    script = """
const fs = require("node:fs"), vm = require("node:vm");
const ctx = vm.createContext({window:{},fetch:()=>new Promise(()=>{})});
vm.runInContext(fs.readFileSync(process.argv[1],"utf8"),ctx);
ctx.rows = JSON.parse(fs.readFileSync(0,"utf8"));
const result = vm.runInContext(`rows.map(row => {
  checkLife(row);
  return {headline:verdictNames[row.verdict], detail:comparison(row),
    assumptions:timingAssumptions(row),
    timeline:row.timeline.map(e=>e.kind==="death"?eventForDisplay(e):e)};
})`,ctx);
process.stdout.write(JSON.stringify(result));
"""
    ui = arrival_blind.ROOT / "src/dota_items/workflow/attack_arrival_ui/app.js"
    mapped = subprocess.check_output(
        [node, "-e", script, ui], input=json.dumps(events).encode(), timeout=10
    )
    feedback = [arrival_blind.feedback_view(event) for event in events]
    assert json.loads(mapped) == feedback
    assert "区间重叠" in feedback[2]["detail"]
    assert "去向不明" in feedback[3]["detail"]
    assert "早于末次存活" in feedback[4]["headline"]
    assert "无法确认目标" in feedback[5]["detail"]
    assert "控制" in feedback[6]["detail"]


def test_absence_and_name_only_logs_do_not_supply_death_or_attacker(scene):
    a, n = scene
    n["events"].append(
        dict(kind="combat", tick=200, dt=0, attacker="carry", target_name="creep", log_type="DEATH")
    )
    for f in n["frames"]:
        if f["dt"] >= 0.3:
            f["creep"] = None
    r = timing.analyze(a, n)
    assert r["verdict"] == "unknown" and r["components"]["death"]["hi"] is None
    assert r["components"]["death"]["lo"] == 0.2
    assert r["evidence_counts"]["same_name_logs"] == 1
    assert r["evidence_counts"]["other_damage_alerts"] == 0


def test_verified_survival_beyond_arrival_does_not_require_observed_death(scene):
    a, n = scene
    n["frames"] = [f for f in n["frames"] if f["dt"] <= 1]
    r = timing.analyze(a, n)
    assert r["verdict"] == "conditional_before"
    assert r["components"]["death"]["hi"] is None


def test_unfinished_windup_and_known_control_prevent_new_swing_ruling(scene):
    a, n = scene
    pending = {**n["events"][0], "tick": 199, "dt": -0.1}
    n["events"].append(pending)
    r = timing.analyze(a, n)
    assert r["verdict"] == "unknown" and "已起手" in r["ongoing_attack_or_control"]
    n["events"].append(dict(kind="animation_end", source_id="10-2", tick=199, dt=-0.1))
    assert timing.analyze(a, n)["verdict"] == "conditional_before"
    next(f for f in n["frames"] if f["dt"] == 0)["actor"]["unit_state"] = 32
    r = timing.analyze(a, n)
    assert r["verdict"] == "unknown" and "控制" in r["ongoing_attack_or_control"]


def test_no_use_of_future_animation_at_same_tick_for_hypothesis(scene):
    a, n = scene
    n["events"][0].update(tick=200, dt=0)
    r = timing.analyze(a, n)
    assert r["verdict"] == "unknown" and r["components"]["ready"]["duration_s"] is None
    assert any(e["kind"] == "windup" and e["status"] == "observed" for e in r["timeline"])


def test_wrong_target_serial_and_hidden_movement_cannot_certify_hit(scene):
    a, n = scene
    with pytest.raises(ValueError, match="different target"):
        timing.analyze(a, {**n, "target": "213-8"})
    other = deepcopy(n)
    other["frames"][15]["creep"]["hp"] += 1
    with pytest.raises(ValueError, match="Different actor or creep"):
        timing.analyze(a, other)
    for f in n["frames"]:
        if f["dt"] > 0.1:
            f["creep"]["x"] = 200
    r = timing.analyze(a, n)
    assert r["verdict"] == "unknown" and r["held_in_range_until_release"] is False


def test_prior_projectile_separate_from_fresh_swing_and_lead_time(scene):
    a, n = scene
    for f in n["frames"]:
        f["actor"]["attack_cap"] = 2
    n["events"].append(
        dict(
            kind="projectile",
            tick=196,
            dt=-0.4,
            source_id="10-2",
            target_id="213-7",
            speed=500,
            is_attack=True,
            handle=12,
            source_xy={"x": -10, "y": 2},
        )
    )
    r = timing.analyze(a, n)
    assert r["evidence_counts"]["earlier_own_projectiles_to_target"] == 1
    assert r["components"]["flight"]["duration_s"] == pytest.approx(0.2)
    assert r["components"]["arrival"]["lo"] == pytest.approx(0.5)
    observed = next(e for e in r["timeline"] if e["tick"] == 196 and e["kind"] == "projectile")
    assert observed["origin"] == {"x": -10, "y": 2}


def test_same_tick_alert_only_certifies_named_controller_and_victim(scene):
    a, n = scene
    hint = dict(
        kind="overhead",
        tick=202,
        dt=0.2,
        target_id="213-7",
        alert_type=18,
        value=40,
        source_player_is_actor=False,
        source_player_hero_id="300-2",
        source_xy=None,
    )
    n["events"] += [hint, {**hint, "target_id": "213-8"}, {**hint, "source_player_hero_id": None}]
    r = timing.analyze(a, n)
    assert r["evidence_counts"]["other_damage_alerts"] == 1
    hit = next(
        e for e in r["timeline"] if e["kind"] == "other_attack" and e["status"] == "observed"
    )
    assert hit["origin"] is None and hit["point"] == {"x": 100, "y": 0}


def test_native_and_historical_turn_are_required_for_angle_estimate(scene):
    a, n = scene
    for f in n["frames"]:
        f["actor"]["yaw"] = 90
    assert timing.analyze(a, n)["verdict"] == "unknown"
    for i, f in enumerate(n["frames"]):
        if f["dt"] < -0.1:
            f["actor"]["yaw"] = (i * 30) % 360
    turn = timing.analyze(a, n)["components"]["turn"]
    assert turn["facing_deg"] == 90 and turn["duration_s"] == pytest.approx(0.3)


@pytest.mark.parametrize(
    ("source_class", "source_name", "team", "kind", "label"),
    [
        (
            "CDOTA_BaseNPC_Tower",
            "npc_dota_goodguys_tower1_bot",
            2,
            "projectile",
            "己方下路一塔的普攻弹道",
        ),
        ("CDOTA_Unit_Hero_Rubick", "npc_dota_hero_rubick", 3, "order", "敌方拉比克下令攻击"),
        (
            "CDOTA_BaseNPC_Creep_Lane",
            "npc_dota_creep_goodguys_ranged",
            2,
            "projectile",
            "己方远程兵的普攻弹道",
        ),
        ("CDOTA_BaseNPC_Tower", "unregistered_name", 2, "projectile", "己方防御塔的普攻弹道"),
    ],
)
def test_identified_source_uses_its_native_team_and_unit_name(
    scene, source_class, source_name, team, kind, label
):
    a, n = scene
    n["events"].append(
        dict(
            kind=kind,
            source_id="50-6",
            source_class=source_class,
            source_name=source_name,
            source_team=team,
            tick=201,
            dt=0.1,
            target_id=n["target"],
            is_attack=True,
            speed=900,
            order_type=4,
        )
    )
    r = timing.analyze(a, n)
    assert any(label in row["label"] for row in r["timeline"])
    assert r["evidence_counts"]["other_damage_alerts"] == 0
