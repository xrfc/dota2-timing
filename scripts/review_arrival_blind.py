"""Run a six-case, local, single-participant review against a registered 6999 release."""

import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dota_items.workflow.arrival_blind import DATABASE, RELEASE_PATH, Session, load_release

PAGE = Path(__file__).with_name("arrival_blind.html")


def serve(session, port):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            host = self.headers.get("Host")
            return (
                self.headers.get_all("Host") == [host]
                and host
                in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
                and self.headers.get("Origin") in (None, f"http://{host}")
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
            )

        def reply(self, value, mime="application/json; charset=utf-8", code=200):
            data = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path == "/":
                return self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/state":
                return self.reply(session.state())
            if self.path == "/export" and session.state()["step"] == "done":
                return self.reply(session.export())
            return self.send_error(404)

        def do_POST(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path != "/entry":
                return self.send_error(404)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 65536:
                    return self.send_error(413)
                session.submit(json.loads(self.rfile.read(size)))
            except (ValueError, UnicodeError) as exc:
                return self.reply({"error": str(exc)}, code=400)
            return self.reply(session.state())

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "export"))
    parser.add_argument("--release", type=Path, default=RELEASE_PATH)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--port", type=int, default=18783)
    args = parser.parse_args()
    try:
        if args.command == "export" and not args.database.is_file():
            parser.exit(2, f"尚无作答记录：{args.database}\n")
        digest, rows = load_release(args.release)
        session = Session(args.database, digest, rows)
        if args.command == "export":
            print(json.dumps(session.export(), ensure_ascii=False, indent=2))
        else:
            with serve(session, args.port) as server:
                print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                server.serve_forever()
    except FileNotFoundError as exc:
        parser.exit(2, f"缺少原研究档案或文件：{exc.filename}。请指定已发布的 6999 档案。\n")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(2, f"无法打开盲看：{exc}\n")


if __name__ == "__main__":
    main()
