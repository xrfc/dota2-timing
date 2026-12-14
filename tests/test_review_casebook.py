import importlib.util
import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from dota_items.contracts.review_conclusion import OUTCOME_SCHEMA
from dota_items.workflow import review_casebook as book

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("casebook_cli", ROOT / "scripts/review_casebook.py")
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)
IDENT = "a" * 64


def sample_book(directory):
    match = {"match": 13, "clips": [{"clip_id": IDENT, "t": 9, "hero_label": "英雄"}]}
    catalog = {"matches": [match], "start": IDENT}
    coverage = {"matches": 1, "clips": 1, "maps": 1}
    root = directory / "public"
    hashes = {}
    for name in book.expected_paths(catalog, coverage):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = book.encoded(catalog) if name == "catalog.json" else name.encode()
        if name.startswith("outcome/"):
            data = book.encoded(
                {
                    "schema": OUTCOME_SCHEMA,
                    "window_seconds": [0, 30],
                    "unchosen_outcomes": "unknown",
                    "observations": [
                        dict(task=f"{domain}_{seconds}", value=0, missing_reason=None)
                        for seconds in (20, 30)
                        for domain in ("income_creep", "income_neutral", "risk_death")
                    ],
                }
            )
        path.write_bytes(data)
        hashes[name] = book.sha(data)
    (directory / "sources.json").write_bytes(b"{}")
    receipt = dict(
        schema=book.SCHEMA,
        closeout_sha256=book.CLOSEOUT_SHA256,
        public_files=hashes,
        sources_sha256=book.sha(b"{}"),
        coverage=coverage,
    )
    (directory / "receipt.json").write_bytes(book.encoded(receipt))
    return catalog, coverage


def test_reopen_requires_all_stages_and_unchanged_provenance(tmp_path):
    catalog, coverage = sample_book(tmp_path)
    assert book.prepare_book(tmp_path) == coverage
    catalog["matches"][0]["clips"] *= 2
    with pytest.raises(ValueError, match="索引无效"):
        book.expected_paths(catalog, coverage)
    (tmp_path / "sources.json").write_bytes(b"null")
    with pytest.raises(ValueError, match="来源清单"):
        book.read_book(tmp_path)
    (tmp_path / "sources.json").write_bytes(b"{}")
    (tmp_path / "public" / "action" / f"{IDENT}.json").write_bytes(b"same-moment-wrong-hero")
    with pytest.raises(ValueError, match="文件内容"):
        book.prepare_book(tmp_path)


def test_incomplete_export_never_publishes(tmp_path, monkeypatch):
    def fail(stage):
        stage.mkdir()
        (stage / "sources.json").write_text("{}")
        raise ValueError("interrupted")

    monkeypatch.setattr(book, "_publish", fail)
    with pytest.raises(ValueError, match="interrupted"):
        book.prepare_book(tmp_path / "book")
    assert not list(tmp_path.iterdir())


def test_only_whitelisted_bytes_are_served(tmp_path):
    sample_book(tmp_path)
    with cli.make_server(tmp_path, 0) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:

            def request(path, headers=None, method="GET"):
                client = HTTPConnection("127.0.0.1", server.server_port)
                try:
                    client.request(method, path, headers=headers or {})
                    response = client.getresponse()
                    return response.status, response.read()
                finally:
                    client.close()

            assert request(f"/?clip={IDENT}") == (200, b"index.html")
            assert request(f"/action/{IDENT}.json", method="HEAD") == (200, b"")
            for path in ("/sources.json", "/receipt.json", "/participant", "/?clip=bad"):
                assert request(path)[0] == 404
            assert request("/catalog.json", {"Host": "public.example"})[0] == 403
            assert request("/catalog.json", {"Sec-Fetch-Site": "cross-site"})[0] == 403
            navigation = {
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Site": "cross-site",
            }
            assert request("/", navigation)[0] == 200
            assert request(f"/action/{IDENT}.json", navigation)[0] == 403
            assert request(f"/action/{IDENT}.json")[0] == 200
        finally:
            server.shutdown()
            worker.join()


def test_frozen_first_edition_can_still_be_opened(tmp_path):
    sample_book(tmp_path)
    receipt = tmp_path / "receipt.json"
    data = json.loads(receipt.read_bytes())
    data["schema"] = book.LEGACY_SCHEMA
    data["public_files"].pop("lane-context.js")
    receipt.write_bytes(book.encoded(data))
    files, coverage = book.read_book(tmp_path)
    assert coverage["clips"] == 1
    assert "/lane-context.js" not in files
    with pytest.raises(ValueError, match="新的目录"):
        book.prepare_book(tmp_path)
