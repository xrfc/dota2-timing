"""Future-only perturbations of one and the same public observer, also over CDP."""

import json
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_decision_match import moment
from test_decision_service import request, running_service, ticket
from test_review_casebook import cli

from dota_items.contracts.decision_match import clock
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook

CHANGES = {"hidden": 0, "money": 1, "death": 7, "buyback": 7, "order": 5}


def later(s, change):
    rows = world.results(s)
    if change in ("death", "buyback"):
        basis = next(e for e in world.results(moment(405, 7)) if e.kind == change)
        # Change one future fact without changing a seal, an order, or an
        # observable enemy in the initial view. The player already withdrew.
        when = clock(s.anchor + 17, 1)
        additional = replace(
            basis, player=s.player, ordinal=771, occurred=when, received=when, known=when
        )
        return (*rows, additional)
    if change == "money":
        return tuple(
            replace(e, value=63) if e.kind == "payment" and e.index == s.index else e for e in rows
        )
    if change == "hidden":
        # The opponent only becomes visible in the first spot packet.
        return tuple(
            replace(e, xy=(100, -3780)) if e.kind == "spot" and e.occurred[0] == 21 else e
            for e in rows
        )
    return rows[::-1] if change == "order" else rows


def exercise(change=None):
    def results(s):
        if change is not None and s.player.match_id == 401 and CHANGES[change] == s.index:
            return later(s, change)
        return world.results(s)

    return MatchBook(
        SimpleNamespace(
            schedule=world.schedule, state=world.state, activity=world.activity, results=results
        )
    )


@pytest.mark.parametrize("change", CHANGES)
def test_future_changes_do_not_affect_first_identity_choices_or_commands(change):
    def run(book):
        req = request(book, n=CHANGES[change] * 2 + 1)
        p, first = book.reveal("observation", req)
        a, second = book.reveal("action", ticket(p, first, req))
        o, _ = book.reveal("outcome", ticket(p, second, req))
        return book.catalog(), p, a, o

    base, variant = run(exercise()), run(exercise(change))
    assert variant[:-1] == base[:-1]
    assert (variant[-1] == base[-1]) == (change == "order")
    if change == "order":
        s = moment(index=CHANGES[change])
        assert later(s, change) != world.results(s)
    if change in ("death", "buyback"):
        goal = "alive" if change == "death" else "buyback"
        assert base[-1]["windows"][-1]["goals"][goal] != variant[-1]["windows"][-1]["goals"][goal]
    if change == "money":
        assert variant[-1]["windows"][1]["cash"] == 63
    if change == "hidden":
        assert variant[1]["state"]["seen"] == []
        assert variant[-1]["events"][0]["xy"] == [100, -3780]


def test_first_view_text_network_map_and_accessibility_tree():
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    script = Path(__file__).with_name("decision_match_isolation.cjs")
    if not port:
        if shutil.which("node"):
            subprocess.run(["node", "--check", script], check=True)
        return

    def snapshots(name, change=None):
        server = cli.make_center_server(0, journey=exercise(change))
        with running_service(server):
            output = subprocess.check_output(
                ["node", script, str(server.server_port), port, name], timeout=100
            )
        return json.loads(output)

    for name in CHANGES:
        # Death and buyback share a chapter. Each control must start in
        # a fresh tab, or a previous reveal correctly marks it as revision.
        first, second = snapshots(name)[name], snapshots(name, name)[name]
        assert set(first) == {
            "before",
            "decision",
            "network",
            "catalog",
            "map",
            "ax",
            "order",
            "action",
            "result",
        }
        assert {k: v for k, v in first.items() if k != "result"} == {
            k: v for k, v in second.items() if k != "result"
        }
        assert (first["result"] == second["result"]) == (name == "order")
    print("CDP compared 5 paired future-only changes, including the full accessibility tree")
