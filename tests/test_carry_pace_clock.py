"""Independent accounting from ordered game events to both interval views."""

from collections import Counter
from itertools import chain, groupby, pairwise
from random import Random

import pytest
from carry_pace_lab import first, gap, world, x

from dota_items.data.carry_pace_activity import observe
from dota_items.data.carry_pace_clock import balance, book, partitions
from dota_items.data.carry_pace_decisions import Links
from dota_items.data.carry_pace_intervals import account


def _check(spans, anchors, batches):
    assert len(spans) == len(anchors) + 1
    assert [s["left"] for s in spans] == [None, *anchors]
    assert [s["right"] for s in spans] == [*anchors, None]
    assert list(chain.from_iterable(s["received"] for s in spans)) == list(range(len(batches)))
    assert list(chain.from_iterable(range(s["start"], s["end"]) for s in spans)) == list(
        range(600, 1500)
    )
    assert sum(s["elapsed"] for s in spans) == 900
    for s, (a, b) in zip(spans[1:-1], pairwise(anchors), strict=True):
        assert s["elapsed"] == batches[b]["at"] - batches[a]["at"]
        assert s["received"] == list(range(a + 1, b + 1))


@pytest.mark.parametrize("clock", ["farm", "all"])
def test_rebuild_batches_from_the_unfiltered_event_stream(clock):
    events = x.example()[2]
    ledger = first()["ledger"]
    expected = [
        e
        for e in events
        if e["log_type"] == "GOLD" and e["value"] > 0 and e["target_name"] == "fake-0"
    ]
    groups = [list(v) for _, v in groupby(expected, lambda e: e["tick"])]
    for group, batch in zip(groups, ledger["batches"], strict=True):
        assert batch["at"] == group[0]["t"]
        assert sum(e["value"] for e in group) == sum(batch["gold"].values())
        assert [ledger["payments"][i]["gold"] for i in batch["ids"]] == [e["value"] for e in group]
        assert batch["farm"] == sum(e["value"] for e in group if e["gold_reason"] in (13, 14))
    marks = [
        i
        for i, g in enumerate(groups)
        if clock == "all" or any(e["gold_reason"] in (13, 14) for e in g)
    ]
    spans = first()["clocks"][clock]["spans"]
    _check(spans, marks, ledger["batches"])
    assert sum(p["gold"] for p in ledger["payments"]) == sum(e["value"] for e in expected)
    assert (
        sum(s["elapsed"] for s in spans[1:-1])
        == groups[marks[-1]][0]["t"] - groups[marks[0]][0]["t"]
    )


def test_same_tick_different_reason_same_second_different_batch():
    b = [b for b in first()["ledger"]["batches"] if b["at"] == 695]
    assert [r["batch"] for r in b] == [1, 2]
    assert b[0]["gold"] == {"neutral": 43, "other": 7}
    assert b[0]["farm"] == b[0]["linked"] == 43
    assert b[1]["gold"] == {"neutral": 15}
    assert gap(695, 695)["budget"] == {}
    assert gap(695, 695)["closing"] == "prior"
    assert (
        gap(658, 670)["received"]
        == gap(658, 662, "all")["received"] + gap(662, 670, "all")["received"]
    )
    assert gap(662, 670, "all")["audit"]["status"] == "other"
    assert gap(658, 662, "all")["closing"] == "other"


def test_delayed_receipt_cannot_create_another_recovery():
    a = gap(695, 703)
    assert a["audit"]["hit"] == a["audit"]["first"] == 701
    assert gap(703, 704)["closing"] == "prior"
    assert gap(1480, 1499)["closing"] == "uncertain"
    assert first()["rows"][-1]["balance"] == "truncated"


def test_random_sparse_and_dense_partitions_without_a_sentinel_payment():
    rng = Random(581)
    for _ in range(240):
        ticks = sorted(rng.sample(range(600 * 30, 1500 * 30), rng.randint(0, 400)))
        batches = [dict(at=u // 30, farm=rng.choice([0, 0, 1, 5])) for u in ticks]
        for clock in ("farm", "all"):
            anchors = [i for i, b in enumerate(batches) if b["farm"] or clock == "all"]
            spans = list(partitions(dict(batches=batches), clock))
            _check(spans, anchors, batches)
            if not anchors:
                assert spans[0]["elapsed"] == 900


@pytest.mark.parametrize(
    "events",
    [
        [],
        [x.road._earn(637, 1, 13, 31)],
        [x.road._earn(600, 0, 9, 11)],
        [x.road._earn(1499, 0, 13, 18)],
        [x.road._earn(600, 0, 14, 22)],
        [x.road._earn(1170, 0, 9, 0), x.road._earn(1171, 0, 9, -4)],
    ],
)
def test_empty_or_single_receipt_no_artificial_full_gap(events):
    h, f, _ = x.example()
    w = world((h, f, events))
    ledger = book(w.track, events)
    data = account(w.track, observe(w, Links()), ledger)
    for c in data["clocks"].values():
        assert not c["summary"]["all"]["count"]
        assert c["summary"]["all"]["median"] is None
        assert c["summary"]["longest"] is None
        assert c["summary"]["edges"] == 900 and not c["summary"]["review"]
    if not events or events[0]["value"] <= 0 or events[0]["target_name"] != "fake-0":
        assert ledger["batches"] == []


def test_pre_hit_pre_tick_damage_does_not_pay_for_a_future_hit():
    h, f, e = x.example()
    for r in e:
        if r["t"] == 603 and r["log_type"] == "DAMAGE":
            r["tick"] += 8
    e.sort(key=lambda p: p["tick"])
    w = world((h, f, e))
    ledger = book(w.track, e)
    p = ledger["payments"][0]
    assert p["status"] == "linked" and p["damage"] is None
    assert ledger["batches"][0]["farm"] == 33 and not ledger["batches"][0]["secure"]


def test_counter_disagreement_in_the_interior_of_a_gap_is_not_free_time():
    h, f, e = x.example()
    for t in range(781, 1500):
        f[t]["heroes"]["fake-0"]["counters"]["neutral"] += 12
    w = world((h, f, e))
    ledger = book(w.track, e)
    data = account(w.track, observe(w, Links()), ledger)
    s = next(a for a in data["clocks"]["farm"]["spans"] if a["start"] == 768)
    assert "balance" in s["audit"]["reasons"]
    assert "tower" in s["budget"] and not s["audit"]["blocks"]
    assert ledger["gold"] == first()["ledger"]["gold"]


def test_foreign_packets_and_invalid_recipients_never_inflate_the_carry():
    h, f, e = x.example()
    e.extend(
        [
            x.road._earn(635, 3, 13, 100),
            dict(x.road._earn(635, 0, 13, 100), target_team=3),
            dict(x.road._earn(636, 0, 13, 88), target_is_illusion=True),
            dict(x.road._earn(637, 0, 13, 90), target_is_hero=False),
        ]
    )
    e.sort(key=lambda p: p["tick"])
    ledger = book(world((h, f, e)).track, e)
    assert ledger["gold"] == first()["ledger"]["gold"]
    assert not any(p["paid"] in (635, 636, 637) for p in ledger["payments"])
    assert balance(ledger)[635] != "balanced"


def test_verify_all_account_windows_are_half_open_and_pinned_once():
    ledger = first()["ledger"]
    states = balance(ledger)
    assert Counter(states.values()) == {"balanced": 899, "truncated": 1}
    with pytest.raises(ValueError, match="Overlapping"):
        balance(dict(windows=[*ledger["windows"], ledger["windows"][-1]]))
    with pytest.raises(ValueError, match="Incomplete"):
        balance(dict(windows=ledger["windows"][:-1]))
    with pytest.raises(ValueError):
        list(partitions(ledger, "estimated"))
