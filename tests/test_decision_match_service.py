"""A sealed public entry, a hostile local client and a real Chromium walkthrough."""

import json
import os
import shutil
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
from test_decision_service import request, running_service, ticket
from test_review_casebook import cli

from dota_items.workflow.decision_match import MatchBook


def checked(response):
    status, headers, data = response
    assert status == 200
    assert headers["X-Review-SHA256"] == sha256(data).hexdigest()
    assert headers["Cache-Control"] == "no-store"
    return json.loads(data), headers.get("X-Review-Ticket")


@pytest.fixture
def service(monkeypatch):
    def forbidden(*_):
        pytest.fail("Synthetic server tried to open archives")

    monkeypatch.setattr(cli, "_archive", forbidden)
    monkeypatch.setattr(cli, "_maps_module", forbidden)
    with running_service(cli.make_center_server(0)) as fetch:
        yield fetch


def test_two_old_modes_link_the_public_schedule_without_future(service):
    for path in ("/", "/continuous/"):
        assert b'href="/match/"' in service(path)[2]
    c, _ = checked(service("/match/catalog.json"))
    assert c == MatchBook().catalog() and len(c["items"]) == 160
    item = c["items"][0]
    assert len(checked(service("/match/guide.json"))[0]) == 13
    for path in ("/match/", "/match/?case=" + item["selection_id"]):
        status, headers, data = service(path)
        assert status == 200 and b"match-checks.js" in data and b"case_id" not in data
        assert headers["Referrer-Policy"] == "no-referrer"
    for url in (
        "/match/?answer=assist",
        "/match/?case=" + item["selection_id"] + "&text=q",
        "/match/summary",
        "/match/results",
        "/match/../README.md",
        "/match-audit",
        "/match/reference.json",
        "/match/highlights",
        "/match/observation",
    ):
        assert service(url)[0] == 404


def test_three_tickets_do_not_unlock_another_mode_or_post_game(service):
    req = request(MatchBook())
    p, one = checked(service("/match/observation", req))
    assert service("/match/observation", req)[0] == 409
    a = ticket(p, one, req)
    for endpoint in ("/action", "/continuous/action", "/match/outcome"):
        assert service(endpoint, a)[0] == 409
    assert service("/match/action", dict(a, estimate=3))[0] == 422
    assert service("/match/action", a, headers={"Origin": None})[0] == 403
    action, two = checked(service("/match/action", a))
    assert one != two and "windows" not in action
    assert service("/match/action", a)[0] == 409
    r = dict(selection_id=p["selection_id"], purpose="post_game_highlights")
    assert service("/match/highlights", dict(r, comment="private"))[0] == 422
    picks, _ = checked(service("/match/highlights", r))
    assert len(picks["clips"]) == 5 and "evidence" not in picks
    # The shortlist is deliberately location-only. Reconcile its ordering with
    # the retained trace even if this is the first retrospective request.
    assert picks["positions"] == [1, 0, 2, 0, 3, 0, 4, 0, 5] + [0] * 7
    assert all(set(c) == {"selection_id", "second"} for c in picks["clips"])
    full, _ = checked(service("/match/highlights", dict(r, purpose="post_game_summary")))
    assert len(full["evidence"]) == 16
    o, last = checked(service("/match/outcome", ticket(p, two, req)))
    before, orders, result = full["evidence"][0]
    assert before == p and last is None
    assert action == orders
    # The summary keeps the true overlap. No command, result, clock or
    # reference from the next exercise may enter the practice responses.
    assert any(e["kind"] == "payment" and e["index"] == 1 for e in result["events"])
    assert o == {**result, "events": [e for e in result["events"] if e["index"] == 0]}
    assert service("/match/outcome", ticket(p, two, req))[0] == 409


def test_match_browser():
    script = Path(__file__).with_name("decision_match_browser.cjs")
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if port:
        server = cli.make_center_server(0)
        with running_service(server):
            subprocess.run(["node", script, str(server.server_port), port], check=True, timeout=360)
    elif shutil.which("node"):
        subprocess.run(["node", "--check", script], check=True)


def test_match_browser_recovery():
    script = Path(__file__).with_name("decision_match_browser.cjs")
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if port:
        server = cli.make_center_server(0)
        with running_service(server):
            subprocess.run(
                ["node", script, str(server.server_port), port, "challenge"],
                check=True,
                timeout=120,
            )
    elif shutil.which("node"):
        subprocess.run(["node", "--check", script], check=True)
