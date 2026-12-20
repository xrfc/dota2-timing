"""An offline, hash-protected practice page and a separate local edition."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from .carry_focus_notes import project
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def _asset(ext):
    raw = read_source_bytes(inside(ROOT, f"learning/assets/carry-focus.{ext}"))
    return raw.decode().replace("\r\n", "\n")


def render(data, *, local=False):
    model = project(data, local)
    payload = json.dumps(
        model, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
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
<meta name="referrer" content="no-referrer">
<title>一号位的关键决定 · {model["scope"]}</title>
<style>{css}</style>
</head>
<body>
<header>
 <div class="wrap row top">
  <div class="brand">
   <svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor"
     stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M4 24h4c9 0 8-16 16-16h4m-5-5 5 5-5 5M4 8h4m15 16h5"/>
    <circle cx="16" cy="16" r="13" stroke-opacity=".42"/>
   </svg>
   一号位复盘 <small>09　/　关键决定</small>
  </div>
  <span>{model["scope"]}</span>
 </div>
</header>
<main class="wrap">
 <div class="row intro">
  <div><div class="kicker">10:00 – 25:00　/　发育路线</div>
  <h1>这局，先回看哪几处？</h1></div>
  <label>观察视角<select id="team"></select></label>
 </div>
 <div class="layout">
  <aside>
   <nav aria-label="按时间选择决定">
    <div class="row"><h2>回看清单</h2><span class="fine" id="count"></span></div>
    <div id="menu"></div>
    <button id="all">看整局复盘</button>
   </nav>
   <div class="asideText"><p>{model["rules"]}</p></div>
  </aside>
  <div>
   <section id="empty" hidden><h2>这个视角没有可出的题</h2>
    <p id="blank"></p></section>
   <section id="desk" hidden>
    <div class="row">
     <div class="stamp"><strong id="time"></strong><span id="theme"></span></div>
     <button id="reset" class="plain" hidden>重新选择</button>
    </div>
    <h2 class="large" id="title" tabindex="-1"></h2>
    <ul id="facts"></ul>
    <h3>站在这一秒，你会怎么走？</h3>
    <div class="choices" id="options"></div>
    <div id="evaluation" hidden>
     <div id="comparison" tabindex="-1" aria-live="polite">
      <div class="kicker" id="chosen"></div>
      <h3 id="call"></h3><p id="why"></p>
      <div id="trials"></div><p id="change"></p>
     </div>
     <button id="show" class="primary">揭晓走法和实收 <span aria-hidden="true">↓</span></button>
    </div>
   </section>
   <section id="outcome" hidden>
    <div class="row"><h2 id="actual" tabindex="-1">实际走法</h2>
    <span class="fine">点动作可回到对应秒</span></div>
    <ol id="route"></ol>
    <p id="allocation"></p>
    <div class="scrub">
     <div class="row"><strong id="now"></strong><span id="activity"></span></div>
     <div class="controls">
      <button id="back" aria-label="上一秒">−</button>
      <input type="range" id="cursor" min="0" value="0" aria-label="逐秒检查">
      <button id="forward" aria-label="下一秒">＋</button>
     </div>
     <p id="detail" class="fine"></p>
    </div>
    <h3>出手与到账</h3><p id="summary"></p>
    <div id="money"></div>
    <div class="review"><h3>为什么选这里</h3>
     <p id="hint"></p><p id="lesson"></p><div id="notes"></div></div>
    <div id="links" class="row"></div>
    <div class="row bottom">
     <button id="again" class="plain">重做这一处</button>
     <button id="next" class="primary"></button>
    </div>
   </section>
   <section id="overview" hidden>
    <div class="kicker">按优先级回看</div>
    <h2 class="large" id="reportTitle" tabindex="-1">整局复盘</h2>
    <p class="fine" id="role"></p>
    <div class="panorama">
     <div class="row"><h3>十五分钟发育路线</h3>
      <span class="fine">黑点标收款秒，竖线标决定</span></div>
     <svg id="bands" viewBox="0 0 900 52" preserveAspectRatio="none" aria-hidden="true"></svg>
     <div class="row fine"><span>10:00</span><span>15:00</span>
      <span>20:00</span><span>25:00</span></div>
     <div id="legend"></div>
     <div class="controls">
      <button id="earlier" aria-label="整段上一秒">−</button>
      <input type="range" min="600" max="1499" id="scrub" aria-label="复查整段发育">
      <button id="later" aria-label="整段下一秒">＋</button>
     </div>
     <div class="row"><strong id="sample"></strong><span id="deep"></span></div>
     <p class="fine" id="wallet"></p>
    </div>
    <div id="picks"></div>
    <details id="coverage">
     <summary>查看筛选范围和未入选的交手</summary>
     <p id="coverageText"></p>
     <p class="fine">各项线索可能同秒出现，覆盖次数不能相加。选择交手可查看整段。</p>
     <div id="contacts"></div>
    </details>
   </section>
  </div>
 </div>
 <footer>{model["limits"]}</footer>
</main>
<noscript>启用 JavaScript 可在本机查看离线复盘。</noscript>
<script>{script}</script>
</body></html>
"""
