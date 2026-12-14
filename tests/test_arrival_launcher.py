"""The Windows launcher must recognize the map payload actually served at every port."""

import hashlib
import re
from pathlib import Path

from dota_items.workflow.carry_map_views import VIEWS

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts/open_attack_arrival.cmd"
ASSETS = ROOT / "src/dota_items/workflow"


def test_launcher_checks_the_script_used_by_each_map_and_the_revised_entry():
    script = LAUNCHER.read_text(encoding="ascii")
    rows = re.findall(
        r"(?m)^call :open_service (\d+) (\w+) ([0-9a-f]{64})\nif errorlevel 1 goto :failed$",
        script,
    )
    assert [(port, name) for port, name, _ in rows] == [
        ("18780", "arrival"),
        ("18778", "swing"),
        ("18776", "whole"),
        ("18774", "single"),
        ("18772", "trade"),
    ]
    assert len({digest for _, _, digest in rows}) == 5
    options = re.findall(
        r'(?m)^if "%~2"=="(\w+)" set "(expected_script|expected_html|review_script)=([^"]+)"$',
        script,
    )
    assert len(options) == 8
    assert 'set "review_script=app.js"' in script and 'set "expected_html="' in script
    assert "if not defined expected_script exit /b 1" in script
    for _, name, _ in rows:
        checks = {key: value for layer, key, value in options if layer == name}
        entry = checks.get("review_script", "app.js")
        if name in VIEWS:
            folder = VIEWS[name].folder
            assert checks["expected_script"] == VIEWS[name].current
            assert checks["expected_script"] != VIEWS[name].original
        else:
            folders = {"single": "lane_assessment_ui", "trade": "lane_trade_ui"}
            folder = ASSETS / folders[name]
        page = ASSETS / "attack_arrival_ui" if name == "arrival" else folder
        html = (page / "index.html").read_bytes()
        assert re.findall(rb'<script [^>]*src="/?([^"]+)"', html) == [entry.encode("ascii")]
        assert (
            checks["expected_script"] == hashlib.sha256((folder / entry).read_bytes()).hexdigest()
        )
        if name in ("swing", "arrival"):
            assert (
                checks["expected_html"] == VIEWS[name].html[1] == hashlib.sha256(html).hexdigest()
            )
            assert checks["expected_html"] != VIEWS[name].html[0]
            assert "死亡窗口".encode() not in html
        else:
            assert "expected_html" not in checks


def test_only_catalog_connection_failure_allows_a_new_instance_or_retry():
    script = LAUNCHER.read_text(encoding="ascii")
    assert (
        "ComputeHash($r.RawContentStream)" in script and "$r.RawContentStream.Position=0" in script
    )
    assert "-MaximumRedirection 0" in script and "$r.StatusCode -ne 200" in script
    assert (
        "Confirm-MapAsset '/catalog.json' '%expected_catalog%'; "
        "Confirm-MapAsset '/%review_script%' '%expected_script%'; "
        "if ('%expected_html%') { Confirm-MapAsset '/' '%expected_html%' }; exit 0"
    ) in script
    assert script.count("exit 10") == 1
    assert (
        "if ($asset -eq '/catalog.json' -and "
        "$_.Exception.Status -eq [Net.WebExceptionStatus]::ConnectFailure) { exit 10 }"
    ) in script
    assert (
        'set "probe_status=%errorlevel%"\n'
        'if "%probe_status%"=="0" exit /b 0\n'
        'if "%probe_status%"=="10" exit /b 1\n'
        "exit /b 2"
    ) in script
    assert "Outdated or unexpected map UI" in script and "Wrong map catalog" in script
    assert not re.search(r"(?i)taskkill|stop-process|--shutdown|--terminate", script)
    startup, wait = script.split('start "" /min ')
    for block in (startup, wait):
        assert re.search(
            r"call :is_ready\n *if errorlevel 2 exit /b 1\n *if not errorlevel 1 exit /b 0",
            block,
        )
    assert 'if /i "%~1"=="--check" exit /b 0\nstart "" "http://127.0.0.1:18780/"' in script
    assert 'if /i not "%~1"=="--check" pause' in script
