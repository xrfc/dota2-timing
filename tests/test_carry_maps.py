import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/review_carry_maps.py"
spec = importlib.util.spec_from_file_location("review_carry_maps", SCRIPT)
maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maps)


def test_three_catalogs_require_exact_parent_and_prefer_nominated_entity():
    case = {"id": "42-2-30", "actor": "carry", "t": 30, "team": 2, "match": 42}
    pair = [37, "18-1"]
    opening = {"id": case["id"], "second": 37, "target": "18-1"}
    layers = {
        "wave": {"cases": [case]},
        "window": {"cases": [{**case, "entry": 35}]},
        "arrival": {"opening": opening, "cases": [{**case, "targets": [[36, "18-2"], pair]}]},
    }
    assert maps.link_catalog(layers)[case["id"]]["preferred"] == pair
    opening["target"] = "18-3"
    with pytest.raises(ValueError, match="Opening target"):
        maps.link_catalog(layers)
    layers["window"]["cases"][0]["actor"] = "other"
    with pytest.raises(ValueError, match="matching parent"):
        maps.link_catalog(layers)


def test_audit_authenticates_whole_population_and_does_not_call_server(monkeypatch):
    from dataclasses import replace

    from test_carry_case_links import MID, _chain, _knife

    from dota_items.workflow import lane_forecast_inputs as books

    def cases(*, followup):
        assert followup
        sample = _knife(t=64)
        sample[1]["observations"]["last_hit_increases"] = []
        return [sample]

    monkeypatch.setattr(books, "historical_matches", lambda: list(range(MID, MID + 140)))
    monkeypatch.setattr(books, "knife", cases)
    for key in ("KNIFE", "WAVE"):
        monkeypatch.setattr(books, key, replace(getattr(books, key), cases=1))
    monkeypatch.setattr(maps.arrival, "POPULATION", (1, 1, 1, 1))
    monkeypatch.setattr(maps.arrival, "document", lambda root, files, path: files[path])
    monkeypatch.setattr(maps, "make_server", lambda *args: pytest.fail("Unexpected HTTP service"))
    docs, catalogs = {}, {}
    for layer, pairs in zip(maps.RELEASES, _chain(entry=64, sample=64), strict=True):
        [(before, after)] = pairs
        key = before["id"]
        docs[layer] = (None, {f"before/{key}.json": before, f"after/{key}.json": after})
        catalogs[layer] = {"cases": [{k: before[k] for k in ("id", "match", "team", "actor", "t")}]}

    result = maps.audit_cases(docs, catalogs)
    assert result["coverage"]["arrival_tick"]["unique"] == 1
    assert not result["contradictions"]
    details = maps.audit_cases(docs, catalogs, counters=True)
    assert "counter_overlap" not in result
    assert details["schema"] == "carry-case-links/2"
    assert details["published_sha256"] == result["published_sha256"]
    assert details["counter_overlap"]["points"]["bounded_agreement"] == 7
    monkeypatch.setattr(maps.arrival, "POPULATION", (1, 1, 1, 2))
    with pytest.raises(ValueError, match="population"):
        maps.audit_cases(docs, catalogs)
    monkeypatch.setattr(books, "historical_matches", lambda: list(range(140)))
    with pytest.raises(ValueError, match="outside"):
        maps.audit_cases(docs, catalogs)


def test_integrated_navigation_assets_use_the_same_local_routes_as_the_case(tmp_path, monkeypatch):
    from http.client import HTTPConnection
    from threading import Thread

    key = "42-2-40"
    scene = {"id": key, "match": 42, "team": 2, "t": 40}
    catalogs = {layer: {"cases": [scene]} for layer in maps.RELEASES}
    catalogs["arrival"]["opening"] = {"id": key}
    from hashlib import sha256

    books = {}

    def mock_presentation(name, root, files):
        assert name in ("whole", "swing", "arrival")
        return {"app.js": b"registered script"}

    monkeypatch.setattr(maps, "presentation", mock_presentation)
    for layer in catalogs:
        folder = tmp_path / layer
        (folder / "public").mkdir(parents=True)
        html = (maps.RELEASES[layer][0].UI / "index.html").read_bytes()
        (folder / "public" / "index.html").write_bytes(html)
        books[layer] = (folder, {"index.html": sha256(html).hexdigest()})
    with maps.make_server(books, catalogs, {}, 0) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()

        def get(path, status=200, **headers):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
                assert response.status == status
                return response.headers.get_content_type(), response.read()
            finally:
                connection.close()

        try:
            for layer in catalogs:
                prefix = f"/{layer}/"
                _, html = get(prefix + "?case=" + key)
                assert b'<script src="navigation.js"></script>' in html
                assert b'href="navigation.css"' in html
                assert b'src="app.js"' in html and b'href="style.css"' in html
                if layer == "window":
                    assert "增量为 0" not in html.decode()
                for name in ("navigation.js", "navigation.css"):
                    path = maps.NAV.with_name(name)
                    assert get(prefix + name) == (maps.TYPES[path.suffix], path.read_bytes())
                get(prefix + "navigation.css", 403, Origin="https://example.invalid")
                get(prefix + "navigation.css.map", 404)
        finally:
            server.shutdown()
            thread.join()
