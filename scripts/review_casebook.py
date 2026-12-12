"""Prepare, verify or open the full read-only local carry review."""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.workflow.review_casebook import (
    audit_coverage,
    prepare_book,
    read_book,
    read_viewer,
)

DEFAULT = Path(__file__).resolve().parents[1] / "reports/review-casebook-20261210/book-v2"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
}


def make_server(directory, port, *, viewer=False):
    files = read_viewer(directory) if viewer else read_book(directory)[0]
    entry = "/viewer.html" if viewer else "/index.html"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_file(self, head=False):
            hosts = {f"{name}:{self.server.server_port}" for name in ("localhost", "127.0.0.1")}
            host = self.headers.get("Host")
            route = urlsplit(self.path)
            navigation = (
                route.path == "/"
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
                and self.headers.get("Sec-Fetch-Dest") == "document"
            )
            if (
                host not in hosts
                or self.headers.get_all("Host") != [host]
                or self.headers.get("Origin") not in (None, "http://" + host)
                or (
                    self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
                    and not navigation
                )
                or any(
                    k.lower().startswith("x-forwarded-") or k.lower() == "forwarded"
                    for k in self.headers
                )
            ):
                return self.send_error(403)
            if (
                route.netloc
                or route.scheme
                or route.fragment
                or (
                    route.query
                    and not (route.path == "/" and re.fullmatch(r"clip=[a-f0-9]{64}", route.query))
                )
            ):
                return self.send_error(404)
            path = entry if route.path == "/" else route.path
            if path not in files:
                return self.send_error(404)
            data = files[path]
            self.send_response(200)
            self.send_header("Content-Type", MIME[Path(path).suffix])
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            if not head:
                self.wfile.write(data)

        def do_GET(self):
            self.send_file()

        def do_HEAD(self):
            self.send_file(head=True)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "verify", "audit-coverage", "serve", "view"])
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--port", type=int, default=18770)
    args = parser.parse_args()
    if args.command == "audit-coverage":
        import sys

        from dota_items.storage import json_bytes

        try:
            report = audit_coverage(args.directory)
        except (OSError, ValueError, LookupError, TypeError, AttributeError, ArithmeticError):
            parser.error("请核对原 140 场开发复盘册 book-v2、回执和全部发布文件。")
        sys.stdout.buffer.write(json_bytes(report))
    elif args.command in ("serve", "view"):
        with make_server(args.directory, args.port, viewer=args.command == "view") as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        summary = (
            prepare_book(args.directory)
            if args.command == "prepare"
            else read_book(args.directory)[1]
        )
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
