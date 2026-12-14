"""Test the closed parent cohort, ordered native-evidence join, and local-only routes."""

import importlib.util
import threading
from http.client import HTTPConnection

import pytest

from dota_items.data import attack_arrival as rules
from dota_items.workflow import attack_arrival_book as book
from dota_items.workflow import attack_arrival_native as native


def snapshot(t, values):
    return {
        "t": t,
        "targets": [{"id": i, "hp_band": hp, "status": distance} for i, hp, distance in values],
    }


@pytest.fixture
def miniature(tmp_path, monkeypatch):
    parent = tmp_path / "parent"
    files = {}
    rows = []
    for name in book.TERRAIN:
        book.put(parent, files, name, b"test terrain")
    for t in (5, 6):
        row = dict(id=f"42-2-{t}", match=42, team=2, t=t, actor="hero", start=9, entry=10, end=11)
        good = ("7-12", "within_low", "in_range")
        no = ("8-3", "above_high", "in_range")
        before = {
            **row,
            "seconds": [
                snapshot(9, [good]),
                snapshot(10, [good, no] if t == 5 else [no]),
                snapshot(11, [("9-6", "within_roll", "in_range")] if t == 5 else []),
            ],
        }
        book.put(
            parent,
            files,
            f"before/{row['id']}.json",
            book.encode({**before, "fingerprint": book.sha(book.encode(before))}),
        )
        rows.append(row)
    book.put(
        parent,
        files,
        "catalog.json",
        book.encode({"cases": rows, "processed_matches": 1, "hero_names": {"hero": "英雄"}}),
    )
    book.put(
        parent,
        files,
        "summary.json",
        book.encode({"cases": 2, "case_counts": {"in_range_within_reference": 1}}),
    )
    raw = book.encode(
        {
            "schema": "last-hit-window/1",
            "frozen_sha256": book.PARENT_FROZEN_SHA,
            "files": files,
            "sources": {"42": {"manifest_sha256": "p", "capture_sha256": "c"}},
        }
    )
    (parent / "receipt.json").write_bytes(raw)
    monkeypatch.setattr(book, "PARENT", parent)
    monkeypatch.setattr(book, "PARENT_SHA", book.sha(raw))
    monkeypatch.setattr(book, "POPULATION", (2, 1, 1, 2))
    monkeypatch.setattr(
        native,
        "load_development_sources",
        lambda: [{"match_id": 42, "parsed": {"sha256": "p"}, "capture": {"sha256": "c"}}],
    )

    def read(b, a):
        return [
            {
                **{k: x[k] for k in ("case_id", "match", "team", "actor", "t", "target")},
                "test_observation": x["t"],
            }
            for x in a
        ]

    def compare(anchor, evidence):
        assert evidence["test_observation"] == anchor["t"]
        return dict(
            case_id=anchor["case_id"],
            t=anchor["t"],
            target=anchor["target"],
            verdict="unknown",
            timeline=[],
        )

    monkeypatch.setattr(native, "read_native", read)
    monkeypatch.setattr(rules, "analyze", compare)
    return tmp_path


def test_subset_fingerprint_native_join_and_reproducible_release(miniature):
    f, e, d = [miniature / k for k in ("before", "observations", "release")]
    frozen = book.freeze(f, "hero", 10)
    h = frozen["freeze_sha256"]
    sealed, _ = book.receipt(f, book.SEALED)
    cat = book.checked_catalog(f, sealed)
    assert cat["opening"] == {"id": "42-2-5", "second": 10, "target": "7-12"}
    assert cat["cases"][0]["targets"] == [[10, "7-12"], [11, "9-6"]]
    with pytest.raises(ValueError, match="digest"):
        book.collect(f, e, "unrelated", 1)
    evidence = book.collect(f, e, h, 1)
    release = book.publish(f, e, d, h, evidence["evidence_sha256"])
    assert release["verdict_counts"] == {"unknown": 2}
    assert set(book.verify(d, f, e)[0]).isdisjoint({"matches/42.json", "receipt.json"})
    # A rewritten release manifest cannot turn altered output into inferred native evidence.
    published, _ = book.receipt(d, book.RELEASE)
    name = "after/42-2-5.json"
    result = book.document(d, published["files"], name)
    result["opportunities"][0]["invented"] = True
    raw = book.encode(result)
    (d / "public" / name).write_bytes(raw)
    published["files"][name] = book.sha(raw)
    (d / "receipt.json").write_bytes(book.encode(published))
    with pytest.raises(ValueError, match="native evidence"):
        book.verify(d, f, e)


def test_wrong_target_and_unmatched_bookmark(miniature, monkeypatch):
    f = miniature / "f"
    with pytest.raises(ValueError, match="bookmark"):
        book.freeze(f, "hero", 0)
    assert not f.exists()
    s = book.freeze(f, "hero", 10)
    monkeypatch.setattr(native, "read_native", lambda b, items: [])
    with pytest.raises(ValueError, match="ordered creep"):
        book.collect(f, miniature / "evidence", s["freeze_sha256"], 1)
    assert not (miniature / "evidence").exists()


def test_archived_map_only_serves_verified_public_files(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "arrival_cli", book.ROOT / "scripts/review_attack_arrival.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    files = {}
    for name in ("index.html", "before/42-2-5.json"):
        book.put(tmp_path, files, name, b"archived")
    raw = book.encode({"files": files})
    (tmp_path / "receipt.json").write_bytes(raw)
    monkeypatch.setitem(cli.ARCHIVED_MAPS, "swing", (tmp_path, book.sha(raw), "before", 18778))
    with cli.make_server(tmp_path, tmp_path, tmp_path, 0, "swing") as srv:
        t = threading.Thread(target=srv.serve_forever)
        t.start()

        def get(path, headers=None):
            c = HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
            try:
                c.request("GET", path, headers=headers or {})
                return c.getresponse().status
            finally:
                c.close()

        try:
            assert get("/?case=42-2-5") == 200
            assert get("/?case=unknown") == 404
            assert get("/matches/42.json") == 404
            assert get("/receipt.json") == 404
            assert get("/before/42-2-5.json", {"Origin": "http://example.invalid"}) == 403
        finally:
            srv.shutdown()
            t.join()


def test_windows_launcher_checks_every_catalog_and_stops_on_failed_layers():
    import re

    script = (book.ROOT / "scripts/open_attack_arrival.cmd").read_text(encoding="ascii")
    expected = ["18780 arrival", "18778 swing", "18776 whole", "18774 single", "18772 trade"]
    layers = re.findall(
        r"(?m)^call :open_service (\d+ \w+) ([0-9a-f]{64})\nif errorlevel 1 goto :failed$",
        script,
    )
    assert [service for service, _ in layers] == expected
    assert len({digest for _, digest in layers}) == len(expected)
    assert "ComputeHash($r.RawContentStream)" in script
    assert 'if /i not "%~1"=="--check" pause' in script
