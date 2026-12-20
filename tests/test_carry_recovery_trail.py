"""Tie every payment to the prior ledger. Keep censors and physical movement explicit."""

from copy import deepcopy
from random import Random

import pytest
from carry_recovery_lab import actor, case, counters, rerun, sample, unit, x

from dota_items.data.carry_recovery_return import assess
from dota_items.data.carry_recovery_trail import _boundary, starts, trail


def test_paid_after_pre_combat_work_then_same_second_ties_and_future_hit():
    args = x.example()
    s = x.PAID
    _, f, e = args
    f[s - 1]["units"].append(x._unit(7070, 320, 3))
    e.extend(
        [
            x._event(s - 1, 0, x.WAVE),
            x.road._earn(s + 1, 0, 13, 17),
            x.road._earn(s + 11, 0, 13, 10, offset=0),
            x.road._earn(s + 11, 0, 13, 7, offset=1),
            x.road._earn(s + 11, 0, 9, 111, offset=1),
            x.road._earn(s + 11, 0, 13, 4, offset=1),
            x.road._earn(s + 11, 0, 13, 23, offset=2),
            x._event(s + 12, 0, 5),  # old +41 packet arrives in a new contact second
            x.road._earn(s + 13, 0, 13, 18),
        ]
    )
    counters(args)
    cases = rerun(args)
    a = cases[s]["actual"]
    assert a["stop"] == "hit" and a["cutoff"] == "renewed"
    m = a["money"]
    assert m["first_farm"] == 0 and m["first_link"] == 2
    assert [(b["at"] - s, b["order"], b["farm"]) for b in m["items"]] == [
        (1, 1, 17),
        (11, 1, 10),
        (11, 2, 11),
        (11, 3, 23),
        (12, 1, 41),
    ]
    assert [[p["proof"] for p in b["lines"]] for b in m["items"]] == [
        ["outside"],
        ["unknown"],
        ["first", "other", "first"],
        ["first"],
        ["conflict"],
    ]
    assert cases[s + 12]["actual"]["money"]["items"][0]["lines"][0]["proof"] == "outside"
    assert cases[s]["assessment"]["tail"] == case(s)["assessment"]["tail"]


def test_generation_breaks_gaps_renewals_and_conflicting_tasks():
    args = x.example()
    _, f, e = args
    actor(x.PAID + 7, f)["entity_serial"] += 1
    actor(x.UNPAID + 7, f)["x"] += 701
    actor(x.HURT + 7, f)["life_state"] = 2
    e.extend(
        [
            x._event(x.SHARED + 9, 5, 0),
            x._event(x.CHANGE + 6, 5, 0, "DEATH"),
            dict(x._event(x.DEFEND + 5, 0, 0, "ITEM"), inflictor_name="item_tpscroll"),
            x._event(x.CROWD, 0, x.WAVE),
            dict(x._event(x.LATER, 0, 0, "ITEM"), inflictor_name="item_tpscroll"),
        ]
    )
    results = rerun(args)
    for s, seconds, stop in [
        (x.PAID, 6, "identity"),
        (x.UNPAID, 6, "jump"),
        (x.HURT, 6, "life"),
        (x.CHANGE, 6, "death"),
        (x.DEFEND, 5, "travel"),
        (x.LATER, 0, "travel"),
        (x.CROWD, 0, "together"),
        (x.SHARED, 9, "overlap"),
    ]:
        c = results[s]
        assert c["assessment"]["status"] == stop
        assert len(c["pauses"]) == seconds
        assert c["assessment"]["review_from"] is None
        assert c["actual"]["money"]["first_link"] is None
    assert results[x.SHARED]["actual"]["hit"] == x.SHARED + 9
    assert results[x.SHARED + 9]["together"]


def test_no_more_work_and_no_pay_is_a_complete_observation_not_a_zero_delay():
    args = x.example()
    s = x.UNPAID
    args[2][:] = [e for e in args[2] if e["t"] != s + 11]
    r = rerun(args)[s]
    assert r["actual"]["stop"] == "horizon" and r["actual"]["hit"] is None
    assert len(r["pauses"]) == sum(r["actual"]["budget"].values()) == 30
    assert r["assessment"]["status"] == "horizon"
    assert r["assessment"]["arrival"] is None
    assert r["assessment"]["review_from"] is None


def test_repeated_identity_does_not_bridge_a_replacement_or_a_second_nearby_unit():
    c = case(x.CHANGE)
    a = c["assessment"]
    assert a["arrival"]["at"] == x.CHANGE + 9 and a["tail"] == 1
    assert a["reasons"][-5:] == ["changed"] * 3 + ["ambiguous", "possible"]
    assert c["actual"]["trace"][5]["reach"]["creep"] == dict(
        through=x.CHANGE + 8, touch=x.CHANGE + 6
    )
    two = case(x.CROWD)["assessment"]
    assert two["counts"]["ambiguous"] == 5 and two["tail"] == 0
    assert two["arrival"] is None


def test_motion_thresholds_require_both_preceding_and_subsequent_step():
    args = x.example()
    _, f, e = args
    actor(x.PAID + 11, f)["x"] += 150
    actor(x.UNPAID + 10, f)["x"] += 75
    unit(x.DEFEND + 9, f)["visibility"]["radiant"] = "hidden"
    f[x.LATER + 11]["units"].append(x._unit(7890, 150, 4))
    e.append(x._event(x.LATER + 11, 0, x.CAMP))
    cases = rerun(args)
    assert cases[x.PAID]["assessment"]["scales"] == {"50": 0, "100": 0, "200": 5}
    assert cases[x.UNPAID]["assessment"]["scales"] == {"50": 0, "100": 5, "200": 5}
    assert cases[x.DEFEND]["assessment"]["tail"] == 0
    assert cases[x.DEFEND]["assessment"]["reasons"][-1] == "ambiguous"
    assert cases[x.LATER]["assessment"]["status"] == "mixed"
    assert not cases[x.LATER]["assessment"]["tail"]


def test_seen_target_still_followed_after_becoming_second_closest():
    args = x.example()
    s = x.PAID
    args[1][s + 8]["units"].append(x._unit(7890, 300, 3))
    c = rerun(args)[s]
    assert c["actual"]["trace"][5]["reach"]["creep"] == dict(touch=s + 6, through=s + 11)
    assert c["assessment"]["tail"] == 2 and c["assessment"]["reasons"][-3] == "changed"


def test_repeated_small_steps_are_not_five_seconds_of_standing_still():
    args = x.example()
    s = x.PAID
    # Walk a total of 320 units on the way to the first hit, never 100 in one sample.
    for d in range(7, 12):
        actor(s + d, args[1])["x"] += 64 * (d - 6)
    changed = rerun(args)[s]["assessment"]
    assert changed["scales"] == {"50": 0, "100": 3, "200": 5}
    assert changed["reasons"][-4:] == ["drift", "possible", "possible", "possible"]


def test_forecast_and_actual_tower_entrance_split_at_a_lost_frame():
    s = x.SIEGE
    p = case(s)
    assert p["actual"]["trace"][5]["entry"] == dict(through=s + 10, at=s + 10, near=True)
    args = x.example()
    args[1][s + 8]["objectives"][1]["entity_serial"] += 1
    changed = rerun(args)[s]
    assert changed["pauses"][:6] == p["pauses"][:6]
    assert changed["actual"]["trace"][5]["entry"] == dict(through=s + 7, at=None, near=None)
    assert changed["actual"]["trace"][5]["reach"] == p["actual"]["trace"][5]["reach"]


def test_prior_action_is_a_veto_only_at_reveal_never_used_as_a_pre_action_feature():
    w, clock, _, _ = sample()
    fresh = dict(clock, rows=deepcopy(clock["rows"]))
    origin = next(starts(clock))
    for at in (x.PAID + 9, x.PAID + 11):
        fresh["rows"][at - 600]["pauses"].append(dict(stage="defense", call="tp"))
        facts, keys = trail(w, fresh, origin)
        c = dict(**origin, **facts)
        assert c["pauses"] == case(x.PAID)["pauses"]
        a = assess(w, fresh, c, keys)
        assert a["tail"] == (1 if at == x.PAID + 9 else 0)
        assert a["counts"]["competing"] == 1


def test_random_dense_censor_clock_never_charges_a_second_twice():
    random = Random(7689)
    for denominator in (2, 7, 12, 45, 120, 900):
        rows = []
        for _ in range(600, 1500):
            rows.append(
                dict(
                    cut=random.choice(["jump", "gap", "identity"])
                    if random.randrange(80) == 0
                    else None,
                    view={},
                    local=random.randrange(denominator) == 0,
                    death=random.randrange(150) == 0,
                    actions={"travel_cast": 1} if random.randrange(60) == 0 else {},
                )
            )
        seen = set()
        for i, r in enumerate(rows):
            if not r["local"]:
                continue
            end, why = _boundary(rows, i + 600)
            seconds = set(range(i + 601, end))
            assert len(seconds) <= 30 and not seen & seconds
            seen.update(seconds)
            assert all(not rows[u - 600]["cut"] for u in seconds)
            assert all(not rows[u - 600]["local"] for u in seconds if u != end - 1)
            if why == "renewed":
                assert rows[end - 601]["local"]


def test_corrupted_prior_clock_cannot_reassign_a_resource():
    w, clock, _, _ = sample()
    fresh = dict(clock, rows=deepcopy(clock["rows"]))
    origin = next(starts(clock))
    fresh["rows"][origin["at"] + 1 - 600]["view"]["line"] += 1
    with pytest.raises(ValueError, match="Different observer"):
        trail(w, fresh, origin)
