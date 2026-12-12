"""Verify the full publication contract without any private match files."""

import json

import pytest

from dota_items.workflow import whole_wave_book as book


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    terrain = tmp_path / "terrain"
    terrain.mkdir()
    payloads = {"terrain.png": b"map", "terrain.json": b"{}"}
    for name, value in payloads.items():
        (terrain / name).write_bytes(value)
    registry = tmp_path / "registry.json"
    registry.write_bytes(b'{"heroes":[]}')
    monkeypatch.setattr(book, "COHORT", 1)
    monkeypatch.setattr(book, "TERRAIN", terrain)
    monkeypatch.setattr(book, "TERRAIN_HASHES", {n: book.sha(b) for n, b in payloads.items()})
    monkeypatch.setattr(book, "REGISTRY", registry)
    monkeypatch.setattr(book, "REGISTRY_SHA", book.sha(registry.read_bytes()))
    monkeypatch.setattr(book.inputs, "load_development_sources", lambda: [{"match_id": 42}])
    calls = []

    def read(binding, *, followup):
        calls.append(followup)
        return {2: [{"t": 40}], 3: []}, {"match_id": 42, "frames_sha256": "synthetic"}

    def decide(mid, team, frames, *, screening):
        screening.update(
            considered=1, eligible=int(bool(frames)), no_actor=int(not frames), no_front=0
        )
        if not frames:
            return []
        before = {
            "match": mid,
            "team": team,
            "t": 40,
            "id": "42-2-40",
            "actor": "carry",
            "claims": [],
        }
        return [{**before, "fingerprint": book.sha(book.encode(before))}]

    def grade(before, frames, opposing, index):
        return {
            "id": before["id"],
            "match": before["match"],
            "team": before["team"],
            "start": before["t"],
            "end": 89,
            "frames": [],
            "fingerprint": before["fingerprint"],
            "keys": ["hold"],
            "checks": [
                {"observed": "原地附近", "verdict": "supported"},
                {"observed": "接到兵线", "verdict": "supported"},
            ],
        }

    monkeypatch.setattr(book.inputs, "read_match", read)
    monkeypatch.setattr(book.waves, "freeze_match", decide)
    monkeypatch.setattr(book.waves, "prepare_followup", lambda *_: {})
    monkeypatch.setattr(book.waves, "grade_wave", grade)
    return calls


def test_freeze_then_reveal_roundtrip(tmp_path, synthetic):
    frozen, published = tmp_path / "frozen", tmp_path / "published"
    receipt = book.freeze(frozen, 1)
    assert synthetic == [False]
    assert not (frozen / "public/outcome-index.json").exists()
    assert not (frozen / "public/after").exists()
    with pytest.raises(FileExistsError):
        book.freeze(frozen, 1)
    with pytest.raises(ValueError, match="wrong blind receipt"):
        book.grade(frozen, published, "0" * 64, 1)
    assert synthetic == [False]
    result = book.grade(frozen, published, receipt["freeze_sha256"], 1)
    assert result["screening"] == {"considered": 2, "eligible": 1, "no_actor": 1, "no_front": 0}
    files, summary = book.verify(published, frozen)
    assert summary["cases"] == 1 and summary == result and synthetic == [False, True]
    before = json.loads(book.verified_file(published, files, "before/42-2-40.json"))
    after = json.loads(book.verified_file(published, files, "after/42-2-40.json"))
    assert before["fingerprint"] == after["before_sha256"]
    assert json.loads(book.verified_file(published, files, "outcome-index.json")) == {
        "cases": [{"id": before["id"], "keys": ["hold"]}]
    }
    (published / "public/after/42-2-40.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        book.verify(published, frozen)


def test_altered_blind_map_stops_before_observing_followup(tmp_path, synthetic):
    frozen, published = tmp_path / "frozen", tmp_path / "published"
    receipt = book.freeze(frozen, 1)
    (frozen / "public/before/42-2-40.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        book.grade(frozen, published, receipt["freeze_sha256"], 1)
    assert synthetic == [False] and not published.exists()


def test_case_identity_cannot_escape_its_match():
    with pytest.raises(ValueError, match="identity"):
        book.entry({"id": "../secret", "team": 3, "match": 1, "t": 40, "actor": "test"})


def test_corrected_display_only_for_the_verified_original_map(tmp_path, monkeypatch):
    import importlib.util
    import threading
    from http.client import HTTPConnection

    from dota_items.workflow.last_hit_book import PARENT_SHA

    spec = importlib.util.spec_from_file_location(
        "review_whole_wave_display", book.ROOT / "scripts/review_whole_wave.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    from dataclasses import replace

    from dota_items.workflow.carry_map_views import VIEWS

    release = VIEWS["whole"]
    assert release.receipt == PARENT_SHA
    corrected = book.checked(book.UI / "app.js", release.current)
    old = b"original JS"
    files = {"app.js": book.sha(old), "index.html": book.sha(b"original HTML")}
    (tmp_path / "public").mkdir()
    script = tmp_path / "public/app.js"
    script.write_bytes(old)
    (tmp_path / "public/index.html").write_bytes(b"original HTML")
    receipt = tmp_path / "receipt.json"
    receipt.write_bytes(book.encode({"files": files}))
    monkeypatch.setattr(cli, "verify", lambda directory, frozen: (files, {}))
    monkeypatch.setitem(VIEWS, "whole", replace(release, original=files["app.js"]))
    with pytest.raises(ValueError, match="fingerprint"):
        cli.make_server(tmp_path, None, 0)
    monkeypatch.setitem(
        VIEWS, "whole", replace(VIEWS["whole"], receipt=book.sha(receipt.read_bytes()))
    )
    for original, expected in ((True, old), (False, corrected)):
        with cli.make_server(tmp_path, None, 0, original_view=original) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            try:

                def get(path, port=server.server_port):
                    conn = HTTPConnection("127.0.0.1", port, timeout=5)
                    try:
                        conn.request("GET", path)
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()

                assert get("/app.js") == (200, expected)
                assert get("/") == (200, b"original HTML")
                assert script.read_bytes() == old
                script.write_bytes(b"changed after startup")
                assert get("/app.js")[0] == 409
                script.write_bytes(old)
            finally:
                server.shutdown()
                thread.join()
    monkeypatch.setitem(VIEWS, "whole", replace(VIEWS["whole"], current="a" * 64))
    with pytest.raises(ValueError, match="fingerprint"):
        cli.make_server(tmp_path, None, 0)


def test_pinned_old_map_serves_only_listed_files_and_deep_links(tmp_path, monkeypatch):
    import importlib.util
    import threading
    from http.client import HTTPConnection

    spec = importlib.util.spec_from_file_location(
        "whole_wave_cli", book.ROOT / "scripts/review_whole_wave.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    files = {}
    for name in ("index.html", "case/42-2-40.json"):
        book.put(tmp_path, files, name, b"known")
    receipt = book.encode({"files": files})
    (tmp_path / "receipt.json").write_bytes(receipt)
    monkeypatch.setitem(cli.ARCHIVED_MAPS, "trade", (tmp_path, book.sha(receipt), "case", 18772))
    with cli.make_server(tmp_path, tmp_path, 0, "trade") as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()

        def get(path, headers=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                conn.request("GET", path, headers=headers or {})
                return conn.getresponse().status
            finally:
                conn.close()

        try:
            assert get("/?case=42-2-40") == 200
            assert get("/receipt.json") == 404
            assert get("/?case=unlisted") == 404
            assert get("/case/42-2-40.json", {"Origin": "http://example.invalid"}) == 403
            (tmp_path / "public/case/42-2-40.json").write_bytes(b"other")
            assert get("/case/42-2-40.json") == 409
        finally:
            server.shutdown()
            thread.join()
