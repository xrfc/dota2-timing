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
from test_decision_service import request, ticket
from test_decision_trace import point, signal
from test_review_casebook import cli

from dota_items.contracts.decision_trace import Activity, Results, Trace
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

    dead = tuple(point(i, start=selection.second, life="dead") for i in range(9))
    evidence = signal(dead, 0, "death")
    late = replace(evidence.occurred, tick=evidence.occurred.tick + 1)
    yield projection(dead, (replace(evidence, occurred=late, known=late),))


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
        evidence=list(evidence_cases()),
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
                    check=True,
                    timeout=120,
                )
            finally:
                server.shutdown()
                worker.join(timeout=5)
                assert not worker.is_alive()
