"""Review the arrival time of an attack on the same lane creep in the original replay."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.data.source_io import parse_source_json
from dota_items.workflow.attack_arrival_book import (
    DEFAULT,
    PARENT,
    PARENT_SHA,
    ROOT,
    checked,
    collect,
    freeze,
    publish,
    verified_file,
    verify,
)
from dota_items.workflow.carry_map_views import presentation

TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}


# These archived HTML maps fetch their own absolute routes, so keep their original ports.
ARCHIVED_MAPS = {
    "swing": (PARENT, PARENT_SHA, "before", 18778),
    "whole": (
        ROOT / "reports/whole-wave-20261211/published",
        "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b",
        "before",
        18776,
    ),
    "single": (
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


def make_server(directory, frozen, evidence, port, map_name="arrival", *, original_view=False):
    if map_name == "arrival":
        files, _ = verify(directory, frozen, evidence)
        case_folder = "before"
        default_port = 18780
    else:
        directory, receipt_sha, case_folder, default_port = ARCHIVED_MAPS[map_name]
        files = parse_source_json(checked(directory / "receipt.json", receipt_sha))["files"]

    display = presentation(map_name, directory, files, original=original_view)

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
                original = verified_file(directory, files, name)
                payload = display.get(name, original)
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
    parser.add_argument("command", choices=("freeze", "collect", "publish", "verify", "serve"))
    parser.add_argument("--frozen", type=Path, default=DEFAULT / "frozen")
    parser.add_argument("--evidence", type=Path, default=DEFAULT / "native-evidence")
    parser.add_argument("--directory", type=Path, default=DEFAULT / "published")
    parser.add_argument("--freeze-sha256")
    parser.add_argument("--evidence-sha256")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--opening-hero", default="npc_dota_hero_juggernaut")
    parser.add_argument("--opening-second", type=int, default=111)
    parser.add_argument("--opening-case")
    parser.add_argument("--opening-target")
    parser.add_argument("--map", choices=("arrival", *ARCHIVED_MAPS), default="arrival")
    parser.add_argument("--port", type=int)
    parser.add_argument(
        "--original-view",
        action="store_true",
        help="Serve the original published assets without presentation updates",
    )
    args = parser.parse_args()
    if args.original_view and (
        args.command != "serve" or args.map not in ("whole", "swing", "arrival", "single", "trade")
    ):
        parser.error("--original-view applies only to serving a map with display corrections")
    if args.command == "serve":
        with make_server(
            args.directory,
            args.frozen,
            args.evidence,
            args.port,
            args.map,
            original_view=args.original_view,
        ) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if args.command in ("collect", "publish") and not args.freeze_sha256:
        parser.error("supply the independently recorded freeze digest")
    if args.command == "freeze":
        result = freeze(
            args.frozen,
            args.opening_hero,
            args.opening_second,
            args.opening_case,
            args.opening_target,
        )
    elif args.command == "collect":
        result = collect(args.frozen, args.evidence, args.freeze_sha256, args.workers)
    elif args.command == "publish":
        if not args.evidence_sha256:
            parser.error("supply the collected native receipt digest")
        result = publish(
            args.frozen, args.evidence, args.directory, args.freeze_sha256, args.evidence_sha256
        )
    else:
        result = verify(args.directory, args.frozen, args.evidence)[1]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
