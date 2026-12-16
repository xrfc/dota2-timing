"""Independent scoring challenges. Mutations never change the frozen fixtures."""

from copy import deepcopy
from dataclasses import replace

import pytest

from dota_items.contracts.decision_match import PRIMARY, clock
from dota_items.data.decision_match_ranking import primary, rank
from dota_items.data.decision_match_scores import blind_metrics
from dota_items.workflow import decision_match, decision_match_audit
from dota_items.workflow import decision_match_world as world


@pytest.fixture(scope="module")
def cases():
    book = decision_match.MatchBook()
    return book.witnesses(book.freeze())


def case(cases, second):
    return deepcopy(next(row for row in cases if row[0]["item"]["second"] == second))


def check(row):
    return blind_metrics([deepcopy(row[0])], [row])


def test_first_reported_arrival_can_be_too_early_to_prove_participation(monkeypatch):
    book = decision_match.MatchBook()

    def results(start):
        rows = world.results(start)
        if start.index != 5:
            return rows
        e = next(e for e in rows if e.kind == "arrive")
        t = clock(1143)
        return (replace(e, ordinal=777, occurred=t, received=t, known=t), *rows)

    monkeypatch.setattr(book, "_read_results", results)
    rows = book.witnesses(book.freeze(401))
    assert blind_metrics([p for p, _, _ in rows], rows)["scheduled"] == 16
    for p, _, o in rows:
        if p["item"]["index"] == 5:
            answer = primary(p, o)[1]
            assert answer["status"] == "yes"
            assert not answer["refs"][0].endswith(".0777")


def test_every_single_inverted_primary_is_rejected(cases):
    inverted = 0
    for original in cases:
        p, a, o = row = deepcopy(original)
        _, verdict = primary(p, o)
        if verdict["status"] not in ("yes", "no"):
            continue
        assert check(row)["scheduled"] == 1
        verdict["status"] = {"yes": "no", "no": "yes"}[verdict["status"]]
        with pytest.raises(ValueError):
            check(row)
        assert PRIMARY[p["item"]["topic"]][0] not in {r["kind"] for r in rank([row])["clips"]}
        inverted += 1
    assert inverted == 122


def test_a_seal_cannot_erase_an_observed_success(cases):
    attempts = 0
    for original in cases:
        p, a, o = row = deepcopy(original)
        window, verdict = primary(p, o)
        if verdict["status"] != "yes" or not window["complete"]:
            continue
        item = p["item"]
        seal = next(
            e
            for e in o["events"]
            if e["kind"] == "close"
            and e["index"] == item["index"]
            and e["occurred"][0] == item["second"] + window["span"]
        )
        verdict.update(status="no", refs=[seal["id"]])
        with pytest.raises(ValueError):
            check(row)
        assert PRIMARY[item["topic"]][0] not in {r["kind"] for r in rank([row])["clips"]}
        attempts += 1
    assert attempts == 80


def test_every_positive_primary_needs_its_full_chain(cases):
    for second in (18, 41, 46, 715, 1140, 2290):
        p, _, o = row = case(cases, second)
        _, v = primary(p, o)
        original = v["refs"]
        assert len(original) >= 2
        for removed in original:
            v["refs"] = [x for x in original if x != removed]
            with pytest.raises(ValueError):
                check(row)


@pytest.mark.parametrize("second,position", [(18, "station"), (46, "position")])
@pytest.mark.parametrize("distance,expected", [(499, "yes"), (500, "yes"), (501, "no")])
def test_position_must_witness_the_claim_in_each_window(
    cases, second, position, distance, expected
):
    p, _, o = row = case(cases, second)
    goal = PRIMARY[p["item"]["topic"]][0]
    events = {e["kind"]: e for e in o["events"] if e["index"] == p["item"]["index"]}
    x, y = events["opposing"]["xy"]
    events[position]["xy"] = [x + distance, y]
    measured = [w["goals"][goal] for w in o["windows"] if w["goals"][goal]["status"] == "yes"]
    for answer in measured:
        answer["status"] = expected
    assert check(row)["scheduled"] == 1
    for answer in measured:
        answer["status"] = "yes" if expected == "no" else "no"
        with pytest.raises(ValueError):
            check(row)
        answer["status"] = expected


@pytest.mark.parametrize(
    "second,change", [(18, "endpoint"), (46, "seal"), (41, "release"), (41, "alive")]
)
def test_same_life_terminal_or_amount_is_insufficient(cases, second, change):
    p, _, o = row = case(cases, second)
    window, verdict = primary(p, o)
    if change == "endpoint":
        verdict["refs"] = verdict["refs"][-1:]
    elif change == "seal":
        close = next(
            e
            for e in o["events"]
            if e["kind"] == "close" and e["index"] == 2 and e["occurred"][0] == 76
        )
        verdict.update(status="no", refs=[close["id"]])
    elif change == "release":
        verdict["refs"].pop(0)
    else:
        window["goals"]["alive"]["status"] = "no"
    with pytest.raises(ValueError):
        check(row)


def test_wrong_verdict_from_producer_stops_before_reference_read(monkeypatch):
    produce = decision_match.windows
    locked = decision_match_audit._locked

    def altered(s, *args):
        report = produce(s, *args)
        if (s.player.match_id, s.second) == (401, 18):
            report[2]["goals"]["contact"]["status"] = "no"
        return report

    def register(kind):
        assert kind == "plan", "Unverified trial reached the checklist"
        return locked(kind)

    monkeypatch.setattr(decision_match, "windows", altered)
    monkeypatch.setattr(decision_match_audit, "_locked", register)
    with pytest.raises(ValueError):
        decision_match_audit.match_audit()
