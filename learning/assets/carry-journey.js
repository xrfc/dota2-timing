// The renderer supplies only projected, anonymous display fields. No storage or network.
const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const byId = id => document.getElementById(id);
const svg = (tag, attrs) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
};
function button(title, action, cls, active) {
  const b = el("button", title, cls);
  b.type = "button";
  if (active !== undefined) b.setAttribute("aria-pressed", String(active));
  b.addEventListener("click", action);
  return b;
}
function group(label) {
  const div = el("div", undefined, "group");
  div.setAttribute("role", "group");
  div.setAttribute("aria-label", label);
  return div;
}
function select(label, values, current, change) {
  const control = el("select");
  control.setAttribute("aria-label", label);
  values.forEach((name, i) => {
    const item = el("option", name);
    item.value = String(i);
    control.append(item);
  });
  control.value = String(current);
  control.onchange = () => change(Number(control.value));
  return control;
}
function detail(title, ...contents) {
  const holder = el("details");
  holder.append(el("summary", title), ...contents);
  return holder;
}
function table(headers, rows) {
  const t = el("table"), head = t.createTHead().insertRow();
  for (const h of headers) {
    const th = el("th", h);
    th.scope = "col";
    head.append(th);
  }
  const body = t.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    row.forEach((value, i) => {
      const td = line.insertCell();
      td.dataset.col = headers[i];
      td.textContent = value;
    });
  }
  return t;
}
const sections = ["逐段暂停", "全程路线", "支援机会", "收入核对"];
const teamsBox = byId("teams"), nav = byId("sections"), main = byId("content");
let side = teams.findIndex(t => t.available);
if (side < 0) side = 0;
let view = 0, step = 0;
const current = () => teams[side];
function updatePressed(container, index) {
  Array.from(container.children).forEach((b, i) => b.setAttribute("aria-pressed", i === index));
}
function go(index, reveal = false) {
  view = 0;
  step = index;
  draw(reveal);
  const title = byId("stepTitle");
  title.focus({ preventScroll: true });
  if (reveal) byId("outcome").focus({preventScroll:true});
  (reveal ? byId("outcome") : nav).scrollIntoView({block:"start"});
}
function diagram(s) {
  const panel = el("figure", undefined, "diagram");
  const map = svg("svg", { viewBox: "0 0 210 210", "aria-hidden": "true" });
  const drawn = new Map();
  for (let i = -9; i <= 9; i++) {
    const p = 105 + i * 10;
    map.append(svg("path", {
      d: "M 10 "+p+" h 190 M "+p+" 10 v 190", class: i ? "grid" : "axis"
    }));
  }
  const north = svg("path", {d:"M 105 4 l -4 7 h 8 z", class:"north"});
  map.append(north);
  const legend = el("figcaption");
  Object.entries(s.markers).forEach(([label, pair]) => {
    const k = ["本人","敌方兵","野怪","受击点"].indexOf(label);
    const x = 105+10*pair[0], y = 105-10*pair[1], key = x+","+y;
    const n = drawn.get(key) || 0;
    drawn.set(key, n+1);
    const cls = "marker m"+k;
    const text = el("span", label+" ("+pair.join(", ")+")", cls);
    legend.append(text);
    if (x < 6 || y < 6 || x > 204 || y > 204) return;
    if (!k) {
      map.append(svg("circle",{cx:x,cy:y,r:12,class:"halo"}));
    }
    const dot = svg("circle",{cx:x,cy:y,r:4+n*2.5,class:cls});
    if (n) map.insertBefore(dot, map.querySelector(".marker"));
    else map.append(dot);
  });
  panel.append(map, legend, el("small","方位示意 · 每格 1000，仅标最近可见资源。"));
  return panel;
}
function snapshot(s) {
  const grid = el("div", undefined, "board"), info = el("div", undefined, "facts");
  const stats = el("dl");
  s.facts.forEach(([label, amount]) => {
    const pair = el("div");
    pair.append(el("dt",label), el("dd",amount));
    stats.append(pair);
  });
  info.append(stats,
    el("small","兵与野怪取 650 内，敌人与队友取 1200 内。"),
    el("p",s.risk,"risk"),
    el("p","本方视野共见 "+s.foes+" 名敌人。"+(s.history
      ? "此前 "+s.history+" 秒本人受击记录 "+s.recent+" 条。"
      : "观察刚开始，没有更早的受击记录可供核对。"))
  );
  if (s.home) info.append(el("p","本人在本方泉水附近。"));
  if (s.alert !== null) {
    info.append(el("p",s.alert+" 秒前出现队友受击点，现距约 "+s.alertDistance+"。","alert"));
  }
  grid.append(diagram(s), info);
  return grid;
}
function practice(pause) {
  const div = el("div", undefined, "practice");
  const list = group("比较可选行动");
  const hint = el("p","选一项，先查它成立的前提。可以反复比较。");
  hint.setAttribute("aria-live","polite");
  Object.entries(pause.choices).forEach(([key, text], i) => {
    list.append(button(key, () => {
      updatePressed(list, i);
      hint.textContent = text;
    }, "option", false));
  });
  div.append(el("h3","此刻你会怎么走？"),list,hint);
  return div;
}
function solution(stage) {
  const block = el("section", undefined, "answer");
  block.id = "outcome";
  block.tabIndex = -1;
  block.setAttribute("aria-label","实际走向与依据");
  const label = el("div", undefined, "time");
  label.append(el("span",stage.time),el("span",stage.place));
  block.append(label,el("h2",stage.title),el("p",stage.evidence,"leadFact"),
    el("p",stage.path));
  if (stage.jumps.length) block.append(el("small","位移断点　"+stage.jumps.join("、")));
  block.append(el("h3","哪些条件支持这次选择？"), el("p",stage.why),
    el("h3","从段首往后看 20 秒"),el("p",stage.after+"。"),
    el("small","暂停依据　"+stage.reason+"。后续结果只供核对，不能反推动机。"));
  if (stage.signal !== null) {
    const signal = current().signals[stage.signal];
    block.append(detail("按队友受击的时间重看",
      el("p","信号前 20 秒，"+signal.before+"。"),
      el("p","信号至首次到场前，"+signal.way+"。"),
      el("p","信号后 20 秒，"+signal.after+"。")));
  }
  if (stage.flanks.length) {
    block.append(el("h3","前后接的是哪笔资源？"));
    for (const link of stage.flanks) {
      const item = el("div",undefined,"flank");
      item.append(el("p",link.text));
      for (const num of link.numbers) {
        item.append(button("第 "+num+" 段 ↗",()=>go(num-1,true)));
      }
      block.append(item);
    }
    block.append(el("small","只列最近一次能核对的记录，同秒付款合并显示。支援从首次打到原对手后查，回补从泉水停留结束后查。"));
  }
  const back = group("接续复盘");
  back.append(button("重看暂停",()=>go(step)));
  if (step+1 < current().stages.length) back.append(button("继续下一段",()=>go(step+1)));
  block.append(back);
  return block;
}
function review(reveal) {
  const stages = current().stages;
  if (!stages.length) {
    main.append(el("p","没有足够证据形成活动段，可查看全程路线中的逐段覆盖。"));
    return;
  }
  const card = stages[step];
  const actions = el("div", undefined, "stepline");
  const prev = button("上一步",()=>go(step-1)), next = button("下一步",()=>go(step+1));
  prev.disabled = step === 0;
  next.disabled = step === stages.length-1;
  actions.append(prev, select("选择暂停点", stages.map(s => "第 "+s.number+" 段 · "+s.pause.time),step,go), next);
  const sheet = el("article",undefined,"sheet");
  const head = el("div",undefined,"headrow");
  const title = el("h2","暂停在 "+card.pause.time);
  title.tabIndex = -1;
  title.id = "stepTitle";
  head.append(title,el("span","当时可见　/　"+(step+1)+" / "+stages.length));
  const after = solution(card);
  const toggle = button("", () => {
    changeReveal(after.hidden);
    if (!after.hidden) {
      after.focus({preventScroll:true});
      after.scrollIntoView({block:"start"});
    }
  },"primary");
  function changeReveal(open) {
    after.hidden = !open;
    toggle.textContent = open ? "收起实际走向" : "查看实际走向与依据";
    toggle.setAttribute("aria-expanded",String(open));
  }
  toggle.setAttribute("aria-controls",after.id);
  changeReveal(reveal);
  const dock = el("div",undefined,"dock");
  dock.append(toggle);
  if (step+1 < stages.length) dock.append(button("下一步 →",()=>go(step+1)));
  sheet.append(head, snapshot(card.pause),practice(card.pause),dock,after);
  main.append(actions, sheet);
}
const tracks = {
  creep:"兵线",neutral:"野怪",mixed:"线野",battle:"英雄伤害",
  home:"泉水",dead:"死亡状态",missing:"缺测",other:"其余可定位"
};
function timeline(r) {
  const fig = el("figure", undefined, "timeline");
  const band = svg("svg", {viewBox:"0 0 900 48",preserveAspectRatio:"none","aria-hidden":"true"});
  for (const [a,b,kind,when,desc] of r.blocks) {
    const box = svg("rect",{x:a-600, y:0, width:b-a, height:32, class:kind});
    const title = svg("title",{});
    title.textContent = when+" "+desc;
    box.append(title);
    band.append(box);
  }
  for (const s of r.stages) {
    band.append(svg("rect",{x:s.start-600,width:2,height:11,y:37,class:"pin"}));
  }
  const labels = el("div", undefined, "axis-labels");
  ["10:00","13:00","16:00","19:00","22:00","25:00"].forEach(t=>labels.append(el("span",t)));
  const legend = el("figcaption");
  Object.entries(tracks).forEach(([k, name])=>legend.append(el("span",name,k)));
  fig.append(labels,band,legend,el("small",
    "上排为可见接触，重叠时优先显示泉水和英雄伤害。下排短线为活动段起点。"
    +"颜色不代表已经收款。"));
  return fig;
}
function summary(pairs, unit) {
  return pairs.map(([name,count])=>name+" "+count+unit).join(" · ");
}
function overview(r) {
  main.append(el("h2","完整 15 分钟"),el("p",summary(r.coverage," 秒")),timeline(r));
  const jumps = table(["时间","起点","终点","距离","此前线索"],r.jumps);
  const blocks = table(["时间","覆盖证据"],r.blocks.map(b=>b.slice(3)));
  main.append(detail("逐段覆盖 · 900 秒",blocks),
    detail("位移断点 · "+r.jumps.length+" 次",
      el("p","道具记录只作提示，未核实落点或位移方式。"), jumps));
  if (!r.stages.length) return;
  const chapters = group("按五分钟筛选");
  chapters.classList.add("chapters");
  const quick = group("首次出现");
  for (const [topic,num] of r.bookmarks) {
    quick.append(button(topic,()=>go(num-1,true)));
  }
  main.append(el("h3","每五分钟的发育变化"),
    el("small","金额只加总当时收到且能联系到接触的钱，换区按到达时间算。选择时段可筛选下方记录。"),
    chapters);
  if (quick.children.length) main.append(el("h3","从第一次变化看起"),quick);
  const filters = [
    ["全部活动",()=>true],
    ["线与野",s=>["creep","neutral","mixed","sighting"].includes(s.kind)],
    ["换区",s=>s.zone],
    ["泉水与重生",s=>s.visit !== null],
    ["到场与交战",s=>s.signal !== null || s.kind === "combat"],
    ...r.phases.map(([time, , ids]) => [time,s=>ids.includes(s.number)])
  ];
  const head = el("div",undefined,"headrow"), count = el("h3"), list = el("ol",undefined,"route");
  function filter(i) {
    list.replaceChildren();
    updatePressed(chapters,i - (filters.length - r.phases.length));
    const records = r.stages.filter(filters[i][1]);
    count.textContent = "活动记录 · "+records.length+" 段";
    records.forEach(s=>{
      const item = el("li",undefined,s.kind);
      const link = button("",()=>go(s.number-1,true),"entry");
      link.append(el("small","第 "+s.number+" 段　"+s.time),el("strong",s.title+" ↗"),
        el("span",s.evidence),el("small",s.path));
      item.append(link);
      list.append(item);
    });
  }
  const selector = select("按活动筛选",filters.map(f=>f[0]),0,filter);
  head.append(count,selector);
  r.phases.forEach(([time,summary],i)=>{
    const pos = filters.length-r.phases.length+i;
    const chapter = button("",()=>{
      selector.value = String(pos);
      filter(pos);
      head.scrollIntoView({block:"nearest"});
    },"chapter",false);
    chapter.append(el("b",time),el("span",summary));
    chapters.append(chapter);
  });
  filter(0);
  main.append(head, list);
}
function support(r) {
  main.append(el("h2","信号之后，还来得及收吗？"),
    el("p","共 "+r.signals.length+" 次队友受击信号。受击点在首次定位后固定。"
      +"前后 20 秒以信号为准，到场前的收入仅算到进入范围前一秒。"));
  r.signals.forEach((sig,i)=>{
    const item = el("article",undefined,"signal");
    const stage = r.stages.find(s=>s.signal === i);
    item.append(el("small",sig.time+"　"+sig.place+(sig.distance === null ? "" : "　相距约 "+sig.distance)),
      el("h3",sig.status),el("p",sig.summary));
    if (sig.pause) {
      item.append(detail("重看信号当时",snapshot(sig.pause),practice(sig.pause)));
    }
    item.append(el("p","前 20 秒，"+sig.before+"。"));
    if (sig.way !== null) item.append(el("p","到场前，"+sig.way+"。"));
    item.append(el("p","后 20 秒，"+sig.after+"。"));
    if (stage) item.append(button("回到第 "+stage.number+" 段",()=>go(stage.number-1,true)));
    main.append(item);
  });
}
function audit(r) {
  main.append(el("h2","钱在哪一段收到了？"),
    el("p",summary(r.payments," 笔") || "没有正额付款记录。"),
    el("p","累计差额与付款按固定窗口逐类核对。任一类未对齐，整窗的付款不挂到路线。"
      +"到 24:59 为止有累计值，当秒付款缺下一秒的终值。"),
    detail("逐笔核对 · "+r.receipts.length+" 笔",
      el("p","接触为最近的同类可见目标。伤害只作同类旁证，不能证明具体击杀。"),
      table(["收款","类型","金币","接触","伤害","核对"],r.receipts)),
    el("h3","累计增量 / 正额付款之和"),
    el("small","含起始秒，不含结束秒。最后一窗只覆盖 29 秒。"),
    table(["时间","兵线","野怪","两类合看"],r.windows));
}
function draw(reveal = false) {
  const r = current();
  updatePressed(teamsBox,side);
  updatePressed(nav,view);
  byId("proof").textContent = r.role;
  main.replaceChildren();
  nav.hidden = !r.available;
  if (!r.available) {
    main.append(el("h2","一号位待确认"),el("p",r.role));
    return;
  }
  if (view === 0) review(reveal);
  else if (view === 1) overview(r);
  else if (view === 2) support(r);
  else audit(r);
}
teams.forEach((r,i)=>teamsBox.append(button((i ? "乙" : "甲")+"方",()=>{
  side=i; step=0; view=0;
  byId("role").open=false;
  draw();
})));
sections.forEach((name,i)=>nav.append(button(name,()=>{view=i;draw();})));
draw();
