"""One same-origin service, using only fixture publications and practice timelines."""

import json
import os
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from test_carry_chronology_routes import PARENT, SINGLE, maps
from test_carry_chronology_routes import app as app
from test_casebook_viewer import synthetic as synthetic
from test_decision_service import request, running_service, ticket
from test_review_casebook import cli

from dota_items.storage import json_bytes
from dota_items.workflow.decision_center import PracticeBook, practice_audit

ROOT = Path(__file__).parents[1]


def forbidden(*args, **kwargs):
    pytest.fail("Practice unexpectedly opened an external source")


def isolate(monkeypatch):
    for name in ("_archive", "_maps_module"):
        monkeypatch.setattr(cli, name, forbidden)


@pytest.fixture
def center(monkeypatch):
    isolate(monkeypatch)
    book = PracticeBook()
    service = cli.make_center_server(0, book=book)
    service.review_instance = "instance"
    with running_service(service) as get:
        yield get, book


def checked(response):
    code, headers, raw = response
    assert code == 200
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["X-Review-SHA256"] == sha256(raw).hexdigest()
    assert headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    return json.loads(raw), headers.get("X-Review-Ticket")


def test_no_exposure_on_entry_or_schedule(center, monkeypatch):
    get, book = center
    for method in ("_observe", "_read_action", "_read_results"):
        monkeypatch.setattr(book, method, forbidden)
    menu, _ = checked(get("/catalog.json"))
    assert menu == book.catalog()
    info, _ = checked(get("/library.json"))
    assert info["archives"] == dict(viewer="disabled", maps="disabled")
    payload = json_bytes((menu, info))
    for word in (
        "cues",
        "risks",
        "eligible",
        "actual",
        "summary",
        "outcome",
        "reference",
        "point_id",
    ):
        assert ('"' + word + '"').encode() not in payload
    assert len(menu["items"]) == 13 and len(info["guide"]) == 13
    code, headers, html = get("/")
    assert code == 200 and "复盘中心".encode() in html
    assert b"case_id" not in html and b"last_hit_delta" not in html
    assert headers.get("X-Review-Instance") is None
    code, headers, head = get("/", method="HEAD")
    assert code == 200 and head == b"" and int(headers["Content-Length"]) == len(html)
    assert headers["X-Review-Instance"] == "instance"
    assert get("/?case=" + menu["items"][0]["selection_id"])[2] == html
    for path in (
        "/viewer.html",
        "/viewer-catalog.json",
        "/single/",
        "/wave/",
        "/arrival/",
        "/window/",
        "/../README.md",
        "/catalog.json?x",
        "/?",
        "/?clip=" + "a" * 64,
        "/action",
        "/highlights",
        "/outcome",
        "/observation",
        "/receipt.json",
        "/summary",
        "/center-audit",
    ):
        assert get(path)[0] == 404
    for path in (
        "/center.js",
        "/center.css",
        "/center-panels.js",
        "/center-schema.js",
        "/decision-income.js",
        "/decision-trips.js",
        "/decision-schema.js",
        "/decision-panels.js",
        "/decision.css",
    ):
        assert get(path)[0] == 200


def test_stage_order_bookmarks_and_retroactive_calls_are_independent(center):
    fetch, book = center
    selection = request(book)
    point, first = checked(fetch("/observation", selection))
    assert len(point["practice"]["options"]) == 13
    follow = ticket(point, first, selection)
    assert fetch("/outcome", follow)[0] == 409
    assert fetch("/action", dict(follow, reason="not stored"))[0] == 422
    assert fetch("/action", dict(follow, revision=True))[0] == 422
    assert fetch("/action", dict(follow, tab="f" * 32))[0] == 409
    assert fetch("/action", dict(follow, selection_id=request(book, 2)["selection_id"]))[0] == 409
    action, second = checked(fetch("/action", follow))
    assert "practice" not in action and "windows" not in action and first != second
    assert fetch("/action", follow)[0] == 409
    opts = dict(purpose="post_game_highlights", selection_id=selection["selection_id"])
    data, none = checked(fetch("/highlights", opts))
    assert none is None and len(data["clips"]) == 5
    assert all(set(c) == {"second", "selection_id"} for c in data["clips"])
    result, none = checked(fetch("/outcome", ticket(point, second, selection)))
    assert none is None and result["practice"]["cues"]
    assert fetch("/outcome", ticket(point, second, selection))[0] == 409
    new = request(book, n=2, rev=2)
    new_point, first = checked(fetch("/observation", new))
    assert new_point["practice"]["situation"]["role"] == "no_assignment"
    assert fetch("/action", ticket(point, first, new))[0] == 409
    assert fetch("/observation", selection)[0] == 409
    after, none = checked(
        fetch("/highlights", dict(selection_id=new["selection_id"], purpose="post_game_summary"))
    )
    assert none is None and len(after["clips"]) == 2
    assert all(
        set(c) == {"second", "selection_id", "kind", "category", "also", "figures", "evidence"}
        for c in after["clips"]
    )
    assert {c["selection_id"] for c in data["clips"]}.isdisjoint(
        c["selection_id"] for c in after["clips"]
    )


@pytest.mark.parametrize(
    "headers,status",
    [
        ({"Host": "external.invalid"}, 403),
        ({"Origin": None}, 403),
        ({"Origin": "null"}, 403),
        ({"Origin": "https://invalid.example"}, 403),
        ({"Forwarded": "for=127.0.0.1"}, 403),
        ({"X-Forwarded-Host": "127.0.0.1"}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
        ({"Content-Type": "text/plain"}, 400),
    ],
)
def test_post_is_local_and_explicit(center, headers, status, monkeypatch):
    get, book = center
    monkeypatch.setattr(book, "_observe", forbidden)
    req = dict(selection_id=request(book)["selection_id"], purpose="post_game_summary")
    assert get("/highlights", req, headers=headers)[0] == status


def test_invalid_payload_never_reads_a_clip(center, monkeypatch):
    get, book = center
    monkeypatch.setattr(book, "_observe", forbidden)
    req = dict(selection_id=request(book)["selection_id"], purpose="post_game_summary")
    for bad in (
        dict(req, answer="none"),
        dict(req, match_id=201),
        dict(req, purpose="forecast"),
        dict(req, purpose=True),
        {},
        b"[]",
    ):
        assert get("/highlights", bad)[0] == 422
    assert get("/highlights", dict(req, selection_id="f" * 64))[0] == 409
    assert get("/highlights", b'{"purpose":1,"purpose":2}')[0] == 400
    assert get("/highlights", b"x" * 1025)[0] == 400
    assert get("/highlights?summary", req)[0] == 404


def test_failure_in_final_presentation_keeps_only_current_ticket(center, monkeypatch):
    get, book = center
    req = request(book)
    p, a = checked(get("/observation", req))
    _, token = checked(get("/action", ticket(p, a, req)))
    current = ticket(p, token, req)
    old = book._present

    def fail(*args):
        raise ValueError("untrusted layer")

    monkeypatch.setattr(book, "_present", fail)
    assert get("/outcome", current)[0] == 422
    monkeypatch.setattr(book, "_present", old)
    assert checked(get("/outcome", current))[0]["stage"] == "outcome"
    assert get("/outcome", current)[0] == 409


@pytest.mark.parametrize(
    "viewer_ok,maps_ok", [(True, True), (True, False), (False, True), (False, False)]
)
def test_optional_archives_are_pinned_independently(
    synthetic, app, monkeypatch, viewer_ok, maps_ok
):
    # Reuse the actual v2 publisher and all four in-memory map fixtures.
    monkeypatch.setattr(cli, "DEFAULT", synthetic)
    monkeypatch.setattr(cli, "_maps_module", lambda: maps)

    def load(root):
        assert root == synthetic.parents[1]
        return app.books, app.catalogs, app.links

    def review(root, books, catalogs):
        assert (books, catalogs) == (app.books, app.catalogs)
        if not maps_ok:
            raise ValueError("invalid map presentation")
        return app.review

    monkeypatch.setattr(maps, "load_reports", load)
    monkeypatch.setattr(maps, "load_review", review)
    if not viewer_ok:
        (synthetic / "receipt.json").write_bytes(b"invalid")
    with running_service(cli.make_center_server(0, with_local=True)) as get:
        info, _ = checked(get("/library.json"))
        assert info["archives"] == dict(
            viewer="ready" if viewer_ok else "unavailable",
            maps="ready" if maps_ok else "unavailable",
        )
        assert checked(get("/catalog.json"))[0] == PracticeBook().catalog()
        assert get("/viewer.html")[0] == (200 if viewer_ok else 404)
        assert get("/?clip=" + "a" * 64)[0] == (200 if viewer_ok else 404)
        assert get("/?case=" + "a" * 64)[0] == 200
        assert get("/index.html")[0] == 404
        assert get("/casebook.js")[0] == 404
        assert get("/receipt.json")[0] == 404
        if viewer_ok:
            assert b"/viewer.js" in get("/viewer.html")[2]
            assert "matches" in checked(get("/viewer-catalog.json"))[0]
        for path in ("/single/", "/wave/", "/window/", "/arrival/"):
            assert get(path)[0] == (200 if maps_ok else 404)
        if maps_ok:
            assert get("/single/?case=" + SINGLE)[0] == 200
            assert get("/single/chronology/" + SINGLE)[0] == 200
            assert get("/wave/chronology/" + PARENT)[0] == 200
            assert get("/single/", headers={"Referer": "https://elsewhere.invalid/"})[0] == 403
            assert get("/single/?case=unknown")[0] == 404
            assert get("/single/app.js")[2] == b"registered client"
            path = app.single[0] / "public" / "app.js"
            app.records[path] = b"modified"
            assert get("/single/app.js")[0] == 409
            assert get("/")[0] == 200


@pytest.mark.parametrize(
    "argv",
    [
        ["center", "--directory", "."],
        ["center-audit", "--directory", "."],
        ["center-audit", "--with-local"],
        ["evidence-audit", "--directory", "."],
        ["evidence-audit", "--with-local"],
        ["evidence-audit", "--details"],
        ["synthetic", "--with-local"],
        ["view", "--open-windows"],
    ],
)
def test_separate_launchers(argv, monkeypatch):
    isolate(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", *argv])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


def test_windows_launch_binds_this_head_only(monkeypatch):
    isolate(monkeypatch)
    monkeypatch.setattr(
        sys, "argv", ["review_casebook.py", "center", "--open-windows", "--port", "0"]
    )
    probes = []

    def probe(command, *, timeout, check):
        from urllib.request import ProxyHandler, Request, build_opener

        body = command[-1]
        assert "$url='http://127.0.0.1:" in body
        url = body.split("$url='", 1)[1].split("'", 1)[0]
        assert url.endswith("/") and "/single/" not in url
        with build_opener(ProxyHandler({})).open(
            Request(url, method="HEAD"), timeout=5
        ) as response:
            marker = response.headers["X-Review-Instance"]
            assert marker and marker in body and response.read() == b""
        assert timeout == 20 and check
        probes.append(url)
        raise KeyboardInterrupt

    monkeypatch.setattr(maps.subprocess, "run", probe)
    cli.main()
    assert len(probes) == 1
    command = (ROOT / "scripts/open_review_center.cmd").read_text(encoding="ascii")
    assert "center --port 0 --open-windows %local%" in command
    assert 'set "local="' in command and " --exec /usr/bin/env " in command
    with pytest.raises(ValueError):
        cli.open_windows(None, entry="https://invalid.example/")


def test_report_regenerated_without_archives(monkeypatch, capsysbinary):
    isolate(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "center-audit"])
    cli.main()
    report = capsysbinary.readouterr().out
    assert report == json_bytes(practice_audit())
    previous = (ROOT / "docs/acceptance/decision-center-synthetic-001.json").read_bytes()
    assert report == (ROOT / "docs/acceptance/decision-center-synthetic-002.json").read_bytes()
    # This projection revision must not change the original 13 scores or identities.
    assert json.loads(previous)["matches"] == json.loads(report)["matches"]


def test_public_checkout_alone_can_host_and_recompute_without_site_packages(tmp_path):
    # Re-run the real CLI in an empty working directory with no site-packages.
    cli_path = ROOT / "scripts/review_casebook.py"
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
    raw = subprocess.run(
        [sys.executable, "-S", str(cli_path), "center-audit"],
        check=True,
        capture_output=True,
        cwd=tmp_path,
        env=env,
        timeout=20,
    )
    assert raw.stdout == json_bytes(practice_audit())
    probe = """
from http.client import HTTPConnection
from threading import Thread
import runpy, sys
scope=runpy.run_path(sys.argv[1])
with scope["make_center_server"](0) as server:
    server.timeout=4
    worker=Thread(target=server.handle_request)
    worker.start()
    connection=HTTPConnection("127.0.0.1",server.server_port,timeout=4)
    connection.request("GET","/")
    reply=connection.getresponse()
    assert reply.status==200 and b'center.js' in reply.read()
    connection.close()
    worker.join(5)
    assert not worker.is_alive()
assert "dota_items.workflow.review_casebook" not in sys.modules
assert "dota_items.sources.gem_replay" not in sys.modules
"""
    subprocess.run(
        [sys.executable, "-S", "-c", probe, str(cli_path)],
        check=True,
        cwd=tmp_path,
        env=env,
        timeout=20,
    )
    assert not list(tmp_path.iterdir())


def test_continuous_practice_is_independent_and_never_serves_reference_or_answers(center):
    fetch, short = center
    root = "/continuous/"
    menu, _ = checked(fetch(root + "catalog.json"))
    assert len(menu["items"]) == 900
    assert checked(fetch(root + "library.json"))[0]["archives"] == dict(
        maps="disabled", viewer="disabled"
    )
    first = next(i for i in menu["items"] if (i["match_id"], i["second"]) == (301, 613))
    assert fetch(root + "?case=" + first["selection_id"])[2] == fetch("/")[2]
    for endpoint in (
        "../catalog.json",
        "?case=bad",
        "?clip=" + "f" * 64,
        "reference.json",
        "summary",
        "continuous-audit",
        "outcome",
    ):
        assert fetch(root + endpoint)[0] == 404
    criteria = dict(
        tab="e" * 32, revision=1, number=first["number"], selection_id=first["selection_id"]
    )
    assert fetch("/observation", criteria)[0] == 422
    assert fetch("/observation", dict(criteria, number=1))[0] == 409
    assert fetch(root + "observation", request(short))[0] == 409
    point, token = checked(fetch(root + "observation", criteria))
    assert point["practice"]["timeline"]["lane"] == [0, -4300]
    assert "trips" not in point["practice"]
    auth = ticket(point, token, criteria)
    assert fetch(root + "outcome", auth)[0] == 409
    assert fetch(root + "action", dict(auth, choice="enter"))[0] == 422
    assert fetch("/action", dict(auth, number=1))[0] == 409
    motion, token = checked(fetch(root + "action", auth))
    assert motion["span"] == 30 and all(
        "amount" not in e or e["amount"] is None for e in motion["events"]
    )
    result, _ = checked(fetch(root + "outcome", ticket(point, token, criteria)))
    trip = result["practice"]["facts"]["trips"][0]
    assert len(trip["catch"]) == 7
    summary, _ = checked(
        fetch(
            root + "highlights",
            dict(selection_id=point["selection_id"], purpose="post_game_summary"),
        )
    )
    assert (summary["scheduled"], len(summary["clips"])) == (300, 5)
    clip = next(c for c in summary["clips"] if c["second"] == 613)
    assert clip["evidence"] == [point, motion, result]
    assert (
        fetch("/highlights", dict(selection_id=point["selection_id"], purpose="post_game_summary"))[
            0
        ]
        == 409
    )
    assert "reference" not in summary and not short._views


def test_continuous_browser_when_enabled(monkeypatch):
    # The per-second protocol tests run even without Chromium.
    isolate(monkeypatch)
    port = os.environ.get("DECISION_TEST_CDP_PORT")
    if port:
        server = cli.make_center_server(0)
        with running_service(server):
            subprocess.run(
                [
                    "node",
                    Path(__file__).with_name("decision_continuous_browser.cjs"),
                    str(server.server_port),
                    port,
                ],
                check=True,
                timeout=240,
            )
    elif shutil.which("node"):
        subprocess.run(
            ["node", "--check", Path(__file__).with_name("decision_continuous_browser.cjs")],
            check=True,
        )
