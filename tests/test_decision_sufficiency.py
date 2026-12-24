"""Manual boundary ledger. These checks never use the local review attachments."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from test_decision_highlights import evidence, run
from test_decision_stream import contest_case, stream

from dota_items.data.decision_case import outcome_view
from dota_items.data.decision_flow import contest_probes
from dota_items.workflow.decision_center import PracticeBook

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_reference_table_matches_the_sealed_counts():
    trace = json.loads((DOCS / "acceptance/decision-continuous-trace-001.json").read_bytes())
    article = (DOCS / "carry-transition.md").read_text().split("### 哪些片段没有进入前五")[1]
    lines = [
        line.split("|")[1:-1]
        for line in article.split("57 条仍在")[0].splitlines()
        if line.startswith("| ")
    ]
    for label, row in zip(
        ("301", "302", "303", "合计"), [*trace["matches"], trace["total"]], strict=True
    ):
        (cells,) = [line for line in lines if line[0].strip() == label]
        values = [list(map(int, re.findall(r"\d+", c))) for c in cells]
        assert values[1] == [row["trigger_seconds"], row["scheduled"]]
        assert values[2] == row["triggers_by_stage"]
        if row["independent_references"]:
            assert values[3][:5] == row["reference_coverage"]
        else:
            assert "无参照" in cells[3] and row["reference_coverage"] == [0] * 5
        assert values[4] == [row["no_trigger_complete_20s"], row["no_trigger_incomplete_20s"]]
    assert trace["total"]["reference_coverage"] == [
        sum(m["reference_coverage"][i] for m in trace["matches"]) for i in range(5)
    ]


@pytest.mark.parametrize("offset,expected", [(3, True), (4, True), (29, True), (30, False)])
def test_contest_uses_occurrence_buckets_even_when_reception_is_late(offset, expected):
    selection, case = contest_case()
    a, b = case.action.trace, case.results.trace
    frames = list(a.frames[:4])
    for second in range(740, 747):
        p, t = frames[3], stream._clock(second)
        frames.append(
            replace(p, actor=replace(p.actor, second=second, tick=t.tick, net_tick=t.net_tick))
        )
    t = stream._clock(743 + offset // 30, offset % 30)
    hit = replace(b.signals[0], occurred=t, received=stream._clock(745), known=stream._clock(746))
    assert t.tick - a.signals[0].occurred.tick == 177 + offset
    other = replace(
        case,
        action=replace(case.action, trace=replace(a, frames=tuple(frames))),
        results=replace(case.results, trace=replace(b, frames=tuple(frames), signals=(hit,))),
    )
    _, action, result = PracticeBook(stream)._witnesses(selection, other)
    assert ("contest" in result["practice"]["cues"]) is expected
    checked = contest_probes(action, result, result["practice"]["facts"])
    assert checked["pairs"] == checked["joined"] == int(expected)


def _damaged(value, complete):
    case = evidence(610)
    trace = case.results.trace
    hits = [s for s in trace.signals if s.kind == "damage_received"]
    others = [s for s in trace.signals if s.kind != "damage_received"]
    if value is not None:
        others.append(replace(hits[0], amount=value))
    channels = trace.complete_channels
    if not complete:
        channels = channels - {(6, "damage_received")}
    updated = replace(
        trace,
        signals=tuple(sorted(others, key=lambda s: (s.known.tick, s.ordinal))),
        complete_channels=channels,
    )
    return replace(case, results=replace(case.results, trace=updated))


@pytest.mark.parametrize(
    "value,complete,status",
    [
        (338, False, "yes"),
        (300, False, "yes"),
        (299, False, "unknown"),
        (299, True, "no"),
        (None, False, "unknown"),
        (None, True, "no"),
    ],
)
def test_threshold_and_complete_amount_are_different_questions(value, complete, status):
    from dota_items.data.decision_sufficiency import assess_thresholds

    case = _damaged(value, complete)
    item = assess_thresholds(outcome_view(case))["received_300"]
    assert item["status"] == status and item["complete"] is complete
    assert item["value"] == (0 if complete and value is None else value)
    assert ("survival" in {c.kind for c in run(case)}) == (status == "yes")
    assert ("costly_hit" in {c.kind for c in run(case)}) == (value is not None and value >= 200)


def incomplete_counter(index, value):
    case = evidence(645)

    def change(layer):
        frames = list(layer.trace.frames)
        p = frames[index]
        frames[index] = replace(p, actor=replace(p.actor, last_hits=value))
        return replace(layer, trace=replace(layer.trace, frames=tuple(frames)))

    return replace(case, action=change(case.action), results=change(case.results))


def test_same_actor_monotone_endpoints_and_unknown_middle():
    from dota_items.data.decision_sufficiency import assess_thresholds

    middle = incomplete_counter(4, None)
    item = assess_thresholds(outcome_view(middle))["zero_hits"]
    assert item == {"status": "yes", "value": 0, "complete": False}
    assert "low_creep" in {c.kind for c in run(middle)}
    assert (
        assess_thresholds(outcome_view(incomplete_counter(8, None)))["zero_hits"]["status"]
        == "unknown"
    )
    assert assess_thresholds(outcome_view(evidence(610)))["zero_hits"]["status"] == "no"
    with pytest.raises(ValueError, match="Decreasing"):
        incomplete_counter(4, 0)
    conflicting = outcome_view(middle)
    conflicting["samples"][5]["last_hits"] += 1
    assert assess_thresholds(conflicting)["zero_hits"]["status"] == "conflict"


# Independently encoded channel cards. Removing even a single required channel
# invalidates that particular path, possibly leaving a different path intact.
LEDGER = {
    "survival": (
        "continuous_6s harm event_clocks complete_log",
        "observed_life death event_clocks",
    ),
    "costly_hit": ("focus continuous_6s unit_payment harm event_clocks attribution complete_log",),
    "clear_and_catch": (
        "unit_channel camp_geometry wave visits attack unit_payment clear event_clocks attribution",
    ),
    "withdraw": ("adjacent continuous_8s tower harm death event_clocks complete_log",),
    "contest": ("unit_channel visits attack damage_handles event_clocks attribution",),
    "late_wave": (
        "unit_channel camp_geometry continuous_20s wave visits clear money "
        "event_clocks complete_log",
    ),
    "tower": ("adjacent tower sightings",),
    "support": ("adjacent tower support",),
    "no_replacement": ("unit_channel continuous_20s wave money event_clocks complete_log",),
    "low_creep": ("focus continuous_8s last_hits_8s money event_clocks complete_log",),
    "changed": ("unit_channel wave camp_seen sightings",),
    "movement": (
        "unit_channel wave",
        "camp_geometry visits attack event_clocks",
        "unit_channel wave other_area",
    ),
}


@pytest.mark.parametrize("key", LEDGER)
def test_miniature_ledger_removes_one_item_at_a_time(key):
    from dota_items.data.decision_requirements import material

    alternatives = [set(path.split()) | {"located", "selected_entity"} for path in LEDGER[key]]
    for i, channels in enumerate(alternatives):
        assert i in material(key, channels)
        for field in channels:
            assert i not in material(key, channels - {field})
    combined = set.union(*alternatives)
    assert material(key, combined) == tuple(range(len(alternatives)))
    assert not material(key, set())


def test_synthetic_evidence_audit_is_anonymous_and_frozen():
    from dota_items.storage import json_bytes
    from dota_items.workflow.decision_evidence import evidence_audit

    report = evidence_audit()
    assert sum(r["scheduled"] for r in report["single"]) == 13
    assert sum(r["scheduled"] for r in report["continuous"]) == 900
    reference = json.loads((DOCS / "acceptance/decision-continuous-trace-001.json").read_bytes())
    for m, expected in zip(report["continuous"], reference["matches"], strict=True):
        assert m["match"] == expected["match"]
        assert m["starts_with_cue"] == expected["trigger_seconds"]
        for k, v in m["cues"].items():
            assert v["triggered"] == expected["by_rule"][k][0]
            assert v["triggered"] == v["on_complete_20s"] + v["on_incomplete_20s"]
            assert v["windows_with_direct_origin"] >= v["distinct_direct_origins"]
    capture = report["capture"]
    assert capture["sources"]["joint"]["creep_6s"] == dict(qualified_damage=1, positive_payments=1)
    assert capture["receipts"]["creep_6s"]["joint"] == 4
    for row in [capture, *capture["matches"]]:
        assert all(
            r["states"]["unknown"] == row["scheduled"] and r["triggered"] is None
            for r in row["full_rules"].values()
        )
    assert capture["questions"]["low_lane_counter"]["states"] == dict(
        yes=5, no=4, unknown=8991, conflict=0
    )
    assert json_bytes(report) == (DOCS / "acceptance/decision-evidence-001.json").read_bytes()


@pytest.mark.parametrize("scenario", ["bound", "insufficient", "cumulative", "endpoint"])
def test_evidence_reaches_the_consumer_and_the_opt_in_card(scenario, monkeypatch):
    import os
    import subprocess

    from test_decision_center_service import isolate
    from test_decision_counterexamples import exercise
    from test_decision_highlights import SCHEDULE
    from test_decision_service import running_service
    from test_review_casebook import cli

    from dota_items.workflow import decision_practice

    isolate(monkeypatch)
    case = {
        "bound": lambda: _damaged(338, False),
        "insufficient": lambda: _damaged(100, False),
        "cumulative": lambda: incomplete_counter(4, None),
        "endpoint": lambda: incomplete_counter(8, None),
    }[scenario]()
    selected = SCHEDULE[case.point.actor.second]
    book = exercise(selected, case, decision_practice)
    point, action, outcome = book._witnesses(selected, case)
    assert "thresholds" not in point["practice"] and "thresholds" not in action
    summary = book.retrospective(
        dict(purpose="post_game_summary", selection_id=selected.selection_id)
    )
    for clip in summary["clips"]:
        assert clip["evidence"] == [point, action, outcome]
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if port:
        server = cli.make_center_server(0, book=book)
        with running_service(server):
            subprocess.run(
                [
                    "node",
                    Path(__file__).with_name("decision_sufficiency_browser.cjs"),
                    str(server.server_port),
                    port,
                    scenario,
                ],
                check=True,
                timeout=30,
            )
