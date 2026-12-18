const $ = id => document.getElementById(id);
const asTime = t => t === null ? "未见" : [Math.floor(t/60), t%60].map(x => String(x).padStart(2, "0")).join(":");
const seconds = t => t === null ? "待核" : t + " 秒";
const percent = n => n === null ? "未知" : n + "%";
function el(tag, cls, ...parts) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...parts);
  return node;
}
const div = (cls, ...parts) => el("div", cls, ...parts);
const text = s => el("p", "", s);
const note = s => el("p", "small", s);
const b = s => el("b", "", s);
function button(label, action, cls = "", selected = null) {
  const item = el("button", cls, label);
  item.type = "button";
  if (selected !== null) item.setAttribute("aria-pressed", String(selected));
  item.addEventListener("click", action);
  return item;
}
function group(name, ...children) {
  const box = div("group", ...children);
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", name);
  return box;
}
function graph(tag, props, caption = "") {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(props)) node.setAttribute(name, value);
  if (caption) node.textContent = caption;
  return node;
}
function svg(w, h, title) {
  return graph("svg", {viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": title});
}
function table(head, rows) {
  const node = el("table", "ledger", el("thead", "", el("tr", "", ...head.map(v => el("th","",v)))));
  node.append(el("tbody", "", ...rows.map(row => el("tr", "", ...row.map(v => el("td", "", v))))));
  return node;
}
function details(title, ...children) {
  return el("details", "fold", el("summary", "", title), ...children);
}
const current = {side: 0, index: 0, step: 0, answers: [null, null], wait: 0};
const active = () => teams[current.side].cases[current.index];
const outside = v => !["unlocated", "on_site"].includes(v.direction);
const kind = v => v.direction === "unlocated" ? "未定位" : v.direction === "on_site" ? "已在场" : v.tag;
const latest = c => c.contact && c.contact.at > c.alert.at;
const locationTag = c => "#" + (current.side ? "b" : "a") + "-" + c.alert.at;
const choices = ["现在支援", "短收再走", "先看情况"];
function pool() {
  return teams[current.side].cases.map((c,i) => i).filter(i => {
    const v = teams[current.side].cases[i].alert;
    if ($("filter").value === "outside") return outside(v);
    if ($("filter").value === "lane") return outside(v) && v.actor.near_line > 0;
    return true;
  });
}
function loadSide(index, time = null) {
  current.side = index;
  $("filter").value = "all";
  const list = teams[index].cases;
  const found = list.findIndex(c => time !== null ? c.alert.at === time : outside(c.alert));
  select(found >= 0 ? found : list.length ? 0 : -1, false);
}
function select(index, focus = true) {
  Object.assign(current, {index, step:0, wait:0, answers:[null,null]});
  if (active() && location.hash !== locationTag(active())) {
    try { history.replaceState(null, "", locationTag(active())); } catch { /* optional on file URLs */ }
  }
  sidebar();
  render(focus);
}
function sidebar() {
  const list = pool(), data = teams[current.side];
  $("teams").replaceChildren(...teams.map((t,i) =>
    button("甲乙"[i] + "方", () => loadSide(i), "", i === current.side)));
  $("identity").textContent = data.role;
  $("navigation").hidden = !data.cases.length;
  $("sideNote").textContent = data.cases.length ? "共 " + data.cases.length + " 处 · 按时间排列" : "没有可核的受击信号";
  $("picker").replaceChildren();
  $("cases").replaceChildren(...list.map(i => {
    const c = data.cases[i], v = c.alert;
    const item = button("", () => select(i), "stamp", i === current.index);
    item.append(el("time", "", v.time), el("span", "dot " + v.level), kind(v));
    if (i === current.index) item.setAttribute("aria-current", "true");
    const opt = el("option", "", v.time + "　" + kind(v));
    opt.value = i;
    $("picker").append(opt);
    return item;
  }));
  $("picker").value = current.index;
  const order = list.indexOf(current.index);
  $("prev").disabled = order < 1;
  $("next").disabled = order < 0 || order === list.length-1;
  $("restart").disabled = !active();
  const selected = $("cases").querySelector("[aria-current]");
  if (selected) $("cases").scrollTop = Math.max(0,selected.offsetTop - $("cases").clientHeight/2);
}
function map(v) {
  const drawing = svg(188,134,"本方可见目标粗格，橙色为队友，青色为本人。");
  const xy = (p) => [94 + p[0]*7, 67 - p[1]*7];
  for (let i=-8; i<=8; ++i) {
    const pos = 67 + 7*i;
    drawing.append(graph("path",{d:"M26 "+pos+"h136 M"+(pos+27)+" 5v124", class:"gridline"}));
  }
  for (const g of v.markers) {
    const [x,y] = xy(g.cell);
    drawing.append(graph("rect",{x:x-2.7,y:y-2.7,width:5.4,height:5.4,rx:1,
      class:"site " + g.side + (g.pressure === "losing_hp" ? " loss" : "")}));
  }
  const [x,y] = xy(v.point);
  if (v.actor) {
    const [a,c] = xy(v.actor.cell);
    drawing.append(graph("line",{x1:a,y1:c,x2:x,y2:y,class:"aim"}),
      graph("circle",{cx:a,cy:c,r:4.7,class:"self"}));
  }
  drawing.append(graph("circle",{cx:x,cy:y,r:8.4,class:"ring"}),
    graph("circle",{cx:x,cy:y,r:3,class:"ally"}));
  return div("map", drawing, div("keys",el("span","k-self","本人"),el("span","k-ally","队友"),
    el("span","k-site","目标")));
}
function situation(v) {
  const status = el("span","pill " + v.level,v.tag);
  const hp = el("meter","hp");
  hp.max = 100;
  hp.value = v.hp || 0;
  hp.setAttribute("aria-label","队友剩余生命百分比");
  const card = div("card pressure " + v.level,div("row",el("h3","","队友承压"),status),
    div("life",b(percent(v.hp)),hp),text(v.pressure));
  if (v.actor) {
    const a = v.actor;
    const metric = (cap,n) => div("",el("span","",cap),b(n));
    card.append(div("stats",metric("本人生命",percent(a.hp)),metric("身边敌兵",a.near_line),metric("身边敌人",a.threats)));
    if (a.last_seen_age !== null) card.append(note(a.last_seen_age+" 秒前身边曾见敌人，现已丢失视野。"));
  } else card.append(note("本人此刻无法定位。"));
  const list = div("goals", el("h3","","地图目标"));
  for (const [scope,name,detail] of v.goals.slice(0,2)) {
    list.append(b(scope+" · "+name),text(detail));
  }
  if (!v.goals.length) list.append(text("未核到重点目标受压。"),note(v.scope.split("。")[0]+"。"));
  const extra = v.goals.slice(2).map(row => text(row.join(" · ")));
  const right = div("card geography",div("local",map(v),list),
    details("目标范围与证据"+(extra.length?" · 另有 "+extra.length+" 处":""),...extra,text(v.scope),
      note("每格约 1000，正上方为纵坐标增加方向。标记可能重合，虚线仅示方向。")));
  return div("context",card,right);
}

function trip(v) {
  const title = div("row",el("h3","","多停几秒，还能赶上吗？"),el("span","counter","观察剩余 " + v.remaining + " 秒"));
  const panel = div("card trip",title);
  if (!v.actor || !outside(v) || v.eta === null) {
    panel.append(text(v.timing));
  } else {
    const control = group("额外等待秒数");
    const answer = div("choice-result");
    answer.setAttribute("aria-live","polite");
    const track = div("bars");
    const draw = i => {
      current.wait = i;
      const d = v.delays[i];
      for (let j=0;j<control.children.length;j++) control.children[j].setAttribute("aria-pressed",String(i===j));
      const max = Math.max(v.remaining, v.delays.at(-1).stress);
      function row(label,n,cls) {
        const bar = svg(300,16,label + " " + seconds(n));
        bar.setAttribute("preserveAspectRatio","none");
        const ux = x => x*296/max;
        bar.append(graph("rect",{x:0,y:3,width:296,height:10,rx:3,class:"rail"}),
          graph("rect",{x:0,y:3,width:ux(n),height:10,rx:3,class:cls}),
          graph("rect",{x:0,y:3,width:ux(d.wait),height:10,rx:2,class:"waiting"}),
          graph("line",{x1:ux(v.remaining),y1:0,x2:ux(v.remaining),y2:16,class:"deadline"}));
        return div("bar-row",el("span","",label),bar,b(seconds(n)));
      }
      track.replaceChildren(row(v.method, d.arrival, "fast"),row("慢速绕行",d.stress,"slow"));
      const delta = +(v.remaining-d.stress).toFixed(1);
      const eta = asTime(Math.ceil(v.at+d.arrival));
      answer.replaceChildren(b(eta+" 左右靠近"),el("span",delta < 0 ? "risk" : "",
        "慢速绕行" + (delta<0 ? "超出 ":"还余 ") + seconds(Math.abs(delta))));
    };
    v.delays.forEach((d,i) => control.append(button(d.wait ? "再等 "+d.wait+" 秒" : "现在走",()=>draw(i))));
    draw(current.wait);
    panel.append(div("comparison", control,answer),track,
      note("金色为额外等待，竖线为观察边界。用时从当前暂停点算起，不预测队友生存。"));

    const wait = x => x === null ? "直接走也超时" : x === 0 ? "仅立即走" : "可等至 "+seconds(x);
    panel.append(details("假如接战只持续 6 秒或 12 秒",
      note("以最初受击信号起算，列出四种等待方案中仍可赶上的最长等待。"),
      table(["总时长","参考移速","慢速绕行"],v.limits.map(d=>[seconds(d.clock),wait(d.normal),wait(d.stress)]))));
  }
  if (v.actor) {
    const tp = v.tower;
    const tpSummary = tp && tp.eligible && tp.times ? tp.times.join("–")+" 秒" : "未核准";
    panel.append(details("位移核对　直走 " + seconds(v.walk) + "　/　传塔 " + tpSummary,
      ...v.notes.map(text), note("条件试算保留较慢的读条情景。真实技能、落点、控制、距离和路径仍需核实。")));
  }
  return panel;
}
function advice(v, answer) {
  const [title,reason,flip] = v.advice;
  const picked = answer === null ? "" : "　/　你选了“"+choices[answer]+"”";
  return div("advisor",el("span","caption",v.time+" 判断"+picked),el("h3","",title),
    text(reason+" "+v.timing),text("改判条件　"+flip));
}
function ask(v) {
  const phase = current.step;
  const question = div("card ask");
  const responded = current.answers[phase] !== null;
  const options = group("选择下一步");
  function respond(i) {
    current.answers[phase] = i;
    for (let j=0;j<options.children.length;j++) options.children[j].setAttribute("aria-pressed",String(i===j));
    feedback.replaceChildren(advice(v,i));
    onward.textContent = current.step === 1 ? "揭晓实际走向 →" : "看途中变化 →";
  }
  const feedback = div("feedback");
  feedback.setAttribute("aria-live","polite");
  const onward = button("看途中变化 →",()=>change(phase+1),"primary");
  choices.forEach((a,i)=> options.append(button(a,()=>respond(i),"",i===current.answers[phase])));
  if (outside(v)) {
    question.append(div("row",el("h3","","你会怎么选？"),options));
  } else feedback.append(advice(v,null));
  if (responded) respond(current.answers[phase]);
  if (phase===1) onward.textContent = "揭晓实际走向 →";
  const back = phase===1 ? button("← 回到受击时",()=>change(0),"link") : button("直接复盘",()=>change(2),"link");
  question.append(feedback,div("row actions",back,onward));
  return question;
}
function change(step) {
  current.step=step;
  current.wait=0;
  render(true);
}
function trace(c) {
  const v=c.result, samples=v.points;
  if (samples.length < 2) return div("");
  const frame = div("card trace", div("row",el("h3","","距接应点还有多远"),
      div("keys",el("span","k-self","移动队友"),el("span","k-ally","原点"))));
  const start=c.alert.at, end=samples.at(-1).at;
  const top = Math.max(2000,...samples.flatMap(r=>[r.fixed,r.moving || 0]));
  const chart = svg(660,172,"随时间变化的两条距离曲线，阴影为进入 1200 内。逐秒数据见下表。");
  const x = t=>55+(t-start)/(end-start)*575;
  const y = d=>139-116*d/top;
  chart.append(graph("rect",{x:x(start),y:y(1200),width:575,height:139-y(1200),class:"reach"}));
  for (const d of [top,1200,0]) {
    chart.append(graph("line",{x1:55,y1:y(d),x2:630,y2:y(d),class:"guide"}),
      graph("text",{x:47,y:y(d)+4,"text-anchor":"end"},String(d)));
  }
  for (let t=start; t<=end; t+=Math.max(1, Math.ceil((end-start)/4))) {
    chart.append(graph("text",{x:x(t),y:163,"text-anchor":"middle"},asTime(t)));
  }
  const marks = new Set(v.payments.map(p=>p[0]));
  for (const key of ["fixed","moving"]) {
    samples.forEach((r,i)=>{
      if (r[key]===null) return;
      const prev = samples[i-1];
      const cx=x(r.at),cy=y(r[key]);
      if (i && !r.jump && prev[key]!==null) chart.append(graph("line",{
        x1:x(prev.at),y1:y(prev[key]),x2:cx,y2:cy,class:key}));
      chart.append(graph("circle",{cx,cy,r:2.3,class:key}));
      if (key==="fixed" && marks.has(r.at)) chart.append(graph("circle",{cx,cy:9,r:4,class:"waiting"}));
    });
  }
  const first = (caption,t)=>div("",el("span","",caption),b(asTime(t)));
  frame.append(chart,note("阴影为 1200 内。金点表示该秒关联收款。本人单秒跳变处断线。"),
    div("stats",first("靠近队友",v.moving),first("进入原点范围",v.fixed),first("同场打到原对手",v.shared)));
  const rows = samples.map(s=>{
    const labels = [];
    if (s.jump) labels.push("跳变");
    if (v.switch.includes(s.at)) labels.push("改判");
    if (v.hits.includes(s.at)) labels.push("打兵 ×"+v.hits.filter(t=>t===s.at).length);
    for (const [at,name] of v.casts) if (at===s.at) labels.push(name);
    const money = v.payments.reduce((sum,[t,g])=>sum+(s.at===t?g:0),0);
    if (money) labels.push("+"+money+" 金");
    if (v.shared===s.at) labels.push("打到原对手");
    return [asTime(s.at),s.fixed,s.moving===null?"未知":s.moving,labels.join(" · ")||"—"];
  });
  frame.append(details("逐秒距离、打兵和收款",table(["时刻","原点","队友","记录"],rows)));
  return frame;
}
function reveal(c) {
  const [title,why] = c.result.judgment;
  const box = div("result",div("verdict",el("span","caption","实际走向　/　"+c.result.pattern),
    el("h2","",title),text(why)));
  const comparisons=div("decisions",advice(c.alert,current.answers[0]));
  if (latest(c)) comparisons.append(advice(c.contact,current.answers[1]));
  box.append(comparisons,trace(c));
  if (c.result.comparison.length) {
    const section = div("card pursuit",el("h3","","如果少停两秒呢？"),
      text("固定队友实际路线，每秒朝当时可见的位置走一步。传塔按 5 秒估计。"));
    for (const item of c.result.comparison) {
      section.append(el("h4","",item.title),note(item.note),
        table(["等待","参考移速","字段移速","慢速绕行"],item.rows));
    }
    section.append(note("只做事后对照。未模拟地形、控制或出手，无法据此断定能救下队友。"));
    box.append(section);
  }
  box.append(div("card facts",el("h3","","证据与局限"),text(c.opportunity),
    el("ul","",...c.result.details.map(s=>el("li","",s)))));
  return box;
}
function render(focus) {
  const c=active(),stage=$("stage"),desk=$("desk");
  if (!c) {
    stage.replaceChildren(el("h2","","没有匹配的信号"));
    desk.replaceChildren(div("card",text(teams[current.side].cases.length ?
      "可以切回全部信号查看。" : teams[current.side].role)));
    return;
  }
  const v=current.step===1 && c.contact ? c.contact : c.alert;
  const heading=["队友受击","途中碰兵","实际走向"][current.step];
  const steps=group("复盘进度",...["受击","碰兵","揭晓"].map((s,i)=>{
    const btn=button((i+1)+" "+s,()=>change(i),"",i===current.step);
    btn.disabled=i>current.step;
    return btn;
  }));
  stage.replaceChildren(div("row",div("stage-title",el("time","",v.time),el("h2","",heading)),steps));
  if (current.step===2) desk.replaceChildren(reveal(c));
  else if (current.step===1 && !latest(c)) {
    const message = c.contact ? "受击这一秒身边就有兵。两次判断共用同一份证据。" : c.opportunity;
    desk.replaceChildren(div("card",text(message),advice(c.alert,current.answers[0]),
      div("row actions",button("← 回到受击时",()=>change(0),"link"),
        button("揭晓实际走向 →",()=>change(2),"primary"))));
  } else {
    desk.replaceChildren(situation(v),trip(v),ask(v));
    if (current.step===1) desk.prepend(div("hint",c.alert.time + " 队友受击。"+c.opportunity));
  }
  if (focus) {
    stage.focus({preventScroll:true});
    if (stage.getBoundingClientRect().top<0 || stage.getBoundingClientRect().top>innerHeight/2)
      stage.scrollIntoView({block:"start"});
  }
}
function fromHash() {
  const match=/^#([ab])-(\d{3,4})$/.exec(location.hash);
  if (match) loadSide(match[1]==="b"?1:0,Number(match[2]));
  else if (location.hash!=="#rules") loadSide(teams[0].cases.length ? 0 : 1);
}
$("filter").addEventListener("change",()=>select(pool()[0]??-1,false));
$("picker").addEventListener("change",()=>select(Number($("picker").value)));
$("prev").addEventListener("click",()=>select(pool()[pool().indexOf(current.index)-1]));
$("next").addEventListener("click",()=>select(pool()[pool().indexOf(current.index)+1]));
$("restart").addEventListener("click",()=>select(current.index));
$("how").addEventListener("click",event=>{
  event.preventDefault();
  $("rules").open=true;
  $("rules").scrollIntoView();
  $("rules").querySelector("summary").focus({preventScroll:true});
});
window.addEventListener("hashchange",fromHash);
if (location.hash==="#rules") loadSide(0);
else fromHash();
