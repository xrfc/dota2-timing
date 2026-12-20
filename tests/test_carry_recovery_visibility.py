"""Remove the future before reconstructing each pause, including all pre-15:00 pauses."""

import pytest
from carry_recovery_lab import actor, case, decide, pause, recovery, rerun, sample, world, x
from test_carry_defense_visibility import _reflect, prefix

from dota_items.data.carry_recovery_choice import compare
from dota_items.data.carry_recovery_options import freeze
from dota_items.storage import json_bytes
from dota_items.workflow import (
    carry_defense_examples,
    carry_exit_examples,
    carry_relay_examples,
    carry_response_examples,
    carry_routes_examples,
)


@pytest.mark.parametrize(
    "source,contacts,pauses",
    [
        (carry_response_examples, 4, 120),
        (carry_exit_examples, 25, 95),
        (carry_routes_examples, 20, 128),
        (carry_relay_examples, 1, 22),
        (carry_defense_examples, 5, 40),
        ("pace", 8, 20),
        ("recovery", 17, 150),
    ],
)
def test_recompute_every_pause_without_current_events_future_or_gold(source, contacts, pauses):
    if isinstance(source, str):
        w, _, report, _ = sample(source == "pace")
    else:
        args = source.example()
        w = world(args)
        report = recovery.review(*args)
    team = report["teams"][0]
    assert team["summary"]["contacts"] == len(team["cases"]) == contacts
    checked = 0
    for c in team["cases"]:
        t = c["at"]
        for p in c["pauses"]:
            u = p["view"]["at"]
            visible = prefix(w, u)
            facts, _ = freeze(visible, t, u)
            assert p == dict(view=facts, choice=compare(facts))
            assert not {
                b"gold",
                b"last_hits",
                b"damage_at",
                b"payment",
                b"reasons",
                b"role",
                b"status",
                b"budget",
                b"proof",
                b"arrival_at",
                b"summary",
                b"actual",
            } & set(json_bytes(p).split(b'"'))
            checked += 1
    assert checked == team["summary"]["pauses"] == pauses


def test_identical_picture_different_event_this_second_and_no_later_money():
    args = x.example()
    s = x.PAID
    t = s + 6
    _, frames, events = args
    events[:] = [e for e in events if e["t"] < t]
    events.extend([x._event(t, 5, 0), x._event(t, 0, x.WAVE)])
    for u in range(t + 1, 1500):
        frame = frames[u]
        frame["units"] = []
        frame["objectives"] = []
        actor(u, frames)["counters"].update(neutral=40000, creep=18000)
        actor(u, frames)["x"] = 18700
    changed = rerun(args)[s]
    assert changed["pauses"] == case(s)["pauses"][:6]
    assert changed["actual"]["stop"] == "overlap" and changed["actual"]["hit"] == t
    assert changed["assessment"]["review_from"] is None
    assert not changed["actual"]["money"]["items"]


def test_unseen_or_invalid_targets_creeps_and_hero_hits_are_not_decision_inputs():
    args = x.example()
    _, f, e = args
    t = x.PAID + 6
    for u in range(t - 4, t + 1):
        hidden = f[u]["heroes"]["fake-6"]
        hidden.update(x=16384, y=16384)
        assert hidden["visibility"]["radiant"] == "hidden"
        f[u]["units"].extend(
            [
                dict(x._unit(1010, 0, 4), visibility=dict(radiant="hidden", dire="visible")),
                dict(x._unit(1011, 0, 3), life_state=2),
            ]
        )
        f[u]["objectives"].append(
            dict(
                x._tower(799, 100, 1800), team=3, visibility=dict(radiant="hidden", dire="visible")
            )
        )
    e.extend(
        [
            dict(x._event(t - 2, 5, 1), visible_radiant=False),
            dict(x._event(t - 1, 5, 1), attacker_is_illusion=True),
            dict(x._event(t - 1, 5, 1), value=0),
            dict(x._event(t - 1, 5, 1), target_is_hero_present=False),
        ]
    )
    e.sort(key=lambda a: a["tick"])
    assert decide(args, x.PAID) == pause(x.PAID)
    f[t - 2]["heroes"]["fake-6"]["visibility"]["radiant"] = "visible"
    lost = decide(args, x.PAID)
    assert lost["view"]["enemy"] == 0 and lost["choice"]["reason"] == "fog"
    f[t]["heroes"]["fake-6"]["visibility"]["radiant"] = "visible"
    assert decide(args, x.PAID)["choice"]["reason"] == "enemy"


def test_both_sides_are_independent_and_report_does_not_export_identity_or_map_keys():
    args = x.example()
    f = args[1]
    f[900]["heroes"]["fake-5"]["counters"]["last_hits"] = 80
    for e in args[2]:
        e["visible_dire"] = True
    result = recovery.review(*args)
    a, b = result["teams"]
    assert a == sample()[2]["teams"][0]
    assert b["role"]["status"] == "qualified" and b["summary"]["contacts"] > 0
    assert b["summary"]["batches"] == b["summary"]["with_receipt"] == 0
    raw = json_bytes(result)
    for forbidden in (
        b"fake-",
        b"npc_dota",
        b"entity_serial",
        b"entity_index",
        b"resource_index",
        b"player_slot",
        b"hero_name",
        b'"x"',
        b'"y"',
        b'"tick"',
        b'"team"',
        b'"position"',
        b'"target_name"',
        b'"attacker_name"',
        b'"account_id"',
    ):
        assert forbidden not in raw


def test_mirror_tracks_the_same_person_and_switches_tower_and_enemy_views():
    h, f, e = x.example()
    for history in h.values():
        for unit in history.values():
            _reflect(unit)
    for row in f.values():
        for unit in [
            *row["heroes"].values(),
            *row["units"],
            *row["objectives"],
            *row["camps"],
            *row["fountains"],
        ]:
            _reflect(unit)
    for event in e:
        event["visible_radiant"], event["visible_dire"] = (
            event["visible_dire"],
            event["visible_radiant"],
        )
        for role in ("attacker", "target"):
            if event[role + "_team"] in (2, 3):
                event[role + "_team"] = 5 - event[role + "_team"]
            event[role + "_name"] = event[role + "_name"].replace("badguys", "goodguys")
    b, a = recovery.review(h, f, e)["teams"]
    assert b["summary"] is None and a == sample()[2]["teams"][0]


@pytest.mark.parametrize("change", ["gap", "missing", "hits"])
def test_no_replacement_when_role_evidence_is_ambiguous(change):
    h, f, e = x.example()
    if change == "missing":
        h[399].pop("fake-2")
    elif change == "hits":
        actor(900, f)["counters"].pop("last_hits")
    else:
        actor(900, f)["counters"]["last_hits"] = 69
    a, b = recovery.review(h, f, e)["teams"]
    assert a["role"]["status"] != "qualified"
    assert a["summary"] is None and a["cases"] == b["cases"] == []


def test_unknown_towers_or_different_required_prior_cannot_be_joined():
    args = x.example()
    with pytest.raises(ValueError, match="Different defense projection"):
        recovery.with_pace(*args, require_defense={"teams": []})
    args[1][666]["objectives"] = None
    with pytest.raises(ValueError, match="Missing objective"):
        recovery.review(*args)
