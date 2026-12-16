"""Serve corrected assets only for the corresponding verified map publication.

Each book supplies the verifier for its own publication. Replacements are
in memory only and never become part of published receipts.
"""

from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.data.source_io import parse_source_json, read_source_bytes


@dataclass(frozen=True)
class View:
    receipt: str
    folder: Path
    original: str
    current: str
    html: tuple[str, str] | None = None
    script: str = "app.js"


VIEWS = {
    "trade": View(
        "9068b1f528e5c86097794c1808ab1541099c9fa990bcc663fd2a8a54d9685afd",
        Path(__file__).with_name("lane_trade_ui"),
        "62e79a175f8fbd2775d47092d955f1b96aef9695621dca84a2e4484e8b2fb4ab",
        "b3d8886aa6b3bd725f48ce7b12e8bdce7c7502d8c99c647bf31fe0a1e19173b5",
        script="lane.js",
    ),
    "single": View(
        "49f427ee516d78cf9b6bd5c301d1e20f69850d06663ccf26fd203aa720a51bf8",
        Path(__file__).with_name("lane_assessment_ui"),
        "2d71483a4cada21450e5b1fccee448fc572f48b456b869c2d2fb1059ce70e709",
        "fee420249baf1cdcee16c283d8541975f885cb54777e348236053869f0a5091a",
    ),
    "whole": View(
        "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b",
        Path(__file__).with_name("whole_wave_ui"),
        "d7954eb2ffc81cb046cbfd4fc7a27fd3d16098cdfbc99d8dc83af5c84b878f3e",
        "1aac3e4409d883a0d3f19a35659f12b22fc2cf71322361a72e456e15920ec732",
    ),
    "swing": View(
        "2417fb35c064663e06271be0ec66bb34a706a2f73bbf45420bda6624a07b99ba",
        Path(__file__).with_name("last_hit_ui"),
        "07c821a69d66e824ae67a1bf0324f3c7afc8c361f01dc15ba8cd8255596dd631",
        "cc56a6818bcff6b4d7d3289da746dc5ae05a3222eaf2d39a2c29bd46d18acb7c",
        (
            "9ca5a7527d4805a7e6df1c344f1a82d2e865407bf7866046f3f24c2adc408e65",
            "42ff2258a21e56acb91a31f6080e1363aaac850dd439230ce6c6ad4cfc03ce96",
        ),
    ),
    "arrival": View(
        "fe3ad4761047bb3417ba9a5c534f68024bb7c2565463e9bef1704069aedd41f6",
        Path(__file__).with_name("attack_arrival_ui"),
        "37d65f2fb07537d8671b88c36c185c630bbe5bdd87cda2a43501e88406737f74",
        "89d2ae21307150002e320f843b6b94e1eb91ebd8a0a7c65ee5a43d35a3b66d96",
        (
            "423adfb20ed76be52af5e5b874f14b741090d8405218c857deb3124166195041",
            "e5345195f201f04e0d8eea892270b5150221290cc4e3c0790c5e7058f8040af2",
        ),
    ),
}


def _checked(path, expected):
    content = read_source_bytes(path)
    if sha256(content).hexdigest() != expected:
        raise ValueError("Map fingerprint differs from the registered version")
    return content


def presentation(name, directory, files, *, original=False):
    """Leave other archived maps and fresh publications unchanged."""
    view = VIEWS.get(name)
    if original or view is None or files.get(view.script) != view.original:
        return {}
    receipt = parse_source_json(_checked(directory / "receipt.json", view.receipt))
    if receipt["files"] != files:
        raise ValueError("Map presentation differs from the registered files")
    result = {view.script: _checked(view.folder / view.script, view.current)}
    if view.html is not None:
        old, new = view.html
        if files.get("index.html") != old:
            raise ValueError("Map entry differs from the registered publication")
        result["index.html"] = _checked(view.folder / "index.html", new)
    return result


MEDIA_TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".png": "image/png",
}


def _local_request(headers, port, path):
    host = headers.get("Host")
    if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or headers.get_all("Host") != [host]:
        return False
    if headers.get("Origin") not in (None, "http://" + host):
        return False
    if any(
        name.lower().startswith("x-forwarded-") or name.lower() == "forwarded" for name in headers
    ):
        return False
    # A bookmark may arrive from another site. Only the landing document is eligible.
    return headers.get("Sec-Fetch-Site") in (None, "none", "same-origin") or (
        path == "/"
        and headers.get("Sec-Fetch-Mode") == "navigate"
        and headers.get("Sec-Fetch-Dest") == "document"
    )


def _asset_name(route, files, case_folder):
    if route.scheme or route.netloc or route.fragment:
        return None
    if route.query:
        if route.path != "/" or not route.query.startswith("case="):
            return None
        key = route.query.removeprefix("case=")
        if f"{case_folder}/{key}.json" not in files:
            return None
    name = "index.html" if route.path == "/" else route.path.removeprefix("/")
    return name if name in files else None


def map_server(port, *, files, case_folder, read_verified, display):
    """Serve a book's allowlist on loopback. Recheck the original even for HEAD and UI overrides."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def serve_file(self, head=False):
            route = urlsplit(self.path)
            if not _local_request(self.headers, self.server.server_port, route.path):
                return self.send_error(403)
            name = _asset_name(route, files, case_folder)
            if name is None:
                return self.send_error(404)
            try:
                original = read_verified(name)
                payload = display.get(name, original)
            except (ValueError, OSError):
                return self.send_error(409)
            self.send_response(200)
            self.send_header("Content-Type", MEDIA_TYPES.get(Path(name).suffix, "application/json"))
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            if not head:
                self.wfile.write(payload)

        def do_GET(self):
            self.serve_file()

        def do_HEAD(self):
            self.serve_file(head=True)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
