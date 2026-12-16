"""Known synthetic controls. The retrospective checklist never enters these tests."""

from copy import deepcopy
from itertools import product

import pytest

from dota_items.contracts.decision_match import clock
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_scores import (
    _Example,
    _score_picks,
    blind_metrics,
    score,
    total_scores,
)
from dota_items.workflow.decision_match import MatchBook


@pytest.fixture(scope="module")
def journey():
    book = MatchBook()
    frozen = book.freeze()
    rows = book.witnesses(frozen)
    return {(p["item"]["match_id"], p["item"]["second"]): [p, a, o] for p, a, o in rows}


def _starts(journey, *keys):
    return deepcopy([journey[k] for k in keys])


def _match(journey, match):
    return _starts(journey, *(k for k in journey if k[0] == match))


def _points(rows):
    return deepcopy([p for p, _, _ in rows])


def _event(layer, kind):
    return next(e for e in layer["events"] if e["kind"] == kind)


def _ratio(field, n, d):
    assert field == {"n": n, "d": d, "rate": round(n / d, 6) if d else None}


def test_all_scheduled_denominators_include_unselected_and_empty(journey):
    rows = list(journey.values())
    audit = blind_metrics(_points(rows), rows)
    assert audit["matches"] == 10
    assert audit["scheduled"] == 160
    assert audit["statuses"] == {"alive": 142, "missing": 16, "dead": 2}
    overlap = audit["overlap"]
    visible = [e for row in rows for layer in row[1:] for e in layer["events"]]
    assert overlap["projected_records"] == len(visible)
    assert overlap["distinct_records"] == len({e["id"] for e in visible}) < len(visible)
    for topic, n in (
        ("opening", 20),
        ("hit", 20),
        ("wave", 40),
        ("exit", 20),
        ("support", 40),
        ("siege", 20),
    ):
        assert audit["by_topic"][topic]["scheduled"] == n
        windows = audit["by_goal"][topic]
        assert set(windows) == {"6", "8", "20", "30"}
        for w in windows.values():
            assert w["complete"]["d"] == n
            for result in w["goals"].values():
                assert sum(result["outcomes"].values()) == n == result["assessable"]["d"]


def test_manual_blind_claims_including_abstentions_and_irresolvable_answers(journey):
    rows = _starts(
        journey, (401, 18), (402, 18), (405, 188), (403, 18), (408, 18), (409, 18), (408, 2290)
    )
    blind = blind_metrics(_points(rows), rows[::-1])["primary"]
    assert blind["forecasts"] == {"yes": 3, "no": 1, "unknown": 3}
    assert blind["outcomes"] == {"yes": 3, "no": 1, "unknown": 2, "conflict": 1}
    _ratio(blind["assessable"], 4, 7)
    _ratio(blind["answered"], 4, 7)
    _ratio(blind["accuracy"], 1, 3)
    _ratio(blind["always_yes"], 3, 4)
    _ratio(blind["always_yes_paired"], 2, 3)
    assert blind["false_yes"] == blind["false_no"] == 1
    assert blind["abstained_when_assessable"] == blind["unresolved_predictions"] == 1


def test_freeze_cannot_be_rewritten_after_disclosure(journey):
    rows = _starts(journey, (401, 18), (401, 19))
    frozen = _points(rows)
    for before, after in [
        (frozen[:1], rows),
        (frozen, rows[:1]),
        (frozen + frozen, rows),
        (frozen, rows + rows),
    ]:
        with pytest.raises(ValueError):
            blind_metrics(before, after)
    earlier = rank(rows)
    rows[0][0]["forecast"]["prediction"] = "no"
    assert rank(rows) == earlier
    with pytest.raises(ValueError):
        blind_metrics(frozen, rows)


def test_later_confirmation_only_in_the_second_six_second_slice(journey):
    rows = _starts(journey, (401, 41), (401, 42))
    a, b = [o["windows"][0] for _, _, o in rows]
    payment = _event(rows[0][2], "payment")
    assert payment["occurred"][0] == 45
    assert payment["received"][0] == 46
    assert payment["known"][1] > clock(47)[1]
    assert payment["known"][1] <= clock(48)[1]
    assert a["receipts"] == [] and a["cash"] is None
    assert b["receipts"] == [payment["id"]] and b["cash"] == 41
    audit = blind_metrics(_points(rows), rows)
    assert audit["overlap"]["pending_in_result_windows"]["6"] >= 1
    assert audit["by_goal"]["hit"]["6"]["goals"]["credit"]["outcomes"] == {
        "yes": 1,
        "unknown": 1,
        "no": 0,
        "conflict": 0,
    }
    a["goals"]["credit"] = b["goals"]["credit"]
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


@pytest.mark.parametrize("mutation", ["missing", "different", "receipt", "cash", "duplicate"])
def test_inconsistent_views_or_income(journey, mutation):
    rows = _starts(journey, (401, 41), (401, 42))
    o = rows[1][2]
    if mutation == "missing":
        o["events"].remove(_event(o, "damage"))
    elif mutation == "different":
        _event(o, "damage")["value"] += 1
    elif mutation == "receipt":
        o["windows"][0]["receipts"] *= 2
    elif mutation == "cash":
        o["windows"][0]["cash"] = 82
    else:
        o["events"].append(_event(o, "payment"))
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


@pytest.mark.parametrize("mutation", ["observer", "case", "key", "pause", "sequence", "outside"])
def test_wrong_source_clocks_or_deferred_projection(journey, mutation):
    rows = _starts(journey, (401, 1140))
    p, a, o = rows[0]
    event = _event(o, "arrive")
    if mutation == "observer":
        p["state"]["source"] = journey[402, 1140][0]["state"]["source"]
    elif mutation == "case":
        a["case_id"] = journey[401, 1141][1]["case_id"]
    elif mutation == "key":
        event["id"] = "401.128.5.1.9999"
    elif mutation == "pause":
        event["known"][2] -= 90
    elif mutation == "sequence":
        event["received"] = list(clock(1145))
    else:
        event["known"] = list(clock(1170, 1))
    with pytest.raises(ValueError):
        rank(rows)
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


def test_reappearance_is_only_a_witness_for_fountain(journey):
    rows = _starts(journey, (408, 715), (408, 716))
    audit = blind_metrics(_points(rows), rows)
    goals = audit["by_goal"]["exit"]["30"]["goals"]
    assert goals["fountain"]["outcomes"]["yes"] == 2
    assert goals["resupply"]["outcomes"]["yes"] == 0
    assert [r["kind"] for r in rank(rows)["clips"]] == ["death"]


@pytest.mark.parametrize("mutation", ["trip", "no_death", "location", "ordinal"])
def test_forbid_reusing_another_life_or_match(journey, mutation):
    rows = _starts(journey, (408, 715))
    o = rows[0][2]
    spawn = _event(o, "spawn")
    goals = o["windows"][-1]["goals"]
    if mutation == "trip":
        goals["return"] = goals["fountain"]
    elif mutation == "no_death":
        goals["fountain"]["refs"].pop(0)
    elif mutation == "location":
        spawn["xy"] = [0, 0]
    else:
        spawn["id"] = "407." + spawn["id"].split(".", 1)[1]
        goals["fountain"]["refs"][-1] = spawn["id"]
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


def test_rank_from_observer_history_only_with_every_elimination_explained(journey):
    rows = _match(journey, 401)
    selection = rank(rows)
    assert [r["second"] for r in selection["clips"]] == [18, 41, 46, 188, 715]
    assert selection["counts"] == dict(
        scheduled=16,
        trigger_seconds=16,
        no_trigger=0,
        raw=16,
        eligible=16,
        representatives=8,
        candidates=8,
        shown=5,
        direct_events=8,
        reasons={"shown": 5, "represented": 8, "limit": 3},
    )
    trace = selection["trace"]
    for i in range(8):
        first, neighbor = trace[2 * i : 2 * i + 2]
        assert first["command"] == neighbor["command"]
        assert first["direct"] == neighbor["direct"]
        assert first["rank"] == neighbor["rank"] == i + 1
        assert neighbor["retained"] == neighbor["representative"] == first["ordinal"]
    for p, a, o in rows:
        del p["forecast"]
        a["events"].reverse()
        o["events"].reverse()
    assert rank(rows[::-1]) == selection


def test_risk_precedes_positive_and_death_breaks_the_escape_window(journey):
    selection = rank(_match(journey, 405))
    assert [(r["second"], r["kind"]) for r in selection["clips"]] == [
        (188, "cancel"),
        (1140, "cancel"),
        (2290, "buyback"),
        (18, "contact"),
        (41, "credit"),
    ]
    at_siege = {r["kind"]: r for r in selection["trace"] if r["second"] == 2290}
    assert at_siege["escape"]["reason"] == "interrupted"
    assert at_siege["death"]["representative"] == at_siege["buyback"]["ordinal"]


def _retime(event, second):
    for key in ("occurred", "received", "known"):
        event[key] = list(clock(second))


def test_two_distinct_commands_cannot_spend_the_same_direct_result_twice(journey):
    rows = _starts(journey, (401, 18), (401, 19))
    commands = rows[0][1]["events"]
    earlier = dict(commands[0], id="401.0.0.1.0009")
    _retime(earlier, 19)  # Excluded by the next decision cutoff.
    commands.append(earlier)
    selected = rank(rows)
    assert selected["counts"]["representatives"] == 2
    assert selected["counts"]["candidates"] == 1
    assert selected["clips"][0]["command"] == earlier["id"]
    first, second = selected["trace"]
    assert second["representative"] == second["ordinal"]
    assert second["reason"] == "same_result"
    assert second["retained"] == first["ordinal"]


def test_cancel_independent_of_unknown_primary_and_ally_departure_must_be_earlier(journey):
    rows = _starts(journey, (405, 1140))
    o = rows[0][2]
    o["windows"][2]["goals"]["participate"] = dict(status="unknown", refs=[])
    assert [r["kind"] for r in rank(rows)["clips"]] == ["cancel"]
    _event(o, "cancel")["target"][1] += 1
    assert not rank(rows)["clips"]
    rows = _starts(journey, (409, 1140))
    o = rows[0][2]
    assert rank(rows)["clips"][0]["kind"] == "ally_left"
    _retime(_event(o, "ally_left"), _event(o, "arrive")["occurred"][0])
    assert all(r["kind"] != "ally_left" for r in rank(rows)["trace"])


@pytest.mark.parametrize(
    "change,reason",
    [
        ("earlier", "before_command"),
        ("absent", "no_command"),
        ("other_subject", "no_direct_result"),
        ("later", "unbound_evidence"),
        ("gap", "interrupted"),
    ],
)
def test_exclusion_does_not_fill_an_empty_match(journey, change, reason):
    rows = _starts(journey, (401, 18))
    _, a, o = rows[0]
    station = _event(o, "station")
    if change == "earlier":
        _retime(station, 19)
    elif change == "absent":
        a["events"].clear()
    elif change == "other_subject":
        o["windows"][2]["goals"]["contact"]["refs"][-1] = _event(o, "payment")["id"]
    elif change == "later":
        station["known"] = list(clock(39))
    else:
        o["events"].append(dict(_event(o, "spot"), id="401.0.0.1.0888", kind="gap"))
    selected = rank(rows)
    assert selected["clips"] == []
    assert selected["counts"]["reasons"][reason] == 1


def test_conflict_or_incomplete_goal_cannot_become_a_positive(journey):
    rows = _starts(journey, (408, 18), (408, 41), (408, 188), (408, 2290))
    selected = rank(rows)
    assert selected["clips"] == []
    assert selected["counts"]["no_trigger"] == 3
    assert selected["counts"]["reasons"] == {"observation_gap": 1}


def test_ranked_and_equal_count_uniform_micro_scores_preserve_empty_games(journey):
    a = _match(journey, 401)
    b = _match(journey, 403)
    c = _match(journey, 408)
    selection_a, selection_b, selection_c = map(rank, (a, b, c))
    refs = [
        [401, 18, "opening", "positive"],
        [401, 19, "opening", "positive"],
        [401, 41, "hit", "risk"],
        [401, 47, "wave", "positive"],
        [401, 1140, "support", "positive"],
    ]
    result = score(a, selection_a, refs)
    assert result == score(a[::-1], selection_a, refs[::-1])
    assert [r["reason"] for r in result["references"]] == [
        "shown",
        "assigned_elsewhere",
        "no_trigger",
        "shown",
        "limit",
    ]
    top = result["methods"]["ranked"]["top5"]
    _ratio(top["precision"], 2, 5)
    _ratio(top["mean_abs_seconds"], 1, 2)
    _ratio(top["risk_recall"], 0, 1)
    _ratio(top["positive_recall"], 2, 4)
    assert top["false_positives"] == [41, 188, 715]
    baseline = result["methods"]["uniform"]
    assert [r["second"] for r in baseline["top3"]["selected"]] == [41, 715, 2140]
    assert [r["second"] for r in baseline["top5"]["selected"]] == [18, 46, 715, 1140, 2290]
    empty = score(b, selection_b, [[403, 18, "opening", "positive"]])
    _ratio(empty["methods"]["ranked"]["top3"]["precision"], 0, 0)
    few = score(c, selection_c, [])
    summary = total_scores([result, empty, few])
    assert summary["empty_matches"] == [403]
    assert summary["counts"]["scheduled"] == 48
    for method in ("ranked", "uniform"):
        totals = summary["methods"][method]
        assert totals["top3"]["shown"] == 6
        assert totals["top5"]["shown"] == 8
        for n in (3, 5):
            stat = totals["top" + str(n)]
            _ratio(stat["duplicate_direct"], 0, stat["shown"])
            _ratio(stat["duplicate_references"], 0, stat["shown"])
            _ratio(stat["evidenced"], stat["shown"], stat["shown"])
            assert stat["recall"]["d"] == 6
    _ratio(summary["methods"]["ranked"]["top5"]["precision"], 2, 8)
    _ratio(summary["methods"]["ranked"]["top5"]["recall"], 2, 6)
    with pytest.raises(ValueError):
        total_scores([result, result])


def test_matching_independent_brute_force_over_overlapping_answers():
    # Compare three selectable starts to one, two or three reference times.
    # Enumerate every partial injection including omissions independently.
    for roles in product(("positive", "risk"), repeat=3):
        cards = [
            dict(
                ordinal=i,
                second=t,
                topic="hit",
                role=r,
                kind="credit",
                command=str(i),
                direct=str(i),
                selection_id=str(i),
            )
            for i, (t, r) in enumerate(zip((40, 41, 42), roles, strict=True))
        ]
        coverage = {i: (True, True) for i in range(3)}
        for seconds in ((41,), (40, 41), (39, 41, 43), (41, 42, 43)):
            for expected_roles in product(("positive", "risk"), repeat=len(seconds)):
                refs = list(zip(seconds, expected_roles, strict=True))
                examples = [_Example((401, t, "hit", r)) for t, r in refs]
                result = _score_picks(cards, examples, coverage)
                costs = []
                for choice in product([None, *refs], repeat=3):
                    selected = [ref for ref in choice if ref]
                    if len(set(selected)) != len(selected):
                        continue
                    pairs = [(c, ref) for c, ref in zip(cards, choice, strict=True) if ref]
                    if all(c["role"] == r and abs(c["second"] - t) <= 1 for c, (t, r) in pairs):
                        costs.append(
                            (-len(pairs), sum(abs(c["second"] - t) for c, (t, _) in pairs))
                        )
                negative, cost = min(costs)
                _ratio(result["precision"], -negative, 3)
                _ratio(result["mean_abs_seconds"], cost, -negative)
                assert (
                    len({tuple(r["reference"]) for r in result["selected"] if r["reference"]})
                    == -negative
                )


def test_distinct_reference_and_direct_collisions_have_separate_counts():
    # Two assigned references sharing direct A, plus a redundant claim on 41.
    picks = [
        dict(
            ordinal=i,
            second=t,
            topic="hit",
            role="positive",
            kind="credit",
            command=str(i),
            direct="A" if i < 2 else "B",
            selection_id=str(i),
        )
        for i, t in enumerate((40, 41, 42))
    ]
    refs = [_Example((401, t, "hit", "positive")) for t in (40, 41)]
    coverage = {i: (True, True) for i in range(3)}
    result = _score_picks(picks, refs, coverage)
    _ratio(result["duplicate_direct"], 1, 3)
    _ratio(result["duplicate_references"], 1, 3)
    picks[1]["direct"] = "C"
    result = _score_picks(picks, refs, coverage)
    _ratio(result["duplicate_direct"], 0, 3)
    _ratio(result["duplicate_references"], 1, 3)


def test_cannot_score_with_unbound_display_or_duplicate_reference(journey):
    rows = _match(journey, 401)
    ranking = rank(rows)
    with pytest.raises(ValueError):
        rank([rows[0], journey[402, 18]])
    with pytest.raises(ValueError):
        score(rows, ranking, [[402, 18, "opening", "positive"]])
    with pytest.raises(ValueError):
        score(rows, ranking, [[401, 18, "opening", "positive"]] * 2)
    with pytest.raises(ValueError):
        score(rows[1:], ranking, [])
    ranking["clips"].reverse()
    with pytest.raises(ValueError):
        score(rows, ranking, [])


def test_unseen_until_confirmation_even_across_the_outer_windows(journey):
    rows = _starts(journey, (401, 18), (401, 19))
    later = rows[1][2]
    delayed = dict(_event(later, "damage"), id="401.0.0.1.0990", known=list(clock(49)))
    later["events"].append(delayed)
    audit = blind_metrics(_points(rows), rows)
    assert audit["overlap"]["withheld_until_confirmed"] == 1
    rows[0][2]["events"].append(delayed)
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


def test_each_excluded_observation_has_one_reason_and_a_locator(journey):
    rows = list(journey.values())
    audit = blind_metrics(_points(rows), rows[::-1])
    seen = audit["exceptions"]
    assert [e["number"] for e in seen] == sorted({e["number"] for e in seen})
    assert sum(audit["exception_counts"].values()) == len(seen)
    assert len(seen) + audit["primary"]["accuracy"]["n"] == len(rows)
    for e in seen:
        p, _, o = journey[e["match_id"], e["second"]]
        assert p["selection_id"] == e["selection_id"]
        refs = next(w["goals"][e["goal"]]["refs"] for w in o["windows"] if w["span"] == e["span"])
        assert refs == e["refs"]
    records = audit["overlap"]
    assert (
        sum(records[k] for k in ("distinct_observations", "distinct_seals", "distinct_gaps"))
        == records["distinct_results"]
    )


@pytest.mark.parametrize("fault", ["seal", "wrong", "verdict"])
def test_primary_cannot_be_supported_by_an_unrelated_in_scope_event(journey, fault):
    rows = _starts(journey, (401, 18))
    o = rows[0][2]
    answer = o["windows"][2]["goals"]["contact"]
    if fault == "verdict":
        answer.update(status="no", refs=[_event(o, "spot")["id"]])
    else:
        answer["refs"][-1] = _event(o, "close" if fault == "seal" else "damage")["id"]
    assert not rank(rows)["clips"]
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


@pytest.mark.parametrize("fault", ["complete", "hit_delta"])
def test_observation_flag_requires_direct_known_record(journey, fault):
    rows = _starts(journey, (409, 41))
    w = rows[0][2]["windows"][1]
    if fault == "complete":
        w["complete"] = not w["complete"]
    else:
        w["hit_delta"] = 1
    with pytest.raises(ValueError):
        blind_metrics(_points(rows), rows)


@pytest.mark.parametrize("fault", ["second", "role", "direct", "ordinals", "counter"])
def test_consistently_relabelled_ledgers_must_still_bind_to_evidence(journey, fault):
    rows = _match(journey, 401)
    ranking = rank(rows)
    if fault == "ordinals":
        ranking["trace"][1]["ordinal"] = 1
    elif fault == "counter":
        ranking["counts"]["eligible"] += 1
    else:
        new = {"role": "risk", "second": 19, "direct": _event(rows[0][2], "spot")["id"]}[fault]
        for first in (ranking["clips"][0], ranking["trace"][0]):
            first[fault] = new
    with pytest.raises(ValueError):
        score(rows, ranking, [])


@pytest.mark.parametrize("fault", ["missing_seal", "relabelled", "camp", "lane"])
def test_forged_unique_payment_must_fail_even_when_totals_match(journey, fault):
    rows = _starts(journey, (401, 715 if fault in ("camp", "lane") else 41))
    p, _, o = rows[0]
    if fault == "missing_seal":
        seals = {e["id"] for e in o["events"] if e["kind"] == "close"}
        proof = o["windows"][1]["goals"]["credit"]
        proof["refs"] = [k for k in proof["refs"] if k not in seals]
    else:
        site = "front" if fault == "relabelled" else fault
        first = next(e for e in o["events"] if e["kind"] == "payment" and e["site"] == site)
        extra = dict(first, value=12, id=first["id"][:-4] + "0513", batch=77)
        o["events"].append(extra)
        for w in o["windows"]:
            if first["id"] in w["receipts"]:
                w["receipts"].append(extra["id"])
                w["cash"] += 12
    assert not rank(rows)["clips"]
    with pytest.raises(ValueError):
        blind_metrics([p], rows)
