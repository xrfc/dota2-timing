"""Single-file notebook. Only explicitly projected, anonymous fields enter the browser."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from .carry_journey_notes import clock, role_text
from .carry_journey_report import _digest
from .carry_response_notes import (
    FAMILY,
    FOLLOW_NOTE,
    JUDGMENT,
    LIMITS,
    METHOD,
    OPPORTUNITY,
    PATTERN,
    SEVERITY,
    advice,
    chase,
    evidence,
    goal_note,
    goal_rows,
    pressure,
    timing,
    travel_notes,
)

ROOT = Path(__file__).absolute().parents[3]


def _pause(view):
    if view is None:
        return None
    ally = view["ally"]
    move = view["travel"]
    choice = view["choice"]
    trip = move["trip"] if move else None
    tower = trip["scroll"] if trip else None
    actor = view["actor"]
    return dict(
        at=view["at"],
        time=clock(view["at"]),
        actor=actor,
        point=view["cell"],
        hp=ally["hp"],
        pressure=pressure(ally),
        level=ally["severity"],
        tag=SEVERITY[ally["severity"]],
        goals=goal_rows(view),
        scope=goal_note(view),
        markers=[
            {k: g[k] for k in ("kind", "side", "cell", "pressure")}
            for g in view["objectives"]
            if g["near_fight"] or g["near_actor"] or g["pressure"] == "losing_hp"
        ],
        method=METHOD[trip["via"]] if trip else None,
        timing=timing(view),
        notes=travel_notes(move),
        remaining=choice["remaining"],
        limits=choice["waits"],
        eta=trip["eta"] if trip else None,
        walk=trip["walk"] if trip else None,
        distance=trip["distance"] if trip else None,
        tower=tower,
        delays=trip["delays"] if trip else [],
        direction=choice["direction"],
        advice=advice(view),
    )


def _case(c):
    a = c["actual"]
    line = a["line"]
    m = a["motion"]
    return dict(
        alert=_pause(c["alert"]),
        contact=_pause(c["contact"]),
        opportunity=OPPORTUNITY[c["opportunity"]],
        result=dict(
            pattern=PATTERN[a["pattern"]],
            judgment=JUDGMENT[c["assessment"]],
            points=m["samples"],
            fixed=m["fixed"],
            moving=m["moving"],
            payments=[[p["at"], p["gold"]] for p in line["payments"]],
            hits=line["hits"],
            casts=[[o["at"], FAMILY[o["family"]]] for o in line["casts"]],
            shared=a["shared"]["first_hit"] if a["shared"] else None,
            switch=[v["at"] for v in c["changes"]],
            details=evidence(c),
            comparison=[chase(v) for v in c["pursuit"]],
        ),
    )


def _asset(suffix):
    raw = read_source_bytes(inside(ROOT, f"learning/assets/carry-response.{suffix}"))
    return raw.decode().replace("\r\n", "\n")


def render(data, *, local=False):
    teams = [
        dict(role=role_text(t["role"]), cases=[_case(c) for c in t["cases"]]) for t in data["teams"]
    ]
    embedded = json.dumps(
        teams, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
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
<title>一号位接应手册 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap mast">
    <div class="brand">
      <svg width="28" height="28" aria-hidden="true" viewBox="0 0 28 28">
        <path d="M3 22C14 22 11 6 22 6M3 10C15 10 12 23 24 23M17 2L23 6L19 11"
              fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
      </svg>
      复盘手册 <span>02　/　接应</span>
    </div>
    <span class="label">{label}</span>
  </div>
</header>
<main class="wrap">
  <div class="intro">
    <div>
      <h1>再收一波，还是现在支援？</h1>
      <p>先用本方视野选路线，再核对碰兵时的条件和后续走向。</p>
    </div>
    <a href="#rules" id="how">如何读懂这页 <span>↓</span></a>
  </div>
  <div class="layout">
    <aside aria-label="选择受击信号">
      <div class="teams" id="teams" role="group" aria-label="选择一方"></div>
      <div id="sideNote"></div>
      <div id="navigation">
        <div class="row">
          <label for="filter">受击信号</label>
          <select id="filter">
            <option value="all">全部</option>
            <option value="outside">本人在场外</option>
            <option value="lane">起点有兵</option>
          </select>
        </div>
        <nav id="cases" aria-label="按时刻选择"></nav>
        <label for="picker" class="sr">选择时刻</label>
        <select id="picker"></select>
      </div>
      <details class="role"><summary>身份依据</summary><p id="identity"></p></details>
    </aside>
    <article aria-label="接应对照">
      <div id="stage" tabindex="-1"></div>
      <div id="desk"></div>
      <div class="footnav">
        <button id="prev">← 上一处</button>
        <button id="restart">重新判断</button>
        <button id="next">下一处 →</button>
      </div>
    </article>
  </div>
  <details id="rules">
    <summary>判读方法与局限</summary>
    <p>一号位按前期分路与 15:00 正补差回认。身份只用于找人，不参与暂停建议。
    10:00 起观察至 25:00 前。按队每 30 秒冷却保留首次可定位的可见受击，排除本人受击。</p>
    <p>对比从当秒开始时出发和多等 2、4、6 秒。暂停后首次在 650 内看见敌方兵，
    且还没接近队友或原点时，
    重新瞄准队友当下的位置。按高压、己方目标失血、手边竞争目标、自身风险及估时决定倾向。</p>
    <p>队友生命至多 35%、前 4 秒净降至少 20 个百分点或至少两名对手打到，记为高压。
    目标距接战处或本人 2000 内算附近，1200 内查敌对英雄和兵。视野外仍可能有接战或目标。</p>
    <p>{LIMITS[0]}{LIMITS[1]}移速优先取此前 8 秒内至少 3 段合格行进的中位数。
    施法目标、控制和落地安全仍需确认。</p>
    <p>净靠近至少 300 或进圈才算明显靠近。单秒跨过 700 不连线。
    兵线伤害、同类收款与可见死亡单独核对。
    {LIMITS[2]}</p>
    <p>{FOLLOW_NOTE}所有阈值用于复查，不是胜率或行动标准。</p>
  </details>
  <noscript>离线页需要启用 JavaScript，也可使用同时生成的文字报告。</noscript>
</main>
<footer class="wrap">一号位 · 10:00 至 25:00 前　/　离线运行，不保存选择</footer>
<script>{script}</script>
</body>
</html>
"""
