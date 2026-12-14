"""Check the offline command using four in-memory publications and no ports."""

import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_carry_chronology_routes as routes

from dota_items.workflow import carry_chronology

maps = routes.maps
synthetic_app = routes.app
VIEWS = {"wave": "whole", "window": "swing", "arrival": "arrival", "single": "single"}
ASSETS = ("navigation.js", "navigation.css", "chronology.js")
THREE = {"wave": 1, "window": 1, "arrival": 1}


@pytest.fixture
def bundle(synthetic_app, monkeypatch):
    a = synthetic_app

    def forbidden(*args, **kwargs):
        pytest.fail("Offline verification must not create or start a server")

    monkeypatch.setattr(maps, "make_server", forbidden)
    monkeypatch.setattr(maps, "ThreadingHTTPServer", forbidden)

    # Keep the actual receipt, file, catalog and presentation readers. Each layer
    # has an independent script so a skipped layer cannot pass by sharing one read.
    a.scene.update(entry=63, targets=[[63, routes.UNIT]])
    a.catalogs["arrival"]["opening"].update(second=63, target=routes.UNIT)
    a.books = {"single": a.single}
    for layer, view in VIEWS.items():
        current = maps.VIEWS[view]
        folder = Path("mock/current") / view
        a.records[folder / "app.js"] = a.records[current.folder / "app.js"]
        current = replace(current, folder=folder)
        if layer != "single":
            module = SimpleNamespace(DEFAULT=Path("mock") / layer, RELEASE="synthetic")
            root = module.DEFAULT / "published"
            data = {**a.primary, "catalog.json": routes.encode(a.catalogs[layer])}
            a.books[layer] = a.book(root, data)
            files = a.books[layer][1]
            raw = routes.encode({"schema": module.RELEASE, "files": files})
            a.records[root / "receipt.json"] = raw
            current = replace(current, receipt=routes.digest(raw))
            monkeypatch.setitem(maps.RELEASES, layer, (module, current.receipt))
            if view in ("swing", "arrival"):
                a.records[folder / "index.html"] = html = b"<html>current</html>"
                current = replace(current, html=(files["index.html"], routes.digest(html)))
        monkeypatch.setitem(maps.VIEWS, view, current)

    def read(path):
        if path not in a.records:
            raise FileNotFoundError(f"PRIVATE {path} {routes.SINGLE}")
        return a.read(path)

    class Nav(type(Path())):
        def read_bytes(self):
            return read(self)

    monkeypatch.setattr(maps, "read_source_bytes", read)
    monkeypatch.setattr(maps, "NAV", Nav("mock/navigation.js"))
    for name in ASSETS:
        a.records[maps.NAV.with_name(name)] = b"navigation"

    a.audit_file = maps.wave.ROOT / "docs/acceptance/carry-case-links-002.json"
    report = {"contradictions": {}, "registered_matches": 1}
    a.records[a.audit_file] = raw = routes.encode(report)
    monkeypatch.setattr(maps, "AUDIT_SHA", routes.digest(raw))
    a.stages = {"access_actor", "window_target", "arrival_tick"}

    def audit(books, catalogs, *, counters, local=False):
        assert counters and local
        return report, [(routes.SINGLE, routes.PARENT, 40, 63, routes.UNIT, a.stages)]

    monkeypatch.setattr(maps, "_audit", audit)
    return a


def invoke(monkeypatch, command="verify", *, single=True):
    args = ["review_carry_maps.py", command, "--reports", "mock"]
    monkeypatch.setattr(sys, "argv", args + (["--with-single"] if single else []))
    maps.main()


def rejected(monkeypatch, capsys):
    with pytest.raises(SystemExit) as stopped:
        invoke(monkeypatch)
    assert stopped.value.code == 1
    out, err = capsys.readouterr()
    assert not out and err.strip()
    private = (
        "PRIVATE",
        "mock",
        "Traceback",
        "private-verdict",
        routes.SINGLE,
        routes.PARENT,
        routes.UNIT,
        ".json",
        ".png",
        ".js",
        ".css",
        ".html",
        "No verified eight-second",
    )
    assert not any(token in err for token in private)


def test_verify_four_reads_all_assets_and_only_prints_counts(bundle, monkeypatch, capsys):
    invoke(monkeypatch)
    out, err = capsys.readouterr()
    assert not err and json.loads(out) == {**THREE, "single": 2}
    reads = set(bundle.reads)
    for layer, (root, files) in bundle.books.items():
        assert root / "receipt.json" in reads
        assert {root / "public" / name for name in files} <= reads
        assert maps.VIEWS[VIEWS[layer]].folder / "app.js" in reads
    for view in ("swing", "arrival"):
        assert maps.VIEWS[view].folder / "index.html" in reads
    assert {maps.NAV.with_name(name) for name in ASSETS} <= reads
    assert bundle.audit_file in reads


@pytest.mark.parametrize("layer", VIEWS)
@pytest.mark.parametrize("name", ["receipt.json", "public/terrain.png", "public/app.js"])
def test_each_receipt_and_archived_asset_is_verified(bundle, monkeypatch, capsys, layer, name):
    root, _ = bundle.books[layer]
    bundle.records[root / name] += b" "
    rejected(monkeypatch, capsys)


@pytest.mark.parametrize("name", [*VIEWS.values(), "swing-html", "arrival-html"])
def test_registered_replacement_must_match(bundle, monkeypatch, capsys, name):
    view = maps.VIEWS[name.removesuffix("-html")]
    asset = "index.html" if name.endswith("-html") else "app.js"
    bundle.records[view.folder / asset] += b" "
    rejected(monkeypatch, capsys)


def test_no_silent_fallback_to_archived_view(bundle, monkeypatch, capsys):
    # presentation() returns {} if the old app.js isn't the registered original.
    monkeypatch.setitem(maps.VIEWS, "whole", replace(maps.VIEWS["whole"], original="0" * 64))
    rejected(monkeypatch, capsys)


@pytest.mark.parametrize("name", ASSETS)
@pytest.mark.parametrize("missing", [False, True])
def test_navigation_must_be_readable_and_nonempty(bundle, monkeypatch, capsys, name, missing):
    path = maps.NAV.with_name(name)
    if missing:
        del bundle.records[path]
    else:
        bundle.records[path] = b""
    rejected(monkeypatch, capsys)


def test_pinned_audit_must_match(bundle, monkeypatch, capsys):
    bundle.records[bundle.audit_file] += b" "
    rejected(monkeypatch, capsys)


def test_same_target_without_tick_is_insufficient(bundle, monkeypatch, capsys):
    bundle.stages.remove("arrival_tick")
    rejected(monkeypatch, capsys)


@pytest.mark.parametrize("missing", ["window", "arrival"])
def test_example_requires_both_reverse_links(bundle, monkeypatch, capsys, missing):
    real = carry_chronology.links_for

    def lookup(edges, layer, *args, **kwargs):
        if layer == missing:
            return []
        return real(edges, layer, *args, **kwargs)

    monkeypatch.setattr(carry_chronology, "links_for", lookup)
    rejected(monkeypatch, capsys)


@pytest.mark.parametrize("error", [FileNotFoundError, ValueError])
def test_raw_error_is_not_printed(bundle, monkeypatch, capsys, error):
    def fail(*args, **kwargs):
        raise error(f"PRIVATE mock/after/{routes.SINGLE}.json {routes.UNIT}")

    monkeypatch.setattr(maps, "_audit", fail)
    rejected(monkeypatch, capsys)


def test_verify_three_stays_independent(bundle, monkeypatch, capsys):
    def forbidden(*args):
        pytest.fail("Ordinary verify must not require the eight-second review")

    monkeypatch.setattr(maps, "load_review", forbidden)
    bundle.records[bundle.single[0] / "receipt.json"] = b""
    bundle.records[maps.VIEWS["whole"].folder / "app.js"] = b""
    bundle.records[maps.NAV] = b""
    invoke(monkeypatch, single=False)
    out, err = capsys.readouterr()
    assert not err and out == json.dumps(THREE) + "\n"
    assert bundle.single[0] / "receipt.json" not in bundle.reads


@pytest.mark.parametrize("command", ["audit", "audit-counters"])
def test_standalone_audit_mode(bundle, monkeypatch, capsys, command):
    def audit(books, catalogs, *, counters, local=False):
        assert counters == (command == "audit-counters") and not local
        assert set(books) == set(catalogs) == set(THREE)
        return {"contradictions": {}, "counters": counters}, None

    monkeypatch.setattr(maps, "_audit", audit)
    invoke(monkeypatch, command, single=False)
    out, err = capsys.readouterr()
    assert not err and json.loads(out) == {
        "contradictions": {},
        "counters": command == "audit-counters",
    }


@pytest.mark.parametrize("command", ["audit", "audit-counters"])
def test_audit_rejects_opt_in_before_reading(bundle, monkeypatch, capsys, command):
    with pytest.raises(SystemExit) as stopped:
        invoke(monkeypatch, command)
    assert stopped.value.code == 2 and not bundle.reads
    assert "--with-single" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "single"),
    [("verify", True), ("verify", False), ("audit", False), ("audit-counters", False)],
)
def test_interrupted_checks_stop_without_success(bundle, monkeypatch, capsys, command, single):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(maps, "load_reports", interrupt)
    with pytest.raises(SystemExit) as stopped:
        invoke(monkeypatch, command, single=single)
    assert stopped.value.code == 130
    out, err = capsys.readouterr()
    assert not out and "中断" in err
