"""Freeze decision-time forecasts, grade the following eight seconds and open the local map."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.workflow.carry_map_views import presentation
from dota_items.workflow.lane_assessment_book import (
    BOOK,
    DEFAULT,
    freeze,
    grade,
    source_book,
    verified_file,
    verify,
)

TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}


def make_server(directory, frozen, port, *, original=False, original_view=False):
    files = source_book(directory)[0] if original else verify(directory, frozen)[0]
    case_folder = "case" if original else "before"
    display = presentation(
        "trade" if original else "single", directory, files, original=original_view
    )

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
                and f"{case_folder}/{key}.json" in files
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
                data = verified_file(directory, files, name)
                payload = display.get(name, data)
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
    parser.add_argument("command", choices=("freeze", "grade", "verify", "serve", "serve-original"))
    parser.add_argument("--book", type=Path, default=BOOK)
    parser.add_argument("--frozen", type=Path, default=DEFAULT / "frozen")
    parser.add_argument("--directory", type=Path, default=DEFAULT / "published")
    parser.add_argument("--port", type=int)
    parser.add_argument(
        "--freeze-sha256", help="receipt digest printed by freeze, required to grade"
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument(
        "--original-view",
        action="store_true",
        help="Serve the original published page without display corrections",
    )
    args = parser.parse_args()
    if args.original_view and args.command not in ("serve", "serve-original"):
        parser.error("--original-view applies only to serving a map")
    if args.workers < 1:
        parser.error("workers must be positive")
    if args.command in ("serve", "serve-original"):
        original = args.command == "serve-original"
        directory = args.book if original else args.directory
        port = args.port if args.port is not None else (18772 if original else 18774)
        with make_server(
            directory, args.frozen, port, original=original, original_view=args.original_view
        ) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if args.command == "freeze":
        result = freeze(args.book, args.frozen, args.workers)
    elif args.command == "grade":
        if not args.freeze_sha256:
            parser.error("grade requires the receipt digest printed by freeze")
        result = grade(args.book, args.frozen, args.directory, args.workers, args.freeze_sha256)
    else:
        result = verify(args.directory, args.frozen)[1]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
