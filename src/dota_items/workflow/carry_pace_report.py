"""Standalone, offline pace review. Only anonymous, projected facts enter the page."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from . import carry_pace_notes as notes
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def _interval(s, batches):
    a = s["audit"]
    return dict(
        title=notes.title(s, batches),
        start=s["start"],
        end=s["end"],
        elapsed=s["elapsed"],
        budget=s["budget"],
        left=s["left"],
        right=s["right"],
        received=s["received"],
        status=a["status"],
        diagnosis=notes.diagnosis(s),
        question=notes.question(s),
        split=notes.breakdown(a),
        first=a["first"],
        hit=a["hit"],
        pivots=[
            dict(
                **b["pivot"],
                start=b["start"],
                resume=b["resume"],
                seconds=b["seconds"],
                pressure=b["pressure_only"],
                nearby=b["resource"] and b["resource"]["since"],
                recheck=b["resource"] and b["resource"]["recheck"],
                until=b["until"],
            )
            for b in a["blocks"]
        ],
    )


def _timeline(t):
    """Prompts, observed events and outcomes have separate tables and no cross-references."""
    ledger = t["ledger"]
    batches = ledger["batches"]
    receipts = [
        dict(
            at=b["at"],
            name=notes.batch(b),
            farm=b["farm"],
            gold=sum(b["gold"].values()),
            items=[notes.payment(ledger["payments"][i]) for i in b["ids"]],
        )
        for b in batches
    ]
    clocks = {}
    for k, c in t["clocks"].items():
        clocks[k] = dict(summary=c["summary"], spans=[_interval(s, batches) for s in c["spans"]])
    views = []
    known = {}

    def ref(p):
        token = json.dumps(p, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if token not in known:
            known[token] = len(views)
            views.append(p)
        return known[token]

    frames = []
    facts = []
    for r in t["rows"]:
        frames.append(
            [ref(notes.snapshot(r["view"])), *[ref(notes.prompt(p)) for p in r["pauses"]]]
        )
        facts.append([r["primary"], notes.evidence(r), r["balance"] == "balanced", r["marks"]])
    return dict(
        overview=notes.overview(t),
        trail=list(notes.milestones(t)),
        total=t["total"],
        periods=t["periods"],
        scales=t["scales"],
        visits=t["visits"],
        views=views,
        frames=frames,
        facts=facts,
        clocks=clocks,
        batches=receipts,
    )


def project(data):
    teams = [
        dict(code=code, name=name, role=role, track=_timeline(t) if t is not None else None)
        for code, name, role, t in notes.groups(data)
    ]
    return dict(
        teams=teams,
        act=notes.ACT,
        stage=notes.STAGE,
        status=notes.STATUS,
        job=notes.JOB,
        topics=notes.TOPICS,
    )


def _asset(ext):
    return (
        read_source_bytes(inside(ROOT, f"learning/assets/carry-pace.{ext}"))
        .decode()
        .replace("\r\n", "\n")
    )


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
<title>一号位发育节奏 · {scope}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap brand">
    <div class="mark">
      <svg width="32" height="30" viewBox="0 0 32 30" aria-hidden="true" fill="none"
           stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 22h5l5-10 5 7 6-14h5M3 27h26"/>
        <circle cx="6" cy="8" r="4"/>
      </svg>
      一号位复盘 <span>07　/　发育节奏</span>
    </div>
    <span class="scope">{scope}</span>
  </div>
</header>
<main class="wrap">
  <noscript>启用 JavaScript 即可离线查看。也可在仓库使用文字复盘。</noscript>
  <div id="intro" class="intro">
    <div><h1>两笔收入之间，时间去了哪里？</h1>
    <p>沿着一号位的路线，从上一笔到账追到下一次出手和收款。</p></div>
    <label class="side">来源与阵营<select id="source"></select></label>
  </div>
  <p id="role"></p>
  <section id="empty" hidden>
    <h2>这个阵营的一号位身份未核实</h2>
    <p>保留筛选依据，未用其他队员补齐路线。可以在上方查看其他阵营。</p>
  </section>
  <div id="desk" hidden>
    <section class="map" aria-label="全程时间线">
      <div class="stats" id="stats"></div>
      <div class="barline"><h2>15 分钟全程</h2>
        <div class="toggle" aria-label="划分间隔的收入" role="group">
          <button id="farm" aria-pressed="true">线野实收</button>
          <button id="all" aria-pressed="false">全部正向收入</button>
        </div>
      </div>
      <div id="overview"></div>
      <div id="legend"></div>
      <div class="adjust"><span>上方竖线是入账，下方色带是主要活动。点选时间线，或逐秒移动。</span>
        <button id="practice">只看当时的局面</button></div>
      <div id="jump"></div>
      <details id="trail">
        <summary>依次看改道与实收</summary>
        <div class="barline">
          <p>只列选路条件或方向改变、行动节点和实际收款。点时间查看当时依据。</p>
          <select id="topic" aria-label="选择路线环节"></select>
        </div>
        <div id="milestones" tabindex="0" role="region" aria-label="路线节点"></div>
      </details>
    </section>
    <section class="pair" aria-label="两笔收款之间" id="review" tabindex="-1">
      <div class="barline">
        <label>选择间隔<select id="interval"></select></label>
        <div class="buttons">
          <button id="prev">上一段</button><button id="next">下一段</button>
        </div>
      </div>
      <div class="pairtitle"><h2 id="fromto"></h2><span id="diagnosis"></span></div>
      <div id="edges"></div>
      <div id="detail"></div>
      <div class="slider">
        <button id="back" aria-label="前一秒">−1 秒</button>
        <input type="range" id="cursor" aria-label="在这个间隔内逐秒回看">
        <button id="forward" aria-label="后一秒">+1 秒</button>
      </div>
      <div id="budget"></div>
      <div class="columns">
        <div><h3 id="now" aria-live="polite"></h3><div id="moment"></div>
          <div id="plans"></div>
        </div>
        <div class="after"><h3>这一段怎么读</h3><div id="readout"></div>
          <p id="parts" class="muted"></p>
          <div id="pivots"></div><div id="compare"></div>
        </div>
      </div>
      <details id="receipts"><summary>收款顺序与出手依据</summary><div id="book"></div></details>
      <details id="moments"><summary>沿这一段逐秒回看</summary><div id="trace"></div></details>
    </section>
    <div class="below">
      <section><h2>先看哪些改道</h2>
        <p class="muted">按重新出手前有任务证据的秒数排序。只见受击的另列，每段最多选一处。</p>
        <div id="picks"></div>
        <details id="restart">
          <summary>何时能重新出手</summary>
          <p>只复查出手前同一只兵或野持续在附近、没有明显移动或近处威胁，且当时的选路依据都指向这类资源的连续时间。没有足够证据时留空。</p>
          <div id="recheck"></div>
        </details>
      </section>
      <section><h2>换个间隔比较</h2>
        <p class="muted">保留当前段，换一段检查时间分配。两段可以等长，也可以做不同的事。</p>
        <select id="other" aria-label="对照间隔"></select><div id="duel"></div>
      </section>
    </div>
    <section>
      <h2>每五分钟的去向</h2>
      <div class="periods" id="periods"></div>
      <details><summary>全程用时、收款与可核范围</summary><div id="audit"></div></details>
      <details><summary>改变移动尺度，重新核对时间</summary><div id="sensitivity"></div></details>
      <details><summary>所有入账批次</summary><div id="allMoney"></div></details>
      <details><summary>怎样计算</summary>
        <p>{notes.SPLIT}</p><p>{notes.LIMITS}</p>
        <p>位移取相邻位置的直线距离。接近队友还要核与起点和队友的距离是否都缩短。
        “传塔途中”从施放后首秒计到相符跳变秒，不能证明使用目的。接近或在场不等于参战。</p>
        <p>两端各自有账目、同类接触与命中，后端出现新的命中，中途没有未解释的断点，才回查任务。
        重新打到兵或野就停止给这次中断计时。实际到账可能更晚。</p>
        <p>分段计时按相符的首次命中划分。之后到收款的时间也可能有其他活动。任务证据中间的空隙和最后一次证据之后的时间都单列。</p>
        <p>压力来自本方观察。未露面的敌人、语音分工和未选路线的结果都不可推定。身份按赛后资料筛选。</p>
      </details>
    </section>
  </div>
  <section id="blind" tabindex="-1" hidden>
    <p class="eyebrow">暂停练习　/　只看当时</p>
    <h2 id="blindTime"></h2><div id="scene"></div>
    <p>你会继续眼前的任务，还是现在改道？</p>
    <div class="buttons" id="options">
      <button data-vote="先收资源">先收资源</button>
      <button data-vote="转去接应">转去接应</button>
      <button data-vote="先撤出">先撤出</button>
      <button data-vote="跟兵推塔">跟兵推塔</button>
      <button data-vote="交由队友接线">交由队友接线</button>
      <button data-vote="交 TP 回防">交 TP 回防</button>
      <button data-vote="退回补给">退回补给</button>
      <button data-vote="证据不足">证据不足</button>
    </div>
    <div id="advice" aria-live="polite"></div>
    <div class="buttons"><button id="reveal">返回时间线查看后续</button></div>
  </section>
</main>
<footer class="wrap">10:00 至 24:59　·　按本方观察复盘　·　{scope}</footer>
<script>{script}</script>
</body>
</html>
"""
