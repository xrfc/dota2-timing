"""Regression coverage for the temporal and visibility boundaries of the lane grid."""

from copy import deepcopy

import pytest

from dota_items.data.carry_timing import AttackHistory, _window, grid, samples


def scenario():
    actor = {
        "id": "12-42",
        "team": 2,
        "slot": 0,
        "alive": True,
        "carry": True,
        "xy": [0, 0],
        "visible_to": [2],
        "ranged": False,
        "damage_min": 52,
        "damage_max": 60,
        "damage_bonus": 3,
        "attack_range": 150,
        "base_attack_time": 1.7,
        "last_attack_time": 0,
    }
    enemy = dict(actor, team=3, id="14-65", carry=False, visible_to=[3], xy=[100, 0])
    target = {
        "team": 3,
        "xy": [100, 0],
        "visible_to": [2, 3],
        "hp": 180,
        "maximum": 550,
        "life": 0,
        "armor": 2,
    }
    evidence = {
        "identity": {"match_id": 1234},
        "start_s": 0,
        "interval_s": 1 / 30,
        "packets": [],
        "heroes": [],
        "attacks": [],
        "credit": {"deaths": []},
    }
    for t in range(0, 64, 2):
        units = {"21-6": dict(target, hp=180 - t), "23-2": dict(target, team=2)}
        evidence["packets"].append({"raw": t, "tick": t + 300, "units": units})
        if t % 6 == 0:
            evidence["heroes"].append(
                {
                    "tick": t + 300,
                    "raw": t,
                    "heroes": deepcopy([actor, enemy]),
                }
            )
    return evidence


def projectile(t, visible=(2,), kind="projectile"):
    return {
        "kind": kind,
        "tick": 300 + t,
        "raw": t,
        "visible_to": visible,
        "source_id": "12-42",
        "target_id": "21-6",
        "source_class": "CDOTA_Unit_Hero_Test",
        "target_class": "CDOTA_BaseNPC_Creep_Lane",
        "launch_id": 8,
        "travel_s": 0.4,
        "speed": 1000,
    }


def test_grid_matches_same_packet_and_ignores_all_future_information():
    evidence = scenario()
    evidence["attacks"] = [projectile(28)]
    original = list(grid(evidence))
    assert [row["tick"] for _, row in original] == [300, 318, 330, 348, 360]
    assert {row["target_id"] for _, row in original} == {"21-6"}
    x = original[2][1]["features"]
    assert (x["loss15"], x["loss30"], x["hits30"]) == (15, 30, 15)
    assert (x["own_flight"], x["arriving15"]) == (1, 1)
    assert not x["deny_in_range"]
    assert original[3][1]["features"]["incoming"] == 0
    edited = deepcopy(evidence)
    edited["attacks"].append(projectile(32, kind="projectile_end"))
    edited["packets"][16]["units"]["21-6"].update(hp=0, life=1)
    edited["heroes"][6]["heroes"][1]["visible_to"] = [2, 3]
    assert list(grid(edited))[:3] == original[:3]
    assert samples(edited)[0][2]["labels"]["death"] == 1
    assert samples(edited)[0][2]["labels"]["lh15"] is None


def test_hidden_observation_breaks_history_and_hidden_projectiles_are_ineligible():
    evidence = scenario()
    evidence["packets"][12]["units"]["21-6"]["visible_to"] = [3]
    evidence["attacks"] = [projectile(28, visible=(3,))]
    row = list(grid(evidence))[2][1]
    assert row["features"]["incoming"] == 0
    assert row["features"]["hits30"] is None
    assert row["features"]["loss15"] is None
    assert row["features"]["window_s"] is None
    evidence["heroes"][5]["heroes"][0]["carry"] = None
    assert 330 not in {row["tick"] for _, row in grid(evidence)}


def test_reused_projectile_id_is_not_an_observed_impact_and_ends_are_not_backfilled():
    hist = AttackHistory()
    hist.advance(10, [projectile(10)])
    hist.advance(11, [projectile(11, kind="projectile_reuse")])
    assert len(hist.flights) == 1
    hist.advance(12, [projectile(12, kind="projectile_end")])
    assert not hist.flights


def test_exact_limit_and_ambiguous_recovery_are_handled():
    horizon = _window(40, 0, 50, 0, 0.2, 0.8, True, False)
    assert horizon["ready_in_window"] is True
    assert horizon["command_from_s"] == pytest.approx(0.2)
    assert horizon["command_until_inclusive"]
    death = _window(40, 80, 50, 0, 0.25, 0.25, True, False)
    assert death["ready_in_window"] is False
    missing = _window(40, 80, 50, 0, None, 0.1, True, False)
    assert missing["ready_in_window"] is None
    assert "command_from_s" not in missing
    assert _window(40, None, 50, 0, 0, 0.2, True, False)["window_s"] is None


def test_animation_cannot_reveal_a_future_release():
    h = AttackHistory()
    actor = {"id": "12-42", "base_attack_time": 1.8, "last_attack_time": 2.3}
    attack = dict(projectile(60, kind="attack_animation"), castpoint_s=0.3, playback_rate=1.2)
    h.advance(60, [attack])
    assert h.profile(actor, 63)[:4] == (None, None, None, True)
    assert h.profile(actor, 72)[:4] == pytest.approx((1.5, 1.1, 0.3, False))


def test_reject_mismatched_frame_clock():
    evidence = scenario()
    evidence["heroes"][2]["raw"] = 13
    evidence["heroes"][3]["raw"] = 17
    with pytest.raises(ValueError, match="clock"):
        list(grid(evidence))
