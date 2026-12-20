"""Standalone recovery lesson. Keep the pause, conditional comparison and reveal separate."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from . import carry_recovery_notes as notes
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def _asset(ext):
    return (
        read_source_bytes(inside(ROOT, f"learning/assets/carry-recovery.{ext}"))
        .decode()
        .replace("\r\n", "\n")
    )


def _pause(p):
    v, c = p["view"], p["choice"]
    choices = {}
    for kind, o in v["options"].items():
        choices[kind] = dict(
            description=notes.option(o),
            distance=o and o["distance"],
            close=bool(o and o["close"]),
            blocked=bool(o and o["blocks"]),
            wave=o and o["wave"],
        )
    return dict(
        at=v["at"],
        facts=notes.safety(v),
        siege=notes.siege(v),
        ally=bool(v["ally"]["pressure"]),
        defense=bool(v["defending"]),
        options=choices,
        call=c["call"],
        quiet=c["quiet"],
        variant=c["variant"],
        trials=c["trials"],
    )


def _case(c):
    a, r = c["actual"], c["assessment"]
    ledger = a["money"]
    prev = ledger["previous"]
    previous = None
    if prev:
        order = f"第 {prev['order']} 批 +{prev['farm']}。"
        previous = f"此前最近的线野收入在 {notes.clock(prev['at'])}，{order}"
    record = []
    for i, row in enumerate(a["trace"]):
        reason = "恢复命中" if row["at"] == a["hit"] else notes.REASON[r["reasons"][i]]
        record.append(
            dict(
                activity=notes.ACT[row["activity"]],
                reason=reason,
                step=row["step"],
                reach=row["reach"],
                entry=notes.entry_text(row["entry"]),
                review=r["review_from"] is not None and r["review_from"] <= row["at"] < a["hit"],
            )
        )
    return dict(
        at=c["at"],
        bout=c["bout"],
        involvement=notes.ROLES[c["involvement"]],
        pauses=[_pause(p) for p in c["pauses"]],
        turns=list(notes.turns(c)),
        trace=record,
        summary=notes.hit_text(c),
        diagnosis=notes.diagnosis(c),
        budget=notes.allocation(a["budget"]),
        hit=a["hit"],
        cutoff=notes.clock(a["end"]),
        stop=notes.STATUS[a["cutoff"]],
        first=r["first"],
        review=r["review_from"],
        status=notes.STATUS[r["status"]],
        previous=r["previous"],
        scales=r["scales"] if c["involvement"] == "acted" else None,
        before=previous,
        payments=[notes.payment(b) for b in ledger["items"]],
    )


def project(data):
    teams = []
    for code, name, role, team in notes.groups(data):
        s = team["summary"]
        teams.append(
            dict(
                code=code,
                name=name,
                role=role,
                summary=s and notes.overview(s),
                picks=s and s["picks"],
                cases=[_case(c) for c in team["cases"]],
            )
        )
    return dict(teams=teams, call=notes.CALL, why=notes.WHY, kinds=notes.KINDS)


def render(data, *, local=False):
    scope = notes.scope_label(data, local)
    payload = json.dumps(
        project(data), ensure_ascii=False, separators=(",", ":"), allow_nan=False, sort_keys=True
    )
    script = (
        '"use strict";\nconst model = ' + payload.replace("<", "\\u003c") + ";\n" + _asset("js")
    )
    css = _asset("css")
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected inline markup")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none';
 form-action 'none'; style-src '{_digest(css)}'; script-src '{_digest(script)}'">
<title>交战后何时回去发育 · {scope}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap brand">
    <div>
      <svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor"
          stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M4 26h7c8 0 5-19 13-19h4m-5-5 5 5-5 5M4 8h6c8 0 5 17 14 17h4m-5-5 5 5-5 5"/>
      </svg>
      一号位复盘 <span>08　/　交战后</span>
    </div>
    <span class="scope">{scope}</span>
  </div>
</header>
<main class="wrap">
  <noscript>启用 JavaScript 即可离线使用。仓库也提供文字复盘。</noscript>
  <div class="intro">
    <div><p class="eyebrow" id="phase">暂停练习</p>
      <h1>再留一下，还是回去刷？</h1>
      <p id="guide">先看队友、兵线和塔，再决定这一秒往哪走。</p>
    </div>
    <div class="actions">
      <button id="replay" class="primary">直接看复盘</button>
      <button id="again" hidden>重做这一秒</button>
    </div>
  </div>
  <section id="navigator" hidden aria-label="选择交战与回放时刻">
    <div class="nav">
      <label>观察方<select id="team"></select></label>
      <label id="cases">交手起点<select id="case"></select></label>
      <div class="actions" id="traverse">
        <button id="prev">上一处</button><button id="next">下一处</button>
      </div>
    </div>
    <p id="role"></p>
    <div id="timeline">
      <div class="bar">
        <h3 id="sliderTime"></h3>
        <span>时间条和复查按默认直走、留两秒</span>
      </div>
      <div class="slider">
        <button id="back">前一秒</button>
        <input id="cursor" type="range" aria-label="逐秒查看">
        <button id="forward">后一秒</button>
      </div>
      <div id="strip" aria-label="逐秒观察和出手"></div>
      <div class="legend">
        <span>留场或核实</span><span>可以转向资源</span><span>优先复查</span><span>恢复命中</span>
      </div>
    </div>
  </section>
  <div id="study">
    <div class="board">
      <section class="scene" aria-label="当时地图证据">
        <div class="bar">
          <h2 id="time" tabindex="-1"></h2><span id="origin"></span>
        </div>
        <ul id="facts"></ul>
        <div class="bar">
          <h3>最近可见目标</h3><span>距本人 · 单位</span>
        </div>
        <div id="resources"></div>
        <p class="fine">650 边界仅供观察接近程度。它不能代表英雄射程。</p>
      </section>
      <section class="trial" aria-label="先留场再出发的估时">
        <div class="bar"><h2>多留多久？</h2><span>步行试算</span></div>
        <div id="delay" class="switch" role="group" aria-label="出发前多留的时间">
          <button data-time="0">立刻走</button><button data-time="2">2 秒</button>
          <button data-time="4">4 秒</button><button data-time="6">6 秒</button>
        </div>
        <div id="path" class="switch" role="group" aria-label="步行路程假设">
          <button data-path="direct">直走</button><button data-path="detour">多走两成</button>
        </div>
        <div id="estimate" aria-live="polite"></div>
        <p class="fine">上面看走到目标当前位置附近需多久。下面另算赶到预计进塔处的时间。</p>
        <div id="wave" aria-live="polite"></div>
      </section>
    </div>
    <section id="lesson" aria-label="先选行动再比较">
      <div id="votes">
        <h2>现在先做哪件事？</h2>
        <div class="actions">
          <button data-vote="creep">收线</button><button data-vote="neutral">转野</button>
          <button data-vote="tower">压塔</button><button data-vote="cover">掩护</button>
          <button data-vote="defend">看己塔</button><button data-vote="leave">撤离</button>
          <button data-vote="check">先核实</button>
        </div>
      </div>
      <div id="advice" aria-live="polite" tabindex="-1"></div>
      <div class="actions" id="answers" hidden>
        <button id="show" class="primary">看后续与实收</button>
        <button id="restart">重新选</button>
      </div>
    </section>
  </div>
  <div id="reveal" hidden>
    <section id="outcome" tabindex="-1" aria-label="实际行动与判断">
      <div class="bar"><h2 id="status"></h2><span id="involvement"></span></div>
      <div class="columns">
        <div>
          <p class="lead" id="result"></p>
          <p id="diagnosis"></p>
          <p id="scales" class="fine"></p>
          <div class="actions" id="seek"></div>
        </div>
        <div>
          <h3>暂停之后发生了什么</h3>
          <p id="actual"></p><p id="tracking"></p>
          <h3>恢复出手前的整秒</h3><p id="activity"></p>
        </div>
      </div>
      <div id="turnsBlock">
        <h3>什么时候改主意</h3>
        <p class="fine">点选当时的依据。以下按默认条件列出发生变化的秒。</p>
        <div id="turns"></div>
      </div>
      <details id="ledger"><summary>逐批核对实际收入</summary><div id="cash"></div></details>
      <details id="record">
        <summary>逐秒核对默认判断与实际行动</summary><div id="rows"></div>
      </details>
    </section>
    <section>
      <h2>同一观察方的其他交战</h2>
      <p id="total"></p>
      <p class="fine">按满足条件的时间排序。每段只取一处，最多三处，未收款也保留。</p>
      <div class="actions" id="shortlist"></div>
    </section>
  </div>
  <details class="method">
    <summary>怎样判断可以回去刷</summary>
    <p>{notes.RULES}</p>
    <p>先核本人状态和队友受压情况，再比较塔压、最近兵线和最近野怪。队友站得近还要另查是否打过同类目标。
    已经在路上时，核对实际接近和原先的估时。只有同一只兵有连续来向，才估算进塔前还剩多少时间。</p>
    <p>默认多留两秒、直走。改变等待或路程只改变试算。实际走法、到账和复查名单始终按原观察展示。</p>
    <p>{notes.LIMITS}</p>
  </details>
</main>
<footer class="wrap">本方视野　/　10:00 至 24:59　/　{scope}</footer>
<script>{script}</script>
</body>
</html>
"""
