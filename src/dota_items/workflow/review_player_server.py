"""Single-case facade for the original loopback development report server."""

import json
import re
import subprocess
import sys
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.workflow.review_player_session import TRANSITIONS

UI = Path(__file__).with_name("review_player_ui")
ROOT = Path(__file__).resolve().parents[3]


@contextmanager
def original_server(report_root):
    """Start the original serve command on an OS-assigned private loopback port."""
    with subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "scripts/review_study.py"),
            "serve",
            "--root",
            str(report_root),
            "--port",
            "0",
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            address = urlsplit(process.stdout.readline().strip())
            if address.hostname != "127.0.0.1" or not address.port:
                raise ValueError("原开发报告未正常启动")
            yield address.port
        finally:
            process.terminate()


def original_file(port, path):
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        client.request("GET", "/" + path)
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("原开发报告文件核验失败")
        return response.read()
    finally:
        client.close()


def fields(row, names):
    return {key: row[key] for key in names}


def player_view(clip, hero_labels):
    """Send only displayed predecision fields, excluding coaching/example answers."""
    key = clip["decision_key"]
    facts = ("observed_at", "text")
    return {
        "clip_id": clip["clip_id"],
        "decision_key": fields(key, ("t", "hero")),
        "hero_label": hero_labels.get(key["hero"], key["hero"]),
        "reasons": [fields(r, facts) for r in clip["reasons"] if r["observed_at"] is not None],
        "conditions": [
            {
                **fields(c, ("action", "label", "status")),
                "evidence": [fields(e, facts) for e in c["evidence"]],
            }
            for c in clip["conditions"]
        ],
        "model_readings": [
            fields(r, ("kind", "label", "value", "unit", "meaning", "missing_reason", "task"))
            for r in clip["model_readings"]
        ],
    }


def make_player_server(port, session, upstream, *, edition=None):
    source = json.loads(original_file(upstream, "review.json"))
    original_js = original_file(upstream, "app.js").decode()
    names = re.search(r"const heroNames = Object\.freeze\((\{.*?\})\);", original_js, re.S)
    if not names:
        raise ValueError("原开发页面的英雄显示表无法核对")
    # The frozen display map is a JS object literal with a trailing comma.
    labels = json.loads(re.sub(r",\s*}", "}", names[1]))
    selected = set(session.case_ids)
    clips = {
        c["clip_id"]: player_view(c, labels) for c in source["clips"] if c["clip_id"] in selected
    }
    if set(clips) != selected:
        raise ValueError("冻结案例未在开发报告中找到")
    assets = {
        "/": ("text/html", (UI / "index.html").read_bytes()),
        "/player.js": ("text/javascript", (UI / "player.js").read_bytes()),
        "/player.css": ("text/css", (UI / "player.css").read_bytes()),
        "/style.css": ("text/css", original_file(upstream, "style.css")),
    }

    if edition is not None:
        if set(edition.frames) != selected:
            raise ValueError("地图版与已冻结案例集合不符")
        assets.update(edition.assets)
        for ident, clip in clips.items():
            frame = edition.frames[ident]
            if frame["t"] != clip["decision_key"]["t"]:
                raise ValueError("地图帧与决策秒不一致")
            points = [
                dict(p, hero_label=labels.get(p["hero"], p["hero"])) if "hero" in p else p
                for p in frame["points"]
            ]
            clip["decision_map"] = dict(frame, points=points)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, status, body=b"", mime="application/json"):
            self.send_response(status)
            self.send_header(
                "Content-Type", mime if mime == "image/png" else mime + "; charset=utf-8"
            )
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def json(self, value):
            self.send(200, json.dumps(value, ensure_ascii=False).encode())

        def permitted(self):
            hosts = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
            host = self.headers.get("Host")
            return (
                host in hosts
                and self.headers.get_all("Host") == [host]
                and self.headers.get("Origin") in (None, "http://" + host)
                and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
                and not any(
                    key.lower().startswith("x-forwarded-") or key.lower() == "forwarded"
                    for key in self.headers
                )
            )

        def do_GET(self):
            if not self.permitted():
                return self.send(403)
            if self.path in assets:
                mime, payload = assets[self.path]
                return self.send(200, payload, mime)
            state = session.current()
            if self.path == "/session":
                return self.json(state)
            if state["stage"] != "complete":
                ident = session.case_ids[state["number"] - 1]
                if self.path == "/review.json":
                    return self.json({"number": state["number"], "clips": [clips[ident]]})
                for kind, stages in (("action", ("action", "outcome")), ("outcome", ("outcome",))):
                    if self.path != f"/after-{kind}/{ident}.json":
                        continue
                    if state["stage"] not in stages:
                        return self.send(409)
                    try:
                        return self.send(200, original_file(upstream, self.path[1:]))
                    except (ValueError, OSError):
                        return self.send(409)
            self.send(404)

        def do_POST(self):
            if not self.permitted():
                return self.send(403)
            op = self.path.removeprefix("/")
            if op not in TRANSITIONS:
                return self.send(404)
            if self.headers.get_content_type() != "application/json":
                return self.send(415)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 256000:
                    return self.send(413)
                return self.json(session.transition(op, json.loads(self.rfile.read(size))))
            except (ValueError, UnicodeError):
                return self.send(409)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
