"""Negative cases for two independently frozen reports, using invented facts only."""

from collections import Counter
from copy import deepcopy

import pytest
from carry_focus_lab import choice, pair, team

from dota_items.data.carry_focus import lead_in, review
from dota_items.data.carry_focus_audit import audit
from dota_items.data.carry_focus_choices import Fork, crossroads
from dota_items.data.carry_focus_trail import follow, receipts


@pytest.mark.parametrize(
    "field",
    [
        "version",
        "identity",
        "role",
        "observer",
        "window",
        "clock",
        "missing",
        "activity",
        "work",
        "duplicate",
        "early",
        "amount",
        "account",
        "counter",
        "proof",
        "clock_type",
        "same",
        "id",
        "group",
        "counterpart",
        "coverage",
        "cash",
        "advice",
        "case",
        "facts",
        "variant",
        "choice",
        "shift",
        "reach",
        "stop",
        "warning",
        "review",
        "reasons",
        "tail",
    ],
)
def test_crossed_clocks_missing_evidence_and_silent_drift_are_rejected(field):
    a, b = deepcopy(pair("recovery"))
    t = a["teams"][0]["timeline"]
    ledger = t["ledger"]
    cash = ledger["payments"][0]
    c = b["teams"][0]["cases"][0]
    p = c["pauses"][5]
    step = c["actual"]["trace"][5]
    s = t["clocks"]["farm"]["spans"][0]
    match field:
        case "version":
            a["version"] = True
        case "identity":
            a["teams"][0]["role"]["gap"] = 0
        case "role":
            for x in a, b:
                x["teams"][0]["role"]["candidates"] = 1
        case "observer":
            a["teams"].reverse()
        case "window":
            b["stop"] += 1
        case "clock":
            t["rows"][0]["at"] += 1
        case "missing":
            t["rows"].pop()
        case "activity":
            t["rows"][0]["primary"] = "fake"
        case "work":
            t["rows"][0]["work"] = ["creep"]
        case "duplicate":
            t["rows"][0]["pauses"] = [dict(stage="support", origin=600)] * 2
        case "early":
            t["rows"][0]["pauses"] = [dict(stage="relay", origin=601)]
        case "amount":
            cash["gold"] += 1
        case "account":
            ledger["windows"][0]["creep"]["packets"] += 2
        case "counter":
            ledger["windows"][0]["neutral"]["delta"] += 2
        case "proof":
            cash["damage"] = cash["paid"] + 1
        case "clock_type":
            s["closing"] = "uncertain"
        case "same":
            ledger["batches"][0]["batch"] = 0
        case "id":
            cash["id"] += 2
        case "group":
            ledger["batches"][0]["ids"].append(8)
        case "counterpart":
            ledger["gold"]["creep"] += 1
        case "coverage":
            s["elapsed"] += 1
        case "cash":
            s["received"] = []
        case "advice":
            step["advice"] = [dict(stage="fake", call="fake")]
        case "case":
            c["at"] += 1
        case "facts":
            p["view"]["options"]["creep"]["near"] += 2
        case "variant":
            p["choice"]["trials"][0]["margin"] = 500
        case "choice":
            p["choice"]["call"] = "tower"
        case "shift":
            step["at"] += 1
        case "reach":
            step["reach"]["creep"]["through"] = 1421
        case "stop":
            c["actual"]["end"] += 1
        case "warning":
            p["view"]["fog"] = True
        case "review":
            c["assessment"]["review_from"] -= 1
        case "reasons":
            c["assessment"]["counts"] = {}
        case "tail":
            c["assessment"]["scales"]["100"] += 1
    with pytest.raises(ValueError):
        audit(a, b)


def test_a_recovery_from_a_different_observation_does_not_supply_a_shortlist():
    with pytest.raises(ValueError):
        review(pair()[0], pair("recovery")[1])


def test_audit_counts_non_picks_and_never_converts_an_ambiguous_pause_to_a_saved_second():
    data = team("recovery")
    by_time = {c["at"]: c for c in data["contacts"]}
    assert sum(c["included"] is not None for c in data["contacts"]) == 3
    assert by_time[750]["flags"]["pressure"]
    assert by_time[750]["start"] is None
    assert by_time[1350]["status"] == "nearby" and by_time[1350]["included"] is None
    assert by_time[1470]["status"] == "gap" and by_time[1498]["status"] == "truncated"
    assert Counter(k for i in data["contacts"] for k in i["flags"]) == dict(
        pressure=2, vision=17, lost=1, multiple=1
    )
    assert any("multiple" in c["flags"] and c["start"] is None for c in by_time.values())


def _rows():
    return deepcopy(pair()[0]["teams"][0]["timeline"]["rows"])


def test_preceding_resource_change_cannot_cross_a_break_or_see_this_seconds_action():
    rows = _rows()
    actions = lead_in(rows, 660)
    assert actions == [dict(at=652, work=["creep"]), dict(at=658, work=["neutral"])]
    rows[60]["work"] = ["creep"]
    assert lead_in(rows[:60], 660) == actions == lead_in(rows, 660)
    rows[55]["cut"] = "identity"
    assert lead_in(rows, 660) == actions[1:]
    rows[59]["death"] = True
    assert not lead_in(rows, 660)


def test_unwitnessed_stationary_receiver_is_not_a_support_decision():
    rows = _rows()
    f = Fork(**choice(642)["question"])
    rows[43]["marks"] = ["joined"]
    rows[44]["outgoing"] = 0
    rows[44]["incoming"] = 1
    rows[45]["cut"] = "gap"
    assert follow(f, rows) is None


@pytest.mark.parametrize("cut", ["life", "identity", "jump", "gap"])
def test_a_break_closes_both_the_path_and_payment_before_the_new_second(cut):
    rows = _rows()
    rows[51]["cut"] = cut
    f = Fork(**choice(642)["question"])
    path = follow(f, rows)
    assert path["end"] == 651 and path["stop"] == cut and path["hit"] is None
    assert not receipts(pair()[0]["teams"][0]["timeline"]["ledger"], 642, path, 1500)["batches"]


def test_recovery_does_not_borrow_a_hit_after_a_new_support_signal():
    rows = deepcopy(pair("recovery")[0]["teams"][0]["timeline"]["rows"])
    case = next(c for c in pair("recovery")[1]["teams"][0]["cases"] if c["at"] == 870)
    f = Fork(**choice(876, "recovery")["question"])
    assert follow(f, rows, case)["hit"] == 881
    rows[278]["pauses"].append(dict(stage="support", origin=878))
    assert follow(f, rows, case) is None


def test_uncertain_tp_is_not_linked_by_a_jump_or_by_somebody_else_catching_the_lane():
    rows = _rows()
    f = Fork(**choice(660)["question"])
    rows[65]["marks"] = ["other_hit"]
    assert rows[65]["cut"] == "jump" and follow(f, rows) is None
    rows[65]["marks"] = ["landed"]
    rows[61]["death"] = True
    assert follow(f, rows) is None


def test_another_job_stops_the_original_observation_before_its_money():
    rows = _rows()
    rows[52]["pauses"].append(dict(stage="support", origin=652))
    path = follow(Fork(**choice(642)["question"]), rows)
    assert path["stop"] == "new_task" and path["end"] == 652
    assert path["hit"] is None


def test_batches_with_identical_timestamps_have_no_implicit_order_inside_one_packet():
    payments = []
    batches = []

    def add(at, lines):
        ids = []
        for kind, hit in lines:
            ids.append(len(payments))
            payments.append(dict(kind=kind, gold=10, status="linked", contact=hit, damage=hit))
        batches.append(dict(at=at, ids=ids, batch=len(batches) + 1, farm=10))

    add(700, [("creep", 699)])
    add(700, [("other", None), ("creep", 700), ("creep", 700)])
    add(701, [("creep", 701)])
    ledger = dict(payments=payments, batches=batches)
    path = dict(hit=700, resume=701, end=720)
    m = receipts(ledger, 700, path, 750)
    assert (m["first"], m["farm"], m["link"], m["resumed"]) == (0, 0, 1, 2)
    assert [[v["proof"] for v in b["lines"]] for b in m["batches"]] == [
        ["earlier"],
        ["other", "first", "first"],
        ["resumed"],
    ]
    assert receipts(ledger, 700, path, 701)["resumed"] is None


@pytest.mark.parametrize("missing", ["foes", "fog", "defend", "home", "hp", "line", "wild"])
def test_crowded_crossroads_require_a_new_safe_view_and_remain_a_question(missing):
    scene = dict(foes=0, fog=False, defend=0, home=False, hp=65, line=1, wild=2)
    assert crossroads(652, scene, dict(scene, wild=0)).call == "inspect"
    assert crossroads(652, scene, scene) is None
    scene[missing] = 0 if scene[missing] else 1
    assert crossroads(652, scene, None) is None
