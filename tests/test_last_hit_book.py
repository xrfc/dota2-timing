"""Exercise the fixed historical population, publication boundary and loopback map."""

import pytest

from dota_items.workflow import last_hit_book as book


@pytest.fixture
def population(tmp_path, monkeypatch):
    parent = tmp_path / "parent"
    files = {}
    monkeypatch.setattr(book, "PARENT", parent)
    monkeypatch.setattr(book, "COHORT", 1)
    monkeypatch.setattr(
        book, "SCREENING", {"anchors": 4, "arrived": 3, "counted": 2, "positive": 1, "zero": 1}
    )
    monkeypatch.setattr(
        book, "TERRAIN_HASHES", {"terrain.png": book.sha(b"png"), "terrain.json": book.sha(b"{}")}
    )
    for name, value in [("terrain.png", b"png"), ("terrain.json", b"{}")]:
        book.put(parent, files, name, value)
    rows = []
    for i, (observed, delta) in enumerate(
        [("接到兵线", 0), ("接到兵线", None), ("接到兵线", 1), (None, 0)]
    ):
        row = {"id": f"42-2-{10 + i}", "match": 42, "team": 2, "t": 10 + i, "actor": "carry"}
        before = {**row, "fingerprint": book.sha(book.encode(row))}
        after = {
            **row,
            "before_sha256": before["fingerprint"],
            "start": row["t"],
            "checks": [{}, {"key": "access", "observed": observed}],
            "access": {"start": 30, "t": 32, "end": 42, "last_hits": delta, "enemy_id": "1-2"},
            "cohorts": {"enemy": {"1-2": 4}},
        }
        book.put(parent, files, f"before/{row['id']}.json", book.encode(before))
        book.put(parent, files, f"after/{row['id']}.json", book.encode(after))
        rows.append(row)
    book.put(parent, files, "catalog.json", book.encode({"cases": rows, "hero_names": {}}))
    raw = book.encode(
        {"files": files, "sources": {"42": {"match_id": 42, "frames_sha256": "demo"}}}
    )
    (parent / "receipt.json").write_bytes(raw)
    monkeypatch.setattr(book, "PARENT_SHA", book.sha(raw))
    monkeypatch.setattr(book.inputs, "load_development_sources", lambda: [{"match_id": 42}])

    def read(_):
        return {2: [], 3: []}, {
            "match_id": 42,
            "frames_sha256": "demo",
            "demo_sha256": "second identity",
        }

    monkeypatch.setattr(book.inputs, "read_match", read)

    def freeze(c, frames):
        v = {**book.entry(c), "start": 30, "entry": 32, "end": 42}
        return {**v, "fingerprint": book.sha(book.encode(v))}

    def grade(c, before, frames):
        return {**book.catalog_entry(before), "before_sha256": before["fingerprint"]}

    def summary(pairs):
        return {"cases": len(list(pairs)), "matches": 1}

    monkeypatch.setattr(book.windows, "freeze_window", freeze)
    monkeypatch.setattr(book.windows, "grade_window", grade)
    monkeypatch.setattr(book.windows, "summarize_windows", summary)
    return parent


def test_exact_parent_selection_freeze_and_reveal_roundtrip(tmp_path, population):
    grouped, sources, _ = book.parent_selection()
    assert list(sources) == ["42"] and [r["id"] for r in grouped[42]] == ["42-2-10"]
    frozen, dest = tmp_path / "frozen", tmp_path / "published"
    r = book.freeze(frozen, 1)
    assert r["cases"] == 1 and not (frozen / "public/after").exists()
    with pytest.raises(ValueError, match="wrong frozen"):
        book.grade(frozen, dest, "bad", 1)
    result = book.grade(frozen, dest, r["freeze_sha256"], 1)
    assert book.verify(dest, frozen)[1] == result
    (dest / "public/after/42-2-10.json").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="fingerprint"):
        book.verify(dest, frozen)


def test_reject_changed_parent_and_replay(population, monkeypatch):
    with pytest.raises(ValueError, match="opening frames"):
        book.match_frames({"match_id": 42}, {"frames_sha256": "other"})
    (population / "public/after/42-2-13.json").write_bytes(b"altered")
    with pytest.raises(ValueError, match="fingerprint"):
        book.parent_selection()


def test_source_id_is_safe():
    with pytest.raises(ValueError, match="identity"):
        book.entry({"id": "../42", "match": 42, "team": 2, "t": 10, "actor": "carry"})


def test_pinned_old_map_serves_only_listed_files_and_deep_links(tmp_path, monkeypatch):
    import importlib.util
    import threading
    from http.client import HTTPConnection

    spec = importlib.util.spec_from_file_location(
        "last_hit_cli", book.ROOT / "scripts/review_last_hit_window.py"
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
