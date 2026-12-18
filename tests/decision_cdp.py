"""Shared checks for real Chromium tests. Run from the repository root for release."""

import argparse
import json
import os
import re
import subprocess
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

PORT = "DECISION_TEST_CDP_PORT"
NODES = (
    "tests/test_decision_match_service.py::test_match_browser",
    "tests/test_decision_match_service.py::test_match_browser_recovery",
    "tests/test_decision_match_privacy.py::test_first_view_text_network_map_and_accessibility_tree",
    "tests/test_decision_match_service.py::test_continuous_browser_when_enabled",
    "tests/test_decision_match_transfer_service.py::test_transfer_browser",
    "tests/test_decision_match_transfer_report.py::test_offline_report_browser",
    "tests/test_decision_match_wave_report.py::test_wave_browser",
    "tests/test_decision_match_attack_report.py::test_attack_browser",
)
VIEWS = ((1440, 960), (1280, 900), (768, 1024), (390, 844), (320, 740))


def checked_port(value):
    if not re.fullmatch("[1-9][0-9]{0,4}", value) or int(value) > 65535:
        raise ValueError(f"{PORT} must be a dedicated loopback Chromium port")
    return value


def browser_port():
    value = os.environ.get(PORT)
    if not value:
        pytest.skip(f"No dedicated Chromium port ({PORT}). Browser scenario was not run.")
    return checked_port(value)


def version(port):
    connection = HTTPConnection("127.0.0.1", int(checked_port(port)), timeout=5)
    try:
        connection.request("GET", "/json/version")
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("Chromium debug service unavailable")
        info = json.loads(response.read(65536))
    finally:
        connection.close()
    browser = info.get("Browser", "")
    if not re.fullmatch(r"(?:HeadlessChrome|Chrome|Chromium)/[0-9]+(?:\.[0-9]+)+", browser):
        raise RuntimeError("Missing Chromium version")
    return browser


def verify_views(output, scenario):
    rows = [
        json.loads(line.removeprefix("CDP_VIEW "))
        for line in output.splitlines()
        if line.startswith("CDP_VIEW ")
    ]
    expected = ((1280, 900),) if scenario == "challenge" else VIEWS
    if sorted(rows) != sorted([scenario, w, h] for w, h in expected):
        raise RuntimeError(f"Incomplete browser coverage for {scenario}: {rows}")


def walkthrough(server, port, scenario):
    name = "match" if scenario == "challenge" else scenario
    path = Path(__file__).with_name(f"decision_{name}_browser.cjs")
    args = ["node", path, str(server.server_port), port]
    if scenario == "challenge":
        args.append("challenge")
    limit = {"continuous": 240, "match": 360, "challenge": 120, "transfer": 180}[scenario]
    output = subprocess.check_output(args, timeout=limit, encoding="utf-8")
    print(output, end="")
    verify_views(output, scenario)


class Coverage:
    def __init__(self):
        self.passed = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" and report.passed and not hasattr(report, "wasxfail"):
            self.passed.append(report.nodeid)

    def verify(self):
        if sorted(self.passed) != sorted(NODES):
            raise RuntimeError(f"Expected all {len(NODES)} browser tests, got {self.passed}")


def release(port):
    browser = version(port)
    print(f"Connected to {browser}", flush=True)
    coverage = Coverage()
    with patch.dict(os.environ, {PORT: port}):
        result = pytest.main(["-q", "-s", "-p", "no:cacheprovider", *NODES], plugins=[coverage])
    if result:
        return int(result)
    coverage.verify()
    if version(port) != browser:
        raise RuntimeError("Chromium version changed during acceptance")
    print(
        f"{browser} completed {len(NODES)} browser tests, "
        f"{len(VIEWS)} viewports on three routes and three offline reports, "
        "recovery and 5 paired changes."
    )
    return 0


@contextmanager
def chromium():
    # Playwright is already installed by the Linux browser CI job only.
    from playwright.sync_api import sync_playwright

    with TemporaryDirectory(prefix="decision-cdp-") as profile, sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            profile,
            headless=True,
            args=["--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0"],
        )
        try:
            port_file = Path(profile, "DevToolsActivePort")
            yield checked_port(port_file.read_text(encoding="ascii").splitlines()[0])
        finally:
            context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launch", action="store_true", help="Use the CI Playwright installation")
    args = parser.parse_args()
    if args.launch:
        with chromium() as port:
            return release(port)
    try:
        port = checked_port(os.environ.get(PORT, ""))
    except ValueError as error:
        parser.error(str(error))
    return release(port)


if __name__ == "__main__":
    raise SystemExit(main())
