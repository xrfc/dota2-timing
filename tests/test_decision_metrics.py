"""The same eligible trigger stream is scored against a separate manual event table."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from test_decision_highlights import PLAYER, cue
from test_decision_journeys import pressure

from dota_items.data.decision_highlights import comparison_methods, shortlist
from dota_items.data.decision_metrics import Reference, assignment, crossings, measure
from dota_items.data.decision_segments import Segment
from dota_items.storage import json_bytes
from dota_items.workflow import decision_stream as stream
from dota_items.workflow.decision_audit import REFERENCE, continuous_audit
from dota_items.workflow.decision_center import PracticeBook


def test_assignment_is_not_greedy_and_duplicates_are_never_extra_hits():
    common = Reference("a", 610, 612, 615, "lane", "risk", ("tower", "support"))
    early = Reference("b", 610, 610, 611, "other", "question", ("tower",))
    items = (cue(610, "tower"), cue(612, "support"))
    assert assignment(items, (common, early)) == {0: 1, 1: 0}
    assert assignment(items, (common,)) == {1: 0}
    m = measure(items, 2, (common,), {610: True, 612: False}, [(612, True)], [(611, False)])
    assert m["precision_at_3"] == m["precision_at_5"] == dict(n=1, d=2, rate=0.5)
    assert m["false_positives"] == [610] and m["mean_abs_seconds"]["rate"] == 0
    assert m["duplicate_slots"]["n"] == 1 and m["multi_slot_events"]["rate"] == 1
    assert m["window_iou"]["rate"] == 0.875
    assert m["unsupported"]["errors"]["rate"] == 1
    assert m["interrupted"]["errors"]["rate"] is None
    with pytest.raises(ValueError):
        assignment(items * 2, (early,))
    with pytest.raises(ValueError):
        assignment(items, (early, early))


def test_shifted_and_permuted_evidence_keeps_the_same_translation_not_a_schedule_id():
    track = tuple(c for *_, rows in pressure() for c in rows if c.kind == "tower")
    assert len(track) == 5
    for delta in (0, 7, 24, 103, 200):
        candidates = tuple(
            replace(
                c,
                second=c.second + delta,
                segment=replace(
                    c.segment,
                    first=c.segment.first + delta,
                    last=c.segment.last + delta,
                    aim=c.segment.aim + delta,
                ),
            )
            for c in reversed(track)
        )
        outputs = comparison_methods(PLAYER, candidates)
        assert outputs["legacy"][1] == 5 and outputs["continuous"] == ((candidates[-1],), 1)
        assert outputs["continuous"][0][0].second == 610 + delta
    assert comparison_methods(PLAYER, ()) == dict.fromkeys(
        ("legacy", "uniform", "cooldown", "continuous"), ((), 0)
    )


def test_retreat_is_one_continuous_run_and_shared_incidents_can_be_secondary():
    def observed(t, k, f, start, last, episode=None):
        return replace(cue(t, k, episode=episode), segment=Segment(f, (), start, last, start))

    escape = tuple(observed(t, "withdraw", "withdraw", t, t + 2) for t in range(610, 614))
    assert shortlist(PLAYER, escape) == ((escape[0],), 1)
    a = observed(625, "survival", "life", 628, 628, "d" * 64)
    b = observed(625, "contest", "contest", 625, 625, "b" * 64)
    c = observed(624, "contest", "contest", 625, 625, "b" * 64)
    d = observed(625, "contest", "contest", 638, 638, "a" * 64)
    e = observed(637, "contest", "contest", 638, 638, "a" * 64)
    assert shortlist(PLAYER, (a, b, c, d, e)) == ((a, e), 2)
    with pytest.raises(ValueError):
        shortlist(PLAYER, (a, cue(613)))
    with pytest.raises(ValueError):
        Segment("life", (), 620, 612, 615)


def test_break_detector_catches_a_spliced_receipt_even_when_the_trip_was_not_promoted():
    log = {
        k: dict(kind=k, end=dict(second=t))
        for k, t in (("left", 715), ("enter", 717), ("income", 727))
    }
    t = dict(
        depart="left",
        contact=[],
        stop=None,
        catch=[],
        overlap=[],
        visits=[dict(enter="enter", approach=[], exit=None, events=["income"])],
    )
    assert list(crossings(712, 735, [(720, 722)], [t], log)) == [(712, True)]
    log["income"]["end"]["second"] = 718
    assert list(crossings(712, 735, [(720, 722)], [t], log)) == [(712, False)]


def test_report_recomputes_all_cases_keeps_difficult_examples_and_no_candidate_match():
    report = continuous_audit()
    assert (
        json_bytes(report)
        == (REFERENCE.parent / "decision-continuous-synthetic-002.json").read_bytes()
    )
    rows = report["matches"]
    assert [r["scheduled"] for r in rows] == [300] * 3
    assert [r["independent_references"] for r in rows] == [11, 7, 0]
    assert sum(r["unsupported"]["errors"]["d"] for r in rows) == 181
    assert sum(r["interrupted"]["errors"]["d"] for r in rows) == 58
    assert all(
        r["unsupported"]["errors"]["n"] == r["interrupted"]["errors"]["n"] == 0 for r in rows
    )
    assert all(
        not r["selected"] and r["precision_at_5"]["rate"] is None
        for r in rows[-1]["methods"].values()
    )
    for r in rows:
        assert all(
            0 <= x["shown"] <= 5 and x["precision_at_5"]["d"] == x["shown"]
            for x in r["methods"].values()
        )
        for method in r["methods"].values():
            assert (
                method["precision_at_5"]["n"] + len(method["misses"]) == r["independent_references"]
            )
    assert report["methods"]["continuous"]["misses"] > 0
    prior = json.loads((REFERENCE.parent / "decision-continuous-synthetic-001.json").read_bytes())
    assert prior["reference_sha256"] == report["reference_sha256"]


def test_http_ranking_matches_the_offline_report_without_loading_the_reference(monkeypatch):
    saved = json.loads((REFERENCE.parent / "decision-continuous-synthetic-002.json").read_bytes())

    def forbidden(*args, **kwargs):
        pytest.fail("Ranking must not read answers, reports or archives")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    book = PracticeBook(stream)
    for row in saved["matches"]:
        ref = row["methods"]["continuous"]
        request = dict(
            selection_id=stream.selection(row["match"], 816).selection_id,
            purpose="post_game_summary",
        )
        selection = book.retrospective(request)
        assert [(r["second"], r["kind"]) for r in ref["selected"]] == [
            (r["second"], r["kind"]) for r in selection["clips"]
        ]
        assert (
            ref["eligible"] == selection["eligible"]
            and selection["merged"] == row["raw"] - ref["eligible"]
        )


def test_a_wave_may_lose_members_but_cannot_chain_into_disjoint_generations():
    def lane(t, members):
        return replace(cue(t, "low_creep"), segment=Segment("lane", (members, ()), t, t + 1, t))

    a, b, c, d = (300, 1), (301, 1), (302, 1), (303, 1)
    first, second, third = lane(610, (a, b)), lane(611, (b, c)), lane(612, (c, d))
    assert shortlist(PLAYER, (second, third, first)) == ((first, third), 2)
    assert shortlist(PLAYER, (first, lane(611, (b,)))) == ((first,), 1)
    assert shortlist(PLAYER, (first, lane(611, ((300, 2), (301, 2)))))[1] == 2
    assert shortlist(PLAYER, (first, lane(612, (a, b))))[1] == 2


def test_distinct_allocations_do_not_share_a_slot_just_because_intervals_overlap():
    common = Reference("a", 610, 612, 615, "lane", "risk", ("tower", "support"))
    early = Reference("b", 610, 610, 611, "other", "question", ("tower",))
    items = (cue(610, "tower"), cue(612, "support"))
    m = measure(items, 2, (common, early), {610: True, 612: True}, [], [])
    assert m["precision_at_5"]["n"] == 2
    assert m["duplicate_slots"] == m["multi_slot_events"] == dict(n=0, d=2, rate=0)
