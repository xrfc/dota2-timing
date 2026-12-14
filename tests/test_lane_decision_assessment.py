"""Independent synthetic examples for the frozen opening-lane rules."""

from copy import deepcopy

import pytest

from dota_items.data.lane_decision_assessment import (
    freeze_decision,
    grade_decision,
    summarize_reviews,
)


def _point(ident, x, hp):
    return {"id": ident, "x": x, "y": 10, "hp": hp}


def situation():
    case = {
        "id": "100-2-125",
        "t": 125,
        "team": 2,
        "actor": "carry",
        "partner": "support",
        "opponent": "foe",
        "target": "creep-1",
        "frames": [
            {
                "t": 123,
                "heroes": [
                    _point("carry", 0, 250),
                    _point("support", 160, 100),
                    _point("foe", 220, 500),
                ],
                "creeps": [],
            },
            {
                "t": 125,
                "heroes": [
                    _point("carry", 0, 240),
                    _point("support", 90, 60),
                    _point("foe", 200, 500),
                ],
                "creeps": [_point("creep-1", 70, 50)],
            },
        ],
    }
    grasp = {
        "name": "medusa_gorgon_grasp",
        "level": 1,
        "activated": True,
        "hidden": False,
        "cd": 0,
        "mana_cost": 50,
        "base_cast_range": 625,
    }
    before = {
        "id": case["id"],
        "t": 125,
        "actor_state": {
            "hero": "carry",
            "mana": 55,
            "attack_range": 100,
            "attack_range_basis": "build_6999_hero_base",
            "abilities": [grasp],
        },
    }
    return case, before


def outcomes():
    reveal = {
        "id": "100-2-125",
        "start": 125,
        "end": 133,
        "last_hits": 1,
        "damage": [],
        "damage_window_known": True,
        "damage_uncertain": 0,
    }
    after = {
        "id": reveal["id"],
        "start": 125,
        "end": 133,
        "start_tick": 1000,
        "end_tick": 1800,
        "last_hits": 1,
        "last_hit_increases": [
            {"increase": 1, "from_t": 128, "to_t": 129, "from_tick": 1300, "to_tick": 1400}
        ],
        "actor_state": {"hero": "carry", "alive": True, "hp": 215},
        "partner_state": {"hero": "support", "alive": True, "hp": 20},
        "gap_start": 110,
        "gap_end": 150,
        "damage": [],
        "damage_uncertain": 0,
        "casts": [{"t": 127, "tick": 1200, "actor": "carry", "ability": "medusa_gorgon_grasp"}],
        "casts_window_known": True,
        "casts_uncertain": 0,
    }
    return reveal, after


def rows(data, section, field):
    return {r["key"]: r[field] for r in data[section]}


def test_predecision_projections_distinguish_actions_from_survival_forecasts():
    case, before = situation()
    frozen = freeze_decision(case, before)
    assert rows(frozen, "claims", "expected") == {
        "farm": True,
        "pressure": True,
        "self_alive": True,
        "partner_alive": False,
        "separation": True,
    }
    assert rows(frozen, "plans", "status")["dual"] == "available"
    assert frozen["focus"]["key"] == "cover_goal"
    assert frozen["focus"]["action_key"] == "grasp"
    assert frozen == freeze_decision(case, before)
    before["actor_state"]["mana"] = 49
    no_net = freeze_decision(case, before)
    assert rows(no_net, "plans", "status")["dual"] == "conditional"
    assert no_net["fingerprint"] != frozen["fingerprint"]
    assert rows(no_net, "claims", "expected") == rows(frozen, "claims", "expected")
    case["frames"][-1]["heroes"][0]["hp"] = 40
    assert freeze_decision(case, before)["focus"]["key"] == "self_alive"


def test_missing_enemy_history_abstains_on_trends_but_keeps_current_information():
    case, before = situation()
    case["frames"][0]["heroes"].pop()
    case["frames"][0]["enemies"] = [{"id": "foe", "status": "last_seen", "last": {"x": 5}}]
    expected = rows(freeze_decision(case, before), "claims", "expected")
    assert expected["farm"] is True
    assert expected["pressure"] is None
    assert expected["separation"] is None


def test_equal_distances_and_zero_extrapolated_health_have_explicit_ties():
    case, before = situation()
    case["frames"][-1]["creeps"][0]["x"] = 200
    case["frames"][0]["heroes"][2]["x"] = 200
    case["frames"][0]["heroes"][1].update(x=90, hp=75)
    expected = rows(freeze_decision(case, before), "claims", "expected")
    assert expected["farm"] is True
    assert expected["pressure"] is False
    assert expected["separation"] is False
    assert expected["partner_alive"] is False


def test_earlier_plan_is_immutable_while_observed_goals_can_change():
    case, before = situation()
    frozen = freeze_decision(case, before)
    sealed_copy = deepcopy(frozen)
    reveal, after = outcomes()
    review = grade_decision(frozen, reveal, after)
    assert review["fingerprint"] == frozen["fingerprint"]
    assert review["focus"]["status"] == "met"
    assert review["focus"]["action_status"] == "observed"
    assert rows(review, "checks", "verdict") == {
        "farm": "supported",
        "pressure": "contradicted",
        "partner_alive": "contradicted",
        "self_alive": "supported",
        "separation": "supported",
    }
    assert rows(review, "goals", "status")["dual_goal"] == "missed"
    assert rows(review, "actions", "status")["grasp_then_farm"] == "observed"
    after["partner_state"]["alive"] = False
    after["gap_end"] = None
    after["casts"][0]["ability"] = "different_spell"
    other = grade_decision(frozen, reveal, after)
    assert other["focus"]["status"] == "missed"
    assert other["focus"]["action_status"] == "not_observed"
    assert rows(other, "actions", "status")["cast_then_farm"] == "observed"
    assert rows(other, "actions", "status")["grasp_then_farm"] == "not_observed"
    assert frozen == sealed_copy


def test_action_and_target_remain_independent_when_help_cannot_be_attributed():
    frozen = freeze_decision(*situation())
    reveal, after = outcomes()
    after["casts"] = []
    after["casts_uncertain"] = 1
    after["gap_end"] = None
    after["partner_state"]["alive"] = None
    reveal["damage_uncertain"] = after["damage_uncertain"] = 1
    unknown = grade_decision(frozen, reveal, after)
    assert rows(unknown, "checks", "observed")["pressure"] is None
    assert unknown["focus"]["status"] == unknown["focus"]["action_status"] == "unknown"
    damage = {"t": 126, "attacker": "carry", "target": "foe", "value": 48}
    after["damage"] = [{**damage, "tick": 1100}]
    reveal["damage"] = [damage]
    changed = grade_decision(frozen, reveal, after)
    assert rows(changed, "checks", "observed")["pressure"] is True
    assert rows(changed, "actions", "status")["damage_then_farm"] == "observed"
    assert changed["focus"]["status"] == "unknown"


@pytest.mark.parametrize(
    "tick,expected",
    [(1299, "observed"), (1300, "unknown"), (1399, "unknown"), (1400, "not_observed")],
)
def test_only_strictly_ordered_events_demonstrate_cast_then_farm(tick, expected):
    frozen = freeze_decision(*situation())
    reveal, after = outcomes()
    after["casts"][0]["tick"] = tick
    review = grade_decision(frozen, reveal, after)
    assert rows(review, "actions", "status")["grasp_then_farm"] == expected


def test_partial_counter_proves_positive_but_cannot_disprove_it():
    frozen = freeze_decision(*situation())
    reveal, after = outcomes()
    after["last_hits"] = reveal["last_hits"] = None
    review = grade_decision(frozen, reveal, after)
    assert rows(review, "checks", "observed")["farm"] is True
    after["last_hit_increases"] = []
    review = grade_decision(frozen, reveal, after)
    assert rows(review, "checks", "observed")["farm"] is None


def test_future_hero_and_window_mismatches_are_rejected():
    case, before = situation()
    with pytest.raises(ValueError, match="future"):
        freeze_decision(case, {**before, "last_hits": 0})
    with pytest.raises(ValueError, match="future"):
        freeze_decision({**case, "frames": [*case["frames"], {"t": 126}]}, before)
    with pytest.raises(ValueError, match="hero"):
        freeze_decision(case, {**before, "actor_state": {"hero": "different"}})
    frozen = freeze_decision(case, before)
    reveal, after = outcomes()
    with pytest.raises(ValueError, match="fingerprint"):
        grade_decision({**frozen, "t": 130}, reveal, after)
    with pytest.raises(ValueError, match="anchor"):
        grade_decision(frozen, {**reveal, "id": "other"}, after)
    with pytest.raises(ValueError, match="last-hit"):
        grade_decision(frozen, {**reveal, "last_hits": 0}, after)
    with pytest.raises(ValueError, match="ticks"):
        grade_decision(frozen, reveal, {**after, "end_tick": 1200})
    with pytest.raises(ValueError, match="distance"):
        grade_decision(frozen, reveal, {**after, "gap_start": 999})


def test_summary_pairs_rule_and_baseline_and_weights_matches_equally():
    case, before = situation()
    reveal, after = outcomes()
    # First match has two verified positives. Second has one verified zero.
    # A third match lacks both the predecision creep and the complete counter.
    reviews = []
    for ident, with_last_hit, with_creep in [
        ("100-2-125", True, True),
        ("100-3-125", True, True),
        ("200-2-125", False, True),
        ("300-2-125", None, False),
    ]:
        c = deepcopy(case)
        if not with_creep:
            c["frames"][-1]["creeps"] = []
        current = freeze_decision({**c, "id": ident}, {**before, "id": ident})
        count = int(with_last_hit) if with_last_hit is not None else None
        reviewed = grade_decision(
            current,
            {**reveal, "id": ident, "last_hits": count},
            {
                **after,
                "id": ident,
                "last_hits": count,
                "last_hit_increases": after["last_hit_increases"] if count else [],
            },
        )
        reviews.append(reviewed)
    summary = summarize_reviews(reviews)
    metric = next(m for m in summary["metrics"] if m["key"] == "farm")
    assert summary["cases"] == 4 and summary["matches"] == 3
    assert metric["scored"] == 3 and metric["scored_matches"] == 2
    assert metric["accuracy"] == metric["baseline_accuracy"] == 2 / 3
    assert metric["match_accuracy"] == metric["match_baseline_accuracy"] == 1 / 2
    assert metric["supported"] == metric["baseline_correct"] == 2
    assert metric["unknown"] == metric["no_prediction"] == metric["no_observation"] == 1
    assert metric["both_missing"] == metric["contradicted"] == 1
    assert summarize_reviews([])["metrics"][0]["accuracy"] is None
    with pytest.raises(ValueError, match="duplicate"):
        summarize_reviews([reviews[0], reviews[0]])
