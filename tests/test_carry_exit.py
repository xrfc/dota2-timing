"""Independent classroom cases and changes to evidence available at a pause."""

import json
from copy import deepcopy

import pytest

from dota_items.data.carry_exit import from_response, pause, review, stress
from dota_items.data.carry_exit_actions import choose, observe
from dota_items.data.carry_exit_evidence import strikes, visible_losses
from dota_items.data.carry_exit_window import bouts, entry, limit
from dota_items.data.carry_journey_map import Track
from dota_items.data.carry_macro_evidence import Observations
from dota_items.data.carry_response import review as response
from dota_items.sources.carry_response_replay import STOP
from dota_items.workflow.carry_exit_examples import (
    CHASE,
    CUT,
    DIVE,
    FAR,
    FARM,
    GUARD,
    PUSH,
    SCREEN,
    SITE,
    STOPS,
    TOWER,
    _event,
    _tower,
    _unit,
    example,
)

ACTOR = "fake-0"
FRIEND = "fake-1"
ENEMY = "fake-5"


@pytest.fixture(scope="module")
def book():
    return review(*example())


@pytest.fixture(scope="module")
def cases(book):
    return {c["entry"]["signal"]: c for c in book["teams"][0]["cases"]}


def _track(f, e):
    return Track(Observations(f, e), f, e, ACTOR)


def _trial(f, e, signal, at):
    tr = _track(f, e)
    sig = next(k for k in tr.alerts if k[0] == signal)
    hits = strikes(tr, e)
    p = pause(tr, f, hits, sig, at)
    return p, observe(tr, f, sig, signal, p, hits, visible_losses(tr, e, sig))


def test_complete_signal_universe_and_no_identifying_fields(book, cases):
    team, other = book["teams"]
    assert list(cases) == list(STOPS)
    assert team["summary"]["entries"] == dict(joined=2, present=5, site_only=1, outside=1)
    assert other["role"]["status"] == "small_gap" and other["ledger"] is None and not other["cases"]
    assert cases[SITE]["entry"]["fixed"] == SITE + 3 and cases[SITE]["study"] is None
    assert cases[FAR]["study"] is None and cases[FAR]["entry"]["at"] is None
    raw = json.dumps(book, allow_nan=False)
    for token in (
        "npc_",
        "fake-",
        "player_slot",
        "entity_",
        "resource_index",
        "tick",
        "handle",
        "account_id",
        '"x":',
        '"y":',
    ):
        assert token not in raw


def test_alert_coverage_must_agree_with_support_review():
    h, f, e = example()
    old = response(h, f, e)
    tr = _track(f, e)
    fake = old["teams"][0]["cases"][0]
    fake["actual"]["motion"]["moving"] += 1
    with pytest.raises(ValueError, match="Arrival"):
        entry(tr, tr.alerts[0], fake)
    fake["alert"]["at"] += 1
    with pytest.raises(ValueError, match="Mismatched"):
        entry(tr, tr.alerts[0], fake)
    old["teams"][0]["cases"].pop()
    with pytest.raises(ValueError, match="Inconsistent"):
        from_response(h, f, e, old)


def test_controlled_pair_changing_only_the_future(cases):
    ch = cases[CHASE]["study"]
    dive = cases[DIVE]["study"]
    assert ch["pauses"][0]["choice"] == dive["pauses"][0]["choice"]
    assert dive["pauses"][0]["choice"]["call"] == "chase"
    assert dive["pauses"][1]["choice"]["risk"] == "low"
    assert dive["warnings"][0]["confirmed"] == DIVE + 5
    assert dive["bouts"][0]["assessment"] == "press_on"
    assert dive["bouts"][0]["quiet"] is None and dive["stop"] == "death"
    assert dive["trail"]["life"] == "death" and not dive["trail"]["ids"]
    assert ch["bouts"][0]["quiet"] == ch["bouts"][0]["resumed"] == CHASE + 14
    assert len(ch["gaps"]["3"]) == len(ch["bouts"]) == 2
    assert len(ch["gaps"]["8"]) == 1 and ch["gaps"]["8"][0]["quiet"] == CHASE + 23
    assert ch["trail"]["groups"][0]["resumed"]


def test_attack_in_screen_requires_the_right_opponent_and_movement(cases):
    cover = cases[SCREEN]["study"]
    assert cover["pauses"][0]["choice"]["call"] == "cover"
    assert not cover["actions"][1]["clues"]
    (clue,) = cover["actions"][2]["clues"]
    assert clue["kind"] == "cover" and clue["original"] and clue["out"]
    assert clue["threat"] == SCREEN - 1 and clue["home_gain"] == 400
    _, f, e = example()
    for t in (SCREEN, SCREEN + 1, SCREEN + 2):
        f[t]["heroes"][FRIEND]["x"] = 16384 - 600
    assert not _trial(f, e, SCREEN, SCREEN + 2)[1]["clues"]
    _, f, e = example()
    edited = [ev if ev["t"] not in (SCREEN + 1, SCREEN + 2) else _event(ev["t"], 0, 6) for ev in e]
    assert not _trial(f, edited, SCREEN, SCREEN + 2)[1]["clues"]
    f[SCREEN + 2]["heroes"][ACTOR]["x"] = 16384 + 400
    assert not _trial(f, e, SCREEN, SCREEN + 2)[1]["clues"]


def test_visibility_jump_generation_or_opponent_switch_break_chase(cases):
    assert cases[CHASE]["study"]["actions"][2]["clues"][0]["kind"] == "chase"
    _, f, e = example()
    t = CHASE + 5
    at = f[t - 1]["heroes"][ENEMY]
    for update in (
        dict(entity_serial=20),
        dict(x=12345),
        dict(visibility={"radiant": "hidden", "dire": "visible"}),
    ):
        f[t - 1]["heroes"][ENEMY] = dict(at, **update)
        assert not _trial(f, e, CHASE, t)[1]["clues"]
    f[t - 1]["heroes"][ENEMY] = at
    other = [ev if ev["t"] != t else _event(t, 0, 6) for ev in e]
    assert not _trial(f, other, CHASE, t)[1]["clues"]


def test_ally_departure_is_not_bridged_or_assumed_dead():
    _, f, e = example()
    f[SCREEN + 1]["heroes"][FRIEND]["visibility"]["radiant"] = "hidden"
    p, o = _trial(f, e, SCREEN, SCREEN + 2)
    assert p["ally"] is None and not o["clues"] and "ally_down" not in o["hits"]
    assert p["choice"]["options"]["cover"] == "apart"


def test_future_role_counters_hits_and_current_second_are_not_in_pause(cases):
    _, f, e = example()
    t = CHASE + 3
    for u in range(t + 1, t + 55):
        f[u]["heroes"][ACTOR].update(health=0, life_state=2)
        f[u]["heroes"][ENEMY].update(health=1, x=17000)
    f[900]["heroes"][ACTOR]["counters"]["last_hits"] = 1
    e = [v for v in e if v["t"] < t] + [_event(t, 6, 1), _event(t, TOWER, 0), _event(t, 0, 6)]
    fixed, proof = _trial(f, e, CHASE, t)
    assert fixed == cases[CHASE]["study"]["pauses"][0]
    assert proof["hits"]["tower_in"] and not fixed["recent"]["tower_in"]
    assert "amounts" not in fixed and "gold" not in json.dumps(fixed)


def test_fog_cannot_supply_a_defender_wave_or_new_target(cases):
    _, f, e = example()
    t = PUSH + 8
    for u in range(t - 5, t + 1):
        f[u]["heroes"]["fake-7"].update(x=16600, y=16384, health=1)
        hidden = _tower(197, 10, 1 if u == t else 2000)
        hidden["visibility"]["radiant"] = "hidden"
        f[u]["objectives"].append(hidden)
        u0 = _unit(160, 0, 4)
        u0["visibility"]["radiant"] = "unknown"
        f[u]["units"].append(u0)
    view, _ = _trial(f, e, PUSH, t)
    assert view == cases[PUSH]["study"]["pauses"][8]
    assert view["choice"]["call"] == "push"
    f[t]["heroes"]["fake-7"]["visibility"]["radiant"] = "visible"
    assert _trial(f, e, PUSH, t)[0]["choice"]["options"]["push"] == "contested"
    for u in f[t]["units"]:
        u["visibility"]["radiant"] = "hidden"
    assert _trial(f, e, PUSH, t)[0]["choice"]["options"]["push"] == "no_wave"


def test_control_and_fire_override_an_open_target(cases):
    v = deepcopy(cases[CHASE]["study"]["pauses"][0])
    for flag in (None, ["rooted"], ["hexed"], ["stunned"]):
        v["actor"]["control"] = flag
        assert choose(v)["call"] == "hold"
    v["actor"]["control"] = []
    v["recent"]["tower_in"] = 1
    assert choose(v)["call"] == "withdraw" and choose(v)["risk"] == "fire"
    v["actor"]["hp"] = None
    assert choose(v)["call"] == "unknown"
    assert cases[FARM]["study"]["pauses"][8]["choice"]["call"] == "farm"


def test_nearby_fight_and_incomplete_horizon(cases):
    s = cases[GUARD]["study"]
    assert s["pauses"][0]["choice"]["call"] == "defend"
    assert s["bouts"][0]["assessment"] == "nearby"
    assert s["bouts"][0]["last_direct"] is None
    assert not any(x["hits"].get("tower") for x in s["actions"])
    assert cases[CUT]["study"]["stop"] == "truncated"
    assert cases[CUT]["study"]["bouts"][0]["quiet"] is None
    _, f, e = example()
    f[FARM + 2]["heroes"][ACTOR]["entity_serial"] = 12
    assert limit(_track(f, e), FARM) == (FARM + 2, "identity")
    f[FARM + 1]["heroes"][ACTOR]["visibility"]["radiant"] = "hidden"
    assert limit(_track(f, e), FARM) == (FARM + 1, "gap")
    assert limit(_track(f, e), STOP - 1) == (STOP - 1, "truncated")


def test_tightening_motion_and_risk_conditions_is_a_separate_check(cases):
    s = cases[SCREEN]["study"]
    assert s["stress"]["motion"]["cover"] == dict(
        base=[SCREEN + 2, SCREEN + 3], strict=[SCREEN + 2]
    )
    for case in cases.values():
        if not (clip := case["study"]):
            continue
        assert clip["stress"]["alerts"][1]["spans"] == [
            [w["confirmed"], w["last"]] for w in clip["warnings"] if w["confirmed"] is not None
        ]
        for variant in clip["stress"]["motion"].values():
            assert set(variant["strict"]) <= set(variant["base"])
    views = deepcopy(s["pauses"][:2])
    for view in views:
        view["actor"]["hp"] = 32
    strict, normal, early = stress(views, [])["alerts"]
    assert not strict["spans"]
    assert normal["spans"] == early["spans"] == [[SCREEN + 1, SCREEN + 1]]
    assert all(p["choice"]["call"] == "cover" for p in views)


def test_every_second_and_every_gap_exactly_once(cases):
    for case in cases.values():
        if not (s := case["study"]):
            continue
        expected = list(range(case["entry"]["at"], s["end"]))
        assert [x["at"] for x in s["pauses"]] == [x["at"] for x in s["actions"]] == expected
        assert [t for r in s["runs"] for t in range(r["start"], r["last"] + 1)] == expected
        for groups in s["gaps"].values():
            assert sum(g["seconds"] for g in groups) == sum(
                "local" in r["hits"] for r in s["actions"]
            )
    assert not bouts([], 12, "complete", 5)
    assert bouts([1, 6], 12, "complete", 5)[0]["quiet"] == 12
    assert bouts([1, 6], 12, "death", 5)[0]["quiet"] is None
    assert bouts([1, 6], 12, "gap", 5)[0]["quiet"] is None
    for rows in ([3, 3], [5, 1], [12]):
        with pytest.raises(ValueError):
            bouts(rows, 12, "complete", 5)
