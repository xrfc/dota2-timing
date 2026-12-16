"""Exercise each original map CLI on a temporary, synthetic publication."""

from pathlib import Path

import pytest
from test_carry_map_views import fetch, module, running, synthetic_map


@pytest.fixture(params=["review_whole_wave", "review_last_hit_window", "review_attack_arrival"])
def publication(request, tmp_path, monkeypatch):
    cli = module(request.param)
    files = {
        "index.html": b"<html></html>",
        "app.js": b"0",
        "style.css": b"body{}",
        "terrain.png": b"pixel",
        "catalog.json": b"[]",
        "before/1-2-40.json": b'{"second":40}',
        "after/1-2-40.json": b'{"second":48}',
    }
    reads = []
    original = cli.verified_file

    def record(directory, manifest, name):
        reads.append(name)
        return original(directory, manifest, name)

    monkeypatch.setattr(cli, "verified_file", record)
    with running(synthetic_map(cli, tmp_path, monkeypatch, files)) as server:
        yield server, files, reads


def test_each_map_reads_only_the_requested_registered_file(publication, tmp_path):
    server, files, reads = publication
    types = {
        ".html": "text/html",
        ".css": "text/css",
        ".js": "text/javascript",
        ".png": "image/png",
    }
    for name, contents in files.items():
        media = types.get(Path(name).suffix, "application/json")
        for method in ("GET", "HEAD"):
            status, body, headers = fetch(server, "/" + name, method=method)
            assert status == 200 and body == (contents if method == "GET" else b"")
            assert headers["Content-Type"] == media
            assert headers["Content-Length"] == str(len(contents))
            assert headers["Cache-Control"] == "no-store"
            assert headers["Referrer-Policy"] == "no-referrer"
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert headers["Content-Security-Policy"] == (
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "base-uri 'none'; form-action 'none'"
            )
            assert reads == [name]
            reads.clear()
    for name, contents in files.items():
        assert (tmp_path / "public" / name).read_bytes() == contents
    (tmp_path / "public/before/1-2-40.json").write_bytes(b"changed")
    assert fetch(server, "/before/1-2-40.json", method="HEAD")[:2] == (409, b"")
    (tmp_path / "public/after/1-2-40.json").rename(tmp_path / "moved.json")
    assert fetch(server, "/after/1-2-40.json")[0] == 409


def test_each_map_rejects_unlisted_or_cross_site_reads_before_open(publication):
    server, files, reads = publication
    cross = {"Sec-Fetch-Site": "cross-site"}
    navigation = {**cross, "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
    for path in ("/", "/?case=1-2-40"):
        assert fetch(server, path, **navigation)[:2] == (200, files["index.html"])
    assert reads == ["index.html", "index.html"]
    reads.clear()
    for headers in (
        {"Host": "elsewhere.invalid"},
        {"Origin": "https://elsewhere.invalid"},
        {"Forwarded": "for=localhost"},
        {"X-Forwarded-For": "127.0.0.1"},
        cross,
        navigation,
    ):
        assert fetch(server, "/after/1-2-40.json", **headers)[0] == 403
    for path in (
        "/?case=1-2-41",
        "/?case=1-2-40&x=1",
        "/index.html?case=1-2-40",
        "/before/1-2-40.json?case=1-2-40",
        "/app.js#anchor",
        "/receipt.json",
        "/unregistered.json",
    ):
        assert fetch(server, path)[0] == 404
    assert fetch(server, "/app.js", method="POST")[0] == 501
    assert not reads
