"""Explicit engineering expectations, with adverse and empty practice matches."""

from dataclasses import replace
from itertools import permutations

import pytest
from test_decision_browser import rows

from dota_items.contracts.decision_case import Target
from dota_items.contracts.decision_trace import DecisionCase, Moment
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_case import action_view, outcome_view
from dota_items.data.decision_highlights import (
    Cue,
    cues,
    evaluate,
    shortlist,
    sufficiently_observed,
)
from dota_items.data.decision_review import review_facts
from dota_items.workflow import decision_practice as practice
from dota_items.workflow.decision_center import PracticeBook, practice_audit

SCHEDULE = {s.second: s for s in practice.schedule()}
PLAYER = SCHEDULE[610].player
TARGET = Target((345, 38), 3, "lane")


def cue(t=610, kind="movement", target=None, episode=None, actor=(100, 7)):
    return Cue(PLAYER, actor, t, protocol_digest([t, actor]), kind, target, episode)


def evidence(t):
    s = SCHEDULE[t]
    return DecisionCase(practice.observation(s), practice.activity(s), practice.results(s))


def run(case):
    p = case.point
    setting = practice.situation(p)
    action = action_view(DecisionCase(p, case.action))
    after = outcome_view(case)
    facts = review_facts(case, setting, action, after)
    return cues(p, setting, action, after, facts)


@pytest.mark.parametrize(
    "second,expected",
    [
        (610, {"survival", "tower", "support", "costly_hit"}),
        (615, {"withdraw", "no_replacement"}),
        (645, {"low_creep", "movement"}),
        (680, {"movement", "no_replacement"}),
        (687, set()),
        (715, {"clear_and_catch"}),
        (750, {"contest"}),
        (759, set()),
        (785, {"late_wave"}),
        (820, {"no_replacement", "changed"}),
        (831, {"no_replacement", "movement"}),
        (855, {"survival", "tower", "support"}),
        (890, set()),
    ],
)
def test_triggers_from_observations_not_scheduled_time(second, expected):
    signals = run(evidence(second))
    assert {c.kind for c in signals} == expected
    assert {c.player for c in signals} <= {SCHEDULE[second].player}
    if second == 750:
        assert signals[0].target == Target((411, 5), 4, "neutral")


def test_partial_money_cannot_be_called_zero_even_when_a_longer_log_is_complete():
    for t, horizon, key, removed in (
        (680, 20, "neutral_gold", "no_replacement"),
        (645, 8, "lane_gold", "low_creep"),
        (785, 20, "lane_gold", "late_wave"),
        (615, 8, "damage_received", "withdraw"),
    ):
        case = evidence(t)
        assert removed in {c.kind for c in run(case)}
        trace = case.results.trace
        incomplete = replace(trace, complete_channels=trace.complete_channels - {(horizon, key)})
        changed = replace(case, results=replace(case.results, trace=incomplete))
        assert removed not in {c.kind for c in run(changed)}
        w = {w["span"]: w for w in outcome_view(changed)["windows"]}
        assert w[horizon]["amounts"][key] == dict(value=None, complete=False)
        assert w[30]["amounts"][key]["complete"] is True


def test_received_after_six_second_cutoff_does_not_become_a_short_window_hit():
    case = evidence(610)
    trace = case.results.trace
    receipt, *damage = trace.signals
    a = trace.frames[6].actor
    delayed = replace(receipt, known=Moment(a.second, a.tick + 1, a.net_tick + 1))
    late = replace(
        trace,
        signals=(*damage, delayed),
        complete_channels=trace.complete_channels - {(6, "lane_gold")},
    )
    changed = replace(case, results=replace(case.results, trace=late))
    assert "costly_hit" not in {c.kind for c in run(changed)}
    assert outcome_view(changed)["windows"][1]["amounts"]["lane_gold"]["value"] == 42


@pytest.mark.parametrize(
    "case_time,remove,rule",
    [
        (715, "lane_gold", "clear_and_catch"),
        (715, "neutral_gold", "clear_and_catch"),
        (715, "camp_clear", "clear_and_catch"),
        (785, "camp_clear", "late_wave"),
    ],
)
def test_separate_resource_checks(case_time, remove, rule):
    case = evidence(case_time)
    trace = case.results.trace
    altered = replace(trace, signals=tuple(s for s in trace.signals if s.kind != remove))
    without = replace(case, results=replace(case.results, trace=altered))
    assert rule not in {c.kind for c in run(without)}


def test_identical_observed_event_from_overlapping_decisions_does_not_repeat():
    case = evidence(610)
    first = next(c for c in run(case) if c.kind == "survival")
    action = case.action.trace
    result = case.results.trace
    # Anchor the same observations one second later. Drop the order and stale
    # attack, keep identical damage clocks. These cases have different digests.
    p = action.frames[1]
    second = DecisionCase(
        p,
        replace(
            case.action,
            order=None,
            trace=replace(action, frames=action.frames[1:], signals=action.signals[1:]),
        ),
        replace(
            case.results,
            trace=replace(result, frames=result.frames[1:], complete_channels=frozenset()),
        ),
    )
    # The practice schedule deliberately has one fixed horizon per anchor. Use
    # the same observed context with an explicit second for this overlap test.
    setting = replace(
        practice.situation(case.point),
        case_id=p.case_id,
        recorded_second=p.actor.second,
        items=None,
        escape_slot=None,
    )
    motion = action_view(DecisionCase(p, second.action))
    after = outcome_view(second)
    facts = review_facts(second, setting, motion, after)
    other = next(c for c in cues(p, setting, motion, after, facts) if c.kind == "survival")
    assert first.case_id != other.case_id and first.episode == other.episode
    assert shortlist(PLAYER, (first, other)) == ((first,), 1)


def test_collapse_only_direct_duplicates_with_all_anchors_and_all_identity_fields():
    dominant = cue(kind="survival")
    lesser = cue(kind="low_creep", target=TARGET)
    same = cue(618, target=TARGET)
    beyond = cue(626, target=TARGET)
    for rows_ in permutations((dominant, lesser, same, beyond)):
        assert shortlist(PLAYER, rows_) == ((dominant, beyond), 2)
    changed = cue(614, target=replace(TARGET, entity=(345, 39)))
    another_life = cue(615, target=TARGET, actor=(100, 8))
    assert shortlist(PLAYER, (lesser, changed, another_life))[1] == 3
    episode = "d" * 64
    first = cue(620, episode=episode)
    assert shortlist(PLAYER, (first, cue(642, episode=episode))) == ((first,), 1)
    assert shortlist(PLAYER, (first, cue(642, episode=episode, actor=(100, 8))))[1] == 2


def test_explicit_priority_quota_does_not_fabricate_three_or_erase_a_positive():
    good = cue(745, "withdraw")
    risks = tuple(cue(i, "survival") for i in range(601, 732, 10))
    assert shortlist(PLAYER, (good,)) == ((good,), 1)
    assert shortlist(PLAYER, ()) == ((), 0)
    assert shortlist(PLAYER, risks) == (risks[:5], len(risks))
    expected = (*risks[:2], good, *risks[2:4])
    assert shortlist(PLAYER, (good, *reversed(risks))) == (expected, len(risks) + 1)


@pytest.mark.parametrize(
    "change",
    [
        dict(actor=(100, False)),
        dict(actor=(100, 2**18)),
        dict(actor=(2**14, 0)),
        dict(second=900),
        dict(second=610.0),
        dict(target=Target((100, 8), 2, "hero")),
        dict(target="enemy"),
        dict(case_id="clip"),
        dict(episode="1"),
        dict(kind="best_route"),
    ],
)
def test_reject_unbound_cue(change):
    with pytest.raises(ValueError):
        replace(cue(), **change)


def test_reject_collisions_and_wrong_player():
    a = cue()
    for b in (
        replace(a, player=SCHEDULE[615].player),
        replace(a, actor=(101, 7)),
        replace(a, second=614),
        replace(a, case_id="c" * 64),
        None,
    ):
        with pytest.raises(ValueError):
            shortlist(PLAYER, (a, b))
    case = evidence(610)
    p = case.point
    setting = practice.situation(p)
    action = action_view(DecisionCase(p, case.action))
    outcome = outcome_view(case)
    facts = review_facts(case, setting, action, outcome)
    with pytest.raises(ValueError):
        cues(p, setting, action, outcome, dict(facts, case_id="a" * 64))
    with pytest.raises(ValueError):
        cues(p, setting, outcome, action, facts)
    with pytest.raises(ValueError):
        cues(p, setting, action, dict(outcome, windows=outcome["windows"][::-1]), facts)


def test_coverage_counts_all_scheduled_cases_and_keeps_its_own_denominator():
    first, second = practice_audit()["matches"]
    assert (first["scheduled"], first["raw"], first["reviewable"], first["duplicate"]) == (
        9,
        16,
        8,
        8,
    )
    assert first["precision_at_3"] == dict(n=3, d=3, rate=1.0)
    assert first["precision_at_5"] == dict(n=5, d=5, rate=1.0)
    assert first["risk_recall"] == dict(n=2, d=3, rate=2 / 3)
    assert first["misses"] == [680, 820] and first["false_positives"] == []
    assert first["sufficient"] == dict(n=4, d=5, rate=0.8)
    assert first["coverage_all"] == dict(n=7, d=9, rate=7 / 9)
    assert first["unknown"]["unlinked_shot"] == 1 and first["unknown"]["unknown_life"] == 1
    assert (second["scheduled"], second["raw"], second["reviewable"], second["duplicate"]) == (
        4,
        4,
        2,
        2,
    )
    assert second["precision_at_3"] == second["precision_at_5"] == dict(n=1, d=2, rate=0.5)
    assert second["misses"] == [687] and second["false_positives"] == [831]
    assert second["risk_recall"] == dict(n=1, d=1, rate=1.0)
    assert second["sufficient"] == dict(n=2, d=2, rate=1)
    assert second["unknown"]["truncated"] == 1 and second["unknown"]["no_activity"] == 1
    assert sufficiently_observed(outcome_view(evidence(855)))  # dead samples lack positions
    assert not sufficiently_observed(outcome_view(evidence(750)))  # confirmed receipt only


def test_empty_denominators_are_not_zero_performance_and_keys_must_match():
    key = dict(
        reference=frozenset(), risks=frozenset(), coverage={610: False}, unknown={610: ("gap",)}
    )
    report = evaluate(PLAYER, (), **key)
    assert report["unknown"] == {"gap": 1}
    for k in ("risk_recall", "precision_at_3", "precision_at_5", "sufficient"):
        assert report[k] == dict(n=0, d=0, rate=None)
    assert report["coverage_all"] == dict(n=0, d=1, rate=0)
    for changes in (
        dict(risks=frozenset([610])),
        dict(reference=frozenset([611])),
        dict(coverage={610: 1}),
        dict(unknown={}),
        dict(unknown={610: ("a", "a")}),
    ):
        with pytest.raises(ValueError):
            evaluate(PLAYER, (), **(key | changes))
    with pytest.raises(ValueError):
        evaluate(PLAYER, (cue(611),), **key)


def test_post_game_screen_matches_audit_without_prior_stage_or_label_changes():
    book = PracticeBook()
    report = practice_audit()
    catalog = book.catalog()
    for match in report["matches"]:
        selected = [r for r in catalog["items"] if r["match_id"] == match["match"]]
        for item in (selected[0], selected[-1]):
            args = dict(selection_id=item["selection_id"])
            clips = book.retrospective(dict(**args, purpose="post_game_highlights"))["clips"]
            summary = book.retrospective(dict(**args, purpose="post_game_summary"))["clips"]
            assert [r["second"] for r in clips] == [r["second"] for r in summary]
            assert [(r["second"], r["kind"]) for r in summary] == [
                (r["second"], r["kind"]) for r in match["selected"]
            ]
    assert book.catalog() == catalog
    assert not book._views
    assert rows(book, 1)[0]["actor"]["second"] == 610


def test_only_explicit_summary_abbreviates_the_same_windows_and_separate_receipts():
    book = PracticeBook()
    for t in (610, 615):
        selection = SCHEDULE[t].selection_id
        simple = book.retrospective(dict(selection_id=selection, purpose="post_game_highlights"))
        summary = book.retrospective(dict(selection_id=selection, purpose="post_game_summary"))
        assert all(set(c) == {"selection_id", "second"} for c in simple["clips"])
        for item in summary["clips"]:
            sec, f = item["second"], item["figures"]
            o = outcome_view(evidence(sec))
            short, _, middle, _ = o["windows"]
            assert f["start"] == sec == short["start"] == middle["start"]
            assert f["damage_6"] == short["amounts"]["damage_received"]
            assert f["lane_20"] == middle["amounts"]["lane_gold"]
            assert f["neutral_20"] == middle["amounts"]["neutral_gold"]
            assert f["death"] == (860 if sec == 855 else None)
            assert f["verified_20"] == (18 if sec == 750 else None)
            if sec == 750:
                assert f["neutral_20"] == dict(value=None, complete=False)
            assert f["wave"] == {715: 727, 785: 791}.get(sec)
            assert f["cleared"] == {715: 722, 785: 794}.get(sec)
