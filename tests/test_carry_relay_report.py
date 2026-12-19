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
from dota_items.workflow import carry_relay as workflow
from dota_items.workflow import carry_relay_notes as words
from dota_items.workflow import carry_relay_report as report

ROOT = workflow.ROOT
SCRIPT = ROOT / "scripts/review_carry_relay.py"


@pytest.fixture(scope="module")
def lesson():
    return workflow.public()


def test_registered_lesson_offline_and_reproducible(lesson, monkeypatch):
    def forbidden():
        raise AssertionError("Private input reached by the public command")

    monkeypatch.setattr(workflow, "_observations", forbidden)
    workflow.verify()
    data = report.project(lesson)
    assert len(data["cases"]) == 24
    assert len({c["id"] for c in data["cases"]}) == 24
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
    lookup = {k: model.pop(k) for k in ("facts", "clocks", "answers", "trials", "later")}

    def resolve(key, row):
        return {k: lookup[key][n] for k, n in row.items()}

    seconds = variants = 0
    ids = {c["id"] for c in model["cases"]}
    for c in model["cases"]:
        assert all(p["id"] in ids and p["id"] != c["id"] for p in c["pairs"])
        for p in c["prompts"]:
            p["facts"] = resolve("facts", p["facts"])
            assert "reveal" not in p["facts"] and "first" not in p["facts"]
            p["clocks"] = lookup["clocks"][p["clocks"]]
            p["trials"] = resolve("answers", lookup["trials"][p["trials"]])
            seconds += 1
            variants += len(p["trials"])
        c["reveal"]["next"] = [resolve("later", item) for item in c["reveal"]["next"]]
    assert json_bytes(model) == json_bytes(report.project(lesson))
    assert (seconds, variants) == (679, 19012)
    assert not any(
        k in str(lookup["facts"]) for k in ("首批", "收入", "未核到出手", "已入账", "11:22")
    )


def test_practice_reuse_does_not_manufacture_a_tower_eta(lesson):
    a, b = lesson["exercise"]["teams"]
    assert a["summary"]["timed"] == 297 and a["summary"]["all_three"] == 3
    assert "正补差距" in words.summary(b, "乙")
    prior = lesson["prior"]["teams"][0]
    assert prior["summary"]["timed"] == 0 and prior["summary"]["linked"] == 10
    assert "10 个换区起点" in words.summary(prior, "甲")
    assert "进塔时间" in words.notebook(lesson)
    assert not any(c["pairs"] for c in report.project({"review": lesson["exercise"]})["cases"])


def test_time_changes_receipt_boundary_without_rewriting_totals(lesson):
    a, _, covered, turned, _, late, *_ = lesson["exercise"]["teams"][0]["cases"]
    start = words.following(a, 0)
    assert "其他收入 +17" in start["first"] and "野区 +26、野区 +15" in start["earned"]
    assert "3 秒后" in start["window"] and "余 2.2 秒" in start["window"]
    assert "野区 +31" in words.following(a, 3)["earned"]
    assert "兵线 +43" in words.following(a, 6)["first"]
    assert words.story(a)["total"] == "野区 +72 · 兵线 +77"
    assert words.story(covered)["total"] == "野区 +57 · 兵线 +0"
    assert "13:16" in words.following(covered, 0)["handoff"]
    assert "正在远离" in words.following(turned, 0)["window"]
    assert "未核到" in words.following(turned, 0)["handoff"]
    assert (
        "16:08" in words.following(late, 0)["window"]
        and "差 4.8 秒" in words.following(late, 0)["window"]
    )
    assert "净掉 9 个百分点" in "".join(words.following(late, 0)["wave"])
    assert words.changes(turned)[1]["at"] == 841
    assert "若交接落空" in words.notebook(lesson)
    assert (
        report._prompt(covered["pauses"][0])["trials"]
        == report._prompt(turned["pauses"][0])["trials"]
    )
    changed = deepcopy(a)
    changed["actual"]["later"][0]["at"] += 1
    with pytest.raises(ValueError, match="Mismatched"):
        words.following(changed, 0)


def test_verify_fifth_projection_from_one_existing_capture(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    monkeypatch.setattr(
        workflow.previous, "_observations", lambda: ("prior", "history", "frames", "events")
    )

    def route(*args):
        seen.append(args)
        return {"result": "made up"}

    monkeypatch.setattr(workflow.previous, "with_map", route)
    output = tmp_path / workflow.previous.OUTPUT / "routes.json"
    output.parent.mkdir(parents=True)
    output.write_bytes(json_bytes({"review": {"result": "made up"}}))
    assert workflow._observations() == ({"result": "made up"}, "history", "frames", "events")
    assert seen == [("prior", "history", "frames", "events")]
    output.write_bytes(output.read_bytes() + b" ")
    with pytest.raises(ValueError, match="prior review changed"):
        workflow._observations()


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
    monkeypatch.setattr(workflow, "from_routes", lambda marker: seen.append(marker))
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
    data = {"review": lesson["exercise"]}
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
    assert set(p.name for p in mtimes) == {"relay.json", "relay.md", "carry-relay.html"}
    assert "工作区匿名复盘" in (target / "carry-relay.html").read_text()
    workflow._save(data)
    assert all(p.stat().st_mtime_ns == t for p, t in mtimes.items())
    file = target / "relay.md"
    file.write_text("preserve")
    with pytest.raises(ValueError):
        workflow._save(data)
    assert file.read_text() == "preserve"


@pytest.mark.parametrize("change", ["shared", "symlink", "hardlink", "file"])
def test_no_private_release_with_unsafe_destination(lesson, monkeypatch, tmp_path, change):
    data = {"review": lesson["prior"]}
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.OUTPUT
    folder.mkdir(parents=True, mode=0o700)
    existing = tmp_path / "unrelated"
    existing.write_text(words.notebook(data, local=True))
    existing.chmod(0o600)
    file = folder / "relay.md"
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
    assert not (folder / "relay.json").exists() and not (folder / "carry-relay.html").exists()
