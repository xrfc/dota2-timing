"""Self-contained lesson. The pause cards are projected independently of the reveal."""

import json
from pathlib import Path

from dota_items.data.carry_routes_choice import ROUTES
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from . import carry_routes_notes as words
from .carry_journey_notes import clock
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def prompt(p):
    v, d = p["view"], p["decision"]
    return dict(
        at=v["at"],
        status=words.context(v),
        cards=[words.card(p, k) for k in ROUTES],
        allowed=d["allowed"],
        variants=d["variants"],
    )


def project(data):
    cases, scope = [], []
    for key, name, side, team in words.groups(data):
        scope.append(
            dict(name=name, summary=words.side_summary(team, side), signals=words.coverage(team))
        )
        for c in team["cases"]:
            cases.append(
                dict(
                    id=f"{key}-{c['at']}",
                    caption=f"{name} · {side}方 {clock(c['at'])}",
                    lead=words.lead(c),
                    prompts=[prompt(p) for p in c["pauses"]],
                    reveal=dict(
                        **words.story(c),
                        next=[words.following(c, p["view"]["at"]) for p in c["pauses"]],
                    ),
                )
            )
    return dict(cases=cases, scope=scope, why=words.WHY, calls=words.CALL, focus=words.FOCUS)


def _payload(data):
    """Store repeated choices and phrases once, with separate tables for blind and later data."""
    model = project(data)
    index = {}
    table = []

    def ref(value):
        key = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if key not in index:
            index[key] = len(table)
            table.append(value)
        return index[key]

    for case in model["cases"]:
        for p in case["prompts"]:
            p["cards"] = [ref(card) for card in p["cards"]]
            p["status"] = [ref(s) for s in p["status"]]
            for key in ("variants", "allowed"):
                p[key] = ref(p[key])
    model["table"] = table
    table, index = [], {}
    for case in model["cases"]:
        following = case["reveal"]["next"]
        case["reveal"]["next"] = [ref(item) for item in following]
    model["later"] = table
    return model


def _asset(ext):
    return (
        read_source_bytes(inside(ROOT, f"learning/assets/carry-routes.{ext}"))
        .decode()
        .replace("\r\n", "\n")
    )


def render(data, *, local=False):
    label = words.label(data, local)
    content = json.dumps(
        _payload(data), ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    script = (
        '"use strict";\nconst model = ' + content.replace("<", "\\u003c") + ";\n" + _asset("js")
    )
    css = _asset("css")
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected markup in the report assets")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none';
 form-action 'none'; style-src '{_digest(css)}'; script-src '{_digest(script)}'">
<title>战后下一步去哪 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap brand">
    <span class="brand-name">
      <svg viewBox="0 0 32 32" width="28" height="28" fill="none" stroke="currentColor"
           stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M16 28V7M11 10l5-5 5 5M4 12v6h6M4 18l12 6 12-12M21 12h7v7"/>
      </svg>
      复盘手册 <span>04　/　战后路线</span>
    </span>
    <span class="seal">{label}</span>
  </div>
</header>
<main class="wrap">
  <noscript>请在本地浏览器中启用 JavaScript，或查看配套的文字复盘。</noscript>
  <div class="hero">
    <div>
      <h1>打完这波，下一步去哪？</h1>
      <p>先替一号位选路。比较地图压力和发育空档，再揭晓实际走法与收入。</p>
    </div>
    <nav aria-label="选择战后片段">
      <button id="prev" aria-label="上一段">←</button>
      <select id="case" aria-label="战后片段"></select>
      <button id="next" aria-label="下一段">→</button>
    </nav>
  </div>
  <p id="empty" hidden>保留原有信号，本次没有足够连续的战后暂停。</p>
  <div id="lesson" hidden>
    <section class="context" aria-labelledby="stamp">
      <div><h2 id="stamp" tabindex="-1"></h2><span id="step"></span></div>
      <div><div class="facts" id="status"></div><p id="lead"></p></div>
    </section>
    <section aria-labelledby="comparison">
      <div class="bar"><h2 id="comparison">同一时刻，比较三条路</h2>
        <p class="legend"><span>步行</span><span>塔外等兵</span><span id="scale"></span></p>
      </div>
      <div id="quick" aria-hidden="true"></div>
      <div id="cards" class="trio"></div>
      <div class="line actions">
        <p class="muted">估时到目标 650 以内。塔旁 1200 内有我方兵，仍要看谁在吃塔伤。</p>
        <button id="defer">先不选路，处理风险</button>
      </div>
    </section>
    <section id="answer" hidden aria-labelledby="judgment">
      <div class="panel result">
        <div class="line">
          <h2 id="judgment" tabindex="-1">对照当时的条件</h2>
          <button id="reset">重选</button>
        </div>
        <div class="choices">
          <div id="modes" role="group" aria-label="改变优先任务">
            <button data-goal="balanced">兼顾两边</button>
            <button data-goal="map">压塔优先</button>
            <button data-goal="farm">发育优先</button>
          </div>
          <label>最多额外等兵
            <select id="budget" aria-label="最多额外等兵">
              <option value="0">0 秒</option><option value="2">2 秒</option>
              <option value="4" selected>4 秒</option><option value="6">6 秒</option>
            </select>
          </label>
        </div>
        <div id="verdict" role="status"></div>
        <div id="reasons" class="trio"></div>
        <div class="line sensitivity">
          <h3>如果换一个优先任务</h3><p id="variants"></p>
        </div>
        <details id="detour">
          <summary>推塔或清线后再转野，要晚多久？</summary>
          <p>固定同一处可见野怪。拖动滑块，试算打塔或清线之后何时接到野。只改这里的示例。</p>
          <div class="times">
            <label>打塔 <input id="siege" type="range" min="0" max="15" value="4">
              <output for="siege" id="siege-value"></output></label>
            <label>清线 <input id="clear" type="range" min="0" max="15" value="4">
              <output for="clear" id="clear-value"></output></label>
          </div>
          <div id="onward" role="status"></div>
          <p class="muted">目标可能已被处理，绕路时间不代表损失的金币。仍要核查路径与敌情。</p>
        </details>
        <button id="reveal" class="primary">查看后续走法与实际收款 ↓</button>
      </div>
    </section>
    <section id="outcome" hidden aria-labelledby="after">
      <div class="bar">
        <h2 id="after" tabindex="-1">从这秒往后看</h2>
        <button id="again">回到最初暂停 ↑</button>
      </div>
      <div class="panel">
        <p id="hit"></p>
        <div class="pair receipts">
          <div><h3>首批入账</h3><p id="first"></p></div>
          <div><h3>首批能连到新命中的线野钱</h3><p id="proved"></p></div>
        </div>
        <div class="seek">
          <label for="time">换一个暂停重选</label>
          <input type="range" id="time" step="1" min="0" max="0" value="0">
          <output id="clock" for="time"></output>
          <button id="retry">到这秒重新选</button>
        </div>
        <p id="cut"></p>
      </div>
      <div class="bar"><h2 id="whole"></h2><span class="muted">点时刻可回到当时重选</span></div>
      <div class="pair">
        <section class="panel"><h3>本人实际做了什么</h3>
          <p class="emphasis" id="opening"></p><p id="prior"></p>
          <p id="contacts"></p><div class="rows" id="legs"></div>
          <p id="fire"></p>
          <h3>整段可核的线野收入</h3><p id="sum" class="emphasis"></p>
          <details id="ledger">
            <summary>逐笔看入账与命中依据</summary><div id="packets"></div>
          </details>
          <p class="muted">{words.MONEY}</p>
        </section>
        <section class="panel"><h3>默认建议何时变化</h3>
          <div id="changes" class="rows"></div>
          <h3>我方兵何时到塔</h3>
          <div id="forecasts" class="rows"></div>
        </section>
      </div>
    </section>
  </div>
  <details class="help">
    <summary>如何读距离、兵线、风险和收入</summary>
    <p>每队以原分路和 15 分钟正补事后核实身份。局部英雄交手停满 5 秒才打开比较。
    身边和塔旁均看 1200 以内。附近队友数不含本人，靠得近也未必能接应。</p>
    <p>看最近可见目标。野怪和敌兵在 1800 以外时只作方向参考。
    我方兵连续两秒向同一座敌塔靠拢才试算到塔时间。先在 900 的近区外沿等兵，再接近到 650。
    这些距离是观察约定。退路示意从接近点退回原地，再向己方泉水方向走至多 1000。
    直退受阻时另查塔外更靠己方的附近队友。可见队友不能保证有安全退路。</p>
    <p>近四秒本人受塔伤、低血、局部人数不利等情况先考虑脱离危险。附近己塔掉血先核能否截兵。
    其余按任务偏好比较接触机会，同样快先看兵线。{words.LIMITS}</p>
    <p>数字以当前秒开始时可见的信息为准，当秒伤害和收款在揭晓后出现。
    再次交战、位置跳变、新支援信号或原观察到期就截断。多次暂停会重叠，不能把每个暂停后的收入相加。</p>
  </details>
  <details id="coverage" class="help" hidden>
    <summary>复查信号覆盖和未进入比较的原因</summary>
    <div id="sources"></div>
  </details>
</main>
<footer class="wrap">一号位发育路线　/　离线复盘　·　{label}</footer>
<script>{script}</script>
</body>
</html>
"""
