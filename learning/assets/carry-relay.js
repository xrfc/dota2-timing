// Offline player. The Python comparison supplies every verdict and each leg of a trip.
const $ = id => document.getElementById(id);
const put = (id, ...items) => $(id).replaceChildren(...items);
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function svg(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k,v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}
function button(text, action, cls) {
  const node = el("button", text, cls);
  node.addEventListener("click", action);
  return node;
}
function focusOn(id) {
  $(id).focus({preventScroll: true});
  $(id).scrollIntoView({block: "start"});
}
const clock = n => [Math.floor(n / 60), n % 60].map(v => String(v).padStart(2, "0")).join(":");
const sec = n => n === null ? "未知" : Number(n.toFixed(1)) + " 秒";
const signed = n => n === null ? "未知" : Math.abs(n) < .05 ? "刚好用尽" :
  (n > 0 ? "余 " : "差 ") + sec(Math.abs(n));
const routes = ["camp", "back", "split"];
const cases = model.cases;
let index = 0, offset = 0, choice = "";
const episode = () => cases[index];
const pause = () => episode().prompts[offset];
const decode = (table, refs) => Object.fromEntries(
  Object.entries(refs).map(([k, ref]) => [k, table[ref]])
);
const facts = () => decode(model.facts, pause().facts);
const scale = () => $("longer").checked ? "1.2" : "1";
const dwell = () => Number($("dwell").value);
const strict = () => Number($("strict").checked);
const travel = () => model.clocks[pause().clocks][scale()];
function decision(stay = dwell(), factor = scale(), onlyHere = strict()) {
  const table = model.trials[pause().trials];
  return model.answers[table[[stay, factor, onlyHere].join("/")]];
}
const title = code => code === "camp" && facts().started ? "续打第二组再回线" : model.calls[code];
const symbols = {
  camp: "M9 21v-4M3 17l4-6H5l4-8 4 8h-2l4 6H3M16 6l4 7h-2l3 5h-4m0 0v3",
  back: "M9 4 3 10l6 6M3 10h11a6 6 0 0 1 6 6v4",
  split: "M5 20v-6a3 3 0 0 1 3-3h8a3 3 0 0 0 3-3V4m-4 4 4-4 4 4M5 11V4M1 8l4-4 4 4M19 16v4"
};
function symbol(key) {
  const icon = svg("svg", {viewBox: "0 0 24 24", width: 25, height: 25, "aria-hidden": true});
  icon.append(svg("path", {d: symbols[key], stroke: "currentColor", fill:"none",
    "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round"}));
  return icon;
}

// A shared ruler. Times remain legible as text with or without the chart.
function ruler(parts, eta, end) {
  const bar = svg("svg", {viewBox: "0 0 304 24", class: "ruler", preserveAspectRatio:"none",
    "aria-hidden": true});
  const x = t => 2 + 300 * t / end;
  function part(start, length, key) {
    bar.append(svg("rect", {x: x(start), y: 6, width: 300 * length / end, height: 12, rx: 3, class:key}));
  }
  part(0, end, "track");
  if (!parts.includes(null)) {
    let at = 0;
    parts.forEach((length, i) => {
      if (length) part(at, length, ["out", "dwell", "via"][i]);
      at += length;
    });
    bar.append(svg("circle", {cx:x(at), cy:12, r:3.5, class:"stop"}));
  }
  if (eta !== null) bar.append(svg("line", {x1:x(eta), x2:x(eta), y1:0, y2:24, class:"deadline"}));
  return bar;
}
function teammate(m) {
  const row = el("div", undefined, "mate");
  row.append(el("strong", "队友 " + m.label + " · " + m.state), el("span", m.motion),
    el("span", m.gap), el("span", m.detail), el("span",
      m.walks[scale()] === 0 ? "已在范围内" : "若出发需 " + sec(m.walks[scale()])));
  return row;
}
function roster(v, first) {
  const others = v.allies.filter(m => m !== first);
  put("nearest", first ? teammate(first) :
    (v.wave_no ? "未见可核的队友站位" : "未见来兵，先等接线位置明确"));
  $("team").hidden = !others.length;
  put("mates", ...others.map(teammate));
}
function paths(v, helper) {
  const c = travel();
  const legs = [c.out, dwell(), c.via];
  const walk = helper ? helper.walks[scale()] : null;
  return [
    {key:"camp", parts:legs, time:legs.includes(null) ? null : c.out + dwell() + c.via,
      timing:"去野 " + sec(c.out) + " ＋ 停 " + sec(dwell()) + " ＋ 转线 " + sec(c.via),
      detail:v.camp, label:v.started ? "续打再回" : "再打一组"},
    {key:"back", parts:[c.direct], time:c.direct,
      timing: c.leave === null ? "现在出发 · 余量未知" : "现在出发 · " + signed(c.leave),
      detail:v.back, label:"自己回去接"},
    {key:"split", parts:[walk], time:walk,
      timing:helper ? "队友 " + helper.label + " · " + helper.state : "缺少队友位置",
      detail:v.stay, label:"留在另一侧"}
  ];
}
function cards(answer) {
  const v = facts();
  const helper = v.allies.find(m => m.label === answer?.ally) ?? v.allies[0];
  roster(v, helper);
  const rows = paths(v, helper);
  const end = Math.max(5, ...[v.eta, ...rows.map(p => p.time)].map(t => 5 * Math.ceil((t ?? 0) / 5)));
  put("scale", "0–" + end + " 秒");
  put("cards", ...rows.map(r => {
    const box = el("article", undefined, "route " + r.key);
    const h = el("h3");
    h.append(symbol(r.key), title(r.key));
    const stat = el("div", undefined, "stat");
    stat.append(el("strong", r.time === 0 ? "已在范围内" : sec(r.time)),
      el("span", r.key === "split" ? "队友脚程" : "本人用时"));
    const pick = button(r.label, () => choose(r.key), "pick");
    pick.setAttribute("aria-pressed", String(choice === r.key));
    box.append(h, stat, ruler(r.parts, v.eta, end), el("p", r.timing, "timing"),
      el("p", r.detail, "muted"), pick);
    return box;
  }));
  $("defer").setAttribute("aria-pressed", String(choice === "defer"));
}

function advise() {
  const d = decision(), c = travel();
  cards(d);
  put("value", sec(dwell()));
  const picked = choice === "defer" ? "先确认情况" : title(choice);
  put("pick", "你选了「" + picked + "」" +
    (d.call === choice ? " · 与当前建议一致" :
      d.available.includes(choice) ? " · 这条路也满足当前条件" : ""));
  put("call", title(d.call));
  put("why", model.why[d.reason]);
  put("trade", facts().trade);
  const limit = c.room === null ? "无法给出绕野时限" :
    c.room <= 0 ? "仅绕路就会用完进圈前的时间" :
      "绕野停留要少于 " + sec(c.room) + "，当前" + signed(c.room - dwell());
  let time = "直回" + signed(c.leave);
  if (c.leave !== null && c.leave >= 0 && c.direct > 0) {
    time += "。若原地等，按整秒估算最迟 " + clock(pause().at + Math.floor(c.leave)) + " 动身";
  }
  put("threshold", time + "。 " + limit + "。兵速或站位变了就重算。" +
    (dwell() ? "" : "零秒只试算走位，未计打野时间。"));
  put("fallback", d.fallback ? "若交接落空，其他条件不变，建议" +
    title(d.fallback.call) + "。" + model.why[d.fallback.reason] : "");
  put("reasons", ...routes.map(k => {
    const text = d.blocks[k].map(s => model.blocks[s]).join("、");
    const item = el("div", undefined, "reason" + (d.call === k ? " preferred" : ""));
    const message = text || (d.call === k ? "优先考虑" :
      d.available.includes(k) ? "条件也满足" : "先处理上方问题");
    item.append(el("h3", title(k)), el("p", message));
    return item;
  }));
  const other = [
    [scale() === "1" ? "步行多用两成" : "恢复直行", decision(dwell(), scale() === "1" ? "1.2" : "1")],
    [strict() ? "接受持续靠近" : "只信到位", decision(dwell(),scale(), 1-strict())]
  ];
  put("alternate", "其余条件相同，" + other.map(([test,a]) => test + "时建议" + title(a.call)).join("，") + "。");
}
function choose(key) {
  choice = key;
  $("answer").hidden = false;
  advise();
  focusOn("verdict");
}
function defaults() {
  $("dwell").value = 4;
  $("longer").checked = $("strict").checked = false;
}
function timeline(key, rows, empty) {
  put(key, ...rows.map(r => {
    const line = el("div", undefined, "event");
    const note = el("div", r.text);
    if (r.note) note.append(el("p", r.note, "muted"));
    line.append(button(clock(r.at), () => select(index, r.at)), note);
    return line;
  }));
  if (!rows.length) put(key, el("p", empty, "muted"));
}
function reveal() {
  const a = episode().reveal;
  const r = decode(model.later, a.next[offset]);
  const fill = (id, rows) => put(id, ...rows.map(t => el("p", t)));
  $("reveal").hidden = false;
  put("after", "从 " + clock(pause().at) + " 往后看");
  put("course", r.title);
  put("window-note", r.window);
  put("handoff", r.handoff);
  fill("movement", r.movement.length ? r.movement : ["没有可核的转向或打野动作。"]);
  fill("visits", r.visits);
  fill("entries", r.wave);
  put("first", r.first);
  put("earned", r.earned);
  put("cut", a.cut);
  put("whole", "整段回看 · " + clock(episode().prompts[0].at) + " 起");
  timeline("changes", a.changes);
  timeline("actions", a.actions, "截至本段结束未核到动作。");
  put("total", a.total);
  fill("packets", a.packets.length ? a.packets : ["未见入账。"]);
  $("time").max = episode().prompts.length - 1;
  $("time").value = offset;
  put("clock", clock(pause().at));
  focusOn("after");
}
function resetReveal() {
  defaults();
  $("answer").hidden = $("reveal").hidden = $("coverage").hidden = true;
  $("coverage").open = $("team").open = $("ledger").open = false;
  $("time").max = $("time").value = 0;
  for (const id of ["edge","value","pick","call","why","trade","threshold","fallback","reasons","alternate",
    "after","window-note","handoff",
    "course","movement","visits","entries","first","earned","clock","cut","whole","changes",
    "actions","total","packets","scope"]) put(id);
}
function neighbors() {
  const links = [];
  for (const p of episode().pairs) {
    const i = cases.findIndex(c => c.id === p.id);
    if (i < 0) continue;
    const label = p.label + " · " + clock(cases[i].prompts[0].at) + " ↗";
    links.push(button(label, () => select(i)));
  }
  $("pairs").hidden = links.length === 0;
  put("related", ...links);
}
function select(i, time, initial = false) {
  index = (i + cases.length) % cases.length;
  offset = Math.max(0, episode().prompts.findIndex(p => p.at === time));
  choice = "";
  $("lesson").selectedIndex = index;
  resetReveal();
  const v = facts();
  put("step", offset ? "逐秒重选" : "换区暂停");
  put("stamp", clock(pause().at));
  for (const id of ["actor","wave","tower","pressure"]) put(id, v[id]);
  put("origin", episode().lead);
  put("eta", v.eta === null ? "进圈时间未知" : !v.eta ? "已在塔旁" : sec(v.eta) + "后进圈");
  cards();
  neighbors();
  if (!initial) {
    history.replaceState(null, "", "#" + episode().id + (offset ? "-" + pause().at : ""));
    focusOn("stamp");
  }
}
function seek() {
  const hash = location.hash.slice(1);
  const i = cases.findIndex(c => hash === c.id || hash.startsWith(c.id + "-"));
  select(Math.max(0, i), i < 0 ? undefined : Number(hash.split("-")[3]), true);
}
function step(delta) {
  const p = episode().prompts[offset + delta];
  if (p) select(index, p.at);
  else put("edge", delta > 0 ? "到本段最后一秒" : "已在开头");
}
function scope() {
  $("coverage").hidden = false;
  put("scope");
  for (const g of model.scope) {
    $("scope").append(el("h3", g.name), el("p",g.summary));
    if (g.signals.length) $("scope").append(el("p", g.signals.join("　/　"), "muted"));
  }
}
function start() {
  if (!cases.length) {
    $("empty").hidden = false;
    scope();
    return;
  }
  $("desk").hidden = $("picker").hidden = false;
  cases.forEach((c,i) => {
    const item = el("option", String(i + 1).padStart(2,"0") + "　" + c.caption);
    item.value = c.id;
    $("lesson").append(item);
  });
  $("lesson").addEventListener("change", event => select(event.target.selectedIndex));
  $("prev").addEventListener("click", () => select(index - 1));
  $("next").addEventListener("click", () => select(index + 1));
  $("earlier").addEventListener("click", () => step(-1));
  $("later").addEventListener("click", () => step(1));
  $("defer").addEventListener("click", () => choose("defer"));
  $("defaults").addEventListener("click", () => {defaults(); advise();});
  $("reset").addEventListener("click", () => select(index, pause().at));
  $("again").addEventListener("click", () => select(index));
  $("dwell").addEventListener("input", advise);
  for (const id of ["longer","strict"]) $(id).addEventListener("change", advise);
  $("open").addEventListener("click", () => {reveal(); scope();});
  $("time").addEventListener("input", () => put("clock", clock(episode().prompts[$("time").value].at)));
  $("retry").addEventListener("click", () => select(index,episode().prompts[$("time").value].at));
  window.addEventListener("hashchange", seek);
  seek();
}

start();
