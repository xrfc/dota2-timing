"""Memory-only requests for the optional integrated opening review. No network sockets."""

import importlib.util
import json
import sys
from dataclasses import replace
from hashlib import sha256
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items import workflow
from dota_items.workflow import carry_map_views as views
from dota_items.workflow import lane_forecast_inputs as archive

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/review_carry_maps.py"
spec = importlib.util.spec_from_file_location("review_carry_maps", SCRIPT)
maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maps)
HOST = "127.0.0.1:18782"
PARENT = "9001-2-40"
SINGLE = "9001-2-63"
UNIT = "42-7"


def digest(data):
    return sha256(data).hexdigest()


def encode(value):
    return json.dumps(value).encode()


def capture(address, handler):
    """Construct a handler with in-memory request and response streams."""
    assert address == ("127.0.0.1", 18782)

    def request(path, status=200, method="GET", extra="", host=HOST):
        wire = f"{method} {path} HTTP/1.1\r\nHost: {host}\r\n{extra}\r\n".encode()
        out = BytesIO()
        conn = SimpleNamespace(makefile=lambda *_: BytesIO(wire), sendall=out.write)
        handler(conn, ("127.0.0.1", 4444), SimpleNamespace(server_port=18782))
        response = HTTPResponse(
            SimpleNamespace(makefile=lambda *_: BytesIO(out.getvalue())), method=method
        )
        response.begin()
        body = response.read()
        assert response.status == status, (path, response.status)
        if status == 200:
            assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["Referrer-Policy"] == "no-referrer"
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        return response.headers, body

    return request


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(maps, "ThreadingHTTPServer", capture)
    reads, calls = [], []
    records = {}

    def read(path):
        reads.append(path)
        assert path in records
        return records[path]

    for module in (views, maps.arrival, maps):
        monkeypatch.setattr(module, "read_source_bytes", read)
    cases = [
        {"id": key, "match": 9001, "side": 2, "t": t, "hero": "carry"}
        for key, t in [(PARENT, 40), (SINGLE, 63)]
    ]
    catalog = {"cases": cases, "hero_names": {"carry": "Hero"}}
    folder, ui = Path("mock/single/published"), Path("mock/current")
    shown = ui / "app.js"
    records[shown] = b"registered client"
    primary = {
        "catalog.json": encode(catalog),
        "app.js": b"archived script",
        "index.html": (
            b'<html lang="zh-CN"><head><link href="/style.css">'
            b'<script src="/app.js" defer></script></head>'
            b'<body><select id="moment"></select></body></html>'
        ),
        "style.css": b"body {}",
        "terrain.png": b"map",
        "terrain.json": b'{"bounds":{}}',
        "summary.json": b'{"summary":1}',
    }
    for key in (PARENT, SINGLE):
        primary[f"before/{key}.json"] = encode({"id": key})
        primary[f"after/{key}.json"] = encode({"id": key, "review": "private-verdict"})

    def book(root, items):
        for name, data in items.items():
            records[root / "public" / name] = data
        return root, {name: digest(data) for name, data in items.items()}

    single = book(folder, primary)
    records[folder / "receipt.json"] = receipt = encode({"files": single[1], "schema": "synthetic"})
    view = views.View(digest(receipt), ui, single[1]["app.js"], digest(records[shown]))
    monkeypatch.setitem(views.VIEWS, "single", view)
    pin = replace(
        archive.KNIFE,
        directory="reports/single",
        published_sha256=view.receipt,
        published_schema="synthetic",
        cases=2,
    )
    monkeypatch.setattr(archive, "KNIFE", pin)
    scene = dict(id=PARENT, match=9001, team=2, t=40, actor="carry")
    catalogs = {key: {"cases": [scene]} for key in maps.RELEASES}
    catalogs["arrival"]["opening"] = {"id": PARENT}
    books = {
        key: book(
            Path("mock") / key,
            {
                **primary,
                f"before/{PARENT}.json": encode(
                    dict(
                        id=PARENT,
                        seconds=[
                            dict(t=63, targets=[{"id": UNIT}]),
                            dict(t=64, targets=[{"id": "42-8"}]),
                        ],
                    )
                ),
            },
        )
        for key in maps.RELEASES
    }
    for key, (root, files) in books.items():
        manifest = encode({"files": files, "schema": "synthetic"})
        records[root / "receipt.json"] = manifest
        name = {"wave": "whole", "window": "swing", "arrival": "arrival"}[key]
        monkeypatch.setitem(views.VIEWS, name, replace(view, receipt=digest(manifest)))
    links = {PARENT: {"preferred": [63, UNIT], "targets": [[63, UNIT]], "entry": 63}}

    def lookup(layer, case, *, access, second, target):
        calls.append((layer, case, access, second, target))
        if layer == "single":
            if case == PARENT:
                return [dict(case=PARENT, second=40, relation="same_anchor")]
            return [dict(case=PARENT, second=40, relation="in_access_window")] if access else []
        if layer == "wave":
            return [dict(case=SINGLE, second=63, relation="in_access_window", window_target=UNIT)]
        return (
            [dict(case=SINGLE, second=63, relation="same_target", tick_verified=True)]
            if second == 63
            else []
        )

    review = (single, catalog, lookup)

    def build(opt=review):
        return maps.make_server(books, catalogs, links, 18782, review=opt)

    return SimpleNamespace(**locals())


def test_optional_route_and_old_context_bookmarks(app, monkeypatch):
    registered = maps.presentation

    def expect_three(name, *args):
        assert name != "single"
        return registered(name, *args)

    monkeypatch.setattr(maps, "presentation", expect_three)
    get = app.build(None)
    assert get("/", 302)[0]["Location"] == "/wave/?case=" + PARENT
    get("/single/", 404)
    get("/wave/chronology/" + PARENT, 404)
    html = get("/wave/?case=" + PARENT + "&revealed=1&waveSecond=80&world=1&waveFilter=all")[1]
    assert b"data-chronology" not in html
    assert b'<script src="navigation.js"></script>' in html
    assert json.loads(get("/wave/links/" + PARENT)[1]) == app.links[PARENT]
    assert not app.calls


def test_original_case_selection_without_relations_or_results(app):
    get = app.build()
    assert set(app.books) == set(app.catalogs) == set(maps.RELEASES)
    for path in (
        "/single/",
        "/single/?case=" + SINGLE,
        "/single/?case=" + PARENT,
        "/wave/?case=" + PARENT,
    ):
        html = get(path)[1]
        assert b'data-chronology="1"' in html and b'href="style.css"' in html
        assert b'src="app.js"' in html and b'src="navigation.js"' in html
        assert b"private-verdict" not in html and b"window_target" not in html
    assert json.loads(get("/single/catalog.json")[1]) == app.catalog
    for key in (PARENT, SINGLE):
        assert json.loads(get(f"/single/before/{key}.json")[1]) == {"id": key}
    assert get("/single/app.js")[1] == app.records[app.shown]
    assert get("/single/terrain.png")[1] == b"map"
    assert not app.calls and not any("/after/" in str(p) for p in app.reads)
    get("/single/links/" + PARENT, 404)
    get("/single/index.html", 404)
    assert b"private-verdict" in get(f"/single/after/{SINGLE}.json")[1]
    headers, body = get("/single/app.js", method="HEAD")
    assert int(headers["Content-Length"]) == len(app.records[app.shown]) and not body


def test_exact_projection_only_and_context_is_separate(app):
    get = app.build()

    def read(path):
        return json.loads(get(path)[1])

    assert read("/single/chronology/" + SINGLE) == dict(layer="single", id=SINGLE, rows=[])
    assert read("/single/chronology/" + PARENT)["rows"][0]["relation"] == "same_anchor"
    assert read("/single/chronology-context/" + SINGLE)["rows"][0]["case"] == PARENT
    row = read("/wave/chronology/" + PARENT)["rows"][0]
    assert row == dict(case=SINGLE, second=63, relation="in_access_window", window_target=UNIT)
    for layer in ("window", "arrival"):
        base = f"/{layer}/chronology/{PARENT}"
        result = read(base + "/63/" + UNIT)
        assert (result["layer"], result["id"], result["second"], result["target"]) == (
            layer,
            PARENT,
            63,
            UNIT,
        )
        assert result["rows"] == [
            dict(case=SINGLE, second=63, relation="same_target", tick_verified=True)
        ]
        assert read(base + "/64/42-8")["rows"] == []
    assert not any("/after/" in str(p) for p in app.reads)


def test_malformed_bookmarks_and_missing_exact_targets_never_invoke_lookup(app):
    get = app.build()
    bad = [
        "/single/?case=other",
        f"/single/?case={PARENT}&case=",
        f"/single/?case={PARENT}&revealed=1",
        f"/single/catalog.json?case={PARENT}",
        "/single/chronology/",
        "/single/chronology",
        "/single/chronology/other",
        "/single/chronology-context/",
        "/single/chronology/" + SINGLE + "/63/42-7",
        "/wave/chronology-context/" + PARENT,
        "/wave/chronology/" + SINGLE,
        "/single/chronology/" + SINGLE + "?all=1",
        "/single/chronology/../catalog.json",
        "/single/%2e%2e/wave/catalog.json",
        "/single/receipt.json",
        "/single/after/",
        "http://example.invalid/single/",
        "/single/#anything",
    ]
    for layer in ("window", "arrival"):
        bad.extend(
            f"/{layer}/chronology/{PARENT}" + suffix
            for suffix in (
                "",
                "/63",
                "/63/",
                "/063/42-7",
                "/63/42-8",
                "/600/42-7",
                "/63/42-7/",
                "/63/42%2D7",
            )
        )
    for path in bad:
        get(path, 404)
    assert not app.calls


def test_host_and_referrer_checks_cover_new_routes(app):
    get = app.build()
    path = "/single/chronology/" + SINGLE
    get(path, 403, host="example.invalid:18782")
    for extra in (
        f"Host: {HOST}",
        "Origin: https://example.invalid",
        "Sec-Fetch-Site: same-site",
        "Forwarded: host=elsewhere",
        "X-Forwarded-Host: anything",
        "Referer: http://127.0.0.1:187820/single/",
        f"Referer: http://{HOST}@example.invalid/",
        f"Origin: http://{HOST}\r\nOrigin: http://{HOST}",
    ):
        get(path, 403, extra=extra + "\r\n")
    assert not app.calls
    get(path, extra=f"Referer: http://{HOST}/single/\r\n")
    get(path, host="localhost:18782")


def test_modified_assets_or_unregistered_replacements_stop_the_route(app):
    get = app.build()
    for name in ("app.js", "index.html", "before/" + SINGLE + ".json"):
        app.records[app.folder / "public" / name] = b"changed"
        get("/single/" + ("" if name == "index.html" else name), 409)
    for layer, (root, _) in app.books.items():
        for name in ("app.js", "index.html"):
            app.records[root / "public" / name] = b"changed"
            get(f"/{layer}/" + ("" if name == "index.html" else name), 409)
    app.records[app.shown] = b"wrong current script"
    with pytest.raises(ValueError, match="fingerprint"):
        app.build()


@pytest.mark.parametrize(
    "unexpected",
    [
        dict(case=SINGLE, second=63, relation="in_access_window", tick_verified=True),
        dict(case=SINGLE, second=63, relation="in_access_window", window_target={"verdict": True}),
        dict(case=SINGLE, second=63, relation="in_access_window", verdict="conditional_before"),
        dict(case=SINGLE, second=64, relation="in_access_window"),
    ],
)
def test_no_opportunistic_result_fields(app, unexpected):
    get = app.build((app.single, app.catalog, lambda *args, **kw: [unexpected]))
    assert b"verdict" not in get("/wave/chronology/" + PARENT, 409)[1]


def test_opt_in_validates_the_same_public_audit_before_lookup(app, monkeypatch):
    report = dict(contradictions={}, registered_matches=140, counts={"knives": 2})
    expected = maps.wave.ROOT / "docs/acceptance/carry-case-links-002.json"
    app.records[expected] = encode(report)
    monkeypatch.setattr(maps, "AUDIT_SHA", digest(app.records[expected]))

    def audit(books, catalogs, *, counters, local):
        assert counters and local
        return report, ("private-edges",)

    def project(edges, source, case, *, revealed, **kw):
        assert edges == ("private-edges",) and source == "knife" and case == SINGLE and revealed
        return []

    monkeypatch.setattr(maps, "_audit", audit)
    monkeypatch.setattr(
        workflow, "carry_chronology", SimpleNamespace(links_for=project), raising=False
    )
    review = maps.load_review(Path("mock"), app.books, app.catalogs)
    assert (
        app.build(review)("/single/chronology/" + SINGLE)[0]["Content-Type"] == "application/json"
    )
    app.records[expected] = b"{}"
    with pytest.raises(ValueError, match="Different opening audit"):
        maps.load_review(Path("mock"), app.books, app.catalogs)


def test_cli_opt_in_only_for_serve(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["review_carry_maps.py", "verify", "--with-single"])
    monkeypatch.setattr(maps, "load_reports", lambda *a: pytest.fail("Should not read any books"))
    with pytest.raises(SystemExit) as stopped:
        maps.main()
    assert stopped.value.code == 2
    assert "--with-single requires serve" in capsys.readouterr().err


@pytest.mark.parametrize("enabled", [False, True])
def test_cli_explicit_opt_in_without_binding_a_port(app, monkeypatch, capsys, enabled):
    from contextlib import nullcontext

    mounts = []

    def load(reports, books, catalogs):
        assert books is app.books and catalogs is app.catalogs
        mounts.append("single")
        return app.review

    def server(books, catalogs, links, port, *, review=None):
        assert port == 18782 and review is (app.review if enabled else None)
        return nullcontext(SimpleNamespace(server_port=port, serve_forever=lambda: None))

    args = ["review_carry_maps.py", "serve"] + (["--with-single"] if enabled else [])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(maps, "load_reports", lambda _: (app.books, app.catalogs, app.links))
    monkeypatch.setattr(maps, "load_review", load)
    monkeypatch.setattr(maps, "make_server", server)
    maps.main()
    assert mounts == (["single"] if enabled else [])
    assert ("/single/" in capsys.readouterr().out) is enabled


def test_registered_collector_uses_one_parent_and_exact_tick(app, monkeypatch):
    import test_carry_case_links as sample

    from dota_items.workflow import carry_chronology

    mid = sample.MID
    knife = sample._knife()
    knife[1]["observations"]["last_hit_increases"] = []
    monkeypatch.setattr(archive, "historical_matches", lambda: list(range(mid, mid + 140)))
    monkeypatch.setattr(
        archive, "knife", lambda *, followup: [knife] if followup else pytest.fail()
    )
    monkeypatch.setattr(archive, "KNIFE", replace(archive.KNIFE, cases=1))
    monkeypatch.setattr(archive, "WAVE", replace(archive.WAVE, cases=1))
    monkeypatch.setattr(maps.arrival, "POPULATION", (1, 1, 1, 1))

    books, catalogs = {}, {}
    registered = maps.presentation

    def views_for_chain(name, root, files):
        if name == "single":
            return registered(name, root, files)
        return {"app.js": b"simulated"}

    monkeypatch.setattr(maps, "presentation", views_for_chain)
    for layer, pairs in zip(maps.RELEASES, sample._chain(), strict=True):
        [(before, after)] = pairs
        key = before["id"]
        books[layer] = app.book(
            Path("chain") / layer,
            {
                f"before/{key}.json": encode(before),
                f"after/{key}.json": encode(after),
            },
        )
        catalogs[layer] = {"cases": [{k: before[k] for k in ("id", "match", "team", "actor", "t")}]}
    catalogs["arrival"]["opening"] = {"id": key}
    report, edges = maps._audit(books, catalogs, counters=True, local=True)
    assert report == maps.audit_cases(books, catalogs, counters=True)
    assert report["coverage"]["arrival_tick"]["unique"] == 1
    assert str(mid) not in json.dumps(report)
    catalog = {"cases": [dict(id=knife[0]["id"], match=mid, side=2, t=63, hero=sample.HERO)]}

    def lookup(layer, case, **options):
        return carry_chronology.links_for(edges, layer, case, revealed=True, **options)

    get = maps.make_server(books, catalogs, {}, 18782, review=(app.single, catalog, lookup))
    wave = json.loads(get("/wave/chronology/" + key)[1])
    assert wave["rows"] == [
        dict(
            case=knife[0]["id"], second=63, relation="in_access_window", window_target=sample.CREEP
        )
    ]
    tick = json.loads(get(f"/arrival/chronology/{key}/63/{sample.CREEP}")[1])
    assert tick["rows"] == [
        dict(case=knife[0]["id"], second=63, relation="same_target", tick_verified=True)
    ]


def _lookup(app, missing=None):
    def lookup(layer, case, *, access=False, second=None, target=None):
        rows = app.lookup(layer, case, access=access, second=second, target=target)
        if layer == missing:
            return []
        if layer == "single" and case == SINGLE:
            return [dict(r, window_target=UNIT, window_second=63) for r in rows]
        return rows

    return lookup


def test_example_is_optional_and_only_returns_one_key(app):
    app.build(None)("/single/example", 404)
    get = app.build((app.single, app.catalog, _lookup(app)))
    for url in (
        "/wave/example",
        "/window/example",
        "/arrival/example",
        "/single/example/?case=" + SINGLE,
        "/single/example?case=" + SINGLE,
    ):
        get(url, 404)
    assert not app.calls
    headers, body = get("/single/example")
    assert json.loads(body) == {"case": SINGLE}
    assert headers["Content-Type"] == "application/json"
    assert [call[0] for call in app.calls] == ["single", "single", "window", "arrival"]
    assert not any("/after/" in str(p) for p in app.reads)


@pytest.mark.parametrize("missing", ["single", "window", "arrival", "target"])
def test_missing_relation_cannot_recommend_a_different_example(app, missing):
    if missing == "target":
        app.links[PARENT]["targets"] = [[63, "43-7"]]
    get = app.build((app.single, app.catalog, _lookup(app, missing)))
    get("/single/example", 409)


def test_local_footer_has_no_reveal_or_case_and_keeps_independent_original():
    wave = '<a href="http://127.0.0.1:18774/">对线一刀复盘 ↗</a>'.encode()
    assert maps._entry(wave, True).decode() == '<a href="../single/">打开八秒判断目录 ↗</a>'
    assert maps._entry(wave, False).decode() == (
        '<a href="http://127.0.0.1:18774/">对线一刀复盘（需另启 18774）↗</a>'
    )
    assert "需另启 18772" in maps._entry("回看原地图 ↗".encode(), True).decode()
