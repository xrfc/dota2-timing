"""Synthetic Python/JS parity, optionally on dedicated local Chromium, without replay data."""

import json
import os
import shutil
import subprocess
from dataclasses import replace
from itertools import product
from pathlib import Path
from threading import Thread

import pytest
from test_decision_income import conflicting_credit, conflicting_payment, contested_results
from test_decision_service import request, ticket
from test_decision_trace import point, signal
from test_review_casebook import cli

from dota_items.contracts.decision_case import Readiness
from dota_items.contracts.decision_trace import Activity, Moment, Results, Trace
from dota_items.data.decision_case import decision_at
from dota_items.workflow import decision_demo as demo
from dota_items.workflow.decision_case import DecisionBook

HERE = Path(__file__).parent


def rows(book, n=1):
    req = request(book, n=n, rev=n)
    before, first = book.reveal("observation", req)
    action, token = book.reveal("action", ticket(before, first, req))
    end, _ = book.reveal("outcome", ticket(before, token, req))
    return before, action, end


def partial_sources():
    selection = demo.schedule()[0]

    def projections(action, results):
        return rows(
            DecisionBook((selection,), demo.observation, lambda _: action, lambda _: results)
        )

    origin = demo.results(selection).trace
    frames = origin.frames[:10]
    yield projections(None, None)
    yield projections(None, demo.results(selection))
    yield projections(demo.activity(selection), None)
    for changes in (
        {"position": (3000, -4300)},
        {"entity": (100, 9)},
        {"position": None, "status": "position_unknown"},
    ):
        sample = frames[3]
        replacement = replace(sample, actor=replace(sample.actor, **changes), focus=None)
        trace = Trace(frames[:3] + (replacement,) + frames[4:])
        yield projections(Activity(trace), Results(trace))
    # A later endpoint must not fill a missing earlier sample.
    sample = frames[6].actor
    gap = decision_at(
        replace(
            sample,
            status="missing_frame",
            tick=None,
            net_tick=None,
            entity=None,
            position=None,
            health=None,
            mana=None,
            last_hits=None,
        ),
        None,
        resource_index=0,
        camp=frames[0].camp,
    )
    trace = Trace(frames[:6] + (gap,) + frames[7:])
    yield projections(Activity(trace), Results(trace))


def evidence_cases():
    """Use the same selected slot for a life/log matrix, including gaps after an event."""
    selection = demo.schedule()[0]

    def projection(frames, events=(), complete=frozenset()):
        action = Activity(Trace(frames))
        result = Results(Trace(frames, events, complete))
        return rows(
            DecisionBook((selection,), lambda _: frames[0], lambda _: action, lambda _: result)
        )

    states = ("located", "dying", "dead", "life_unknown")
    later = ("located", "dying", "dead", "missing_frame")
    for at, after, logged, full in product(states, later, (False, True), (False, True)):
        frames = tuple(
            point(i, start=selection.second, life=status)
            for i, status in enumerate(["located"] * 6 + [at, after, "located"])
        )
        events = (signal(frames, 6, "death"),) if logged else ()
        channels = frozenset({(6, "death"), (8, "death")}) if full else frozenset()
        yield projection(frames, events, channels)

    # Late receipt from a previous excursion must not certify the next return.
    frames = tuple(
        point(i, x, start=selection.second)
        for i, x in enumerate((0, 400, 800, 1000, 1000, 700, 250, 600, 770, 350))
    )
    for known in (4, 8):
        yield projection(frames, (signal(frames, 4, "camp_clear", site=9, known=known),))
    # The hero left and returned but stayed out of the camp that was cleared.
    outside = tuple(
        point(i, x, start=selection.second) for i, x in enumerate((0, 400, 650, 720, 720, 680, 250))
    )
    yield projection(outside, (signal(outside, 4, "camp_clear", site=9),))
    # A delayed death log cuts the *first* excursion at event time. A log
    # predating the departure must not invalidate this return on arrival.
    clear = signal(frames, 4, "camp_clear", site=9)
    for when in (3, 1):
        yield projection(frames, (clear, signal(frames, when, "death", known=8)))

    dead = tuple(point(i, start=selection.second, life="dead") for i in range(9))
    evidence = signal(dead, 0, "death")
    late = replace(evidence.occurred, tick=evidence.occurred.tick + 1)
    yield projection(dead, (replace(evidence, occurred=late, known=late),))


def feedback_cases():
    """Observation gaps and event order counterexamples for the player's explanations."""
    selection = demo.schedule()[0]

    def view(first, action=None, result=None):
        return rows(DecisionBook((selection,), lambda _: first, lambda _: action, lambda _: result))

    def at(i=0, **kwargs):
        return point(i, start=selection.second, **kwargs)

    skill = Readiness(skill_slot=0, learned=True, cooldown_s=0, mana_cost=125)
    near = at(wave=0.05, enemy=20, ally=1, neutral=1000)
    unknown = replace(near.actor, mana=None)
    # A confirmed death can precede the first usable opponent sample.
    later = tuple(
        at(i, enemy=200 if i == 8 else None, life="dead" if i >= 6 else "located") for i in range(9)
    )
    # Two independent sources. The outcome trace ends before the observed camp entry.
    visit = tuple(at(i, x=x) for i, x in enumerate((0, 550, 350, 700, 960)))
    recovered = (at(life="missing_frame"), *visit[1:])
    # The same enemy index can acquire a different serial between adjacent samples.
    # The camp includes the boundary at x=875. A gap never establishes a second entry.
    replacement = at(1, x=875, enemy=500)
    old, *rest = replacement.units
    new = replace(old, target=replace(old.target, entity=(old.target.entity[0], 21)))
    crossings = (
        at(x=550, enemy=500),
        replace(replacement, units=(new, *rest)),
        at(2, x=874, enemy=400),
        at(3, life="missing_frame"),
        at(4, x=875, enemy=350, serial=8),
    )
    return dict(
        position=view(at(life="position_unknown")),
        no_wave=view(replace(near, wave=(), camp=None)),
        feed=view(replace(at(wave=None), unit_feed=False)),
        near=view(replace(near, readiness=skill)),
        unknown=view(replace(near, actor=unknown, readiness=skill)),
        unlearned=view(replace(near, readiness=replace(skill, learned=False, mana_cost=0))),
        down=view(at(life="dying")),
        late_enemy=view(
            later[0],
            Activity(Trace(later)),
            Results(Trace(later, (signal(later, 6, "death"),))),
        ),
        short_result=view(visit[0], Activity(Trace(visit)), Results(Trace(visit[:2]))),
        no_clock=view(recovered[0], Activity(Trace(recovered)), Results(Trace(recovered[:1]))),
        crossings=view(crossings[0], Activity(Trace(crossings)), Results(Trace(crossings))),
        inside=view(at(x=875, wave=875, neutral=875, ally=875, enemy=875)),
    )


def income_cases():
    """Use actual server projections as browser controls, including missing and late evidence."""
    selection = next(s for s in demo.schedule() if s.second == 864)
    action, outcome = demo.activity(selection), demo.results(selection)
    original = outcome.neutral_records
    first, second, third = action.trace.signals

    def view(activity=action, result=outcome):
        book = DecisionBook(demo.schedule(), demo.observation, lambda _: activity, lambda _: result)
        return rows(book, demo.schedule().index(selection) + 1)

    def strikes(signals):
        return replace(action, trace=replace(action.trace, signals=signals))

    def modified(key, **changes):
        return replace(
            outcome,
            neutral_records=tuple(replace(r, **changes) if r.id == key else r for r in original),
        )

    yield view(None)
    yield view(result=None)
    yield view(strikes((first, third)))
    yield view(strikes((first, replace(second, attack=None), third)))
    yield view(
        strikes(
            (first, replace(second, attack=replace(second.attack, method="melee_start")), third)
        )
    )
    yield view(result=replace(outcome, neutral_intervals=()))
    yield view(result=modified(12, cause="spell", parent=None))
    yield view(result=modified(12, hero=replace(original[0].hero, entity=(75, 6))))
    yield view(result=modified(15, parent=None, target=None))
    yield view(result=modified(19, amount=19))
    yield view(result=modified(13, parent=99))
    yield view(result=modified(16, cause="attack", parent=3))
    ally = tuple(
        replace(r, hero=replace(r.hero, entity=(76, 9)), slot=1) if r.id == 14 else r
        for r in original
        if r.id != 15
    )
    yield view(result=replace(outcome, neutral_records=ally))
    for contested in contested_results():
        yield view(result=contested)
    for delta in (0, 1, 2):
        yield view(result=conflicting_payment(delta))
    for parent in (13, 997):
        yield view(result=conflicting_credit(parent=parent))
    for kind in ("damage", "death", "credit", "payment"):
        yield view(
            result=replace(outcome, neutral_records=tuple(r for r in original if r.kind != kind))
        )
    before, later = outcome.neutral_intervals
    for start in (None, 379):
        yield view(
            result=replace(outcome, neutral_intervals=(replace(before, gold_before=start), later))
        )
    extra = replace(original[4], id=27, parent=None, target=None, ordinal=1, amount=6)
    total = replace(before, gold_before=374, receipts=(replace(before.receipts[0], gold=32),))
    yield view(
        result=replace(
            outcome, neutral_records=(*original, extra), neutral_intervals=(total, later)
        )
    )
    # Delay recognition without changing the order in which the attacks actually occurred.
    yield view(
        strikes((first, third, replace(second, known=Moment.at(action.trace.frames[7].actor))))
    )
    at, after = (Moment.at(outcome.trace.frames[i].actor) for i in (6, 7))
    receipt = replace(later.receipts[0], received=at)
    late = replace(later, start=at, end=after, receipts=(receipt,))
    yield view(result=replace(modified(19, at=at, elapsed=180), neutral_intervals=(before, late)))


def test_browser_projections_use_server_contract():
    node = shutil.which("node")
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if not node and not port:
        pytest.skip("JS consumer requires Node.js")
    assert node
    book = demo.synthetic_book()
    records = dict(
        catalog=book.catalog(),
        examples=[rows(book, n) for n in range(1, len(demo.schedule()) + 1)],
        extras=list(partial_sources()),
        income=list(income_cases()),
        evidence=list(evidence_cases()),
        feedback=feedback_cases(),
    )
    subprocess.run(
        [node, HERE / "decision_contract.cjs"],
        input=json.dumps(records).encode(),
        check=True,
        timeout=20,
    )
    if port:
        with cli.make_synthetic_server(0) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            worker.start()
            try:
                subprocess.run(
                    [node, HERE / "decision_browser.cjs", str(server.server_port), port],
                    input=json.dumps({k: records[k] for k in ("feedback", "income")}).encode(),
                    check=True,
                    timeout=120,
                )
            finally:
                server.shutdown()
                worker.join(timeout=5)
                assert not worker.is_alive()
