"""Release-only coverage cannot be satisfied by syntax checks or skipped nodes."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import decision_cdp as gate
import pytest


def test_screenshot_follows_font_load_and_a_paint_opportunity():
    # No browser here. Exercise the actual CDP expression and the error paths.
    script = """
const assert = require("node:assert/strict");
const vm = require("node:vm");
const {captureFrame} = require("./tests/loopback_browser.cjs");
process.exitCode=1;
(async () => {
  const seen = [];
  const frame = await captureFrame(async (method, params) => {
    if (method === "Page.captureScreenshot") {
      seen.push("capture");
      return {data:"frame"};
    }
    assert.equal(method,"Runtime.evaluate");
    assert(params.awaitPromise && params.returnByValue);
    const value = await vm.runInNewContext(params.expression, {
      document:{fonts:{get ready(){seen.push("fonts"); return Promise.resolve();}}},
      requestAnimationFrame(callback){setImmediate(() => {seen.push("frame");callback();});}
    });
    return {result:{value}};
  });
  assert.deepEqual(seen,["fonts","frame","frame","capture"]);
  assert.equal(frame.data,"frame");
  for (const reply of [{result:{value:false}}, {exceptionDetails:{},result:{value:true}}]) {
    await assert.rejects(captureFrame(async method => {
      assert.equal(method,"Runtime.evaluate");
      return reply;
    }), /paint/);
  }
  process.exitCode=0;
})().catch(error => console.error(error));
"""
    subprocess.run(
        ["node", "-", "1234", "5678"],
        input=script.encode(),
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=15,
    )


def test_public_browser_nodes_collect_without_archive_fixtures():
    # An already-populated pytest session can hide an accidental import
    # of the Unix file-lock stack. Collect the exact release in a fresh one.
    inspect = """
import sys
import pytest

nodes = []
class Collected:
    def pytest_collection_finish(self, session):
        nodes.extend(item.nodeid for item in session.items)

assert not pytest.main(
    ["--collect-only", "-q", "-p", "no:cacheprovider", *sys.argv[1:]], plugins=[Collected()]
)
assert sorted(nodes) == sorted(sys.argv[1:])
for forbidden in ("test_review_casebook", "dota_items.data.review_study_registry"):
    assert forbidden not in sys.modules, forbidden
"""
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH="src")
    env.pop("PYTEST_ADDOPTS", None)
    subprocess.run(
        [sys.executable, "-B", "-c", inspect, *gate.NODES],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        check=True,
        timeout=120,
    )


@pytest.mark.parametrize("value", ["", "0", "65536", "-1", " 9333", "127.0.0.1:9333", "３"])
def test_release_port_is_a_single_local_port(value):
    with pytest.raises(ValueError, match=gate.PORT):
        gate.checked_port(value)


def test_no_port_skips_in_pytest_and_fails_for_release(monkeypatch):
    monkeypatch.delenv(gate.PORT, raising=False)
    with pytest.raises(pytest.skip.Exception, match=gate.PORT):
        gate.browser_port()
    with pytest.raises(ValueError, match=gate.PORT):
        gate.release("")


@pytest.mark.parametrize(
    "scenario", ["match", "continuous", "challenge", "transfer", "report", "wave", "attack"]
)
def test_finished_viewports_are_checked_by_identity_and_count(scenario):
    def receipt(name, w, h):
        return "CDP_VIEW " + json.dumps([name, w, h]) + "\n"

    views = ((1280, 900),) if scenario == "challenge" else gate.VIEWS
    complete = "".join(receipt(scenario, *pair) for pair in reversed(views))
    gate.verify_views(complete, scenario)
    for bad in (
        "",
        complete + complete,
        complete.replace(scenario, "unrelated", 1),
        complete.replace("900", "888", 1),
        complete.split("\n", 1)[1],
    ):
        with pytest.raises(RuntimeError, match="coverage"):
            gate.verify_views(bad, scenario)


@pytest.mark.parametrize(
    "mutation", ["missing", "skip", "xfail", "repeat", "wrong", "version", "failed", "ok"]
)
def test_scenarios_must_complete_even_if_pytest_returns_zero(monkeypatch, mutation):
    def run(args, plugins):
        assert set(args).issuperset(gate.NODES)
        for i, node in enumerate(gate.NODES):
            if i == 0 and mutation == "missing":
                continue
            report = SimpleNamespace(when="call", passed=True, nodeid=node)
            if not i:
                if mutation == "skip":
                    report.passed = False
                elif mutation == "xfail":
                    report.wasxfail = "conditional"
                elif mutation == "wrong":
                    report.nodeid = "different"
                elif mutation == "repeat":
                    plugins[0].pytest_runtest_logreport(report)
            plugins[0].pytest_runtest_logreport(report)
        return 1 if mutation == "failed" else 0

    versions = iter(["Chrome/1.2", "Chrome/1.3" if mutation == "version" else "Chrome/1.2"])
    monkeypatch.setattr(gate, "version", lambda port: next(versions))
    monkeypatch.setattr(gate.pytest, "main", run)
    if mutation == "failed":
        assert gate.release("1234") == 1
    elif mutation == "ok":
        assert gate.release("1234") == 0
    else:
        with pytest.raises(RuntimeError):
            gate.release("1234")
