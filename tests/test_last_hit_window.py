from copy import deepcopy

import pytest

from dota_items.data.last_hit_window import freeze_window, grade_window, summarize_windows


def hero(name, side, x, lh):
    return dict(id=name, team=side, x=x, y=-4500, hp=700, max_hp=800, lh=lh)


def soldier(key, x, hp, **kw):
    return {
        "id": key,
        "name": "foe_melee",
        "kind": "melee",
        "team": 3,
        "x": x,
        "y": -4500,
        "hp": hp,
        "max_hp": 200,
        "armor": 0,
        **kw,
    }


def fixture():
    case = dict(
        id="1-2-5",
        match=1,
        team=2,
        t=5,
        actor="carry",
        access=dict(start=10, t=11, end=13, enemy_id="wave", last_hits=0),
        cohorts={"enemy": {"wave": 4}},
    )
    frames = []
    for t in range(14):
        carry = {
            **hero("carry", 2, 0, 6),
            "attack_range": 150,
            "damage_min": 38,
            "damage_max": 48,
            "damage_bonus": 2,
            "cleave_quell_bonus": 0,
            "last_attack_time": 2 if t < 12 else 5,
        }
        heroes = [carry, hero("ally", 2, -220, 1)]
        if t <= 9:
            heroes.append(hero("missing", 3, 120 + t, None))
        heroes.append(hero("present", 3, 390, None))
        enemies = [
            {"id": "present", "status": "visible"},
            {"id": "missing", "status": "visible" if t <= 9 else "hidden"},
            {"id": "unknown", "status": "unknown"},
        ]
        creeps = [
            soldier("wave", 700 if t < 11 else 650, 44),
            soldier("old", 150, 33),
            soldier("other", 149, 60),
            soldier("outside", 1800.01, 5),
            soldier("ours", 115, 1, team=2),
        ]
        frames.append(dict(t=t, heroes=heroes, enemies=enemies, creeps=creeps, events=[]))
    return case, frames


def event(t, target="foe_melee", source="carry", skill=None):
    return dict(
        t=t - 1,
        tick=t * 30 - 1,
        attacker_team=2,
        attacker=source,
        target_team=3,
        target=target,
        value=17,
        inflictor=skill,
    )


def test_each_visible_target_and_nearest_reference_point():
    case, frames = fixture()
    before = freeze_window(case, frames)
    assert [s["t"] for s in before["seconds"]] == [10, 11, 12, 13]
    assert before["entry"] == 11
    sec = before["seconds"][1]
    assert sec["actor"]["range"] == 150 and "lh" not in sec["actor"]
    assert sec["ally"]["id"] == "ally"
    assert {c["id"] for c in sec["creeps"]} == {"old", "wave", "other", "ours"}
    first, second = sec["targets"]
    assert first["id"] == "wave" and first["status"] == "step" and first["step"] == 500
    assert first["point"] == {"x": 500, "y": -4500}
    assert first["hp_band"] == "within_roll"
    assert second["hp_band"] == "within_low" and second["status"] == "in_range"
    assert second["point"] == {"x": 0, "y": -4500}
    assert first["risk"]["ally"] == {"id": "ally", "origin": 220, "at_point": 720}
    roles = {r["id"]: r for r in first["risk"]["enemies"]}
    assert roles["present"] == dict(id="present", kind="visible", age=0, origin=390, at_point=110)
    assert roles["missing"]["kind"] == "last" and roles["missing"]["age"] == 2
    assert "unknown" not in roles
    assert (first["risk"]["unseen"], first["risk"]["never_seen"]) == (2, 1)
    missing = next(e for e in sec["enemies"] if e["id"] == "missing")
    assert missing["last"] == {"t": 9, "x": 129, "y": -4500}
    assert missing["previous"] == {"t": 8, "x": 128, "y": -4500}
    assert "x" not in missing
    assert "cohort" not in first and "last_hits" not in before


@pytest.mark.parametrize(
    ("hp", "band"), [(20, "within_low"), (25, "within_roll"), (26, "above_high")]
)
def test_conditional_damage_bands_use_target_armor_and_include_boundaries(hp, band):
    case, frames = fixture()
    # 10 armor, 32..40 damage including the known bonuses means 20..25 under our assumptions.
    actor = frames[11]["heroes"][0]
    actor.update(damage_min=22, damage_max=30, damage_bonus=2, cleave_quell_bonus=8)
    frames[11]["creeps"] = [soldier("wave", 150, hp, armor=10)]
    damage_target = freeze_window(case, frames)["seconds"][1]["targets"][0]
    assert damage_target["damage"]["basis"] == "armor_reference"
    assert (damage_target["damage"]["low"], damage_target["damage"]["high"]) == (20, 25)
    assert damage_target["hp_band"] == band


@pytest.mark.parametrize(("hp", "band"), [(50, "within_low"), (100, "within_roll")])
def test_exact_integer_hp_at_armor_adjusted_endpoints(hp, band):
    case, frames = fixture()
    frames[11]["heroes"][0].update(damage_min=53, damage_max=106, damage_bonus=0)
    frames[11]["creeps"] = [soldier("wave", 150, hp, armor=1)]
    target = freeze_window(case, frames)["seconds"][1]["targets"][0]
    assert (target["damage"]["low"], target["damage"]["high"]) == (50, 100)
    assert target["hp_band"] == band


def test_missing_attack_or_special_target_never_means_zero_damage_or_safe():
    case, frames = fixture()
    sec = frames[11]
    sec["heroes"][0]["attack_range"] = None
    sec["heroes"][0]["cleave_quell_bonus"] = None
    sec["creeps"] = [soldier("siege", 100, 30, kind="siege")]
    sec["events"] = [event(11), event(11, skill="spell"), event(11, source="other")]
    target = freeze_window(case, frames)["seconds"][1]["targets"][0]
    assert target["status"] == "unknown" and target["point"] is None and target["step"] is None
    assert target["damage"]["low"] is None and target["hp_band"] == "unknown"
    assert target["damage"]["observed"] == {"low": 17, "high": 17, "n": 1}
    assert target["risk"]["enemies"][0]["at_point"] is None
    sec["heroes"][0]["cleave_quell_bonus"] = 0
    assert freeze_window(case, frames)["seconds"][1]["targets"][0]["damage"]["high"] is None


def test_damage_upper_reference_also_admits_above_quarter_hp():
    case, frames = fixture()
    frames[11]["creeps"] = [
        soldier("half", 151, 49, max_hp=100),
        soldier("unknown-max", 0, 41, max_hp=None),
        soldier("not-low", 0, 51),
        soldier("boundary", 1800, 50),
    ]
    targets = freeze_window(case, frames)["seconds"][1]["targets"]
    assert [c["id"] for c in targets] == ["half", "unknown-max", "boundary"]
    assert targets[0]["step"] == 1 and targets[1]["distance"] == 0


def test_no_hidden_coordinates_proxy_tie_or_future_in_decision_second():
    case, frames = fixture()
    for f in frames:
        f["heroes"].append(hero("possible_other_ally", 2, 13, 2))
    frames[11]["enemies"][1].update(x=999999, y=999999, last=dict(t=12, x=999999, y=999999))
    frames[12]["events"] = [event(12)]
    full = freeze_window(case, frames)
    assert full["seconds"][1]["ally"] is None
    assert len(full["seconds"][1]["allies"]) == 2
    assert "999999" not in str(full)
    assert full["seconds"][1]["targets"][0]["damage"]["observed"] is None
    frames[12]["heroes"] = []
    frames[12]["creeps"] = []
    frames[12]["events"] = []
    case["cohorts"] = {"enemy": {"different": 3}}
    case["access"]["last_hits"] = 10
    assert freeze_window(case, frames)["seconds"][:2] == full["seconds"][:2]


def test_followup_damage_clock_and_zero_last_hits_are_independent():
    case, frames = fixture()
    frames[10]["events"] = [event(10)]
    frames[11]["events"] = [event(11), event(11, target="enemy_hero")]
    frames[12]["events"] = [event(12, skill="example"), event(12, source="ally")]
    before = freeze_window(case, frames)
    after = grade_window(case, before, frames)
    assert after["last_hits"] == 0 and after["cohort_ids"] == ["wave"]
    assert after["damage_events"] == 2 and after["damage_events_after_entry"] == 1
    assert after["attack_clock_advances"] == 1
    assert [s["attack_clock_advanced"] for s in after["seconds"]] == [None, False, True, False]
    assert [s["delta"] for s in after["seconds"]] == [None, 0, 0, 0]
    assert [s["damage"][0]["attack"] for s in after["seconds"][1:3]] == [
        "no_named_inflictor",
        "named_inflictor",
    ]
    assert all("id" not in ev for s in after["seconds"] for ev in s["damage"])


def test_reject_counter_disagreement_earlier_arrival_and_modified_frozen_scene():
    case, frames = fixture()
    before = freeze_window(case, frames)
    changed = deepcopy(before)
    changed["seconds"][0]["actor"]["range"] += 1
    with pytest.raises(ValueError, match="fingerprint"):
        grade_window(case, changed, frames)
    frames[-1]["heroes"][0]["lh"] += 1
    with pytest.raises(ValueError, match="zero last-hit"):
        grade_window(case, before, frames)
    frames[-1]["heroes"][0]["lh"] -= 1
    frames[10]["creeps"][0]["x"] = 649.9
    with pytest.raises(ValueError, match="Follow-up"):
        grade_window(case, before, frames)
    with pytest.raises(ValueError, match="first approach"):
        grade_window(case, freeze_window(case, frames), frames)


def test_distinct_denominators_count_only_entry_and_later_observations():
    case, frames = fixture()
    frames[10]["creeps"].append(soldier("before-entry", 0, 1, kind="siege"))
    before = freeze_window(case, frames)
    after = grade_window(case, before, frames)
    stats = summarize_windows([(before, after)])
    assert (stats["cases"], stats["matches"], stats["seconds"], stats["target_samples"]) == (
        1,
        1,
        3,
        6,
    )
    assert stats["target_geometry"] == {"in_range": 3, "step": 3, "unknown": 0}
    assert stats["target_hp_band"]["unknown"] == 0
    assert stats["case_counts"]["in_range_within_reference"] == 1
    assert stats["case_counts"]["step_nearer_visible_enemy"] == 1
    assert stats["case_counts"]["observed_damage"] == 0
    with pytest.raises(ValueError, match="Repeated"):
        summarize_windows([(before, after)] * 2)
