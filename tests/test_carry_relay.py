"""The decision uses one team view and one clock, without seeing how the wave turns out."""

import json

import pytest

from dota_items.data import carry_relay as r
from dota_items.data.carry_relay_camps import Pack, separation, tapped
from dota_items.data.carry_relay_choice import ROUTES, SCALES, STAYS, clocks, compare, decide
from dota_items.data.carry_relay_context import Boards, freeze, opposite
from dota_items.data.carry_relay_wave import group
from dota_items.workflow import carry_relay_examples as x


@pytest.fixture(scope="module")
def lessons():
    a, b = r.review(*x.example())["teams"]
    assert a["role"] == "qualified" and b == dict(
        role="small_gap", cases=[], index=[], summary=None
    )
    assert a["summary"]["states"] == {"ready": 14, "repeat": 7, "follow": 7}
    return {c["at"]: c for c in a["cases"]}


def _pause(cases, t, n=0):
    return cases[t]["pauses"][n]


def _v(cases, t, n=0):
    return _pause(cases, t, n)["view"]


def _same_time(v):
    return {k: x for k, x in v.items() if k != "at"}


def test_single_change_can_switch_all_three_decisions(lessons):
    assert tuple(lessons) == x.STOPS
    a, b, c = [_v(lessons, t) for t in (x.MORE, x.BACK, x.SPLIT)]
    assert [decide(v)["call"] for v in (a, b, c)] == list(ROUTES)
    assert [v["wave"]["eta"] for v in (a, b, c)] == [22, 16, 16]
    assert a["wave"]["catch"] == b["wave"]["catch"] == c["wave"]["catch"]
    assert a["camp"] == b["camp"] == c["camp"]
    assert a["actor"] == b["actor"] == c["actor"]
    assert a["direct"] == b["direct"] == c["direct"]
    assert _same_time(dict(b, allies=c["allies"])) == _same_time(c)
    assert c["allies"][0]["state"] == "stationed"
    assert _same_time(c) == _same_time(_v(lessons, x.TURN))
    assert _pause(lessons, x.SPLIT)["decision"] == _pause(lessons, x.TURN)["decision"]


def test_exact_travel_budget_and_additional_dwell(lessons):
    v = _v(lessons, x.MORE)
    assert v["basis"] == "sites" and v["started"] is None
    assert clocks(v) == dict(direct=13.4, out=1.5, via=14.5, leave=8.6, room=6.0)
    assert decide(v, 4)["call"] == "camp"
    assert decide(v, 6)["reason"] == "tight"
    assert decide(v, factor=1.2)["call"] == "back"
    assert clocks(v, 1.2)["room"] == 2.8
    assert clocks(_v(lessons, x.BACK))["room"] == 0
    assert decide(_v(lessons, x.BACK), 0)["call"] == "back"
    assert _v(lessons, x.MORE, 2)["started"] is None
    v = _v(lessons, x.MORE, 3)
    assert v["started"] == x.MORE + 2 and v["basis"] == "started"
    assert decide(v)["reason"] == "after_camp"
    assert decide(v, 2)["reason"] == "finish"
    with pytest.raises(ValueError):
        decide(v, 3)
    with pytest.raises(ValueError):
        decide(v, factor=0.5)


def test_direction_and_confirmation_are_not_just_distance(lessons):
    approaching, passing = (_v(lessons, t) for t in (x.CLOSING, x.PASS))
    a, b = (v["allies"][0] for v in (approaching, passing))
    assert a["distance"] == b["distance"] == 2400
    assert a["gain"] == 600 and b["gain"] == 0
    assert a["state"] == "approaching" and b["state"] == "passing"
    assert decide(approaching)["call"] == "split"
    assert decide(approaching)["available"] == list(ROUTES)
    assert decide(approaching, strict=True)["call"] == "camp"
    assert decide(passing)["call"] == "camp"
    assert decide(_v(lessons, x.SPLIT), strict=True)["call"] == "split"
    assert _v(lessons, x.TURN, 1)["allies"][0]["state"] == "leaving"
    assert decide(_v(lessons, x.TURN, 1))["call"] == "back"
    assert decide(_v(lessons, x.WEAK))["ally"] is None
    assert _v(lessons, x.WEAK)["allies"][0]["warnings"] == ["low"]


def test_an_old_location_cannot_cover_a_camp_or_a_wave(lessons):
    v = _v(lessons, x.EMPTY)
    assert v["spawners"] and v["camp"] is None and v["stay"] is None
    assert decide(v)["reason"] == "avoid_double"
    assert _v(lessons, x.FOG)["camp"]["risks"] == ["fog"]
    assert decide(_v(lessons, x.FOG))["call"] == "watch"
    assert decide(_v(lessons, x.FOG, 4))["call"] == "split"
    assert opposite(x.FIRST, x.ENTRY)
    assert not opposite((0, 0), x.ENTRY)
    assert not opposite(x.FIRST, x.NEXT)


def test_map_pressure_breaks_time_ties(lessons):
    a = _v(lessons, x.MORE)
    b = _v(lessons, x.PRESSURE)
    assert clocks(a) == clocks(b)
    assert b["wave"]["tower"]["loss"] > 0 and decide(b)["reason"] == "falling"
    assert decide(_v(lessons, x.PUSH))["reason"] == "push"
    assert decide(_v(lessons, x.CONTEST))["reason"] == "guards"
    assert decide(_v(lessons, x.PASS, 9))["reason"] == "late"
    for v, reason in ((a, "other"), (b, "multiple")):
        assert decide(dict(v, pressure=dict(v["pressure"], other=1)))["reason"] == reason
    assert decide(dict(a, pressure=dict(a["pressure"], other=1, local=1)))["call"] == "defend"


@pytest.mark.parametrize("warning", ["low", "control", "life_unknown", "hit", "fire", "burst"])
def test_safety_can_decline_every_route(lessons, warning):
    v = _v(lessons, x.CLOSING)
    d = compare(dict(v, actor=dict(v["actor"], warnings=[warning])))
    for choice in d["trials"].values():
        assert choice["available"] == [] and choice["call"] in ("hold", "leave")
        assert choice["reason"] == warning


def test_all_scenarios_on_every_pause_obey_their_own_clocks(lessons):
    for c in lessons.values():
        for row in c["pauses"]:
            v, d = row["view"], row["decision"]
            assert {k: d[k] for k in decide(v)} == d["trials"]["4/1/0"] == decide(v)
            assert len(d["trials"]) == len(STAYS) * len(SCALES) * 2
            for key, a in d["trials"].items():
                stay, factor, strict = key.split("/")
                if a["fallback"] is not None:
                    helper = next(q for q in v["allies"] if q["label"] == a["ally"])
                    if helper["state"] == "approaching":
                        without = d["trials"][f"{stay}/{factor}/1"]
                        assert a["fallback"] == dict(call=without["call"], reason=without["reason"])
                if a["available"]:
                    assert a["call"] in a["available"]
                else:
                    assert a["call"] not in ROUTES
                if "camp" in a["available"]:
                    assert d["clocks"][factor]["room"] > int(stay)
                    for shorter in range(0, int(stay), 2):
                        assert "camp" in d["trials"][f"{shorter}/{factor}/{strict}"]["available"]
                if "split" in a["available"]:
                    helper = next(q for q in v["allies"] if q["label"] == a["ally"])
                    assert v["across"] and v["stay"] and helper["ready"]
                    if strict == "1":
                        assert helper["state"] != "approaching"


def test_no_output_keys_leak_to_the_team_view(lessons):
    data = json.dumps(lessons, allow_nan=False)
    for token in (
        "npc_",
        "fake-",
        "entity_index",
        "entity_serial",
        "player_slot",
        "resource_index",
        "account_id",
        "handle",
        '"tick"',
        '"x":',
        '"y":',
        '"cell"',
    ):
        assert token not in data


def _map(f, e):
    obs = r.Observations(f, e)
    return r.observer(obs, f, e, "fake-0")


def _view(f, e, t=x.MORE):
    world = _map(f, e)
    pack = tapped(world.boards[t - 1], t - 1, world.track.point(t - 1))
    return freeze(world, t, pack, None, r._labels(world, t))[0]


def test_pre_update_clocks_are_insensitive_to_future_and_hidden_units():
    _, f, e = x.example()
    t = x.MORE
    base = _view(f, e)
    for u in range(t - 2, t + 1):
        f[u]["heroes"]["fake-5"].update(x=16384, y=16384)
        f[u]["units"].append(dict(x._unit(502, 1900, 4), visibility={"radiant": "hidden"}))
        f[u]["objectives"].append(dict(x._tower(92, 0, 300), visibility={"radiant": "hidden"}))
    for u in range(t + 1, t + 25):
        f[u]["heroes"]["fake-1"]["health"] = 1
        f[u].update(units=[], objectives=[])
    alternative = [p for p in e if p["t"] < t] + [
        x._event(t, 5, 0),
        x._event(t, 1, x.WAVE),
        x._earn(t, 0, 13, 73),
    ]
    assert _view(f, alternative) == base
    f[t]["heroes"]["fake-5"].update(
        x=16384 + 1810, y=16384 - 1540, visibility={"radiant": "visible"}
    )
    assert decide(_view(f, alternative))["reason"] == "foe"


@pytest.mark.parametrize("mode", ["hidden", "replacement", "jump", "reverse", "stalled"])
def test_no_arrival_without_a_stable_approach(mode):
    _, f, _ = x.example()
    t = x.MORE
    for row in f[t - 1]["units"]:
        if row["team"] != 3:
            continue
        if mode == "hidden":
            row["visibility"]["radiant"] = "hidden"
        elif mode == "replacement":
            row["entity_serial"] += 1
        elif mode == "jump":
            row["y"] += 950
        elif mode == "reverse":
            row["y"] -= 400
        else:
            row["y"] -= 200
    wave = group(Boards(f, 2), t, x.FIRST)
    assert wave and wave.eta is None and wave.tower is None


def test_different_group_proof_needs_more_than_two_neutrals():
    p = Pack(12, (2, 2), frozenset({1}), (0, 0))
    assert separation(p, Pack(13, (2000, 0), frozenset({1}), (2000, 0))) is None
    assert separation(p, Pack(13, (2000, 0), frozenset({2}), (0, 0))) is None
    assert separation(p, Pack(13, (240, 0), frozenset({2}), None)) is None
    assert separation(p, Pack(13, (2000, 0), frozenset({2}), None)) == "apart"
    assert separation(p, Pack(13, (2000, 0), frozenset({2}), (2000, 0))) == "sites"
    assert separation(p, Pack(13, (2200, 0), frozenset({2}), None, True)) is None


def test_check_another_group_if_the_nearest_one_is_exposed():
    _, f, e = x.example()
    t = x.FOG
    v = _view(f, e, t)
    assert v["camp"]["risks"] == ["fog"]
    far = (1800, -3180)
    f[t]["camps"].append(x._placed({}, far))
    f[t]["units"].append(x._placed(x._unit(509, 0, 4), far))
    v = _view(f, e, t)
    assert v["camp"]["distance"] == v["stay"]["distance"] == 1680
    assert v["camp"]["risks"] == [] and decide(v)["call"] == "split"


def test_two_plans_can_favor_different_camps():
    _, f, e = x.example()
    t = x.MORE
    other = (700, -400)
    f[t]["camps"].append(x._placed({}, other))
    f[t]["units"].append(x._placed(x._unit(509, 0, 4), other))
    v = _view(f, e)
    assert v["camp"]["distance"] == 1556 and v["camp"]["lane"] == "mid"
    assert v["stay"]["distance"] == 1200 and v["stay"]["lane"] == "bot"
    assert clocks(v)["room"] > 6


def test_avoid_double_collection_without_a_verifiable_split(lessons):
    a, b = _v(lessons, x.MORE), _v(lessons, x.SPLIT)
    v = dict(a, allies=b["allies"], across=False, stay=None)
    assert decide(v)["reason"] == "avoid_double"
    assert decide(v)["available"] == []
    assert decide(dict(v, direct=dict(v["direct"], already=True)))["reason"] == "contact"


def test_lost_handoff_has_a_live_fallback_without_changing_team_pressure(lessons):
    v = _v(lessons, x.CLOSING)
    assert decide(v)["fallback"] == dict(call="camp", reason="spare")
    assert decide(v, 6)["fallback"] == dict(call="back", reason="tight")
    assert decide(v, factor=1.2)["fallback"]["call"] == "back"
    assert decide(v, strict=True)["fallback"] is None
    assert decide(_v(lessons, x.SPLIT))["fallback"]["call"] == "back"
    p = _v(lessons, x.CLOSING, 7)
    assert decide(p)["reason"] == "check_arrival"
    assert decide(p)["fallback"]["call"] == "back"
    assert decide(p, strict=True)["call"] == "back"
    assert decide(dict(v, pressure=dict(v["pressure"], other=1)))["fallback"] is None


@pytest.mark.parametrize("target", [5, x.CAMP, x.WAVE])
def test_receiver_busy_elsewhere_is_not_assigned_on_past_position(target):
    _, f, e = x.example()
    t = x.SPLIT
    if target == x.WAVE:
        f[t - 1]["units"].append(x._placed(x._unit(510, 0, 3), x.ENTRY))

    def with_action(s):
        return _view(f, sorted([*e, x._event(s, 1, target)], key=lambda z: z["tick"]), t)

    assert decide(with_action(t))["call"] == "split"
    v = with_action(t - 1)
    assert v["allies"][0]["state"] == "busy"
    assert decide(v)["call"] == "back"


def test_distinguish_prior_same_wave_contact_from_future_ally_action(lessons):
    p = _v(lessons, x.SPLIT, 16)["allies"][0]
    q = _v(lessons, x.SPLIT, 17)["allies"][0]
    assert p["state"] == "beside" and p["previous"] is None
    assert q["state"] == "working" and q["previous"] == x.SPLIT + 16
    assert q["label"] == p["label"] and q["ready"]


def test_unseen_speed_and_tower_evidence_do_not_create_extra_farm_time():
    _, f, e = x.example()
    t = x.MORE
    for s in range(t - 8, t + 1):
        f[s]["heroes"]["fake-0"].update(x=16384 + 1800, y=16384 - 1500)
    f[t]["heroes"]["fake-0"]["movement"]["speed"] = None
    v = _view(f, e)
    assert clocks(v)["leave"] is None
    assert decide(v)["reason"] == "blocked"
    assert all(r["call"] != "camp" for r in compare(v)["trials"].values())
    f[t]["objectives"] = []
    v = _view(f, e)
    assert not v["wave"]["tower"] and v["wave"]["eta"] is None
    assert not decide(v)["available"]


def test_other_tower_must_have_observed_health_loss():
    _, f, e = x.example()
    t = x.MORE
    for s in range(t - 4, t + 1):
        hp = 1500 - 100 * (s - t + 4)
        f[s]["objectives"].append(x._placed(x._tower(86, 0, hp), (1800, -2300)))
    v = _view(f, e)
    assert v["pressure"]["local"] == 1 and decide(v)["reason"] == "local"
    f[t - 1]["objectives"][-1]["entity_serial"] += 1
    assert decide(_view(f, e))["call"] == "camp"


def test_wave_entry_against_a_bisected_straight_path():
    """Oblique paths including misses, jumps, late arrivals and units already near the tower."""
    from math import dist, hypot
    from random import Random

    from dota_items.data.carry_relay_wave import Board, Tower, forecast

    center = (150, -250)
    tower = Tower((11, 23), center, 50, 0, (1000, 2000))

    def first_entry(px, py, dx, dy):
        def gap(s):
            return dist((px + s * dx, py + s * dy), center)

        if gap(0) <= 1200:
            return 0
        if not 0 < hypot(dx, dy) <= 700:
            return None
        closest = ((center[0] - px) * dx + (center[1] - py) * dy) / (dx**2 + dy**2)
        low, high = 0, max(0, min(30, closest))
        if gap(high) > 1200:
            return None
        for _ in range(60):
            mid = (low + high) / 2
            if gap(mid) <= 1200:
                high = mid
            else:
                low = mid
        return high

    rng = Random(507)
    tested = set()
    for _ in range(12000):
        x, y = (rng.randint(-7000, 7000) for _ in range(2))
        a, b = (rng.randint(-550, 550) for _ in range(2))
        boards = {600 + j: Board({1: (x + j * a, y + j * b)}, {}, (), (), (), ()) for j in range(3)}
        actual = forecast(boards, 602, 1, tower)
        expected = first_entry(x + 2 * a, y + 2 * b, a, b)
        if expected is None:
            assert actual is None
            tested.add("unavailable")
        else:
            assert actual is not None and expected - 1e-8 <= actual[0] < expected + 0.10000001
            tested.add("now" if expected == 0 else "later")
    assert tested == {"unavailable", "now", "later"}
