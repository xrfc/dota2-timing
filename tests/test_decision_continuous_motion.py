"""One supported motion must explain the trigger and both replay endpoints."""

import json
import shutil
import subprocess
from dataclasses import replace
from math import dist
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_decision_browser import rows
from test_decision_counterexamples import exercise
from test_decision_highlights import SCHEDULE, evidence
from test_decision_journeys import pressure

from dota_items.contracts.decision_trace import Activity, DecisionCase, Results, Trace
from dota_items.data.decision_options import guide
from dota_items.workflow import decision_practice as practice


def test_window_progress_after_a_reversal_cannot_be_credited_to_either_short_run():
    *_, facts, signals = next(pressure(path=(0, 90, 60, 150, 150)))
    assert facts["tower"] == dict(start=980, closest=830, end=830)
    assert not signals


@pytest.mark.parametrize("delta", (149.4, 149.6, 150))
def test_use_the_measured_endpoint_before_rounding(delta):
    *_, facts, signals = next(pressure(path=(0, delta)))
    assert facts["tower"]["end"] == pytest.approx(980 - delta)
    assert {c.kind for c in signals} == ({"tower", "support"} if delta == 150 else set())


# Hand-checked distances from a fixed tower. Times are relative to the decision.
# Complete damage/death evidence separates pulling away from simply turning.
RUNS = (
    ((980, 890, 920, 830, 830), None),
    ((980, 890, 890, 830), None),
    ((980, 830.6), None),
    ((980, 830.4), None),
    ((980, 830), ("advance", 0, 1)),
    ((1000, 850), ("advance", 0, 1)),
    ((1001, 850.4), None),
    ((1010, 860, 860, 710), ("advance", 2, 3)),
    ((1080, 880, 900, 740), ("advance", 2, 3)),
    ((980, 815, 910, 745), ("advance", 0, 1)),
    ((980, 810, 900, 700), ("advance", 2, 3)),
    ((980, 990, 940, 900, 870, 775), None),
    ((850.4, 1351), None),
    ((850, 1349.6), None),
    ((850, 1350), ("withdraw", 0, 1)),
    ((820, 1120, 1110, 1320), None),
    ((820, 1120, 1120, 1320), None),
    ((830, 870, 810, 1310, 1250), ("withdraw", 2, 3)),
    ((840, 1080, 1340, 1340, 1250), ("withdraw", 0, 2)),
)


def motion_exercise(path, *, change=None, departure=604, complete=True):
    """Independent, single-exercise book. Keep the real staged and summary readers."""
    origin = evidence(610).point
    tower = (1300, -4300)
    actor = origin.actor
    frames = []
    for i in range(9):
        position = tower[0] - path[min(i, len(path) - 1)], tower[1]
        point = replace(
            origin,
            actor=replace(
                actor,
                second=actor.second + i,
                tick=actor.tick + 30 * i,
                net_tick=actor.net_tick + 30 * i,
                position=position,
            ),
        )
        frames.append(change(i, point) if change else point)
    frames = tuple(frames)
    channels = frozenset({(8, "damage_received"), (8, "death")}) if complete else frozenset()
    case = DecisionCase(
        frames[0], Activity(Trace(frames)), Results(Trace(frames, complete_channels=channels))
    )
    situation = replace(practice.situation(case.point), tower=tower, support_departed=departure)
    return exercise(SCHEDULE[610], case, SimpleNamespace(situation=lambda _: situation))


def report(book, purpose):
    return book.retrospective(dict(selection_id=SCHEDULE[610].selection_id, purpose=purpose))


@pytest.mark.parametrize("path,expected", RUNS)
def test_exact_segment_and_practice_summary(path, expected):
    book = motion_exercise(path)
    ((_, case, signals, *_),) = book._clips(SCHEDULE[610].player)
    projections = rows(book)
    summary = report(book, "post_game_summary")["clips"]
    highlights = report(book, "post_game_highlights")["clips"]
    if expected is None:
        assert not signals and not projections[2]["practice"]["cues"]
        assert not summary and not highlights
        return
    family, left, right = expected
    kinds = {"support", "tower"} if family == "advance" else {"withdraw"}
    assert {c.kind for c in signals} == set(projections[2]["practice"]["cues"]) == kinds
    assert len(highlights) == len(summary) == 1
    assert summary[0]["kind"] in kinds
    assert set(summary[0]["also"]) == kinds - {summary[0]["kind"]}
    assert summary[0]["evidence"] == list(projections)
    for cue in signals:
        span = cue.segment
        assert (span.family, span.first, span.last) == (family, 610 + left, 610 + right)
        for i in (left, right):
            assert dist(case.action.trace.frames[i].actor.position, span.subject[0]) == path[i]


def test_retreat_requires_the_separate_complete_eight_second_safety_check():
    book = motion_exercise((850, 1350), complete=False)
    assert not rows(book)[2]["practice"]["cues"]
    assert not report(book, "post_game_highlights")["clips"]


@pytest.mark.parametrize("departure", (None, 597, 598, 610))
def test_support_is_a_decision_time_condition(departure):
    book = motion_exercise((980, 830), departure=departure)
    kinds = set(rows(book)[2]["practice"]["cues"])
    assert kinds == ({"tower", "support"} if departure in (598, 610) else {"tower"})


def test_fresh_enemy_during_withdrawal_does_not_make_a_second_retreat():
    def appear(i, point):
        if i < 2:
            return point
        other = replace(point.units[0], target=replace(point.units[0].target, entity=(190, 1)))
        return replace(point, units=(other, *point.units))

    before, action, after = rows(motion_exercise((850, 1100, 1300, 1450), change=appear))
    assert all(u["target"]["entity"] != (190, 1) for u in before["units"])
    assert any(e["kind"] == "enemy_visible" and e["end"]["second"] == 612 for e in action["events"])
    assert after["practice"]["cues"] == ["withdraw"]


def test_both_reveals_and_summary_validate_raw_motion_in_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("JS consumer requires Node.js")
    cases = []
    for path, expected in RUNS:
        book = motion_exercise(path)
        cases.append(
            dict(
                catalog=book.catalog(),
                library=dict(
                    guide=guide(),
                    topics=book.topics(),
                    archives=dict(viewer="disabled", maps="disabled"),
                ),
                layers=rows(book),
                summary=report(book, "post_game_summary"),
                expected=expected,
            )
        )
    subprocess.run(
        [node, Path(__file__).with_name("decision_continuous_motion.cjs")],
        input=json.dumps(cases).encode(),
        check=True,
        timeout=20,
    )
