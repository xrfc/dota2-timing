"""Synthetic, single-observer tests for the whole-wave mechanism controls."""

import json
import math
from copy import deepcopy

import pytest
from test_whole_wave_review import first, original, unit

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave_forecast import access_rule, predict


def forecast(frames):
    return predict(first(frames), frames)


def test_forecasts_stop_at_each_anchor_with_or_without_a_future():
    frames = original()
    saved = deepcopy(frames)
    anchors = wave.freeze_match(1, 2, frames)
    assert [b["t"] for b in anchors] == [40, 70]

    def guarded_stream(prefix):
        yield from prefix
        pytest.fail("read beyond anchor")

    for before in anchors:
        prefix = frames[: before["t"] + 1]
        result = predict(json.loads(json.dumps(before)), frames)
        assert result == predict(before, prefix) == predict(before, guarded_stream(prefix))
        assert result == predict(before, [*prefix, {"t": before["t"] + 1, "heroes": []}])
        assert json.loads(json.dumps(result, allow_nan=False)) == result
        groups = result["features"]
        assert set(groups) == {"state", "composition", "history", "hero", "mechanism"}
        for key, group in groups.items():
            assert group and all(k.startswith(key + "_") for k in group)
            assert all(v is None or type(v) in (int, float) for v in group.values())
    assert frames == saved


def test_binding_rejects_foreign_claims_missing_anchor_and_ambiguous_history():
    frames = original()
    before = first(frames)
    with pytest.raises(ValueError, match="frozen"):
        predict({**before, "actor": "support"}, frames)
    with pytest.raises(ValueError, match="frozen"):
        predict(before, frames[:40])
    with pytest.raises(ValueError, match="ordered"):
        predict(before, frames[:35] + frames[34:])
    frames[38]["creeps"].append(frames[38]["creeps"][0])
    with pytest.raises(ValueError, match="identity"):
        predict(before, frames)


@pytest.mark.parametrize("team", [2, 3])
def test_shift_and_static_reference_match_the_old_side_relative_claim(team):
    frames = original()
    frames[40]["creeps"].append(unit("second", 2, 4500, -5500))
    frames[40]["heroes"][0]["x"] = 4000
    if team == 3:
        for f in frames:
            for u in f["heroes"] + f["creeps"]:
                u.update(x=-u["x"], y=-u["y"], team=5 - u["team"])
    before = wave.freeze_match(1, team, frames)[0]
    result = predict(before, frames)
    assert [c["expected"] for c in before["claims"]] == [wave.MOVE["push"], wave.ACCESS_NO]
    sign = 1 if team == 2 else -1
    assert result["geometry"]["point"]["x"] == pytest.approx(sign * (5025 + 650 / math.sqrt(2)))
    assert result["guesses"]["access"]["static"] == 0
    assert result["guesses"]["access"]["reach"] == 1


def test_same_fractional_balance_can_have_different_composition():
    frames = original()
    base = forecast(frames)["features"]
    old = frames[40]["creeps"][0]
    old.update(hp=50, kind="melee")
    frames[40]["creeps"].append(unit("second", 2, 4500, -5500, hp=50, kind="ranged"))
    split = forecast(frames)["features"]
    assert split["state"] == base["state"]
    assert split["composition"]["composition_own_total_hp"] == 100
    assert split["composition"]["composition_own_min_hp"] == 50
    assert split["composition"]["composition_own_melee"] == 1
    assert split["composition"]["composition_own_ranged"] == 1
    old["max_hp"] = None
    result = forecast(frames)
    assert result["features"]["state"]["state_hp_gap"] is None
    assert result["features"]["composition"]["composition_own_low_hp"] is None
    assert result["geometry"]["point"] == {"x": 5025, "y": -5500}
    assert set(result["guesses"]["access"].values()) <= {0, 1}
    assert set(result["guesses"]["meeting"].values()) <= {0, 1, 2}


@pytest.mark.parametrize(("dx", "direction"), [(100, 1), (-100, 2)])
def test_trend_and_loss_require_continuous_identity(dx, direction):
    frames = original()
    for second in [38, 39]:
        for creep in frames[second]["creeps"][:2]:
            creep["x"] -= (40 - second) * dx
    frames[40]["creeps"][0]["hp"] = 20
    result = forecast(frames)
    assert result["guesses"]["meeting"]["trend"] == direction
    assert result["features"]["history"]["history_own_loss_per_s_2"] == 40
    assert result["features"]["mechanism"]["mechanism_own_block_s"] == 0.5
    frames[39]["creeps"][0]["id"] = "other"
    interrupted = forecast(frames)
    assert interrupted["guesses"]["meeting"]["trend"] == 0
    for lag in (2, 6, 12):
        stats = interrupted["features"]["history"]
        assert stats[f"history_own_loss_per_s_{lag}"] is None
        assert stats[f"history_lead_speed_{lag}"] is None
    assert interrupted["features"]["mechanism"]["mechanism_own_block_s"] is None


def test_only_visible_reinforcements_with_unbroken_staging_have_progress():
    frames = original()
    base = forecast(frames)
    assert base["features"]["mechanism"]["mechanism_own_progress"] is None
    assert base["geometry"]["seconds"] == pytest.approx((19680 - 2 * 3250 - 480) / 650)
    frames[40]["creeps"].append(unit("a0", 2, -648, -6112))
    seen = forecast(frames)
    assert seen["features"]["mechanism"]["mechanism_own_progress"] == 3000
    assert seen["features"]["mechanism"]["mechanism_enemy_progress"] is None
    assert seen["geometry"]["seconds"] > base["geometry"]["seconds"]
    frames[35]["creeps"] = [c for c in frames[35]["creeps"] if c["id"] != "a0"]
    assert forecast(frames) == base


def test_slow_residual_consumption_can_censor_contact_without_altering_free_eta():
    frames = original()
    free = forecast(frames)
    for c in frames[40]["creeps"]:
        c["hp"] = 99
    blocked = forecast(frames)
    assert blocked["geometry"]["seconds"] == free["geometry"]["seconds"]
    assert blocked["geometry"]["mechanism_seconds"] == wave.HORIZON
    assert free["features"]["mechanism"]["mechanism_censored"] == 0
    assert blocked["features"]["mechanism"]["mechanism_censored"] == 1


@pytest.mark.parametrize(("dx", "blocker", "direction"), [(-1800, 1, 1), (1800, 0, 2)])
def test_residual_fight_delays_only_the_approaching_reinforcement(dx, blocker, direction):
    frames = original()
    for f in frames[:41]:
        for u in f["creeps"][:2] + f["heroes"]:
            u["x"] += dx
    free = forecast(frames)
    assert free["guesses"]["meeting"]["mechanism"] == direction
    frames[40]["creeps"][blocker]["hp"] = 99
    blocked = forecast(frames)
    assert blocked["guesses"]["meeting"]["mechanism"] == 0
    assert blocked["geometry"]["mechanism_seconds"] > free["geometry"]["mechanism_seconds"]
    assert blocked["features"]["mechanism"]["mechanism_censored"] == 0


def test_motion_uses_the_observation_window_and_falls_back_to_reach_on_gaps():
    frames = original()
    frames[40]["heroes"][0]["x"] = 3800
    frames[38]["heroes"][0]["x"] = 3700
    toward = forecast(frames)
    assert toward["guesses"]["access"]["motion"] == 1
    assert toward["features"]["hero"]["hero_closing_2"] == 50
    frames[38]["heroes"][0]["x"] = 3200  # Passes the location before the estimated meeting.
    assert forecast(frames)["guesses"]["access"]["motion"] == 0
    frames[38]["heroes"][0]["x"] = 3900
    assert forecast(frames)["guesses"]["access"]["motion"] == 0
    frames[39]["heroes"].pop(0)
    absent = forecast(frames)
    assert absent["features"]["hero"]["hero_closing_2"] is None
    assert absent["guesses"]["access"]["motion"] == absent["guesses"]["access"]["reach"] == 1


def test_last_sighting_age_must_not_contain_future_information():
    frames = original()
    frames[40]["enemies"] = [{"id": "e", "status": "hidden", "last": {"t": 31}}]
    assert forecast(frames)["features"]["hero"]["hero_enemy_last_seen_age"] is None
    frames[10]["heroes"].append({"team": 3, "id": "e"})
    assert forecast(frames)["features"]["hero"]["hero_enemy_last_seen_age"] is None
    frames[31]["heroes"].append({"team": 3, "id": "e"})
    frames[40]["enemies"][0]["last"]["t"] = 41
    hero = forecast(frames)["features"]["hero"]
    assert hero["hero_enemy_last_seen_age"] == 9
    assert hero["hero_enemy_nearest"] is None


def test_diagnostic_holds_reach_rule_and_window_boundaries_fixed():
    geometry = {"actor": {"x": 0, "y": 0}}
    point = {"x": 950, "y": 0}
    assert access_rule(geometry, point, 0, dynamic=False) == 1
    point["x"] = 650 + 13 * 300
    assert access_rule(geometry, point, 1, dynamic=False) == 0
    assert access_rule(geometry, point, 1, dynamic=True) == 1
    assert access_rule(geometry, point, 0, dynamic=True) == 0
    point["x"] = 650 + 49 * 300 + 1
    assert access_rule(geometry, point, 45, dynamic=True) == 0
    for invalid in (None, -1, math.nan, 50):
        with pytest.raises(ValueError, match="relative"):
            access_rule(geometry, point, invalid, dynamic=True)
