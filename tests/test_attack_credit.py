"""Synthetic postdecision witnesses, with no trusted link inferred from coincidence."""

import runpy
import sys
from dataclasses import replace
from itertools import product
from pathlib import Path

import pytest
from test_carry_launch_motion import game

from dota_items.contracts.transition_player import PlayerKey
from dota_items.data import carry_launch_motion
from dota_items.data.attack_credit import (
    Credit,
    Damage,
    Death,
    Flight,
    Origin,
    Stamp,
    Strike,
    Unit,
    review,
)
from dota_items.storage import json_bytes
from dota_items.workflow import carry_motion
from dota_items.workflow.attack_credit import examples

HERO = Unit(20, 4, 2, "hero")
ALLY = Unit(21, 2, 2, "hero")
CREEP = Unit(40, 7, 3, "lane")
OTHER = Unit(40, 8, 3, "lane")
PLAYER = PlayerKey(12, 0, 123, "npc_dota_hero_example", 2, "7.42a", 6999, "0" * 64)
POINT = Origin("e" * 64, PLAYER, HERO, Stamp(290, 90))
BINDING = POINT.binding


def at(t, ordinal=0):
    return Stamp(t + 200, t, ordinal)


def shot(n=7, **updates):
    options = dict(order=at(91), start=at(92), release=at(101), flight=Flight(400, 1000))
    options.update(updates)
    return Strike(BINDING, HERO, CREEP, n, "ranged", **options)


HIT = Damage(BINDING, 11, HERO, CREEP, at(113, 1), 40, 7)
DEATH = Death(BINDING, 12, CREEP, at(113, 2), 11)
CREDIT = Credit(BINDING, 12, CREEP, HERO, 0, at(115))


def full(**changes):
    args = dict(strikes=(shot(impact=at(113)),), damage=(HIT,), deaths=(DEATH,), credits=(CREDIT,))
    args.update(changes)
    return review(POINT, **args)


def row(result):
    [one] = result["attacks"]
    return one


def test_all_subsets_of_native_evidence_are_independent():
    # One actor and target are shared. Even a unique shot and a unique death cannot fill a gap.
    for order, start, release, impact, damage, death, credit in product((False, True), repeat=7):
        if not any((order, start, release, impact)):
            continue
        strike = Strike(
            BINDING,
            HERO,
            CREEP,
            7,
            "ranged",
            order=at(91) if order else None,
            start=at(92) if start else None,
            release=at(101) if release else None,
            impact=at(113) if impact else None,
        )
        data = review(
            POINT,
            strikes=(strike,),
            damage=(HIT,) if damage else (),
            deaths=(DEATH,) if death else (),
            credits=(CREDIT,) if credit else (),
            observed_last_hit_delta=1,
        )
        expected = (
            order,
            start,
            release,
            impact or damage,
            death,
            death and credit,
            release and damage and death and credit,
        )
        assert row(data)["levels"] == {
            f"L{i}": True if value else None for i, value in enumerate(expected)
        }
        assert set(row(data)["missing"]) == {f"L{i}" for i, v in enumerate(expected) if not v}
        assert data["counts"]["directly_linked"] == int(expected[-1])
        assert data["counts"]["credited_targets"] == int(credit and death)
        assert len(data["unmatched_receipts"]) == int(credit and not death)


def test_counter_has_no_target_and_release_or_retirement_cannot_verify_a_hit():
    result = review(POINT, strikes=(shot(retired=at(109)),), observed_last_hit_delta=1)
    record = row(result)
    assert record["levels"]["L2"] is True
    assert all(record["levels"][f"L{k}"] is None for k in range(3, 7))
    assert record["flight_s"] is None and record["predicted_minus_observed_s"] is None
    assert result["targets"] == []
    assert result["counter_check"] == "more_increments"


def test_target_receipt_with_no_launch_and_no_damage_pointer_stays_target_specific():
    result = full(strikes=(), damage=())
    assert result["attacks"] == []
    assert result["missing_damage_ids"] == [11]
    [target] = result["targets"]
    assert target["credited_to_player"] is True and target["linked_sequence"] is None
    assert result["counts"]["credited_targets"] == 1
    assert result["counts"]["directly_linked"] == 0
    partial = full(damage=(replace(HIT, direct_sequence=None),), observed_last_hit_delta=1)
    assert row(partial)["levels"]["L5"] is True
    assert row(partial)["levels"]["L6"] is None
    assert row(partial)["reason"] == "missing_direct_link" and row(partial)["damage_ids"] == []


def test_credited_damage_without_a_physical_arrival_does_not_measure_flight():
    result = row(full(strikes=(shot(),)))
    assert result["levels"]["L3"] is True and result["levels"]["L6"] is True
    assert result["flight_s"] is None and result["predicted_minus_observed_s"] is None
    assert result["damage_ids"] == [11]


def test_actual_damage_and_another_players_credit_are_different_facts():
    ally = replace(CREDIT, hero=ALLY, player_slot=1)
    ally_hit = replace(HIT, id=13, source=ALLY, direct_sequence=None)
    result = full(
        damage=(HIT, ally_hit), deaths=(replace(DEATH, lethal_damage_id=13),), credits=(ally,)
    )
    assert row(result)["levels"]["L3"] is True
    assert row(result)["levels"]["L5"] is False and row(result)["levels"]["L6"] is False
    assert result["targets"][0]["credited_to_player"] is False
    assert result["counts"]["credited_targets"] == 0


def test_end_order_separate_from_lethal_damage():
    for end, relation in (
        (at(113, 1), "before"),
        (DEATH.at, "same_stamp"),
        (at(114), "after"),
        (None, "unknown"),
    ):
        record = row(full(strikes=(shot(impact=at(113), retired=end),)))
        assert record["retired_vs_death"] == relation
        assert record["levels"]["L6"] is True
    unresolved = row(full(strikes=(shot(retired=at(110)),)))
    assert unresolved["reason"] == "retired_before_damage"
    assert unresolved["levels"]["L6"] is None


def test_two_shots_and_two_attackers_keep_ordinal_and_source():
    own = (shot(6, impact=at(112)), shot(7, impact=at(113)))
    extra = replace(own[1], source=ALLY)
    damage = (replace(HIT, id=10, direct_sequence=6, at=at(112)), HIT)
    result = full(strikes=(*own, extra), damage=damage)
    assert result["counts"]["player_attack_records"] == 2
    assert result["counts"]["directly_linked"] == result["counts"]["credited_targets"] == 1
    assert [link["levels"]["L6"] for link in result["attacks"]] == [False, True]
    assert result["targets"][0]["linked_sequence"] == 7
    assert len(result["attacks"][0]["other_same_target"]) == 2
    assert result == full(strikes=(extra, *own[::-1]), damage=damage[::-1])
    # With no exact association a timing tie cannot be resolved using a predicted duration.
    free = replace(HIT, direct_sequence=None)
    missing = full(strikes=own, damage=(free,))
    assert [r["levels"]["L6"] for r in missing["attacks"]] == [None, None]
    assert row(full(damage=(replace(HIT, source=ALLY),)))["reason"] == "conflicting_damage_source"


@pytest.mark.parametrize(
    ("style", "start", "expected", "reason"),
    [
        ("melee", at(92), True, "linked"),
        ("melee", None, None, "missing_start"),
        ("special", at(92), None, "mechanism_unverified"),
        ("ranged", at(92), None, "missing_release"),
    ],
)
def test_melee_has_no_projectile_and_special_mechanics_need_their_own_witnesses(
    style, start, expected, reason
):
    attack = Strike(BINDING, HERO, CREEP, 7, style, order=at(91), start=start)
    result = full(strikes=(attack,))
    record = row(result)
    assert record["levels"]["L2"] is None and record["levels"]["L6"] is expected
    assert record["levels"]["L3"] is True and record["reason"] == reason
    assert ("L2" in record["missing"]) == (style != "melee")
    assert result["counts"]["player_melee_attempts"] == int(style == "melee")
    assert result["counts"]["player_projectile_releases"] == 0


def test_same_index_different_generation_and_unsourced_credit_cannot_cross():
    other = replace(DEATH, target=OTHER, lethal_damage_id=None)
    result = full(deaths=(other,), credits=(replace(CREDIT, target=OTHER),))
    assert row(result)["levels"]["L4"] is row(result)["levels"]["L6"] is None
    assert result["targets"][0]["credited_to_player"] is True
    assert row(result)["levels"]["L5"] is None and row(result)["death_id"] is None
    other_hero = replace(HERO, serial=5)
    assert full(strikes=(replace(shot(), source=other_hero),))["attacks"] == []
    assert (
        row(full(strikes=(shot(),), damage=(replace(HIT, direct_sequence=71),)))["damage_ids"] == []
    )


def test_selector_binding_is_prior_only_but_cross_case_receipts_are_rejected():
    assert full()["binding"] == review(POINT)["binding"]
    for change in (
        {"case_id": "a" * 64},
        {"player": replace(PLAYER, match_id=13)},
        {"player": replace(PLAYER, source_identity="c" * 64)},
        {"hero": replace(HERO, serial=7)},
        {"anchor": at(89)},
    ):
        changed = replace(POINT, **change)
        assert changed.binding != BINDING
        for k, s in (("strikes", shot()), ("damage", HIT), ("deaths", DEATH), ("credits", CREDIT)):
            with pytest.raises(ValueError, match="mismatch"):
                review(changed, **{k: (s,)})


@pytest.mark.parametrize(
    "kwargs",
    [
        {"damage": (HIT, HIT)},
        {"strikes": (shot(), shot())},
        {"deaths": (DEATH, replace(DEATH, id=9))},
        {"credits": (CREDIT, CREDIT)},
        {"damage": (replace(HIT, id=True),)},
        {"credits": (replace(CREDIT, hero=ALLY),)},
        {"credits": (replace(CREDIT, player_slot=1),)},
        {"credits": (replace(CREDIT, player_slot=128, hero=ALLY),)},
        {"credits": (replace(CREDIT, player_slot=128, hero=replace(ALLY, team=3)),)},
        {"credits": (replace(CREDIT, player_slot=1, hero=replace(ALLY, team=3)),)},
        {"damage": (replace(HIT, source=replace(HERO, team=3)),)},
        {"damage": (replace(HIT, target=OTHER),)},
        {"deaths": (replace(DEATH, target=OTHER),)},
        {"credits": (replace(CREDIT, target=OTHER),)},
        {"credits": (replace(CREDIT, death_id=20),)},
        {"strikes": (replace(shot(), target=replace(CREEP, kind="hero")),)},
        {"damage": (replace(HIT, target=replace(CREEP, team=2)),)},
        {"damage": (replace(HIT, direct_sequence=True),)},
        {"deaths": (replace(DEATH, lethal_damage_id=False),)},
        {"credits": (replace(CREDIT, at=at(113, 1)),)},
        {"damage": (replace(HIT, at=at(112)),)},
        {"damage": (replace(HIT, at=at(114)),)},
        {"damage": (replace(HIT, at=None),)},
        {"damage": [HIT]},
        {"strikes": (shot(order=POINT.anchor),)},
        {"strikes": (shot(order=at(89)),)},
        {"strikes": (shot(impact=at(114)),)},
        {"strikes": (shot(start=Stamp(292, 99), release=Stamp(300, 98)),)},
        {"strikes": (shot(start=Stamp(291, 92)),)},
        {"strikes": (None,)},
        {"observed_last_hit_delta": -1},
        {"observed_last_hit_delta": True},
    ],
)
def test_malformed_record_or_contradictory_binding_is_rejected(kwargs):
    with pytest.raises(ValueError):
        full(**kwargs)


@pytest.mark.parametrize("bad", [True, -1, float("nan"), float("inf"), None])
def test_nonfinite_values_and_invalid_identifiers_are_not_evidence(bad):
    for invalid in (
        lambda: Flight(10, bad),
        lambda: Flight(bad, 10),
        lambda: Stamp(bad, 0),
        lambda: Unit(1, bad, 2, "hero"),
        lambda: shot(n=bad),
        lambda: full(damage=(replace(HIT, amount=bad),)),
    ):
        with pytest.raises(ValueError):
            invalid()


def test_missing_and_impossible_paths_and_zero_simulation_time():
    for invalid in (
        lambda: shot(order=at(102)),
        lambda: shot(release=None),
        lambda: replace(shot(), style="melee"),
        lambda: replace(shot(), style="undefined"),
        lambda: replace(POINT, case_id="forged"),
        lambda: replace(POINT, hero=CREEP),
        lambda: replace(PLAYER, build=7011),
        lambda: Flight(2, 0),
        lambda: shot(start=at(91)),
        lambda: full(damage=(replace(HIT, amount=0),)),
    ):
        with pytest.raises(ValueError):
            invalid()
    # The ordinal is meaningful, but a zero simulation interval cannot score a flight.
    paused = row(full(strikes=(shot(impact=Stamp(302, 101)),)))
    assert paused["levels"]["L3"] is True
    assert paused["flight_s"] is None and paused["predicted_minus_observed_s"] is None
    assert full(observed_last_hit_delta=0)["counter_check"] == "conflict"
    assert full(observed_last_hit_delta=1)["counter_check"] == "same_total"


@pytest.mark.parametrize(
    ("speed", "ticks", "direction"),
    [(-200, 10, "approaching"), (0, 12, "unchanged"), (200, 15, "receding")],
)
def test_constant_radial_examples_separate_launch_history_from_future_measurement(
    speed, ticks, direction
):
    # Collinear toy geometry only. The target keeps a constant speed after launch.
    lane = game((410 - speed / 30, 0))
    [history] = carry_launch_motion.rows(lane, [7])
    lane["packets"][2]["units"].clear()
    lane["packets"].pop()
    assert carry_launch_motion.rows(lane, [7]) == [history]
    assert history["direction"] == direction
    assert history["radial_speed"] == pytest.approx(speed)
    assert ticks / 30 == pytest.approx(400 / (1000 - speed))
    result = review(POINT, strikes=(shot(impact=at(101 + ticks)),))
    assert row(result)["predicted_minus_observed_s"] == pytest.approx(0.4 - ticks / 30)
    assert result["counts"]["scored_flights"] == 1
    assert result["counts"]["directly_linked"] == 0


def test_synthetic_cli_only_prints_invented_cases(monkeypatch, capsysbinary):
    def forbidden(*args, **kwargs):
        pytest.fail("synthetic examples cannot request an archive or public group")

    for name in ("public", "pairing", "endpoints", "development"):
        monkeypatch.setattr(carry_motion, name, forbidden)
    path = Path(__file__).resolve().parents[1] / "scripts" / "diagnose_carry_motion.py"
    monkeypatch.setattr(sys, "argv", [str(path), "synthetic-credit"])
    runpy.run_path(str(path), run_name="__main__")
    demo = examples()
    assert capsysbinary.readouterr().out == json_bytes(demo)
    assert demo["synthetic_only"] and demo["real_fits"] == 0
    assert demo["ranged"]["counts"] == dict(
        player_attack_records=3,
        player_projectile_releases=3,
        player_melee_attempts=0,
        all_target_deaths=2,
        credited_targets=1,
        directly_linked=1,
        timed_impacts=2,
        scored_flights=2,
    )
    assert demo["melee"]["attacks"][0]["applicable_projectile"] is False
    assert demo["missing_link"]["targets"][1]["linked_sequence"] is None


def test_unique_lethal_witnesses_must_agree_even_when_some_packets_are_missing():
    other = replace(DEATH, id=13, target=OTHER, at=at(120))
    with pytest.raises(ValueError, match="Repeated"):
        full(damage=(), deaths=(DEATH, other))
    later = replace(HIT, id=17, at=at(113, 2), source=ALLY, direct_sequence=None)
    with pytest.raises(ValueError, match="Later damage"):
        full(damage=(later, HIT), deaths=(replace(DEATH, at=at(113, 3)),))
    # Two credits for two distinct, legitimate kills cannot change one hero's slot.
    first = replace(CREDIT, hero=ALLY, player_slot=1)
    second = replace(first, player_slot=2, death_id=13, target=OTHER, at=at(121))
    with pytest.raises(ValueError, match="identity"):
        full(deaths=(DEATH, replace(other, lethal_damage_id=None)), credits=(first, second))


def test_dire_slot_and_multiple_target_facts_are_bound_to_the_same_observer():
    hero = replace(HERO, team=3)
    target = replace(CREEP, team=2)
    new = Origin("f" * 64, replace(PLAYER, observer_team=3, player_slot=132), hero, POINT.anchor)
    binding = new.binding
    args = dict(
        strikes=(replace(shot(), binding=binding, source=hero, target=target),),
        damage=(replace(HIT, binding=binding, source=hero, target=target),),
        deaths=(replace(DEATH, binding=binding, target=target),),
    )
    direct = replace(CREDIT, binding=binding, hero=hero, target=target, player_slot=132)
    assert row(review(new, **args, credits=(direct,)))["levels"]["L6"] is True
    with pytest.raises(ValueError, match="identity"):
        review(new, **args, credits=(replace(direct, player_slot=4),))
