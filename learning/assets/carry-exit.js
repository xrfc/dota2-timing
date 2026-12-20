// No persistence. A link only identifies the observer and the original alert second.
const el = id => document.getElementById(id);
const make = (tag, content, cls) => {
  const n = document.createElement(tag);
  if (content != null) n.textContent = content;
  if (cls) n.className = cls;
  return n;
};
const words = (id, value) => { el(id).textContent = value; };
const pad = n => String(n).padStart(2, "0");
const clock = s => s == null ? "未见" : pad(Math.floor(s / 60)) + ":" + pad(s % 60);
const span = (a, b) => a === b ? clock(a) : clock(a) + "–" + clock(b);
const press = (n, value) => n.setAttribute("aria-pressed", String(value));
const each = (query, fn) => document.querySelectorAll(query).forEach(fn);
const tabs = ["a", "b"];
const pickList = ["chase", "cover", "push", "farm", "withdraw", "hold", "defend", "regroup"];
const bands = ["本人交手", "局部交手", "追击迹象", "掩护迹象", "持续警报", "受到塔伤", "本人打塔", "打兵打野", "正额收款"];
const sideName = i => i === 0 ? "甲方" : "乙方";
let side = 0, current, index = 0, selected = null, revealed = false, silence = 5;

function record(label, text) {
  const item = make("div", null, "record");
  item.append(make("strong", label), make("span", text));
  return item;
}
function metric(key, value) {
  const n = make("div");
  n.append(make("dt", key), make("dd", value));
  return n;
}
function rows(root, items) {
  el(root).replaceChildren(...items);
}

function switchTo(which, key, write = true) {
  side = which;
  const team = model.teams[side];
  const all = team.cases;
  const filter = el("arrived");
  const valid = c => c.at != null;
  filter.disabled = team.followed === 0;
  if (filter.disabled || (key != null && all.some(c => c.key === key && !valid(c)))) {
    filter.checked = false;
  }
  const items = filter.checked ? all.filter(valid) : all;
  current = items.find(c => c.key === key) || items.find(valid) || items[0];
  tabs.forEach((n, i) => press(el(n), i === side));
  const select = el("cases");
  select.replaceChildren(...items.map(c => {
    const option = make("option", clock(c.key) + "　" + c.tag);
    option.value = c.key;
    return option;
  }));
  if (current) select.value = current.key;
  else select.append(make("option", "没有可选信号"));
  select.disabled = !current;
  el("prev").disabled = !current || select.selectedIndex <= 0;
  el("next").disabled = !current || select.selectedIndex >= items.length - 1;
  words("role", team.role + "  15:00 前的身份仅用于事后回看。");
  words("count", all.length + " 个信号　·　" + team.followed + " 个可跟踪");
  if (write) {
    const hash = "#" + tabs[side] + (current ? "-" + current.key : "");
    if (location.hash !== hash) {
      try { history.replaceState(null, "", hash); }
      catch { location.hash = hash; }
    }
  }
  words("case-tag", sideName(side) + (current ? "　/　" + current.tag : ""));
  words("stage", current ? current.intro : "这方没有可跟踪的信号");
  words("approach", current && !current.review ? current.origin : "");
  el("play").hidden = !current?.review;
  el("empty").hidden = !!current?.review;
  words("empty", !current ? team.role : current.at == null ?
    "缺少到场证据。保留这个信号，跳过追击、撤出和后续收入判断。" :
    "已到观察边界，没有完整的后续秒。");
  reset();
}

function reset() {
  index = 0;
  selected = null;
  revealed = false;
  silence = 5;
  el("outcome").hidden = true;
  el("reveal").hidden = false;
  el("reveal").setAttribute("aria-expanded", "false");
  each("article details", d => { d.open = false; });
  for (const id of ["turn", "clues", "stricter", "risk-ranges", "packets", "areas", "now", "brief", "ticks", "strip", "changes",
                    "decision", "anchors", "compare", "tasks", "path", "clocks", "balance",
                    "range-time", "stats", "facts", "extra", "clock"]) {
    el(id).replaceChildren();
  }
  if (current?.review) renderPause();
}

function renderPause() {
  const point = current.pauses[index], v = point.facts;
  words("clock", clock(point.at));
  el("back").disabled = index === 0;
  el("forward").disabled = index + 1 === current.pauses.length;
  rows("stats", [metric("本人生命", v.hp), metric("队友生命", v.ally),
    metric("近处对手", v.foes), metric("其他友军", v.friends)]);
  rows("facts", [
    record("本人", v.actor), record("队友", v.partner),
    record("对手", v.enemies[0] || v.fog || "近处没有可核的对手，仍要留意视野外。"),
    record("塔区", v.towers.join(" ") || "附近未见可核的防御塔。"),
    record("线野", v.resources),
  ]);
  rows("extra", [make("p", "魔法 " + v.mana + "。" + v.damage),
    ...v.enemies.slice(1).map(text => make("p", text)),
    ...[v.fog].filter(Boolean).map(text => make("p", text)),
    make("p", "位移只检查已识别的类型。字段通过仍要核对目标、落点和施放条件。")]);
  words("ask", revealed ? "按这个时刻重看" : "这一秒，你会怎么做？");
  explain();
}

function explain() {
  const box = el("decision");
  const pick = current.pauses[index].decision;
  each("#picks button", b => press(b, b.dataset.choice === selected));
  box.replaceChildren();
  if (!selected && !revealed) {
    box.append(make("p", "留意队友的撤退方向、眼前对手和谁在扛塔。", "prompt"));
    return;
  }
  const lead = selected ? "你选了" + model.calls[selected] + "　·　" : "";
  box.append(make("h4", lead + "建议" + pick.title),
    make("p", pick.reason), make("p", pick.recheck, "condition"));
  const details = make("details");
  details.append(make("summary", "分别检查四条去路"));
  for (const key of ["chase", "cover", "push", "farm"]) {
    details.append(record(model.calls[key], pick.options[key]));
  }
  if (selected && selected !== pick.key && pick.options[selected]) details.open = true;
  box.append(details);
}

function seek(n) {
  index = Math.max(0, Math.min(current.pauses.length - 1, n));
  selected = null;
  renderPause();
  if (revealed) locate();
}

function jump(t, label) {
  if (t == null || t < current.at || t >= current.review.end) return make("span", label);
  const b = make("button", label);
  b.addEventListener("click", () => seek(t - current.at));
  return b;
}

function draw() {
  const info = current.review;
  const quiet = new Set(info.comparisons[silence].map(g => g.quiet));
  const gold = new Set(info.money.map(p => p.at));
  const first = info.timeline[0].at;
  const last = info.timeline.at(-1).at;
  const ticks = Math.min(5, last - first + 1);
  rows("ticks", Array.from({length: ticks}, (_, i) => make("span",
    clock(first + Math.round(i * (last - first) / Math.max(1, ticks - 1))))));
  const labels = make("div", null, "y-labels");
  const sheet = make("div", null, "columns");
  sheet.setAttribute("aria-hidden", "true");
  bands.forEach(b => labels.append(make("span", b)));
  for (const p of info.timeline) {
    const m = p.marks;
    const on = [m.outgoing || m.incoming, m.local, p.clues.includes("chase"),
      p.clues.includes("cover"), p.warning, m.tower_in, m.tower,
      m.creep || m.neutral, gold.has(p.at)];
    const column = make("div", null, quiet.has(p.at) ? "column quiet" : "column");
    const active = bands.filter((_, i) => on[i]);
    column.title = clock(p.at) + "　" + (active.join("、") || "未见对应事件");
    on.forEach(v => column.append(make("span", null, v ? "on" : "")));
    column.addEventListener("click", () => seek(p.at - current.at));
    sheet.append(column);
  }
  rows("strip", [labels, sheet]);
  const cursor = el("cursor");
  cursor.max = info.timeline.length - 1;
  words("range-time", span(info.timeline[0].at, info.timeline.at(-1).at) + "　·　虚线为暂离确认");
}

function locate() {
  const r = current.review;
  const row = r.timeline[index], at = row.at;
  el("cursor").value = index;
  el("cursor").setAttribute("aria-valuetext", clock(at));
  each(".column", (node, i) => node.classList.toggle("selected", i === index));
  const d = current.pauses[index].decision;
  const proof = Object.keys(model.hits).filter(k => row.marks[k])
    .map(k => model.hits[k] + " ×" + row.marks[k]);
  if (row.jump) proof.push("位置跳变");
  row.clues.forEach(k => proof.push(model.calls[k] + "迹象"));
  r.money.filter(p => p.at === at).forEach(p => proof.push(p.name + " +" + p.gold));
  rows("now", [make("strong", clock(at) + "　" + d.title),
    make("p", d.reason), make("p", "此秒随后　" + (proof.join(" · ") || "未见表中事件"))]);
}

function compare() {
  const groups = current.review.comparisons[silence];
  const list = [];
  each("#gaps button", b => press(b, Number(b.dataset.gap) === silence));
  if (!groups.length) list.push(make("p", "未记录到场后的局部英雄伤害，无法计算。"));
  for (const [i, g] of groups.entries()) {
    const item = make("div", null, "bout");
    item.append(make("h4", "第 " + (i + 1) + " 段　" + span(g.first, g.last)),
      record("暂离确认", clock(g.quiet)), record("再交手", clock(g.resumed)),
      record("其后正额", g.first_payment), record("新接触及命中", g.verified));
    list.push(item);
  }
  rows("compare", list);
  draw();
  locate();
}

function navpoints() {
  const r = current.review;
  const events = [];
  const append = (s, v) => {
    if (s != null && s >= current.at && s < r.end) events.push([s, v]);
  };
  append(current.at, "到场");
  for (const p of r.comparisons[5]) {
    append(p.last, "末次交手");
    append(p.quiet, "暂离 · 5 秒");
  }
  for (const e of r.warnings) append(e, "持续警报");
  const verbs = {"防御塔": "打塔", "兵线": "打兵", "野区": "打野"};
  for (const p of r.switches) append(p.hit, verbs[p.name]);
  events.sort((a, b) => a[0] - b[0]);
  rows("anchors", events.map(([t, name]) => jump(t, clock(t) + " " + name)));
  rows("changes", r.turns.map(p => jump(p.at, clock(p.at) + " " + p.call)));
}

function buildRoute() {
  const r = current.review;
  words("approach", current.origin);
  rows("brief", r.brief.map(line => make("p", line)));
  rows("turn", r.turn.map((t, i) => make("p", t, i ? "" : "opening")));
  rows("clues", r.clues.map(c => record(span(c.start, c.last) + " " + model.calls[c.kind], c.text)));
  rows("stricter", r.motion.map(t => make("p", t, "condition")));
  rows("risk-ranges", r.thresholds.map(t => make("p", t)));
  rows("tasks", r.switches.map(c => {
    const card = make("div", null, "mini");
    card.append(make("h4", c.name), record("首次建议", clock(c.offer)));
    if (c.name !== "防御塔") card.append(record("靠近", clock(c.contact)));
    card.append(record("打到", clock(c.hit)));
    return card;
  }));
  rows("areas", r.groups.map(g => record(span(g.first, g.last) + "　" + g.kind + " +" + g.gold,
    "接触 " + clock(g.contact) + "，离起点约 " + g.distance + "。" + g.caption)));
  if (!r.groups.length) el("areas").append(make("p", "此后未见与附近接触对上的线野收款。"));
  rows("path", r.legs.map(l => {
    const tags = [l.jump ? "位置跳变" : "", l.marks, l.near ? "附近有" + l.near : "",
      "首末相距约 " + l.distance];
    return record(span(l.start, l.last) + " " + l.name, tags.filter(Boolean).join(" · "));
  }));
  if (!r.legs.length) el("path").append(make("p", "没有完整的后续秒。"));
  rows("clocks", r.clocks.map(c => {
    const card = make("div", null, "mini");
    card.append(make("h4", c.label), make("strong", clock(c.start)),
      record("正额", c.first), record("线野", c.farm),
      record("有段内接触", c.linked), record("再要求段内命中", c.verified));
    return card;
  }));
  words("balance", [r.summary, r.later].filter(Boolean).join(" "));
  rows("packets", r.money.map(p => record(clock(p.at) + "　第 " + p.batch + " 批　" +
    p.name + " +" + p.gold, p.detail)));
  if (!r.money.length) el("packets").append(make("p", "到场后未见可归到本人的正额记录。"));
}

function reveal() {
  revealed = true;
  el("outcome").hidden = false;
  el("reveal").hidden = true;
  el("reveal").setAttribute("aria-expanded", "true");
  renderPause();
  navpoints();
  compare();
  buildRoute();
  el("timeline-title").focus({preventScroll: true});
  el("chart").scrollIntoView({block: "start"});
}

function fromHash() {
  const m = /^#([ab])(?:-([0-9]{3,4}))?$/.exec(location.hash);
  if (!m) switchTo(0, null, false);
  else switchTo(tabs.indexOf(m[1]), Number(m[2]), false);
}
function skip(step) {
  const select = el("cases");
  const o = select.options[select.selectedIndex + step];
  if (o) switchTo(side, Number(o.value));
}
tabs.forEach((k, i) => el(k).addEventListener("click", () => switchTo(i)));
el("cases").addEventListener("change", e => switchTo(side, Number(e.target.value)));
el("prev").addEventListener("click", () => skip(-1));
el("next").addEventListener("click", () => skip(1));
el("arrived").addEventListener("change", () => {
  const key = current?.at != null ? current.key : null;
  switchTo(side, key);
});
el("back").addEventListener("click", () => seek(index - 1));
el("forward").addEventListener("click", () => seek(index + 1));
el("cursor").addEventListener("input", e => seek(Number(e.target.value)));
el("reveal").addEventListener("click", reveal);
el("reset").addEventListener("click", () => {
  words("approach", "");
  reset();
  el("stage").focus({preventScroll: true});
  el("desk").scrollIntoView({block: "start"});
});
each("#gaps button", b => b.addEventListener("click", () => {
  silence = Number(b.dataset.gap);
  compare();
}));
for (const key of pickList) {
  const b = make("button", model.calls[key]);
  b.dataset.choice = key;
  press(b, false);
  b.addEventListener("click", () => { selected = key; explain(); });
  el("picks").append(b);
}
window.addEventListener("hashchange", fromHash);
fromHash();
