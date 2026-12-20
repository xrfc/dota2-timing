"""The public command, private guardrails and two readers of the same recommendation."""

import json
import logging
import os
import re
import runpy
import subprocess
import sys
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from dota_items.storage import json_bytes
from dota_items.workflow import carry_exit as workflow
from dota_items.workflow.carry_exit_notes import decision
from dota_items.workflow.carry_exit_report import render
from dota_items.workflow.carry_exit_story import notebook, sensitivity

ROOT = workflow.ROOT
CLI = ROOT / "scripts/review_carry_exit.py"


@pytest.fixture(scope="module")
def exercise():
    return workflow.public()


def _run(*args):
    return subprocess.check_output(
        [sys.executable, "-S", "-B", str(CLI), *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        timeout=50,
    )


def test_standard_library_offline_exercise_and_closure(exercise):
    assert _run() == json_bytes(exercise)
    assert _run("--html") == (ROOT / workflow.PAGE).read_bytes()
    assert "均一致" in _run("--check").decode()
    manifest = json.loads((ROOT / workflow.MANIFEST).read_bytes())
    assert manifest["scope"] == "invented-exercise-only" and set(manifest["outputs"]) == {
        workflow.PAGE
    }
    for item in (
        "learning/assets/carry-exit.js",
        "learning/assets/carry-exit.css",
        "src/dota_items/workflow/carry_journey.py",
        "src/dota_items/data/carry_exit_actions.py",
        "src/dota_items/data/carry_exit_farm.py",
        "src/dota_items/data/carry_response_follow.py",
        "src/dota_items/sources/carry_response_replay.py",
        "scripts/review_carry_exit.py",
    ):
        assert manifest["source_sha256"][item] == sha256((ROOT / item).read_bytes()).hexdigest()
    assert not any("reports/" in item for item in manifest["source_sha256"])


def test_pages_bind_exact_assets_and_escape_inline_text(exercise, monkeypatch):
    html = render(exercise)
    assert html == render(json.loads(json_bytes(exercise)))
    for tag in ("style", "script"):
        block = re.search(f"<{tag}>(.*?)</{tag}>", html, re.S)[1]
        assert "sha256-" + b64encode(sha256(block.encode()).digest()).decode() in html
    assert "default-src 'none'" in html and "innerHTML" not in html
    assert "fetch(" not in html and "localStorage" not in html
    assert "fake-" not in html and "npc_" not in html
    from dota_items.workflow import carry_exit_report as report

    monkeypatch.setattr(report, "role_text", lambda _: "</script><b>untrusted")
    safe = render(exercise)
    assert "</script><b>" not in safe and "\\u003c/script>" in safe


def test_explanation_keeps_events_and_forecasts_separate(exercise):
    body = notebook(exercise)
    cases = exercise["teams"][0]["cases"]
    assert body.count("### ") == len(cases)
    assert notebook(json.loads(json_bytes(exercise))) == body
    for case in cases:
        if s := case["study"]:
            tip = decision(s["pauses"][0])
            assert tip["title"] in body and tip["reason"] in body and tip["recheck"] in body
    assert "掩护迹象" in body and "转推防御塔" in body
    assert "暂离确认" in body and "连续打野" in body and "野区 +24" in body
    assert "不能判断到场" in body and "工作区匿名复盘" in render(exercise, local=True)


def test_changing_the_quiet_threshold_changes_the_first_payment(exercise):
    team = exercise["teams"][0]
    case = team["cases"][2]
    bank = {k["id"]: k for k in team["ledger"]["payments"]}
    money = sensitivity(case["study"], bank)
    assert money["3"][0]["first_payment"] == "14:26 兵线 +41"
    assert money["5"][0]["first_payment"] == "14:45 野区 +20"
    assert money["8"][0]["first_payment"] == "14:45 野区 +20"


def test_order_in_private_release_covers_all_predecessors(monkeypatch):
    called = []
    prior = workflow.prior
    original = workflow.original
    monkeypatch.setattr(workflow, "verify", lambda: called.append("exit"))
    monkeypatch.setattr(prior, "verify", lambda: called.append("support"))
    monkeypatch.setattr(original, "verify", lambda: called.append("journey"))
    monkeypatch.setattr(original, "previous_public", lambda: "macro")
    monkeypatch.setattr(original, "verify_previous", called.append)
    monkeypatch.setattr(workflow, "_decode", lambda: (called.append("decode"), "finished")[1])
    monkeypatch.setattr(workflow, "_save", called.append)
    workflow.local()
    chain = ["exit", "support", "journey", "macro"]
    assert called == chain + ["decode"] + chain + ["finished"]


def test_publication_refuses_altered_data_or_a_private_page(exercise):
    changed = deepcopy(exercise)
    changed["teams"][0]["cases"].pop()
    with pytest.raises(ValueError, match="invented"):
        workflow.publication(changed, render(changed).encode())
    with pytest.raises(ValueError, match="invented"):
        workflow.publication(exercise, render(exercise, local=True).encode())


@pytest.mark.parametrize("target", ["PAGE", "MANIFEST"])
def test_drift_refuses_to_open_archive_before_decode(monkeypatch, target):
    monkeypatch.setattr(workflow, target, "README.md")
    monkeypatch.setattr(workflow, "_decode", lambda: pytest.fail("opening local evidence"))
    with pytest.raises(ValueError, match="Source"):
        workflow.local()


def test_no_user_supplied_path_or_parser_output(monkeypatch, capsys):
    main = runpy.run_path(str(CLI))["main"]

    def broken():
        print("private detail")
        print("sensitive detail", file=sys.stderr)
        logging.error("private log")
        raise RuntimeError("private exception")

    monkeypatch.setattr(workflow, "local", broken)
    old = logging.root.manager.disable
    assert main(["--fixture"]) == 1
    out = capsys.readouterr()
    assert out.out == "" and "未通过核对" in out.err
    assert "private" not in out.err and "sensitive" not in out.err
    assert logging.root.manager.disable == old
    for invalid in (["--fixt"], ["--html", "--fixture"], ["--fixture", "unregistered.dem"]):
        with pytest.raises(SystemExit):
            main(invalid)


def test_read_only_private_release(exercise, tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    workflow._save(exercise)
    folder = tmp_path / workflow.OUTPUT
    files = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert set(files) == {"exit.json", "exit.md", "carry-exit.html"}
    assert all(p.stat().st_mode & 0o077 == 0 for p in [folder, *folder.iterdir()])
    workflow._save(exercise)
    changed = deepcopy(exercise)
    changed["teams"][0]["cases"].pop()
    with pytest.raises(ValueError, match="replace"):
        workflow._save(changed)
    assert files == {p.name: p.read_bytes() for p in folder.iterdir()}
    (folder / "exit.md").chmod(0o644)
    with pytest.raises(ValueError, match="replace"):
        workflow._save(exercise)


def test_no_link_or_shared_folder(exercise, tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.OUTPUT
    folder.mkdir(parents=True)
    folder.chmod(0o755)
    with pytest.raises(ValueError, match="directory"):
        workflow._save(exercise)
    folder.chmod(0o700)
    (folder / "exit.md").symlink_to(Path("elsewhere"))
    with pytest.raises(ValueError, match="symlinks"):
        workflow._save(exercise)
    assert not (folder / "exit.json").exists()
