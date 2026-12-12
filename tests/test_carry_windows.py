"""Windows handoff checks without opening a socket, process or browser."""

import re
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
import test_carry_chronology_routes as routes

maps = routes.maps
synthetic = routes.app


def test_instance_marker_requires_successful_head_of_the_new_service(synthetic, monkeypatch):
    marker = "d" * 32
    key = "X-Review-Instance"
    ordinary = synthetic.build()
    assert key not in ordinary("/single/", method="HEAD")[0]

    def bind(address, handler):
        return routes.capture(address, handler, marker=marker)

    monkeypatch.setattr(maps, "ThreadingHTTPServer", bind)
    read = synthetic.build()
    headers, body = read("/single/", method="HEAD")
    assert not body and headers[key] == marker
    for path, method, status in [
        ("/wave/", "HEAD", 200),
        ("/single/", "GET", 200),
        ("/single/catalog.json", "HEAD", 200),
        ("/single/nope", "HEAD", 404),
    ]:
        assert key not in read(path, method=method, status=status)[0]
    assert key not in read("/single/", host="example.invalid", method="HEAD", status=403)[0]


@pytest.mark.parametrize(
    "args", [["serve"], ["verify", "--with-single"], ["audit"], ["audit-counters"]]
)
def test_windows_opt_in_requires_linked_maps(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["review_carry_maps.py", *args, "--open-windows"])
    monkeypatch.setattr(maps, "load_reports", lambda *_: pytest.fail("Must not read reports"))
    with pytest.raises(SystemExit) as exc:
        maps.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("failure", ["no_ps", "wrong_service", "timeout", "interrupted", "opened"])
def test_worker_closes_after_browser_failure_or_interruption(monkeypatch, failure):
    running = Event()
    stop = Event()
    closed = Event()

    def serve():
        running.set()
        stop.wait(10)
        closed.set()

    service = SimpleNamespace(server_port=58271, serve_forever=serve, shutdown=stop.set)

    def probe(argv, *, timeout, check):
        assert running.wait(2) and timeout == 20 and check
        assert argv[0].endswith("/powershell.exe")
        assert argv[1:-1] == ["-NoProfile", "-NonInteractive", "-Command"]
        ps = argv[-1]
        assert re.fullmatch("[0-9a-f]{32}", service.review_instance)
        assert "http://127.0.0.1:58271/single/" in ps
        assert service.review_instance in ps and "X-Review-Instance" in ps
        assert "$request.AllowAutoRedirect=$false" in ps and "$request.Proxy=$null" in ps
        assert "$request.Method='HEAD'" in ps and ps.count("Start-Process") == 1
        if failure == "no_ps":
            raise FileNotFoundError
        if failure == "wrong_service":
            raise subprocess.CalledProcessError(1, argv)
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, timeout)
        if failure == "interrupted":
            raise KeyboardInterrupt

    def interrupt(*args, **kwargs):
        assert running.is_set() and not stop.is_set()
        raise KeyboardInterrupt

    monkeypatch.setattr(maps.subprocess, "run", probe)
    monkeypatch.setattr(maps, "print", interrupt, raising=False)
    with pytest.raises(KeyboardInterrupt if failure in ("opened", "interrupted") else ValueError):
        maps._open_windows(service)
    assert stop.is_set() and closed.is_set()


def test_desktop_launch_uses_selected_port_and_review(synthetic, monkeypatch):
    opened = []

    def server(books, catalogs, links, port, *, review):
        assert port == 0 and review is synthetic.review
        return nullcontext(SimpleNamespace(server_port=51328))

    monkeypatch.setattr(
        sys,
        "argv",
        ["review_carry_maps.py", "serve", "--with-single", "--port", "0", "--open-windows"],
    )
    monkeypatch.setattr(
        maps, "load_reports", lambda _: (synthetic.books, synthetic.catalogs, synthetic.links)
    )
    monkeypatch.setattr(maps, "load_review", lambda *_: synthetic.review)
    monkeypatch.setattr(maps, "make_server", server)
    monkeypatch.setattr(maps, "_open_windows", lambda s: opened.append(s.server_port))
    maps.main()
    assert opened == [51328]


def test_no_hidden_service_or_forced_shutdown_in_windows_shortcut():
    launcher = Path(__file__).resolve().parents[1] / "scripts/open_carry_maps.cmd"
    text = launcher.read_text(encoding="ascii")
    assert text.count("scripts/review_carry_maps.py") == 2
    assert 'if /i "%~1"=="--check" goto :check' in text
    assert "serve --with-single --port 0 --open-windows" in text
    check = text.split("\n:check\n")[1]
    assert "verify --with-single" in check and "--open-windows" not in check
    assert "exit /b %errorlevel%" in check
    assert not re.search(r"(?im)^start |taskkill|--terminate|--shutdown|stop-process", text)
