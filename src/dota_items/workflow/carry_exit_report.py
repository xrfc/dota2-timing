"""Build a self-contained offline review. Project only anonymous, task-specific facts."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from .carry_exit_notes import (
    CALL,
    ENTRY,
    EVIDENCE,
    KINDS,
    LIMITS,
    MONEY,
    approach,
    context,
    decision,
    facts,
)
from .carry_exit_story import HITS, detail, lines
from .carry_journey_notes import role_text
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def _case(case, ledger, bank):
    e = case["entry"]
    s = case["study"]
    output = dict(
        key=e["signal"],
        tag=ENTRY[e["kind"]],
        at=e["at"],
        intro=context(case),
        origin=approach(case),
        pauses=[],
        review=None,
    )
    if not s or not s["pauses"]:
        return output
    output["pauses"] = [dict(at=v["at"], facts=facts(v), decision=decision(v)) for v in s["pauses"]]
    money = []
    for k in s["trail"]["ids"]:
        p = bank[k]
        money.append(
            dict(
                at=p["paid"],
                batch=p["batch"],
                name=KINDS[p["kind"]],
                gold=p["gold"],
                detail=detail(p, ledger["windows"]),
            )
        )
    timeline = [
        dict(
            at=a["at"],
            marks=a["hits"],
            clues=sorted({u["kind"] for u in a["clues"]}),
            jump=a["jump"],
            warning=any(
                w["confirmed"] is not None and w["confirmed"] <= a["at"] <= w["last"]
                for w in s["warnings"]
            ),
        )
        for a in s["actions"]
    ]
    output["review"] = dict(
        **lines(s, bank),
        timeline=timeline,
        money=money,
        end=s["end"],
        switches=[dict(name=KINDS[k], **s["switches"][k]) for k in ("tower", "creep", "neutral")],
        turns=[dict(at=r["start"], call=CALL[r["call"]]) for r in s["runs"]],
        warnings=[r["confirmed"] for r in s["warnings"] if r["confirmed"] is not None],
    )
    return output


def _team(team):
    ledger = team["ledger"]
    book = {p["id"]: p for p in ledger["payments"]} if ledger else {}
    cases = [_case(c, ledger, book) for c in team["cases"]]
    return dict(role=role_text(team["role"]), cases=cases, followed=team["summary"]["followed"])


def _asset(suffix):
    path = inside(ROOT, f"learning/assets/carry-exit.{suffix}")
    return read_source_bytes(path).decode().replace("\r\n", "\n")


def render(data, *, local=False):
    payload = dict(teams=[_team(t) for t in data["teams"]], hits=HITS, calls=CALL)
    content = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    script = (
        '"use strict";\nconst model = ' + content.replace("<", "\\u003c") + ";\n" + _asset("js")
    )
    css = _asset("css")
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected markup in the report assets")
    label = "工作区匿名复盘 · 请勿外传" if local else "独立构造练习 · 无真实对局"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none';
 form-action 'none'; style-src '{_digest(css)}'; script-src '{_digest(script)}'">
<title>一号位到场以后 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap mast">
    <div class="brand">
      <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
        <path d="M5 24L13 16Q17 12 24 12M18 6L24 12L18 18M5 5V15"
          stroke="currentColor" stroke-width="2.8" fill="none" stroke-linecap="round"
          stroke-linejoin="round"/>
      </svg>
      复盘手册 <span>03　/　交战与发育</span>
    </div>
    <span class="seal">{label}</span>
  </div>
</header>
<main class="wrap">
  <noscript>请在本地浏览器中启用 JavaScript，或打开配套文字复盘。</noscript>
  <div class="hero">
    <div>
      <h1>到场以后，什么时候该停追？</h1>
      <p>先用当时的视野选动作，再沿时间轴核对交手、改道和下一笔收入。</p>
    </div>
    <details class="guide">
      <summary>怎样读这份复盘</summary>
      <p>{LIMITS}</p><p>{EVIDENCE}</p><p>{MONEY}</p>
    </details>
  </div>
  <section class="navigation" aria-label="选择队友接战信号">
    <div class="navline">
      <div class="tabs" role="group" aria-label="观察方">
        <button id="a" aria-pressed="true">甲方</button>
        <button id="b" aria-pressed="false">乙方</button>
      </div>
      <div class="chooser">
        <button id="prev" aria-label="上一个信号">‹</button>
        <select id="cases" aria-label="接战信号"></select>
        <button id="next" aria-label="下一个信号">›</button>
      </div>
      <label class="filter"><input id="arrived" type="checkbox">只看到场与已在场</label>
      <span id="count"></span>
    </div>
    <p id="role"></p>
  </section>
  <article id="desk">
    <section class="signal" aria-labelledby="stage">
      <p class="eyebrow" id="case-tag"></p>
      <h2 id="stage" tabindex="-1"></h2>
      <p id="approach"></p>
    </section>
    <p id="empty" hidden></p>
    <div id="play">
      <div class="grid">
        <section class="frame panel" aria-label="暂停时的本方视野">
          <div class="frame-top">
            <div><div class="eyebrow">暂停时刻</div><strong id="clock"></strong></div>
            <div class="step">
              <button id="back" aria-label="前一秒">− 1 秒</button>
              <button id="forward" aria-label="后一秒">+ 1 秒</button>
            </div>
          </div>
          <dl id="stats"></dl>
          <div id="facts"></div>
          <details id="more">
            <summary>展开更多对手与近期伤害</summary><div id="extra"></div>
          </details>
        </section>
        <section class="choice panel" aria-labelledby="ask">
          <h3 id="ask">这一秒，你会怎么做？</h3>
          <p class="muted">选一项，比较理由和改判条件。可以逐秒往后看。</p>
          <div id="picks" role="group" aria-label="选择下一步"></div>
          <div id="decision" role="status"></div>
          <button id="reveal" class="primary" aria-controls="outcome" aria-expanded="false">
            查看后续交手与收款 ↓
          </button>
        </section>
      </div>
      <div id="outcome" hidden>
        <section id="chart" class="panel" aria-labelledby="timeline-title">
          <div class="title-row">
            <h2 id="timeline-title" tabindex="-1">沿时间轴回看</h2>
            <span id="range-time"></span>
          </div>
          <p class="muted">每列一秒。点色块或用滑块定位。判断只用该秒之前的事件。</p>
          <div id="ticks" aria-hidden="true"></div>
          <div id="strip"></div>
          <label class="scrub"><span>定位</span>
            <input type="range" id="cursor" min="0" step="1" value="0" aria-label="逐秒回看">
          </label>
          <div id="now" role="status"></div>
          <div id="brief"></div>
          <div id="anchors" class="links" aria-label="动作变化"></div>
          <details><summary>查看每一次改判</summary><div class="links" id="changes"></div></details>
        </section>
        <div class="grid evidence">
          <section class="panel">
            <div class="eyebrow">01 / 交手与撤出</div>
            <h2>本人何时停手</h2>
            <div id="turn"></div><div id="clues"></div>
            <div id="stricter"></div>
            <details>
              <summary>改变生命和掉血门槛再看</summary>
              <div id="risk-ranges"></div>
            </details>
          </section>
          <section class="panel gap">
            <div class="eyebrow">02 / 改变安静时长</div>
            <h2>何时能确认暂离</h2>
            <div class="tabs" id="gaps" role="group" aria-label="连续无局部英雄伤害">
              <button data-gap="3">3 秒</button><button data-gap="5">5 秒</button>
              <button data-gap="8">8 秒</button>
            </div>
            <div id="compare" role="status"></div>
            <p class="muted">只改变这里的分段、时间轴标记和相应首笔。其他各栏固定用 5 秒。</p>
          </section>
        </div>
        <section class="panel">
          <div class="eyebrow">03 / 换任务</div>
          <h2>先看到什么，后来打了什么</h2>
          <p class="muted">从首段交手的次秒起算。无交手则从到场起算。建议和出手分列。</p>
          <div id="tasks"></div>
          <div id="areas"></div>
          <details><summary>逐段看路线和位置跳变</summary><div id="path"></div></details>
        </section>
        <section class="panel">
          <div class="eyebrow">04 / 实际入账</div>
          <h2>下一笔钱从哪里来</h2>
          <div id="clocks"></div><p id="balance"></p>
          <details id="packet-book">
            <summary>展开逐笔收款与对账依据</summary><div id="packets"></div>
          </details>
          <p class="muted">{MONEY}</p>
        </section>
        <button id="reset" class="primary">回到到场时刻，重新判断 ↑</button>
      </div>
    </div>
  </article>
  <footer><p>{LIMITS}</p><p>{EVIDENCE}</p></footer>
</main>
<script>{script}</script>
</body>
</html>
"""
