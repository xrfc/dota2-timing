"""Prepare, verify and open the first-ten-minute lane trade maps on localhost."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.workflow.carry_map_views import presentation
from dota_items.workflow.lane_trade_book import ROOT, prepare, verified_file, verify

DEFAULT = ROOT / "reports/lane-trade-20261210/published"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}


def make_server(directory, port, *, original_view=False):
    files, _ = verify(directory)
    display = presentation("trade", directory, files, original=original_view)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def serve_file(self, head=False):
            host = self.headers.get("Host")
            allowed = [f"{s}:{self.server.server_port}" for s in ("127.0.0.1", "localhost")]
            route = urlsplit(self.path)
            landing = (
                route.path == "/"
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
                and self.headers.get("Sec-Fetch-Dest") == "document"
            )
            if (
                host not in allowed
                or self.headers.get_all("Host") != [host]
                or self.headers.get("Origin") not in (None, "http://" + host)
                or self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
                and not landing
                or any(
                    h.lower().startswith("x-forwarded-") or h.lower() == "forwarded"
                    for h in self.headers
                )
            ):
                return self.send_error(403)
            name = "index.html" if route.path == "/" else route.path.removeprefix("/")
            key = route.query.removeprefix("case=")
            case_link = (
                route.path == "/"
                and route.query.startswith("case=")
                and f"case/{key}.json" in files
            )
            if (
                (route.query and not case_link)
                or route.scheme
                or route.netloc
                or route.fragment
                or name not in files
            ):
                return self.send_error(404)
            try:
                payload = verified_file(directory, files, name)
                payload = display.get(name, payload)
            except (ValueError, OSError):
                return self.send_error(409)
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(Path(name).suffix, "application/json"))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify", "serve"))
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--port", type=int, default=18772)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--original-view", action="store_true", help="回放冻结时的旧文案")
    args = parser.parse_args()
    if args.original_view and args.command != "serve":
        parser.error("--original-view applies only to serving the map")
    if args.command == "serve":
        with make_server(args.directory, args.port, original_view=args.original_view) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        result = (
            prepare(args.directory, args.workers)
            if args.command == "prepare"
            else verify(args.directory)[1]
        )
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
