"""Hermetic checks for the retrospective practice entry, independent of published archives."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from threading import Thread

import pytest
from test_decision_browser import rows
from test_review_casebook import cli

from dota_items.data.decision_options import guide
from dota_items.workflow.decision_center import PracticeBook

HERE = Path(__file__).parent


def test_center_consumes_exact_stage_projections():
    node = shutil.which("node")
    debug = os.environ.get("DECISION_TEST_CDP_PORT")
    if not node and not debug:
        pytest.skip("JS consumer requires Node.js")
    assert node
    book = PracticeBook()
    menu = book.catalog()
    payload = dict(
        catalog=menu,
        library=dict(
            archives=dict(viewer="disabled", maps="disabled"), guide=guide(), topics=book.topics()
        ),
        examples=[rows(book, s["number"]) for s in menu["items"]],
        after=[
            book.retrospective(dict(selection_id=s["selection_id"], purpose=p))
            for s in menu["items"][:2]
            for p in ("post_game_highlights", "post_game_summary")
        ],
    )
    subprocess.run(
        [node, HERE / "decision_center_contract.cjs"],
        input=json.dumps(payload).encode(),
        timeout=20,
        check=True,
    )
    if debug:
        with cli.make_center_server(0) as server:
            worker = Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.02))
            worker.start()
            try:
                subprocess.run(
                    [node, HERE / "decision_center_browser.cjs", str(server.server_port), debug],
                    check=True,
                    timeout=180,
                )
            finally:
                server.shutdown()
                worker.join(timeout=5)
                assert not worker.is_alive()
