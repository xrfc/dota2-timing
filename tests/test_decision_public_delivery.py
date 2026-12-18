"""A standard-library walk of all four public practice modes.

May run under Python -B -S from a copy containing only public source files.
Use live loopback requests, one tab per mode and a new revision per start.
"""

import json
import os
import re
import runpy
import subprocess
import sys
from collections import defaultdict
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

BASE = Path(__file__).resolve().parents[1]
SCHEDULES = {"": (13, 2), "/continuous": (900, 3), "/match": (160, 10), "/transfer": (384, 24)}


def test_synthetic_reports_need_neither_file_locks_nor_an_archive():
    # Start fresh even on a host that has already imported the study readers.
    # Preserve the published bytes as well as the ability to import the CLI.
    bootstrap = """
import runpy, sys
sys.modules["fcntl"] = None
for reader in (
    "data.review_study_artifacts", "data.review_study_registry",
    "workflow.review_study_processing", "workflow.whole_wave_inputs",
    "workflow.transition_coverage", "workflow.transition_player",
):
    sys.modules["dota_items." + reader] = None
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    expected = {
        "feasibility-empty": "0e40338d32aeec8d91f4d2f48e12b7aba207935eb5e55c5afd98313d41126b73",
        "feasibility-synthetic --details": (
            "c43ec4b1157a62bb7c5077e969eaaf059709d93c1c839526040dd066927c2ab8"
        ),
        "evidence-audit": "ed53ee234d1eefd686ac6854c72877a1e92f6e60d377370bd8e1938139824003",
        "coaching-audit": "3eb3a5ae0a3e0a7f640ce77db72104eee213c7e24ac492fc5eedfc00c1a0916c",
        "transfer-audit": "9aea55081cd059e5a744aa6b3191218e1b0d63d8bdc95acabcc573d33470d270",
        "wave-audit": "a26bf857ed0f9956eb55a2e7783c33f371fcdc7e478b54470df6beb25c78c4e6",
        "attack-audit": "fac41c0b783d90ae5d7f2c2d0865a389ca7d25febd5bb81da8962bca5f74d16b",
    }
    cli = [sys.executable, "-B", "-S", "-c", bootstrap, "scripts/review_casebook.py"]
    for command, digest in expected.items():
        raw = subprocess.check_output(
            [*cli, *command.split()],
            cwd=BASE,
            env={**os.environ, "PYTHONPATH": str(BASE / "src")},
            timeout=120,
        )
        assert sha256(raw).hexdigest() == digest, command
    print("Verified empty and synthetic capture reports without archive readers or file locks")


def fetch(port, uri, request=None):
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        if request is None:
            client.request("GET", uri)
        else:
            headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
            client.request("POST", uri, json.dumps(request), headers)
        response = client.getresponse()
        raw = response.read()
        assert response.status == 200, (uri, response.status)
        assert int(response.getheader("Content-Length")) == len(raw)
        assert response.getheader("Cache-Control") == "no-store"
        assert response.getheader("Referrer-Policy") == "no-referrer"
        assert response.getheader("Set-Cookie") is None
        if request is None and not uri.endswith(".json"):
            return raw.decode()
        assert response.getheader("Content-Type") == "application/json; charset=utf-8"
        assert sha256(raw).hexdigest() == response.getheader("X-Review-SHA256")
        return json.loads(raw), response.getheader("X-Review-Ticket")
    finally:
        client.close()


def observe(port, route, item, tab):
    key = item["selection_id"]
    number = item["number"]
    request = dict(tab=tab, revision=number, number=number, selection_id=key)
    layers = []
    for stage in ("observation", "action", "outcome"):
        body, token = fetch(port, f"{route}/{stage}", request)
        assert body["stage"] == stage and body["number"] == number
        assert body["selection_id"] == key
        if stage == "observation":
            assert not {"windows", "events", "clips"} & body.keys()
            request["case_id"] = body["case_id"]
        assert body["case_id"] == request["case_id"]
        if stage == "outcome":
            assert token is None and len(body["windows"]) == 4
        else:
            assert "windows" not in body
            assert re.fullmatch("[0-9a-f]{64}", token)
            assert token != request.get("ticket")
            request["ticket"] = token
        layers.append(body)
    if route in ("/match", "/transfer") and item["topic"] == "wave":
        del request["ticket"]
        sheet, token = fetch(port, route + "/attacks", request)
        assert token is None and sheet["case_id"] == request["case_id"]
        (card,) = sheet["originals"]
        (view,) = card["starts"]
        p, a, o = layers
        assert view["state"] == p["state"] and view["item"] == item
        assert {e["id"]: e for e in view["events"]} == {
            e["id"]: e for e in a["events"] + o["events"]
        }
        for c in sheet["examples"]:
            assert c["original"] == card["key"]
            (example,) = c["starts"]
            assert example["wave"]["item"]["second"] == item["second"]
            cutoff = view["state"]["clock"][1] + 900
            assert all(r["known"][1] <= cutoff for r in example["events"])
    return layers


def inspect_mode(port, route, tab):
    count, matches = SCHEDULES[route]
    page = fetch(port, route + "/")
    assets = set(re.findall(r'(?:src|href)="(/[-a-z.]+\.(?:css|js))"', page))
    assert assets
    if route in ("/match", "/transfer"):
        assert {"/match-coach.js", "/match-coach-view.js"} <= assets
        assert {
            "/match-wave.js",
            "/match-wave-scene.js",
            "/match-wave-view.js",
            "/match-wave.css",
            "/match-attack.js",
            "/match-attack-view.js",
            "/match-attack.css",
        } <= assets
        assert route + "-contract.js" in assets
    for name in sorted(assets):
        assert fetch(port, name).strip()
    catalog, token = fetch(port, route + "/catalog.json")
    items = catalog["items"]
    assert token is None and len(items) == count
    assert len({row["selection_id"] for row in items}) == count
    groups = defaultdict(dict)
    for n, row in enumerate(items, 1):
        assert row["number"] == n
        groups[row["match_id"]][row["selection_id"]] = observe(port, route, row, tab)
    assert len(groups) == matches
    shown = 0
    for match, rows in groups.items():
        brief = None
        for purpose in ("post_game_highlights", "post_game_summary"):
            query = dict(selection_id=next(iter(rows)), purpose=purpose)
            report, token = fetch(port, route + "/highlights", query)
            assert token is None and report["match_id"] == match
            assert report["scheduled"] == len(rows) and report["purpose"] == purpose
            clips = [(c["selection_id"], c["second"]) for c in report["clips"]]
            assert len(clips) == len(set(clips)) <= 5
            assert all(k in rows for k, _ in clips)
            if brief is None:
                assert "evidence" not in report
                assert all(c.keys() == {"selection_id", "second"} for c in report["clips"])
                brief = clips
                shown += len(brief)
            else:
                assert clips == brief
                if route in ("/match", "/transfer"):
                    # Verify all 16 starts, including those with no selected clips.
                    # Only the explicitly requested summary includes other chapters.
                    assert len(report["evidence"]) == len(rows)
                    for (p, a, o), (initial, action, result) in zip(
                        report["evidence"], rows.values(), strict=True
                    ):
                        assert initial == p
                        for full, local in ((a, action), (o, result)):
                            events = [e for e in full["events"] if e["index"] == p["item"]["index"]]
                            assert local == dict(full, events=events)
    return count, shown


def verify(port):
    for path in ("/library.json", "/continuous/library.json"):
        library, token = fetch(port, path)
        assert token is None and set(library["archives"].values()) == {"disabled"}
    for route in ("/match", "/transfer"):
        guide, token = fetch(port, route + "/guide.json")
        assert len(guide) == 13 and token is None
    return {
        route + "/": inspect_mode(port, route, f"{i:032x}") for i, route in enumerate(SCHEDULES, 1)
    }


def test_public_center_as_shipped():
    cli = runpy.run_path(str(BASE / "scripts/review_casebook.py"))
    with cli["make_center_server"](0) as server:
        reader = Thread(target=server.serve_forever, daemon=True)
        reader.start()
        try:
            totals = verify(server.server_port)
        finally:
            server.shutdown()
            reader.join()
    assert list(totals.values()) == [(13, 7), (900, 10), (160, 43), (384, 112)]
    print("Verified loopback center, observation/action/outcome, picks and summaries", totals)


if __name__ == "__main__":
    test_synthetic_reports_need_neither_file_locks_nor_an_archive()
    test_public_center_as_shipped()
