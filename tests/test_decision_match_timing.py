"""Probe the time hypothesis independently of the authored future and checklist."""

from copy import deepcopy
from itertools import product
from random import Random

import pytest

from dota_items.contracts.decision_match import CHAPTERS, Start, player
from dota_items.data.decision_match_timing import _travel, timing
from dota_items.workflow import decision_match_world as world

INDICES = (0, 1, 2, 4, 5, 7)


def point(index, match=401):
    s = Start(player(match), index, CHAPTERS[index][1])
    return s, world.state(s)


def boundary(index, delta, match=401):
    """New geometry with an independently known first feasible arrival."""
    s, a = point(index, match)
    a["speed"] = 10
    x, y = a["xy"]
    sign = 1 if s.player.observer_team == 2 else -1

    def shift(dx):
        return [x + sign * (dx + delta), y]

    if index == 1:
        unit = next(u for u in a["units"] if u["entity"] == a["target"])
        unit["xy"] = shift(a["attack_range"] + 80)
    elif index == 4:
        a["sites"]["camp"] = shift(90)
        next(u for u in a["units"] if u["kind"] == "neutral")["xy"] = shift(90)
    elif index == 5:
        a["tp"] = False
        a["sites"]["support"] = shift(110)
    elif index == 7:
        a["sites"]["retreat"] = shift(300)
    else:
        a["sites"]["front"] = shift(200 if index == 0 else 180)
    return s, a


@pytest.mark.parametrize("index", INDICES)
@pytest.mark.parametrize("match", (401, 404))
def test_equal_inside_outside_and_absent_speed(index, match):
    for delta, answer in ((-1, "yes"), (0, "yes"), (1, "no")):
        s, a = boundary(index, delta, match)
        original = deepcopy(a)
        r = timing(s, a)
        assert r["prediction"] == answer
        assert r["paths"][0]["margin"] == -delta * (2 if index == 4 else 1)
        assert timing(s, a, wait=1)["prediction"] == "no"
        assert original == a
        for a["speed"] in (0, None):
            assert timing(s, a)["prediction"] == "unknown"


def test_tenths_are_minimal_no_early_rounding_or_free_approaches():
    random = Random(20261216)
    for _ in range(2000):
        x, y = (random.randint(-20000, 20000) for _ in range(2))
        speed = random.randrange(1, 1000000)
        reach = random.randrange(0, 30000)
        t = _travel([0, 0], [x, y], speed, reach)
        squared = 100 * (x * x + y * y)
        assert t >= 0 and (speed * t + 10 * reach) ** 2 >= squared
        assert t == 0 or (speed * (t - 1) + 10 * reach) ** 2 < squared
    assert _travel([0, 0], [3, 4], None, 5) == 0
    assert _travel([0, 0], [3, 4], None, 4) is None
    assert _travel([0, 0], [100, 1], 100) == 11


@pytest.mark.parametrize("wait", [-1, 21, 0.0, True, None, "0"])
def test_invalid_delay_does_not_enter_a_claim(wait):
    with pytest.raises(ValueError, match="delay"):
        timing(*point(0), wait=wait)


@pytest.mark.parametrize("index", INDICES)
def test_missing_or_dead_never_answer_even_with_a_negative_condition(index):
    s, a = point(index, 403)
    a["route"] = a["landing"] = a["tower"] = False
    assert timing(s, a)["prediction"] == "unknown"
    assert not timing(s, a)["paths"]
    assert timing(*point(7, 408))["paths"] == []


@pytest.mark.parametrize("index", INDICES)
def test_strictly_before_any_action_or_result(monkeypatch, index):
    def future(*_):
        pytest.fail("a later source was consulted")

    monkeypatch.setattr(world, "activity", future)
    monkeypatch.setattr(world, "results", future)
    s, a = point(index)
    assert timing(s, a)["prediction"] == "yes"
    # Wrong future facts cannot be passed off as part of the current observation.
    with pytest.raises(ValueError, match="observer"):
        timing(s, dict(a, receipts=[41]))
    with pytest.raises(ValueError, match="observer"):
        timing(s, dict(a, source="0" * 64))
    with pytest.raises(ValueError, match="observer"):
        timing(s, dict(a, camp_seen=s.second + 1))


def test_support_evaluates_both_routes_and_does_not_guess_a_missing_deadline():
    s, a = point(5)
    a["sites"]["support"] = [a["xy"][0] + 3200, a["xy"][1]]
    a["ally_eta"] = 10
    a["objective_eta"] = 12
    for a["landing"], a["tp"] in product((True, False, None), repeat=2):
        assert timing(s, a)["prediction"] == "yes"  # walking is just in time
        late = timing(s, a, wait=1)
        expected = (
            "yes"
            if a["tp"] and a["landing"]
            else ("no" if False in (a["tp"], a["landing"]) else "unknown")
        )
        assert late["prediction"] == expected
        assert late["paths"][0]["margin"] == -10
    a["landing"] = a["tp"] = True
    a["objective_eta"] = None
    assert timing(s, a)["prediction"] == "unknown"
    a["objective_eta"] = 0
    assert timing(s, a)["prediction"] == "no"
    a["objective_eta"] = a["ally_eta"] = 90
    assert timing(s, a)["budget"] == 200


def test_wave_and_camp_estimates_require_direct_visibility_and_an_in_window_wave():
    for index in (2, 4):
        s, a = point(index)
        assert timing(s, dict(a, wave_eta=None))["prediction"] == "unknown"
        assert timing(s, dict(a, wave_eta=31))["prediction"] == "no"
        assert timing(s, dict(a, wave_eta=30))["prediction"] == "yes"
        assert timing(s, dict(a, units=[]))["prediction"] == "unknown"
    neutral = next(u for u in a["units"] if u["kind"] == "neutral")
    x, y = a["sites"]["camp"]
    neutral["xy"] = [x + 180, y]
    assert timing(s, a)["prediction"] == "yes"
    neutral["xy"][1] += 1
    assert timing(s, a)["prediction"] == "unknown"


def test_other_target_even_of_same_type_cannot_supply_health_or_range():
    s, a = point(1)
    unit = next(u for u in a["units"] if u["entity"] == a["target"])
    unit["hp"] = 90
    assert timing(s, a)["prediction"] == "yes"
    unit["hp"] += 1
    assert timing(s, a)["prediction"] == "no"
    a["units"].remove(unit)
    for u in a["units"]:
        if u["kind"] == "lane":
            u["hp"] = 1
    assert timing(s, a)["prediction"] == "unknown"
    assert timing(s, dict(a, ready=False))["prediction"] == "no"


def test_open_enemy_wave_does_not_imply_a_free_escape_path():
    s, a = point(7)
    assert timing(s, dict(a, route=None))["prediction"] == "unknown"
    assert timing(s, dict(a, route=False))["prediction"] == "no"
    assert timing(s, dict(a, buyback=False, skill=False))["prediction"] == "yes"
    s, a = point(0)
    assert timing(s, dict(a, batch=None, target=None))["prediction"] == "unknown"


def test_an_unknown_precondition_cannot_rescue_a_route_known_to_be_late():
    s, a = boundary(7, 0)
    a["route"] = None
    assert timing(s, a)["prediction"] == "unknown"
    late = timing(s, a, wait=1)
    assert late["prediction"] == "no"
    assert late["paths"][0]["checks"]["route"] is None
    s, a = boundary(5, 1)
    a["tp"] = None
    a["tp_min"] = a["ally_eta"]
    assert timing(s, a)["prediction"] == "unknown"
    assert timing(s, a, wait=1)["prediction"] == "no"
    assert timing(s, dict(a, tp_min=None), wait=1)["prediction"] == "unknown"
