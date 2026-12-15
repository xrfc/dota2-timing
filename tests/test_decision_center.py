"""Hermetic checks for the retrospective practice entry, independent of published archives."""

import json
import os
import shutil
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest
from test_decision_browser import rows
from test_decision_journeys import (
    ANOTHER_VISIT,
    HOLD_LANE,
    clear_at_cutoff,
    late_lane_credit,
    missing_original_wave,
    paid_before_detour,
    second_departure,
    shifted_membership,
    two_trips,
    two_visits,
)
from test_review_casebook import cli

from dota_items.contracts.decision_trace import Moment
from dota_items.data.decision_options import guide
from dota_items.workflow import decision_practice
from dota_items.workflow.decision_center import PracticeBook

HERE = Path(__file__).parent


def delayed_receipts():
    """Valid alternate histories. The receipts remain visible but lose the lesson."""
    for variant in ("pre_entry", "after_return", "early_clear", "after_passage"):
        book = PracticeBook()
        timely = variant in ("pre_entry", "after_return")
        t = 715 if timely else 785
        clue = "clear_and_catch" if timely else "late_wave"
        selection = next(s for s in decision_practice.schedule() if s.second == t)
        results = decision_practice.results(selection)
        trace = results.trace
        changed = []

        def at(offset, extra=0, trace=trace):
            a = trace.frames[offset].actor
            return Moment(a.second, a.tick + extra, a.net_tick + extra)

        for signal in trace.signals:
            if signal.kind == "neutral_gold":
                if variant == "pre_entry":
                    signal = replace(signal, occurred=at(2))
                if variant == "after_return":
                    signal = replace(signal, known=at(10, 1))
                if variant == "early_clear":
                    signal = replace(signal, occurred=at(4), known=at(4))
            if signal.kind == "camp_clear":
                if variant == "early_clear":
                    signal = replace(signal, occurred=at(5))
                if variant == "after_passage":
                    signal = replace(signal, known=at(11, 1))
            changed.append(signal)
        complete = trace.complete_channels
        if variant == "after_return":
            complete = complete - {(6, "neutral_gold"), (8, "neutral_gold")}
        other = replace(
            trace,
            signals=tuple(sorted(changed, key=lambda e: e.known.tick)),
            complete_channels=complete,
        )
        alt = replace(results, trace=other)
        book._read_results = lambda s, alt=alt: alt
        index = next(i for i, r in enumerate(book.catalog()["items"]) if r["second"] == t)
        data = rows(book, index + 1)
        assert clue not in data[2]["practice"]["cues"]
        assert data[2]["practice"]["facts"]["clear_confirmed"] is not None
        yield dict(index=index, layers=data, forbidden=clue)


def test_center_consumes_exact_stage_projections():
    node = shutil.which("node")
    debug = os.environ.get("DECISION_TEST_CDP_PORT")
    if not node and not debug:
        pytest.skip("JS consumer requires Node.js")
    assert node
    book = PracticeBook()
    menu = book.catalog()

    def projected(case):
        changed = PracticeBook()
        changed._observe = lambda s, p=case.point: p
        changed._read_action = lambda s, a=case.action: a
        changed._read_results = lambda s, r=case.results: r
        i = next(item["number"] for item in menu["items"] if item["second"] == 715)
        if case.action.trace.extra_camps:
            changed._source = SimpleNamespace(
                situation=decision_practice.situation,
                timeline=lambda _, a=case.action: dict(
                    span=30, lane=None, camps=[asdict(c) for c in a.trace.extra_camps]
                ),
            )
            changed._read_action = lambda s, a=case.action: replace(a, span=30)
        return dict(index=i - 1, layers=rows(changed, i))

    payload = dict(
        endpoints=[dict(offset=i, **projected(clear_at_cutoff(i))) for i in (0, 1, 29)],
        cutoffs=[
            dict(linked=distance == 500, **projected(missing_original_wave(end, distance)))
            for end in (10, 11, 12)
            for distance in (500, 501, 575)
        ]
        + [dict(linked=False, **projected(second_departure(i))) for i in (10, 11, 12)],
        waves=[projected(shifted_membership(bridge)) for bridge in (True, False)],
        late=[projected(late_lane_credit(path)) for path in (HOLD_LANE, ANOTHER_VISIT)],
        delayed=projected(paid_before_detour()),
        trips=[projected(case) for case in (two_trips(), two_visits(False), two_visits(True))],
        catalog=menu,
        library=dict(
            archives=dict(viewer="disabled", maps="disabled"), guide=guide(), topics=book.topics()
        ),
        examples=[rows(book, s["number"]) for s in menu["items"]],
        alternatives=list(delayed_receipts()),
        after=[
            book.retrospective(dict(selection_id=s["selection_id"], purpose=p))
            for s in menu["items"][:2]
            for p in ("post_game_highlights", "post_game_summary")
        ],
    )
    subprocess.run(
        [node, HERE / "decision_center_contract.cjs"],
        input=json.dumps(payload).encode(),
        timeout=20,
        check=True,
    )
    if debug:
        with cli.make_center_server(0) as server:
            worker = Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.02))
            worker.start()
            try:
                subprocess.run(
                    [node, HERE / "decision_center_browser.cjs", str(server.server_port), debug],
                    check=True,
                    timeout=180,
                )
            finally:
                server.shutdown()
                worker.join(timeout=5)
                assert not worker.is_alive()
