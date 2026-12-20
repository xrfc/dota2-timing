// Pauses are reconstructed by the data layer. The UI never scores a player's choice.
const node = id => document.getElementById(id);
function el(tag, text, className) {
  const result = document.createElement(tag);
  if (text != null) result.textContent = text;
  if (className) result.className = className;
  return result;
}
function button(text, fn) {
  const b = el("button", text);
  b.addEventListener("click", fn);
  return b;
}
const put = (id, text) => { node(id).textContent = text; };
const hide = (id, hidden) => { node(id).hidden = hidden; };
const pad = n => String(n).padStart(2, "0");
const clock = t => pad(Math.floor(t / 60)) + ":" + pad(t % 60);
const seconds = v => v == null ? "未知" : v + " 秒";
const kinds = ["creep", "neutral"];

let team = model.teams[0], index = 0, cursor = 0, blind = false, vote = null;
let delay = 2, path = "direct";
const current = () => team.cases[index];
const moment = () => current()?.pauses[cursor];
const trial = p => p.trials.find(r => r.delay === delay && r.path === path);
const base = p => p.trials.find(r => r.delay === 2 && r.path === "direct");
const route = () => path === "direct" ? "直走" : "多走两成";
const trialName = () => (delay ? "再留 " + delay + " 秒" : "立刻出发") + "，" + route();
const stamp = () => "#" + team.code + (current() ? "-" + current().at : "") +
  (moment() ? "-" + moment().at : "") + (blind ? "-pause" : "");
function updateURL() {
  if (location.hash !== stamp()) location.replace(stamp());
}
function focusNear(id) {
  const target = node(id);
  target.focus({preventScroll: true});
  target.scrollIntoView({block: "nearest"});
}

function resources(p) {
  put("time", clock(p.at) + "　这一秒");
  put("origin", "上次交手 " + clock(current().at));
  node("facts").replaceChildren(...p.facts.map(s => el("li", s)));
  const box = node("resources");
  box.replaceChildren();
  for (const k of kinds) {
    const o = p.options[k];
    const title = el("div", null, "bar lineHead");
    title.append(el("strong", model.kinds[k]), el("span", o.description));
    box.append(title);
    if (o.distance == null) continue;
    // A distance scale with an explicit 650-unit tick. Keep the number even past 1,800.
    const row = el("div", null, "distance");
    const bar = el("progress", null, o.blocked ? "blocked" : "");
    bar.setAttribute("aria-label", model.kinds[k] + "距离");
    bar.max = 1800;
    bar.value = Math.min(o.distance, bar.max);
    bar.setAttribute("aria-valuetext", o.distance + " 单位");
    const holder = el("div", null, "scale");
    holder.append(bar);
    row.append(holder, el("b", o.distance + (o.close ? " · 圈内" : " · 圈外")));
    box.append(row);
  }
}

function estimate(p) {
  for (const b of document.querySelectorAll("[data-time]"))
    b.setAttribute("aria-pressed", String(+b.dataset.time === delay));
  for (const b of document.querySelectorAll("[data-path]"))
    b.setAttribute("aria-pressed", String(b.dataset.path === path));
  const r = trial(p), line = p.options.creep;
  const box = node("estimate");
  box.replaceChildren();
  for (const k of kinds) {
    const o = p.options[k];
    const time = o.distance == null ? "未见" : seconds(r.ready[k]);
    const card = el("div");
    card.append(el("span", model.kinds[k] + (o.blocked ? " · 有顾虑" : "")), el("strong", time));
    box.append(card);
  }
  const w = line.wave, wave = node("wave");
  wave.replaceChildren();
  if (!w) {
    wave.append(el("h3", "还不能估算进塔时间"),
      el("p", "没追到明确向己塔来的同一只兵。多留几秒会不会错过这波，证据不足。"));
    return;
  }
  if (!w.eta) {
    wave.append(el("h3", "兵已在己塔附近"), el("p", "进塔不等于被塔打掉。需要另核塔压与队友。"));
    return;
  }
  const left = r.margin;
  const message = left == null ? "赶线条件存疑" : left < 0 ? "预计晚到 " + seconds(-left)
    : left === 0 ? "刚好赶上 · 没有余量" : "预计还余 " + seconds(left);
  wave.append(el("h3", message, left == null || left <= 0 ? "warn" : "good"));
  wave.append(el("p", "兵约 " + seconds(w.eta) + "后进塔。赶到那里，" +
    route() + "约需 " + seconds(w[path]) + "，另加停留 " + delay + " 秒。"));
  if (left == null) wave.append(el("p", "有分工、路径风险或速度缺证。时间差暂不采用。"));
  else wave.append(el("p", "按同一目标匀速前进估算，只能判断能否赶上进圈。", "fine"));
}

function weigh(p, r) {
  if (kinds.includes(vote)) {
    const o = p.options[vote];
    if (o.distance == null) return "当下没有看见这类目标，没法估算回去要多久。";
    if (o.blocked) return "先核对这条路线的限制。 " + o.description + "。";
    return "到它当前位置附近约需 " + seconds(r.ready[vote]) + "（含停留）。能靠近也要留意原任务。";
  }
  if (vote === "tower") return p.siege;
  if (vote === "cover") return p.ally ? "刚有队友受压，先看自己是否能安全掩护。" :
    "没有能确认需要在附近掩护的队友。远处支援还要另看赶路时间。";
  if (vote === "defend") return p.defense ? "有己塔掉血，要另核走过去是否解得了围。" :
    "暂未核到己塔净掉血。还要看下一波兵的位置。";
  if (vote === "leave") return "先看退路上的塔和最近敌情。失去视野不代表安全。";
  return "先看哪些条件仍然缺证，再决定是否离场。";
}

function advice(p) {
  const box = node("advice");
  box.replaceChildren();
  hide("votes", !blind || vote !== null);
  hide("answers", !blind || vote === null);
  if (blind && vote === null) return;
  const r = trial(p);
  if (vote) box.append(el("p", "你的选择　" + model.call[vote], "eyebrow"),
    el("p", weigh(p, r), "response"));
  box.append(el("h2", "当前判断　" + model.call[r.call]));
  box.append(el("p", "试算条件为" + trialName() + "。 " + model.why[r.reason], "lead"));
  if (p.variant) {
    const others = p.trials.filter(t => t.call !== r.call);
    const alt = others.find(t => t.delay === delay) || others.find(t => t.path === path) || others[0];
    const how = alt.path === "direct" ? "直走" : "绕行";
    const wait = alt.delay ? "留 " + alt.delay + " 秒后" : "立刻";
    box.append(el("p", "换个条件　如果" + wait + how + "，会偏向" + model.call[alt.call] + "。"));
  }
  const compare = [3, 5, 8].map(n => n + " 秒看作脱离时，" + model.call[p.quiet[n]]);
  const same = new Set(Object.values(p.quiet)).size === 1;
  const insight = same ? "用 3、5、8 秒核对安静期，方向相同。" : compare.join("。") + "。";
  box.append(el("p", "按默认直走、留两秒对照。 " + insight, "fine"));
}

function showMoment() {
  const p = moment();
  hide("study", !p);
  hide("again", blind || !p);
  hide("timeline", !p);
  if (!p) return;
  resources(p);
  estimate(p);
  advice(p);
  if (!blind) {
    const c = current();
    put("sliderTime", clock(p.at) + "　" + c.trace[cursor].activity);
    const slide = node("cursor");
    slide.max = c.pauses.length - 1;
    slide.value = cursor;
    slide.setAttribute("aria-valuetext", clock(p.at));
    node("back").disabled = cursor === 0;
    node("forward").disabled = cursor >= c.pauses.length - 1;
    for (const b of node("strip").children)
      b.setAttribute("aria-current", String(Number(b.dataset.index) === cursor));
    const strip = node("strip"), active = strip.children[cursor];
    const left = active.getBoundingClientRect().left - strip.getBoundingClientRect().left;
    if (left < 0 || left + active.offsetWidth > strip.clientWidth)
      strip.scrollLeft += left - (strip.clientWidth - active.offsetWidth) / 2;
    describe(c, p);
  }
}

function describe(c, p) {
  const after = c.trace[cursor];
  const step = c.trace[cursor + 1]?.step;
  let text = clock(p.at) + "　" + after.activity + "。 " + after.reason + "。";
  if (step != null) text += " 到下一秒移动约 " + Math.round(step) + " 个单位。";
  put("actual", text);
  const tracking = node("tracking");
  tracking.replaceChildren();
  for (const k of kinds) {
    const link = after.reach[k];
    if (!link) continue;
    let line = "这处" + model.kinds[k] + "连续可见至 " + clock(link.through) + "。";
    line += link.touch == null ? "这段里未见进入身边。" : clock(link.touch) + " 已在身边。";
    const length = trial(p).ready[k];
    if (length != null && link.through < p.at + length)
      line += "记录不足以核到试算的到达时刻。";
    tracking.append(el("span", line));
  }
  if (after.entry) tracking.append(el("strong", after.entry));
}

function seek(i, focus) {
  cursor = Math.min(Math.max(i, 0), current().pauses.length - 1);
  showMoment();
  updateURL();
  if (focus) focusNear("time");
}

function timeline(c) {
  const rows = node("rows"), strip = node("strip");
  rows.replaceChildren();
  strip.replaceChildren();
  for (const [i, p] of c.pauses.entries()) {
    const fact = c.trace[i], q = base(p);
    const state = p.at === c.hit ? "hit" : fact.review ? "review" :
      kinds.includes(q.call) ? "resource" : "other";
    const label = clock(p.at) + " · " + model.call[q.call] + " · " + fact.activity;
    const jump = button("", () => seek(i, true));
    jump.className = state;
    jump.title = label;
    jump.dataset.index = i;
    jump.setAttribute("aria-label", label);
    strip.append(jump);
    const b = button(label, () => seek(i, true));
    b.append(el("span", model.why[q.reason] + " " + fact.reason + "。"));
    rows.append(b);
  }
  if (!c.pauses.length) rows.append(el("p", "交手之后没有可连续追查的暂停秒。"));
}

function outcome(c) {
  put("status", c.status);
  put("involvement", "第 " + c.bout + " 段 · " + c.involvement);
  put("result", c.summary);
  put("diagnosis", (c.first == null ? "" : "按默认条件，") + c.diagnosis);
  put("activity", c.budget + "。");
  put("actual", c.pauses.length ? "" : "没有独立的交手后暂停。");
  put("tracking", "");
  put("scales", c.scales && c.hit ?
    "每秒移动按 50、100、200 单位分界，连续满足条件的时间分别为 " +
    [50, 100, 200].map(n => c.scales[n]).join("、") + " 秒。只作复查，不算漏钱。" : "");
  const actions = node("seek");
  actions.replaceChildren();
  for (const [t, label] of [[c.first,"可转向"], [c.previous?.at,"上轮提示"], [c.review,"优先复查"], [c.hit,"首次出手"]]) {
    if (t == null || !c.pauses.some(p => p.at === t)) continue;
    actions.append(button(label + " " + clock(t), () => seek(t - c.at - 1, true)));
  }
  if (!team.code.startsWith("exercise-")) {
    const link = el("a", "回到整段发育 ↗");
    const group = team.code.replace("prior-", "exercise-");
    link.href = "carry-pace.html#" + group + "-" + (c.previous?.at ?? c.at);
    actions.append(link);
  }
  const turns = node("turns");
  hide("turnsBlock", c.turns.length < 2);
  turns.replaceChildren();
  for (const t of c.turns) {
    const jump = button(clock(t.at) + "　" + model.call[t.call], () => {
      path = "direct"; delay = 2;
      seek(t.at - c.at - 1, true);
    });
    jump.append(el("span", model.why[t.reason]));
    turns.append(jump);
  }
  const cash = node("cash");
  cash.replaceChildren(el("p", (c.before || "此前没有线野收款记录。") + " 仅供定位。"));
  const list = el("ol");
  for (const item of c.payments) list.append(el("li", item));
  cash.append(c.payments.length ? list : el("p", "这一段未见正向收入。"));
  cash.append(el("p", "追到 " + c.cutoff + " 之前为止。结束条件为" + c.stop +
    "。同一批内不排先后。", "fine"));
  node("record").open = node("ledger").open = false;
  timeline(c);
}

function navigatorView() {
  node("team").value = team.code;
  const c = current();
  node("case").replaceChildren(...team.cases.map((r, i) =>
    new Option(clock(r.at) + " · " + r.status, i)));
  put("role", team.role + (team.summary && !c ? " 本方未观察到局部交战。" : ""));
  hide("cases", !c);
  hide("traverse", !c);
  hide("outcome", !c);
  hide("timeline", !moment());
  hide("reveal", !c);
  if (!c) return;
  node("case").value = index;
  node("prev").disabled = index === 0;
  node("next").disabled = index >= team.cases.length - 1;
  put("total", team.summary);
  const box = node("shortlist");
  box.replaceChildren();
  for (const i of team.picks) {
    const r = team.cases[i];
    box.append(button(clock(r.review) + " · " + (r.hit - r.review) + " 秒",
      () => pick(i, r.review, true)));
  }
  if (!team.picks.length) put("shortlist", "没有连续满足条件的复查段。");
  outcome(c);
}

function paint() {
  hide("navigator", blind);
  hide("reveal", blind);
  hide("replay", !blind);
  put("phase", blind ? "暂停练习　/　只看当时" : "逐秒复盘　/　本方观察");
  put("guide", blind ? "先看队友、兵线和塔，再决定这一秒往哪走。" :
    "沿时间条回看当时依据，再核第一下打到了什么、钱何时到账。");
  if (!blind) navigatorView();
  showMoment();
  updateURL();
}
function pick(i, t, focus = false) {
  index = i;
  const c = current();
  cursor = Math.max(0, c?.pauses.findIndex(p => p.at === t) ?? 0);
  blind = false;
  vote = null;
  delay = 2;
  path = "direct";
  paint();
  if (focus) focusNear(moment() ? "time" : "outcome");
}
function visit() {
  // One fixed, authored classroom question. No sorting on outcomes for the drill.
  const from = location.hash || (model.teams[0].code === "exercise-a" ?
    "#exercise-a-870-876-pause" : "");
  const match = from.match(/^#((?:exercise|prior|review)-[ab])(?:-([0-9]{3,4})(?:-([0-9]{3,4}))?)?(-pause)?$/);
  team = model.teams.find(s => s.code === match?.[1]) ?? model.teams[0];
  index = Math.max(0, team.cases.findIndex(c => c.at === Number(match?.[2])));
  cursor = Math.max(0, current()?.pauses.findIndex(p => p.at === Number(match?.[3])) ?? 0);
  blind = Boolean(moment() && match?.[4]);
  vote = null;
  delay = 2;
  path = "direct";
  paint();
}
function reveal() {
  blind = false;
  vote = null;
  paint();
  focusNear("outcome");
}
function reset() {
  vote = null;
  blind = true;
  delay = 2;
  path = "direct";
  paint();
  focusNear("time");
}

node("team").append(...model.teams.map(t => new Option(t.name, t.code)));
node("team").onchange = e => {
  team = model.teams.find(t => t.code === e.target.value);
  pick(0);
};
node("case").onchange = e => pick(+e.target.value);
node("prev").onclick = () => pick(index - 1);
node("next").onclick = () => pick(index + 1);
node("back").onclick = () => seek(cursor - 1);
node("forward").onclick = () => seek(cursor + 1);
node("cursor").oninput = e => seek(+e.target.value);
for (const b of document.querySelectorAll("[data-time]"))
  b.onclick = () => { delay = +b.dataset.time; showMoment(); };
for (const b of document.querySelectorAll("[data-path]"))
  b.onclick = () => { path = b.dataset.path; showMoment(); };
for (const b of document.querySelectorAll("[data-vote]"))
  b.onclick = () => { vote = b.dataset.vote; advice(moment()); focusNear("advice"); };
node("replay").onclick = node("show").onclick = reveal;
node("again").onclick = node("restart").onclick = reset;
window.addEventListener("hashchange", () => {
  if (location.hash !== stamp()) visit();
});
visit();
