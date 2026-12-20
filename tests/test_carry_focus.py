"""A sample and a receipt can be replayed, but never multiply a decision."""

import json
from collections import Counter
from copy import deepcopy
from dataclasses import replace

import pytest
from carry_focus_lab import SOURCES, choice, pair, result, team

from dota_items.data import carry_focus as focus
from dota_items.data.carry_focus_choices import Fork
from dota_items.storage import json_bytes


@pytest.mark.parametrize("group", SOURCES)
def test_entire_clock_survives_serialization_including_rejected_contacts_and_tied_receipts(group):
    a, b = pair(group)
    review = focus.review(*json.loads(json_bytes([a, b])))
    assert json_bytes(review) == json_bytes(result(group))
    t = a["teams"][0]["timeline"]
    s = team(group)
    series = s["sequence"]
    seconds = [
        (at, run["activity"], run["cut"] if at == run["start"] else None)
        for run in series["runs"]
        for at in range(run["start"], run["end"])
    ]
    assert len(seconds) == 900
    assert seconds == [(r["at"], r["primary"], r["cut"]) for r in t["rows"]]
    assert series["batches"] == [
        dict(at=b["at"], order=b["batch"], gold=b["gold"]) for b in t["ledger"]["batches"]
    ]
    assert [e["at"] for e in s["contacts"]] == [r["at"] for r in t["rows"] if r["local"]]
    assert s["counts"]["bouts"] == sum("contact" in r["marks"] for r in t["rows"])
    assert sum(x["end"] - x["start"] for x in series["runs"] if x["cut"]) >= sum(
        r["cut"] is not None for r in t["rows"]
    )
    assert review["teams"][1]["report"] is None


@pytest.mark.parametrize("group", SOURCES)
def test_all_selected_seconds_amounts_and_first_hits_reconcile_independently(group):
    s = team(group)
    picks = s["picks"]
    totals = s["counts"]
    assert totals["selected"] == len(picks) <= 3
    assert totals["eligible"] == len(picks) + totals["overlap"] + totals["overflow"]
    assert sorted(p["rank"] for p in picks) == list(range(1, len(picks) + 1))
    t = pair(group)[0]["teams"][0]["timeline"]
    ledger = t["ledger"]
    last = 600
    used = set()
    for card in picks:
        q, r, m = card["question"], card["actual"], card["money"]
        start = q["at"]
        assert last <= start <= r["last"] < m["end"] <= r["end"] <= 1500
        last = m["end"]
        trace = card["trace"]
        assert [row["at"] for row in trace] == list(range(start, r["last"] + 1))
        direct = [t["rows"][k - 600] for k in range(start, r["last"] + 1)]
        assert [row["activity"] for row in trace] == [row["primary"] for row in direct]
        first = next((row["at"] for row in direct if row["work"]), None)
        assert first == r["hit"]
        assert r["budget"] == Counter(
            row["primary"] for row in direct if first is None or row["at"] < first
        )
        assert r["path"] and sum(r["budget"].values()) == r["until"] - start
        batches = {i: v for i, v in enumerate(ledger["batches"]) if start <= v["at"] < m["end"]}
        assert m["first"] == next(iter(batches), None)
        assert m["farm"] == next((i for i, v in batches.items() if v["farm"]), None)
        matching = next(
            (
                i
                for i, v in batches.items()
                if first is not None
                and any(ledger["payments"][j]["damage"] == first for j in v["ids"])
            ),
            None,
        )
        assert m["link"] == matching
        for b in m["batches"]:
            i = b["number"]
            assert i not in used
            used.add(i)
            original = batches[i]
            assert (b["at"], b["order"]) == (original["at"], original["batch"])
            for j, line in zip(original["ids"], b["lines"], strict=True):
                payment = ledger["payments"][j]
                assert (payment["damage"], payment["kind"], payment["gold"]) == (
                    line["hit"],
                    line["kind"],
                    line["gold"],
                )


def test_support_defense_and_disengagement_share_one_observer_and_one_clock():
    assert [(p["question"]["stage"], p["question"]["at"], p["rank"]) for p in team()["picks"]] == [
        ("support", 642, 2),
        ("defense", 660, 1),
        ("exit", 800, 3),
    ]
    first = choice(642)
    assert first["actual"]["path"][0] == dict(at=643, signs=["toward_ally", "joined"], work=[])
    assert first["actual"]["hit"] == 652
    note = first["recovery"]["assessment"]
    assert note["previous"] == dict(at=649, seconds=3)
    assert note["first"] == 650 and note["review_from"] is None
    retreat = choice(800)
    assert retreat["question"]["call"] == "withdraw"
    assert retreat["actual"]["hit"] == 811
    assert retreat["recovery"]["assessment"]["status"] == "early"
    assert {c["included"] for c in team()["contacts"] if 799 <= c["at"] <= 806} == {3}


def test_failed_handoff_picks_one_tp_and_does_not_mistake_pending_for_a_new_turn():
    p = choice(660)
    q = p["question"]["prompt"]
    assert q["margin"] < 0 < q["spare"] and q["receiver"] == 1
    assert p["revision"] is None
    assert [(s["at"], s["signs"]) for s in p["actual"]["path"]] == [
        (660, ["cast"]),
        (665, ["landed"]),
        (666, ["returning"]),
        (667, ["returning", "arrive"]),
        (670, ["defended"]),
    ]
    money = p["money"]
    assert money["first"] != money["farm"] == money["link"]
    misc, farm = money["batches"]
    assert misc["at"] == 662 and misc["lines"][0]["proof"] == "other"
    assert [(line["gold"], line["hit"]) for line in farm["lines"]] == [(43, 670), (32, 670)]


def test_recovery_ranks_time_constraint_and_keeps_the_pressure_control():
    assert [(p["question"]["at"], p["rank"]) for p in team("recovery")["picks"]] == [
        (636, 2),
        (756, 3),
        (876, 1),
    ]
    pc = choice(876, "recovery")
    assert pc["question"]["call"] == "tower"
    assert pc["revision"]["at"] == 877
    assert pc["revision"]["prompt"]["choice"]["call"] == "creep"
    assert pc["recovery"]["entry"]["at"] == 880
    assert (pc["actual"]["hit"], pc["money"]["batches"][0]["at"]) == (881, 882)
    free, cover = (choice(i, "recovery") for i in (636, 756))
    assert [p["actual"]["hit"] - p["question"]["at"] for p in (free, cover)] == [5, 5]
    assert free["recovery"]["assessment"]["review_from"] == 636
    assert cover["recovery"]["assessment"]["review_from"] is None
    assert cover["question"]["call"] == "cover"
    assert cover["question"]["prompt"]["view"]["ally"]["pressure"][0]["distance"] == 1600


def test_do_not_end_support_at_the_lane_hit_preceding_departure():
    p = choice(690, "response")
    a = p["actual"]
    assert a["hit"] == 690 and a["resume"] is None
    assert any(e["at"] == 704 and "joined" in e["signs"] for e in a["path"])
    assert a["last"] >= 705 and a["budget"] == {}


def test_relay_can_weigh_three_distinct_waves_without_a_recovery_candidate():
    assert [p["question"]["call"] for p in team("relay")["picks"]] == ["camp", "back", "split"]
    assert all(p["recovery"] is None for p in team("relay")["picks"])


def _proposal(t, theme, source, through=None):
    q = Fork(t, "route", t, theme, "resource", "creep", {}, {})
    return focus._Choice(q, {"last": through or t}, frozenset([source]), None)


@pytest.mark.parametrize("size", range(5))
def test_no_padding_no_bonus_for_repeated_prompts_and_no_input_order_dependence(size):
    pool = [_proposal(600 + i, "same", i) for i in range(size)]
    assert len(focus._rank(pool)) == min(size, 3)
    assert focus._rank(pool + pool) == focus._rank(pool[::-1])


def test_priority_uses_separate_question_then_time_with_disjoint_evidence():
    early = _proposal(607, "same", 1, 620)
    overlap = _proposal(620, "other", 2)
    repeat = _proposal(621, "same", 3)
    related = _proposal(622, "other", 1)
    later = _proposal(640, "new", 4)
    assert focus._rank([early, overlap, repeat, related, later]) == [early, later, repeat]
    high = replace(later, fork=replace(later.fork, cue="failed"))
    assert focus._rank([repeat, high, early]) == [high, early, repeat]


def test_each_observer_is_selected_independently():
    a, b = deepcopy(pair())
    first = team()
    for target, src in zip((a, b), pair("recovery"), strict=True):
        target["teams"][1] = deepcopy(src["teams"][0])
    combined = focus.review(a, b)
    assert combined["teams"][0]["report"] == first
    assert combined["teams"][1]["report"] == team("recovery")
