"""Review a wave, its last-hit window and the same creep's attack arrival on one local port."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from dota_items.data.source_io import parse_source_json
from dota_items.workflow import attack_arrival_book as arrival
from dota_items.workflow import last_hit_book as window
from dota_items.workflow import whole_wave_book as wave

ARRIVAL_SHA = "fe3ad4761047bb3417ba9a5c534f68024bb7c2565463e9bef1704069aedd41f6"
RELEASES = {
    "wave": (wave, window.PARENT_SHA),
    "window": (window, arrival.PARENT_SHA),
    "arrival": (arrival, ARRIVAL_SHA),
}
NAV = wave.UI.parent / "carry_map_ui" / "navigation.js"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}


def case_index(catalog):
    rows = {}
    for row in catalog["cases"]:
        key = row["id"]
        if key != f"{row['match']}-{row['team']}-{row['t']}" or key in rows:
            raise ValueError("Invalid or repeated map case identity")
        rows[key] = row
    return rows


def link_catalog(catalogs):
    """Join only exact parent windows. An entity must also match the exact sample second."""
    waves, windows, arrivals = (case_index(catalogs[k]) for k in RELEASES)
    for children, parents in ((windows, waves), (arrivals, windows)):
        for key, child in children.items():
            if key not in parents or child["actor"] != parents[key]["actor"]:
                raise ValueError(f"Child case has no matching parent: {key}")
    opening = catalogs["arrival"]["opening"]
    links = {}
    for key, row in windows.items():
        targets = arrivals.get(key, {}).get("targets", [])
        preferred = targets[0] if targets else None
        if key == opening["id"]:
            preferred = [opening["second"], opening["target"]]
            if preferred not in targets:
                raise ValueError("Opening target missing from registered seconds")
        links[key] = {"targets": targets, "preferred": preferred, "entry": row["entry"]}
    if opening["id"] not in arrivals:
        raise ValueError("Opening case missing from arrival catalog")
    return links


def load_reports(reports):
    books, catalogs = {}, {}
    for name, (module, expected) in RELEASES.items():
        root = reports / module.DEFAULT.name / "published"
        receipt = parse_source_json(arrival.checked(root / "receipt.json", expected))
        if receipt["schema"] != module.RELEASE:
            raise ValueError(f"Wrong {name} map release")
        files = receipt["files"]
        catalogs[name] = arrival.document(root, files, "catalog.json")
        books[name] = (root, files)
    return books, catalogs, link_catalog(catalogs)


def make_server(books, catalogs, links, port):
    opening = catalogs["arrival"]["opening"]["id"]
    cases = {key: case_index(value) for key, value in catalogs.items()}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.serve()

        def do_HEAD(self):
            self.serve(head=True)

        def serve(self, head=False):
            host = self.headers.get("Host")
            if (
                self.headers.get_all("Host") != [host]
                or host
                not in {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
                or self.headers.get("Origin") not in (None, "http://" + host)
                or self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
                or any(
                    k.lower().startswith("x-forwarded-") or k.lower() == "forwarded"
                    for k in self.headers
                )
            ):
                return self.send_error(403)
            route = urlsplit(self.path)
            if route.scheme or route.netloc or route.fragment:
                return self.send_error(404)
            if route.path == "/" and not route.query:
                self.send_response(302)
                self.send_header("Location", "/wave/?" + urlencode({"case": opening}))
                self.end_headers()
                return
            parts = route.path.split("/", 2)
            if len(parts) != 3 or parts[1] not in books:
                return self.send_error(404)
            layer, path = parts[1:]
            root, files = books[layer]
            if route.query:
                params = parse_qs(route.query)
                if (
                    path
                    or len(params.get("case", [])) != 1
                    or params["case"][0] not in cases[layer]
                ):
                    return self.send_error(404)
            try:
                if not path:
                    path = "index.html"
                    body = (RELEASES[layer][0].UI / path).read_bytes()
                    body = (
                        body.replace(b'"/style.css"', b'"style.css"')
                        .replace(b'"/app.js"', b'"app.js"')
                        .replace(b"<head>", b'<head><script src="navigation.js"></script>')
                    )
                elif path == "app.js":
                    body = (RELEASES[layer][0].UI / path).read_bytes()
                elif path == "navigation.js":
                    body = NAV.read_bytes()
                elif path.startswith("links/"):
                    case = path.removeprefix("links/")
                    if case not in cases[layer]:
                        return self.send_error(404)
                    body = json.dumps(links.get(case)).encode()
                elif path in files and path != "index.html":
                    body = arrival.verified_file(root, files, path)
                else:
                    return self.send_error(404)
            except (OSError, ValueError):
                return self.send_error(409)
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(Path(path).suffix, "application/json"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; "
                "frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            )
            self.end_headers()
            if not head:
                self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "serve"))
    parser.add_argument("--reports", type=Path, default=wave.ROOT / "reports")
    parser.add_argument("--port", type=int, default=18782)
    args = parser.parse_args()
    try:
        books, catalogs, links = load_reports(args.reports)
        if args.command == "verify":
            for root, files in books.values():
                for name in files:
                    arrival.verified_file(root, files, name)
            print(json.dumps({k: len(v["cases"]) for k, v in catalogs.items()}))
            return
        with make_server(books, catalogs, links, args.port) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(1, f"复盘地图无法启动或核验：{error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
