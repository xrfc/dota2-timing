"""Exercise publication, offline time controls, privacy and the one-way reveal."""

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
from dota_items.workflow import carry_pace as workflow
from dota_items.workflow import carry_pace_notes as words
from dota_items.workflow import carry_pace_report as report

ROOT = workflow.ROOT
SCRIPT = ROOT / "scripts/review_carry_pace.py"


@pytest.fixture(scope="module")
def lesson():
    return workflow.public()


def test_registered_lesson_offline_and_reproducible(lesson, monkeypatch):
    def forbidden():
        raise AssertionError("Private input reached by the public command")

    monkeypatch.setattr(workflow, "_observations", forbidden)
    workflow.verify()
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


def test_every_second_and_both_cursors_survive_serialization(lesson):
    page = report.render(lesson)
    model = json.loads(page.split("const model = ", 1)[1].split(";\n", 1)[0])
    assert json_bytes(model) == json_bytes(report.project(lesson))
    assert [team["code"] for team in model["teams"]] == [
        "exercise-a",
        "exercise-b",
        "prior-a",
        "prior-b",
    ]
    for source, team in zip(words.groups(lesson), model["teams"], strict=True):
        original = source[-1]
        track = team["track"]
        if original is None:
            assert track is None and "正补" in team["role"]
            continue
        assert len(track["facts"]) == len(track["frames"]) == len(original["rows"]) == 900
        for r, keys, events in zip(original["rows"], track["frames"], track["facts"], strict=True):
            visible, *plans = [track["views"][i] for i in keys]
            assert visible == words.snapshot(r["view"])
            assert plans == [words.prompt(p) for p in r["pauses"]]
            assert events == [
                r["primary"],
                words.evidence(r),
                r["balance"] == "balanced",
                r["marks"],
            ]
        for key in ("farm", "all"):
            spans = track["clocks"][key]["spans"]
            assert sum(s["elapsed"] for s in spans) == 900
            assert [i for s in spans for i in s["received"]] == list(range(len(track["batches"])))
            for full, short in zip(original["clocks"][key]["spans"], spans, strict=True):
                assert short["budget"] == full["budget"]
                assert short["diagnosis"] == words.diagnosis(full)
                assert short["split"] == words.breakdown(full["audit"])
                assert short["question"] == words.question(full)


def test_blind_question_uses_neither_a_payment_nor_a_future_action(lesson):
    team = lesson["exercise"]["teams"][0]
    timeline = team["timeline"]
    known = report._timeline(timeline)
    changed = deepcopy(timeline)
    s = changed["rows"][60]
    s.update(marks=[], actions={}, primary="creep")
    changed["ledger"]["payments"][-1]["gold"] = 123456
    changed["ledger"]["batches"][-1]["gold"]["other"] = 77777
    changed["total"]["farm"] = 99999
    changed["clocks"]["farm"]["summary"]["review"] = []
    now = report._timeline(changed)
    assert known["views"] == now["views"] and known["frames"] == now["frames"]
    assert known["facts"] != now["facts"] and known["batches"] != now["batches"]
    choice = known["views"][known["frames"][60][-1]]
    assert choice["stage"] == "defense" and choice["origin"] == 660
    assert "13.4 秒" in choice["scene"]
    assert "交 TP 补位" not in choice["scene"] and choice["name"] == "交 TP 补位"
    assert all(
        word not in str(known["views"])
        for word in ("兵线 +", "野怪 +", "其他 +", "已到账", "可核的命中", "跳变与传塔相符")
    )


def test_reading_order_preserves_overlapping_questions_and_different_clocks(lesson):
    a = lesson["exercise"]["teams"][0]["timeline"]
    events = list(words.milestones(a))
    trail = {e["at"]: e for e in events}
    assert len(events) == len(trail) and list(trail) == sorted(trail)
    assert "支援" in str(trail[642]["plans"])
    assert "已过五个完整安静秒" in trail[650]["facts"]
    assert any("野怪" in m for m in trail[658]["receipts"])
    assert "relay" in trail[659]["topics"]
    assert "defense" in trail[660]["topics"] and trail[660]["plans"][0] == "回防 · 交 TP 补位"
    assert "跳变与传塔相符" in trail[665]["facts"]
    assert len(trail[695]["receipts"]) == 2
    assert sum(len(e["receipts"]) for e in events) == len(a["ledger"]["batches"])
    assert "其他 +18" in trail[662]["receipts"][0]
    assert "本人在同批兵旁出手" in trail[670]["facts"]
    notes = words.notebook(lesson)
    assert all(
        phrase in notes
        for phrase in (
            "本人受击 2 秒",
            "重新出手",
            "每秒都能核到线野",
            "同秒分批",
            "窗口边界",
            "五分钟",
            "依次看改道",
            "按全部正向收入",
            "按线野实收",
            "上轮回防练习",
            "转野换区",
            "起点 10:42",
        )
    )


def test_verify_seventh_projection_from_one_existing_capture(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    monkeypatch.setattr(
        workflow.previous, "_observations", lambda: ("prior", "history", "frames", "events")
    )

    def route(*args):
        seen.append(args)
        return {"result": "made up"}

    monkeypatch.setattr(workflow.previous, "from_relay", route)
    output = tmp_path / workflow.previous.OUTPUT / "defense.json"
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
    monkeypatch.setattr(workflow, "review", lambda *, require_defense: seen.append(require_defense))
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
    assert set(p.name for p in mtimes) == {"pace.json", "pace.md", "carry-pace.html"}
    assert "工作区匿名复盘" in (target / "carry-pace.html").read_text()
    workflow._save(data)
    assert all(p.stat().st_mtime_ns == t for p, t in mtimes.items())
    file = target / "pace.md"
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
    file = folder / "pace.md"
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
    assert not (folder / "pace.json").exists() and not (folder / "carry-pace.html").exists()
