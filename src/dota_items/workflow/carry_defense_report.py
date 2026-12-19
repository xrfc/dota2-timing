"""Self-contained carry exercises. Read facts first, decisions on demand, outcomes last."""

import json
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

from . import carry_defense_examples as examples
from . import carry_defense_notes as words
from .carry_journey_notes import clock
from .carry_journey_report import _digest
from .carry_relay_notes import label as scope_label

ROOT = Path(__file__).absolute().parents[3]


def _pairs(group, t):
    if group != "exercise-a":
        return []
    x = examples
    pairs = (
        (x.SAVE, x.COVER, "另一人到位"),
        (x.SAVE, x.PENDING, "相同开局"),
        (x.SAVE, x.COOLING, "卷轴冷却"),
        (x.ALTERNATE, x.TRAP, "多一座塔"),
        (x.TRAP, x.FOG, "对手消失"),
        (x.TRADE, x.CONFLICT, "己塔掉血"),
        (x.SHORT, x.RELIEF, "接兵与减压"),
        (x.COVER, x.INCOMING, "在位与在途"),
        (x.FARM, x.RECOVER + 1, "眼前这组野"),
    )
    return [
        dict(id=f"{group}-{b if t == a else a}", label=text) for a, b, text in pairs if t in (a, b)
    ]


def project(data):
    cases, scope = [], []
    for group, name, side, team in words.groups(data):
        scope.append(dict(name=name, summary=words.summary(team, side), index=words.coverage(team)))
        for c in team["cases"]:
            prompts = []
            for p in c["pauses"]:
                v, d = p["view"], p["decision"]
                prompts.append(
                    dict(at=v["at"], facts=words.scene(v), answers=d["choices"], trials=d["trials"])
                )
            cases.append(
                dict(
                    id=f"{group}-{c['at']}",
                    caption=f"{name} · {side}方 {clock(c['at'])}",
                    old=c["plan"]["ally"],
                    lead=words.lead(c),
                    history=words.timeline(c),
                    pairs=_pairs(group, c["at"]),
                    prompts=prompts,
                    reveal=words.story(c),
                )
            )
    return dict(cases=cases, scope=scope, calls=words.CALL, why=words.WHY, gates=words.GATES)


def _payload(data):
    """Independent lookup tables. A prompt never contains a receipt or future position."""
    model = project(data)
    known = {}

    def ref(table, row):
        k = (table, json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False))
        if k not in known:
            values = model.setdefault(table, [])
            known[k] = len(values)
            values.append(row)
        return known[k]

    for c in model["cases"]:
        for p in c["prompts"]:
            p["facts"] = {k: ref("facts", v) for k, v in p["facts"].items()}
            options = [ref("answers", a) for a in p.pop("answers")]
            p["trials"] = ref("trials", {k: options[i] for k, i in p["trials"].items()})
        o = c["reveal"]
        o["next"] = [{k: ref("later", v) for k, v in z.items()} for z in o["next"]]
    return model


def _asset(ext):
    return (
        read_source_bytes(inside(ROOT, f"learning/assets/carry-defense.{ext}"))
        .decode()
        .replace("\r\n", "\n")
    )


def render(data, *, local=False):
    label = scope_label(data, local)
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
<title>交接失效后的回防 · {label}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="wrap brand">
    <div>
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true" fill="none"
           stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 11V5h4v3h4V5h4v6l-2 3v9H5v-9zM2 27h15M21 17a8 8 0 1 0-3-12m4 0h-5V0"/>
        <circle cx="22" cy="9" r="2"/>
      </svg>
      复盘手册 <span>06　/　回防取舍</span>
    </div>
    <span class="seal">{label}</span>
  </div>
</header>
<main class="wrap">
  <noscript>请启用 JavaScript 进行离线练习，或使用文字版。</noscript>
  <div class="intro">
    <div><h1>这张 TP，值得交吗？</h1>
      <p>原来接线的人接不住了。先看两边的塔，再选一号位的下一步。</p></div>
    <nav id="picker" aria-label="切换片段" hidden>
      <button id="prev" aria-label="上一段">←</button>
      <select id="lesson" aria-label="选择片段"></select>
      <button id="next" aria-label="下一段">→</button>
    </nav>
  </div>
  <p id="empty" hidden>本次未找到分工失效且步行已晚的共同起点。请在下方查阅筛选过程。</p>
  <div id="desk" hidden>
    <section aria-label="暂停时的局面" class="slate" id="slate" tabindex="-1">
      <div class="topline">
        <div><span class="tag" id="count"></span>
          <strong id="stamp" aria-live="polite"></strong></div>
        <div class="navigate"><button id="back">前一秒</button>
          <button id="forward">后一秒</button><button id="restart">回起点</button></div>
      </div>
      <div id="stats"></div>
      <div class="event"><p id="trigger"></p><p id="pressure"></p></div>
      <details id="before"><summary>沿发育路线往前看</summary>
        <ol id="history"></ol><p id="origin"></p>
      </details>
    </section>
    <div class="headline"><h2>你会怎么选？</h2><span>先选路线，再改条件。可以暂缓。</span></div>
    <div id="options"></div>
    <div id="lineup">
      <details id="evidence">
        <summary>核对每个落点、到场时间和队友站位</summary>
        <div id="details"></div>
      </details>
      <button id="wait" aria-pressed="false">暂缓选择 / 先叫支援</button>
    </div>
    <section id="analysis" hidden aria-labelledby="trialTitle">
      <div class="headline"><h2 id="trialTitle" tabindex="-1">如果条件变了</h2>
        <button id="reset">恢复默认假设</button></div>
      <div class="knobs">
        <label>传送读条<select id="channel"><option value="5">5 秒</option>
          <option value="3">3 秒</option></select></label>
        <label>本人起读前再等<select id="delay"><option value="0">不等</option>
          <option value="2">2 秒</option>
          <option value="4">4 秒</option>
          <option value="6">6 秒</option></select></label>
        <label>步行条件<select id="detour"><option value="0">直行</option>
          <option value="1">多走两成</option></select></label>
        <label>交接要求<select id="cover"><option value="moving">也看在途</option>
          <option value="present">必须到位</option>
          <option value="none">无人接手</option></select></label>
      </div>
      <div class="result">
        <div id="verdict" aria-live="polite"></div>
        <div id="budget"></div>
      </div>
      <div id="flips"></div>
      <div class="run">
        <button class="primary" id="reveal" aria-expanded="false" aria-controls="actual">
        揭晓实际走向与收款</button><button id="retry">重新选择</button>
        <div id="pairs"></div></div>
    </section>
    <section id="actual" hidden>
      <div class="headline"><h2 id="observed" tabindex="-1">这条路实际怎么走？</h2>
        <button id="again">收起并重选</button></div>
      <div id="outcome"></div>
      <details><summary>核对本段全部动作和每笔实收</summary><div id="ledger"></div></details>
      <details><summary>按默认条件，哪一秒该重新考虑？</summary><ol id="changes"></ol></details>
    </section>
  </div>
  <details class="footnote" id="rules">
    <summary>练习假设与证据边界</summary>
    <p>沿用原分路和 15 分钟正补规则选人。复盘只看本方视角。每一秒只使用采样前收到的动作。</p>
    <p>{words.LIMITS}</p>
    <p>默认立即起读 5 秒。多走两成时，落地后还会取参考速度与字段中较慢的一项。
    交接人和本人都要靠近同一处接线点，已在同批兵旁也算接近。时间不含出手和清完所需时间。</p>
    <p>能接、接手意愿、到位和收款是不同问题。己塔生命不高于 35% 只作提醒。
    对侧要有可见的资源或持续推进证据。没有可靠行动时可以先保命或找人协防。</p>
    <p>{words.MONEY}</p>
    <p>本页完全离线，切换片段或刷新会清空选择。答案和后续观察随文件提供，供自主练习。</p>
  </details>
  <details class="footnote" id="coverage">
    <summary>核对身份、分线起点与排除原因</summary><div id="scope"></div>
  </details>
</main>
<footer class="wrap">一号位发育路线　/　离线复盘　·　{label}</footer>
<script>{script}</script>
</body>
</html>
"""
