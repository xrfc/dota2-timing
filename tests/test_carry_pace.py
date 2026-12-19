"""The point is to distinguish switching tasks, clearing slowly and missing evidence."""

from collections import Counter
from copy import deepcopy

import pytest
from carry_pace_lab import exercise, first, gap, row

from dota_items.data.carry_pace import review
from dota_items.data.carry_pace_activity import activity
from dota_items.data.carry_pace_intervals import account
from dota_items.workflow.carry_defense_examples import example as defense


def test_original_role_filter_keeps_both_teams_and_every_second():
    a, b = exercise()["teams"]
    assert a["role"]["status"] == "qualified"
    assert a["role"]["gap"] == 25 and a["role"]["available_at"] == 900
    assert b["role"]["status"] == "small_gap" and b["timeline"] is None
    t = first()
    assert [s["at"] for s in t["rows"]] == list(range(600, 1500))
    assert t["total"]["balanced"] == 899 and t["total"]["located"] == 869
    assert t["coverage"] == dict(alerts=2, arrivals=2, routes=2, rotations=17, splits=1, defenses=1)
    assert t["total"]["batches"] == 52
    assert t["total"]["farm"] == 1667 and t["total"]["linked"] == 1610


def test_a_single_sequence_from_a_call_to_a_new_payment():
    assert row(642)["pauses"][0]["stage"] == "support"
    assert "joined" in row(643)["marks"]
    assert row(644)["outgoing"] and "last" in row(644)["marks"]
    assert "quiet" in row(650)["marks"] and not row(649)["local"]
    assert ("route", "creep") in [(p["stage"], p["call"]) for p in row(650)["pauses"]]
    assert row(652)["work"] == ["creep"]
    assert row(658)["work"] == ["neutral"]
    assert {"area", "switch", "rotation"} <= set(row(658)["marks"])
    assert row(659)["pauses"][-1]["call"] == "split"
    assert [p["stage"] for p in row(660)["pauses"]] == ["exit", "route", "relay", "defense"]
    assert row(660)["pauses"][-1]["call"] == "tp"
    assert "cast" in row(660)["marks"] and "landed" in row(665)["marks"]
    assert row(665)["cut"] == "jump" and row(665)["step"] is None
    assert "arrive" in row(667)["marks"] and "defended" in row(670)["marks"]
    support = gap(638, 652)["audit"]["blocks"][0]
    assert support["pivot"] == dict(at=642, stage="support", kind="support")
    assert (support["seconds"], support["resume"], support["until"]) == (2, 652, 9)
    assert gap(652, 658)["budget"] == dict(walk=5, neutral=1)
    defense = gap(658, 670)
    assert defense["budget"]["tp"] == 5
    assert defense["budget"]["return"] == 2
    assert defense["audit"]["blocks"][0]["pivot"] == dict(at=660, stage="defense", kind="tp")
    assert defense["elapsed"] == 12 and sum(defense["budget"].values()) == 12


def test_same_elapsed_different_reasons_and_no_false_loss():
    fight = gap(791, 811)
    active = gap(880, 900)
    assert fight["elapsed"] == active["elapsed"] == 20
    assert fight["audit"]["status"] == "task"
    b = fight["audit"]["blocks"][0]
    assert b["jobs"] == {"attacked": [800, 804], "fight": [801, 803, 806]}
    assert b["last"] == 806 and b["seconds"] == 5 and b["resume"] == 811
    assert "quiet" in row(812)["marks"]  # Work had already resumed before quiet.
    assert active["audit"]["status"] == "working"
    assert active["budget"] == {"creep": 20}
    assert active["audit"]["first"] == 881 and active["audit"]["hit"] == 900


def test_the_longest_is_not_the_top_decision():
    f = first()["clocks"]["farm"]
    summary = f["summary"]
    assert summary["all"] == dict(count=51, seconds=896, median=20, longest=47, zero=1)
    assert summary["located"]["count"] == 43
    assert summary["switched"]["count"] == 5 and summary["switched"]["seconds"] == 104
    assert summary["jobs"] == dict(support=1, fight=4, attacked=2, tp=7, tower=3, refill=20)
    assert summary["all"]["seconds"] + summary["edges"] == 900
    assert f["spans"][summary["longest"]] == gap(917, 964)
    assert [p["at"] for p in summary["review"]] == [827, 660, 800]
    assert len({p["index"] for p in summary["review"]}) == 3
    assert summary["longest"] not in [p["index"] for p in summary["review"]]


@pytest.mark.parametrize(
    ("a", "b", "status", "cause"),
    [
        (695, 695, "same", "same_second"),
        (703, 704, "unproven", "prior"),
        (917, 964, "broken", "life"),
        (978, 1000, "broken", "gap"),
        (1000, 1015, "unproven", "uncertain"),
        (1015, 1030, "unproven", "left"),
        (1070, 1100, "broken", "jump"),
        (1480, 1499, "unproven", "balance"),
    ],
)
def test_evidence_limits_never_hide_an_interval(a, b, status, cause):
    r = gap(a, b)
    assert r["elapsed"] == b - a
    assert r["audit"]["status"] == status
    assert cause in r["audit"]["reasons"]
    assert not r["audit"]["blocks"]


def test_recovery_and_respawn_are_not_interchangeable():
    v, home = first()["visits"]
    assert v["kind"] == "refill" and v["arrival"] == "continuous"
    assert home["kind"] == "respawn" and home["death_confirmed"]
    assert gap(822, 856)["budget"]["refill"] == 20
    assert gap(917, 964)["budget"]["dead"] == 27 and gap(917, 964)["budget"]["respawn"] == 7
    assert "refill" not in gap(917, 964)["budget"]


def test_wait_loop_and_slow_movement_are_distinct():
    assert gap(720, 742)["audit"]["loop"]["turn"] == 733
    assert gap(742, 753)["budget"]["wait"] == 4
    assert [r["at"] for r in first()["rows"] if "wave_wait" in r["marks"]] == list(range(747, 751))
    assert gap(1040, 1070)["budget"]["small"] == 25
    t = first()
    for k, v in t["scales"].items():
        assert sum(v.values()) == 900
        assert v == Counter(activity(r, int(k)) for r in t["rows"])
    assert t["scales"]["100"] == t["total"]["budget"]
    assert t["scales"]["50"]["walk"] > t["scales"]["100"]["walk"]


def test_fixed_clock_has_no_boundary_leakage():
    periods = first()["periods"]
    assert [(p["start"], p["end"]) for p in periods] == [(600, 900), (900, 1200), (1200, 1500)]
    for p in periods:
        picked = [b for b in first()["ledger"]["batches"] if p["start"] <= b["at"] < p["end"]]
        assert sum(b["farm"] for b in picked) == p["farm"]
        assert p["per_minute"] == round(p["farm"] / 5, 1)
        assert sum(p["budget"].values()) == 300
        assert p["budget"] == Counter(row(t)["primary"] for t in range(p["start"], p["end"]))
    assert sum(p["farm"] for p in periods) == first()["total"]["farm"]


@pytest.mark.parametrize("bad", ["repeat", "missing", "alter"])
def test_reject_distorted_clock_or_unwitnessed_paid_action(bad):
    r = deepcopy(first()["rows"])
    if bad == "repeat":
        r.insert(1, r[0])
    elif bad == "missing":
        r.pop(10)
    else:
        r[3]["work"].clear()
    with pytest.raises(ValueError):
        account(None, r, first()["ledger"])


def test_prior_lesson_retains_resets_and_counts_an_observed_handoff_once():
    p = first(review(*defense()))
    assert p["coverage"]["defenses"] == 14
    assert p["total"]["marks"]["joined"] == 5
    assert p["total"]["marks"]["landed"] == 3
    assert p["total"]["marks"]["other_hit"] == 2
    assert p["total"]["marks"]["original_hit"] == 1
    assert p["total"]["marks"]["ally_hit"] == 3
    assert p["clocks"]["farm"]["summary"]["excluded"]["jump"] == 13
    assert sum(p["total"]["budget"].values()) == 900
