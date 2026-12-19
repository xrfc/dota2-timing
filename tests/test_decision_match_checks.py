"""Exercise the browser checker with public projections, without a DOM or a server."""

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_decision_match_bridge import (
    _alter_confirmations,
    _alter_observations,
    _alternate_victim,
)

from dota_items.contracts.decision_match import clock
from dota_items.workflow import decision_match_world as source
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_match_bridge import departure_events


def consume(**payload):
    node = shutil.which("node")
    if node is None:
        pytest.skip("JS consumer requires Node.js")
    subprocess.run(
        [node, Path(__file__).with_name("decision_match_checks.cjs")],
        input=json.dumps(payload).encode(),
        check=True,
        timeout=30,
    )


def test_individual_layers_through_ticketed_reveals():
    book = MatchBook()
    catalog = book.catalog()
    rows = []
    for item in catalog["items"]:
        req = dict(
            tab="a" * 32,
            revision=item["number"],
            number=item["number"],
            selection_id=item["selection_id"],
        )
        p, ticket = book.reveal("observation", req)
        req.update(case_id=p["case_id"], ticket=ticket)
        a, req["ticket"] = book.reveal("action", req)
        o, _ = book.reveal("outcome", req)
        assert all(e["index"] == item["index"] for e in a["events"] + o["events"])
        ids = {e["id"] for e in a["events"] + o["events"]}
        for window in o["windows"]:
            assert set(window["receipts"]) <= ids
            assert all(set(g["refs"]) <= ids for g in window["goals"].values())
        rows.append([p, a, o])
    assert len(rows) == 160
    consume(catalog=catalog, rows=rows)


def test_frozen_summaries_and_display_order():
    book = MatchBook()
    catalog = book.catalog()
    frozen = book.freeze()
    rows = book.witnesses(frozen)
    assert len(rows) == 160
    summaries, highlights = [], []
    for i in range(0, len(rows), 16):
        key = rows[i][0]["selection_id"]
        report = book.retrospective(dict(selection_id=key, purpose="post_game_summary"))
        assert report["evidence"] == rows[i : i + 16]
        summaries.append(report)
        highlights.append(
            book.retrospective(dict(selection_id=key, purpose="post_game_highlights"))
        )
    consume(catalog=catalog, summaries=summaries, highlights=highlights)


def test_sparse_projection_rechecks_in_browser_code():
    book = MatchBook()
    frozen = [
        row
        for row in book.freeze()
        if row[1]["item"]["match_id"] in (401, 405, 406, 407, 410)
        and row[1]["item"]["topic"] != "exit"
    ]
    consume(catalog=book.catalog(), sparse=book.witnesses(frozen))


def test_changed_departure_sources_on_both_adjacent_prompts(monkeypatch):
    # Read the altered observations through the public bridge, never a cached
    # chapter from another test. The JS consumer has separate expected labels.
    def read(s, commands):
        start, stop = clock(s.second), clock(s.second + (10 if commands else 30))
        return tuple(
            e
            for e in departure_events(s.player, commands)
            if start < e.occurred and e.known <= stop
        )

    book = MatchBook(
        SimpleNamespace(
            schedule=source.schedule,
            state=source.state,
            activity=lambda s: read(s, True),
            results=lambda s: read(s, False),
        )
    )

    def departure_pair():
        return book.witnesses([r for r in book.freeze(401) if r[1]["item"]["topic"] == "exit"])

    variants = {}
    for change in (
        "no_damage",
        "reentry",
        "successor",
        "predecessor",
        "unseen",
        "after_payment",
        "late_clear",
        "tied_clear",
        "late_neutral",
        "tied_neutral",
        "simultaneous",
        "early_wave",
        "wave_gap",
        "too_far",
        "jump",
        "no_position",
        "gap",
        "later_gap",
        "later_departure",
    ):
        with monkeypatch.context() as altered:
            _alter_observations(altered, change)
            _alter_confirmations(altered, change)
            variants[change] = departure_pair()
    for site in ("lane", "camp"):
        for valid_first in (False, True):
            with monkeypatch.context() as altered:
                _alternate_victim(altered, site, valid_first)
                variants[f"{site}_{int(valid_first)}"] = departure_pair()
    consume(catalog=book.catalog(), variants=variants)
