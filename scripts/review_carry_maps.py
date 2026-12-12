"""Review registered waves, hits, arrival evidence and optional eight-second decisions."""

import argparse
import json
import re
import secrets
import subprocess
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import attack_arrival_book as arrival
from dota_items.workflow import last_hit_book as window
from dota_items.workflow import whole_wave_book as wave
from dota_items.workflow.carry_map_views import VIEWS, presentation

AUDIT_SHA = "d7ced9da0afed6b30244b956c85994aff55941cfb75ad1509840c3381afd68ad"
ARRIVAL_SHA = "fe3ad4761047bb3417ba9a5c534f68024bb7c2565463e9bef1704069aedd41f6"
RELEASES = {
    "wave": (wave, window.PARENT_SHA),
    "window": (window, arrival.PARENT_SHA),
    "arrival": (arrival, ARRIVAL_SHA),
}
NAV = wave.UI.parent / "carry_map_ui" / "navigation.js"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png"}


WINDOWS_PROBE = r"""
$ErrorActionPreference='Stop'
$url='http://127.0.0.1:{PORT}/single/'
for ($i=0; $i -lt 6; $i++) {
    $request=[Net.WebRequest]::Create($url)
    $request.Method='HEAD'
    $request.Proxy=$null
    $request.AllowAutoRedirect=$false
    $request.Timeout=2000
    try {
        $response=$request.GetResponse()
    } catch [Net.WebException] {
        if ($_.Exception.Status -notin @([Net.WebExceptionStatus]::ConnectFailure,
                                        [Net.WebExceptionStatus]::Timeout)) { exit 1 }
        Start-Sleep -Milliseconds 300
        continue
    }
    try {
        if ([int]$response.StatusCode -ne 200 -or
            $response.Headers['X-Review-Instance'] -cne '{INSTANCE}') { exit 1 }
    } finally {
        $response.Close()
    }
    Start-Process -FilePath $url
    exit 0
}
exit 1
"""


def case_index(catalog, *, single=False):
    rows = {}
    for row in catalog["cases"]:
        key = row["id"]
        side = row["side" if single else "team"]
        if key != f"{row['match']}-{side}-{row['t']}" or key in rows:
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


def audit_cases(books, catalogs, *, counters=False):
    """Read the four immutable publications after reveal, outside the HTTP server."""
    return _audit(books, catalogs, counters=counters)[0]


def _audit(books, catalogs, *, counters, local=False):
    from dota_items.data import carry_case_links
    from dota_items.workflow import lane_forecast_inputs as archive

    matches = set(archive.historical_matches())
    if len(matches) != 140 or archive.WAVE.published_sha256 != window.PARENT_SHA:
        raise ValueError("Unexpected opening cohort or parent wave publication")

    def pairs(layer):
        root, files = books[layer]
        for key, row in case_index(catalogs[layer]).items():
            if row["match"] not in matches:
                raise ValueError("Unexpected game outside opening development")
            before = arrival.document(root, files, f"before/{key}.json")
            after = arrival.document(root, files, f"after/{key}.json")
            if before["id"] != key or before["actor"] != row["actor"]:
                raise ValueError("Published case differs from the map index")
            yield before, after

    args = (archive.knife(followup=True), pairs("wave"), pairs("window"), pairs("arrival"))
    if local:
        report, edges = carry_case_links.local_review(*args)
    else:
        report, edges = carry_case_links.summarize(*args, counters=counters), None
    expected = {
        "knives": archive.KNIFE.cases,
        "waves": archive.WAVE.cases,
        "windows": arrival.POPULATION[0],
        "arrivals": arrival.POPULATION[1],
        "arrival_targets": arrival.POPULATION[3],
    }
    if report["counts"] != expected:
        raise ValueError("Unexpected opening or attack population")
    return {
        **report,
        "development_only": True,
        "registered_matches": len(matches),
        "real_fits": 0,
        "published_sha256": {
            "knife": archive.KNIFE.published_sha256,
            **{k: sha for k, (_, sha) in RELEASES.items()},
        },
    }, edges


def load_review(reports, books, catalogs):
    """Opt-in local review only. Never attach the private mapping to a public report."""
    from dota_items.workflow import carry_chronology
    from dota_items.workflow import lane_forecast_inputs as archive

    pin = archive.KNIFE
    if "single" not in VIEWS or VIEWS["single"].receipt != pin.published_sha256:
        raise ValueError("Unregistered eight-second presentation")
    root = reports / Path(pin.directory).name / "published"
    receipt, _ = arrival.receipt(root, pin.published_schema, pin.published_sha256)
    files = receipt["files"]
    catalog = arrival.document(root, files, "catalog.json")
    if len(case_index(catalog, single=True)) != pin.cases:
        raise ValueError("Incomplete eight-second catalog")
    report, edges = _audit(books, catalogs, counters=True, local=True)
    expected = wave.ROOT / "docs/acceptance/carry-case-links-002.json"
    content = read_source_bytes(expected)
    if (
        report["contradictions"]
        or sha256(content).hexdigest() != AUDIT_SHA
        or report != parse_source_json(content)
    ):
        raise ValueError("Different opening audit")

    def lookup(layer, case, **options):
        # This is an explicit post-reveal UI route, not authorization.
        source = "knife" if layer == "single" else layer
        return carry_chronology.links_for(edges, source, case, revealed=True, **options)

    return (root, files), catalog, lookup


def _chronology(layer, path, cases, book, lookup):
    """Each request identifies one existing source. Never return an index of all edges."""
    kind, case, *sample = path.split("/")
    access = kind == "chronology-context"
    if case not in cases[layer] or access and layer != "single":
        return None
    payload = {"layer": layer, "id": case}
    t = uid = None
    if layer in ("window", "arrival"):
        if len(sample) != 2 or not re.fullmatch(r"0|[1-9][0-9]{0,2}", sample[0]):
            return None
        t, uid = int(sample[0]), sample[1]
        if t >= 600 or not re.fullmatch(r"[0-9]+-[0-9]+", uid):
            return None
        before = arrival.document(*book, f"before/{case}.json")
        if before["id"] != case or not any(
            s["t"] == t and any(c["id"] == uid for c in s["targets"]) for s in before["seconds"]
        ):
            return None
        payload.update(second=t, target=uid)
    elif sample:
        return None
    rows = lookup(layer, case, access=access, second=t, target=uid)
    if type(rows) is not list:
        raise ValueError("Unexpected chronology response")
    destination = "wave" if layer == "single" else "single"
    for row in rows:
        # No verdicts, private records or arrival flags in a wave/decision response.
        allowed = {"case", "second", "relation"}
        valid = {"same_anchor"}
        if layer == "wave" or access:
            valid.add("in_access_window")
        if (layer == "wave" or access) and row["relation"] == "in_access_window":
            allowed.add("window_target")
            if access and "window_target" in row:
                allowed.add("window_second")
                if (
                    type(row.get("window_second")) is not int
                    or row["window_second"] != cases[layer][case]["t"]
                ):
                    raise ValueError("Different decision and window seconds")
        if sample:
            valid = {"same_target"}
            allowed.add("tick_verified")
        target = cases[destination].get(row["case"])
        if (
            set(row) - allowed
            or row["relation"] not in valid
            or not target
            or type(row["second"]) is not int
            or target["t"] != row["second"]
            or row["relation"] == "same_anchor"
            and row["case"] != case
            or "window_target" in row
            and not re.fullmatch(r"[0-9]+-[0-9]+", row["window_target"])
            or sample
            and (row["second"] != t or type(row["tick_verified"]) is not bool)
            or layer == "arrival"
            and not row["tick_verified"]
        ):
            raise ValueError("Unexpected chronology projection")
    return json.dumps({**payload, "rows": rows}, allow_nan=False).encode()


def _entry(body, enabled):
    existing = "对线一刀复盘 ↗".encode()
    if enabled:
        body = body.replace(b'href="http://127.0.0.1:18774/"', b'href="../single/"')
        body = body.replace(existing, "打开八秒判断目录 ↗".encode())
        body = body.replace("回看原地图 ↗".encode(), "回看原站位（需另启 18772）↗".encode())
        body = body.replace(b"<html ", b'<html data-chronology="1" ', 1)
        body = body.replace(b"</head>", b'<script src="chronology.js"></script></head>', 1)
    else:
        body = body.replace(existing, "对线一刀复盘（需另启 18774）↗".encode())
    return (
        body.replace(b'"/style.css"', b'"style.css"')
        .replace(b'"/app.js"', b'"app.js"')
        .replace(
            b"</head>",
            b'<link rel="stylesheet" href="navigation.css">'
            b'<script src="navigation.js"></script></head>',
        )
    )


def _views(books, catalogs, review):
    """Load the same registered displays for the server and the optional offline check."""
    cases = {key: case_index(value) for key, value in catalogs.items()}
    if review is not None:
        single, catalog, _ = review
        cases["single"] = case_index(catalog, single=True)
        books = {**books, "single": single}
    names = {"single": "single", "wave": "whole", "window": "swing", "arrival": "arrival"}
    displays = {layer: presentation(names[layer], *book) for layer, book in books.items()}
    if any("app.js" not in assets for assets in displays.values()):
        raise ValueError("Unverified map presentation")
    navigation = {
        "navigation.js": NAV.read_bytes(),
        "navigation.css": NAV.with_suffix(".css").read_bytes(),
    }
    if review is not None:
        navigation["chronology.js"] = NAV.with_name("chronology.js").read_bytes()
    if not all(asset.strip() for asset in navigation.values()):
        raise ValueError("Empty navigation resource")
    return books, cases, displays, navigation


def make_server(books, catalogs, links, port, *, review=None):
    opening = catalogs["arrival"]["opening"]["id"]
    books, cases, displays, navigation = _views(books, catalogs, review)
    lookup = review[2] if review is not None else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            if review is None:
                super().log_message(*args)

        def do_GET(self):
            self.serve()

        def do_HEAD(self):
            self.serve(head=True)

        def serve(self, head=False):
            host = self.headers.get("Host")
            referer = self.headers.get("Referer")
            origin = f"http://{host}"
            if (
                self.headers.get_all("Host") != [host]
                or host
                not in {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
                or any(
                    len(self.headers.get_all(k, [])) > 1
                    for k in ("Origin", "Sec-Fetch-Site", "Referer")
                )
                or self.headers.get("Origin") not in (None, origin)
                or referer is not None
                and not referer.startswith(origin + "/")
                or self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
                or any(
                    k.lower().startswith("x-forwarded-") or k.lower() == "forwarded"
                    for k in self.headers
                )
            ):
                return self.send_error(403)
            try:
                route = urlsplit(self.path)
            except ValueError:
                return self.send_error(404)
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
                params = parse_qs(route.query, keep_blank_values=True)
                if (
                    path
                    or len(params.get("case", [])) != 1
                    or params["case"][0] not in cases[layer]
                    or layer == "single"
                    and route.query != "case=" + params["case"][0]
                ):
                    return self.send_error(404)
            try:
                if not path or path == "app.js":
                    path = path or "index.html"
                    original = arrival.verified_file(root, files, path)
                    body = displays[layer].get(path, original)
                    if path == "index.html":
                        body = _entry(body, review is not None)
                elif layer == "single" and path == "example" and review is not None:
                    from dota_items.workflow.carry_chronology import example

                    body = json.dumps({"case": example(cases, links, lookup)}).encode()
                elif path in navigation:
                    body = navigation[path]
                elif path.startswith(("chronology/", "chronology-context/")):
                    if review is None:
                        return self.send_error(404)
                    body = _chronology(layer, path, cases, (root, files), lookup)
                    if body is None:
                        return self.send_error(404)
                elif path.startswith("links/") and layer != "single":
                    case = path.removeprefix("links/")
                    if case not in cases[layer]:
                        return self.send_error(404)
                    body = json.dumps(links.get(case)).encode()
                elif path in files and path != "index.html":
                    body = arrival.verified_file(root, files, path)
                else:
                    return self.send_error(404)
            except (KeyError, TypeError, OSError, ValueError):
                return self.send_error(409)
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(Path(path).suffix, "application/json"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            marker = getattr(self.server, "review_instance", None)
            if head and marker and self.path == "/single/":
                self.send_header("X-Review-Instance", marker)
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; "
                "frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            )
            self.end_headers()
            if not head:
                self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def _open_windows(server):
    """Open this instance through Windows loopback, then keep it in the foreground."""
    # The marker distinguishes another local service on a colliding Windows port.
    # It is public and is not an access credential.
    marker = secrets.token_hex(16)
    server.review_instance = marker
    command = WINDOWS_PROBE.replace("{PORT}", str(server.server_port)).replace("{INSTANCE}", marker)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        try:
            subprocess.run(
                [
                    "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    command,
                ],
                timeout=20,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("Windows 未确认本次四图服务或无法打开浏览器。") from error
        print("复盘已就绪。保留此窗口，结束时按 Ctrl+C。", flush=True)
        while worker.is_alive():
            worker.join(1)
        raise ValueError("四图服务意外停止。")
    finally:
        if worker.is_alive():
            server.shutdown()
            worker.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "serve", "audit", "audit-counters"))
    parser.add_argument("--reports", type=Path, default=wave.ROOT / "reports")
    parser.add_argument("--port", type=int, default=18782)
    parser.add_argument(
        "--with-single", action="store_true", help="serve or verify the four linked maps"
    )
    parser.add_argument(
        "--open-windows",
        action="store_true",
        help="open the linked eight-second map in the Windows browser from WSL",
    )
    args = parser.parse_args()
    if args.open_windows and (args.command != "serve" or not args.with_single):
        parser.error("--open-windows requires serve --with-single")
    if args.with_single and args.command not in ("serve", "verify"):
        parser.error("--with-single requires serve or verify")
    check_four = args.command == "verify" and args.with_single
    stage = "三图目录与原登记回执"
    try:
        books, catalogs, links = load_reports(args.reports)
        if args.command in ("audit", "audit-counters"):
            report = audit_cases(books, catalogs, counters=args.command == "audit-counters")
            print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
            if report["contradictions"]:
                parser.exit(1, "已核验的同一局面中存在状态冲突。\n")
            return
        stage = "八秒目录、冻结资料及四册关联"
        review = load_review(args.reports, books, catalogs) if args.with_single else None
        if args.command == "verify":
            if check_four:
                from dota_items.workflow.carry_chronology import example

                stage = "四张图的展示脚本与导航资源"
                books, cases, _, _ = _views(books, catalogs, review)
                stage = "示例的同兵同秒与时序返回关系"
                example(cases, links, review[2])
                catalogs = {**catalogs, "single": review[1]}
            stage = "原发布清单所列的文件"
            for root, files in books.values():
                for name in files:
                    arrival.verified_file(root, files, name)
            print(json.dumps({k: len(v["cases"]) for k, v in catalogs.items()}))
            return
        with make_server(books, catalogs, links, args.port, review=review) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            if review is not None:
                print(f"http://127.0.0.1:{server.server_port}/single/", flush=True)
            if args.open_windows:
                _open_windows(server)
            else:
                server.serve_forever()
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        if check_four:
            parser.exit(1, f"四图核验未通过，请检查{stage}。\n")
        if not isinstance(error, (OSError, ValueError)):
            raise
        parser.exit(1, f"复盘地图无法启动或核验：{error}\n")
    except KeyboardInterrupt:
        if args.command != "serve":
            parser.exit(130, "复盘核验已中断。\n")


if __name__ == "__main__":
    main()
