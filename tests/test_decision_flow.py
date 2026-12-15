"""Additional constructed exercises, separate from all 301–303 scores and tuning."""

import sys
from collections import Counter
from dataclasses import replace
from itertools import combinations, permutations, product

import pytest
from test_decision_highlights import PLAYER, cue
from test_decision_stream import CONTEST_CASES, contest_at_cutoff, contest_case
from test_review_casebook import cli

from dota_items.data.decision_flow import contest_probes
from dota_items.data.decision_highlights import selection_steps
from dota_items.data.decision_metrics import Reference, measure
from dota_items.data.decision_segments import Segment
from dota_items.storage import digest, json_bytes
from dota_items.workflow import decision_stream
from dota_items.workflow.decision_audit import REFERENCE, continuous_trace
from dota_items.workflow.decision_center import PracticeBook


def _measure(items, refs=()):
    return measure(items, len(items), refs, {c.second: True for c in items}, [], [])


def _brute_force(picks, refs):
    """Enumerate disjoint assignments, then count connected cards via a graph."""
    edges = [
        (i, j)
        for i, c in enumerate(picks)
        for j, r in enumerate(refs)
        if r.first <= c.second <= r.last and c.kind in r.primary
    ]
    feasible = (
        pairs
        for size in range(4)
        for pairs in combinations(edges, size)
        if size == len({i for i, _ in pairs}) == len({j for _, j in pairs})
    )

    def cost(pairs):
        return -len(pairs), sum(abs(picks[i].second - refs[j].aim) for i, j in pairs), pairs

    assigned = dict(min(feasible, key=cost))
    hits = {
        c.second: refs[assigned[i]].name if i in assigned else None for i, c in enumerate(picks)
    }
    for i, c in enumerate(picks):
        # All eligible references of an unmatched card must already be in use.
        choices = [(abs(c.second - refs[k].aim), k) for j, k in edges if j == i]
        if i not in assigned and choices:
            assigned[i] = min(choices)[1]
    graph = {i: {i} for i, c in enumerate(picks) if i in assigned or c.episode}
    for i, j in combinations(graph, 2):
        if (i in assigned and assigned[i] == assigned.get(j)) or (
            picks[i].episode and picks[i].episode == picks[j].episode
        ):
            graph[i].add(j)
            graph[j].add(i)
    for bridge in graph:
        for neighbours in graph.values():
            if bridge in neighbours:
                neighbours.update(graph[bridge])
    return hits, set(map(frozenset, graph.values()))


def test_three_card_assignments_against_exhaustive_graph():
    """One actor, three decision times. Reference names and times start sorted."""
    a = Reference("a", 610, 612, 615, "lane", "risk", ("tower", "support"))
    b = Reference("b", 610, 610, 611, "other", "question", ("tower",))
    c = Reference("c", 609, 614, 618, "travel", "question", ("movement", "support"))
    for refs, kinds, keys in product(
        ((), (a,), (a, b), (a, c), (a, b, c)),
        product(("tower", "support", "movement"), repeat=3),
        product((None, "a" * 64, "b" * 64), repeat=3),
    ):
        items = tuple(cue(610 + i * 2, kind, episode=keys[i]) for i, kind in enumerate(kinds))
        hits, groups = _brute_force(items, refs)
        known = sum(map(len, groups))
        for order, events in (
            (items, refs),
            (items[::-1], refs[::-1]),
            (items[1:] + items[:1], refs[::-1]),
        ):
            m = _measure(order, events)
            assert {c["second"]: c["reference"] for c in m["selected"]} == hits
            assert m["identifiable_slots"] == known
            assert m["duplicate_slots"]["n"] == known - len(groups)
            assert m["duplicate_slots"]["d"] == len(items)
            assert m["multi_slot_events"]["n"] == sum(len(g) > 1 for g in groups)
            assert m["multi_slot_events"]["d"] == len(groups)


def test_no_reference_shared_origin_and_unknown_identity_are_different():
    a = cue(681, "survival", episode="a" * 64)
    b = cue(685, "support", episode=a.episode)
    separate = cue(687, "support", episode="b" * 64)
    respawn = cue(689, "support", episode=a.episode, actor=(100, 8))
    unknown = cue(691, "movement")
    for order in permutations((a, b, separate, respawn, unknown)):
        result = _measure(order)
        assert result["identifiable_slots"] == 4
        assert result["multi_slot_events"] == dict(n=1, d=3, rate=0.333333)
        assert result["duplicate_slots"] == dict(n=1, d=5, rate=0.2)
        assert len(result["false_positives"]) == 5
    assert _measure((unknown,))["multi_slot_events"]["rate"] is None
    assert _measure(())["duplicate_slots"]["rate"] is None


@pytest.mark.parametrize("shared", [True, False])
def test_two_learning_questions_may_share_one_raw_event(shared):
    first = Reference("exit", 700, 702, 704, "risk", "risk", ("tower",))
    other = Reference("help", 702, 704, 706, "ally", "risk", ("support",))
    a = cue(702, "tower", episode="e" * 64)
    b = cue(704, "support", episode=a.episode if shared else "b" * 64)
    for items in permutations((a, b)):
        for refs in permutations((first, other)):
            m = _measure(items, refs)
            assert m["recall"]["n"] == 2
            assert m["duplicate_slots"]["n"] == int(shared)
            assert m["multi_slot_events"]["d"] == 2 - int(shared)


def test_a_third_ambiguous_card_must_not_merge_two_allocations_or_hide_a_direct_link():
    refs = (
        Reference("west", 720, 723, 729, "lane", "risk", ("tower", "support")),
        Reference("east", 721, 725, 729, "ally", "risk", ("tower", "support")),
    )
    a, b = cue(723, "tower", episode="1" * 64), cue(725, "support", episode="2" * 64)
    for shared in (False, True):
        # At equal distance the unallocated card uses east. Only a shared
        # source with west can also link the two assigned questions.
        extra = cue(724, "support", episode=a.episode if shared else None)
        for items in permutations((a, b, extra)):
            for order in permutations(refs):
                m = _measure(items, order)
                assert m["duplicate_slots"]["n"] == 1 + shared
                assert m["false_positives"] == [724]
                assert m["multi_slot_events"]["d"] == 2 - shared
                assert {r["second"]: r["reference"] for r in m["selected"]} == {
                    723: "west",
                    724: None,
                    725: "east",
                }


def test_different_sites_seconds_and_serials_in_an_unseen_six_candidate_stream():
    def event(t, site, serial=1, kind="movement"):
        return replace(
            cue(t, kind, actor=(200, serial)), segment=Segment("entry", (site,), t, t + 1, t)
        )

    initial = event(770, 17)
    same = event(771, 17)
    other = event(772, 18)
    new_life = event(773, 18, 2)
    conflict = event(773, 19, 2, "tower")
    rest = tuple(event(t, 19, 2) for t in (780, 784, 788))
    rows = initial, same, other, new_life, conflict, *rest
    for items in (rows, rows[::-1]):
        steps = selection_steps(PLAYER, items)
        assert len(steps.groups) == 7 and len(steps.ranked) == 6 and len(steps.shown) == 5
        assert steps.suppressed == ((new_life, conflict, "same_second"),)
        assert steps.shown == (conflict, initial, other, *rest[:2])
        assert steps.ranked[-1] == rest[-1]


def test_contest_probes_count_pairs_not_excursions_and_detect_splices():
    total = Counter()
    for status in CONTEST_CASES:
        s, case = contest_case(status)
        _, a, o = PracticeBook(decision_stream)._witnesses(s, case)
        facts = o["practice"]["facts"]
        total.update(contest_probes(a, o, facts))
        if status == "missing_frame":
            facts["contest_pairs"][0]["joined"] = True
            assert contest_probes(a, o, facts)["false_join"] == 1
    assert total == Counter(pairs=11, joined=7, crossing=3, false_join=0)


@pytest.mark.parametrize("offset", [0, 1])
def test_rival_at_the_last_position_tick_and_afterwards(offset):
    s, case = contest_at_cutoff(offset)
    _, a, o = PracticeBook(decision_stream)._witnesses(s, case)
    facts = o["practice"]["facts"]
    rival = next(e for e in o["events"] if e["kind"] == "competing_damage")
    assert rival["amount"] == 86 and rival["end"]["tick"] == a["positions"][-1]["tick"] + offset
    assert rival["known"]["tick"] > a["positions"][-1]["tick"]
    assert ("contest" in o["practice"]["cues"]) == (offset == 0)
    assert contest_probes(a, o, facts)["pairs"] == int(offset == 0)


def test_selection_ledger_closes_on_every_rule_match_and_reference():
    report = continuous_trace(details=True)
    total = report["total"]
    assert total["triggers_by_stage"] == [357, 300, 30, 26, 10]
    assert total["reference_coverage"] == [17, 15, 15, 15, 10]
    assert (total["direct_events"], total["triggers_without_direct_event"]) == (13, 205)
    assert total["trigger_seconds"] == 260
    assert total["no_trigger_complete_20s"] == 529
    assert total["no_trigger_incomplete_20s"] == 111
    assert [sum(col) for col in zip(*total["by_rule"].values(), strict=True)] == total[
        "triggers_by_stage"
    ]
    assert total["reference_disposition"] == dict(
        no_trigger=1, not_promotable=2, display_limit=5, shown=10
    )
    assert total["contest_pairs"] == dict(
        pairs=87, joined=87, false_join_over_gap=dict(n=0, d=0, rate=None)
    )
    refs = {}
    for game in report["matches"]:
        ledger = game.pop("ledger")
        assert game["ledger_sha256"] == digest(ledger)
        assert (
            game["trigger_seconds"]
            + game["no_trigger_complete_20s"]
            + game["no_trigger_incomplete_20s"]
            == 300
        )
        assert Counter(row["reason"] for row in ledger) == game["trigger_disposition"]
        assert len({(row["second"], row["kind"]) for row in ledger}) == len(ledger)
        assert [sum(col) for col in zip(*game["by_rule"].values(), strict=True)] == game[
            "triggers_by_stage"
        ]
        refs.update({r["reference"]: r for r in game["references"]})
    for name, anchor in [("turn", 793), ("wait", 858)]:
        assert {r["second_of_event"] for r in refs[name]["anchors"]} == {anchor}
        assert refs[name]["reason"] == "not_promotable"
    assert refs["fresh"]["current_wave"] == dict(n=0, d=9, rate=0)
    assert {k: v["ranks"] for k, v in refs.items() if v["reason"] == "display_limit"} == {
        "alone": [7],
        "overstay": [6],
        "empty": [8, 10],
        "second_visit": [13, 14],
        "low": [7],
    }
    assert (
        json_bytes(report) == (REFERENCE.parent / "decision-continuous-trace-001.json").read_bytes()
    )


@pytest.mark.parametrize(
    "args", [["continuous-trace", "--directory", "."], ["continuous-audit", "--details"]]
)
def test_trace_cannot_take_research_inputs(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", *args])
    with pytest.raises(SystemExit):
        cli.main()
