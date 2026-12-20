"""Same pause, one changed input. The later road can never be a feature."""

import json
from copy import deepcopy

import pytest

from dota_items.data import carry_routes as routes
from dota_items.data.carry_exit import pause
from dota_items.data.carry_exit_evidence import strikes
from dota_items.data.carry_journey_map import Track
from dota_items.data.carry_macro_evidence import Observations
from dota_items.data.carry_routes_choice import PRIORITIES, ROUTES, compare
from dota_items.data.carry_routes_context import Map, _arrival, _crosses, _eta, _gap, freeze
from dota_items.workflow import carry_routes_examples as x


@pytest.fixture(scope="module")
def cases():
    first, other = routes.review(*x.example())["teams"]
    assert other["role"] == "small_gap" and not other["cases"]
    assert first["role"] == "qualified"
    return {c["at"]: c for c in first["cases"]}


def _p(cases, t=x.SOON):
    return cases[t]["pauses"][0]


def test_pressure_and_farm_pairs(cases):
    assert tuple(cases) == x.STOPS
    expected = {
        x.SOON: ("tower", "wait_possible"),
        x.SLOW: ("creep", "collected_left"),
        x.GROVE: ("neutral", "wild_shift"),
        x.DEFEND: ("creep", "collected_left"),
        x.ALONE: ("creep", "collected_left"),
        x.RETURN: ("tower", "collected_left"),
        x.LOST: ("creep", "collected_left"),
        x.READY: ("tower", "with_wave"),
        x.LATER: ("creep", "collected_left"),
        x.CLOSE: ("neutral", "wild_shift"),
    }
    for t, (call, opening) in expected.items():
        p = _p(cases, t)
        assert (p["decision"]["call"], cases[t]["actual"]["opening"]) == (call, opening)
        assert set(p["decision"]["costs"]) == set(ROUTES)
        assert cases[t]["actual"]["zone"]["wave"] == t + p["view"]["options"]["tower"]["eta"]
    assert _p(cases, x.DEFEND)["decision"]["reason"] == "defend_wave"
    assert _p(cases, x.LOST)["decision"]["costs"]["tower"]["block"] == ["lost"]
    assert _p(cases, x.ALONE)["decision"]["costs"]["tower"]["block"] == ["alone"]
    assert _p(cases, x.READY)["decision"]["reason"] == "present"


def test_only_one_change_or_only_a_different_future(cases):
    def fixed(at):
        p = deepcopy(_p(cases, at)["view"])
        del p["at"], p["farm_since"]
        return p

    slow = fixed(x.SLOW)
    slow["options"]["tower"]["eta"] = 2
    assert fixed(x.SOON) == slow == fixed(x.RETURN)
    assert _p(cases)["decision"] == _p(cases, x.RETURN)["decision"]
    assert fixed(x.GROVE)["options"]["tower"]["eta"] == fixed(x.SLOW)["options"]["tower"]["eta"]
    assert fixed(x.GROVE)["options"]["neutral"] == fixed(x.DEFEND)["options"]["neutral"]
    actual = cases[x.RETURN]["actual"]
    assert actual["check"] == dict(at=x.RETURN + 6, kind="creep", then="creep", initial="tower")
    assert cases[x.RETURN]["pauses"][1]["decision"]["costs"]["tower"]["block"] == ["guarded"]


def test_separate_walk_wait_and_extra_travel(cases):
    p = _p(cases)
    opt = p["view"]["options"]
    costs = p["decision"]["costs"]
    assert opt["tower"]["walk"] == 1.9 and opt["tower"]["eta"] == 2
    assert opt["tower"]["edge"] == 1 and opt["tower"]["inside"] == 0.9
    assert costs["tower"] == dict(block=[], ready=2.9, wait=1, extra=3.2)
    assert costs["creep"] == dict(block=[], ready=3.1, wait=None, extra=3.9)
    assert costs["neutral"]["ready"] == 3.4 and costs["neutral"]["extra"] is None
    for t in cases:
        for row in cases[t]["pauses"]:
            d = row["decision"]
            assert {k: d[k] for k in ("call", "reason", "late")} == d["variants"]["4"]["balanced"]
            for row in d["variants"].values():
                assert set(row) == set(PRIORITIES)


def test_budget_only_changes_the_cost_of_waiting(cases):
    def calls(t, priority):
        variants = _p(cases, t)["decision"]["variants"]
        return [variants[str(n)][priority]["call"] for n in (0, 2, 4, 6)]

    assert calls(x.SOON, "balanced") == ["creep", "tower", "tower", "tower"]
    assert calls(x.SOON, "farm") == ["creep"] * 4
    assert calls(x.SLOW, "map") == ["creep"] * 3 + ["tower"]
    assert calls(x.READY, "map") == ["tower"] * 4
    assert calls(x.DEFEND, "map") == ["creep"] * 4
    assert calls(x.LATER, "balanced") == ["creep"] * 4
    assert calls(x.LATER, "map") == ["creep", "creep", "tower", "tower"]


def test_three_viable_alternatives_and_three_different_recommendations(cases):
    selected = [_p(cases, t)["decision"] for t in (x.SOON, x.LATER, x.CLOSE)]
    assert [d["call"] for d in selected] == list(ROUTES)
    assert all(d["available"] == list(ROUTES) for d in selected)
    assert all(d["variants"]["4"]["map"]["call"] == "tower" for d in selected)
    for case in cases.values():
        for p in case["pauses"]:
            d = p["decision"]
            for n, policies in d["variants"].items():
                for result in policies.values():
                    if result["call"] in ROUTES:
                        assert result["call"] in d["allowed"][n]
                    else:
                        assert not d["allowed"][n]


def test_one_second_sensitivity_changes_only_the_selected_clock(cases):
    p = _p(cases, x.SOON)
    assert p["decision"]["late"] == dict(subject="wave", call="creep")
    assert p["decision"]["variants"]["4"]["map"]["late"] == dict(subject="wave", call="tower")
    assert _p(cases, x.CLOSE)["decision"]["late"] == dict(subject="walk", call="neutral")
    assert _p(cases, x.LATER)["decision"]["late"] == dict(subject="walk", call="neutral")
    assert p["decision"]["costs"]["tower"]["ready"] == 2.9
    assert p["view"]["options"]["tower"]["eta"] == 2


def test_no_wait_advice_inside_an_empty_tower_zone():
    _, f, e = x.example()
    t = x.SOON
    f[t]["heroes"]["fake-0"]["x"] = 16384 + 400
    v = _snapshot(f, e, t)
    assert v["exposed"] and v["options"]["tower"]["eta"] == 2
    assert compare(v)["reason"] == "uncovered" and not compare(v)["available"]
    assert compare(v)["call"] == "retreat"


def test_recheck_ties_the_forecast_to_the_creep_not_just_the_tower():
    h, f, e = x.example()
    f[x.SOON + 2]["units"][0]["entity_serial"] += 1
    f[x.SOON + 2]["units"].append(dict(x._unit(705, 100, 2), y=16384))
    c = routes.review(h, f, e)["teams"][0]["cases"][0]
    assert c["actual"]["zone"]["wave"] == x.SOON + 2
    first = c["actual"]["forecasts"][0]
    assert first == dict(
        at=x.SOON, eta=2, entry=x.SOON + 2, early=None, matched=None, reason="unit"
    )
    assert c["pauses"][0]["decision"]["reason"] == "wait"


def test_stepping_inside_before_the_wave_is_visible_only_after_reveal(cases):
    from dota_items.workflow.carry_routes_notes import story

    h, f, e = x.example()
    t = x.SOON
    f[t + 1]["heroes"]["fake-0"]["x"] = 16384 + 360
    c = routes.review(h, f, e)["teams"][0]["cases"][0]
    assert c["pauses"][0] == cases[t]["pauses"][0]
    assert c["pauses"][1]["decision"]["reason"] == "uncovered"
    forecast = c["actual"]["forecasts"][0]
    assert forecast["early"] == t + 1 < forecast["entry"] == forecast["matched"]
    assert "11:16 本人已在这座塔近区" in story(c)["forecasts"][0][1]
    assert c["actual"]["opening"] == "hit_tower"
    assert cases[t]["actual"]["forecasts"][0]["early"] is None
    f[t + 1]["objectives"] = []
    cut = routes.review(h, f, e)["teams"][0]["cases"][0]["actual"]["forecasts"][0]
    assert cut["reason"] == "tower" and cut["early"] is cut["entry"] is None


def test_each_gold_packet_reappears_in_exactly_one_leg(cases):
    for c in cases.values():
        a = c["actual"]
        assert sum(leg["gold"] for leg in a["legs"]) == sum(a["money"]["total"].values())
        assert [t for leg in a["legs"] for t in leg["hits"]] == [s["at"] for s in a["steps"]]
    leg, wild = cases[x.SLOW]["actual"]["legs"]
    assert leg["gold"] == 71 and wild["gold"] == 63 and leg["last"] < leg["left"] <= wild["first"]
    assert cases[x.CLOSE]["actual"]["stop"] == "truncated"


@pytest.mark.parametrize(
    ("updates", "call"),
    [
        (dict(danger="low"), "retreat"),
        (dict(danger="fire"), "retreat"),
        (dict(danger="missing"), "hold"),
        (dict(controlled=True), "hold"),
        (dict(foes=1), "hold"),
        (dict(exposed=True), "retreat"),
        (dict(fog=4), "hold"),
        (dict(defend=1), "defend"),
    ],
)
def test_safety_and_local_defense_take_precedence(cases, updates, call):
    v = dict(_p(cases)["view"], **updates)
    d = compare(v)
    assert {pair["call"] for b in d["variants"].values() for pair in b.values()} == {call}
    assert d["costs"] == _p(cases)["decision"]["costs"]


def _snapshot(f, events, t):
    tr = Track(Observations(f, events), f, events, "fake-0")
    sig = next(s for s in tr.alerts if s[0] == t - 6)
    snap = pause(tr, f, strikes(tr, events), sig, t)
    geometry = Map(tr, {s: p for s, p in f.items() if s <= t})
    return freeze(snap, geometry)


def test_only_pre_update_visibility_and_past_events():
    _, frames, events = x.example()
    t = x.SOON
    before = _snapshot(frames, events, t)
    for s in range(t - 2, t + 1):
        frames[s]["heroes"]["fake-6"]["x"] = 16384 + 300
        frames[s]["units"].append(dict(x._unit(600, 750, 2), visibility={"radiant": "hidden"}))
        frames[s]["objectives"].append(
            dict(x._tower(900, 200, 600), visibility={"radiant": "hidden"})
        )
    for s in range(t + 1, t + 31):
        frames[s].update(units=[], objectives=[])
        frames[s]["heroes"]["fake-0"]["health"] = 1
    changed = [r for r in events if r["t"] < t] + [x._event(t, x.TOWER, 0), x._event(t, 0, 5)]
    assert _snapshot(frames, changed, t) == before
    # Making the same defender visible now does change the call.
    frames[t]["heroes"]["fake-6"]["visibility"]["radiant"] = "visible"
    assert compare(_snapshot(frames, changed, t))["call"] == "hold"


def test_one_generation_progress_and_direction_required():
    _, frames, _ = x.example()
    t = x.SOON
    target = (x.TOWER_X, 0)
    assert _eta(frames, 2, t, target) == 2
    for r in frames[t - 1]["units"]:
        if r["team"] == 2:
            r["entity_serial"] += 1
    assert _eta(frames, 2, t, target) is None
    for r in frames[t - 1]["units"]:
        if r["team"] == 2:
            r["entity_serial"] -= 1
            r["visibility"]["radiant"] = "hidden"
    assert _eta(frames, 2, t, target) is None
    assert _arrival([(-1800, 0), (-1700, 0), (-1600, 0)], (0, 0)) == 4
    assert _arrival([(-1800, 1300), (-1700, 1300), (-1600, 1300)], (0, 0)) is None
    assert _arrival([(-2800, 0), (-1700, 0), (-1600, 0)], (0, 0)) is None
    assert _arrival([(-1700, 0), (-1800, 0), (-1600, 0)], (0, 0)) is None
    assert _arrival([None, (-1800, 0), (-1600, 0)], (0, 0)) is None


def test_return_through_first_tower_and_alternate_ally_do_not_cancel_each_other():
    assert _crosses((0, 0), (-400, 0), (1200, 0))
    assert not _crosses((0, 0), (-400, 0), (-1200, 0))
    _, f, e = x.example()
    t = x.READY
    # The tower is on the direct path home. A second direction is visible.
    f[t]["heroes"]["fake-0"]["x"] = 16384 + 1540
    f[t]["heroes"]["fake-1"].update(x=16384 + 1550, y=16384 + 1100)
    f[t]["fountains"][0]["y"] = 16384 + 4000
    v = _snapshot(f, e, t)
    offer = v["options"]["tower"]
    assert offer["return_tower"] and offer["exit_allies"] == 1
    assert compare(v)["reason"] == "check_return"
    f[t]["heroes"]["fake-1"]["y"] = 16384 - 1100
    assert _snapshot(f, e, t)["options"]["tower"]["exit_allies"] == 0


def test_return_corridor_and_support_not_endpoint_only():
    _, frames, events = x.example()
    t = x.SOON
    assert _gap((3, 2), (1, 0), (5, 0)) == 2 and _gap((3, 0), (1, 0), (1, 0)) == 2
    frames[t]["heroes"]["fake-6"].update(x=16384 - 2100, y=16384, visibility={"radiant": "visible"})
    v = _snapshot(frames, events, t)
    assert v["foes"] == v["options"]["tower"]["threats"] == 0
    assert v["options"]["tower"]["return_foes"] == 1
    assert compare(v)["costs"]["tower"]["block"] == ["return"]
    assert compare(v)["call"] == "hold"


def test_distant_pressure_and_unknown_motion_do_not_invent_a_clock():
    _, f, e = x.example()
    t = x.SOON
    for s in range(t - 4, t + 1):
        f[s]["objectives"].append(x._tower(160, -4500, 1500 - 100 * (s - t)))
    v = _snapshot(f, e, t)
    assert v["distant"] == 1 and v["defend"] == 0
    assert compare(v)["reason"] == "other_tower"
    f[t]["heroes"]["fake-0"]["movement"]["speed"] = None
    v = _snapshot(f, e, t)
    assert v["options"]["tower"]["eta"] == 2
    assert compare(v)["costs"]["tower"]["block"] == ["no_speed"]
    assert all(c["ready"] is None for c in compare(v)["costs"].values())


def test_no_private_join_keys_or_coordinates(cases):
    raw = json.dumps(cases, allow_nan=False)
    for k in (
        '"x":',
        '"y":',
        "fake-",
        "npc_",
        "resource_index",
        "tick",
        "entity_",
        "player_slot",
        "account_id",
        "handle",
        '"cell"',
    ):
        assert k not in raw
