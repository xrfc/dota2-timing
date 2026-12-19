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
from dota_items.workflow import carry_defense as workflow
from dota_items.workflow import carry_defense_notes as words
from dota_items.workflow import carry_defense_report as report

ROOT = workflow.ROOT
SCRIPT = ROOT / "scripts/review_carry_defense.py"


@pytest.fixture(scope="module")
def lesson():
    return workflow.public()


def test_registered_lesson_offline_and_reproducible(lesson, monkeypatch):
    def forbidden():
        raise AssertionError("Private input reached by the public command")

    monkeypatch.setattr(workflow, "_observations", forbidden)
    workflow.verify()
    data = report.project(lesson)
    assert len(data["cases"]) == 14
    assert len({c["id"] for c in data["cases"]}) == 14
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
    lookup = {k: model.pop(k) for k in ("facts", "answers", "trials", "later")}

    def resolve(key, row):
        return {k: lookup[key][n] for k, n in row.items()}

    seconds = variants = 0
    ids = {c["id"] for c in model["cases"]}
    for c in model["cases"]:
        assert all(p["id"] in ids and p["id"] != c["id"] for p in c["pairs"])
        for p in c["prompts"]:
            p["facts"] = resolve("facts", p["facts"])
            assert "reveal" not in p["facts"] and "first" not in p["facts"]
            answers = resolve("answers", lookup["trials"][p["trials"]])
            options = []
            p["trials"] = {}
            for k, option in answers.items():
                if option not in options:
                    options.append(option)
                p["trials"][k] = options.index(option)
            p["answers"] = options
            seconds += 1
            variants += len(p["trials"])
        c["reveal"]["next"] = [resolve("later", item) for item in c["reveal"]["next"]]

    def normalize(m):
        # Canonical JSON sorts the trial keys. Interning order is not evidence.
        for c in m["cases"]:
            for p in c["prompts"]:
                options = p.pop("answers")
                p["trials"] = {k: options[j] for k, j in p["trials"].items()}
        return json_bytes(m)

    assert normalize(model) == normalize(report.project(lesson))
    assert (seconds, variants) == (187, 8976)
    assert not any(
        k in str(lookup["facts"]) for k in ("首批", "收入", "实际用时", "已入账", "跳变后")
    )


def test_prior_scenarios_are_visible_even_without_a_defense_decision(lesson):
    a, b = lesson["exercise"]["teams"]
    assert "14 次回防比较" in words.summary(a, "甲") and "正补差距" in words.summary(b, "乙")
    prior = lesson["prior"]["teams"][0]
    assert not prior["cases"] and len(words.coverage(prior)) == 14
    assert "上轮分线练习" in words.notebook(lesson)
    local = {"review": lesson["prior"]}
    assert "请勿外传" in report.render(local, local=True)
    assert not report.project(local)["cases"]
    assert not any(c["pairs"] for c in report.project({"review": lesson["exercise"]})["cases"])


def test_whole_story_and_fresh_receipt_cursor(lesson):
    start, cover, trade, farm, *rest = lesson["exercise"]["teams"][0]["cases"]
    data = words.story(start)
    assert "轨迹与传塔相符" in data["cast"] and "11:05" in data["cast"]
    assert "兵线 +43、兵线 +32" in data["after"]
    assert "其他收入 +18" in data["next"][0]["first"]
    assert "兵线 +43" in data["next"][3]["first"]
    assert "约 6.5 秒，实际用时 7 秒" in data["next"][0]["compare"][0]
    assert not data["next"][1]["compare"]
    assert "12:10" in words.following(cover, 0)["compare"][0]
    assert "野区 +35" in words.following(cover, 4)["earned"]
    assert "13:03" in words.following(trade, 0)["opposite"]
    assert "14:03" in words.following(farm, 0)["farm"]
    assert "无法区分取消" in words.story(rest[4])["cast"]
    assert "塔 2" in words.conclusion(rest[0]["pauses"][0]["decision"])
    assert "3 秒读条" in "".join(words.variants(rest[2]["pauses"][0]))
    changed = deepcopy(cover)
    changed["actual"]["later"][0]["at"] += 1
    with pytest.raises(ValueError, match="Mismatched"):
        words.following(changed, 0)


def test_verify_sixth_projection_from_one_existing_capture(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    monkeypatch.setattr(
        workflow.previous, "_observations", lambda: ("prior", "history", "frames", "events")
    )

    def route(*args):
        seen.append(args)
        return {"result": "made up"}

    monkeypatch.setattr(workflow.previous, "from_routes", route)
    output = tmp_path / workflow.previous.OUTPUT / "relay.json"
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
    monkeypatch.setattr(workflow, "from_relay", lambda marker: seen.append(marker))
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
    assert set(p.name for p in mtimes) == {"defense.json", "defense.md", "carry-defense.html"}
    assert "工作区匿名复盘" in (target / "carry-defense.html").read_text()
    workflow._save(data)
    assert all(p.stat().st_mtime_ns == t for p, t in mtimes.items())
    file = target / "defense.md"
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
    file = folder / "defense.md"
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
    assert not (folder / "defense.json").exists() and not (folder / "carry-defense.html").exists()


def test_second_pin_preserves_the_original_material_and_changes_only_two_sources():
    original = ROOT / "docs/acceptance/carry-defense-20261219-001.json"
    current = ROOT / workflow.MANIFEST
    assert current.name == "carry-defense-20261219-002.json"
    raw = original.read_bytes()
    assert (
        sha256(raw).hexdigest()
        == "6d97db4d4c7f35a021df8cb7f7f86b03c496610f0847cf86df3fb926af2eaf57"
    )
    a, b = json.loads(raw), json.loads(current.read_bytes())
    old, new = a.pop("source_sha256"), b.pop("source_sha256")
    assert a == b and old.keys() == new.keys()
    assert {key for key in old if old[key] != new[key]} == {
        "scripts/review_carry_defense.py",
        "src/dota_items/workflow/carry_defense.py",
    }
