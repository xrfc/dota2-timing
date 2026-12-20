"""Independent scoring challenges. Mutations never change the frozen fixtures."""

from copy import deepcopy
from dataclasses import replace

import pytest

from dota_items.contracts.decision_match import PRIMARY, clock
from dota_items.data.decision_match.scoring import blind_metrics, primary, rank
from dota_items.workflow import decision_match
from dota_items.workflow.decision_match import audit as decision_match_audit
from dota_items.workflow.decision_match import world as world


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


def seal_for(item, window, events):
    return next(
        e["id"]
        for e in events
        if e["kind"] == "close"
        and e["index"] == item["index"]
        and e["occurred"][0] == item["second"] + window["span"]
    )


def rejected(row, kind):
    with pytest.raises(ValueError):
        check(row)
    assert all(c["kind"] != kind for c in rank([row])["clips"])


@pytest.mark.parametrize("milestone", ["enter", "clear", "return", "next_wave"])
@pytest.mark.parametrize("claimed", ["no", "unknown"])
def test_a_contradictory_checkpoint_cannot_erase_a_completed_round_trip(cases, milestone, claimed):
    affected = 0
    for original in cases:
        if original[0]["item"]["topic"] != "exit":
            continue
        p, _, o = row = deepcopy(original)
        window, catch = primary(p, o)
        if catch["status"] != "yes":
            continue
        seal = seal_for(p["item"], window, o["events"])
        window["goals"][milestone].update(status=claimed, refs=[seal] if claimed == "no" else [])
        catch.update(status="no", refs=[seal])
        rejected(row, "catch")
        affected += 1
    assert affected == 8


@pytest.mark.parametrize("second", [715, 716])
def test_positive_trip_needs_each_position_through_the_receipt(cases, second):
    p, _, o = case(cases, second)
    _, proof = primary(p, o)
    receipt = next(e for e in o["events"] if e["id"] == proof["refs"][-1])
    for t in range(second + 1, receipt["occurred"][0] + 1):
        row = case(cases, second)
        events = row[2]["events"]
        point = next(e for e in events if e["kind"] == "position" and e["occurred"][0] == t)
        events.remove(point)
        rejected(row, "catch")


@pytest.mark.parametrize("kind", ["return", "camp", "wave", "victim", "speed", "late_member"])
def test_intermediate_observations_must_still_support_the_receipts(cases, kind):
    p, _, o = row = case(cases, 715)
    w, proof = primary(p, o)
    by_id = {e["id"]: e for e in o["events"]}
    positions = {e["occurred"][0]: e for e in by_id.values() if e["kind"] == "position"}
    member, income = proof["refs"][-2:]
    if kind == "return":
        w["goals"]["return"]["refs"][-1] = positions[725]["id"]
    elif kind == "camp":
        positions[721]["xy"] = p["state"]["sites"]["lane"]
    elif kind == "wave":
        event = next(e for e in o["events"] if e["kind"] == "next" and e["occurred"][0] == 733)
        o["events"].remove(event)
    elif kind == "victim":
        event = next(e for e in o["events"] if e["kind"] == "neutral" and e["occurred"][0] == 720)
        event["target"][1] += 1
    elif kind == "speed":
        positions[717]["xy"] = p["state"]["sites"]["home"]
    else:
        by_id[member]["occurred"] = list(clock(by_id[income]["occurred"][0], 20))
        by_id[member]["received"] = by_id[member]["known"] = by_id[member]["occurred"]
    rejected(row, "catch")


@pytest.mark.parametrize("second", [1140, 1141])
def test_later_sighting_cannot_hide_an_earlier_arrival_and_fight(monkeypatch, second):
    book = decision_match.MatchBook()

    def results(start):
        rows = world.results(start)
        if start.index != 5:
            return rows
        arrival = next(e for e in rows if e.kind == "arrive")
        t = clock(1152)
        return (*rows, replace(arrival, ordinal=775, occurred=t, received=t, known=t))

    monkeypatch.setattr(book, "_read_results", results)
    p, _, o = row = case(book.witnesses(book.freeze(401)), second)
    assert check(row)["scheduled"] == 1
    w, proof = primary(p, o)
    assert proof["status"] == "yes"
    late = next(e["id"] for e in o["events"] if e["id"].endswith(".0775"))
    w["goals"]["arrive"]["refs"][-1] = late
    proof.update(status="no", refs=[late, seal_for(p["item"], w, o["events"])])
    rejected(row, "participate")


def test_negative_participation_requires_a_feasible_arrival(cases):
    row = deepcopy(
        next(
            case
            for case in cases
            if (case[0]["item"]["match_id"], case[0]["item"]["second"]) == (406, 1140)
        )
    )
    p, a, o = row
    w, proof = primary(p, o)
    assert proof["status"] == "no"
    assert w["goals"]["arrive"]["status"] == "yes"
    walk = next(e for e in a["events"] if e["kind"] == "walk")
    walk["xy"] = p["state"]["sites"]["tower"]
    rejected(row, "participate")


@pytest.mark.parametrize("second", [41, 42])
def test_closed_miss_requires_one_impact_per_release(cases, second):
    row = deepcopy(
        next(
            r for r in cases if (r[0]["item"]["match_id"], r[0]["item"]["second"]) == (410, second)
        )
    )
    p, _, o = row
    assert primary(p, o)[1]["status"] == "no"
    assert check(row)["scheduled"] == 1
    impact = next(e for e in o["events"] if e["kind"] == "impact")
    o["events"].append(dict(impact, id=impact["id"][:-4] + "0767"))
    rejected(row, "credit")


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
        seal = seal_for(item, window, o["events"])
        verdict.update(status="no", refs=[seal])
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
