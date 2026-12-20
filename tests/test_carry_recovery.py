"""Denominators, coverage and the difference between a pause and a receipt."""

from collections import Counter

import pytest
from carry_recovery_lab import case, sample, x

from dota_items.data.carry_recovery import _summary
from dota_items.data.carry_recovery_trail import starts


@pytest.mark.parametrize("prior", [False, True])
def test_every_contact_and_following_second_reconcile_to_the_pace_clock(prior):
    w, clock, data, by_time = sample(prior)
    side, missing = data["teams"]
    assert side["role"]["status"] == "qualified"
    assert missing["summary"] is None and missing["cases"] == []
    rows = {r["at"]: r for r in clock["rows"]}
    assert sorted(by_time) == [r["at"] for r in rows.values() if r["local"]]
    first = last = None
    payments = []
    budget = Counter()
    observed = []
    n = acted = hits = linked = paid_all = 0
    for t, c in by_time.items():
        if "contact" in rows[t]["marks"]:
            n += 1
        assert n == c["bout"] and c["at"] == t
        if c["involvement"] == "acted" and first != n:
            acted += 1
            first = n
        actual = c["actual"]
        assert t < actual["end"] <= min(t + 31, 1500)
        if last:
            assert last <= t + 1
        last = actual["end"]
        receipts = actual["money"]["items"]
        numbers = [b["number"] for b in receipts]
        source = clock["ledger"]
        assert numbers == [i for i, b in enumerate(source["batches"]) if t < b["at"] < last]
        for b in receipts:
            ids = source["batches"][b["number"]]["ids"]
            assert [line["gold"] for line in b["lines"]] == [
                source["payments"][i]["gold"] for i in ids
            ]
        payments.extend(numbers)
        trace = actual["trace"]
        assert len(trace) == len(c["pauses"]) <= 30
        assert [r["at"] for r in trace] == list(range(t + 1, t + 1 + len(trace)))
        assert len(c["assessment"]["reasons"]) == len(trace) - int(actual["hit"] is not None)
        for r, p in zip(trace, c["pauses"], strict=True):
            u = r["at"]
            assert p["view"]["at"] == u and p["view"]["since"] == u - t - 1
            assert w.track.continuous(t, u)
            observed.append(u)
            assert rows[u]["primary"] == r["activity"]
            if u == actual["hit"]:
                assert r["work"] and u == trace[-1]["at"]
                hits += 1
            else:
                assert not r["work"]
                budget[r["activity"]] += 1
        linked += actual["money"]["first_link"] is not None
        paid_all += actual["money"]["first_farm"] is not None
    assert paid_all >= linked
    assert sorted(set(observed)) == observed and sorted(set(payments)) == payments
    info = side["summary"]
    assert (n, acted, linked, hits) == (
        info["bouts"],
        info["participated"],
        info["with_receipt"],
        info["first_hits"],
    )
    assert len(payments) == info["batches"]
    assert len(observed) == sum(budget.values()) + hits == info["pauses"]
    assert dict(budget) == info["seconds"]


def test_prior_clue_shrinks_when_checking_both_sides_of_the_step():
    c = case(644, True)
    a = c["assessment"]
    assert a["status"] == "uncertain" and a["tail"] == 0
    assert a["first"] == 650 and a["previous"] == dict(at=649, seconds=3)
    assert a["reasons"][-3:] == ["hold", "possible", "moving"]
    assert c["actual"]["trace"][-1]["step"] == 367
    assert c["actual"]["hit"] == 652
    assert c["actual"]["money"]["items"][0]["farm"] == 42
    assert c["actual"]["money"]["items"][1]["lines"][0]["proof"] == "later"
    assert case(806, True)["assessment"]["status"] == "early"
    assert case(918, True)["actual"]["stop"] == "death"
    assert case(918, True)["pauses"] == []
    previous = sample(True)[2]["teams"][0]["summary"]
    assert (previous["contacts"], previous["bouts"], previous["picks"]) == (8, 3, [])


def test_no_need_to_have_a_previous_or_next_receipt_to_enter_review():
    paid, free = (case(s) for s in (x.PAID, x.UNPAID))
    assert paid["actual"]["money"]["previous"] is None
    assert paid["actual"]["money"]["first_link"] == 0
    assert free["actual"]["money"]["items"] == []
    for c in (paid, free):
        a = c["assessment"]
        assert a["review_from"] == c["at"] + 6 and a["tail"] == 5
        assert c["actual"]["hit"] == c["at"] + 11
    for p, q in zip(paid["pauses"], free["pauses"], strict=True):
        assert p["choice"] == q["choice"]
        assert dict(p["view"], at=q["view"]["at"]) == q["view"]
    picks = sample()[2]["teams"][0]
    assert [picks["cases"][i]["at"] for i in picks["summary"]["picks"]] == [
        x.PAID,
        x.UNPAID,
        x.DEFEND,
    ]


def test_old_six_second_screen_cannot_ignore_a_teammate_who_moved_out():
    c = case(x.ESCORT)
    assert c["assessment"]["previous"] == dict(at=x.ESCORT + 5, seconds=6)
    assert c["assessment"]["review_from"] is None
    assert c["actual"]["money"]["first_link"] == 0
    assert c["assessment"]["status"] == "caution"


def test_hit_credit_does_not_propagate_back_through_another_action():
    c = case(x.LATER)
    m = c["actual"]["money"]
    assert m["first_link"] is None
    assert m["first_farm"] == 1
    assert [p["proof"] for b in m["items"] for p in b["lines"]] == ["other", "later"]
    assert c["assessment"]["tail"] == 5


def test_incomplete_observation_does_not_exclude_case_or_borrow_next_hit():
    c = case(x.MISSING)
    assert c["assessment"]["status"] == "gap" and c["actual"]["end"] == x.MISSING + 8
    assert c["actual"]["hit"] is None and not c["actual"]["money"]["items"]
    assert c["assessment"]["first"] == x.MISSING + 6 and not c["assessment"]["tail"]
    end = case(x.END)
    assert end["actual"]["stop"] == "truncated" and end["actual"]["end"] == 1500
    assert len(end["pauses"]) == 1


def test_only_active_participation_can_enter_the_shortlist():
    by = case(x.BYSTANDER)
    assert by["involvement"] == "nearby"
    assert by["assessment"]["tail"] == 5 and by["assessment"]["review_from"] is None
    assert case(x.AGAIN + 6)["involvement"] == "attacked"
    assert case(x.AGAIN)["actual"]["stop"] == "renewed"
    assert case(x.AGAIN)["pauses"][-1]["choice"]["reason"] == "enemy"
    assert case(x.AGAIN)["actual"]["trace"][-1]["local"] == 1
    assert case(x.AGAIN + 6)["bout"] == case(x.AGAIN)["bout"] + 1
    assert [case(t, True)["involvement"] for t in (799, 800, 801, 804)] == [
        "nearby",
        "attacked",
        "acted",
        "acted",
    ]


def test_missing_or_duplicated_coverage_is_rejected():
    _, t, r, _ = sample()
    cases = r["teams"][0]["cases"]
    with pytest.raises(ValueError, match="Missing"):
        _summary(t, cases[:-1])
    with pytest.raises(ValueError, match="Repeated"):
        _summary(t, [cases[0], *cases[:-1]])
    with pytest.raises(ValueError, match="Missing original"):
        list(starts(dict(rows=[dict(t["rows"][x.PAID - 600], marks=[])])))
