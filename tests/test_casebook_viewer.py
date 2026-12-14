"""Only synthetic cases, including two heroes at the same match second."""

import json
import os
import subprocess
import threading
from dataclasses import asdict
from http.client import HTTPConnection
from pathlib import Path

import pytest
from test_review_casebook import cli

from dota_items.contracts.review_conclusion import ACTION_SCHEMA, OUTCOME_SCHEMA, ReviewDecision
from dota_items.contracts.review_study import CaseKey
from dota_items.data.review_study_conclusions import clip_id
from dota_items.workflow import review_casebook as book


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    """Exercise the actual immutable publisher without any source recordings."""
    paths = (
        "stay_lane",
        "move_to_jungle",
        "ambiguous_geometry",
        "jump_before_commitment",
        "interrupted_before_commitment",
    )
    rows, frames, results = [], {}, {}
    for n, route in enumerate(paths):
        key = CaseKey(1, f"synthetic-hero-{n}", 900 + max(0, n - 1))
        decision = ReviewDecision(key, "7.42a", 6999, "b" * 64, "c" * 64)
        ident = clip_id(decision)
        base = dict(
            clip_id=ident,
            decision_key=asdict(key),
            patch="7.42a",
            build=6999,
            protocol_sha256="b" * 64,
            input_sha256="c" * 64,
        )
        rows.append(dict(base))
        frames[ident] = {"t": key.t, "points": []}
        action = dict(
            **base,
            schema=ACTION_SCHEMA,
            window_seconds=[0, 6],
            action=route if n < 2 else None,
            missing_reason=None if n < 2 else route,
        )
        observations = []
        for seconds in (20, 30):
            for task in ("risk_death", "income_neutral", "income_creep"):
                gap = None
                if seconds == 30 and n == 4:
                    gap = "truncated"
                elif seconds == 20 and n == 2 and task == "risk_death":
                    gap = "event_state_conflict"
                observations.append(
                    dict(
                        task=f"{task}_{seconds}",
                        value=int(seconds == 30 and n == 2 and task == "risk_death")
                        if gap is None
                        else None,
                        missing_reason=gap,
                    )
                )
        outcome = dict(
            **base,
            schema=OUTCOME_SCHEMA,
            window_seconds=[0, 30],
            unchosen_outcomes="unknown",
            observations=observations,
        )
        results[ident] = action, outcome

    def case(clip, *_):
        key = clip["decision_key"]
        return {
            "match": 1,
            "hero_label": key["hero"],
            "clip_id": clip["clip_id"],
            "decision_key": {"hero": key["hero"], "t": key["t"]},
            "reasons": [],
            "headline": "合成案例",
            "conditions": [],
            "conditional_plans": {"plans": []},
            "model_readings": [],
            "map_missing_reason": "合成记录没有地图",
        }

    report = {"clips": rows}
    manifest = {"files": {"style.css": book.sha(b"style")}}
    source = {"prepared": [{"match_id": 1}], "sample_matches": [1]}
    (tmp_path / "style.css").write_bytes(b"style")
    monkeypatch.setattr(book, "REPORT_ROOT", tmp_path)
    monkeypatch.setattr(book, "load_development_evidence", lambda: (report, {}, manifest, source))
    monkeypatch.setattr(
        book, "build_terrain", lambda: ({"png_sha256": book.sha(b"x"), "bounds": {}}, b"x")
    )
    monkeypatch.setattr(book, "load_tower_landmarks", lambda: {})
    monkeypatch.setattr(
        book, "iter_development_maps", lambda *a, **kw: [(1, frames, dict.fromkeys(frames))]
    )
    monkeypatch.setattr(book, "case_view", case)
    monkeypatch.setattr(book, "read_match_evidence", lambda *a: results)
    directory = tmp_path / "frozen"
    book.prepare_book(directory)
    digest = book.sha((directory / "receipt.json").read_bytes())
    monkeypatch.setattr(book, "PUBLICATION_SHA256", digest)
    return directory


def test_view_adds_only_runtime_assets_and_preserves_reproduction(synthetic, monkeypatch):
    folder = synthetic
    files, coverage = book.read_book(folder)
    original = (folder / "receipt.json").read_bytes()
    summary = book.audit_coverage(folder)
    assert summary["cases_per_match_second"] == {"1": 3, "2": 1}
    assert "synthetic-hero" not in json.dumps(summary)
    view = book.read_viewer(folder)
    assert view.keys() - files.keys() == {"/viewer.html", "/viewer.js", "/viewer-catalog.json"}
    assert all(view[name] == data for name, data in files.items())
    assert view["/viewer.js"] == (book.UI / "viewer.js").read_bytes()
    assert view["/viewer.html"].replace(b"/viewer.js", b"/casebook.js") == files["/index.html"]
    assert view["/viewer.html"].count(b"/viewer.js") == 1
    assert "/sources.json" not in view and "/receipt.json" not in view
    assert "/viewer.js" not in files
    assert book.prepare_book(folder) == coverage
    assert book.audit_coverage(folder) == summary
    assert book.read_book(folder) == (files, coverage)
    assert (folder / "receipt.json").read_bytes() == original
    # A different local viewer must not affect a fresh v2 publication.
    old_ui = book.UI
    fresh_ui = folder.parent / "fresh-ui"
    fresh_ui.mkdir()
    for filename in ("index.html", "casebook.js", "casebook.css", "lane-context.js"):
        (fresh_ui / filename).write_bytes((old_ui / filename).read_bytes())
    (fresh_ui / "viewer.js").write_bytes(b"changed runtime asset")
    monkeypatch.setattr(book, "UI", fresh_ui)
    rebuilt = folder.parent / "rebuilt"
    book.prepare_book(rebuilt)
    assert (rebuilt / "receipt.json").read_bytes() == original
    assert book.audit_coverage(rebuilt) == summary
    with pytest.raises(ValueError, match="界面脚本"):
        book.read_viewer(rebuilt)


@pytest.mark.parametrize("viewer", [False, True])
def test_server_entry_and_bookmarks_select_one_interface(synthetic, viewer):
    original, _ = book.read_book(synthetic)
    files = book.read_viewer(synthetic) if viewer else original
    first = json.loads(files["/catalog.json"])["start"]
    with cli.make_server(synthetic, 0, viewer=viewer) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()

        def get(path):
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                client.request("GET", path)
                response = client.getresponse()
                return response.status, response.read()
            finally:
                client.close()

        try:
            if viewer and (port := os.environ.get("DECISION_TEST_CDP_PORT")):
                subprocess.run(
                    [
                        "node",
                        Path(__file__).with_name("casebook_windows_browser.cjs"),
                        str(server.server_port),
                        port,
                    ],
                    check=True,
                    timeout=90,
                )
            entry = files["/viewer.html" if viewer else "/index.html"]
            assert get("/") == get("/?clip=" + first) == (200, entry)
            assert get("/index.html") == (200, original["/index.html"])
            assert get("/casebook.js") == (200, original["/casebook.js"])
            if viewer:
                assert get("/viewer.js") == (200, files["/viewer.js"])
            else:
                assert get("/viewer.js")[0] == 404
            for layer in ("case", "action", "outcome"):
                path = f"/{layer}/{first}.json"
                assert get(path) == (200, original[path])
            assert get("/receipt.json")[0] == get("/sources.json")[0] == 404
        finally:
            server.shutdown()
            worker.join()


@pytest.mark.parametrize("target", ["receipt", "sources", "casebook.js", "action", "outcome"])
def test_viewer_cannot_hide_an_invalid_publication(synthetic, target, monkeypatch):
    folder = synthetic
    raw = book.read_source_bytes
    seen = []

    def observe(path):
        seen.append(path.name)
        return raw(path)

    monkeypatch.setattr(book, "read_source_bytes", observe)
    if target in {"receipt", "sources"}:
        path = folder / (target + ".json")
    elif target == "casebook.js":
        path = folder / "public" / target
    else:
        path = next((folder / "public" / target).glob("*.json"))
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        book.read_viewer(folder)
    if target == "receipt":
        assert seen == ["receipt.json"]
    assert "viewer.js" not in seen
    with pytest.raises(ValueError):
        book.audit_coverage(folder)


def test_unknown_html_is_rejected_even_for_a_synthetic_pin(synthetic, monkeypatch):
    folder = synthetic
    index = folder / "public/index.html"
    index.write_bytes(index.read_bytes() * 2)
    receipt = folder / "receipt.json"
    data = json.loads(receipt.read_bytes())
    data["public_files"]["index.html"] = book.sha(index.read_bytes())
    receipt.write_bytes(book.encoded(data))
    monkeypatch.setattr(book, "PUBLICATION_SHA256", book.sha(receipt.read_bytes()))
    with pytest.raises(ValueError, match="入口"):
        book.read_viewer(folder)


def test_corrected_catalog_cannot_signal_which_clip_has_a_complete_outcome(synthetic, monkeypatch):
    original, _ = book.read_book(synthetic)
    prepared = book.read_viewer(synthetic)["/viewer-catalog.json"]
    catalog = json.loads(original["/catalog.json"])
    assert json.loads(prepared) == {"matches": catalog["matches"]}
    catalog["start"] = catalog["matches"][-1]["clips"][-1]["clip_id"]
    _repin(synthetic, "catalog.json", catalog, monkeypatch)
    assert book.read_viewer(synthetic)["/viewer-catalog.json"] == prepared
    assert book.read_book(synthetic)[0]["/catalog.json"] != original["/catalog.json"]


def _repin(directory, name, body, monkeypatch):
    # Test-only snapshot with coherent bytes, to reach semantic validation after hashing.
    receipt_path = directory / "receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    content = book.encoded(body)
    (directory / "public" / name).write_bytes(content)
    receipt["public_files"][name] = book.sha(content)
    receipt_path.write_bytes(book.encoded(receipt))
    monkeypatch.setattr(book, "PUBLICATION_SHA256", book.sha(receipt_path.read_bytes()))


@pytest.mark.parametrize("short", [1, "event_state_conflict"])
def test_a_valid_digest_cannot_admit_a_contradictory_prefix(synthetic, monkeypatch, short):
    files, _ = book.read_book(synthetic)
    name = "outcome/" + json.loads(files["/catalog.json"])["start"] + ".json"
    outcome = json.loads(files["/" + name])
    row = next(row for row in outcome["observations"] if row["task"] == "risk_death_20")
    row.update(value=1 if short == 1 else None, missing_reason=None if short == 1 else short)
    _repin(synthetic, name, outcome, monkeypatch)
    for reader in (book.read_book, book.audit_coverage, book.read_viewer, book.prepare_book):
        with pytest.raises(ValueError, match="Cumulative"):
            reader(synthetic)


@pytest.mark.parametrize("category", ["creep", "neutral"])
def test_digest_alone_cannot_admit_decreasing_income(synthetic, monkeypatch, category):
    files, _ = book.read_book(synthetic)
    name = "outcome/" + json.loads(files["/catalog.json"])["start"] + ".json"
    outcome = json.loads(files["/" + name])
    rows = {row["task"]: row for row in outcome["observations"]}
    rows[f"income_{category}_20"]["value"] = 5
    rows[f"income_{category}_30"]["value"] = 4
    _repin(synthetic, name, outcome, monkeypatch)
    for reader in (book.read_book, book.audit_coverage, book.read_viewer, book.prepare_book):
        with pytest.raises(ValueError, match="Cumulative income"):
            reader(synthetic)


def test_malformed_raw_values_never_get_published(synthetic, monkeypatch):
    original = book.read_match_evidence

    def broken(*args):
        records = original(*args)
        first = next(iter(records.values()))[1]["observations"]
        next(row for row in first if row["task"] == "risk_death_20")["value"] = 1
        return records

    monkeypatch.setattr(book, "read_match_evidence", broken)
    target = synthetic.parent / "never-published"
    with pytest.raises(ValueError, match="Cumulative"):
        book.prepare_book(target)
    assert not target.exists()
