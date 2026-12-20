"""The after-answer report needs no web server or third-party scripts."""

import json
import os
import re
import subprocess
import sys
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

import pytest
from decision_cdp import browser_port, verify_views
from decision_loopback import cli, running_service

from dota_items.workflow.decision_transfer_report import _literal, render

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def html():
    return subprocess.check_output(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", "transfer-audit", "--html"],
        env={**os.environ, "PYTHONPATH": "src"},
        cwd=ROOT,
        timeout=90,
    )


def test_only_two_local_blocks_with_exact_hashes_and_no_external_urls(html):
    text = html.decode()
    assert "default-src 'none'" in text and "base-uri 'none'" in text
    assert "<script src=" not in text and 'href="http' not in text
    for kind in ("script", "style"):
        (raw,) = re.findall(f"<{kind}>(.*?)</{kind}>", text, flags=re.S)
        digest = b64encode(sha256(raw.encode()).digest()).decode()
        assert f"{kind}-src 'sha256-{digest}'" in text
    assert "含答案" in text and "复习选例" in text and "逐题查证" in text
    assert "transfer-report.js" not in text
    unsafe = ["</script>", "<script><!--", "中文"]
    escaped = _literal(unsafe)
    assert "<" not in escaped and json.loads(escaped) == unsafe
    with pytest.raises(ValueError, match="synthetic"):
        render(dict(schema="carry-transfer-report/1", scope="wrong"))
    with pytest.raises(ValueError, match="Incomplete"):
        render(dict(schema="carry-transfer-report/1", scope="synthetic-only", games=[]))


def test_after_answer_assets_are_never_mounted_on_the_center():
    with running_service(cli.make_center_server(0)) as fetch:
        for path in (
            "transfer-report.html",
            "transfer-report.js",
            "transfer-report.css",
            "REPORT.html",
            "transfer/REPORT.html",
            "transfer/audit",
            "transfer/answers.json",
        ):
            assert fetch("/" + path)[0] == 404


@pytest.mark.parametrize("args", [["transfer-audit", "--details"], ["match-audit"], ["center"]])
def test_html_output_is_a_separate_synthetic_command(args):
    process = subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", *args, "--html"],
        env={**os.environ, "PYTHONPATH": "src"},
        cwd=ROOT,
        capture_output=True,
        timeout=10,
    )
    assert process.returncode == 2 and not process.stdout


def test_offline_report_browser(html):
    port = browser_port()
    script = Path(__file__).with_name("decision_transfer_report_browser.cjs")
    # The tab stays at about:blank. There is no practice server in this test.
    result = subprocess.check_output(["node", script, port, port], input=html, timeout=150)
    output = result.decode()
    print(output, end="")
    verify_views(output, "report")
