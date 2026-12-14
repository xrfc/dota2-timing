"""Blind and revealed packs must keep different evidence and immutable identities."""

import json

import pytest

from dota_items.workflow import lane_assessment_book as book


def test_freeze_only_uses_decision_sources_and_grade_requires_printed_digest(tmp_path, monkeypatch):
    case = {"id": "42-2-5", "t": 5, "team": 2, "actor": "a"}
    row = {"id": case["id"], "t": 5, "side": 2, "hero": "a", "match": 42}
    rel = f"case/{case['id']}.json"
    public = tmp_path / "original/public"
    content = {"terrain.png": b"terrain", "terrain.json": b"{}", rel: book.encoded(case)}
    for name, payload in content.items():
        p = public / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(payload)
    monkeypatch.setattr(
        book,
        "source_book",
        lambda *_: (
            {n: book.digest(b) for n, b in content.items()},
            {"cases": [row]},
            [{"match": 42}],
        ),
    )
    monkeypatch.setattr(book.inputs, "source_bindings", lambda: {42: "binding"})
    monkeypatch.setattr(book.inputs, "read_decision_evidence", lambda *_: {case["id"]: {"t": 5}})
    monkeypatch.setattr(
        book.inputs, "read_followup_evidence", lambda *_: pytest.fail("outcome read while blind")
    )
    monkeypatch.setattr(book.rules, "freeze_decision", lambda c, b: {"id": c["id"], "from": b})
    registry = tmp_path / "registry.json"
    registry.write_text('{"heroes":[]}')
    monkeypatch.setattr(book, "REGISTRY", registry)
    # Cohort validation is exercised separately on the fixed inventory.
    monkeypatch.setattr(book, "validate_stage", lambda *_: None)
    frozen = tmp_path / "frozen"
    result = book.freeze(public.parent, frozen, 1)
    receipt = json.loads((frozen / "receipt.json").read_text())
    assert set(receipt["files"]) == book.SHARED | {f"before/{case['id']}.json"}
    assert result["frozen_sha256"] == book.digest((frozen / "receipt.json").read_bytes())
    assert not (frozen / "public/after").exists()
    with pytest.raises(FileExistsError):
        book.freeze(public.parent, frozen, 1)
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        book.grade(public.parent, frozen, tmp_path / "graded", 1, "0" * 64)
    assert not (tmp_path / "graded").exists()


def test_failure_has_no_published_partial_stage(tmp_path):
    target = tmp_path / "published"

    def fail(stage):
        (stage / "partial.json").write_bytes(b"unfinished")
        raise ValueError("missing observations")

    with pytest.raises(ValueError, match="missing observations"):
        book.sealed_directory(target, fail)
    assert not list(tmp_path.iterdir())


def test_unregistered_matches_cannot_enter_native_batch(monkeypatch):
    monkeypatch.setattr(book.inputs, "source_bindings", lambda: {1: "one", 2: "two"})
    with pytest.raises(ValueError, match="cohort"):
        book.tasks_for([{"match": 1}, {"match": 3}], [])


def test_catalog_may_not_route_to_unexpected_case(tmp_path):
    rows = [{"id": f"{i}-2-8", "match": i, "side": 2, "t": 8} for i in range(491)]
    rows[-1]["id"] = "../other"
    inventory = {}
    book.write_entry(tmp_path / "public", inventory, "catalog.json", book.encoded({"cases": rows}))
    receipt = {
        "schema": book.FROZEN,
        "producer": book.producer(),
        "original": book.ORIGINAL_RECEIPT,
        "files": inventory,
    }
    (tmp_path / "receipt.json").write_bytes(book.encoded(receipt))
    with pytest.raises(ValueError, match="incomplete case inventory"):
        book.validate_stage(tmp_path, book.FROZEN)


def test_verified_bytes_refuse_modified_content(tmp_path):
    inventory = {}
    book.write_entry(tmp_path / "public", inventory, "map.json", b"first")
    (tmp_path / "public/map.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        book.verified_file(tmp_path, inventory, "map.json")


def test_http_only_serves_registered_paths_and_returns_conflict_after_tampering(
    tmp_path, monkeypatch
):
    import importlib.util
    import threading
    from http.client import HTTPConnection

    spec = importlib.util.spec_from_file_location(
        "assessment_server", book.ROOT / "scripts/assess_lane_decisions.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    files = {}
    for name in ("index.html", "before/demo.json", "after/demo.json"):
        book.write_entry(tmp_path / "public", files, name, b"demo")
    monkeypatch.setattr(cli, "verify", lambda *_: (files, {}))
    with cli.make_server(tmp_path, tmp_path, 0) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()

        def fetch(path, headers=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                conn.request("GET", path, headers=headers or {})
                response = conn.getresponse()
                return response.status
            finally:
                conn.close()

        try:
            assert fetch("/?case=demo") == 200
            assert fetch("/after/demo.json") == 200
            assert fetch("/?case=foreign") == 404
            assert fetch("/receipt.json") == 404
            assert fetch("/before/demo.json", {"Origin": "http://example.invalid"}) == 403
            (tmp_path / "public/before/demo.json").write_bytes(b"changed")
            assert fetch("/before/demo.json") == 409
        finally:
            server.shutdown()
            thread.join()
