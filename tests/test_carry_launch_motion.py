"""Before-launch evidence only, with synthetic packet-end snapshots."""

from copy import deepcopy

import pytest

from dota_items.data import carry_launch_motion as motion

TARGET = "40-7"


def game(start=(409, 0), *, elapsed=1):
    shot = {
        "kind": "projectile",
        "tick": 301,
        "raw": 101,
        "wire_launch_tick": 100,
        "launch_id": 7,
        "source_team": 2,
        "source_id": "20-4",
        "source_xy": [10, 0],
        "target_id": TARGET,
        "target_team": 3,
        "target_class": "CDOTA_BaseNPC_Creep_Lane",
        "target_xy": [410, 0],
        "distance": 400,
        "visible_to": [2],
    }

    def packet(raw, xy):
        target = dict(life=0, hp=80, xy=list(xy), visible_to=[2], team=3)
        return dict(tick=raw + 200, raw=raw, units={TARGET: target})

    return {
        "schema": "carry-lane-evidence/1",
        "binding": dict(match_id=12, split="development", archive_sha256="synthetic"),
        "identity": {"match_id": 12},
        "interval_s": 1 / 30,
        "packets": [
            packet(99 - elapsed, start),
            packet(99, shot["target_xy"]),
            packet(101, [411, 0]),
            packet(103, [420, 0]),
        ],
        "attacks": [shot],
    }


def one(lane):
    [result] = motion.rows(lane, [7])
    return result


@pytest.mark.parametrize(
    ("start", "elapsed", "speed", "direction"),
    [
        ((409, 0), 1, 30, "receding"),
        ((409, 0), 2, 15, "receding"),
        ((411, 0), 2, -15, "approaching"),
        ((410, 0), 2, 0, "unchanged"),
        ((394, 112), 1, 0, "unchanged"),  # Distinct coordinates, equal radii.
        ((410.001, 0), 1, -0.03, "approaching"),
    ],
)
def test_signed_radial_speed_uses_native_elapsed_ticks(start, elapsed, speed, direction):
    lane = game(start, elapsed=elapsed)
    original = deepcopy(lane)
    assert one(lane) == {
        "launch_id": 7,
        "direction": direction,
        "reason": None,
        "radial_speed": pytest.approx(speed),
        "elapsed_ticks": elapsed,
        "distance_error": 0,
        "position_error": 0,
    }
    assert lane == original


def test_current_packet_units_and_future_are_never_read():
    lane = game()
    expected = one(lane)
    for packet in lane["packets"][2:]:
        del packet["units"]
    lane["attacks"].append(dict(kind="projectile_end", launch_id=7))
    lane["credit"] = {"deaths": [{"target_id": TARGET}]}
    lane["heroes"] = [{"tick": 298, "heroes": [{"id": "20-4", "xy": [-300, 2]}]}]
    assert one(lane) == expected
    lane["packets"].pop()
    lane["attacks"][0]["wire_launch_tick"] = 101
    assert one(lane) == expected


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"hp": 0}, "target_life_unconfirmed"),
        ({"life": 1}, "target_life_unconfirmed"),
        ({"team": 2}, "target_team_mismatch"),
        ({"visible_to": None}, "target_visibility_unconfirmed"),
        ({"visible_to": [3]}, "target_visibility_unconfirmed"),
        ({"xy": [float("inf"), 0]}, "missing_target_position"),
        ({"xy": [False, 1]}, "missing_target_position"),
    ],
)
@pytest.mark.parametrize("i", [0, 1])
def test_both_history_samples_require_visible_live_target(i, change, reason):
    lane = game()
    lane["packets"][i]["units"][TARGET].update(change)
    result = one(lane)
    assert result["direction"] == "unknown" and result["reason"] == reason
    assert result["radial_speed"] is result["elapsed_ticks"] is None


def test_never_borrow_another_generation_or_an_older_good_packet():
    lane = game()
    older = dict(deepcopy(lane["packets"][0]), tick=297, raw=97)
    units = lane["packets"][0]["units"]
    units["40-8"] = units.pop(TARGET)
    lane["packets"].insert(0, older)
    assert one(lane)["reason"] == "missing_target_entity"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"target_id": "40"}, "invalid_target_identity"),
        ({"target_team": 2}, "invalid_target_identity"),
        ({"visible_to": [3]}, "launch_visibility_unconfirmed"),
        ({"source_xy": None}, "missing_launch_position"),
        ({"distance": None}, "invalid_launch_distance"),
        ({"tick": 302}, "missing_launch_packet"),
        ({"raw": 100}, "invalid_launch_clock"),
        ({"wire_launch_tick": 99}, "invalid_wire_launch_tick"),
        ({"wire_launch_tick": 102}, "invalid_wire_launch_tick"),
        ({"wire_launch_tick": 100.0}, "invalid_wire_launch_tick"),
    ],
)
def test_unconfirmed_launch_or_open_left_clock_boundary(change, reason):
    lane = game()
    lane["attacks"][0].update(change)
    assert one(lane)["reason"] == reason


def test_geometry_disagreement_is_reported_without_correcting_distance():
    lane = game()
    lane["attacks"][0]["distance"] = 405
    result = one(lane)
    assert result["distance_error"] == -5 and result["reason"] == "launch_distance_mismatch"
    lane = game()
    lane["packets"][1]["units"][TARGET]["xy"] = [407, 4]
    result = one(lane)
    assert result["position_error"] == 5 and result["reason"] == "target_position_mismatch"
    assert result["radial_speed"] is None


def test_gaps_pauses_and_short_history_cannot_supply_motion():
    lane = game()
    lane["packets"][0]["raw"] = 99
    assert one(lane)["reason"] == "nonconsecutive_history"
    assert one(game(elapsed=3))["reason"] == "nonconsecutive_history"
    lane["packets"][1]["raw"] = 101
    assert one(lane)["reason"] == "invalid_launch_bracket"
    lane["packets"].pop(0)
    assert one(lane)["reason"] == "insufficient_history"


def test_launch_order_and_incomplete_archive_boundaries():
    lane = game()
    lane["attacks"].append(dict(lane["attacks"][0], launch_id=8))
    assert [r["launch_id"] for r in motion.rows(lane, [8, 7])] == [8, 7]
    for ids in ([7, 7], [True], [7.0], [9]):
        with pytest.raises(ValueError):
            motion.rows(lane, ids)
    lane["attacks"].append(dict(lane["attacks"][0]))
    with pytest.raises(ValueError, match="repeated projectile"):
        one(lane)


def test_development_and_packet_order_are_enforced():
    lane = game()
    lane["binding"]["split"] = "validation"
    with pytest.raises(ValueError, match="development"):
        one(lane)
    lane = game()
    lane["packets"][1]["tick"] = lane["packets"][0]["tick"]
    with pytest.raises(ValueError, match="repeated or unordered"):
        one(lane)
