"""Only one revealed start over loopback. Both starts in the offline public book."""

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
from decision_loopback import cli, request, running_service, ticket

from dota_items.storage import json_bytes
from dota_items.workflow import decision_attack_report as report
from dota_items.workflow.decision_attack_audit import attack_audit
from dota_items.workflow.decision_case import OutOfSequence
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_transfer import TransferBook

ROOT = Path(__file__).resolve().parents[1]
CMD = [sys.executable, "-B", "-S", "scripts/review_casebook.py", "attack-audit"]
ENV = {**os.environ, "PYTHONPATH": "src"}


@pytest.fixture(scope="module")
def html():
    return subprocess.check_output([*CMD, "--html"], cwd=ROOT, env=ENV, timeout=30)


def test_public_exports_are_complete_and_self_contained(html):
    full = attack_audit(details=True)
    raw = subprocess.check_output([*CMD, "--details"], cwd=ROOT, env=ENV, timeout=30)
    assert raw == json_bytes(full)
    small = subprocess.check_output(CMD, cwd=ROOT, env=ENV, timeout=30)
    assert small == (ROOT / "docs/acceptance/decision-attack-001.json").read_bytes()
    assert html == report.render(full)
    page = html.decode()
    assert "default-src 'none'" in page and "base-uri 'none'" in page
    assert "<script src=" not in page and 'href="http' not in page
    for tag in ("script", "style"):
        (text,) = re.findall(f"<{tag}>(.*?)</{tag}>", page, re.S)
        pin = b64encode(sha256(text.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{pin}'" in page
    (data,) = re.findall(r"^const AttackReport=(.*);$", page, re.M)
    assert json.loads(data) == full
    with pytest.raises(ValueError, match="complete synthetic"):
        report.render(json.loads(small))
    changed = deepcopy(full)
    changed["examples"][0]["starts"][1]["frames"][-1]["whole"] += 1
    with pytest.raises(ValueError, match="complete synthetic"):
        report.render(changed)


@pytest.mark.parametrize(
    "flags",
    [
        ["--html", "--details"],
        ["--directory", "x"],
        ["--with-local"],
        ["--open-windows"],
    ],
)
def test_no_archives_or_mixed_output(flags):
    cmd = subprocess.run([*CMD, *flags], cwd=ROOT, env=ENV, capture_output=True, timeout=20)
    assert cmd.returncode == 2 and not cmd.stdout


def test_supplement_is_not_a_public_file_or_optional_first_layer():
    with running_service(cli.make_center_server(0)) as fetch:
        for file in (
            "attack-report.html",
            "attack-report.js",
            "attack-report.css",
            "attack-audit",
            "ATTACKS.html",
            "match/ATTACKS.html",
            "transfer/ATTACKS.html",
            "match/attacks",
            "transfer/attacks",
            "decision-attack-examples-001.json",
        ):
            assert fetch("/" + file)[0] == 404
        for file in ("match-attack.js", "match-attack-view.js", "match-attack.css"):
            status, headers, raw = fetch("/" + file)
            assert status == 200 and "X-Review-Ticket" not in headers
            assert not re.search(
                rb"AttackReport|401\.0\.2|example-two-payments|localStorage|sessionStorage|fetch\(",
                raw,
            )
        assert fetch("/attacks", {})[0] == fetch("/continuous/attacks", {})[0] == 404


def _post(fetch, route, stage, payload):
    code, headers, data = fetch(f"/{route}/{stage}", payload)
    assert code == 200 and headers["X-Review-SHA256"] == sha256(data).hexdigest()
    assert headers["Cache-Control"] == "no-store"
    return json.loads(data), headers.get("X-Review-Ticket")


@pytest.mark.parametrize(
    ("route", "book", "number", "key"),
    [
        ("match", MatchBook, 5, "401-46"),
        ("transfer", TransferBook, 157, "510-2140"),
        ("transfer", TransferBook, 158, "510-2140"),
        ("transfer", TransferBook, 373, "524-46"),
    ],
)
def test_same_tab_same_completed_start_only(route, book, number, key):
    other = "transfer" if route == "match" else "match"
    catalog = book()
    q = request(catalog, number)
    path = "/" + route + "/attacks"
    with running_service(cli.make_center_server(0)) as fetch:
        assert fetch(path, {**q, "case_id": "0" * 64})[0] == 409
        obs, one = _post(fetch, route, "observation", q)
        token = dict(q, case_id=obs["case_id"])
        assert fetch(path, token)[0] == 409
        act, two = _post(fetch, route, "action", ticket(obs, one, q))
        assert fetch(path, token)[0] == 409
        after, none = _post(fetch, route, "outcome", ticket(obs, two, q))
        assert none is None
        for body in (obs, act, after):
            assert "examples" not in body and "attacks" not in body
        assert fetch(path, token, headers={"Origin": None})[0] == 403
        assert fetch(path, dict(token, answer="do not store"))[0] == 422
        assert fetch(path, dict(token, ticket=two))[0] == 422
        assert fetch(path, dict(token, revision=True))[0] == 422
        assert fetch("/" + other + "/attacks", token)[0] == 409
        for fields in (
            dict(tab="f" * 32),
            dict(number=number + 1),
            dict(revision=2),
            dict(selection_id="0" * 64),
            dict(case_id="0" * 64),
        ):
            assert fetch(path, {**token, **fields})[0] == 409
        result, t = _post(fetch, route, "attacks", token)
        assert t is None and result["case_id"] == obs["case_id"]
        (c,) = result["originals"]
        assert c["key"] == key
        (v,) = c["starts"]
        assert v["item"] == obs["item"] and v["state"] == obs["state"]
        assert sorted(v["events"], key=lambda r: r["id"]) == sorted(
            act["events"] + after["events"], key=lambda r: r["id"]
        )
        for entry in result["examples"]:
            assert entry["original"] == key
            (v,) = entry["starts"]
            assert v["wave"]["item"]["second"] == obs["item"]["second"]
            assert "selection_id" not in v["wave"]["item"]
        if number == 157:
            assert len(result["examples"]) == 2
            last = result["examples"][-1]
            assert "31 步" not in last["note"]
            assert last["starts"][0]["frames"][-1]["raw"] is None
        if number == 373:
            assert not result["examples"]
        _post(fetch, route, "observation", request(catalog, 1, 2))
        assert fetch(path, token)[0] == 409


def completed(book, n):
    q = request(book, n)
    p, t = book.reveal("observation", q)
    _, u = book.reveal("action", ticket(p, t, q))
    book.reveal("outcome", ticket(p, u, q))
    return dict(q, case_id=p["case_id"])


def test_no_reader_for_wrong_topic_or_superseded_response(monkeypatch):
    book = MatchBook()

    def replace_tab(_):
        book.reveal("observation", request(book, 1, 2))
        return {}

    monkeypatch.setattr(report, "revealed", replace_tab)
    with pytest.raises(OutOfSequence, match="No completed wave"):
        book.attacks(completed(book, 3))
    book = MatchBook()
    with pytest.raises(OutOfSequence, match="Superseded"):
        book.attacks(completed(book, 5))


def test_cached_sheets_cannot_share_user_edits():
    book = MatchBook()
    q = completed(book, 5)
    first = book.attacks(q)
    first["examples"][0]["title"] = "changed"
    assert book.attacks(q)["examples"][0]["title"] != "changed"


def test_all_cutoffs_in_both_implementations():
    if not shutil.which("node"):
        pytest.skip("Node is needed to compare independent attack projections")
    script = """
const {analyze,verify}=require('./src/dota_items/workflow/review_casebook_ui/match-attack.js');
const assert=require('node:assert/strict');
const report=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
verify(report);
let count=0;
for(const c of report.examples)for(const v of c.starts) {
  const events=[...v.events].reverse();
  for(let i=0;i<=v.end;i++) {
    const frame={...v.frames.filter(s=>s.step<=i).at(-1),step:i};
    assert.deepEqual(analyze({...v,events},i),frame);
    assert.deepEqual(analyze({...v,events:events.filter(e=>e.known[1]<=v.at[1]+i)},i),frame);
    count++;
  }
}
const first=report.examples[0].starts[0];
for(const invalid of [-1,true,1.25,first.end+1])assert.throws(()=>analyze(first,invalid));
for(const corrupt of [
  a=>a.frames.at(-1).whole++,
  a=>a.frames.splice(2,1),
  a=>a.events[0].seq=false,
  a=>a.events[5].ref=13,
  a=>a.events[6].before=6543,
  a=>a.events.at(-2).known[2]++,
  a=>a.events.at(-2).slot=1,
  a=>a.events.push(a.events[0]),
  a=>a.wave.window.position.status="no",
  a=>a.wave.witnesses[0].splice(0,1),
  a=>a.wave.events.splice(0,1),
]) {
  const changed=structuredClone(first);
  corrupt(changed);
  report.examples[0].starts[0]=changed;
  assert.throws(()=>verify(report));
}
console.log(count);
"""
    data = attack_audit(details=True)
    result = subprocess.check_output(
        ["node", "-e", script],
        input=json.dumps(data).encode(),
        cwd=ROOT,
        timeout=60,
    )
    assert int(result) == sum(v["end"] + 1 for c in data["examples"] for v in c["starts"]) > 7000


def test_attack_browser(html):
    port = browser_port()
    script = Path(__file__).with_name("decision_attack_browser.cjs")
    server = cli.make_center_server(0)
    with running_service(server):
        raw = subprocess.check_output(
            ["node", script, str(server.server_port), port],
            input=html,
            timeout=240,
        )
    output = raw.decode()
    print(output, end="")
    verify_views(output, "attack")
