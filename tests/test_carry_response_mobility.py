"""Travel scenarios assume no hidden item, instant cooldown reset or unobserved tower."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from dota_items.data.carry_journey_map import Track
from dota_items.data.carry_macro_evidence import Observations
from dota_items.data.carry_response import freeze
from dota_items.data.carry_response_mobility import _gate, _speed, _travel
from dota_items.sources.carry_response_replay import NULL_HANDLE, _equipment
from dota_items.workflow.carry_response_examples import URGENT, _event, _gear, example


def _scroll(**kw):
    return _gear(URGENT, 0)["moves"][0] | kw


@pytest.mark.parametrize(
    ("patch", "flags", "mana", "reason", "state"),
    [
        ({"activated": False}, [], 80, "activated", "blocked"),
        ({"phase": True}, [], 80, "phase", "blocked"),
        ({"hidden": True}, [], 80, "hidden", "blocked"),
        ({"slot": 6}, [], 80, "special_slot", "uncertain"),
        ({"charges": 0}, [], 80, "empty", "blocked"),
        ({"charges": None}, [], 80, "count_unknown", "uncertain"),
        ({"cooldown": None}, [], 80, "cooldown_unknown", "uncertain"),
        ({"cooldown": 3}, [], 80, "cooldown_positive", "uncertain"),
        ({}, [], 74, "mana", "blocked"),
        ({}, None, 80, "control_unknown", "uncertain"),
        ({}, ["muted"], 80, "muted", "uncertain"),
        ({}, ["rooted"], 80, "rooted", "uncertain"),
        ({}, [], None, "mana_unknown", "uncertain"),
    ],
)
def test_gate_requires_positive_evidence(patch, flags, mana, reason, state):
    gate = _gate(_scroll(**patch), [], flags, mana, False)
    assert gate["state"] == state and reason in gate["reasons"]


def test_cooldown_clock_requires_previous_instance_and_slope():
    opt = _scroll(cooldown=3.25)

    def status(p):
        return _gate(opt, [p], [], 75, False)["state"]

    assert status(_scroll(cooldown=4.25)) == "blocked"
    assert status(_scroll(cooldown=4.25, entity=(230, 3))) == "uncertain"
    assert status(_scroll(cooldown=4.25, handle=4100)) == "uncertain"
    assert status(_scroll(cooldown=4.25, slot=0)) == "uncertain"
    assert status(_scroll(cooldown=3.25)) == "uncertain"
    assert _gate(_scroll(), [], ["silenced"], 75, False)["state"] == "candidate"


def test_target_blink_push_and_passive_upgrade_are_not_extra_teleports():
    def gate(family, **kw):
        hit = kw.pop("hit", False)
        opt = _scroll(family=family, slot=1, **kw)
        return _gate(opt, [], [], 90, hit)

    assert gate("travel")["state"] == "modifier"
    assert gate("push")["reasons"] == ["special_target"]
    assert gate("dagger", hit=True, range=900)["reasons"] == ["recent_hit"]
    assert gate("blink", item=False, range=None)["reasons"] == ["distance_unknown"]
    assert gate("target", item=False, level=0)["state"] == "blocked"
    assert gate("target", item=False, range=1200)["state"] == "uncertain"
    assert gate("global", item=False)["state"] == "uncertain"
    blink = gate("blink", item=False, range=1200)
    moves = dict(
        speed=dict(field=300, reference=300), state=[], options=[blink], recent_scroll=None
    )
    trip = _travel((4200, 0), (0, 0), [], moves)
    assert trip["blink_floor"] == 6 and trip["eta"] == 10 and trip["via"] == "walk"


def test_speed_uses_only_valid_past_motion_and_stops_at_break():
    track = SimpleNamespace(continuous=lambda u, v: u >= 604, point=lambda t: (t * 270, 0))
    assert _speed(track, 603, 330)["reference"] == 330
    assert _speed(track, 606, None)["reference"] is None
    assert _speed(track, 607, 330)["reference"] == 270
    assert _speed(track, 650, 999) == dict(samples=8, recent=270.0, field=None, reference=270.0)


def test_ranking_uses_slow_channel_and_refuses_unverified_anchors():
    options = [_gate(_scroll(), [], [], 75, False)]
    moves = dict(
        speed=dict(field=300, reference=300),
        options=options,
        state=[],
        recent_scroll=None,
        scroll_unknown=False,
    )

    def route(**kw):
        return _travel((2400, 0), (0, 0), [(2400, 0)], moves | kw)

    assert route()["via"] == "walk" and route()["eta"] == 4
    assert route(scroll_unknown=True)["scroll"]["eligible"] is False
    assert route(recent_scroll=24)["eta"] is None
    assert route(speed=dict(field=None, reference=None))["eta"] == 5
    assert route(options=options * 2)["via"] == "walk"
    assert _travel((2400, 0), (0, 0), [], moves)["scroll"] is None
    assert _travel((1200.01, 0), (0, 0), [], moves)["eta"] == 0.1
    assert _travel((1200, 0), (0, 0), [], moves)["via"] == "here"


def test_prior_cast_or_control_cannot_turn_into_a_ready_plan():
    _, f, e = example()

    def pause(events):
        track = Track(Observations(f, events), f, events, "fake-0")
        return freeze(track, f, track.alerts[1], URGENT)

    e2 = sorted(
        e + [dict(_event(URGENT - 2, 0, 0, "ITEM"), inflictor_name="item_tpscroll")],
        key=lambda ev: ev["tick"],
    )
    v = pause(e2)
    assert v["choice"]["direction"] == "in_transit" and v["travel"]["trip"]["via"] is None
    f[URGENT]["heroes"]["fake-0"]["movement"]["state"] = 1 << 5
    assert pause(e)["choice"]["direction"] == "unknown"


def test_resolved_slots_are_projected_to_families_only():
    class Entity(dict):
        def get_index(self):
            return 14

        def get_serial(self):
            return 7

    registered = Entity(
        {"m_pEntity.m_nameStringTableIndex": 0, "m_fCooldown": 0, "m_iManaCost": 75}
    )
    spell = deepcopy(registered)
    spell["m_pEntity.m_nameStringTableIndex"] = 1
    em = SimpleNamespace(find_by_handle={1: registered, 2: spell}.get)
    names = SimpleNamespace(items={0: ("item_tpscroll",), 1: "antimage_blink"})
    hero = {
        "m_hItems.0015": 1,
        "m_hAbilities.0001": NULL_HANDLE,
        "m_vecAbilities.0001": 2,
        "m_hItems.0000": NULL_HANDLE,
        "m_hItems.0001": 5,
    }
    data = _equipment(em, names, hero)
    assert [o["family"] for o in data["moves"]] == ["scroll", "blink"]
    assert data["moves"][0]["cost"] == 75
    assert 0 not in data["unknown_slots"] and 1 in data["unknown_slots"]
    assert 15 not in data["unknown_slots"]
