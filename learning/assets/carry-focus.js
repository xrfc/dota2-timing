const el = id => document.getElementById(id);
const put = (id, value) => { el(id).textContent = value; };
const node = (tag, title, cls) => {
  const e = document.createElement(tag);
  if (title != null) e.textContent = title;
  if (cls) e.className = cls;
  return e;
};
const clock = s => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
const button = (label, action, cls) => {
  const element = node("button", label, cls);
  element.onclick = action;
  return element;
};
const jump = (title, path) => {
  const a = node("a", title);
  a.href = path;
  return a;
};
const focusOn = id => {
  const target = el(id);
  target.focus({preventScroll: true});
  target.scrollIntoView({block: "nearest"});
};
let team, card, mode, vote, index;
const defaultTeam = () => model.teams.find(t => t.cards.length) ??
  model.teams.find(t => t.audit) ?? model.teams[0];
const lead = () => team.cards[0];
const stamp = () => "#" + team.code + (mode === "all" ? "-all" : !card ? "" :
  "-" + card.pause.time + (mode === "result" ? "" : "-pause"));
const sync = () => { if (location.hash !== stamp()) location.replace(stamp()); };

function menu() {
  el("team").value = team.code;
  put("count", team.cards.length + " 处");
  el("menu").replaceChildren(...team.cards.map(c => {
    const b = button(null, () => select(c, "pause"), "moment");
    b.append(node("strong", clock(c.pause.time)), node("span", c.pause.theme));
    if (mode !== "all" && c === card) b.setAttribute("aria-current", "true");
    return b;
  }));
  el("all").hidden = !team.audit;
  el("all").setAttribute("aria-pressed", String(mode === "all"));
}

function decide(i, focus = true) {
  vote = i;
  const p = card.pause;
  const a = card.advice;
  const buttons = el("options").children;
  for (let n = 0; n < buttons.length; n++) {
    buttons[n].setAttribute("aria-pressed", String(vote === n));
  }
  put("chosen", vote == null ? "当时的条件" : "你的选择　" + p.votes[i]);
  put("call", a.call);
  put("why", a.why);
  put("change", a.change);
  el("trials").replaceChildren(...a.trials.map(t => {
    const entry = node("div");
    entry.append(node("span", t.delay + " · " + t.path), node("strong", t.margin));
    return entry;
  }));
  el("evaluation").hidden = el("reset").hidden = false;
  if (focus) focusOn("comparison");
}

function ask() {
  const p = card.pause;
  put("time", clock(p.time));
  put("theme", p.theme);
  put("title", p.title);
  el("facts").replaceChildren(...p.facts.map(text => node("li", text)));
  el("options").replaceChildren(...p.votes.map((title, i) => {
    const b = button(title, () => decide(i));
    b.setAttribute("aria-pressed", "false");
    return b;
  }));
}

function seek(i) {
  const frames = card.result.frames;
  index = Math.max(0, Math.min(frames.length - 1, i));
  const f = frames[index];
  put("now", clock(f.at));
  put("activity", f.activity);
  put("detail", f.detail);
  el("cursor").max = frames.length - 1;
  el("cursor").value = index;
  el("cursor").setAttribute("aria-valuetext", clock(f.at) + " " + f.activity);
  el("back").disabled = index === 0;
  el("forward").disabled = index === frames.length - 1;
  for (const b of el("route").querySelectorAll("button")) {
    if (Number(b.dataset.time) === f.at) b.setAttribute("aria-current", "true");
    else b.removeAttribute("aria-current");
  }
}

function reveal(focus = true) {
  mode = "result";
  sync();
  const r = card.result;
  el("outcome").hidden = false;
  el("show").hidden = true;
  for (const b of el("options").children) b.disabled = true;
  el("route").replaceChildren(...r.route.map(entry => {
    const li = node("li");
    const b = button(null, () => seek(entry.at - card.pause.time));
    b.dataset.time = entry.at;
    b.append(node("strong", clock(entry.at)), node("span", entry.label));
    li.append(b);
    return li;
  }));
  put("allocation", r.allocation);
  seek(0);
  put("summary", r.summary);
  el("money").replaceChildren(...r.batches.map(entry => {
    const box = node("div");
    box.append(node("strong", clock(entry.at) + "　" + entry.label), node("p", entry.text));
    return box;
  }));
  put("hint", r.hint);
  put("lesson", r.lesson === r.hint ? "" : r.lesson);
  el("notes").replaceChildren(...r.notes.map(s => node("p", s)));
  el("links").replaceChildren(...r.links.map(a => jump("查看" + a.label + " ↗", a.href)));
  put("next", team.cards.at(-1) === card ? "看整局复盘" : "下一处 →");
  if (focus) focusOn("actual");
}

function inspect(t) {
  const s = team.series;
  const run = s.runs.find(([a,b]) => a <= t && t < b);
  put("sample", clock(t) + "　" + run[3] + (t === run[0] && run[4] ? " · " + run[4] : ""));
  put("wallet", (s.cash[t] ?? ["该秒没有正向收入记录。"]).join("　"));
  el("scrub").value = t;
  el("scrub").setAttribute("aria-valuetext", el("sample").textContent);
  el("earlier").disabled = t === 600;
  el("later").disabled = t === 1499;
  el("deep").replaceChildren();
  if (s.href) el("deep").append(jump("核对这个时刻 ↗", s.href + t));
  el("needle").setAttribute("x", t-600);
}

function draw() {
  const svg = el("bands");
  svg.replaceChildren();
  function shape(tag, props) {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k,v] of Object.entries(props)) n.setAttribute(k,v);
    svg.append(n);
  }
  const s = team.series;
  for (const [a,b,kind] of s.runs) {
    shape("rect", {x:a-600,y:14,width:b-a,height:25,class:kind});
  }
  for (const at of Object.keys(s.cash)) {
    shape("circle", {cx:Number(at)-599.5,cy:46,r:3.5});
  }
  for (const c of team.cards) {
    shape("rect", {x:c.pause.time-601,y:4,width:3,height:36});
  }
  shape("rect", {x:0,y:0,width:4,height:52,id:"needle"});
  el("legend").replaceChildren(...s.legend.map(([kind,label,n]) =>
    node("span", label + " " + n + " 秒", kind)));
  inspect(card?.pause.time ?? 600);
}

function overview() {
  put("role", team.role);
  draw();
  const ordered = [...team.cards].sort((a,b) => a.result.rank - b.result.rank);
  el("picks").replaceChildren(...ordered.map(c => {
    const entry = node("article");
    const r = c.result;
    entry.append(node("h3", r.rank + "　" + clock(c.pause.time) + "　" + c.pause.title),
      node("p", r.lesson), node("strong", "当时倾向 · " + c.advice.call), node("p", c.advice.change),
      node("p", r.summary, "fine"),
      button("看这段走法", () => select(c, "result"), "plain"),
      button("从暂停重做", () => select(c, "pause"), "plain"));
    return entry;
  }));
  if (!ordered.length) el("picks").append(node("p", model.empty));
  put("coverageText", team.audit.text);
  el("contacts").replaceChildren(...team.audit.contacts.map(r => {
    const item = node("div");
    item.append(jump(clock(r.at) + "　" + r.text, r.href));
    if (r.flags) item.append(node("p", r.flags, "fine"));
    return item;
  }));
}

function select(pick, nextMode, focus = true) {
  card = pick;
  mode = team.audit && nextMode === "all" ? "all" : card ? nextMode : "empty";
  vote = null;
  menu();
  // Clear the previous decision from the document, including hidden answer text.
  for (const id of ["summary","allocation","route","notes","links","money","hint","detail",
      "lesson","bands","legend","sample","deep","wallet",
      "now","activity","role","picks","coverageText","contacts","trials","chosen","call",
      "why","change","facts","title","options","blank","theme","time"]) el(id).replaceChildren();
  for (const id of ["reset","evaluation","outcome","desk","overview","empty"]) el(id).hidden = true;
  el("coverage").open = false;
  el("show").hidden = false;
  sync();
  if (mode === "empty") {
    el("empty").hidden = false;
    put("blank", team.role + (team.audit ? model.empty : ""));
  } else if (mode === "all") {
    el("overview").hidden = false;
    overview();
    if (focus) focusOn("reportTitle");
  } else {
    el("desk").hidden = false;
    ask();
    if (mode === "result") {
      decide(null, false);
      reveal(focus);
    } else if (focus) focusOn("title");
  }
}
function visit() {
  const from = location.hash.match(/^#((?:pace|recovery|review)-[ab])(?:-(all|\d{3,4})(-pause)?)?$/);
  team = model.teams.find(t => t.code === from?.[1]) ?? defaultTeam();
  const target = team.cards.find(c => c.pause.time === Number(from?.[2]));
  const all = (!location.hash && model.overview) ||
    (team.code === from?.[1] && from?.[2] === "all" && !from?.[3]);
  const result = team.code === from?.[1] && target && !from?.[3];
  select(target ?? lead(), all ? "all" : result ? "result" : "pause", false);
}

el("team").append(...model.teams.map(t => new Option(t.name, t.code)));
el("team").onchange = e => {
  team = model.teams.find(t => t.code === e.target.value);
  select(lead(), "pause", false);
};
el("cursor").oninput = e => seek(Number(e.target.value));
el("scrub").oninput = e => inspect(Number(e.target.value));
el("earlier").onclick = () => inspect(Number(el("scrub").value)-1);
el("later").onclick = () => inspect(Number(el("scrub").value)+1);
el("bands").onclick = e => {
  const box = el("bands").getBoundingClientRect();
  inspect(600 + Math.max(0, Math.min(899, Math.floor(900*(e.clientX-box.left)/box.width))));
};
el("back").onclick = () => seek(index-1);
el("forward").onclick = () => seek(index+1);
el("reset").onclick = el("again").onclick = () => select(card,"pause");
el("show").onclick = () => reveal();
el("all").onclick = () => select(card,"all");
el("next").onclick = () => {
  const next = team.cards[team.cards.indexOf(card)+1];
  select(next ?? card, next ? "pause" : "all");
};
window.addEventListener("hashchange", () => { if (location.hash !== stamp()) visit(); });
visit();
