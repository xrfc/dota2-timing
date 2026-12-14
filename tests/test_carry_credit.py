"""Confirmed credit requires a living, serial-bound target, an owner signal and one counter."""

import pytest

from dota_items.sources.carry_credit import adjudicate


def death(target="3-17", team=3):
    return dict(
        target_id=target,
        target_team=team,
        death_tick=502,
        death_raw_tick=700,
        previous_alive_tick=500,
    )


def alert(target="3-17", team=3, kind="last_hit"):
    return dict(
        target_id=target,
        target_team=team,
        hero_id="4-5",
        hero_team=2,
        tick=502,
        kind=kind,
        signal="gold_alert" if kind == "last_hit" else "deny_alert",
        amount=40 if kind == "last_hit" else 0,
    )


def delta(kind="last_hit", **kwargs):
    return dict(
        dict(
            hero_id="4-5",
            team=2,
            slot=0,
            kind=kind,
            tick=504,
            previous_tick=502,
            before=3,
            after=4,
            delta=1,
        ),
        **kwargs,
    )


@pytest.mark.parametrize("team,kind", [(2, "deny"), (3, "last_hit")])
def test_bound_bounty_or_deny_pairs_with_correct_player_counter(team, kind):
    r = adjudicate([death(team=team)], [alert(team=team, kind=kind)], [delta(kind)])[0]
    assert (r["status"], r["kind"], r["hero_id"], r["credit_type"]) == (
        "confirmed",
        kind,
        "4-5",
        "player",
    )


@pytest.mark.parametrize(
    "target,change,expected",
    [
        ("3-999", delta(), "no_bound_credit"),
        ("3-17", delta(tick=510), "missing_counter_change"),
        ("3-17", delta(delta=2, after=5), "nonunique_counter_increment"),
        ("3-17", delta(previous_tick=470), "counter_observation_gap"),
        ("3-17", delta("deny"), "missing_counter_change"),
    ],
)
def test_reject_unobserved_mismatched_and_coalesced(target, change, expected):
    r = adjudicate([death()], [alert(target=target)], [change])[0]
    assert (r["status"], r["hero_id"], r["reason"]) == ("unknown", None, expected)


def test_unobserved_competitor_cannot_spend_the_same_counter_change():
    r = adjudicate([death()], [alert(), alert(target="8-12")], [delta()])[0]
    assert r["reason"] == "nonunique_counter_increment"


def test_controller_conflict_missing_prior_life_and_missing_credit_remain_distinct():
    target = death()
    r = adjudicate([target], [alert(), {**alert(), "hero_id": "9-1"}], [delta()])[0]
    assert r["status"] == "conflict"
    r = adjudicate([{**target, "previous_alive_tick": None}], [alert()], [delta()])[0]
    assert r["reason"] == "missing_living_anchor_or_team"
    r = adjudicate([target], [], [delta()])[0]
    assert r["reason"] == "no_bound_credit" and r["kind"] is None


def test_only_an_explicit_tower_killing_event_can_confirm_tower():
    event = dict(
        signal="entity_killed",
        attacker_id="8-3",
        attacker_class="CDOTA_BaseNPC_Tower",
        target_id="3-17",
        tick=502,
    )
    assert adjudicate([death()], [event], [])[0]["credit_type"] == "tower"
    r = adjudicate([death()], [event, alert()], [delta()])[0]
    assert r["status"] == "conflict" and r["credit_type"] == "unresolved"
    other = {**event, "attacker_class": "CDOTA_BaseNPC_Creep_Lane"}
    assert adjudicate([death()], [other], [])[0]["status"] == "unknown"


def test_other_hero_killed_event_does_not_confirm_credited_hero():
    event = dict(
        signal="entity_killed",
        attacker_id="8-3",
        attacker_class="CDOTA_Unit_Hero_Test",
        target_id="3-17",
        tick=502,
    )
    row = adjudicate([death()], [event, alert()], [delta()])[0]
    assert row["status"] == "conflict"
