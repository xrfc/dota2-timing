"""Follow individual payments and entity generations through the practice center."""

import json
import os
import shutil
import subprocess
from dataclasses import replace
from itertools import permutations
from pathlib import Path

import pytest
from test_decision_browser import rows
from test_decision_center_service import isolate
from test_decision_counterexamples import exercise
from test_decision_highlights import SCHEDULE, evidence
from test_decision_journeys import variant
from test_decision_service import running_service
from test_decision_stream import contest_case
from test_review_casebook import cli

from dota_items.contracts.decision_trace import Moment
from dota_items.data.decision_flow import contest_probes
from dota_items.data.decision_options import guide
from dota_items.workflow import decision_practice, decision_stream

HERE = Path(__file__).parent


def change_frame(case, index, modify):
    """Change the same observation in both independently validated sources."""

    def rewrite(layer):
        frames = list(layer.trace.frames)
        if index < len(frames):
            frames[index] = modify(frames[index])
        return replace(layer, trace=replace(layer.trace, frames=tuple(frames)))

    return replace(case, action=rewrite(case.action), results=rewrite(case.results))


def replace_unit(case, index, key, *, hide=False):
    def rewrite(frame):
        def target(t):
            return replace(t, entity=(key[0], key[1] + 1)) if t.entity == key else t

        assert any(u.target.entity == key for u in frame.units)
        return replace(
            frame,
            units=tuple(
                replace(u, target=target(u.target))
                for u in frame.units
                if not (hide and u.target.entity == key)
            ),
            wave=tuple(target(t) for t in frame.wave if not (hide and t.entity == key)),
            focus=target(frame.focus) if frame.focus else None,
        )

    return change_frame(case, index, rewrite)


def duplicate(case, kind):
    original = case.results.trace.signals
    payment = next(s for s in original if s.kind == kind)
    return variant(case, (*original, replace(payment, ordinal=1, amount=12)))


def inspect_case(case, selection=SCHEDULE[715], source=decision_practice):
    book = exercise(selection, case, source)
    layers = rows(book)
    assert layers == tuple(book._witnesses(selection, case))
    _, action, outcome = layers
    summary = book.retrospective(
        dict(selection_id=selection.selection_id, purpose="post_game_summary")
    )
    selected = book.retrospective(
        dict(selection_id=selection.selection_id, purpose="post_game_highlights")
    )
    assert [c["second"] for c in selected["clips"]] == [c["second"] for c in summary["clips"]]
    for clip in summary["clips"]:
        assert tuple(clip["evidence"]) == layers
    return action, outcome, summary


@pytest.mark.parametrize("kind,amount", [("lane_gold", 53), ("neutral_gold", 44)])
def test_two_receipts_for_one_unit_are_amount_only(kind, amount):
    _, outcome, summary = inspect_case(duplicate(evidence(715), kind))
    assert outcome["windows"][2]["amounts"][kind] == dict(value=amount, complete=True)
    facts = outcome["practice"]["facts"]
    assert not facts["trips"][0]["catch"]
    assert facts["next_wave"]["credited"] is (kind != "lane_gold")
    assert outcome["practice"]["cues"] == []
    assert summary["clips"] == []


def test_same_index_different_life_between_release_and_receipt():
    case = replace_unit(evidence(715), 5, (411, 715))
    _, outcome, summary = inspect_case(case)
    assert outcome["windows"][2]["amounts"]["neutral_gold"]["value"] == 32
    assert outcome["practice"]["facts"]["camp_timing"]["clear"]
    assert not outcome["practice"]["facts"]["trips"][0]["catch"]
    assert outcome["practice"]["cues"] == []
    assert summary["clips"] == []


@pytest.mark.parametrize("status", ["continuous", "reverse", "tie", "delayed"])
def test_same_index_different_life_between_two_sources(status):
    s, case = contest_case(status)
    case = replace_unit(case, 2, (412, 1))
    action, outcome, summary = inspect_case(case, s, decision_stream)
    facts = outcome["practice"]["facts"]
    assert not facts["contest_pairs"][0]["joined"]
    assert outcome["practice"]["cues"] == []
    assert summary["clips"] == []
    pair = facts["contest_pairs"][0]
    change = next(e for e in action["events"] if e["event_id"] == pair["boundary"])
    assert (change["kind"], change["end"]["second"]) == ("neutral_observed", 738)
    assert change["target"]["entity"] == (412, 2)
    assert outcome["events"][0]["amount"] == 86
    assert contest_probes(action, outcome, facts) == dict(
        pairs=1, joined=0, crossing=1, false_join=0
    )
    pair["joined"] = True
    assert contest_probes(action, outcome, facts)["false_join"] == 1


@pytest.mark.parametrize("hide", [True, False])
def test_return_to_sight_or_a_different_index_does_not_break_the_link(hide):
    s, case = contest_case()
    changed = replace_unit(case, 2, (412 if hide else 413, 1), hide=hide)
    _, outcome, summary = inspect_case(changed, s, decision_stream)
    assert outcome["practice"]["cues"] == ["contest"]
    assert summary["clips"][0]["kind"] == "contest"
    same = replace_unit(evidence(715), 5, (411, 715), hide=True)
    _, outcome, _ = inspect_case(same)
    assert outcome["practice"]["cues"] == ["clear_and_catch"]


def additional_unit(frame, unit, *, wave=False):
    return replace(
        frame,
        units=tuple(sorted((*frame.units, unit), key=lambda u: u.target.entity)),
        wave=(*frame.wave, unit.target) if wave else frame.wave,
    )


def later_life(case, index, entity, source_index):
    frame = case.results.trace.frames[source_index]
    unit = next(u for u in frame.units if u.target.entity[0] == entity[0])
    other = replace(unit, target=replace(unit.target, entity=entity))
    return change_frame(case, index, lambda p: additional_unit(p, other))


def test_replacement_after_the_facts_before_receipt_and_confirmation():
    s, case = contest_case("delayed")
    later = later_life(case, 4, (412, 2), 1)
    _, outcome, _ = inspect_case(later, s, decision_stream)
    assert outcome["practice"]["cues"] == ["contest"]
    case = later_life(evidence(715), 14, (361, 716), 13)
    trace = case.results.trace
    receipt = replace(
        trace.signals[-1],
        received=Moment.at(trace.frames[15].actor),
        known=Moment.at(trace.frames[20].actor),
    )
    _, outcome, _ = inspect_case(variant(case, (*trace.signals[:-1], receipt)))
    assert outcome["practice"]["cues"] == ["clear_and_catch"]


def separate_lane_payment(order=(0, 1, 2)):
    case = evidence(715)
    trace = case.results.trace
    original = trace.signals[-1]
    other = replace(original.target, entity=(362, 715))
    unit = replace(trace.frames[13].units[-1], target=other)
    case = change_frame(case, 13, lambda p: additional_unit(p, unit, wave=True))
    payments = (
        replace(original, ordinal=order[0]),
        replace(original, ordinal=order[1], amount=12),
        replace(original, ordinal=order[2], amount=33, target=other),
    )
    return variant(case, (*trace.signals[:-1], *payments))


@pytest.mark.parametrize("order", tuple(permutations(range(3))))
def test_only_an_independent_lane_receipt_can_complete_the_catch(order):
    _, outcome, summary = inspect_case(separate_lane_payment(order))
    (trip,) = outcome["practice"]["facts"]["trips"]
    actual = next(e for e in outcome["events"] if e["event_id"] == trip["catch"][-1])
    assert actual["target"]["entity"] == (362, 715)
    assert (actual["amount"], actual["ordinal"]) == (33, order[2])
    assert summary["clips"][0]["figures"]["lane_20"] == dict(value=86, complete=True)


def test_the_same_index_with_a_new_serial_can_have_its_own_payment():
    case = later_life(evidence(715), 11, (361, 714), 13)
    trace = case.results.trace
    old = decision_practice._event(trace.frames, 11, "lane_gold", 361, 12, known=20)
    case = variant(case, (*trace.signals, old))
    _, outcome, summary = inspect_case(case)
    (trip,) = outcome["practice"]["facts"]["trips"]
    actual = next(e for e in outcome["events"] if e["event_id"] == trip["catch"][-1])
    assert actual["target"]["entity"] == (361, 715)
    assert summary["clips"][0]["figures"]["lane_20"] == dict(value=53, complete=True)


def delayed_duplicate():
    case = duplicate(evidence(715), "lane_gold")
    trace = case.results.trace
    receipt = replace(
        trace.signals[-1],
        received=Moment.at(trace.frames[16].actor),
        known=Moment.at(trace.frames[21].actor),
    )
    return variant(case, (*trace.signals[:-1], receipt), exclude=((20, "lane_gold"),))


def test_delayed_duplicate_withdraws_attribution_but_does_not_enter_an_earlier_total():
    _, outcome, summary = inspect_case(delayed_duplicate())
    assert outcome["windows"][2]["amounts"]["lane_gold"] == dict(value=41, complete=False)
    assert outcome["windows"][3]["amounts"]["lane_gold"] == dict(value=53, complete=True)
    assert summary["clips"] == []


def test_invalid_log_order_or_ordinal_is_a_source_error_before_totals():
    trace = duplicate(evidence(715), "lane_gold").results.trace
    rows_ = trace.signals
    repeated = replace(rows_[-1], ordinal=0, known=Moment.at(trace.frames[20].actor))
    for bad in ((*rows_[:-1], repeated), (*rows_[:-2], *reversed(rows_[-2:]))):
        with pytest.raises(ValueError, match="Duplicate or unordered"):
            replace(trace, signals=bad)


def test_focus_receipt_is_ambiguous_but_independent_damage_remains():
    _, outcome, summary = inspect_case(duplicate(evidence(610), "lane_gold"), SCHEDULE[610])
    assert "costly_hit" not in outcome["practice"]["cues"]
    assert "survival" in outcome["practice"]["cues"]
    assert "costly_hit" not in summary["clips"][0]["also"]
    assert outcome["windows"][0]["amounts"]["lane_gold"]["value"] == 54


def test_no_reappearing_life_in_the_independent_release_and_death_ledger():
    with pytest.raises(ValueError, match="generation"):
        replace_unit(evidence(750), 2, (412, 5))


def delayed_record():
    """Observed successor before the original victim's payment record arrives."""
    case = later_life(evidence(750), 4, (412, 6), 3)
    original = case.results
    records = original.neutral_records
    start, end = (Moment.at(f.actor) for f in original.trace.frames[4:6])
    late = replace(records[-1], at=start, elapsed=start.tick - case.point.actor.tick)
    (interval,) = original.neutral_intervals
    delayed = replace(
        interval, start=start, end=end, receipts=(replace(interval.receipts[0], received=start),)
    )
    return replace(
        case,
        results=replace(
            original, neutral_records=(*records[:-1], late), neutral_intervals=(delayed,)
        ),
    )


def test_new_neutral_after_a_recorded_death_does_not_erase_a_valid_payment():
    case = delayed_record()
    _, outcome, _ = inspect_case(case, SCHEDULE[750])
    assert outcome["attack_income"]["targets"][1]["gold"] == 18
    assert outcome["attack_income"]["records"][-1]["at"]["second"] == 754


def independent_neutral():
    case = duplicate(evidence(715), "neutral_gold")
    original = case.results.trace.frames[4].units[-1]
    other = replace(original, target=replace(original.target, entity=(412, 715)))
    for i in (4, 5, 6):
        case = change_frame(case, i, lambda p: additional_unit(p, other))
    action = case.action.trace
    s = action.signals
    shot = replace(decision_practice._event(action.frames, 4, "attack", 412), ordinal=1)
    payment = replace(
        decision_practice._event(action.frames, 6, "neutral_gold", 412, 23), ordinal=2
    )
    return variant(case, (*case.results.trace.signals, payment), actions=(s[0], shot, *s[1:]))


def test_another_neutral_with_one_shot_and_one_payment_can_still_be_verified():
    action, outcome, summary = inspect_case(independent_neutral())
    (trip,) = outcome["practice"]["facts"]["trips"]
    witnesses = {e["event_id"]: e for e in (*action["events"], *outcome["events"])}
    assert [witnesses[k]["target"]["entity"] for k in trip["catch"][2:4]] == [(412, 715)] * 2
    assert summary["clips"][0]["figures"]["neutral_20"] == dict(value=67, complete=True)


def scenario_books():
    s, case = contest_case()
    for name, exercise_case, expected in [
        ("contest", case, True),
        ("split", replace_unit(case, 2, (412, 1)), False),
        ("hidden", replace_unit(case, 2, (412, 1), hide=True), True),
        ("other", replace_unit(case, 2, (413, 1)), True),
    ]:
        yield name, exercise(s, exercise_case, decision_stream), expected
    for name, exercise_case, expected in [
        ("ordinary", evidence(715), True),
        ("lane", duplicate(evidence(715), "lane_gold"), False),
        ("neutral", duplicate(evidence(715), "neutral_gold"), False),
        ("delayed", delayed_duplicate(), False),
        ("changed", replace_unit(evidence(715), 5, (411, 715)), False),
        ("separate", separate_lane_payment(), True),
        ("another", independent_neutral(), True),
        ("focus", duplicate(evidence(610), "lane_gold"), True),
        ("record", delayed_record(), True),
    ]:
        t = exercise_case.point.actor.second
        yield name, exercise(SCHEDULE[t], exercise_case, decision_practice), expected


def test_node_recomputes_proofs_from_the_layers_and_each_retrospective_card(monkeypatch):
    isolate(monkeypatch)
    node = shutil.which("node")
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if not node and not port:
        pytest.skip("JS consumer requires Node.js")
    assert node
    scenarios = {}
    for name, book, expected in scenario_books():
        catalog = book.catalog()
        args = dict(selection_id=catalog["items"][0]["selection_id"])
        summary = book.retrospective(dict(**args, purpose="post_game_summary"))
        assert bool(summary["clips"]) == expected
        scenarios[name] = dict(
            catalog=catalog,
            library=dict(
                guide=guide(),
                topics=book.topics(),
                archives=dict(viewer="disabled", maps="disabled"),
            ),
            layers=rows(book),
            summary=summary,
            highlights=book.retrospective(dict(**args, purpose="post_game_highlights")),
        )
        if port and name in {"lane", "split", "changed", "separate", "another"}:
            server = cli.make_center_server(0, book=book)
            with running_service(server):
                subprocess.run(
                    [
                        node,
                        HERE / "decision_target_identity_browser.cjs",
                        str(server.server_port),
                        port,
                        name,
                    ],
                    timeout=35,
                    check=True,
                )
    subprocess.run(
        [node, HERE / "decision_target_identity.cjs"],
        input=json.dumps(scenarios),
        text=True,
        timeout=20,
        check=True,
    )
