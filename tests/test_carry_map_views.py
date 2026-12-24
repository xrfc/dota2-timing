"""Synthetic archived maps. Every public request must recheck its source bytes."""

import importlib.util
import threading
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path

import pytest

from dota_items.storage import json_bytes
from dota_items.workflow import (
    attack_arrival_book,
    lane_assessment_book,
    lane_trade_book,
    last_hit_book,
)
from dota_items.workflow.carry_map_views import VIEWS, presentation

ROOT = Path(__file__).resolve().parents[1]


def module(stem):
    spec = importlib.util.spec_from_file_location(stem, ROOT / "scripts" / (stem + ".py"))
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


def digest(data):
    return sha256(data).hexdigest()


@contextmanager
def running(server):
    with server:
        assert server.server_address[0] == "127.0.0.1"
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def synthetic_map(cli, tmp_path, monkeypatch, files):
    """Only replace initial book verification. Each request uses the book's own reader."""
    for name, contents in files.items():
        path = tmp_path / "public" / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(contents)
    inventory = {name: digest(data) for name, data in files.items()}
    monkeypatch.setattr(cli, "verify", lambda *_: (inventory, {}))
    args = (tmp_path, None, None) if cli.__name__ == "review_attack_arrival" else (tmp_path, None)
    return cli.make_server(*args, port=0)


def fetch(server, path, *, method="GET", **headers):
    conn = HTTPConnection(*server.server_address, timeout=5)
    try:
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(), response.headers
    finally:
        conn.close()


def test_view_is_bound_to_the_same_ui_as_integrated_maps():
    maps = module("review_carry_maps")
    assert VIEWS["whole"].receipt == last_hit_book.PARENT_SHA
    assert VIEWS["swing"].receipt == attack_arrival_book.PARENT_SHA
    trade = VIEWS["trade"]
    assert trade.receipt == lane_assessment_book.ORIGINAL_RECEIPT
    assert trade.folder == lane_trade_book.UI
    assert digest((trade.folder / trade.script).read_bytes()) == trade.current
    for key, layer in [("swing", "window"), ("whole", "wave"), ("arrival", "arrival")]:
        spec = VIEWS[key]
        book, pin = maps.RELEASES[layer]
        assert book.UI == spec.folder
        assert pin == spec.receipt
        assert digest((book.UI / "app.js").read_bytes()) == spec.current
        if spec.html:
            entry = (book.UI / "index.html").read_bytes()
            assert digest(entry) == spec.html[1]
            assert "增量为 0".encode() not in entry


@pytest.mark.parametrize(
    "name,stem",
    [
        ("arrival", "review_attack_arrival"),
        ("swing", "review_last_hit_window"),
        ("swing", "review_attack_arrival"),
        ("whole", "review_attack_arrival"),
        ("whole", "review_last_hit_window"),
        ("single", "assess_lane_decisions"),
        ("single", "review_whole_wave"),
        ("single", "review_last_hit_window"),
        ("single", "review_attack_arrival"),
        ("trade", "assess_lane_decisions"),
        ("trade", "review_lane_trade"),
        ("trade", "review_whole_wave"),
        ("trade", "review_last_hit_window"),
        ("trade", "review_attack_arrival"),
    ],
)
def test_map_bookmarks_and_original_bytes_survive_refresh(tmp_path, monkeypatch, name, stem):
    cli = module(stem)
    source = VIEWS[name]
    script = source.script
    route = "case" if name == "trade" else "before"
    sample = route + "/1-2-40.json"
    original = {
        script: b"published",
        "index.html": b"published html",
        sample: b"{}",
    }
    files = {k: digest(v) for k, v in original.items()}
    for path, content in original.items():
        f = tmp_path / "public" / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(content)
    receipt = tmp_path / "receipt.json"
    receipt.write_bytes(json_bytes({"files": files}))
    pin = replace(
        source,
        original=files[script],
        receipt=digest(receipt.read_bytes()),
        html=(files["index.html"], source.html[1]) if source.html else None,
    )
    monkeypatch.setitem(VIEWS, name, pin)
    alias = "last-hit" if name == "single" and stem == "review_whole_wave" else name
    if alias in getattr(cli, "ARCHIVED_MAPS", {}):
        if name in ("single", "trade"):
            assert cli.ARCHIVED_MAPS[alias][1] == source.receipt
        monkeypatch.setitem(cli.ARCHIVED_MAPS, alias, (tmp_path, pin.receipt, route, 18778))
    elif name == "trade" and stem == "assess_lane_decisions":
        monkeypatch.setattr(cli, "source_book", lambda *args: (files, {}))
    else:
        monkeypatch.setattr(cli, "verify", lambda *args: (files, {}))
    args = [tmp_path, None] + ([None] if stem == "review_attack_arrival" else []) + [0]
    kwargs = {}
    if stem == "review_lane_trade":
        args = [tmp_path, 0]
    elif stem == "assess_lane_decisions":
        kwargs = {"original": name == "trade"}
    else:
        args.append(alias)
    for old in (True, False):
        with running(cli.make_server(*args, original_view=old, **kwargs)) as srv:

            def get(path):
                return fetch(srv, path)[:2]

            html = (
                (pin.folder / "index.html").read_bytes()
                if not old and pin.html
                else original["index.html"]
            )
            js = original[script] if old else (pin.folder / script).read_bytes()
            assert get("/") == get("/?case=1-2-40") == (200, html)
            assert get("/" + script) == (200, js)
            assert get("/" + sample) == (200, b"{}")
            for path in (script, "index.html"):
                f = tmp_path / "public" / path
                assert f.read_bytes() == original[path]
                f.write_bytes(b"changed")
                assert get("/" + path)[0] == 409
                f.write_bytes(original[path])


def test_replacements_require_both_the_pinned_release_and_current_view(tmp_path, monkeypatch):
    view = VIEWS["swing"]
    files = {"index.html": view.html[0], "app.js": view.original}
    assert presentation("swing", tmp_path, {"app.js": "other"}) == {}
    assert presentation("swing", tmp_path, files, original=True) == {}
    assert presentation("trade", tmp_path, files) == {}
    receipt = tmp_path / "receipt.json"
    raw = json_bytes({"files": files})
    receipt.write_bytes(raw)
    with pytest.raises(ValueError, match="fingerprint"):
        presentation("swing", tmp_path, files)
    view = replace(view, receipt=digest(raw))
    monkeypatch.setitem(VIEWS, "swing", view)
    with pytest.raises(ValueError, match="registered files"):
        presentation("swing", tmp_path, dict(files, extra="x"))
    for changed in (
        replace(view, current="f" * 64),
        replace(view, html=(view.html[0], "f" * 64)),
        replace(view, html=("a" * 64, view.html[1])),
    ):
        monkeypatch.setitem(VIEWS, "swing", changed)
        with pytest.raises(ValueError):
            presentation("swing", tmp_path, files)
