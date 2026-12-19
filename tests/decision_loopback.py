"""Only the public CLI, tickets and HTTP client. Do not import archive test fixtures."""

import importlib.util
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from dota_items.storage import json_bytes

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("casebook_cli", ROOT / "scripts/review_casebook.py")
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)


def request(book, n=1, rev=1, tab="a" * 32):
    item = book.catalog()["items"][n - 1]
    return dict(number=n, tab=tab, revision=rev, selection_id=item["selection_id"])


def ticket(body, token, req):
    return dict(**req, case_id=body["case_id"], ticket=token)


@contextmanager
def running_service(server):
    """Exercise either synthetic entry through an ephemeral loopback listener."""
    with server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()

        def fetch(path, body=None, *, method=None, headers=None):
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=4)
            try:
                h = {
                    "Origin": f"http://127.0.0.1:{server.server_port}",
                    "Content-Type": "application/json",
                }
                h.update(headers or {})
                if isinstance(body, dict):
                    body = json_bytes(body)
                client.request(
                    method or ("POST" if body is not None else "GET"),
                    path,
                    body=body,
                    headers={k: v for k, v in h.items() if v is not None},
                )
                resp = client.getresponse()
                return resp.status, resp.headers, resp.read()
            finally:
                client.close()

        try:
            yield fetch
        finally:
            server.shutdown()
            worker.join()
