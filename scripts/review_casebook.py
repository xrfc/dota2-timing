"""Open the frozen carry review or a separate, synthetic decision walkthrough."""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import json_bytes
from dota_items.workflow.decision_case import OutOfSequence
from dota_items.workflow.decision_demo import synthetic_book
from dota_items.workflow.review_casebook import (
    UI,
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
    return _serve(port, files, entry)


def make_synthetic_server(port, *, book=None):
    """Only a fixed asset list and the schedule are readable without an explicit step."""
    if book is None:
        book = synthetic_book()
    files = {
        "/" + name: read_source_bytes(UI / name)
        for name in (
            "decision.html",
            "decision-income.js",
            "decision-schema.js",
            "decision-panels.js",
            "decision.js",
            "decision.css",
        )
    }
    files["/catalog.json"] = json_bytes(book.catalog())
    return _serve(port, files, "/decision.html", book=book)


def _fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated field")
    return fields


def _serve(port, files, entry, *, book=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_error(self, code, message=None, explain=None):
            # A superseded observation may disconnect before its 409 is written.
            # Keep source errors and all other write failures distinguishable.
            try:
                super().send_error(code, message, explain)
            except (BrokenPipeError, ConnectionResetError):
                if book is None:
                    raise
                self.close_connection = True

        def local(self):
            hosts = {f"{name}:{self.server.server_port}" for name in ("localhost", "127.0.0.1")}
            host = self.headers.get("Host")
            route = urlsplit(self.path)
            navigation = (
                route.path == "/"
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
                and self.headers.get("Sec-Fetch-Dest") == "document"
            )
            return not (
                host not in hosts
                or self.headers.get_all("Host") != [host]
                or self.headers.get("Origin") not in (None, "http://" + host)
                or len(self.headers.get_all("Origin", [])) > 1
                or (
                    self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
                    and not navigation
                )
                or any(
                    k.lower().startswith("x-forwarded-") or k.lower() == "forwarded"
                    for k in self.headers
                )
            )

        def send_file(self, head=False):
            if not self.local():
                return self.send_error(403)
            route = urlsplit(self.path)
            query = r"case=[a-f0-9]{64}" if book is not None else r"clip=[a-f0-9]{64}"
            if (
                route.netloc
                or route.scheme
                or route.fragment
                or (book is not None and "?" in self.path and not route.query)
                or (route.query and not (route.path == "/" and re.fullmatch(query, route.query)))
            ):
                return self.send_error(404)
            path = entry if route.path == "/" else route.path
            if path not in files:
                return self.send_error(404)
            self.send_bytes(files[path], MIME[Path(path).suffix], head=head)

        def send_bytes(self, data, mime, *, head=False, ticket=None):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            if ticket is not None:
                self.send_header("X-Review-Ticket", ticket)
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

        def do_POST(self):
            if book is None:
                return self.send_error(501)
            if not self.local() or self.headers.get("Origin") is None:
                return self.send_error(403)
            if self.path not in ("/observation", "/action", "/outcome"):
                return self.send_error(404)
            lengths = self.headers.get_all("Content-Length", [])
            if (
                self.headers.get_all("Content-Type") != ["application/json"]
                or "Transfer-Encoding" in self.headers
                or len(lengths) != 1
                or not re.fullmatch("[1-9][0-9]{0,3}", lengths[0])
                or int(lengths[0]) > 1024
            ):
                return self.send_error(400)
            try:
                self.connection.settimeout(5)
                payload = self.rfile.read(int(lengths[0]))
                if len(payload) != int(lengths[0]):
                    return self.send_error(400)
                request = json.loads(payload.decode("utf-8"), object_pairs_hook=_fields)
            except (ValueError, OSError, RecursionError):
                return self.send_error(400)
            try:
                body, ticket = book.reveal(self.path[1:], request)
                data = json_bytes(body)
            except OutOfSequence:
                return self.send_error(409)
            except (ValueError, LookupError, TypeError, ArithmeticError, OSError):
                return self.send_error(422)
            # A quick switch cancels the older tab request after its ticket may have rotated.
            # Only the socket write may be abandoned. Producer failures remain visible above.
            try:
                self.send_bytes(data, MIME[".json"], ticket=ticket)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["prepare", "verify", "audit-coverage", "serve", "view", "synthetic"]
    )
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--port", type=int, default=18770)
    args = parser.parse_args()
    if args.command == "synthetic" and args.directory is not None:
        parser.error("合成示例不接受复盘目录。")
    if args.directory is None:
        args.directory = DEFAULT
    if args.command == "audit-coverage":
        import sys

        try:
            report = audit_coverage(args.directory)
        except (OSError, ValueError, LookupError, TypeError, AttributeError, ArithmeticError):
            parser.error("请核对原 140 场开发复盘册 book-v2、回执和全部发布文件。")
        sys.stdout.buffer.write(json_bytes(report))
    elif args.command in ("serve", "view", "synthetic"):
        server = (
            make_synthetic_server(args.port)
            if args.command == "synthetic"
            else make_server(args.directory, args.port, viewer=args.command == "view")
        )
        with server:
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
