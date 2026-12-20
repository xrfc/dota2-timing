"""Verify scope, classroom handoff and every projected time before rendering."""

import json
import re
import subprocess
import sys
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256

import pytest
from carry_focus_lab import SOURCES, classroom, pair, result

from dota_items.storage import json_bytes
from dota_items.workflow import carry_focus as w
from dota_items.workflow import carry_focus_notes as notes
from dota_items.workflow import carry_focus_report as report

ROOT = w.ROOT


@pytest.mark.parametrize("source", SOURCES)
def test_each_second_its_primary_activity_and_every_positive_packet_are_reachable(source):
    model = notes.project({"review": result(source)}, True)
    t = model["teams"][0]
    timeline = pair(source)[0]["teams"][0]["timeline"]
    series = t["series"]
    assert sum(n for _, _, n in series["legend"]) == 900
    assert [label for a, b, _, label, _ in series["runs"] for _ in range(a, b)] == [
        notes.pace.ACT[r["primary"]] for r in timeline["rows"]
    ]
    assert [v for s in range(600, 1500) for v in series["cash"].get(str(s), [])] == [
        f"第 {b['batch']} 批 " + notes.pace.amount(b["gold"]) for b in timeline["ledger"]["batches"]
    ]
    assert len(t["audit"]["contacts"]) == len(pair(source)[1]["teams"][0]["cases"])
    assert [c["pause"]["time"] for c in t["cards"]] == sorted(
        c["pause"]["time"] for c in t["cards"]
    )
    assert model["teams"][1]["cards"] == [] and model["teams"][1]["series"] is None
    for card in t["cards"]:
        pause, r = card["pause"], card["result"]
        assert r["frames"][0]["at"] == pause["time"]
        assert r["links"][0]["href"] == "carry-pace.html#review-a-" + str(pause["time"])
        assert r["hint"] and r["lesson"] and card["advice"]["change"]
        assert r["route"] and all(
            event["at"] in {frame["at"] for frame in r["frames"]} for event in r["route"]
        )
    assert "工作区匿名复盘" in w.notebook({"review": result(source)}, local=True)


def test_public_links_can_never_stitch_different_classroom_lessons():
    assert not notes.project(classroom())["overview"]
    assert notes.project({"review": result()}, True)["overview"]
    pace, _, recovery, _ = notes.project(classroom())["teams"]
    assert pace["series"]["href"] == "carry-pace.html#exercise-a-"
    assert recovery["series"]["href"] is None
    assert [a["href"] for a in pace["cards"][0]["result"]["links"]] == [
        "carry-pace.html#exercise-a-642",
        "carry-recovery.html#prior-a-644-650",
    ]
    assert all(
        a["href"].startswith("carry-recovery.html#exercise-a-")
        for c in recovery["cards"]
        for a in c["result"]["links"]
    )
    assert [r["href"] for r in pace["audit"]["contacts"]] == [
        "carry-recovery.html#prior-a-" + str(c["at"]) for c in pair()[1]["teams"][0]["cases"]
    ]
    assert any("前三处" in r["text"] for r in recovery["audit"]["contacts"])
    assert any("没有单独" in r["text"] for r in recovery["audit"]["contacts"])


def test_conditional_rechecks_explain_when_to_change_direction():
    data = notes.project(classroom())
    pace, _, recovery, _ = data["teams"]
    tp, retreat = pace["cards"][1:]
    assert "到接线点" in tp["result"]["lesson"]
    assert "11:05" in tp["result"]["lesson"] and "11:10" in tp["result"]["summary"]
    assert "撤退信号" in retreat["result"]["lesson"]
    free, cover, deadline = recovery["cards"]
    assert "5 秒" in free["result"]["lesson"]
    assert "队友" in cover["result"]["lesson"] and "省掉" in cover["result"]["lesson"]
    assert "14:37" in deadline["result"]["lesson"]
    assert [t["margin"] for t in deadline["advice"]["trials"]] == [
        "预计余 2 秒",
        "刚好赶上",
        "预计余 1.6 秒",
        "预计晚 0.4 秒",
    ]


@pytest.mark.parametrize("method", [notes.notebook, report.render])
def test_exercise_and_review_scope_cannot_be_combined(method):
    with pytest.raises(ValueError):
        method(classroom(), local=True)
    with pytest.raises(ValueError):
        method({"review": result()})
    with pytest.raises(ValueError):
        method(dict(**classroom(), review=result()))
    for body in (method(classroom()), method({"review": result()}, local=True)):
        assert not any(
            mark in body
            for mark in (
                "fake-",
                "npc_dota",
                "entity_serial",
                "player_slot",
                "hero_name",
                "fixture.dem",
                "attacker_name",
                "account_id",
                "reports/",
                "/workspace/",
            )
        )


def test_standalone_page_bound_to_the_exact_script_style_and_projected_payload():
    html = report.render(classroom())
    for tag in ("style", "script"):
        body = re.findall(rf"<{tag}>(.*?)</{tag}>", html, re.S)
        assert len(body) == 1
        digest = b64encode(sha256(body[0].encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in html
    data = json.loads(body[0].split("const model = ", 1)[1].split(";\n", 1)[0])
    assert data == notes.project(classroom())
    assert "default-src 'none'" in html
    assert all(v not in html for v in ("localStorage", "fetch(", ".innerHTML", "<iframe", "eval("))
    assert "no-referrer" in html


def test_literal_html_in_a_projected_value_cannot_escape_script():
    data = deepcopy(classroom())
    label = "</script><img src=x onerror=alert(1)>"
    data["pace"]["teams"][0]["report"]["picks"][0]["question"]["scene"]["line"] = label
    html = report.render(data)
    assert label not in html and html.count("</script>") == 1


def test_registered_publication_derives_exercises_only(monkeypatch):
    def forbidden(*args):
        pytest.fail("No private input allowed")

    monkeypatch.setattr(w, "_read_pair", forbidden)
    monkeypatch.setattr(w.carry_pace, "_observations", forbidden)
    monkeypatch.setattr(w, "local", forbidden)
    w.verify()
    manifest = json.loads((ROOT / w.MANIFEST).read_bytes())
    assert manifest["scope"] == "invented-exercises-only"
    assert manifest["exercise_sha256"] == sha256(json_bytes(classroom())).hexdigest()
    assert manifest["notebook_sha256"] == sha256(w.notebook(classroom()).encode()).hexdigest()
    assert manifest["outputs"] == {w.PAGE: sha256(w.render(classroom()).encode()).hexdigest()}
    deps = manifest["source_sha256"]
    assert all(
        path in deps
        for path in (
            "src/dota_items/data/carry_focus.py",
            "learning/assets/carry-focus.js",
            "src/dota_items/workflow/carry_focus_notes.py",
            "learning/assets/carry-focus.css",
            "scripts/review_carry_focus.py",
            w.carry_recovery.PAGE,
            w.carry_pace.PAGE,
        )
    )
    assert not any(path.startswith(("data/", "reports/")) for path in deps)


@pytest.mark.parametrize("flags", [[], ["--text"], ["--html"]])
def test_registered_public_cli_uses_standard_library_only(flags):
    result = subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_carry_focus.py", *flags],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    expected = (
        w.notebook(classroom()).encode()
        if flags == ["--text"]
        else (ROOT / w.PAGE).read_bytes()
        if flags == ["--html"]
        else json_bytes(classroom())
    )
    assert result.stdout == expected and not result.stderr
