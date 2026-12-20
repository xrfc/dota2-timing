"""Offline reproduction and separation of the invented lesson from the local decoder."""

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

import pytest

from dota_items.storage import json_bytes
from dota_items.workflow import carry_journey as workflow
from dota_items.workflow.carry_journey_notes import notebook, options
from dota_items.workflow.carry_journey_report import render

ROOT = workflow.ROOT
CLI = ROOT / "scripts/review_carry_journey.py"


@pytest.fixture(scope="module")
def exercise():
    return workflow.public()


def _cli(*args):
    return subprocess.check_output(
        [sys.executable, "-B", "-S", str(CLI), *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        timeout=40,
    )


def test_reproducible_without_a_decoder_or_external_assets(exercise):
    assert _cli() == json_bytes(exercise)
    assert _cli("--html") == (ROOT / workflow.PAGE).read_bytes()
    assert "均一致" in _cli("--check").decode()
    manifest = json.loads((ROOT / workflow.MANIFEST).read_bytes())
    assert manifest["scope"] == "invented-exercise-only"
    files = manifest["source_sha256"]
    assert "scripts/review_carry_journey.py" in files
    assert "src/dota_items/sources/carry_journey_replay.py" in files
    assert "learning/assets/carry-journey.js" in files
    assert not any(path.startswith("reports/") for path in files)


def test_anonymous_page_has_exactly_the_pinned_inline_assets(exercise):
    fake = deepcopy(exercise)
    marker = "</script><script>unwanted()</script>"
    fake["teams"][0]["route"]["stages"][0]["debug"] = marker
    fake["teams"][0]["role"]["extra"] = marker
    html = render(fake, local=True)
    assert "工作区匿名复盘" in html and "独立构造练习" not in html
    assert all(
        word not in html + notebook(fake)
        for word in (
            "npc_",
            "unwanted",
            "fake-",
            "entity_serial",
            "player_slot",
            "resource_index",
            "file://",
        )
    )
    assert "default-src 'none'" in html and "base-uri 'none'" in html
    for kind in ("script", "style"):
        (block,) = re.findall(f"<{kind}>(.*?)</{kind}>", html, re.S)
        h = b64encode(sha256(block.encode()).digest()).decode()
        assert f"{kind}-src 'sha256-{h}'" in html
    assert not re.search(r"<(?:a|img|script|link) [^>]*(?:href|src)=", html)
    assert ".innerHTML" not in html and "localStorage" not in html


def test_chapters_neighbors_and_time_bound_cues(exercise):
    route = exercise["teams"][0]["route"]
    phases = route["phases"]
    assert [p["start"] for p in phases] == [600, 900, 1200]
    assert sum(p["attached"] for p in phases) == len(route["ledger"]["receipts"])
    for k in ("creep", "neutral"):
        assert sum(p["linked"][k] for p in phases) == sum(
            p["gold"] for p in route["ledger"]["receipts"] if p["kind"] == k
        )
    stages = route["stages"]
    assert [n for p in phases for n in p["activities"]] == list(range(1, len(stages) + 1))
    assert stages[0]["neighbors"]["prior"] is stages[-1]["neighbors"]["following"] is None
    support = stages[4]["neighbors"]
    assert support["until"] == 668 and support["prior"]["at"] == 649
    assert support["following"]["at"] == 716 and support["following"]["edge"]["status"] == "jump"
    assert stages[0]["snapshot"]["history_seconds"] == 0
    assert stages[1]["snapshot"]["history_seconds"] == 7
    first = options(stages[0]["snapshot"])
    assert set(first["choices"]) == {"收线", "转野", "换区", "回补", "支援"}
    assert "近 20 秒" not in json.dumps(first, ensure_ascii=False)
    notes = notebook(exercise)
    assert "收线后转野" in notes and "再次接触资源" in notes
    assert "不能据此认定主动放弃支援" in notes


def test_wrong_page_or_source_pin_fails_verification(monkeypatch):
    raw = workflow.read_source_bytes
    for key in (workflow.MANIFEST, workflow.PAGE):

        def changed(path, name=key):
            return b"replaced" if path == ROOT / name else raw(path)

        monkeypatch.setattr(workflow, "read_source_bytes", changed)
        with pytest.raises(ValueError, match="changed"):
            workflow.verify()


def test_public_manifest_will_not_sign_any_other_output(exercise):
    with pytest.raises(ValueError, match="invented"):
        workflow.publication(exercise, render(exercise, local=True).encode())
    changed = deepcopy(exercise)
    changed["teams"][0]["role"]["gap"] += 1
    with pytest.raises(ValueError, match="invented"):
        workflow.publication(changed, render(changed).encode())


def test_opt_in_alone_can_reach_the_private_reader(monkeypatch, capsys):
    called = []

    def stop():
        called.append("started")
        print("do-not-echo", file=sys.stderr)
        print("do-not-echo")
        raise ValueError("do-not-echo")

    monkeypatch.setattr(workflow, "local", stop)
    run = runpy.run_path(str(CLI))["main"]
    level = logging.root.manager.disable
    assert run(["--check"]) == 0
    for flags in (["--f"], ["--fixture", "--check"], ["--html", "--fixture"]):
        with pytest.raises(SystemExit):
            run(flags)
    assert not called
    assert run(["--fixture"]) == 1 and called == ["started"]
    streams = capsys.readouterr()
    assert "do-not-echo" not in streams.err + streams.out
    assert logging.root.manager.disable == level


def test_previous_receipt_is_checked_before_decoding(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.LOCAL
    folder.mkdir(parents=True)
    pins = {"fixture.dem": sha256(b"test").hexdigest(), "fixture.json": sha256(b"{}").hexdigest()}
    (folder / "manifest.json").write_bytes(json_bytes({"inputs": pins}))
    meta = folder / "fixture.json"
    meta.write_bytes(b"{}")
    monkeypatch.setattr(workflow, "_fixture_bytes", lambda: b"test")
    assert workflow._pinned() == b"test"
    monkeypatch.setattr(workflow, "_fixture_bytes", lambda: b"different")
    with pytest.raises(ValueError, match="identity"):
        workflow._pinned()
    meta.write_bytes(b"{ }")
    with pytest.raises(ValueError, match="metadata"):
        workflow._pinned()


def test_verification_failure_cannot_read_local_state(monkeypatch):
    called = []

    def stop():
        raise ValueError("stop")

    monkeypatch.setattr(workflow, "_decode", lambda: called.append("opened"))
    monkeypatch.setattr(workflow, "verify", stop)
    with pytest.raises(ValueError, match="stop"):
        workflow.local()
    monkeypatch.setattr(workflow, "verify", lambda: None)
    monkeypatch.setattr(workflow, "previous_public", stop)
    with pytest.raises(ValueError, match="stop"):
        workflow.local()
    assert not called


def test_private_output_is_restricted_idempotent_and_never_overwrites(
    exercise, tmp_path, monkeypatch
):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    workflow._save(exercise)
    folder = tmp_path / workflow.OUTPUT
    files = sorted(folder.iterdir())
    assert [p.name for p in files] == ["carry-journey.html", "journey.json", "journey.md"]
    assert not folder.stat().st_mode & 0o077
    assert all(not p.stat().st_mode & 0o077 for p in files)
    times = [p.stat().st_mtime_ns for p in files]
    workflow._save(exercise)
    assert times == [p.stat().st_mtime_ns for p in files]
    files[0].write_bytes(b"keep me")
    with pytest.raises(ValueError, match="replace"):
        workflow._save(exercise)
    assert files[0].read_bytes() == b"keep me"


def test_private_output_rejects_a_redirect_or_open_folder(exercise, tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    redirect = tmp_path / "redirect"
    redirect.symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setattr(workflow, "OUTPUT", "redirect/invalid")
    with pytest.raises(ValueError, match="symlinks"):
        workflow._save(exercise)
    (tmp_path / "opened").mkdir()
    (tmp_path / "opened").chmod(0o755)
    monkeypatch.setattr(workflow, "OUTPUT", "opened")
    with pytest.raises(ValueError, match="Private output"):
        workflow._save(exercise)
    assert not (tmp_path / "invalid").exists()
