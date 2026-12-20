// All choices are precomputed against frozen observations. Only the display changes here.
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

const cases = model.cases;
let index = 0, offset = 0, pick = "";
const episode = () => cases[index];
const pause = () => episode().prompts[offset];
const decode = (table, refs) => Object.fromEntries(
  Object.entries(refs).map(([k, ref]) => [k, table[ref]])
);
const facts = () => decode(model.facts, pause().facts);
const settings = ["channel", "delay", "detour", "cover"];
function config() {
  return settings.map(id => $(id).value);
}
function answer(args = config()) {
  return model.answers[model.trials[pause().trials][args.join("/")]];
}
const icons = {
  tp: "M3 17a10 4 0 0 0 18 0M8 6 12 2l4 4M12 2v14M4 10l2 3M20 10l-2 3",
  cover: "M4 12a4 4 0 0 1 8 0 4 4 0 0 1-8 0M1 22a7 6 0 0 1 14 0M14 4h8m-3-3 3 3-3 3M16 10a4 4 0 0 1 0 7m2 1a5 5 0 0 1 4 4",
  local: "M2 21h20M4 21V9l-2-3V3h3v3h3V3h3v3l-2 3v12M15 18v-4m0 0c-2-5 3-10 7-11 1 4-1 10-7 11zm0 0 3-5"
};
function heading(code, title) {
  const icon = svg("svg", {viewBox:"0 0 24 24", width:24, height:24, "aria-hidden":"true"});
  icon.append(svg("path", {d:icons[code], fill:"none", stroke:"currentColor", "stroke-width":1.7,
    "stroke-linecap":"round", "stroke-linejoin":"round"}));
  const h = el("h3");
  h.append(icon, title);
  return h;
}
function group(title, spans, tag = "div") {
  const box = el(tag);
  box.append(el("h3", title));
  for (const s of spans) box.append(el("p",s));
  return box;
}

function reset() {
  for (const id of settings) $(id).selectedIndex = 0;
}
function select(i, t, first = false) {
  index = (i + cases.length) % cases.length;
  offset = Math.max(0,episode().prompts.findIndex(p => p.at === t));
  $("lesson").selectedIndex = index;
  $("analysis").hidden = true;
  $("coverage").hidden = true;
  $("coverage").open = false;
  put("scope");
  $("evidence").open = $("before").open = false;
  $("wait").setAttribute("aria-pressed","false");
  pick = "";
  reset();
  hideOutcome();
  for (const id of ["verdict","budget","flips","pairs"]) put(id);
  slate();
  cards();
  details();
  if (!first) {
    history.replaceState(null,"","#"+episode().id+(offset ? "-"+pause().at : ""));
    focusOn("slate");
  }
}
function seek() {
  const hash = location.hash.slice(1);
  const i = cases.findIndex(c => c.id === hash || hash.startsWith(c.id + "-"));
  select(Math.max(i,0),i === -1 ? undefined : Number(hash.split("-")[3]),true);
}
function scope() {
  $("coverage").hidden = false;
  put("scope");
  for (const entry of model.scope) {
    const part = group(entry.name,[entry.summary]);
    if (entry.index.length) {
      const indexes = el("ul");
      indexes.append(...entry.index.map(s => el("li",s)));
      part.append(indexes);
    }
    $("scope").append(part);
  }
}
function start() {
  if (!cases.length) {
    $("empty").hidden = false;
    scope();
    $("coverage").open = true;
    return;
  }
  $("desk").hidden = $("picker").hidden = false;
  cases.forEach((c,i) => {
    const item = el("option",String(i+1).padStart(2,"0") + "　" + c.caption);
    item.value = c.id;
    $("lesson").append(item);
  });
  $("lesson").addEventListener("change", e => select(e.target.selectedIndex));
  $("prev").addEventListener("click",() => select(index-1));
  $("next").addEventListener("click",() => select(index+1));
  $("back").addEventListener("click",() => select(index,pause().at-1));
  $("forward").addEventListener("click",() => select(index,pause().at+1));
  $("restart").addEventListener("click",() => select(index));
  $("wait").dataset.pick = "wait";
  $("wait").addEventListener("click",() => choose("wait"));
  $("reset").addEventListener("click",() => {reset(); advise();});
  $("reveal").addEventListener("click",() => {
    reveal();
    if (!$("actual").hidden) scope();
  });
  for (const id of ["retry","again"]) $(id).addEventListener("click",() => select(index,pause().at));
  for (const id of settings) $(id).addEventListener("change",advise);
  window.addEventListener("hashchange",seek);
  seek();
}
start();

function details() {
  const v = facts();
  const anchors = el("div",undefined,"audit");
  const speed = (v.speed === null ? "脚程待核" : v.basis + " " + v.speed + " / 秒");
  anchors.append(el("p",v.actor + "。"+ speed + "，" + v.direct + "。"));
  for (const a of v.anchors) {
    anchors.append(group(a.name + " · " + a.state, [
      a.health + "。落点" + a.land + "。落地后走 " + a.gap + "，" + a.route + "。"
    ]));
  }
  const crew = el("div",undefined,"audit");
  for (const m of v.people) {
    const label = m.label === episode().old ? "原接线人 " : "队友 ";
    crew.append(group(label + m.label + " · " + m.state, [
      m.detail + " · " + m.motion,
      m.gap + " · 脚程 " + sec(m.walks["1"]) + "，多两成 " + sec(m.walks["1.2"])
    ]));
  }
  const cols = el("div",undefined,"columns");
  cols.append(anchors,crew);
  put("details",ruler(v,["5","0","0"]),cols,el("p",
    "默认 5 秒读条。脚程不等于接线意愿。未见近险也不能保证落点安全。", "muted"));
}
function nameOf(a) {
  if (a.call === "tp") return model.calls.tp + " · 塔 " + a.best.via;
  if (a.call === "cover") return "让队友 " + a.ally + " 接线" + (a.local ? "，" + model.calls[a.local] : "");
  return model.calls[a.call];
}
function explain(a) {
  const v = facts();
  const list = [];
  if (a.tp === "before" || a.tp === "relief")
    list.push("经塔 " + a.best.via + "，合计 " + sec(a.best.time) + "。" +
      (a.tp === "before" ? "相对前兵" + signed(a.best.spare) + "。" : "已过前兵时限，只看减压。"));
  else list.push("传塔 · " + model.gates[a.tp] + "。");
  if (a.tp === "before" && a.ally) {
    list.push("若要保留传塔后手，继续等候的上限为 " + sec(a.best.spare) + "。接线人转身就重算。");
  }
  if (a.ally) {
    const m = v.people.find(p => p.label === a.ally);
    list.push("队友 " + a.ally + " " + m.state + "，" + m.motion + "。");
  } else list.push(config()[3] === "none" ? "这次撤掉另一人接线的假设。" : "在当前条件下没有可靠的接替者。");
  list.push(a.local === "trade" ? "离开会中断这一侧的推进机会。" :
    a.local === "farm" ? "离开要放下眼前的野怪，不能确定会少赚多少。" :
    "没有足够依据确认留在对侧能拿到什么。");
  return list;
}
function advise() {
  const a = answer(), args = config();
  const chosen = pick === "wait" ? "暂缓 / 先叫支援" : model.calls[pick];
  put("verdict",el("small","你的选择 · " + chosen),
    el("h3",nameOf(a)),el("p",model.why[a.reason]),
    ...explain(a).map(s => el("p",s,"reason")));
  put("budget",ruler(facts(),args));
  const flips = [];
  for (const [i,value,label] of [[0,"3","读条 3 秒"],[0,"5","读条 5 秒"],
        [1,"0","立即读条"],[1,"2","再等 2 秒"],[1,"4","再等 4 秒"],[1,"6","再等 6 秒"],
        [2,"0","走直路"],[2,"1","多走两成"],[3,"present","只认已到场"],
        [3,"moving","也看在途"],[3,"none","无人接手"]]) {
    if (value === args[i]) continue;
    const other = args.slice();
    other[i] = value;
    const b = answer(other);
    if (nameOf(a) === nameOf(b) && a.reason === b.reason) continue;
    const result = nameOf(b) === nameOf(a) ? model.gates[b.tp] : nameOf(b);
    flips.push(button(label + " → " + result, () => {
      $(settings[i]).value = value;
      advise();
      focusOn("trialTitle");
    }));
  }
  put("flips", el("strong", flips.length ? "只改一项，看看为什么改判" :
    "本题只改一项，当前建议不变。"), ...flips);
}
function hideOutcome() {
  $("actual").hidden = true;
  $("reveal").setAttribute("aria-expanded","false");
  put("reveal","揭晓实际走向与收款");
  for (const k of ["changes","ledger","outcome"]) put(k);
  for (const section of $("actual").querySelectorAll("details")) section.open = false;
}
function choose(route) {
  pick = route;
  for (const b of document.querySelectorAll("[data-pick]"))
    b.setAttribute("aria-pressed",String(b.dataset.pick === route));
  $("analysis").hidden = false;
  hideOutcome();
  advise();
  pairs();
  focusOn("trialTitle");
}
function reveal() {
  if (!$("actual").hidden) {
    hideOutcome();
    return;
  }
  const s = episode().reveal;
  const r = decode(model.later,s.next[offset]);
  const batches = el("div",undefined,"receipts");
  for (const [label,value] of [["本人首批收款",r.first], ["首批可核的线野收入",r.earned],
                              ["跳变后首批线野收入",s.after !== r.earned ? s.after : null]]) {
    if (value) batches.append(group(label,[value]));
  }
  const route = group("施放、落点与同批兵",[s.cast,r.wave,...r.visits, ...r.compare]);
  const towers = group("两边的塔与眼前的野",[r.home,r.opposite,r.farm]);
  const columns = el("div",undefined,"columns");
  columns.append(route,towers);
  put("outcome",el("p","从 " + clock(pause().at) + " 重查接线和实收。施放与跳变按本段完整记录。"),
    batches,columns,el("p",s.stop,"muted"),el("p",
    "同类出手无法锁定具体单位。塔血的随后变化不能证明哪种选择更好。","muted"));
  put("ledger",group("本人动作",s.actions),group("实际收到",s.received));
  put("changes",...s.changes.map(s => el("li",s)));
  $("actual").hidden = false;
  $("reveal").setAttribute("aria-expanded","true");
  put("reveal","收起实际走向");
  focusOn("observed");
}
function pairs() {
  put("pairs");
  for (const pair of episode().pairs) {
    const other = cases.findIndex(c => c.id === pair.id);
    if (other !== -1) $("pairs").append(button("对照 · " + pair.label,() => select(other)));
  }
}
function row(label, value, hint, critical) {
  const box = el("div", undefined, critical ? "critical" : "");
  box.append(el("span",label), el("strong",value), el("small",hint));
  return box;
}
function slate() {
  const c = episode(), v = facts();
  put("count", "暂停 " + String(index + 1).padStart(2,"0") + " / " + cases.length);
  put("stamp", clock(pause().at));
  $("back").disabled = $("restart").disabled = !offset;
  $("forward").disabled = offset + 1 === c.prompts.length;
  put("stats",
    row(v.lane.replace("侧","") + " · 进圈", v.eta ? sec(v.eta) : "已到塔旁",
      "同批 " + v.count + " 只 · 已进圈 " + v.inside),
    row("本人直接步行", sec(v.walk), "预计晚 " + sec(v.walk - v.eta), true),
    row("目标己塔 · 余血", v.hp, "近 4 秒" + v.loss, v.falling || v.low)
  );
  put("trigger", "原接线人 · 队友 " + c.old + " " + v.failure + "。");
  put("pressure", v.tower);
  put("origin", c.lead + " 交接为当时的可行安排，队内沟通未知。");
  put("history", ...c.history.map(r => {
    const li = el("li");
    li.append(el("strong",clock(r.at)), el("span",r.what));
    return li;
  }));
}
function act(key, text) {
  const node = button(text, () => choose(key));
  node.dataset.pick = key;
  node.setAttribute("aria-pressed", "false");
  return node;
}
function pillar(code, title) {
  const card = el("article",undefined,"card");
  card.append(heading(code, title));
  return card;
}
function cards() {
  const v = facts(), old = episode().old;
  const tp = pillar("tp","交 TP 补位");
  tp.append(el("strong",v.gate.state), el("p",v.gate.detail,"muted"), el("p",v.actor));
  for (const a of v.anchors.slice(0,3)) {
    const s = a.clear ? "5 秒读条 + " + sec(a.walk) + "步行" : a.state;
    tp.append(el("p",a.name + " · " + s, a.clear ? "tip" : "warning"));
  }
  if (v.anchors.length > 3) tp.append(el("p","下方可查看全部 " + v.anchors.length + " 个落点。","muted"));
  tp.append(act("tp","交 TP"));
  const help = pillar("cover","换人接线");
  const people = v.people.filter(m => m.label !== old);
  const ready = people.filter(m => m.ready && !(m.moving && v.falling));
  help.append(el("strong",ready.length ? "另有 " + ready.length + " 人具备接线条件" : "未见明确接替者"));
  const self = v.people.find(m => m.label === old);
  help.append(el("p","原接线人 " + (self ? self.motion : "位置待核"),"muted"));
  for (const m of people) {
    const status = m.moving && v.falling ? "塔已掉血，仍在路上" : m.state;
    const desc = "队友 " + m.label + " · " + status + " · 脚程 " + sec(m.walks["1"]);
    help.append(el("p",desc,ready.includes(m) ? "tip" : ""));
  }
  help.append(act("cover","换人接手"));
  const local = pillar("local","留在对侧");
  for (const item of [v.trade, v.farm]) {
    local.append(el("strong",item.title),el("p",item.detail));
  }
  const buttons = el("div",undefined,"duo");
  buttons.append(act("trade","压塔"),act("farm","发育"));
  local.append(buttons);
  put("options",tp,help,local);
}

// A common clock for the walking lower bound and every hypothetical landing.
// The vertical notch marks the front creep, including the case where it is here.
function bar(name, eta, wait, channel, walk, end, issue) {
  const track = el("div",undefined,"track" + (issue ? " risky" : ""));
  const ruler = svg("svg", {viewBox:"0 0 320 22", preserveAspectRatio:"none", "aria-hidden":"true"});
  const x = n => 3 + 314 * n / end;
  function rect(at, length, cls) {
    if (length) ruler.append(svg("rect",{x:x(at),y:5,width:314 * length / end,height:12,rx:2,class:cls}));
  }
  rect(0,end,"base");
  if (walk !== null) {
    rect(0,wait,"delay");
    rect(wait,channel,"cast");
    rect(wait + channel,walk,"walk");
  }
  ruler.append(svg("path",{d:"M" + x(eta) + " 0v22", class:"mark"}));
  const total = walk === null ? null : wait + channel + walk;
  track.append(el("span",name),ruler,el("span",sec(total) + " · " +
    (total === null ? "待核" : signed(eta - total))));
  return track;
}
function ruler(v, args) {
  const [channel, delay, detour] = args.slice(0,3).map(Number);
  const speed = detour ? "slow" : "walk";
  const end = Math.max(1, v.eta, v[speed], ...v.anchors.map(a => a[speed] === null ? 0 :
    a[speed] + channel + delay));
  const box = el("div",undefined,"graph");
  box.append(el("h3","到接线点还要多久"));
  const legend = el("div",undefined,"legend");
  for (const [name,key] of [["等候","delay"],["读条","cast"],["步行","walk"],["前兵进圈","mark"]])
    legend.append(el("span",name,key));
  box.append(legend,bar("直接步行",v.eta,0,0,v[speed],end,false));
  for (const a of v.anchors) {
    const risk = !a.clear || !v.gate.ready || !v.depart;
    box.append(bar("塔 " + a.label + (risk ? " 待核" : ""), v.eta,delay,channel,a[speed],end,risk));
  }
  box.append(el("p","按塔心落地试算。时差只对齐前兵，标为待核的路线有风险或缺证。","muted"));
  return box;
}
