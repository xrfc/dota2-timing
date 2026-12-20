"""One capture, two private outputs. Public verification always regenerates invented inputs."""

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
from carry_recovery_lab import sample, x

from dota_items.storage import json_bytes
from dota_items.workflow import carry_recovery as workflow
from dota_items.workflow import carry_recovery_notes as notes
from dota_items.workflow import carry_recovery_report as report

ROOT = workflow.ROOT
SCRIPT = ROOT / "scripts/review_carry_recovery.py"


@pytest.fixture(scope="module")
def lesson():
    return {"exercise": sample()[2], "prior": sample(True)[2]}


@pytest.fixture(scope="module")
def pair():
    # Use an independent classroom capture for the full two-report path.
    history, frames, events = x.example()
    pace, result = workflow.with_pace(history, frames, events)
    return {"review": pace}, {"review": result}


def test_rendered_pause_has_no_role_or_reveal_and_survives_an_outcome_change(lesson):
    first = report.project(lesson)["teams"][0]["cases"][0]
    changed = deepcopy(lesson["exercise"]["teams"][0]["cases"][0])
    changed["actual"]["money"]["items"][0]["lines"][0]["gold"] += 900
    changed["actual"]["trace"][0]["step"] = 300
    changed["assessment"]["tail"] = 1
    second = report._case(changed)
    assert first["payments"] != second["payments"] and first["trace"] != second["trace"]
    push = report.project(lesson)["teams"][0]["cases"][4]
    assert [(s["at"], s["reason"]) for s in push["turns"]][-3:] == [
        (876, "siege"),
        (877, "deadline"),
        (880, "arrived"),
    ]
    assert first["pauses"] == second["pauses"]
    assert not any(
        word in str(first["pauses"])
        for word in (
            "正补领先",
            "收入 +",
            "命中时",
            "实际位置",
            "14:41",
            "review_from",
            "first_link",
            "status",
            "assessment",
        )
    )
    assert "连续 5 秒" in first["diagnosis"]
    assert "10:42" in first["summary"] and "+41" in first["summary"]


def test_offline_content_digests_and_safe_roundtrip(lesson):
    html = report.render(lesson)
    text = notes.notebook(lesson)
    assert "独立构造练习" in html and "工作区匿名" not in html
    model = json.loads(html.split("const model = ", 1)[1].split(";\n", 1)[0])
    assert model == report.project(lesson)
    assert html == report.render(json.loads(json_bytes(lesson)))
    assert text == notes.notebook(json.loads(json_bytes(lesson)))
    assert "default-src 'none'" in html and "unsafe-" not in html
    for tag in ("script", "style"):
        (block,) = re.findall(f"<{tag}>(.*?)</{tag}>", html, re.S)
        expected = b64encode(sha256(block.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{expected}'" in html
    for token in (
        "fetch(",
        ".innerHTML",
        "localStorage",
        "XMLHttpRequest",
        "WebSocket",
        "fake-",
        "entity_index",
        "npc_dota",
        "resource_index",
        "player_slot",
        "account_id",
        "reports/",
    ):
        assert token not in html and token not in text
    for word in (
        "上轮连续发育",
        "从 10:49 起圈出了 3 秒",
        "14:40 看到同一只兵",
        "与第一下相符",
        "预计进塔余量 -0.4 秒",
        "没有能接到这一下的实收",
    ):
        assert word in text


def test_private_scope_never_uses_the_classroom_label(pair, lesson, monkeypatch, tmp_path):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    a, b = pair
    with pytest.raises(ValueError, match="scope"):
        report.render(b)
    with pytest.raises(ValueError, match="scope"):
        notes.notebook(lesson, local=True)
    with pytest.raises(ValueError):
        workflow._save(a, {"review": lesson["prior"]})
    assert not (tmp_path / workflow.OUTPUT).exists()
    workflow._save(a, b)
    folder = tmp_path / workflow.OUTPUT
    assert folder.stat().st_mode & 0o777 == 0o700
    files = {p.name: p for p in folder.iterdir()}
    assert set(files) == {
        "pace.json",
        "pace.md",
        "carry-pace.html",
        "recovery.json",
        "recovery.md",
        "carry-recovery.html",
    }
    for name, p in files.items():
        assert p.stat().st_mode & 0o777 == 0o600
        if name.endswith(".json"):
            assert p.read_bytes() == json_bytes(b if name.startswith("recovery") else a)
        else:
            assert "工作区匿名" in p.read_text() and "独立构造练习" not in p.read_text()
    mtimes = {p: p.stat().st_mtime_ns for p in files.values()}
    workflow._save(a, b)
    assert all(p.stat().st_mtime_ns == mtime for p, mtime in mtimes.items())


@pytest.mark.parametrize(
    "change", ["shared", "symlink", "hardlink", "readable", "different", "directory"]
)
def test_do_not_write_the_first_file_when_the_last_one_is_unsafe(
    pair, monkeypatch, tmp_path, change
):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.OUTPUT
    folder.mkdir(parents=True, mode=0o700)
    file = folder / "carry-recovery.html"
    old = tmp_path / "elsewhere"
    old.write_text(report.render(pair[1], local=True))
    old.chmod(0o600)
    if change == "shared":
        folder.chmod(0o755)
    elif change == "symlink":
        file.symlink_to(old)
    elif change == "hardlink":
        file.hardlink_to(old)
    elif change == "readable":
        file.write_bytes(old.read_bytes())
        file.chmod(0o644)
    elif change == "directory":
        file.mkdir()
    else:
        file.write_text("previous")
        file.chmod(0o600)
    with pytest.raises(ValueError):
        workflow._save(*pair)
    assert not (folder / "pace.json").exists() and not (folder / "recovery.md").exists()
    if change == "different":
        assert file.read_text() == "previous"


def test_verify_all_pins_around_exactly_one_input_read_and_one_joint_projection(monkeypatch):
    calls = []

    def capture():
        calls.append("read")
        return "defense", "history", "frames", "events"

    def compute(*args, require_defense):
        assert args == ("history", "frames", "events") and require_defense == "defense"
        calls.append("joint")
        return "pace", "recovery"

    monkeypatch.setattr(workflow.previous, "_observations", capture)
    monkeypatch.setattr(workflow, "verify", lambda: calls.append("new"))
    monkeypatch.setattr(workflow.previous, "_chain", lambda: calls.append("prior"))
    monkeypatch.setattr(workflow, "with_pace", compute)
    monkeypatch.setattr(workflow, "_save", lambda *args: calls.append(args))
    workflow.local()
    assert calls == [
        "new",
        "prior",
        "read",
        "joint",
        "new",
        "prior",
        ({"review": "pace"}, {"review": "recovery"}),
    ]

    def fail():
        raise ValueError("drift")

    calls.clear()
    monkeypatch.setattr(workflow.previous, "_chain", fail)
    with pytest.raises(ValueError, match="drift"):
        workflow.local()
    assert calls == ["new"]
    calls.clear()
    monkeypatch.setattr(workflow.previous, "_chain", lambda: fail() if "read" in calls else None)
    with pytest.raises(ValueError, match="drift"):
        workflow.local()
    assert calls == ["new", "read", "joint", "new"]


def test_no_path_or_payload_in_cli_or_private_failure(monkeypatch, capsys):
    main = runpy.run_path(str(SCRIPT))["main"]
    for args in (
        ["--html", "--fixture"],
        ["--fixture", "other"],
        ["--fix"],
        ["--check", "--text"],
        ["--out", "here"],
    ):
        with pytest.raises(SystemExit):
            main(args)
    capsys.readouterr()
    old = logging.root.manager.disable

    def fail():
        print("secret")
        print("secret", file=sys.stderr)
        raise ValueError("secret")

    monkeypatch.setattr(workflow, "local", fail)
    assert main(["--fixture"]) == 1
    output = capsys.readouterr()
    assert not output.out and "未通过" in output.err and "secret" not in output.err
    assert logging.root.manager.disable == old


@pytest.mark.parametrize(
    "mismatch", ["role", "total", "contact", "hit", "activity", "window", "money", "order", "step"]
)
def test_crosscheck_rejects_different_timelines_even_with_same_total_income(pair, mismatch):
    a = pair[0]["review"]
    b = deepcopy(pair[1]["review"])
    team = b["teams"][0]
    c = team["cases"][0]
    r = c["actual"]
    if mismatch == "role":
        team["role"]["gap"] += 1
    elif mismatch == "total":
        team["summary"]["pauses"] += 1
    elif mismatch == "contact":
        c["at"] += 1
    elif mismatch == "hit":
        r["hit"] -= 1
    elif mismatch == "activity":
        r["trace"][2]["activity"] = "battle"
    elif mismatch == "window":
        r["end"] += 1
    elif mismatch == "money":
        r["money"]["items"][0]["lines"][0]["proof"] = "later"
    elif mismatch == "order":
        r["money"]["items"][0]["order"] += 1
    else:
        r["trace"][1]["step"] = 451
    with pytest.raises(ValueError):
        workflow.reconcile(a, b)


def test_registered_source_closure_and_reproducible_public_output(lesson, monkeypatch):
    def forbidden():
        raise AssertionError("Private file access through public command")

    monkeypatch.setattr(workflow.previous, "_observations", forbidden)
    workflow.verify()
    manifest = json.loads((ROOT / workflow.MANIFEST).read_text())
    assert manifest["scope"] == "invented-exercises-only"
    assert manifest["exercise_sha256"] == sha256(json_bytes(lesson)).hexdigest()
    assert manifest["notebook_sha256"] == sha256(notes.notebook(lesson).encode()).hexdigest()
    assert manifest["outputs"] == {
        workflow.PAGE: sha256(report.render(lesson).encode()).hexdigest()
    }
    sources = manifest["source_sha256"]
    assert "learning/exercises/carry-pace.html" in sources
    assert "scripts/review_carry_recovery.py" in sources
    assert all(not p.startswith(("reports/", "data/", "configs/")) for p in sources)
    for path, expected in sources.items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == expected


@pytest.mark.parametrize("arg", ["--html", "--text", None])
def test_registered_cli_in_standard_library_only(lesson, arg):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    result = subprocess.run(
        [sys.executable, "-B", "-S", str(SCRIPT), *([arg] if arg else [])],
        env=env,
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    if arg == "--html":
        assert result.stdout == (ROOT / workflow.PAGE).read_bytes()
    elif arg == "--text":
        assert result.stdout == notes.notebook(lesson).encode()
    else:
        assert result.stdout == json_bytes(lesson)
    assert not result.stderr
