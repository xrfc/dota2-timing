"""Offline macro pages must keep public counts separate from private replay checks."""

import os
import re
import subprocess
import sys
from base64 import b64encode
from hashlib import sha256

import pytest
from test_carry_macro import _frames, _lane

from dota_items.data.carry_macro import review
from dota_items.workflow import carry_macro as workflow
from dota_items.workflow.carry_macro_report import render

ROOT = workflow.ROOT


def _cli(*args):
    return subprocess.check_output(
        [sys.executable, "-B", "-S", "scripts/review_carry_macro.py", *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        timeout=30,
    )


def test_public_page_reproduces_without_gem_or_third_party_imports():
    html = _cli("--html")
    assert html == (ROOT / workflow.PAGE).read_bytes()
    assert "开发组" in html.decode() and "单场" not in html.decode()
    assert "再收一波" in html.decode() and "马上支援" in html.decode()
    assert "已复核 6 份公开输入" in _cli("--check").decode()
    assert _cli() == (ROOT / workflow.RELEASE / "coverage.json").read_bytes()


def test_single_page_emits_only_anonymous_totals():
    frames = _frames()
    _lane(frames, 600)
    single = review(frames, [])
    single["private"] = "</main><script>secret</script>"
    html = render(workflow.public(), single)
    assert "队友遇袭" in html and "开局分路史" in html and "20 秒" in html
    for value in ("secret", "fake-", "entity_index", "match_id", "<script", "http:", "https:"):
        assert value not in html
    (css,) = re.findall("<style>(.*?)</style>", html, re.S)
    digest = b64encode(sha256(css.encode()).digest()).decode()
    assert f"style-src 'sha256-{digest}'" in html and "default-src 'none'" in html
    anchors = re.findall('href="#(.*?)"', html)
    assert len(anchors) == len(set(anchors)) == 8
    assert all(html.count(f'id="{k}"') == 1 for k in anchors)
    single["support"]["candidates"]["outside"] = "<script>untrusted</script>"
    with pytest.raises(ValueError, match="count"):
        render(workflow.public(), single)


def test_replay_page_keeps_missing_sequences_separate_from_zero():
    fs = _frames()
    _lane(fs, 600)
    local = review(fs, [])
    data = workflow.public()
    assert "没有符合连续跟踪" in render(data, local)
    support = local["support"]
    support["together"]["resource_at_signal"] = 1
    with pytest.raises(ValueError, match="one ordering"):
        render(data, local)
    support["resource_order"]["payment_only"] = 1
    assert "不能比较谁先发生" in render(data, local)
    support["resource_order"] = {"same_second": 1}
    assert "同秒发生时保留先后未知" in render(data, local)
    local["lane_contact"]["after_six"]["stay_lane_30"]["first_hero"] = 1
    with pytest.raises(ValueError, match="first activity"):
        render(data, local)
    local["schema"] = "carry-macro-replay/1"
    with pytest.raises(ValueError, match="version"):
        render(data, local)


def test_delivery_check_refuses_replaced_page_or_manifest(monkeypatch):
    public = workflow.public()
    real_read = workflow.read_source_bytes
    for target in (workflow.PAGE, workflow.MANIFEST):

        def changed(path, *, name=target):
            return real_read(path) + (b" " if path == ROOT / name else b"")

        monkeypatch.setattr(workflow, "read_source_bytes", changed)
        with pytest.raises(ValueError, match="source identity"):
            workflow.verify(public)
