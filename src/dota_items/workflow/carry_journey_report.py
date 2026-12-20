"""Render a closed set of fields. Only the independent exercise may be published."""

import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from .carry_journey_notes import (
    ACCOUNTS,
    PAUSE,
    SIGNAL,
    cell,
    chapter,
    clock,
    describe,
    options,
    outcome_text,
    percent,
    role_text,
    signal_text,
    span,
)

ROOT = Path(__file__).absolute().parents[3]
KEYS = {
    "switch": "线野切换",
    "zone": "换区",
    "return": "折返",
    "refill": "回补",
    "respawn": "重生",
    "support": "到场交战",
    "approach": "靠近受击点",
}
STATUSES = {
    "located": "可定位",
    "dead": "死亡",
    "dying": "死亡过程",
    "missing": "缺英雄",
    "unobserved": "不可见",
    "incomplete": "位置不全",
}


def _pause(s):
    facts = [
        ["生命", percent(s["hp"])],
        ["魔法", percent(s["mana"])],
        ["敌方兵", s["near_line"]],
        ["野怪", s["near_wild"]],
        ["附近敌人", s["threats"]],
        ["附近队友", s["friends"]],
    ]
    markers = {"本人": s["cell"]}
    if s["alert_cell"] is not None:
        markers["受击点"] = s["alert_cell"]
    if s["nearest"]["creep"]:
        markers["敌方兵"] = s["nearest"]["creep"]["cell"]
    if s["nearest"]["neutral"]:
        markers["野怪"] = s["nearest"]["neutral"]["cell"]
    return dict(
        time=clock(s["at"]),
        facts=facts,
        markers=markers,
        history=s["history_seconds"],
        recent=s["recent_hits"],
        foes=s["foes"],
        alert=s["alert_age"],
        alertDistance=s["alert_distance"],
        home=s["at_fountain"],
        **options(s),
    )


def _card(stage, route):
    change = stage["resource_change"]
    jumps = [
        clock(j["at"])
        for j in route["coverage"]["jumps"]
        if stage["leg"]["start"] < j["at"] <= stage["start"]
    ]
    return dict(
        number=stage["number"],
        start=stage["start"],
        time=span(stage["start"], stage["last"]),
        place=cell(stage["cell"]),
        kind=stage["kind"],
        zone=change is not None and change["relation"] == "zone",
        signal=stage["response"],
        visit=stage["visit"],
        jumps=jumps,
        pause=_pause(stage["snapshot"]),
        reason=PAUSE[stage["pause_reason"]],
        **describe(stage, route),
    )


def _signal(row, receipts):
    return dict(
        time=clock(row["signal"]),
        status=SIGNAL[row["status"]],
        summary=signal_text(row, receipts),
        before=outcome_text(row["before"]),
        after=outcome_text(row["after"]),
        way=None if row["on_way"] is None else outcome_text(row["on_way"]),
        distance=row["distance"],
        place=cell(row["cell"]),
        pause=None if row["snapshot"] is None else _pause(row["snapshot"]),
    )


def _strip(row):
    tags = row["tags"]
    if tags["status"] != "located":
        kind = "dead" if tags["status"] in ("dead", "dying") else "missing"
    elif tags["visit"] is not None:
        kind = "home"
    elif tags["battle"]:
        kind = "battle"
    elif len(tags["near"]) == 2:
        kind = "mixed"
    else:
        kind = next(iter(tags["near"]), "other")
    near = "及".join("敌方兵" if k == "creep" else "野怪" for k in tags["near"])
    facts = [STATUSES[tags["status"]]]
    if tags["visit"] is not None:
        facts.append("泉水附近")
    if tags["battle"]:
        facts.append("涉及英雄伤害")
    if near:
        facts.append("靠近" + near)
    if row["linked"]:
        facts.append(f"联系到 {row['linked']} 笔收款")
    return [row["start"], row["end"], kind, span(row["start"], row["end"] - 1), " · ".join(facts)]


def _bank(entry):
    change = entry["delta"] if entry["delta"] is not None else "未知"
    return f"{change} / {entry['packets']} · {ACCOUNTS[entry['status']]}"


def _receipt(p):
    def time(t):
        return "—" if t is None else clock(t)

    return [
        clock(p["paid"]),
        "兵线" if p["kind"] == "creep" else "野怪",
        p["gold"],
        time(p["contact"]),
        time(p["damage"]),
        ACCOUNTS[p["status"]],
    ]


def _team(row):
    route = row["route"]
    output = dict(role=role_text(row["role"]), available=route is not None)
    if not route:
        return output
    cover, ledger = route["coverage"], route["ledger"]
    output.update(
        stages=[_card(s, route) for s in route["stages"]],
        signals=[_signal(s, ledger["receipts"]) for s in route["signals"]],
        phases=[
            [span(p["start"], p["end"] - 1), chapter(p), p["activities"]] for p in route["phases"]
        ],
        bookmarks=[
            [label, route["bookmarks"][k]] for k, label in KEYS.items() if k in route["bookmarks"]
        ],
        coverage=[[STATUSES[k], v] for k, v in sorted(cover["statuses"].items())],
        jumps=[
            [
                clock(j["at"]),
                cell(j["origin"]),
                cell(j["destination"]),
                j["distance"],
                "无明确线索" if j["cast"] is None else clock(j["cast"]) + " 道具记录",
            ]
            for j in cover["jumps"]
        ],
        blocks=[_strip(b) for b in route["spans"]],
        windows=[
            [
                span(w["start"], w["end"]),
                _bank(w["creep"]),
                _bank(w["neutral"]),
                ACCOUNTS[w["status"]],
            ]
            for w in ledger["windows"]
        ],
        payments=[[ACCOUNTS[k], v] for k, v in sorted(route["payments"].items())],
        receipts=[_receipt(p) for p in ledger["receipts"]],
    )
    return output


def _asset(suffix):
    data = read_source_bytes(inside(ROOT, f"learning/assets/carry-journey.{suffix}"))
    return data.decode().replace("\r\n", "\n")


def _digest(value):
    return "sha256-" + b64encode(sha256(value.encode()).digest()).decode()


def render(data, *, local=False):
    """Offline-only file with a hash for each inline block. No remote URLs or user input."""
    teams = [_team(row) for row in data["teams"]]
    embedded = json.dumps(teams, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    script = (
        '"use strict";\nconst teams = ' + embedded.replace("<", "\\u003c") + ";\n" + _asset("js")
    )
    css = _asset("css")
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected markup in the report assets")
    label = "工作区匿名复盘 · 请勿外传" if local else "独立构造练习 · 无真实对局"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none';
 form-action 'none'; style-src '{_digest(css)}'; script-src '{_digest(script)}'">
<title>一号位发育路线 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrapper">
    <div class="kicker"><b>复盘手册　/　01</b><span>{label}</span></div>
    <div class="lead"><h1>一号位发育路线</h1><span>10:00 — 25:00 前</span></div>
    <p>从一波线出发，跟到下一笔收入。每段先看当时的视野，再核对后来发生的事。</p>
  </div>
</header>
<main class="wrapper">
  <div class="selector">
    <div id="teams" class="group" role="group" aria-label="选择一方"></div>
    <details id="role"><summary>一号位依据 · 赛后回选</summary>
      <p id="proof"></p>
      <p>1:00–10:00 按存活位置的主要分路核查。要求队内五人分路可定、优势路恰好两人，
      15:00 正补差至少 25。推定身份仅用于选人，早段不据此解释选择。</p>
    </details>
  </div>
  <nav id="sections" aria-label="复盘视图"></nav>
  <div id="content"></div>
  <noscript>请在本地浏览器中启用 JavaScript。本页不需要联网。</noscript>
  <details id="method"><summary>怎么看这些证据</summary>
    <p>本方视野下逐秒取样。暂停点按录像回看，通常衔接上一次活动，最多回看 20 秒。
    受击信号从首次可定位时看起，位移线索从道具记录当秒前看起。换代、缺测和死亡后重新定位。
    暂停画面不含当秒稍后收到的事件，也不代表下令时刻。</p>
    <p>收线和刷野要求两类收入按 30 秒窗同时对账，收款时或此前 6 秒同一路段上有 650 内可见同类目标。
    同类伤害另列，不能唯一确定击杀对象。相邻同类活动间隔至多 10 秒且未离开 1000 范围时可合并。
    换区另要求两次已核收的接触点相距超过 1000、路径连续且目标不重合。</p>
    <p>单秒超过 700 的位置变化单列。跨度至少 1500 且此前连续 10 秒内恰有一次传送类道具记录，
    只作为线索。进入本方泉水 1000 内，生命或魔法在固定上限下净增至少 5% 才标恢复，重生单列。</p>
    <p>按队每 30 秒冷却保留一个可见受击点，排除本人受击。固定该点核对后 20 秒是否进入 1200 内，
    只认首次进入后连续共同在场期间对原对手的可见伤害。未到场不等于错失支援。</p>
    <p>各段后 20 秒可能重叠，不能加总。标为未知的收入不能当作零。能核对先后和局部机会，
    缺少指令、意图、完整技能状态和放弃另一路线的真实代价。</p>
  </details>
</main>
<footer class="wrapper">本页离线运行，不保存你的选择。所有距离均为游戏单位。</footer>
<script>{script}</script>
</body>
</html>
"""
