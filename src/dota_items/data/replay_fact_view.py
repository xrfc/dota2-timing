"""Render an offline, whitelisted observation view; grant no gameplay capabilities.

Assets are explicit arguments so the publisher can pin every producer input. The
embedded payload is a display projection, never the original replay document.
"""

import base64
import hashlib
import html
import json
import math
import re

_NUMBERS = (
    "hp",
    "max_hp",
    "mana",
    "max_mana",
    "level",
    "life_state",
    "reliable_gold",
    "unreliable_gold",
    "cash_balance",
)
_MISSING = (*_NUMBERS, "pos", "items", "item.name")
_QUALITY_COUNTS = ("adapter_issue_count", "state_excluded_rows", "extras_excluded_rows")


def _number(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Invalid display number")
    return value


def _text(value):
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("Invalid display text")
    return value


def _counts(value, keys):
    value = value or {}
    return {key: _number(value[key]) for key in keys if key in value}


def _reference(value):
    if value is None:
        return None
    pointer = value.get("pointer")
    if (
        value.get("role") != "state"
        or not isinstance(pointer, str)
        or not re.fullmatch(r"/heroes/\d+(?:/(?:level|life_state|items))?", pointer)
    ):
        raise ValueError("Invalid display source reference")
    return {
        "role": "state",
        "data_row_index": _number(value.get("data_row_index")),
        "t": _number(value.get("t")),
        "pointer": pointer,
    }


def _items(value):
    if value is None:
        return None
    # Only numeric engine slots are display data; unknown keys never reach HTML.
    return {str(slot): _text(value[str(slot)]) for slot in range(17) if str(slot) in value}


def _event(value, field):
    convert = _items if field == "item_changes" else _number
    return {
        "t": _number(value.get("t")),
        "previous_t": _number(value.get("previous_t")),
        "from": convert(value.get("from")),
        "to": convert(value.get("to")),
        "source_refs": [_reference(ref) for ref in value.get("source_refs", [])],
    }


def _hero(value):
    return {
        "player_id": _number(value.get("player_id")),
        "hero": _text(value.get("hero")),
        "team": _number(value.get("team")),
        "missing_fields": _counts(value.get("missing_fields"), _MISSING),
        "negative_fields": _counts(value.get("negative_fields"), _NUMBERS),
        "checkpoints": [
            {
                **{key: _number(point.get(key)) for key in ("t", *_NUMBERS)},
                "items": _items(point.get("items")),
                "source_ref": _reference(point.get("source_ref")),
            }
            for point in value.get("checkpoints", [])
        ],
        **{
            field: [_event(event, field) for event in value.get(field, [])]
            for field in ("level_changes", "life_state_changes", "item_changes")
        },
    }


def _provenance(value):
    if not value:
        return None
    manifest = value.get("manifest") or {}
    producer = value.get("producer") or {}
    return {
        "manifest": {key: _text(manifest.get(key)) for key in ("path", "sha256")},
        "sources": [
            {key: _text(source.get(key)) for key in ("role", "path", "sha256")}
            for source in value.get("sources", [])
            if source.get("role") in ("state", "extras")
        ],
        "producer": {
            key: _text(producer.get(key))
            for key in ("schema", "parser_schema", "compat_manifest_sha256")
        },
        "integrity_and_quality_verified": value.get("integrity_and_quality_verified") is True,
        "source_kind": _text(value.get("source_kind")),
    }


def _display_document(doc):
    if (
        doc.get("schema") != "replay-facts/1"
        or doc.get("purpose") != "engineering_fact_review"
        or doc.get("omniscient") is not True
        or any(
            doc.get(key) is not False
            for key in (
                "observer_safe",
                "training_allowed",
                "action_advice_allowed",
                "scoring_allowed",
            )
        )
    ):
        raise ValueError("Replay fact display requires closed capabilities and omniscient scope")
    coverage = doc.get("coverage") or {}
    diagnostics = doc.get("diagnostics") or {}
    quality = diagnostics.get("quality_summary") or {}
    return {
        "schema": "replay-facts/1",
        **{
            key: _number(doc.get(key))
            for key in (
                "match_id",
                "game_build",
                "duration",
                "checkpoint_seconds",
            )
        },
        "patch": _text(doc.get("patch")),
        "coverage": {
            **_counts(
                coverage, ("expected_rows", "state_rows", "extras_rows", "hero_observations")
            ),
            "checkpoint_times": [_number(t) for t in coverage.get("checkpoint_times", [])],
            "extras_missing_fields": _counts(
                coverage.get("extras_missing_fields"), ("creeps", "watchers", "outposts", "scan")
            ),
        },
        "diagnostics": {
            "missing_fields": _counts(diagnostics.get("missing_fields"), _MISSING),
            "negative_fields": _counts(diagnostics.get("negative_fields"), _NUMBERS),
            "quality_summary": {
                "status": quality.get("status")
                if quality.get("status")
                in (
                    "passed",
                    "review_required",
                    "unknown",
                )
                else "unknown",
                **_counts(quality, _QUALITY_COUNTS),
                # Arbitrary parser messages may contain private source data.
                "error_count": len(quality["errors"]) if "errors" in quality else None,
            },
        },
        "provenance": _provenance(doc.get("provenance")),
        "heroes": [_hero(hero) for hero in doc.get("heroes", [])],
    }


def _hash_source(text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def render_report(doc, *, javascript, stylesheet):
    """Return self-contained HTML from explicit pinned assets and safe fields.

    No files or network are read. Publication and strict source/producer
    verification belong to the caller; absent provenance is displayed as absent.
    """
    if not isinstance(javascript, str) or not isinstance(stylesheet, str):
        raise ValueError("Explicit text assets required")
    if re.search(r"</script", javascript, re.I) or re.search(r"</style", stylesheet, re.I):
        raise ValueError("Asset contains an HTML closing tag")
    display = _display_document(doc)
    payload = json.dumps(display, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for char in ("<", ">", "&", "\u2028", "\u2029"):
        payload = payload.replace(char, "\\u" + format(ord(char), "04x"))
    policy = (
        "default-src 'none'; script-src "
        + _hash_source(javascript)
        + "; style-src "
        + _hash_source(stylesheet)
        + "; connect-src 'none'; img-src 'none'; base-uri 'none'; form-action 'none'"
    )
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{html.escape(policy, quote=True)}">
<title>录像事实报告 · {html.escape(str(display["match_id"]))}</title>
<style>{stylesheet}</style></head><body>
<main>
<header><p class="eyebrow">离线 · 只读 · 录像观察</p><h1>录像事实报告</h1>
<p id="identity" class="subtitle"></p></header>
<aside class="boundaries" aria-label="阅读边界">
<strong>全知观察：不代表玩家当时知道的信息。</strong>
<p>现金余额 ≠ 收入；装备槽位变化 ≠ 购买事件。这里不作评分、行动建议、地图或机制推断。</p>
<p>变化时间是相邻采样秒之间的观察区间，不是精确事件时刻；未知值不会补成零。</p>
</aside>
<section aria-labelledby="coverage-heading"><h2 id="coverage-heading">来源与覆盖</h2>
<p id="coverage"></p><p id="quality" class="muted"></p>
<details id="source-details"><summary>展开核验来源与字段覆盖</summary>
<div id="provenance"></div><div id="diagnostics"></div>
<p class="muted">来源索引 data_row_index 从 0 开始，不含通道头行；JSON pointer 指向该数据行。</p>
</details></section>
<section aria-labelledby="selection-heading"><h2 id="selection-heading">选择英雄与时间</h2>
<div class="controls">
<label>英雄<select id="hero-select"></select></label>
<label>起始秒<input id="time-start" type="number" min="0" step="1" value="0"></label>
<label>结束秒<input id="time-end" type="number" min="0" step="1"></label>
<button id="apply-range" type="button">应用区间</button>
<button id="reset-range" type="button" class="secondary">全场</button></div>
<p id="range-status" role="status" aria-live="polite"></p>
<p id="hero-diagnostics" class="muted"></p></section>
<section aria-labelledby="trend-heading"><div class="section-top">
<h2 id="trend-heading">检查点趋势</h2><label>指标<select id="metric-select">
<option value="hp">生命值 HP</option><option value="mana">魔法值 Mana</option>
<option value="level">等级</option><option value="cash_balance">现金余额</option>
</select></label></div><p id="trend-status" class="muted"></p>
<svg id="trend" viewBox="0 0 900 240" role="img" aria-label="检查点趋势"></svg>
<p class="muted">线段只连接有效检查点，不穿过未知或缺失检查点；检查点之间不代表逐秒状态。</p>
</section>
<section aria-labelledby="checkpoints-heading"><h2 id="checkpoints-heading">定时检查点</h2>
<p id="checkpoint-count" class="muted"></p><div class="table-scroll">
<table><thead><tr><th>时间</th><th>HP / 上限</th><th>Mana / 上限</th><th>等级</th>
<th>生命状态</th><th>现金余额</th><th>物品槽位</th><th>来源</th></tr></thead>
<tbody id="checkpoints"></tbody></table></div></section>
<section aria-labelledby="events-heading"><div class="section-top">
<h2 id="events-heading">全秒观察变化</h2><label>变化类型<select id="event-select">
<option value="all">全部</option><option value="level_changes">等级</option>
<option value="life_state_changes">生命状态</option><option value="item_changes">装备槽位</option>
</select></label></div><p id="event-count" class="muted"></p>
<p class="muted">筛选按变化后采样秒计入；展开来源可查看前后两个采样点。</p>
<ol id="events" class="events"></ol></section>
<footer>本页仅展示白名单观察字段；不包含账号 ID 或玩家名。无需网络连接。</footer>
<noscript>请启用 JavaScript 以查看本地嵌入的事实数据；本页不访问网络。</noscript>
</main><script id="replay-facts-data" type="application/json">{payload}</script>
<script>{javascript}</script></body></html>'''
