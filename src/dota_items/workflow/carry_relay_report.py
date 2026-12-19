"""Self-contained carry exercises. Read facts first, decisions on demand, outcomes last."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from . import carry_relay_examples as examples
from . import carry_relay_notes as words
from .carry_journey_notes import clock
from .carry_journey_report import _digest

ROOT = Path(__file__).absolute().parents[3]


def _pairs(key, t):
    if key != "exercise-a":
        return []
    x = examples
    pairs = (
        (x.MORE, x.BACK, "来兵早晚"),
        (x.BACK, x.SPLIT, "接线站位"),
        (x.SPLIT, x.TURN, "相同开局"),
        (x.SPLIT, x.WEAK, "队友血量"),
        (x.MORE, x.PRESSURE, "己塔血量"),
        (x.PASS, x.CLOSING, "队友方向"),
        (x.SPLIT, x.EMPTY, "野点有无"),
        (x.SPLIT, x.PUSH, "另一侧推进"),
        (x.SPLIT, x.FOG, "对手消失"),
        (x.MORE, x.CONTEST, "接线区敌情"),
        (x.BACK, x.REPLACE, "追踪同一批兵"),
        (x.MORE, x.BATTLE, "观察何时截止"),
    )
    return [
        dict(id=f"{key}-{b if t == a else a}", label=title) for a, b, title in pairs if t in (a, b)
    ]


def _prompt(p):
    v, d = p["view"], p["decision"]
    return dict(at=v["at"], facts=words.scene(v), clocks=d["clocks"], trials=d["trials"])


def project(data):
    cases, scope = [], []
    for key, name, side, team in words.groups(data):
        scope.append(
            dict(name=name, summary=words.summary(team, side), signals=words.coverage(team))
        )
        for c in team["cases"]:
            cases.append(
                dict(
                    id=f"{key}-{c['at']}",
                    caption=f"{name} · {side}方 {clock(c['at'])}",
                    lead=words.lead(c),
                    pairs=_pairs(key, c["at"]),
                    prompts=[_prompt(p) for p in c["pauses"]],
                    reveal=dict(
                        **words.story(c),
                        next=[words.following(c, i) for i in range(len(c["pauses"]))],
                    ),
                )
            )
    return dict(cases=cases, scope=scope, why=words.WHY, calls=words.CALL, blocks=words.BLOCK)


def _payload(data):
    """Disjoint dictionaries prevent repeated prose and 28 copies of the same verdict."""
    model = project(data)
    index = {}

    def ref(table, row):
        key = (table, json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False))
        if key not in index:
            values = model.setdefault(table, [])
            index[key] = len(values)
            values.append(row)
        return index[key]

    for case in model["cases"]:
        for p in case["prompts"]:
            facts = p["facts"]
            p["facts"] = {k: ref("facts", v) for k, v in facts.items()}
            p["clocks"] = ref("clocks", p["clocks"])
            p["trials"] = ref("trials", {k: ref("answers", v) for k, v in p["trials"].items()})
        outcome = case["reveal"]
        outcome["next"] = [{k: ref("later", v) for k, v in row.items()} for row in outcome["next"]]
    return model


def _asset(ext):
    return (
        read_source_bytes(inside(ROOT, f"learning/assets/carry-relay.{ext}"))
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
<title>换区后的下一波兵 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap brand">
    <span class="brand-name">
      <svg viewBox="0 0 32 32" width="28" height="28" fill="none" stroke="currentColor"
           stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M5 25h6m-3 0v-5a6 6 0 0 1 6-6h12m-5-5 5 5-5 5M5 5l5 5m-5 0 5-5"/>
        <circle cx="24" cy="25" r="3"/>
      </svg>
      复盘手册 <span>05　/　换区接线</span>
    </span>
    <span class="seal">{label}</span>
  </div>
</header>
<main class="wrap">
  <noscript>请启用 JavaScript 进行这项离线练习，也可使用文字复盘。</noscript>
  <div class="hero">
    <div>
      <h1>这波线，谁来接？</h1>
      <p>一号位刚换区打野。看兵还有多久到塔，再看队友往哪走。</p>
    </div>
    <nav class="line" id="picker" aria-label="切换片段" hidden>
      <button id="prev" aria-label="上一段">←</button>
      <select id="lesson" aria-label="选择片段"></select>
      <button id="next" aria-label="下一段">→</button>
    </nav>
  </div>
  <p id="empty" hidden>没有满足换区和连续观察条件的起点。可在下方查看原因。</p>
  <div id="desk" hidden>
    <section class="board" aria-labelledby="stamp">
      <div class="now">
        <span class="overline" id="step"></span>
        <h2 id="stamp" tabindex="-1"></h2>
        <p id="actor"></p>
      </div>
      <div class="map">
        <div class="row">
          <div><p class="overline">敌方兵线</p><h3 id="wave"></h3></div>
          <strong id="eta"></strong>
        </div>
        <p id="tower"></p>
        <p id="pressure"></p>
      </div>
    </section>
    <div class="row origin">
      <p id="origin"></p>
      <div class="stepper">
        <button id="earlier">← 前一秒</button>
        <button id="later">后一秒 →</button>
        <span id="edge" role="status"></span>
      </div>
    </div>
    <section class="panel roster" aria-labelledby="relay">
      <h2 id="relay">队友能不能接</h2>
      <div id="nearest"></div>
      <details id="team"><summary>查看其余队友</summary><div id="mates"></div></details>
    </section>
    <section aria-labelledby="question" class="compare">
      <div class="row">
        <h2 id="question">现在怎么走？</h2>
        <div class="legend">
          <span>步行</span><span>打野停留</span><span>预计进圈</span><span id="scale"></span>
        </div>
      </div>
      <div id="cards" class="trio"></div>
      <div class="row bottom">
        <p class="muted">步行到目标 650 内。虚线表示前兵预计到己塔 1200 内的时刻。</p>
        <button id="defer">先确认情况，暂不选路</button>
      </div>
    </section>
    <section id="answer" class="panel" aria-labelledby="verdict" hidden>
      <div class="row">
        <h2 id="verdict" tabindex="-1">对照选择</h2>
        <button id="reset">重新选择</button>
      </div>
      <div class="controls">
        <label class="stay" for="dwell">再打野 <output for="dwell" id="value"></output>
          <input type="range" id="dwell" min="0" max="12" step="2" value="4">
        </label>
        <label><input type="checkbox" id="longer">步行多用 20%</label>
        <label><input type="checkbox" id="strict">只信已到位的队友</label>
        <button id="defaults">恢复默认</button>
      </div>
      <div role="status" aria-live="polite" id="advice">
        <p id="pick"></p>
        <h3 id="call"></h3>
        <p id="why"></p>
        <p id="trade"></p>
        <p id="threshold"></p>
        <p id="fallback"></p>
        <div class="trio" id="reasons"></div>
        <p class="muted" id="alternate"></p>
      </div>
      <button id="open" class="primary">揭晓走位、接线和实收 ↓</button>
    </section>
    <section id="reveal" hidden aria-labelledby="after">
      <div class="row">
        <h2 id="after" tabindex="-1"></h2>
        <button id="again">回到开头 ↑</button>
      </div>
      <div class="panel">
        <h3 id="course"></h3>
        <p id="window-note"></p>
        <p id="handoff"></p>
        <div class="pair evidence">
          <div><h3>本人何时改道</h3><div id="movement"></div><div id="visits"></div></div>
          <div><h3>当时那批兵与同一座塔</h3><div id="entries"></div></div>
        </div>
        <div class="pair receipt">
          <div><h3>本人首批入账</h3><p id="first"></p></div>
          <div><h3>首批可核的新线野钱</h3><p id="earned"></p></div>
        </div>
        <div class="seek">
          <label for="time">换一秒再选</label>
          <input id="time" type="range" min="0" max="0" step="1" value="0">
          <output id="clock" for="time"></output>
          <button id="retry">去这秒 ↑</button>
        </div>
        <p id="cut" class="muted"></p>
      </div>
      <div class="row">
        <h2 id="whole"></h2>
        <p class="muted">点任意时刻，回到该秒重新判断。</p>
      </div>
      <div class="pair">
        <section class="panel">
          <h3>默认建议何时变化</h3><div id="changes"></div>
        </section>
        <section class="panel">
          <h3>本人走位与动作</h3><div id="actions"></div>
          <h3>整段可核的线野收入</h3><p id="total"></p>
          <details id="ledger"><summary>展开每批入账</summary><div id="packets"></div></details>
          <p class="muted">{words.MONEY}</p>
        </section>
      </div>
    </section>
    <aside id="pairs" class="row" hidden>
      <h2>换个条件再试</h2><div id="related"></div>
    </aside>
  </div>
  <details class="help">
    <summary>这道题如何估时和分线</summary>
    <p>按 1 至 10 分钟分路和 15 分钟正补赛后确定一号位。只查 10 至 25 分钟。
    近 30 秒有超过 1000 的转移，本人在附近野怪旁打野，次秒才开题。
    站位取当前秒初，伤害和入账在该秒之后才知道。</p>
    <p>前兵连续两秒朝同一座己塔推进，才外推未来 30 秒内首次进圈的接线点。
    先看正在掉血的塔，再看进圈早晚。若无可靠时限，暂用最近的敌兵位置。
    {words.LIMITS}</p>
    <p>再打野用的是从现在起的额外时间，默认 4 秒。绕野后还要留有余量。
    只看 1800 内可见野怪，核去路、向己方的退路和转线路径。刚消失的对手仍要留意。
    敌人接近、本人受击、血量偏低或其他己塔掉血时，优先重新核实局势。</p>
    <p>队友编号只在本段有效。检查队友能否行动、是否有别的任务、已在兵旁、
    连续三次站在接线点附近，或两秒持续接近至少 200 且预计赶得上。
    只有本人与可见资源都在接线点另一侧，才考虑分线。两个边路按地图位置粗分，中部不作对侧。</p>
    <p>回看时跟踪同批可见兵。只记录首次连续靠近原接线点，无法推断意图。
    塔血变化也不能归因给某条路线。每段最多 30 秒，遇到新任务、交战或轨迹中断提前停止。
    移动暂停只重算此后的首批钱，整段小计不变，多次暂停不能相加。
    改道时机以默认条件逐秒核对，前兵、目标塔或任务改变就停止比较。对照时用
    当时更新的兵速和脚程。改道晚于提示也可能来得及。</p>
  </details>
  <details class="help" id="coverage">
    <summary>核对身份、换区起点与排除原因</summary>
    <div id="scope"></div>
  </details>
</main>
<footer class="wrap">一号位发育路线　/　离线复盘　·　{label}</footer>
<script>{script}</script>
</body>
</html>
"""
