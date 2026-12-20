"""Open the frozen carry review or a separate, synthetic decision walkthrough."""

import argparse
import json
import re
import sys
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from dota_items.data.decision_options import guide
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import json_bytes
from dota_items.workflow.decision_case import OutOfSequence
from dota_items.workflow.decision_center import UI, PracticeBook, practice_audit
from dota_items.workflow.decision_demo import synthetic_book
from dota_items.workflow.review_windows import open_windows

DEFAULT = Path(__file__).resolve().parents[1] / "reports/review-casebook-20261210/book-v2"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
}


def _archive():
    # Practice can run directly from the public checkout with the standard library.
    from dota_items.workflow import review_casebook

    return review_casebook


def make_server(directory, port, *, viewer=False):
    files = _archive().read_viewer(directory) if viewer else _archive().read_book(directory)[0]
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
            "decision-trips.js",
            "decision-schema.js",
            "decision-panels.js",
            "decision.js",
            "decision.css",
        )
    }
    files["/catalog.json"] = json_bytes(book.catalog())
    return _serve(port, files, "/decision.html", book=book)


def _maps_module():
    if __package__:
        from . import review_carry_maps
    else:
        import review_carry_maps
    return review_carry_maps


def make_center_server(port, *, with_local=False, book=None, journey=None):
    """Serve a fixed practice catalog. Optionally mount existing verified publications."""
    from dota_items.contracts.decision_match import TRANSFER_DIRE, TRANSFER_MATCHES
    from dota_items.workflow import decision_stream
    from dota_items.workflow.decision_match import MatchBook
    from dota_items.workflow.decision_transfer import TransferBook

    book = book if book is not None else PracticeBook()
    continuous = PracticeBook(decision_stream)
    journey = MatchBook() if journey is None else journey
    transfer = TransferBook()
    names = (
        "match.html",
        "match.css",
        "match.js",
        "match-view.js",
        "match-outcomes.js",
        "match-review.js",
        "match-checks.js",
        "match-map.js",
        "match-guide.js",
        "match-coach.js",
        "match-coach-view.js",
        "match-wave.js",
        "match-wave-scene.js",
        "match-wave-view.js",
        "match-wave.css",
        "match-attack.js",
        "match-attack-view.js",
        "match-attack.css",
        "center.html",
        "center.js",
        "center-schema.js",
        "center-trips.js",
        "center-timeline.js",
        "center-timeline.css",
        "center-panels.js",
        "center.css",
        "decision-schema.js",
        "decision-income.js",
        "decision-trips.js",
        "decision-panels.js",
        "decision.css",
    )
    files = {"/" + name: read_source_bytes(UI / name) for name in names}
    # Node reads the same static JSON. Serve only re-serialized data on a
    # fixed script path so the browser can load it before the validators.
    contract = json.loads(read_source_bytes(UI / "match-contract-v1.json"))
    variants = {
        "match": contract,
        "transfer": dict(contract, matches=TRANSFER_MATCHES, dire=sorted(TRANSFER_DIRE)),
    }
    for key, spec in variants.items():
        files[f"/{key}-contract.js"] = (
            b'"use strict";\nconst MatchContract=Object.freeze(' + json_bytes(spec) + b");\n"
        )
    # Both routes use the same page. Only the selected registration is loaded.
    files["/transfer.html"] = files["/match.html"].replace(
        b'"/match-contract.js"', b'"/transfer-contract.js"'
    )
    files["/catalog.json"] = json_bytes(book.catalog())
    library = {"maps": "disabled", "viewer": "disabled"}
    maps_handler = None
    if with_local:
        # Each entry keeps its original manifest checks, including per-file
        # checks on map navigation. No path is taken from a browser request.
        reports = DEFAULT.parents[1]
        unavailable = (
            ImportError,
            OSError,
            ValueError,
            LookupError,
            TypeError,
            AttributeError,
            ArithmeticError,
        )
        try:
            maps = _maps_module()
            books, catalogs, links = maps.load_reports(reports)
            review = maps.load_review(reports, books, catalogs)
            maps_handler = maps.map_handler(books, catalogs, links, review=review)
        except unavailable:
            library["maps"] = "unavailable"
        else:
            library["maps"] = "ready"
        try:
            legacy = _archive().read_viewer(DEFAULT)
            attach = {
                k: v
                for k, v in legacy.items()
                if k not in ("/catalog.json", "/index.html", "/casebook.js")
            }
            if files.keys() & attach.keys() or "/viewer.html" not in attach:
                raise ValueError("Conflicting review entries")
        except unavailable:
            library["viewer"] = "unavailable"
        else:
            files.update(attach)
            library["viewer"] = "ready"
    files["/library.json"] = json_bytes(dict(archives=library, guide=guide(), topics=book.topics()))
    files["/match/catalog.json"] = json_bytes(journey.catalog())
    files["/match/guide.json"] = json_bytes(guide())
    files["/transfer/catalog.json"] = json_bytes(transfer.catalog())
    files["/transfer/guide.json"] = files["/match/guide.json"]
    files["/continuous/catalog.json"] = json_bytes(continuous.catalog())
    files["/continuous/library.json"] = json_bytes(
        dict(archives=library, guide=guide(), topics=continuous.topics())
    )
    return _serve(
        port,
        files,
        "/center.html",
        book=book,
        retrospective=book.retrospective,
        continuous=continuous,
        journey=journey,
        transfer=transfer,
        maps_handler=maps_handler,
    )


def _fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated field")
    return fields


def _serve(
    port,
    files,
    entry,
    *,
    book=None,
    retrospective=None,
    maps_handler=None,
    continuous=None,
    journey=None,
    transfer=None,
):
    indexes = {"/": entry}
    books = {}
    for prefix, source, page in (
        ("/continuous", continuous, entry),
        ("/match", journey, "/match.html"),
        ("/transfer", transfer, "/transfer.html"),
    ):
        if source is not None:
            books[prefix] = source
            indexes[prefix + "/"] = page

    class Handler(maps_handler or BaseHTTPRequestHandler):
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
            try:
                route = urlsplit(self.path)
            except ValueError:
                return False
            navigation = (
                route.path in indexes
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
                and self.headers.get("Sec-Fetch-Dest") == "document"
            )
            return not (
                host not in hosts
                or self.headers.get_all("Host") != [host]
                or self.headers.get("Origin") not in (None, "http://" + host)
                or any(
                    len(self.headers.get_all(key, [])) > 1
                    for key in ("Origin", "Sec-Fetch-Site", "Sec-Fetch-Dest", "Sec-Fetch-Mode")
                )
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
            if maps_handler and route.path.startswith(
                ("/single/", "/wave/", "/window/", "/arrival/")
            ):
                return self.serve(head=head)
            viewer = (
                retrospective is not None
                and "/viewer.html" in files
                and route.path == "/"
                and re.fullmatch(r"clip=[a-f0-9]{64}", route.query)
            )
            query = r"case=[a-f0-9]{64}" if book is not None else r"clip=[a-f0-9]{64}"
            if (
                route.netloc
                or route.scheme
                or route.fragment
                or (book is not None and "?" in self.path and not route.query)
                or (
                    route.query
                    and not viewer
                    and not (route.path in indexes and re.fullmatch(query, route.query))
                )
            ):
                return self.send_error(404)
            path = indexes.get(route.path, route.path)
            if viewer:
                path = "/viewer.html"
            if path not in files:
                return self.send_error(404)
            self.send_bytes(files[path], MIME[Path(path).suffix], head=head)

        def send_bytes(self, data, mime, *, head=False, ticket=None):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            marker = getattr(self.server, "review_instance", None)
            if head and marker and self.path == "/" and retrospective is not None:
                self.send_header("X-Review-Instance", marker)
            if ticket is not None:
                self.send_header("X-Review-Ticket", ticket)
            if retrospective is not None and mime == MIME[".json"]:
                self.send_header("X-Review-SHA256", sha256(data).hexdigest())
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

        def post_length(self):
            lengths = self.headers.get_all("Content-Length", [])
            if (
                "Transfer-Encoding" in self.headers
                or len(lengths) != 1
                or not re.fullmatch("[1-9][0-9]{0,3}", lengths[0])
                or int(lengths[0]) > 1024
            ):
                return None
            return int(lengths[0])

        def reject_post(self, code, remaining):
            # Closing with unread POST bytes can reset the connection on Windows.
            # Reply first. Discard only a bounded, unambiguous body without
            # decoding it or letting a slow sender reset the deadline.
            self.send_error(code)
            deadline = monotonic() + 0.25
            try:
                while remaining:
                    wait = deadline - monotonic()
                    if wait <= 0:
                        break
                    self.connection.settimeout(wait)
                    chunk = self.rfile.read1(remaining)
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except (ConnectionError, TimeoutError):
                pass

        def do_POST(self):
            if book is None:
                return self.send_error(501)
            size = self.post_length()
            if not self.local() or self.headers.get("Origin") is None:
                return self.reject_post(403, size)
            prefix = next((p for p in books if self.path.startswith(p + "/")), "")
            active = books.get(prefix, book)
            path = self.path.removeprefix(prefix)
            review = path == "/highlights" and retrospective is not None
            shots = path == "/attacks" and prefix in ("/match", "/transfer")
            if not (review or shots) and path not in ("/observation", "/action", "/outcome"):
                return self.reject_post(404, size)
            if self.headers.get_all("Content-Type") != ["application/json"] or size is None:
                return self.reject_post(400, size)
            try:
                self.connection.settimeout(5)
                payload = self.rfile.read(size)
                if len(payload) != size:
                    return self.send_error(400)
                request = json.loads(payload.decode("utf-8"), object_pairs_hook=_fields)
            except (ValueError, OSError, RecursionError):
                return self.send_error(400)
            try:
                if shots:
                    body, ticket = active.attacks(request), None
                elif review:
                    body, ticket = active.retrospective(request), None
                else:
                    body, ticket = active.reveal(path[1:], request)
                data = json_bytes(body)
            except OutOfSequence:
                return self.send_error(409)
            except (ValueError, LookupError, TypeError, AttributeError, ArithmeticError, OSError):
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
        "command",
        choices=[
            "prepare",
            "verify",
            "audit-coverage",
            "serve",
            "view",
            "synthetic",
            "center",
            "center-audit",
            "match-audit",
            "coaching-audit",
            "transfer-audit",
            "wave-audit",
            "attack-audit",
            "evidence-audit",
            "continuous-audit",
            "continuous-trace",
            "feasibility-empty",
            "feasibility-synthetic",
        ],
    )
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--port", type=int, default=18770)
    parser.add_argument(
        "--with-local", action="store_true", help="在复盘中心挂接原验签四图和原开发复盘册"
    )
    parser.add_argument("--open-windows", action="store_true", help="从 WSL 打开本次复盘中心")
    parser.add_argument(
        "--details", action="store_true", help="展开合成筛选明细或输出第 2 版覆盖报告"
    )
    parser.add_argument("--html", action="store_true", help="输出跨场、整波或出刀复盘，含答案")
    args = parser.parse_args()
    exports = ("transfer-audit", "wave-audit", "attack-audit")
    if args.html and (args.command not in exports or args.details):
        parser.error("--html 只适用于跨场、整波和出刀复盘，与 --details 分开使用。")
    if args.details and args.command not in (
        "match-audit",
        "coaching-audit",
        *exports,
        "continuous-trace",
        "feasibility-empty",
        "feasibility-synthetic",
    ):
        parser.error("--details 仅适用于对局进程、预判对照、连续筛选追溯和覆盖演练。")
    if args.command != "center" and (args.with_local or args.open_windows):
        parser.error("启动和挂接选项只适用于 center。")
    if (
        args.command
        in (
            "synthetic",
            "center",
            "center-audit",
            "match-audit",
            "coaching-audit",
            *exports,
            "evidence-audit",
            "continuous-audit",
            "continuous-trace",
            "feasibility-empty",
            "feasibility-synthetic",
        )
        and args.directory is not None
    ):
        parser.error("合成示例不接受复盘目录。")
    if args.command in ("feasibility-empty", "feasibility-synthetic"):
        from dota_items.workflow.decision_pilot import rehearsal

        sys.stdout.buffer.write(
            rehearsal(empty=args.command == "feasibility-empty", details=args.details)
        )
        return
    if args.command == "attack-audit":
        from dota_items.workflow.decision_attack_audit import attack_audit

        if args.html:
            from dota_items.workflow.decision_attack_report import render

            sys.stdout.buffer.write(render(attack_audit(details=True)))
            return
        sys.stdout.buffer.write(json_bytes(attack_audit(details=args.details)))
        return
    if args.command == "wave-audit":
        from dota_items.workflow.decision_wave_audit import wave_audit

        if args.html:
            from dota_items.workflow.decision_wave_report import render

            sys.stdout.buffer.write(render(wave_audit(details=True)))
            return
        sys.stdout.buffer.write(json_bytes(wave_audit(details=args.details)))
        return
    if args.command == "transfer-audit":
        from dota_items.workflow.decision_transfer_audit import transfer_audit

        if args.html:
            from dota_items.workflow.decision_transfer_report import render

            sys.stdout.buffer.write(render(transfer_audit(details=True)))
            return
        sys.stdout.buffer.write(json_bytes(transfer_audit(details=args.details)))
        return
    if args.command == "coaching-audit":
        from dota_items.workflow.decision_match_coaching import coaching_audit

        sys.stdout.buffer.write(json_bytes(coaching_audit(details=args.details)))
        return
    if args.command == "match-audit":
        from dota_items.workflow.decision_match_audit import match_audit

        sys.stdout.buffer.write(json_bytes(match_audit(details=args.details)))
        return
    if args.command == "evidence-audit":
        from dota_items.workflow.decision_evidence import evidence_audit

        sys.stdout.buffer.write(json_bytes(evidence_audit()))
        return
    if args.command == "center-audit":
        sys.stdout.buffer.write(json_bytes(practice_audit()))
        return
    if args.command == "continuous-trace":
        from dota_items.workflow.decision_audit import continuous_trace

        sys.stdout.buffer.write(json_bytes(continuous_trace(details=args.details)))
        return
    if args.command == "continuous-audit":
        from dota_items.workflow.decision_audit import continuous_audit

        sys.stdout.buffer.write(json_bytes(continuous_audit()))
        return
    if args.directory is None:
        args.directory = DEFAULT
    if args.command == "audit-coverage":
        try:
            report = _archive().audit_coverage(args.directory)
        except (OSError, ValueError, LookupError, TypeError, AttributeError, ArithmeticError):
            parser.error("请核对原 140 场开发复盘册 book-v2、回执和全部发布文件。")
        sys.stdout.buffer.write(json_bytes(report))
    elif args.command in ("serve", "view", "synthetic", "center"):
        server = (
            make_center_server(args.port, with_local=args.with_local)
            if args.command == "center"
            else make_synthetic_server(args.port)
            if args.command == "synthetic"
            else make_server(args.directory, args.port, viewer=args.command == "view")
        )
        with server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                if args.open_windows:
                    open_windows(server, entry="/")
                else:
                    server.serve_forever()
            except KeyboardInterrupt:
                pass
            except ValueError as error:
                parser.error(str(error))
    else:
        summary = (
            _archive().prepare_book(args.directory)
            if args.command == "prepare"
            else _archive().read_book(args.directory)[1]
        )
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
