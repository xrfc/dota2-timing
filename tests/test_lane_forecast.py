"""Synthetic #89 publications. No replay archive is needed."""

from copy import deepcopy

import pytest
from test_lane_decision_assessment import outcomes, situation

from dota_items.data.lane_decision_assessment import BASELINE, freeze_decision, grade_decision
from dota_items.data.lane_forecast import labels, predict


def decision():
    case, context = situation()
    context["tick"] = 1000
    case["frames"][-1]["creeps"][0].update(max_hp=400, team=3, kind="ranged")
    return {"id": case["id"], "case": case, "context": context}


def seal(row):
    return {**row, "assessment": freeze_decision(row["case"], row["context"])}


def followup(before, **changes):
    reveal, obs = outcomes()
    obs.update(changes)
    reveal.update({k: obs[k] for k in ("last_hits", "damage_uncertain")})
    reveal["damage"] = [{k: v for k, v in event.items() if k != "tick"} for event in obs["damage"]]
    review = grade_decision(before["assessment"], reveal, obs)
    return {"id": before["id"], "review": review, "observations": obs}


def test_groups_keep_distances_motion_and_health_separate():
    raw = decision()
    old, new = raw["case"]["frames"]
    old["creeps"] = [{**new["creeps"][0], "id": "creep-2", "hp": 110}]
    new["creeps"].append({**new["creeps"][0], "id": "creep-3", "x": 1000})
    before = seal(raw)
    copy = deepcopy(before)
    result = predict(before)
    assert before == copy
    features = result["features"]
    keys = [key for group in features.values() for key in group]
    assert len(set(keys)) == len(keys)
    assert all(v is None or type(v) in (int, float) for g in features.values() for v in g.values())
    assert features["state"]["actor_target_distance"] == 70
    assert features["composition"]["target_hp_fraction"] == 0.125
    assert features["composition"]["enemy_low_creeps"] == 1
    assert features["composition"]["enemy_ranged_creeps"] == 1
    history = features["history"]
    assert history["target_hp_change"] is None  # different entity
    assert history["partner_gap_change"] == 50
    assert history["partner_withdrawal"] == 70
    assert history["actor_withdrawal"] == 0
    assert history["partner_hp_change"] == -40
    assert features["mechanism"]["partner_burst_hp"] == 20
    assert result["guesses"]["partner_alive"] == {"mechanism": 1}
    assert labels(before, followup(before))["partner_alive"]["expected"] == 0


@pytest.mark.parametrize("field,value", [("mana", 49), ("cd", 1), ("activated", False)])
def test_resource_constraints_change_pressure_without_rewriting_original_claims(field, value):
    raw = decision()
    available = seal(deepcopy(raw))
    actor = raw["context"]["actor_state"]
    (actor if field == "mana" else actor["abilities"][0])[field] = value
    unavailable = seal(raw)
    assert available["assessment"]["claims"] == unavailable["assessment"]["claims"]
    first, second = predict(available), predict(unavailable)
    assert first["features"]["hero"]["actor_funded_off_cd"] == 1
    assert second["features"]["hero"]["actor_funded_off_cd"] != 1
    assert first["guesses"]["pressure"]["mechanism"] == 1
    assert second["guesses"]["pressure"]["mechanism"] == 0


def test_unknown_ranges_and_history_keep_the_same_feature_schema_and_mask():
    raw = decision()
    actor = raw["context"]["actor_state"]
    actor.update(attack_range=69, abilities=[])
    short = predict(seal(raw))
    assert short["guesses"]["farm"]["mechanism"] == 0
    actor["attack_range_basis"] = "unbound"
    raw["case"]["frames"].pop(0)
    before = seal(raw)
    result = predict(before)
    for group, values in result["features"].items():
        assert values.keys() == short["features"][group].keys()
    assert result["features"]["hero"]["actor_base_range"] is None
    assert result["features"]["mechanism"]["grasp_in_base_range_and_ready"] is None
    assert result["guesses"] == {key: {"mechanism": int(value)} for key, value in BASELINE.items()}
    truth = labels(before, followup(before, gap_end=None, partner_state={"alive": False}))
    assert truth["pressure"]["expected"] is None
    assert truth["pressure"]["observed"] == 0
    assert truth["separation"]["flags"] == [
        "missing_partner_opponent_positions",
        "missing_endpoint_gap",
        "partner_dead",
        "opponent_unobserved",
    ]
    assert truth["partner_alive"]["observed"] == 0


def test_positive_evidence_survives_incomplete_endpoints():
    before = seal(decision())
    missing = followup(before, last_hits=None, last_hit_increases=[], damage_uncertain=1)
    unknown = labels(before, missing)
    assert unknown["farm"]["observed"] is None
    assert unknown["farm"]["reason"] == "missing_last_hit_counter"
    assert unknown["pressure"]["observed"] is None
    assert unknown["pressure"]["reason"] == "uncertain_damage_attribution"
    hit = {"t": 126, "tick": 1100, "attacker": "carry", "target": "foe", "value": 5}
    seen = labels(before, followup(before, last_hits=None, damage_uncertain=1, damage=[hit]))
    for task in ("farm", "pressure"):
        assert seen[task] == {"observed": 1, "expected": 1, "reason": None, "flags": []}


def test_rejects_contamination_rewritten_sources_and_mismatched_reviews():
    before = seal(decision())
    after = followup(before)
    with pytest.raises(ValueError, match="standalone"):
        predict({**before, "after": after})
    with pytest.raises(ValueError, match="tick"):
        labels(before, {**after, "observations": {**after["observations"], "start_tick": 999}})
    after["review"]["checks"][0]["observed"] = 1  # even bool -> int must fail
    with pytest.raises(ValueError, match="published lane review"):
        labels(before, after)
    before["case"]["frames"][0]["heroes"][0]["hp"] += 1
    with pytest.raises(ValueError, match="source"):
        predict(before)
    before["case"]["frames"].append({"t": 126})
    with pytest.raises(ValueError, match="future"):
        predict(before)


def test_even_a_resealed_decision_cannot_duplicate_creeps_or_mix_hero_sources():
    raw = decision()
    current = raw["case"]["frames"][-1]
    current["heroes"][0]["mana"] = 10
    with pytest.raises(ValueError, match="hero context"):
        predict(seal(raw))
    current["heroes"][0]["mana"] = 55
    other = {**current["creeps"][0], "id": "unrelated"}
    current["creeps"].extend([other, other])
    with pytest.raises(ValueError, match="duplicate"):
        predict(seal(raw))
