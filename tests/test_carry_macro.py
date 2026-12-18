"""Invented slot identities and geometry only. No real match inputs."""

import json
from dataclasses import replace

import pytest

from dota_items.data import carry_macro as macro
from dota_items.data.carry_macro_evidence import Observations

P, ALLY, FOE = "fake-0", "fake-1", "fake-5"


def _unit(team, index, x, kind="Hero_Test"):
    return dict(
        team=team,
        entity_index=index,
        entity_serial=12,
        class_name=("CDOTA_Unit_" if kind.startswith("Hero") else "CDOTA_BaseNPC_") + kind,
        x=16384 + x,
        y=16384,
        health=600,
        life_state=0,
        visibility=dict(radiant="visible", dire="visible"),
    )


def _frame(t):
    heroes = {}
    for i in range(10):
        row = _unit(2 if i < 5 else 3, i, 0 if i == 0 else 5000)
        row.update(
            player_slot=i if i < 5 else i + 123, resource_index=i, counters=dict(creep=0, neutral=0)
        )
        heroes[f"fake-{i}"] = row
    return dict(t=t, tick=30 * t, heroes=heroes, units=[], camps=[dict(x=16384 + 1500, y=16384)])


def _frames():
    return {t: _frame(t) for t in range(600, 1500)}


def _move(fs, t, x, name=P):
    fs[t]["heroes"][name]["x"] = 16384 + x


def _lane(fs, t):
    fs[t]["units"] = [_unit(2, 11, 0, "Creep_Lane"), _unit(3, 12, 130, "Creep_Lane")]


def _neutral(fs, t, x):
    fs[t]["units"].append(_unit(4, 13, x, "Creep_Neutral"))


def _gold(fs, t, kind="creep", amount=30, name=P):
    for s in range(t + 1, 1500):
        fs[s]["heroes"][name]["counters"][kind] += amount
    return dict(
        t=t,
        tick=30 * t,
        log_type="GOLD",
        target_name=name,
        value=amount,
        gold_reason=13 if kind == "creep" else 14,
    )


def _damage(t, sender=FOE, recipient=ALLY, **changes):
    result = dict(
        t=t,
        tick=30 * t + 1,
        log_type="DAMAGE",
        attacker_name=sender,
        target_name=recipient,
        value=50,
        visible_radiant=True,
        visible_dire=False,
    )
    for key, who in (("attacker", sender), ("target", recipient)):
        result[key + "_team"] = 3 if who == FOE else 2
        for attribute, value in (("_is_hero", True), ("_is_illusion", False)):
            result[key + attribute] = value
            result[key + attribute + "_present"] = True
    return {**result, **changes}


def _death(t):
    return dict(_damage(t, FOE, P), log_type="DEATH", will_reincarnate=False)


def test_real_order_in_a_synthetic_lane_turn_and_return():
    fs = _frames()
    _lane(fs, 600)
    _lane(fs, 601)
    for s in range(601, 660):
        _move(fs, s, min(s - 600, 5, 660 - s) * 300)
    _neutral(fs, 632, 1600)
    _lane(fs, 660)
    events = [_gold(fs, 603), _gold(fs, 637, "neutral"), _gold(fs, 660)]
    result = macro.review(fs, events)
    route = result["lane_contact"]
    assert route["actions"] == {"move_to_jungle": 1, "stay_lane": 1}
    assert route["outcomes"]["both"] == route["actions"]
    assert route["outcomes"]["move_to_jungle_30"]["confirmed_creep"] == 1
    assert route["after_six"]["move_to_jungle_30"]["contact_then_paid_neutral"] == 0
    farming = result["farming"]
    assert farming["pairs"]["creep_to_neutral"] == farming["pairs"]["neutral_to_creep"] == 1
    assert farming["triples"]["creep_neutral_creep"] == 1
    assert sum(farming["legs"].values()) == 300
    assert farming["legs"]["truncated"] == 10
    assert sum(farming["pairs"].values()) == 290
    assert sum(farming["triples"].values()) == 280
    assert result["position_one"].startswith("unknown")
    assert not any(v in json.dumps(result) for v in (P, ALLY, FOE, "entity_serial", "match_id"))


def test_movement_and_revenue_are_not_the_same_signal():
    fs = _frames()
    _lane(fs, 600)
    for t in range(601, 631):
        _move(fs, t, min(t - 600, 5) * 300)
    _neutral(fs, 606, 1500)
    events = [_damage(606, P, FOE), _gold(fs, 612, "neutral")]
    obs = Observations(fs, events)
    result = macro._routes(obs)
    assert result["actions"] == {"move_to_jungle": 1}
    assert result["after_six"]["move_to_jungle_20"]["paid_and_hero_damage"] == 1
    fs[606]["units"][0]["visibility"]["radiant"] = "hidden"
    hidden = macro._routes(Observations(fs, events))
    assert result["actions"] == hidden["actions"]
    assert result["outcomes"] == hidden["outcomes"]
    assert hidden["after_six"]["move_to_jungle_20"]["seen_near_neutral"] == 0
    assert hidden["after_six"]["move_to_jungle_20"]["contact_then_paid_neutral"] == 0


def test_income_uses_half_open_tick_intervals_and_two_channels():
    fs = _frames()
    events = [_gold(fs, 600), _gold(fs, 619, "neutral"), _gold(fs, 620)]
    obs = Observations(fs, events)
    assert obs.income(P, 600, 620) == ("balanced", dict(creep=30, neutral=30))
    assert obs.income(P, 620, 640) == ("balanced", dict(creep=30, neutral=0))
    assert obs.income(P, 599, 620) == obs.income(P, 1480, 1500) == ("truncated", None)
    obs.samples[P][619].counters["neutral"] = 40
    assert obs.income(P, 600, 620) == ("counter_decreased", None)
    obs.samples[P][619].counters["neutral"] = None
    assert obs.income(P, 600, 620) == ("missing_counter", None)
    obs.samples[P][619].counters["neutral"] = 0
    obs.samples[P][620].counters["neutral"] = 31
    assert obs.income(P, 600, 620) == ("amount_differs", None)
    obs.samples[P][620].counters["neutral"] = 0
    assert obs.income(P, 600, 620) == ("positive_packet_only", None)
    assert obs.income(P, 620, 640) == ("increase_no_positive_packet", None)


def test_unclassified_route_can_still_have_evidence_but_never_changes_direction():
    fs = _frames()
    for start in (600, 630, 660):
        _lane(fs, start)
        # Retreat from the front and away from the available camp.
        for offset in range(1, 30):
            _move(fs, start + offset, -min(900, offset * 300))
    for end in (630, 660, 690):
        _move(fs, end - 2, -600)
        _move(fs, end - 1, -300)
    _neutral(fs, 606, -900)
    _move(fs, 637, -1700)
    events = [_gold(fs, 606, "neutral"), _damage(607, P, FOE)]
    result = macro._routes(Observations(fs, events))
    assert result["actions"] == {"unknown": 3}
    for h in (20, 30):
        tail = result["after_six"][f"unknown_{h}"]
        assert tail["checked"] == 3
        assert tail["paid_and_hero_damage"] == tail["any_activity"] == 1
        assert tail["none_continuous"] == tail["none_before_cut"] == 1


def test_unknown_payment_recipient_cannot_be_assigned_to_one_slot():
    fs = _frames()
    bad = {**_gold(fs, 620), "target_name": "outside"}
    obs = Observations(fs, [bad])
    assert obs.income(ALLY, 600, 620)[0] == "balanced"
    for name in obs.roster:
        assert obs.income(name, 620, 650)[0] == "gold_unconfirmed"


def test_cooldown_and_tail_are_determined_by_the_present_only():
    fs = _frames()
    for s in (600, 629, 630, 1494):
        _lane(fs, s)
    _move(fs, 601, 701)
    obs = Observations(fs, [])
    assert list(macro._departures(obs.samples[P])) == [600, 630, 1494]
    route = macro._routes(obs)
    assert route["reasons"] == {"jump_before_commitment": 1, "stayed_near_front": 1, "truncated": 1}
    assert route["outcomes"]["unknown_30"]["income_truncated"] == 1
    assert route["outcomes"]["both"]["unknown"] == 1
    assert macro._farming(obs)["legs"]["jump"] == 1
    _move(fs, 601, 700)
    fs[629]["heroes"][P]["entity_serial"] += 1
    obs = Observations(fs, [])
    assert list(macro._departures(obs.samples[P])) == [600, 630, 1494]
    assert macro._farming(obs)["legs"]["entity_gap"] == 1
    assert obs.life(P, 600, 630) == "unconfirmed"


def test_death_requires_life_and_hero_packet():
    fs = _frames()
    fs[610]["heroes"][P]["life_state"] = 1
    fs[611]["heroes"][P]["life_state"] = 2
    obs = Observations(fs, [_death(609)])
    assert obs.life(P, 600, 610) == "death"
    assert obs.life(P, 610, 620) == "unconfirmed"
    obs.deaths[P, 609] = [False]
    assert obs.life(P, 600, 620) == "unconfirmed"
    obs.deaths[P, 609] = []
    assert obs.life(P, 600, 620) == "unconfirmed"
    obs.deaths[P, 603] = [True]
    assert obs.life(P, 600, 620) == "unconfirmed"


def test_support_freezes_location_and_does_not_infer_intent_from_gold_or_movement():
    fs = _frames()
    # Three allies are already near. The initially distant player takes eight steps.
    for s in range(631, 660):
        _move(fs, s, min(5000, 500 * (s - 630)))
        _move(fs, s, -2500, ALLY)
    events = [
        _gold(fs, 615),
        _damage(629),
        _damage(630),
        _damage(637, P, FOE),
        _gold(fs, 638, "neutral"),
        _damage(638, P, FOE),
    ]
    obs = Observations(fs, events)
    assert list(macro._signals(obs)) == [(630, 2, ALLY, FOE, (5000, 0))]
    result = macro._support(obs)
    assert result["candidates"] == {"signals": 1, "already_near": 3, "outside": 1}
    assert result["responses"] == {"near_then_damage": 1}
    assert result["together"] == {"ally_elsewhere": 1}
    assert result["farming"]["paid_both_near_then_damage"] == 1
    # A hit received before entry and another at the right endpoint do not qualify.
    obs.damage[2, 638] = []
    obs.damage[2, 650] = [(P, FOE)]
    assert macro._support(obs)["responses"] == {"near_only": 1}
    # A later second movement cannot bridge an early gap.
    rows = obs.samples[P]
    rows[631] = replace(rows[631], position=None)
    assert macro._support(obs)["responses"] == {"interrupted": 1}
    rows[631] = replace(rows[631], position=(5000, 0))
    assert macro._support(obs)["candidates"]["jump_before_or_at_entry"] == 1


def test_pressure_after_approach_ends_when_someone_leaves_the_area():
    fs = _frames()
    _lane(fs, 630)
    for s in range(631, 651):
        _move(fs, s, 3800)
    events = [_damage(629), _damage(632), _damage(634, P, FOE)]
    obs = Observations(fs, events)
    result = macro._support(obs)
    assert result["together"] == dict(
        resource_at_signal=1,
        from_resource_near=1,
        from_resource_then_damage=1,
        ally_present=1,
        ally_hit_again=1,
        actor_hit_enemy=1,
        both_damage_records=1,
    )
    # The original location still has an observed hit after the ally left, but
    # the joint check cannot wait for either participant to return.
    friends = obs.samples[ALLY]
    friends[633] = replace(friends[633], position=(6201, 0))
    result = macro._support(obs)
    assert result["responses"] == {"near_then_damage": 1}
    assert result["together"]["ally_hit_again"] == 1
    assert result["together"]["actor_hit_enemy"] == result["together"]["both_damage_records"] == 0
    friends[631] = replace(friends[631], position=None, status="dead")
    assert macro._support(obs)["together"]["ally_interrupted"] == 1


def test_damage_filters_and_signal_spacing():
    fs = _frames()
    events = [
        _damage(601, visible_radiant=False),
        _damage(602, value=0),
        _damage(603, target_is_illusion=True),
        _damage(604, attacker_is_hero_present=False),
        _damage(605, attacker_team=2),
        _damage(606, target_is_hero=False),
        _damage(607, attacker_is_illusion_present=False),
        _damage(608, attacker_is_illusion=True),
        _damage(609, target_team=None),
        _damage(610, recipient="unbound"),
        _damage(611),
        _damage(640),
        _damage(641),
        _damage(1490),
        _damage(1499),
    ]
    obs = Observations(fs, events)
    assert [t for t, *_ in macro._signals(obs)] == [612, 642, 1491]
    assert macro._support(obs)["responses"] == {"not_seen_near": 2, "truncated": 1}


def test_projection_ignores_hidden_coordinates_and_future_payment():
    fs = _frames()
    _lane(fs, 600)
    fs[600]["units"][1]["visibility"]["radiant"] = "hidden"
    fs[600]["heroes"][FOE]["visibility"]["radiant"] = "hidden"
    unseen = Observations(fs, []).samples[P][600]
    assert unseen.front is None and unseen.enemies_seen == 4
    fs[600]["units"][1].update(x=0, y=0)
    _move(fs, 600, 0, FOE)
    assert Observations(fs, [_gold(fs, 610)]).samples[P][600] == unseen


def _support_window(*, approach=True, at_resource=True):
    fs = _frames()
    if at_resource:
        _lane(fs, 630)
    if approach:
        for s in range(631, 651):
            _move(fs, s, min(5000, (s - 630) * 500))
        # Leave another visible wave at the destination. This is the same
        # resource class, not evidence that the original creep was killed.
        fs[638]["units"].append(_unit(3, 12, 4000, "Creep_Lane"))
    return fs


@pytest.mark.parametrize(
    ("approach", "receipt", "expected"),
    (
        (True, 630, "payment_first"),
        (True, 636, "payment_first"),
        (True, 637, "arrival_only"),  # last visible contact seven seconds earlier
        (True, 638, "same_second"),
        (True, 642, "arrival_first"),
        (True, 650, "arrival_only"),  # right endpoint excluded for events
        (False, 634, "payment_only"),
        (False, None, "neither"),
    ),
)
def test_order_at_the_resource_present_when_the_ally_was_hit(approach, receipt, expected):
    fs = _support_window(approach=approach)
    events = [_damage(629)]
    if receipt:
        events.append(_gold(fs, receipt))
    result = macro._support(Observations(fs, events))
    assert result["resource_order"] == {expected: 1}
    assert result["together"]["resource_at_signal"] == 1


def test_order_is_never_recovered_from_later_resource_types_or_hidden_units():
    fs = _support_window()
    _neutral(fs, 631, 500)
    events = [_damage(629), _gold(fs, 632, "neutral")]
    # Only a creep was visible to this player at the decision.
    assert macro._support(Observations(fs, events))["resource_order"] == {"arrival_only": 1}
    fs[630]["units"][1]["visibility"]["radiant"] = "hidden"
    result = macro._support(Observations(fs, events))
    assert not result["resource_order"]
    assert result["responses"]["near_only"] == 1


def test_resource_order_requires_a_complete_path_even_after_both_events():
    fs = _support_window()
    events = [_damage(629), _gold(fs, 633)]
    obs = Observations(fs, events)
    actor = obs.samples[P]
    saved = actor[650]
    for change, reason in (
        ({"position": (5701, 0)}, "jump"),
        ({"position": None, "status": "dead"}, "life_or_position_gap"),
        ({"entity": (99, 1)}, "life_or_position_gap"),
        ({"counters": {"creep": 31, "neutral": 0}}, "income_unknown"),
    ):
        actor[650] = replace(saved, **change)
        result = macro._support(obs)
        assert result["resource_order"] == {reason: 1}
        assert result["together"]["from_resource_near"] == 1
    actor[650] = replace(saved, position=(5700, 0))
    assert macro._support(obs)["resource_order"] == {"payment_first": 1}
    _lane(fs, 1480)
    assert macro._support(Observations(fs, [_damage(1479)]))["resource_order"] == {"truncated": 1}


def test_first_confirmed_activity_is_a_partition_not_an_imputed_destination():
    fs = _frames()
    events = []
    for i, order in enumerate(("hero", "creep", "neutral", "same_second", "both_kinds")):
        t = 600 + 30 * i
        for s in (t, t + 5, t + 6):
            _lane(fs, s)
        _neutral(fs, t + 6, 500)
        events.append(_gold(fs, t + 5))  # earlier than the follow-up
        if order == "both_kinds":
            events += [_gold(fs, t + 6), _gold(fs, t + 6, "neutral")]
        else:
            events.extend(
                [
                    _gold(
                        fs,
                        t + 6 + int(order == "hero"),
                        "neutral" if order == "neutral" else "creep",
                    ),
                    _damage(t + 6 + int(order in ("creep", "neutral")), P, FOE),
                ]
            )
        _move(fs, t + 8, 701)
    result = macro._routes(Observations(fs, sorted(events, key=lambda e: e["tick"])))
    for h in (20, 30):
        follow = result["after_six"][f"stay_lane_{h}"]
        assert follow["first_same_second"] == 2
        assert follow["first_hero"] == follow["first_creep"] == follow["first_neutral"] == 1
        assert follow["any_activity"] == follow["path_cut"] == 5
        assert follow["none_before_cut"] == follow["none_continuous"] == 0
        assert follow["paid_and_hero_damage"] == 4


def test_activity_never_crosses_a_missing_position_or_the_six_second_boundary():
    fs = _frames()
    _lane(fs, 600)
    _neutral(fs, 605, 0)
    _lane(fs, 611)
    _move(fs, 610, 800)
    result = macro._routes(Observations(fs, [_gold(fs, 606, "neutral"), _gold(fs, 612)]))
    follow = result["after_six"]["stay_lane_20"]
    assert follow["none_before_cut"] == 1
    assert not any(k.startswith("first_") for k in follow)


def test_identity_and_tick_drift_fail_closed():
    fs = _frames()
    row = fs[600]["heroes"][P]
    row["player_slot"] = 1
    with pytest.raises(ValueError):
        Observations(fs, [])
    row["player_slot"] = 0
    fs[601]["heroes"][P]["resource_index"] = 21
    with pytest.raises(ValueError):
        Observations(fs, [])
    fs[601]["heroes"][P]["resource_index"] = 0
    with pytest.raises(ValueError):
        Observations(fs, [dict(_damage(602), tick=30 * 603)])
    with pytest.raises(ValueError):
        Observations(fs, [_damage(605), _damage(604)])
    del fs[600]
    with pytest.raises(ValueError):
        Observations(fs, [])
