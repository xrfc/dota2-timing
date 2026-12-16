"""A sealed public entry, a hostile local client and a real Chromium walkthrough."""

import json
from hashlib import sha256
from http.client import HTTPMessage
from types import SimpleNamespace

import pytest
from decision_cdp import browser_port, walkthrough
from decision_loopback import cli, request, running_service, ticket

from dota_items.workflow.decision_match import MatchBook


def checked(response):
    status, headers, data = response
    assert status == 200
    assert headers["X-Review-SHA256"] == sha256(data).hexdigest()
    assert headers["Cache-Control"] == "no-store"
    return json.loads(data), headers.get("X-Review-Ticket")


@pytest.fixture(autouse=True)
def no_local_archives(monkeypatch):
    def forbidden(*_):
        pytest.fail("Synthetic server tried to open archives")

    monkeypatch.setattr(cli, "_archive", forbidden)
    monkeypatch.setattr(cli, "_maps_module", forbidden)


@pytest.fixture
def service():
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
        assert b"/match-coach.js" in data and b"/match-coach-view.js" in data
        assert headers["Referrer-Policy"] == "no-referrer"
    for path in ("/match-coach.js", "/match-coach-view.js"):
        status, headers, data = service(path)
        assert status == 200 and "javascript" in headers["Content-Type"]
        assert "X-Review-Ticket" not in headers and b"carry-coaching-report" not in data
    for url in (
        "/match/?answer=assist",
        "/match/?case=" + item["selection_id"] + "&text=q",
        "/match/summary",
        "/match/results",
        "/match/../README.md",
        "/match-audit",
        "/coaching-audit",
        "/match/coaching-audit",
        "/match/decision-coaching-001.json",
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


@pytest.fixture
def rejected_post():
    # Run the real routing and body framing with the header and body arriving
    # separately. The dummy book has no way to grant a ticket.
    with cli._serve(0, {}, "/unused", book=object()) as server:
        handler = object.__new__(server.RequestHandlerClass)
        handler.server = server
        handler.path = "/action"
        handler.headers = HTTPMessage()
        handler.headers["Host"] = f"127.0.0.1:{server.server_port}"
        handler.headers["Content-Type"] = "application/json"
        handler.headers["Content-Length"] = "4"
        statuses = []
        handler.send_error = statuses.append
        yield handler, statuses


@pytest.mark.parametrize("code", [400, 403, 404])
def test_rejection_precedes_bounded_discard_of_split_post(rejected_post, code):
    handler, statuses = rejected_post
    if code != 403:
        handler.headers["Origin"] = "http://" + handler.headers["Host"]
    if code == 404:
        handler.path = "/unregistered"
    if code == 400:
        handler.headers.replace_header("Content-Type", "text/plain")
    reads = []
    waits = []

    def split(size):
        assert statuses == [code] and len(reads) < 2
        reads.append(size)
        return b"xx"

    handler.rfile = SimpleNamespace(read1=split)
    handler.connection = SimpleNamespace(settimeout=waits.append)
    handler.do_POST()
    assert statuses == [code] and reads == [4, 2]
    assert len(waits) == 2 and 0 < waits[1] <= waits[0] <= 0.25


@pytest.mark.parametrize("length", [None, "0", "-1", "1025", "4", "chunked"])
def test_rejection_never_drains_an_unbounded_or_ambiguous_body(rejected_post, length):
    handler, statuses = rejected_post
    if length == "chunked":
        handler.headers["Transfer-Encoding"] = length
    else:
        if length != "4":
            del handler.headers["Content-Length"]
        if length is not None:
            handler.headers["Content-Length"] = length
    handler.do_POST()
    assert statuses == [403]


@pytest.mark.parametrize("stop", ["deadline", "eof", "timeout", "reset"])
def test_rejected_body_cannot_extend_the_wait_or_change_the_reply(rejected_post, stop, monkeypatch):
    handler, statuses = rejected_post
    ticks = iter([0, 0.05, 0.26])
    monkeypatch.setattr(cli, "monotonic", lambda: next(ticks), raising=False)
    waits = []

    def interrupted(size):
        assert statuses == [403] and size == 4
        if stop == "deadline":
            return b"x"
        if stop == "eof":
            return b""
        raise TimeoutError if stop == "timeout" else ConnectionResetError

    handler.rfile = SimpleNamespace(read1=interrupted)
    handler.connection = SimpleNamespace(settimeout=waits.append)
    handler.do_POST()
    assert statuses == [403] and waits == [pytest.approx(0.2)]


def test_match_browser():
    port = browser_port()
    server = cli.make_center_server(0)
    with running_service(server):
        walkthrough(server, port, "match")


def test_match_browser_recovery():
    port = browser_port()
    server = cli.make_center_server(0)
    with running_service(server):
        walkthrough(server, port, "challenge")


def test_continuous_browser_when_enabled():
    port = browser_port()
    server = cli.make_center_server(0)
    with running_service(server):
        walkthrough(server, port, "continuous")
