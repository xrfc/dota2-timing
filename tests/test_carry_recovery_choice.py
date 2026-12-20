"""One-condition changes at a frozen post-combat pause. No replay dependencies."""

from copy import deepcopy

import pytest
from carry_recovery_lab import actor, case, decide, pause, sample, unit, x

from dota_items.data.carry_recovery_choice import compare
from dota_items.data.carry_recovery_options import freeze


def test_escort_outside_the_original_fight_keeps_the_recent_hit():
    first = pause(x.ESCORT)
    v = first["view"]
    assert v["since"] == 5 and v["enemy"] == 0 and v["ally"]["pressure"][0]["distance"] == 1600
    assert v["ally"]["pressure"][0]["age"] == 1
    assert first["choice"]["call"] == "cover"
    assert first["choice"]["available"] == ["creep"]
    assert {r["call"] for r in first["choice"]["trials"]} == {"cover"}
    v = deepcopy(v)
    v["ally"]["pressure"] = []
    assert compare(v)["call"] == "creep"
    v["ally"]["lost"] = 1
    assert compare(v)["reason"] == "missing_ally"


def test_walk_to_a_real_camp_takes_time_and_does_not_suggest_earlier_hits():
    c = case(x.WALK)
    a = c["assessment"]
    assert a["first"] == x.WALK + 6
    assert a["arrival"] == dict(at=x.WALK + 6, contact=x.WALK + 9, direct=2.3, detour=2.7)
    assert a["status"] == "walking" and a["tail"] == 0
    assert a["counts"]["toward"] == 4
    assert c["actual"]["trace"][5]["reach"]["neutral"] == dict(
        through=x.WALK + 10, touch=x.WALK + 9
    )
    assert c["actual"]["trace"][5]["reach"]["creep"] is None
    assert pause(x.WALK, 10)["view"]["actor"]["speed"] == 300


def test_estimate_the_interception_and_current_target_separately():
    p = pause(x.SIEGE)
    v = p["view"]
    o = v["options"]["creep"]
    assert o["close"] and o["distance"] == 650 and o["direct"] == 0
    assert o["wave"]["direct"] == 2 and o["wave"]["detour"] == 2.4 and o["wave"]["eta"] == 4
    c = p["choice"]
    assert c["reason"] == "siege" and c["variant"]
    assert c["quiet"] == {"3": "tower", "5": "tower", "8": "observe"}
    d = {(m["path"], m["delay"]): m for m in c["trials"]}
    assert [d["direct", k]["margin"] for k in (0, 2, 4, 6)] == [2, 0, -2, -4]
    assert [d["detour", k]["margin"] for k in (0, 2, 4, 6)] == [1.6, -0.4, -2.4, -4.4]
    assert d["direct", 2]["ready"] == dict(creep=2, neutral=4.3)
    assert d["detour", 2]["call"] == "creep" and d["detour", 2]["reason"] == "deadline"
    assert d["direct", 4]["reason"] == "deadline" and d["direct", 0]["call"] == "tower"
    assert pause(x.SIEGE, 7)["choice"]["call"] == "creep"


@pytest.mark.parametrize("change", ["identity", "jump", "unseen", "away", "different_tower", "tie"])
def test_a_missing_trajectory_cannot_define_a_deadline(change):
    args = x.example()
    t = x.SIEGE + 6
    frames = args[1]
    before = unit(t - 1, frames)
    if change == "identity":
        before["entity_serial"] += 1
    if change == "jump":
        before["x"] -= 720
    if change == "away":
        before["x"] += 320
    if change == "unseen":
        before["visibility"]["radiant"] = "hidden"
    if change == "different_tower":
        frames[t - 1]["objectives"][1]["entity_serial"] += 1
    if change == "tie":
        frames[t]["units"].append(dict(unit(t, frames), entity_index=9999))
    changed = decide(args, x.SIEGE)
    assert changed["view"]["options"]["creep"]["wave"] is None
    assert all(
        a["margin"] is None and a["reason"] != "deadline" for a in changed["choice"]["trials"]
    )


def test_no_tower_action_without_wave_or_help_and_blocked_reentry():
    v = deepcopy(pause(x.SIEGE)["view"])
    v["options"]["creep"]["blocks"] = ["guarded"]
    assert all(m["margin"] is None for m in compare(v)["trials"])
    v["options"]["creep"]["blocks"] = []
    v["options"]["creep"]["wave"]["risks"] = ["foe"]
    assert compare(v)["reason"] == "uncertain_clock"
    args = x.example()
    f = args[1][x.SIEGE + 6]
    f["units"] = [r for r in f["units"] if r["team"] != 2]
    p = decide(args, x.SIEGE)
    assert p["view"]["push"]["wave"] == 0 and not p["view"]["push"]["ready"]
    assert p["choice"]["call"] == "creep"


def test_pressure_at_a_different_tower_is_not_covered_by_the_nearby_wave():
    v = deepcopy(pause(x.DEFEND)["view"])
    assert compare(v)["reason"] == "relief"
    v["defending"] += 1
    assert compare(v)["call"] == "defend"
    v["defending"] = 1
    v["options"]["creep"]["relief"] = False
    assert compare(v)["call"] == "defend"


def test_friendly_position_is_not_work_and_same_class_work_is_not_a_guarantee():
    p = pause(x.SHARED)
    assert p["choice"]["call"] == "neutral"
    o = p["view"]["options"]["creep"]
    assert o["allies"] == o["active"] == 1 and o["blocks"] == ["shared"]
    args = x.example()
    args[2][:] = [e for e in args[2] if e["attacker_name"] != "fake-1"]
    no_work = decide(args, x.SHARED)
    same = no_work["view"]["options"]["creep"]
    assert same["allies"] == 1 and same["active"] == 0 and same["blocks"] == []
    assert no_work["choice"]["reason"] == "tie"
    v = deepcopy(p["view"])
    v["options"]["neutral"] = None
    assert compare(v)["reason"] == "shared"


@pytest.mark.parametrize(
    "flag,reason",
    [
        (0, "control"),
        (1, "control"),
        (5, "control"),
        (6, "control"),
        (7, "hidden"),
        (8, "control"),
        (None, "control"),
    ],
)
def test_actor_gates_before_the_resource(flag, reason):
    args = x.example()
    actor(x.PAID + 6, args[1])["movement"]["state"] = None if flag is None else 1 << flag
    p = decide(args, x.PAID)
    assert p["choice"]["call"] == "check" and p["choice"]["reason"] == reason
    assert p["choice"]["available"] == ["creep"]


def test_danger_to_self_and_warnings_outrank_ally_and_timing():
    assert pause(x.HURT)["choice"]["reason"] == "low"
    assert pause(x.HURT)["choice"]["call"] == "leave"
    v = deepcopy(pause(x.ESCORT)["view"])
    v["actor"]["warnings"] = ["fire", "burst"]
    assert compare(v)["call"] == "leave"
    v["actor"]["warnings"] = ["life_unknown"]
    assert compare(v)["call"] == "check"
    v["actor"]["warnings"] = []
    v["exposed"] = True
    assert compare(v)["call"] == "leave"
    assert all(m["margin"] is None for m in compare(v)["trials"])


def test_unknown_speed_does_not_invent_travel_time():
    args = x.example()
    actor(x.WALK + 6, args[1])["movement"]["speed"] = None
    p = decide(args, x.WALK)
    assert p["choice"]["reason"] == "no_path"
    assert p["view"]["options"]["neutral"]["blocks"] == ["speed"]
    assert all(m["ready"]["neutral"] is None for m in p["choice"]["trials"])


def test_cannot_start_at_a_future_contact_or_cross_a_renewal_or_gap():
    w = sample()[0]
    for s, t in [
        (600, 620),
        (x.PAID, x.PAID),
        (x.AGAIN, x.AGAIN + 7),
        (x.MISSING, x.MISSING + 9),
        (x.END, 1500),
    ]:
        with pytest.raises(ValueError, match="Invalid observation"):
            freeze(w, s, t)
