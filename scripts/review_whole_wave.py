"""Review opening waves on a loopback map; freeze judgments before grading the following wave."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.data.source_io import parse_source_json
from dota_items.workflow.whole_wave_book import (
    DEFAULT,
    ROOT,
    UI,
    checked,
    freeze,
    grade,
    verified_file,
    verify,
)

TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}

# Keep the original receipt and every archived byte verifiable. Only this
# release gets the corrected presentation by default, never an unpinned file.
WHOLE_RECEIPT = "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b"
OLD_VIEW = "d7954eb2ffc81cb046cbfd4fc7a27fd3d16098cdfbc99d8dc83af5c84b878f3e"
LOCAL_COUNTS_VIEW = "abe68811a8928bdb351f968c58d97f06ea919690a1f0c335b3c2f4b375649c8a"


# These archived HTML maps fetch their own absolute routes, so keep their original ports.
ARCHIVED_MAPS = {
    "last-hit": (
        ROOT / "reports/lane-assessment-20261211/published",
        "49f427ee516d78cf9b6bd5c301d1e20f69850d06663ccf26fd203aa720a51bf8",
        "before",
        18774,
    ),
    "trade": (
        ROOT / "reports/lane-trade-20261210/published",
        "9068b1f528e5c86097794c1808ab1541099c9fa990bcc663fd2a8a54d9685afd",
        "case",
        18772,
    ),
}


def make_server(directory, frozen, port, map_name="whole", *, original_view=False):
    view = None
    if map_name == "whole":
        files, _ = verify(directory, frozen)
        if not original_view and files["app.js"] == OLD_VIEW:
            receipt = parse_source_json(checked(directory / "receipt.json", WHOLE_RECEIPT))
            if receipt["files"] != files:
                raise ValueError("Wave presentation differs from the registered files")
            view = checked(UI / "app.js", LOCAL_COUNTS_VIEW)
        case_folder = "before"
        default_port = 18776
    else:
        directory, receipt_sha, case_folder, default_port = ARCHIVED_MAPS[map_name]
        files = parse_source_json(checked(directory / "receipt.json", receipt_sha))["files"]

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
                payload = verified_file(directory, files, name)
                if name == "app.js" and view is not None:
                    payload = view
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

    return ThreadingHTTPServer(("127.0.0.1", default_port if port is None else port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "grade", "verify", "serve"))
    parser.add_argument("--frozen", type=Path, default=DEFAULT / "frozen")
    parser.add_argument("--directory", type=Path, default=DEFAULT / "published")
    parser.add_argument("--port", type=int)
    parser.add_argument(
        "--map", choices=("whole", *ARCHIVED_MAPS), default="whole", help="map to serve"
    )
    parser.add_argument(
        "--freeze-sha256", help="receipt digest printed by freeze, required to grade"
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument(
        "--original-view",
        action="store_true",
        help="Show the archived whole-wave interface unchanged",
    )
    args = parser.parse_args()
    if args.original_view and (args.command != "serve" or args.map != "whole"):
        parser.error("--original-view applies only to serve --map whole")
    if args.workers < 1:
        parser.error("workers must be positive")
    if args.command == "serve":
        with make_server(
            args.directory, args.frozen, args.port, args.map, original_view=args.original_view
        ) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if args.command == "freeze":
        result = freeze(args.frozen, args.workers)
    elif args.command == "grade":
        if not args.freeze_sha256:
            parser.error("grade requires the receipt digest printed by freeze")
        result = grade(args.frozen, args.directory, args.freeze_sha256, args.workers)
    else:
        result = verify(args.directory, args.frozen)[1]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
