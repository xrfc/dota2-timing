// Local, deterministic rendering. All decisions and receipt checks were made in Python.
const byId = id => document.getElementById(id);
const nodes = (id, ...children) => byId(id).replaceChildren(...children);
const clock = t => [Math.floor(t / 60), t % 60].map(x => String(x).padStart(2, "0")).join(":");
const duration = n => n === null ? "未知" : Number(n.toFixed(1)) + " 秒";
const el = (tag, value, className) => {
  const out = document.createElement(tag);
  if (value !== undefined) out.textContent = value;
  if (className) out.className = className;
  return out;
};
const svg = (tag, attributes) => {
  const out = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) out.setAttribute(key, value);
  return out;
};
const goals = ["balanced", "map", "farm"];
const lessons = model.cases;
let index = 0;
let offset = 0;
let choice = "";
let goal = "balanced";
const lesson = () => lessons[index];
function current() {
  const p = lesson().prompts[offset];
  const lookup = id => model.table[id];
  return {at: p.at, status: p.status.map(lookup), cards: p.cards.map(lookup),
    variants: lookup(p.variants), allowed: lookup(p.allowed)};
}
const nameOf = key => current().cards.find(r => r.key === key)?.title ?? model.calls[key];
const icons = {
  tower: "M4 21h16M7 21l1-11h8l1 11M6 10l-1-6h4v3h6V4h4l-1 6H6M12 15v3",
  creep: "M3 6h16m-3-3 3 3-3 3M5 12h16m-3-3 3 3-3 3M3 18h16m-3-3 3 3-3 3",
  neutral: "M9 21v-4M3 17l4-6H5l4-8 4 8h-2l4 6H3M16 6l4 7h-2l3 5h-4m0 0v3"
};

function symbol(key) {
  const icon = svg("svg", {viewBox: "0 0 24 24", "aria-hidden": "true", width: 26, height: 26});
  icon.append(svg("path", {d: icons[key], fill: "none", stroke: "currentColor",
    "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round"}));
  return icon;
}

function meter(card, scale) {
  const visual = svg("svg", {viewBox: "0 0 320 12", preserveAspectRatio: "none",
    "aria-hidden": "true", class: "meter"});
  const part = (a, b, type) => {
    if (b > a) visual.append(svg("rect", {
      x: 320 * a / scale, y: 1, width: 320 * (b - a) / scale, height: 10, class: type, rx: 2
    }));
  };
  part(0, scale, "base");
  if (card.ready !== null) {
    const stop = Math.min(card.walk, card.edge ?? card.walk);
    const wait = card.wait ?? 0;
    part(0, stop, "walk");
    part(stop, stop + wait, "wait");
    part(stop + wait, card.ready, "walk");
    if (card.ready === 0) visual.append(svg("circle", {cx: 6, cy: 6, r: 5, class: "walk"}));
  }
  return visual;
}

function showCard(card, scale) {
  const block = el("article", undefined, "route " + card.key);
  const heading = el("div", undefined, "line");
  const title = el("h3", card.title);
  title.prepend(symbol(card.key));
  const metric = card.ready === null ? "未估时" : card.ready === 0 ? "已在附近" : duration(card.ready);
  heading.append(title, el("strong", metric));
  let summary = "步行 " + duration(card.walk);
  if (card.key === "tower") summary += " · 塔外等兵 " + duration(card.wait);
  else summary += " · 未计" + (card.key === "creep" ? "清线" : "打野") + "耗时";
  block.append(heading, meter(card, scale), el("p", summary, "muted"));
  card.facts.forEach((fact, i) => block.append(el("p", fact, i === 2 ? "risk" : "")));
  const button = el("button", "我选" + card.title, "pick");
  button.dataset.key = card.key;
  button.addEventListener("click", () => select(card.key));
  block.append(button);
  return block;
}

function setPressed(button, value) {
  button.setAttribute("aria-pressed", String(value));
}

function onward() {
  const extra = {tower: Number(byId("siege").value), creep: Number(byId("clear").value)};
  nodes("siege-value", duration(extra.tower));
  nodes("clear-value", duration(extra.creep));
  const wild = current().cards.find(r => r.key === "neutral");
  const rows = [el("p", "直接接近野怪 · " + duration(wild.ready))];
  for (const r of current().cards) {
    if (r === wild) continue;
    let msg = r.key === "creep" ? "先清线后转野 · " : r.title + "后转野 · ";
    if (r.extra === null) msg += "缺少可比路径";
    else {
      const delay = r.extra + extra[r.key];
      msg += duration(wild.ready + delay) + "，比直走多 " + duration(delay);
      if (r.onward) msg += "。转野途中有风险信号";
      if (wild.blocks.length || r.blocks.length) msg += "。这里只比较时间";
    }
    rows.push(el("p", msg));
  }
  nodes("onward", ...rows);
}

function explain() {
  const p = current();
  const limit = byId("budget").value;
  const options = p.variants[limit];
  const selected = options[goal];
  const allowed = p.allowed[limit];
  const mine = choice === "defer" ? "先处理风险" : nameOf(choice);
  const same = choice === selected.call || (choice === "defer" && !allowed.length);
  const heading = el("h3", nameOf(selected.call));
  const right = el("p", "你选了" + mine + (same ? "，与当前判断一致。" : "。可以对照下列条件。"));
  const parts = [heading, el("p", model.why[selected.reason])];
  if (selected.late) {
    const trial = selected.late;
    const change = trial.subject === "wave" ? "我方兵晚 1 秒到塔" : "接近建议目标多花 1 秒";
    const effect = trial.call === selected.call ? "仍倾向" : "会改选";
    parts.push(el("p", "若" + change + "，" + effect + nameOf(trial.call) + "。", "trial"));
  }
  nodes("verdict", ...parts, right);
  for (const button of byId("modes").children) setPressed(button, goal === button.dataset.goal);
  nodes("variants", goals.map(k => model.focus[k] + " · " + nameOf(options[k].call)).join("　/　"));
  nodes("reasons", ...p.cards.map(r => {
    const panel = el("div", undefined, "reason " + r.key);
    const labels = r.blocks.slice();
    if (r.wait > Number(limit)) labels.push("额外等兵超出设定");
    let status = labels.join("，");
    if (selected.call === r.key) status = "当前倾向";
    else if (allowed.includes(r.key)) status = "也可考虑";
    else if (!status) status = "先处理当前风险或塔压";
    panel.append(el("h3", r.title), el("p", status), el("p", r.flip, "muted"));
    if (selected.call === r.key) panel.classList.add("preferred");
    return panel;
  }));
  onward();
}

function focusSection(id) {
  const element = byId(id);
  element.focus({preventScroll: true});
  element.scrollIntoView({block: "start"});
}

function select(key) {
  choice = key;
  for (const button of document.querySelectorAll(".pick")) setPressed(button, key === button.dataset.key);
  setPressed(byId("defer"), key === "defer");
  byId("answer").hidden = false;
  byId("reveal").hidden = false;
  byId("outcome").hidden = true;
  explain();
  focusSection("judgment");
}

function list(id, entries, empty) {
  const rows = entries.map(([at, detail]) => {
    const row = el("div", undefined, "row");
    const button = el("button", clock(at));
    button.setAttribute("aria-label", "在 " + clock(at) + " 重选");
    button.addEventListener("click", () => showPause(index, at));
    row.append(button, el("p", detail));
    return row;
  });
  nodes(id, ...(rows.length ? rows : [el("p", empty, "muted")]));
}

function reveal() {
  const a = lesson().reveal;
  const item = model.later[a.next[offset]];
  byId("reveal").hidden = true;
  byId("outcome").hidden = false;
  showScope();
  nodes("after", "从 " + clock(current().at) + " 往后看");
  nodes("whole", "整段回放 · 从 " + clock(lesson().prompts[0].at) + " 起");
  nodes("hit", item.hit);
  nodes("first", item.first);
  nodes("proved", item.strict);
  nodes("cut", a.end);
  nodes("sum", a.total);
  for (const key of ["opening", "prior", "contacts", "fire"]) nodes(key, a[key]);
  list("changes", a.changes, "本段没有改判。");
  list("forecasts", a.forecasts, "本段没有可外推的来兵轨迹。已有兵到塔时无需等待。");
  list("legs", a.legs, "本段未见本人打塔、兵或野怪。");
  nodes("packets", ...a.packets.map(r => el("p", r)));
  byId("ledger").hidden = !a.packets.length;
  const time = byId("time");
  time.max = lesson().prompts.length - 1;
  time.value = offset;
  time.disabled = time.max === "0";
  nodes("clock", clock(current().at));
  focusSection("after");
}

function showPause(i, at, initial = false) {
  index = (i + lessons.length) % lessons.length;
  offset = Math.max(0, lesson().prompts.findIndex(p => p.at === at));
  goal = "balanced";
  choice = "";
  byId("case").selectedIndex = index;
  byId("budget").value = "4";
  byId("siege").value = byId("clear").value = "4";
  byId("lesson").hidden = false;
  byId("answer").hidden = byId("outcome").hidden = byId("coverage").hidden = true;
  byId("ledger").open = byId("detour").open = byId("coverage").open = false;
  byId("time").max = byId("time").value = 0;
  for (const key of ["verdict","reasons","variants","hit","first","proved","legs","forecasts",
    "packets","opening","prior","changes","cut","sum","fire","contacts","onward","clock",
    "sources","whole","after"]) {
    nodes(key);
  }
  setPressed(byId("defer"), false);
  const p = current();
  const scale = Math.max(2, ...p.cards.map(r => 2 * Math.ceil((r.ready ?? 0) / 2)));
  nodes("scale", "同一刻度 0–" + scale + " 秒");
  nodes("quick", ...p.cards.map(r => {
    const summary = el("div");
    summary.append(el("span", r.title), meter(r, scale), el("strong", duration(r.ready)));
    return summary;
  }));
  nodes("stamp", clock(p.at));
  nodes("step", offset ? "重新暂停" : "战后暂停");
  nodes("lead", lesson().lead);
  nodes("status", ...p.status.map(s => el("span", s)));
  nodes("cards", ...p.cards.map(r => showCard(r, scale)));
  for (const button of document.querySelectorAll(".pick")) setPressed(button, false);
  if (!initial) {
    const token = lesson().id + (offset ? "-" + p.at : "");
    history.replaceState(null, "", "#" + token);
    focusSection("stamp");
  }
}

function chooseHash() {
  const hash = location.hash.slice(1);
  const i = lessons.findIndex(c => hash === c.id || hash.startsWith(c.id + "-"));
  showPause(Math.max(i, 0), Number(hash.split("-")[3]), true);
}

function showScope() {
  byId("coverage").hidden = false;
  nodes("sources");
  for (const group of model.scope) {
    byId("sources").append(el("h3", group.name), el("p", group.summary));
    for (const line of group.signals) byId("sources").append(el("p", line, "muted"));
  }
}

function start() {
  if (!lessons.length) {
    document.querySelector("nav").hidden = true;
    byId("empty").hidden = false;
    showScope();
    return;
  }
  lessons.forEach((item, i) => {
    const opt = el("option", String(i + 1).padStart(2, "0") + "　" + item.caption);
    opt.value = item.id;
    byId("case").append(opt);
  });
  byId("case").addEventListener("change", e => showPause(e.target.selectedIndex));
  byId("prev").addEventListener("click", () => showPause(index - 1));
  byId("next").addEventListener("click", () => showPause(index + 1));
  byId("defer").addEventListener("click", () => select("defer"));
  byId("reset").addEventListener("click", () => showPause(index, current().at));
  byId("again").addEventListener("click", () => showPause(index));
  for (const b of byId("modes").children) {
    b.addEventListener("click", () => { goal = b.dataset.goal; explain(); });
  }
  byId("budget").addEventListener("change", explain);
  for (const id of ["siege","clear"]) byId(id).addEventListener("input", onward);
  byId("reveal").addEventListener("click", reveal);
  byId("time").addEventListener("input", e => {
    nodes("clock", clock(lesson().prompts[e.target.value].at));
  });
  byId("retry").addEventListener("click", () => {
    showPause(index, lesson().prompts[byId("time").value].at);
  });
  window.addEventListener("hashchange", chooseHash);
  chooseHash();
}

start();
