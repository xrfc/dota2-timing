"""Exercise the combined and standalone maps with synthetic records.

With CARRY_TEST_CDP_PORT, also open temporary tabs on a dedicated local Chromium.
No original archives, browser profiles or match lists are needed for the HTTP checks.
"""

import json
import os
import shutil
import subprocess
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

import pytest
from test_carry_map_views import fetch, module, running, synthetic_map
from test_carry_maps import maps

HERE = Path(__file__).parent
UI = maps.NAV.parent.parent
LAYERS = {
    "single": "lane_assessment_ui",
    "wave": "whole_wave_ui",
    "window": "last_hit_ui",
    "arrival": "attack_arrival_ui",
}
PIXEL = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def map_assets(routes, layer):
    folder = LAYERS[layer]
    prefix = f"/{layer}/"
    payloads = {
        route.removeprefix(prefix): json.dumps(value).encode()
        for route, value in routes.items()
        if route.startswith(prefix) and route.endswith(".json")
    }
    for asset in ("index.html", "app.js", "style.css"):
        payloads[asset] = (UI / folder / asset).read_bytes()
    payloads["terrain.png"] = PIXEL
    return payloads


def server(routes, monkeypatch):
    stored, books, catalogs = {}, {}, {}
    for layer in LAYERS:
        prefix = f"/{layer}/"
        payloads = map_assets(routes, layer)
        root = Path("mock") / layer
        files = {}
        for name, data in payloads.items():
            stored[root / "public" / name] = data
            files[name] = sha256(data).hexdigest()
        books[layer] = root, files
        catalogs[layer] = routes[prefix + "catalog.json"]

    def lookup(layer, case, *, access=False, second=None, target=None):
        kind = "chronology-context" if access else "chronology"
        path = f"/{layer}/{kind}/{case}"
        if second is not None:
            path += f"/{second}/{target}"
        return routes[path]["rows"]

    # Substitute only the published store and the release-specific UI pin.
    # Routing, HTML integration, per-file hashes and cross-book checks run normally.
    monkeypatch.setattr(maps.arrival, "read_source_bytes", stored.__getitem__)
    monkeypatch.setattr(
        maps,
        "presentation",
        lambda _, root, files: {"app.js": maps.arrival.verified_file(root, files, "app.js")},
    )
    review = books.pop("single"), catalogs.pop("single"), lookup
    return maps.make_server(books, catalogs, maps.link_catalog(catalogs), 0, review=review)


@pytest.fixture(scope="module")
def fixtures():
    node = shutil.which("node")
    if not node and not os.environ.get("CARRY_TEST_CDP_PORT"):
        pytest.skip("Synthetic map fixtures require Node.js")
    assert node
    subprocess.run([node, "--check", HERE / "carry_browser.cjs"], check=True, timeout=10)
    return json.loads(subprocess.check_output([node, HERE / "carry_fixtures.cjs"], timeout=10))


def test_synthetic_carry_routes(fixtures, monkeypatch):
    with running(server(fixtures, monkeypatch)) as http:
        for url, expected in fixtures.items():
            status, body, _ = fetch(http, url)
            assert status == 200, url
            assert json.loads(body) == expected, url


@pytest.mark.parametrize(
    "layer,stem",
    [
        ("combined", None),
        ("wave", "review_whole_wave"),
        ("window", "review_last_hit_window"),
        ("arrival", "review_attack_arrival"),
    ],
)
def test_synthetic_carry_navigation(layer, stem, fixtures, tmp_path, monkeypatch):
    port = os.environ.get("CARRY_TEST_CDP_PORT")
    if not port:
        pytest.skip("Map navigation requires a dedicated Chromium port")
    assert port.isascii() and port.isdecimal() and 0 < int(port) <= 65535
    node = shutil.which("node")
    assert node
    if stem:
        service = synthetic_map(module(stem), tmp_path, monkeypatch, map_assets(fixtures, layer))
    else:
        service = server(fixtures, monkeypatch)
    with running(service) as http:
        args = [node, HERE / "carry_browser.cjs", str(http.server_port), port]
        if stem:
            args.append(layer)
        subprocess.run(args, check=True, timeout=90)
