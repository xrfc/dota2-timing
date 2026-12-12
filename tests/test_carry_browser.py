"""Exercise the four real map handlers with in-memory, synthetic records.

With CARRY_TEST_CDP_PORT, also open two temporary tabs on a dedicated local Chromium.
No original archives, browser profiles or match lists are needed for the HTTP checks.
"""

import json
import os
import shutil
import subprocess
from base64 import b64decode
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest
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


def server(routes, monkeypatch):
    stored, books, catalogs = {}, {}, {}
    for layer, folder in LAYERS.items():
        prefix = f"/{layer}/"
        payloads = {
            route.removeprefix(prefix): json.dumps(value).encode()
            for route, value in routes.items()
            if route.startswith(prefix) and route.endswith(".json")
        }
        for asset in ("index.html", "app.js", "style.css"):
            payloads[asset] = (UI / folder / asset).read_bytes()
        payloads["terrain.png"] = PIXEL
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


def test_synthetic_carry_navigation(monkeypatch):
    port = os.environ.get("CARRY_TEST_CDP_PORT")
    node = shutil.which("node")
    if not node and not port:
        pytest.skip("Synthetic map fixtures require Node.js")
    assert node
    subprocess.run([node, "--check", HERE / "carry_browser.cjs"], check=True, timeout=10)
    routes = json.loads(subprocess.check_output([node, HERE / "carry_fixtures.cjs"], timeout=10))
    with server(routes, monkeypatch) as http:
        worker = Thread(target=http.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            for url, expected in routes.items():
                conn = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
                try:
                    conn.request("GET", url)
                    res = conn.getresponse()
                    assert res.status == 200, url
                    assert json.loads(res.read()) == expected, url
                finally:
                    conn.close()
            if port:
                assert port.isascii() and port.isdecimal() and 0 < int(port) <= 65535
                driver = HERE / "carry_browser.cjs"
                subprocess.run([node, driver, str(http.server_port), port], check=True, timeout=90)
        finally:
            http.shutdown()
            worker.join()
