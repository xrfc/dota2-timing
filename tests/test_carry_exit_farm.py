"""Do not infer a kill, a tower bounty or sustained farming from an income spike."""

from copy import deepcopy

import pytest

from dota_items.data.carry_exit import review
from dota_items.data.carry_exit_evidence import strikes
from dota_items.data.carry_exit_farm import _later, accounts, after, route
from dota_items.data.carry_journey_map import Track
from dota_items.data.carry_macro_evidence import Observations
from dota_items.sources.carry_response_replay import STOP
from dota_items.workflow.carry_exit_examples import (
    CAMP,
    CHASE,
    DIVE,
    FARM,
    PUSH,
    SCREEN,
    TOWER,
    _event,
    _pay,
    example,
)

ACTOR = "fake-0"


@pytest.fixture(scope="module")
def cases():
    side = review(*example())["teams"][0]
    return {c["entry"]["signal"]: c["study"] for c in side["cases"]}


def _track(f, e):
    return Track(Observations(f, e), f, e, ACTOR)


def test_same_life_clocks_tower_conversion_and_return_to_camp(cases):
    s = cases[PUSH]
    g = s["bouts"][0]
    assert g["last"] == PUSH + 1 and g["quiet"] == PUSH + 7
    trail = s["trail"]
    assert trail["arrival"]["first"] != trail["arrival"]["struck"]
    assert g["post"]["first"] == trail["arrival"]["first"]
    assert g["post"]["struck"] != g["released"]["struck"]
    one, two = trail["groups"]
    assert one["state"] == "mixed" and one["gold"] == 41 and "tower" in one["conflicts"]
    assert two["state"] == "repeated" and two["gold"] == 42 and two["confirmed"] == PUSH + 35
    assert sum(r["marks"].get("tower", 0) for r in trail["legs"]) == 4
    assert trail["amounts"] == {"creep": 41, "neutral": 42}
    for stop in (SCREEN, FARM):
        s = cases[stop]["trail"]
        assert s["source"]["kind"] == "neutral" and s["groups"][0]["same_area"]
        assert s["groups"][0]["gold"] == 50 and s["groups"][0]["from_source"] == 0


def test_offers_contacts_and_hits_are_independent(cases):
    assert cases[FARM]["switches"]["neutral"] == dict(
        offer=FARM + 6, contact=FARM + 10, hit=FARM + 13
    )
    assert cases[PUSH]["switches"]["tower"] == dict(offer=PUSH + 8, contact=None, hit=PUSH + 8)
    assert cases[PUSH]["switches"]["creep"] == dict(offer=None, contact=PUSH + 2, hit=PUSH + 6)
    assert not any(cases[DIVE]["switches"]["neutral"].values())


def test_first_positive_is_the_whole_first_tick_without_assuming_order():
    _, f, e = example()
    t = SCREEN + 7
    same = [_pay(t, 7, 6), _pay(t, 5, 8), dict(_pay(t, 9, 4), tick=t * 30 + 12)]
    unrelated = [
        _pay(t, 0, 10),
        _pay(t, -4, 1),
        dict(_pay(t, 9, 7), target_is_illusion=True),
        dict(_pay(t, 7, 7), target_team=3),
        dict(_pay(t, 5, 7), target_is_hero=False),
    ]
    events = sorted(e + same + unrelated, key=lambda r: r["tick"])
    book = accounts(_track(f, events), events)["payments"]
    ids = after(book, t)["first"]
    assert [book[k]["gold"] for k in ids] == [7, 5]
    assert [p["batch"] for p in book if p["paid"] == t] == [1, 1, 2]
    assert all(book[k]["status"] == "packet" for k in ids)
    assert after(book, t)["resource"] == after(book, t)["struck"]
    assert not after(book, STOP)["first"] and after(book, None) is None


def test_payment_without_a_matching_hit_is_not_repeated_farming():
    _, f, e = example()
    e = [r for r in e if not (r["target_name"] == CAMP and SCREEN <= r["t"] <= SCREEN + 23)]
    tr = _track(f, e)
    a = accounts(tr, e)
    rows = after(a["payments"], SCREEN)
    assert rows["contact"] and rows["contact"] != rows["struck"]
    trail = route(
        tr, a, strikes(tr, e), {"signal": SCREEN, "at": SCREEN}, SCREEN + 60, "complete", []
    )
    assert trail["groups"][0]["state"] == "isolated" and not trail["groups"][0]["hits"]


def test_late_payment_does_not_establish_a_new_contact():
    _, f, e = example()
    tr = _track(f, e)
    b = accounts(tr, e)
    payment = deepcopy(next(p for p in b["payments"] if p["paid"] == FARM + 13))
    payment["contact"] = FARM + 11
    payment["damage"] = FARM + 10
    b["payments"] = [payment]
    g = [dict(last=FARM + 11, quiet=FARM + 17)]
    result = route(tr, b, strikes(tr, e), dict(at=FARM, signal=FARM), FARM + 60, "complete", g)
    assert result["groups"][0]["state"] == "carryover"
    assert g[0]["post"]["first"] and not g[0]["post"]["contact"] and not g[0]["post"]["struck"]
    assert not g[0]["released"]["first"]


def test_unbalanced_counters_keep_packet_but_not_local_credit():
    _, f, e = example()
    f[FARM + 14]["heroes"][ACTOR]["counters"]["creep"] = None
    tr = _track(f, e)
    book = accounts(tr, e)
    p = next(r for r in book["payments"] if r["paid"] == FARM + 13)
    assert p["status"] == "missing_counter" and p["contact"] is None and p["damage"] is None
    trail = route(tr, book, strikes(tr, e), dict(at=FARM, signal=FARM), FARM + 60, "complete", [])
    assert trail["status"] == "missing_counter" and trail["amounts"] is None
    assert trail["arrival"]["first"] and not trail["arrival"]["contact"] and not trail["groups"]


def test_tower_evidence_requires_qualified_direct_damage_and_incoming_is_separate():
    _, f, e = example()
    t = FARM + 6
    good = _event(t, 0, TOWER)
    bad = [
        dict(good, attacker_is_illusion=True),
        dict(good, visible_radiant=False),
        dict(good, target_is_hero_present=False),
        dict(good, value=0),
        dict(good, target_team=2),
        dict(good, target_name=TOWER + "_proxy"),
        _event(t, 1, TOWER),
    ]
    assert strikes(_track(f, e), [*bad, good, _event(t, TOWER, 0)])[t] == {
        "tower": 1,
        "tower_in": 1,
    }


def test_late_lookup_cannot_cross_a_jump_death_or_new_engagement():
    _, f, e = example()
    tr = _track(f, e)
    book = accounts(tr, e)
    assert _later(tr, book, SCREEN + 10, "complete")["at"] == SCREEN + 15
    assert _later(tr, book, SCREEN + 10, "death")["reason"] == "death"
    assert _later(tr, book, CHASE + 14, "complete")["reason"] == "combat"
    assert _later(tr, book, DIVE + 11, "complete")["reason"] == "life"
    f[SCREEN + 13]["heroes"][ACTOR]["x"] += 900
    assert _later(_track(f, e), book, SCREEN + 10, "complete")["reason"] == "jump"


def test_paid_and_silent_seconds_are_exhaustive(cases):
    for s in filter(None, cases.values()):
        t = s["trail"]
        assert [u for leg in t["legs"] for u in range(leg["start"], leg["last"] + 1)] == list(
            range(t["boundary"], s["end"])
        )
        ids = [p for g in t["groups"] for p in g["ids"]]
        assert len(ids) == len(set(ids)) and set(ids) <= set(t["ids"])
        assert t["status"] == "balanced"
