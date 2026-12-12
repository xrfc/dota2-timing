"""Synthetic checks for the common 006 comparison on frozen damage pairs."""

from copy import deepcopy

import pytest
from test_carry_arrival import START, launch
from test_carry_attribution import example
from test_carry_contact_evidence import IMPACT

from dota_items.data import carry_attribution
from dota_items.data.carry_clock import LOG_TOLERANCE, rows


def game(*, width=2, strict=False):
    lane, native = example()
    native["binding"] = lane["binding"].copy()
    alert, log, wire = native["events"]
    if strict:
        alert["amount"] = log["amount"]
    if width == 2:
        del lane["packets"][IMPACT - 1]
        del lane["packets"][START - 1]
    wire["wire_launch_tick"] = START - width + 1
    lane["attacks"][0]["wire_launch_tick"] = wire["wire_launch_tick"]
    # Distinguish simulation coordinates, demo ticks and combat's raw timestamp.
    log["wire_s"] = (IMPACT - width + 1) * lane["interval_s"]
    return lane, native


def one(lane, native, observation=None):
    if observation is None:
        observation = carry_attribution.observe(lane, native)
    [row] = rows(lane, native, observation)
    return row


@pytest.mark.parametrize("width", [1, 2])
@pytest.mark.parametrize("strict", [True, False])
def test_scores_the_same_pair_without_modifying_attack_evidence(width, strict):
    lane, native = game(width=width, strict=strict)
    obs = carry_attribution.observe(lane, native)
    original = deepcopy((lane, native, obs))
    assert one(lane, native, obs) == {
        "launch_id": 7,
        "witness_id": 1,
        "combat_id": 2,
        "status": "scored",
        "group": "strict" if strict else "isolated",
        "carry": True,
        "competition": "no_competition",
        "damage_competition": False,
        "other_hero_launch": False,
        "other_hero_damage": False,
        "direct": False,
        "predicted_s": 0.4,
        "launch_wire": START - width + 1,
        "launch_raw": START,
        "launch_previous": START - width,
        "damage_wire": IMPACT - width + 1,
        "damage_raw": IMPACT,
        "damage_previous": IMPACT - width,
        "rounding_error_ticks": pytest.approx(0),
    }
    assert (lane, native, obs) == original


def test_damage_context_cannot_rewrite_earlier_launch_context():
    lane, native = game()
    baseline = one(lane, native)
    lane["attacks"].append(launch(START + 1, 8, "201-3"))
    assert one(lane, native) == {
        **baseline,
        "group": "added",
        "damage_competition": True,
        "other_hero_damage": True,
    }
    lane["attacks"].append(launch(START - 3, 9, "202-3"))
    assert one(lane, native)["competition"] == "competition"
    lane["attacks"] = lane["attacks"][:1]
    lane["attacks"].append(dict(launch(START - 2, 9, "202-3"), target_id=None))
    assert one(lane, native) == {**baseline, "competition": "unknown_competition"}


@pytest.mark.parametrize(
    ("time", "at_launch", "at_damage"),
    [
        (START - 61, False, False),
        (START - 60, True, False),
        (IMPACT - 60, True, True),
        (START, True, True),
        (START + 1, False, True),
        (IMPACT, False, True),
        (IMPACT + 1, False, False),
    ],
)
def test_hero_class_presence_uses_inclusive_windows_at_each_endpoint(time, at_launch, at_damage):
    lane, native = game()
    lane["attacks"].append(launch(time, 8, "201-3"))
    row = one(lane, native)
    assert row["other_hero_launch"] is at_launch
    assert row["other_hero_damage"] is at_damage
    assert row["status"] == "scored"


@pytest.mark.parametrize("source_class", ["CDOTA_BaseNPC_Creep_Lane", "CDOTA_Unit_Hero", None])
def test_no_hero_inference_for_unidentified_or_nonhero_sources(source_class):
    lane, native = game()
    lane["attacks"].append(dict(launch(START, 8, "201-3"), source_class=source_class))
    lane["attacks"].append(dict(launch(START, 9, "202-3"), target_id="40-7"))
    row = one(lane, native)
    assert row["competition"] == "competition" and row["damage_competition"]
    assert not row["other_hero_launch"] and not row["other_hero_damage"]
    assert row["group"] == "added" and row["status"] == "scored"


def test_keep_every_launch_without_imputing_unavailable_outcomes():
    lane, native = game()
    native["events"].clear()
    lane["heroes"][START // 6]["heroes"][0]["carry"] = None
    assert one(lane, native) == {
        "launch_id": 7,
        "status": "unpaired",
        "group": "unpaired",
        "carry": None,
        "competition": "no_competition",
        "other_hero_launch": False,
        "direct": False,
    }
    lane["attacks"].clear()
    assert rows(lane, native, carry_attribution.observe(lane, native)) == []


@pytest.mark.parametrize(
    ("key", "value"),
    [("distance", None), ("distance", -2), ("speed", 0), ("speed", float("inf")), ("speed", True)],
)
def test_invalid_ballistics_do_not_delete_pair(key, value):
    lane, native = game()
    lane["attacks"][0][key] = value
    result = one(lane, native)
    assert result["group"] == "isolated"
    assert result["status"] == "invalid_distance_or_speed"
    assert "predicted_s" not in result and "damage_wire" not in result


@pytest.mark.parametrize("value", [START - 2, START + 1, None, True, float(START)])
def test_native_launch_clock_must_be_integer_in_open_closed_bracket(value):
    lane, native = game()
    lane["attacks"][0]["wire_launch_tick"] = native["events"][2]["wire_launch_tick"] = value
    assert one(lane, native)["status"] == "invalid_launch_clock"


@pytest.mark.parametrize(
    ("offset", "status"),
    [
        (-2, "invalid_damage_clock"),
        (1, "invalid_damage_clock"),
        (-1 + LOG_TOLERANCE * 1.01, "off_grid_log_time"),
        (-1 - LOG_TOLERANCE * 0.99, "scored"),
        (0, "scored"),
    ],
)
def test_round_combat_clock_only_when_close_to_grid(offset, status):
    lane, native = game(strict=True)
    native["events"][1]["wire_s"] = (IMPACT + offset) * lane["interval_s"]
    row = one(lane, native)
    assert row["group"] == "strict" and row["status"] == status
    if status == "scored":
        assert row["damage_wire"] == round(IMPACT + offset)
        assert row["rounding_error_ticks"] == pytest.approx(abs(offset - round(offset)))


@pytest.mark.parametrize("raw", [START, IMPACT])
@pytest.mark.parametrize("width", [0, 3])
def test_adjacent_packets_must_advance_by_one_or_two_ticks(raw, width):
    lane, native = game(width=1)
    obs = carry_attribution.observe(lane, native)
    if width:
        del lane["packets"][raw - width + 1 : raw]
    else:
        lane["packets"][raw - 1]["raw"] = raw
    assert one(lane, native, obs)["status"] == "invalid_packet_brackets"


def test_cannot_widen_an_already_observed_damage_interval():
    lane, native = game(width=1)
    obs = carry_attribution.observe(lane, native)
    del lane["packets"][IMPACT - 1]
    assert one(lane, native, obs)["status"] == "invalid_packet_brackets"


@pytest.mark.parametrize(
    ("side", "field", "value", "status"),
    [
        (2, "source_handle", 200, "missing_or_conflicting_launch"),
        (2, "target_handle", 40, "missing_or_conflicting_launch"),
        (2, "is_attack", False, "missing_or_conflicting_launch"),
        (2, "projectile_handle", 0, "missing_or_conflicting_launch"),
        (1, "tick", IMPACT, "different_damage_packets"),
        (1, "raw", IMPACT + 1, "different_damage_packets"),
        (1, "wire_s", None, "missing_or_ambiguous_log"),
        (1, "damage_type", 2, "conflicting_damage_evidence"),
        (1, "event_id", 101, "missing_or_ambiguous_log"),
        (0, "target_id", "40-8", "conflicting_damage_evidence"),
    ],
)
def test_no_substitution_for_mismatched_native_messages(side, field, value, status):
    lane, native = game()
    obs = carry_attribution.observe(lane, native)
    native["events"][side][field] = value
    row = one(lane, native, obs)
    assert row["status"] == status and row["group"] == "isolated"
    assert (row["witness_id"], row["combat_id"]) == (1, 2)
    assert "launch_wire" not in row


@pytest.mark.parametrize("side", [1, 2])
def test_never_select_first_of_two_matching_messages(side):
    lane, native = game()
    obs = carry_attribution.observe(lane, native)
    native["events"].append(dict(native["events"][side], event_id=9))
    assert one(lane, native, obs)["status"] in {
        "missing_or_ambiguous_log",
        "missing_or_conflicting_launch",
    }


def test_global_corruption_is_not_a_missing_timing_observation():
    lane, native = game()
    obs = carry_attribution.observe(lane, native)
    obs["shots"].append(dict(obs["shots"][0], launch_id=17))
    with pytest.raises(ValueError, match="Reused"):
        rows(lane, native, obs)
    obs["shots"].pop()
    native["events"].append(native["events"][0])
    with pytest.raises(ValueError, match="repeated native"):
        rows(lane, native, obs)
    native["events"].pop()
    native["binding"]["archive_sha256"] = "other"
    with pytest.raises(ValueError, match="archive"):
        rows(lane, native, obs)
