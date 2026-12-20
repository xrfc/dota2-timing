"""The two journeys share the interface, never a ticket, a result or the answer key."""

import json
import shutil
import subprocess
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from decision_cdp import browser_port, walkthrough
from decision_loopback import cli, request, running_service, ticket

from dota_items.contracts.decision_match import TRANSFER_MATCHES
from dota_items.data.decision_match_ranking import rank, spread
from dota_items.data.decision_match_timing import timing
from dota_items.workflow import decision_transfer_cases as cases
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_transfer import TransferBook


def test_transfer_registration_and_all_browser_calculations():
    node = shutil.which("node")
    if node is None:
        pytest.skip("JS practice comparison requires Node.js")
    book = TransferBook()
    with running_service(cli.make_center_server(0)) as fetch:
        contract = fetch("/transfer-contract.js")[2].decode()
        catalog = json.loads(fetch("/transfer/catalog.json")[2])
        assert catalog == book.catalog()
    games = []
    for m in TRANSFER_MATCHES:
        moments = book.freeze(m)
        item = moments[0][1]["item"]

        def after(purpose, key=item["selection_id"]):
            return book.retrospective(dict(purpose=purpose, selection_id=key))

        summary = after("post_game_summary")
        games.append(
            dict(
                item=item,
                summary=summary,
                brief=after("post_game_highlights"),
                study=spread(rank(summary["evidence"])),
                waits=[
                    [
                        timing(point.selection, p["state"], wait=t)
                        for t in range(p["forecast"]["span"] + 1)
                    ]
                    for point, p in moments
                ],
            )
        )
    payload = dict(
        games=games,
        catalog=catalog,
        contract=contract,
        original=MatchBook().catalog(),
        premise=cases.register("plan")["blocks"]["premise"],
    )
    raw = subprocess.check_output(
        [node, Path(__file__).with_name("decision_match_transfer.cjs")],
        input=json.dumps(payload).encode(),
        timeout=60,
    )
    assert json.loads(raw) == [24, 384, 9408]


def _ok(response):
    code, headers, raw = response
    assert code == 200
    assert headers["X-Review-SHA256"] == sha256(raw).hexdigest()
    assert headers["Cache-Control"] == "no-store"
    return json.loads(raw), headers.get("X-Review-Ticket")


def test_same_tab_two_independent_reveals_and_no_access_to_later_registers(monkeypatch):
    read = cases.register
    calls = []

    def table(name):
        calls.append(name)
        assert name not in ("reference", "plan")
        return read(name)

    monkeypatch.setattr(cases, "register", table)
    monkeypatch.setattr(cli, "_archive", lambda: pytest.fail("Archive read"))
    with running_service(cli.make_center_server(0)) as fetch:
        assert b'href="/transfer/"' in fetch("/")[2]
        assert b"/transfer-contract.js" in fetch("/transfer/")[2]
        assert b"/transfer-contract.js" not in fetch("/match/")[2]
        for uri in (
            "results",
            "observations",
            "highlights",
            "reference.json",
            "transfer-audit",
            "decision-transfer-events-001.json",
            "../match/catalog.json",
            "?case=511",
            "?case=" + "0" * 64 + "&guess=yes",
        ):
            assert fetch("/transfer/" + uri)[0] == 404
        r1 = request(TransferBook())
        r2 = request(MatchBook())
        assert calls == []
        p1, t1 = _ok(fetch("/transfer/observation", r1))
        p2, t2 = _ok(fetch("/match/observation", r2))
        assert p1["item"]["match_id"] == 501 and p2["item"]["match_id"] == 401
        assert t1 != t2 and p1["case_id"] != p2["case_id"]
        assert calls == ["observations"]
        for uri, copy in (
            ("/transfer/action", ticket(p2, t2, r2)),
            ("/match/action", ticket(p1, t1, r1)),
            ("/transfer/outcome", ticket(p1, t1, r1)),
        ):
            assert fetch(uri, copy)[0] == 409
        assert fetch("/transfer/action", dict(ticket(p1, t1, r1), guess="yes"))[0] == 422
        assert calls == ["observations"]
        a, second = _ok(fetch("/transfer/action", ticket(p1, t1, r1)))
        assert a["events"] and "windows" not in a and second != t1
        assert calls == ["observations", "commands"]
        assert fetch("/transfer/action", ticket(p1, t1, r1))[0] == 409
        out, done = _ok(fetch("/transfer/outcome", ticket(p1, second, r1)))
        assert all(e["index"] == 0 for e in out["events"])
        assert calls == ["observations", "commands", "events"] and done is None
        assert fetch("/transfer/outcome", ticket(p1, second, r1))[0] == 409
        assert fetch("/match/action", ticket(p2, t2, r2))[0] == 200
        old = dict(purpose="post_game_summary", selection_id=r2["selection_id"])
        assert fetch("/transfer/highlights", old)[0] == 409
        summary, _ = _ok(fetch("/transfer/highlights", dict(old, selection_id=r1["selection_id"])))
        assert summary["evidence"][0][0] == p1
        assert any(e["index"] == 1 for e in summary["evidence"][0][2]["events"])
        assert all(row[0]["item"]["match_id"] == 501 for row in summary["evidence"])


def test_later_departure_does_not_change_earlier_observation_or_command():
    class Changed(cases.TransferSource):
        def results(self, s):
            return tuple(
                replace(e, xy=(6000, 6000)) if e.kind == "station" else e
                for e in super().results(s)
            )

    def sample(source):
        book = TransferBook(source)
        r = request(book)
        before, t = book.reveal("observation", r)
        act, t = book.reveal("action", ticket(before, t, r))
        after, _ = book.reveal("outcome", ticket(before, t, r))
        return before, act, after["windows"][2]["goals"]["contact"]["status"]

    initial, act, status = sample(cases.TransferSource())
    before, command, changed = sample(Changed())
    assert (before, command) == (initial, act)
    assert (status, changed) == ("yes", "no")


def test_transfer_browser():
    port = browser_port()
    server = cli.make_center_server(0)
    with running_service(server):
        walkthrough(server, port, "transfer")
