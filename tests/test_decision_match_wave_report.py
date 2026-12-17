"""The blind center and standalone wave reader use the same evidence renderer."""

import json
import os
import re
import shutil
import subprocess
import sys
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from decision_cdp import browser_port, verify_views
from decision_loopback import cli, running_service

from dota_items.contracts.decision_match import COMMANDS, Event, Start, player
from dota_items.data.decision_wave_chain import snapshots
from dota_items.workflow.decision_wave_audit import wave_audit
from dota_items.workflow.decision_wave_report import render

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-B", "-S", "scripts/review_casebook.py", "wave-audit"]


@pytest.fixture(scope="module")
def html():
    return subprocess.check_output(
        [*CLI, "--html"], cwd=ROOT, env={**os.environ, "PYTHONPATH": "src"}, timeout=30
    )


def test_only_complete_public_evidence_is_embedded(html):
    report = wave_audit(details=True)
    assert html == render(report)
    page = html.decode()
    assert "default-src 'none'" in page and "base-uri 'none'" in page
    assert "<script src=" not in page and 'href="http' not in page
    for kind in ("script", "style"):
        (raw,) = re.findall(f"<{kind}>(.*?)</{kind}>", page, flags=re.S)
        pin = b64encode(sha256(raw.encode()).digest()).decode()
        assert f"{kind}-src 'sha256-{pin}'" in page
    (literal,) = re.findall(r"^const WaveReport=(.*);$", page, re.MULTILINE)
    assert json.loads(literal) == report
    with pytest.raises(ValueError):
        render(wave_audit())
    for field in ("cards", "examples"):
        changed = deepcopy(report)
        changed[field][0]["starts"][0]["events"][0]["id"] = "other"
        with pytest.raises(ValueError, match="complete synthetic wave"):
            render(changed)
    with pytest.raises(ValueError):
        render(dict(report, extra="other"))


@pytest.mark.parametrize(
    "flags", [["--details", "--html"], ["--directory", "x"], ["--with-local"], ["--open-windows"]]
)
def test_no_archive_or_mixed_output_for_wave_report(flags):
    p = subprocess.run(
        [*CLI, *flags],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        capture_output=True,
        timeout=15,
    )
    assert p.returncode == 2 and not p.stdout


def test_only_answer_free_logic_can_be_loaded_before_a_ticket():
    with running_service(cli.make_center_server(0)) as fetch:
        for name in (
            "wave-report.html",
            "wave-report.js",
            "wave-report.css",
            "WAVES.html",
            "match/WAVES.html",
            "transfer/WAVES.html",
            "wave-audit",
            "wave/answers.json",
            "decision-wave-examples-001.json",
        ):
            assert fetch("/" + name)[0] == 404
        for route in ("/match/", "/transfer/"):
            status, _, raw = fetch(route)
            assert status == 200 and b"/match-wave-view.js" in raw and b"wave-report" not in raw
        for name in (
            "match-wave.js",
            "match-wave-view.js",
            "match-wave-scene.js",
            "match-wave.css",
        ):
            status, _, js = fetch("/" + name)
            assert status == 200
            assert not re.search(
                rb"WaveReport|example-|fetch\(|localStorage|sessionStorage|401\.0\.2", js
            )


def _input(view):
    item, state = view["item"], view["state"]
    s = Start(player(item["match_id"]), item["index"], item["second"])
    moments = {0, 180, 240, 600, 900}
    commands, results = [], []
    for row in view["events"]:
        fields = {k: tuple(v) if isinstance(v, list) else v for k, v in row.items() if k != "id"}
        e = Event(s.player, ordinal=int(row["id"].split(".")[-1]), **fields)
        assert e.id == row["id"]
        (commands if e.kind in COMMANDS else results).append(e)
        for t in (e.occurred, e.received, e.known):
            moments.add(t[1] - state["clock"][1])
    # Closed intervals are single steps. Exercise both neighbors, not only the
    # pretty integer seconds or the four official checkpoints.
    steps = sorted({k + d for k in moments for d in (-1, 0, 1) if 0 <= k + d <= 900})
    answers = snapshots(s, state, tuple(commands), tuple(results), steps)
    return {**view, "windows": answers}


def test_browser_and_python_witnesses_agree_at_every_change():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed to compare independent projections")
    report = wave_audit(details=True)
    views = [_input(v) for c in report["cards"] + report["examples"] for v in c["starts"]]
    script = """
const {analyze}=require('./src/dota_items/workflow/review_casebook_ui/match-wave.js');
const assert=require('node:assert/strict');
const views=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
let n=0;
for(const view of views) {
  const shuffled={...view,events:[...view.events].reverse()};
  for(const w of view.windows) {
    const end=view.state.clock[1]+w.step;
    const early={...view,events:view.events.filter(e=>e.known[1]<=end)};
    assert.deepEqual(analyze(shuffled,w.step),w);
    assert.deepEqual(analyze(early,w.step),w);
    n++;
  }
}
for (const x of [-1,true,0.5,901]) assert.throws(()=>analyze(views[0],x));
const base=views.find(v=>v.item.match_id===401 && v.item.second===46);
function extra(ordinal,target,second,step=0) {
  const from=base.events.find(e=>Number(e.id.split(".").pop())===ordinal);
  const tick=[second,30*second+1+step,30*second+2985+step];
  const row={...from,id:"401.0.2.1.0500",target,occurred:tick,received:tick,known:tick};
  return {...base,events:[row,...base.events]};
}
for(const view of [
  extra(101,[345,4],52,1), extra(105,[345,4],53), extra(106,[345,2],52,1),
  extra(104,[411,2],53), extra(100,[345,1],53), extra(104,[345,1],53),
  extra(101,[352,3],64), extra(105,[352,3],64,1), extra(104,[352,3],65)
]) {
  assert.deepEqual(analyze(view,180),analyze(base,180));
  assert.throws(()=>analyze(view,900),/replaced|Conflicting/);
}
for(const view of [
  extra(106,[345,2],53,1), extra(104,[411,2],53,1),
  extra(101,[352,1],63,29), extra(105,[352,3],65,1)
]) assert.deepEqual(analyze(view,900).chain,analyze(base,900).chain);
console.log(n);
"""
    total = subprocess.check_output(
        [node, "-e", script], input=json.dumps(views).encode(), cwd=ROOT, timeout=60
    )
    assert int(total) == sum(len(v["windows"]) for v in views) > 5000


def test_wave_browser(html):
    port = browser_port()
    script = Path(__file__).with_name("decision_wave_browser.cjs")
    server = cli.make_center_server(0)
    with running_service(server):
        raw = subprocess.check_output(
            ["node", script, str(server.server_port), port], input=html, timeout=210
        )
    output = raw.decode()
    print(output, end="")
    verify_views(output, "wave")
