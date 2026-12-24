"""One invented exercise per test book, separate from every scored schedule."""

import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_decision_center_service import isolate
from test_decision_journeys import missing_original_wave
from test_decision_service import running_service
from test_decision_stream import CONTEST_CASES, contest_case
from test_review_casebook import cli

from dota_items.workflow import decision_practice, decision_stream
from dota_items.workflow.decision_center import PracticeBook


def exercise(selection, case, source):
    """Short practice entry, real readers for the three separate stages and the summary."""
    ident = selection.selection_id
    adapter = SimpleNamespace(
        schedule=lambda: (selection,),
        observation=lambda _: case.point,
        activity=lambda _: case.action,
        results=lambda _: case.results,
        situation=source.situation,
        topics=lambda: {
            str(selection.player.match_id): dict.fromkeys(
                ("opening", "wave", "support", "objective"), ident
            )
        },
    )
    if hasattr(source, "timeline"):
        adapter.timeline = source.timeline
    return PracticeBook(adapter)


def verify(book, kind, scenario, monkeypatch, *, browser):
    isolate(monkeypatch)
    (selection,) = book.catalog()["items"]
    args = dict(selection_id=selection["selection_id"])
    summary = book.retrospective(dict(**args, purpose="post_game_summary"))
    highlights = book.retrospective(dict(**args, purpose="post_game_highlights"))
    assert summary["scheduled"] == highlights["scheduled"] == 1
    assert [c["kind"] for c in summary["clips"]] == ([kind] if kind else [])
    assert highlights["clips"] == ([dict(**args, second=selection["second"])] if kind else [])
    assert not book._views
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if port and browser:
        server = cli.make_center_server(0, book=book)
        with running_service(server):
            subprocess.run(
                [
                    "node",
                    Path(__file__).with_name("decision_continuous_browser.cjs"),
                    str(server.server_port),
                    port,
                    scenario,
                ],
                check=True,
                timeout=35,
            )


@pytest.mark.parametrize("scenario", CONTEST_CASES)
def test_two_independent_hits_and_an_optional_contest(scenario, monkeypatch):
    selection, case = contest_case(scenario)
    book = exercise(selection, case, decision_stream)
    verify(
        book,
        "contest" if CONTEST_CASES[scenario] else None,
        scenario,
        monkeypatch,
        browser=scenario in ("continuous", "missing_frame", "visibility_unknown", "tie"),
    )


@pytest.mark.parametrize("distance", [500, 501, 575])
@pytest.mark.parametrize("end", [10, 11, 12])
def test_a_payment_can_survive_without_a_positive_case(distance, end, monkeypatch):
    selection = next(s for s in decision_practice.schedule() if s.second == 715)
    case = missing_original_wave(end, distance)
    book = exercise(selection, case, decision_practice)
    verify(
        book,
        "clear_and_catch" if distance == 500 else None,
        f"lane-{distance}-{end}",
        monkeypatch,
        browser=distance in (500, 575),
    )
