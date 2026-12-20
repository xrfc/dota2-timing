"""Exercise publication, a separate private label and the one-way reveal."""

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
from dota_items.workflow import carry_routes as workflow
from dota_items.workflow import carry_routes_notes as words
from dota_items.workflow import carry_routes_report as report

ROOT = workflow.ROOT
SCRIPT = ROOT / "scripts/review_carry_routes.py"


@pytest.fixture(scope="module")
def lesson():
    return workflow.public()


def test_registered_lesson_offline_and_reproducible(lesson, monkeypatch):
    def forbidden():
        raise AssertionError("Private input reached by the public command")

    monkeypatch.setattr(workflow, "_observations", forbidden)
    workflow.verify()
    data = report.project(lesson)
    assert len(data["cases"]) == 16
    assert len({c["id"] for c in data["cases"]}) == 16
    page = report.render(lesson)
    assert "独立构造练习" in page and "工作区匿名" not in page
    assert "default-src 'none'" in page and "unsafe-" not in page
    for tag in ("script", "style"):
        (block,) = re.findall(f"<{tag}>(.*?)</{tag}>", page, re.S)
        expected = b64encode(sha256(block.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{expected}'" in page
    for token in (
        "fetch(",
        ".innerHTML",
        "localStorage",
        "XMLHttpRequest",
        "<script src",
        "fake-",
        "npc_dota",
        "entity_index",
        "player_slot",
        "account_id",
        "reports/",
    ):
        assert token not in page
    manifest = json.loads((ROOT / workflow.MANIFEST).read_text())
    assert manifest["scope"] == "invented-exercises-only"
    assert manifest["exercise_sha256"] == sha256(json_bytes(lesson)).hexdigest()
    assert manifest["notebook_sha256"] == sha256(words.notebook(lesson).encode()).hexdigest()
    assert not any(k.startswith(("reports/", "data/")) for k in manifest["source_sha256"])


def test_every_inline_pause_and_payment_survives_deduplication(lesson):
    html = report.render(lesson)
    model = json.loads(html.split("const model = ", 1)[1].split(";\n", 1)[0])
    blind = model.pop("table")
    later = model.pop("later")
    for c in model["cases"]:
        for p in c["prompts"]:
            for k in ("status", "cards"):
                p[k] = [blind[i] for i in p[k]]
            for k in ("allowed", "variants"):
                p[k] = blind[p[k]]
        c["reveal"]["next"] = [later[i] for i in c["reveal"]["next"]]
    assert json_bytes(model) == json_bytes(report.project(lesson))
    assert all("首批入账" not in str(row) and "收款 +" not in str(row) for row in blind)


def test_visibility_is_not_an_opportunity_to_choose_all_three(lesson):
    for book in lesson.values():
        for team in book["teams"]:
            s = team["summary"]
            assert s["seconds"] >= s["visible"] >= s["nearby"] >= s["unblocked"] >= s["comparable"]
            assert s["comparable"] >= s["initial_comparable"]
    team = lesson["forks"]["teams"][0]
    s = team["summary"]
    assert s["visible"] > s["comparable"] >= s["initial_comparable"] >= 3
    assert f"{s['nearby']} 次都在 1800 内" in words.side_summary(team, "甲")


def test_reveal_changes_receipt_boundary_without_rewriting_totals(lesson):
    f = lesson["forks"]["teams"][0]["cases"][0]
    before = words.following(f, f["at"])
    middle = words.following(f, f["at"] + 13)
    assert "其他收入 +38" in before["first"] and "野区 +27" in before["strict"]
    assert "野区 +36" in middle["first"] == middle["strict"]
    assert "野区 +63" in words.story(f)["total"]
    now = deepcopy(f)
    now["actual"]["money"]["rows"][1]["damage"] = f["at"] + 1
    assert "野区 +36" in words.following(now, f["at"] + 2)["strict"]
    first = report.prompt(f["pauses"][0])
    assert not (
        {"actual", "money", "opening", "first", "reveal", "stop", "check", "steps"} & first.keys()
    )
    assert "11:27" not in str(first)
    assert "只" in words.notebook(lesson) and "晚 1 秒" in words.notebook(lesson)


@pytest.mark.parametrize("arg", ["--html", "--text", None])
def test_pure_standard_library_public_reader(lesson, arg):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    value = subprocess.run(
        [sys.executable, "-B", "-S", str(SCRIPT), *([arg] if arg else [])],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
    )
    if arg == "--html":
        assert value.stdout == (ROOT / workflow.PAGE).read_bytes()
    elif arg == "--text":
        assert value.stdout == words.notebook(lesson).encode()
    else:
        assert value.stdout == json_bytes(lesson)
    assert not value.stderr


def test_no_output_argument_or_private_failure_text(monkeypatch, capsys):
    main = runpy.run_path(str(SCRIPT))["main"]
    for args in (
        ["--html", "--fixture"],
        ["--fixture", "outside"],
        ["--fix"],
        ["--text", "--check"],
    ):
        with pytest.raises(SystemExit):
            main(args)
    capsys.readouterr()

    def fail():
        print("private-detail")
        print("private-detail", file=sys.stderr)
        raise ValueError("private-detail")

    old = logging.root.manager.disable
    monkeypatch.setattr(workflow, "local", fail)
    assert main(["--fixture"]) == 1
    out = capsys.readouterr()
    assert not out.out and "private-detail" not in out.err and "未通过" in out.err
    assert logging.root.manager.disable == old


def test_prior_and_new_pins_checked_before_and_after_read(monkeypatch):
    seen = []
    monkeypatch.setattr(workflow, "verify", lambda: seen.append("new"))
    monkeypatch.setattr(workflow.previous, "_chain", lambda: seen.append("old"))
    monkeypatch.setattr(workflow, "_observations", lambda: ("verified",))
    monkeypatch.setattr(workflow, "with_map", lambda marker: seen.append(marker))
    monkeypatch.setattr(workflow, "_save", lambda data: seen.append("write"))
    workflow.local()
    assert seen == ["new", "old", "verified", "new", "old", "write"]
    seen.clear()

    def changed():
        raise ValueError("old changed")

    monkeypatch.setattr(workflow.previous, "_chain", changed)
    with pytest.raises(ValueError, match="old changed"):
        workflow.local()
    assert seen == ["new"]


def test_private_release_confined_idempotent_and_not_relabelled(lesson, monkeypatch, tmp_path):
    data = {"review": lesson["forks"]}
    with pytest.raises(ValueError):
        words.notebook(data)
    with pytest.raises(ValueError):
        report.render(data)
    with pytest.raises(ValueError):
        report.render(lesson, local=True)
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    workflow._save(data)
    target = tmp_path / workflow.OUTPUT
    assert not target.stat().st_mode & 0o077
    mtimes = {p: p.stat().st_mtime_ns for p in target.iterdir()}
    assert not any(p.stat().st_mode & 0o077 for p in mtimes)
    assert set(p.name for p in mtimes) == {"routes.json", "routes.md", "carry-routes.html"}
    assert "工作区匿名复盘" in (target / "carry-routes.html").read_text()
    workflow._save(data)
    assert all(p.stat().st_mtime_ns == t for p, t in mtimes.items())
    file = target / "routes.md"
    file.write_text("preserve")
    with pytest.raises(ValueError):
        workflow._save(data)
    assert file.read_text() == "preserve"


@pytest.mark.parametrize("change", ["shared", "symlink", "hardlink", "file"])
def test_no_private_release_with_unsafe_destination(lesson, monkeypatch, tmp_path, change):
    data = {"review": lesson["practice"]}
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.OUTPUT
    folder.mkdir(parents=True, mode=0o700)
    existing = tmp_path / "unrelated"
    existing.write_text(words.notebook(data, local=True))
    existing.chmod(0o600)
    file = folder / "routes.md"
    if change == "shared":
        folder.chmod(0o755)
    elif change == "symlink":
        file.symlink_to(existing)
    elif change == "hardlink":
        file.hardlink_to(existing)
    else:
        file.write_text(existing.read_text())
        file.chmod(0o644)
    with pytest.raises(ValueError):
        workflow._save(data)
    assert not (folder / "routes.json").exists() and not (folder / "carry-routes.html").exists()
