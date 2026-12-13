"use strict";

const $ = id => document.getElementById(id);
const schema = "transition-decision/1";
const hex = /^[a-f0-9]{64}$/;
const tab = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,"0")).join("");
const stages = ["observation", "action", "outcome"];
const time = s => [Math.floor(s/60),s%60].map(n => String(n).padStart(2,"0")).join(":");
const pair = a => Array.isArray(a) && a.length === 2 && a.every(Number.isFinite);
const count = n => Number.isSafeInteger(n) && n >= 0;
const entity = a => pair(a) && a.every(count) && a[0] < 16384 && a[1] < 262144;
const exact = (o,keys) => o !== null && typeof o === "object" && !Array.isArray(o) &&
  Object.keys(o).length === keys.length && keys.every(key => Object.hasOwn(o,key));
const target = t => exact(t,["entity","team","kind"]) && entity(t.entity) &&
  [2,3].includes(t.team) && ["lane","siege","hero"].includes(t.kind);
const same = (a,b) => a && b && a.entity[0] === b.entity[0] && a.entity[1] === b.entity[1] &&
  a.team === b.team && a.kind === b.kind;
const enemy = (o,u) => u.target.team !== o.actor.player.observer_team;
const focusOf = o => o.units.find(u => same(u.target,o.focus));
const stateLabel = {
  missing_frame:"缺少采样帧",missing_entity_manager:"单位记录中断",missing_player:"没有找到本人",
  hidden:"当时不可见",visibility_unknown:"可见性不明",entity_unknown:"实体身份未确认",
  life_unknown:"生存状态未确认",dying:"濒死",dead:"死亡",health_unconfirmed:"当前生命未确认",
  position_unknown:"存活，位置未知",located:"存活"
};
const base = ["schema","number","stage","case_id"];
let items = [], revision = 0, current = null, pending = null;

function el(tag,text,cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function requireValid(ok) {
  if (!ok) throw new Error("invalid record");
}

function validate(body,stage,number,point,prior) {
  requireValid(body.schema === schema && body.stage === stage && body.number === number &&
    typeof body.case_id === "string" && hex.test(body.case_id));
  if (stage === "observation") {
    const {actor,units,focus} = body, item = items[number-1];
    requireValid(exact(body,[...base,"decision_type","observation_window","actor","units","focus"]) &&
      body.decision_type === "lane_contact" && pair(body.observation_window) &&
      body.observation_window.every(s => s === item.second) &&
      exact(actor,["player","second","tick","net_tick","status","entity","position","health","mana","last_hits"]));
    const p = actor.player, living = ["located","position_unknown"].includes(actor.status);
    requireValid(exact(p,["match_id","player_slot","hero_id","npc_name","observer_team","patch","build",
      "source_identity","protocol_version"]) && p.protocol_version === "transition-player/1" &&
      p.patch === "7.42a" && p.build === 6999 && hex.test(p.source_identity) && count(p.match_id) &&
      count(p.player_slot) && p.player_slot%128 < 5 && Math.floor(p.player_slot/128) === item.team-2 &&
      item.second === actor.second && item.team === p.observer_team && item.hero_id === p.hero_id &&
      Object.hasOwn(stateLabel,actor.status) && (actor.status === "missing_frame"
        ? actor.tick === null && actor.net_tick === null : count(actor.tick) && count(actor.net_tick)) &&
      (actor.entity === null || entity(actor.entity)) &&
      (actor.status === "located" ? pair(actor.position) : actor.position === null) &&
      (living ? actor.entity && Number.isFinite(actor.health) && actor.health>0 &&
        (actor.mana === null || Number.isFinite(actor.mana) && actor.mana>=0) &&
        (actor.last_hits === null || count(actor.last_hits))
        : actor.health === null && actor.mana === null && actor.last_hits === null));
    requireValid(Array.isArray(units) && units.every(u => exact(u,["target","position","health"]) &&
      target(u.target) && pair(u.position) && Number.isFinite(u.health) && u.health>0) &&
      (focus === null || actor.position && target(focus) && focus.kind!=="hero" &&
        focus.team!==item.team && focusOf(body)));
    return;
  }
  const a = point.actor;
  requireValid(body.case_id === point.case_id);
  if (stage === "action") {
    requireValid(exact(body,[...base,"status","start_second","stop_exclusive","order"]) &&
      body.start_second === a.second && body.stop_exclusive === a.second+3);
    const order = body.order;
    if (body.status === "missing") return requireValid(order === null);
    requireValid(body.status === "recorded" &&
      exact(order,["entity","second","tick","net_tick","kind","target","destination"]) &&
      entity(order.entity) && entity(a.entity) && count(a.tick) && count(a.net_tick) &&
      order.entity.every((v,i) => v === a.entity[i]) && count(order.second) &&
      order.second >= a.second && order.second < body.stop_exclusive &&
      count(order.tick) && order.tick > a.tick && count(order.net_tick) && order.net_tick >= a.net_tick &&
      (order.kind === "attack" && order.destination === null && target(order.target) &&
       point.units.some(u => same(u.target, order.target)) ||
       order.kind === "move" && order.target === null && pair(order.destination)));
    return;
  }
  const last = prior.order || a;
  requireValid(exact(body,[...base,"status","second","tick","net_tick","health","last_hit_delta","unchosen_outcome"]) &&
    body.second === a.second+8 && body.unchosen_outcome === "unknown" &&
    (body.last_hit_delta === null || count(a.last_hits) && count(body.last_hit_delta)));
  if (["missing","missing_frame"].includes(body.status) || body.status==="unanchored" && a.tick===null) {
    requireValid(body.last_hit_delta === null && body.health === null && body.tick === null && body.net_tick === null);
    return;
  }
  requireValid(count(last.tick) && count(last.net_tick) && count(body.tick) && body.tick > last.tick &&
    count(body.net_tick) && body.net_tick >= last.net_tick &&
    (["entity_changed","unanchored"].includes(body.status) || Object.hasOwn(stateLabel,body.status)));
  if (["located","position_unknown"].includes(body.status)) {
    requireValid(entity(a.entity) && Number.isFinite(body.health) && body.health > 0);
  } else {
    requireValid(body.last_hit_delta === null && body.health === null);
  }
}

function draw(point) {
  const map = $("markers"), origin = point.actor.position;
  map.replaceChildren();
  function svg(kind,attrs,text) {
    const shape = document.createElementNS("http://www.w3.org/2000/svg",kind);
    for (const [k,v] of Object.entries(attrs)) shape.setAttribute(k,v);
    if (text) shape.textContent = text;
    map.append(shape);
  }
  if (!origin) {
    $("map-description").textContent = "本人位置无法确认";
    svg("text",{x:340,y:180},"本人位置无法确认");
    return;
  }
  $("map-description").textContent = "以本人为中心，按当时坐标展示能定位的可见单位";
  for (const u of point.units) {
    const x = 340+(u.position[0]-origin[0])*.29;
    const y = 180-(u.position[1]-origin[1])*.29;
    const focus = same(u.target,point.focus), hero = u.target.kind === "hero";
    const fill = enemy(point,u) ? "#f18b7f" : "#77debf";
    if (hero) {
      svg("path",{d:"M"+x+" "+(y-13)+"l13 13 -13 13 -13 -13z",fill,stroke:"#14252b","stroke-width":3});
      svg("text",{x,y:y-23},enemy(point,u) ? "敌方英雄" : "队友");
    } else {
      svg("circle",{cx:x,cy:y,r:9,fill,stroke:"#132c26","stroke-width":3});
      if (focus) {
        svg("circle",{cx:x,cy:y,r:17,fill:"none",stroke:"#f3c276","stroke-width":3});
        svg("text",{x,y:y-31,class:"unit-focus"},"标记小兵");
      }
    }
  }
  svg("circle",{cx:340,cy:180,r:23,fill:"#102c2c",stroke:"#85efcf","stroke-width":2});
  svg("path",{d:"M340 166l13 14 -13 14 -13 -14z",fill:"#8bedcb"});
  svg("path",{d:"M340 112V150",stroke:"#85efcf","stroke-width":1.5});
  svg("text",{x:340,y:103},"本人");
}

function showPoint(o) {
  const a = o.actor, p = a.player, focus = focusOf(o);
  const creeps = o.units.filter(u => enemy(o,u) && u.target.kind !== "hero");
  const heroes = o.units.filter(u => enemy(o,u) && u.target.kind === "hero");
  $("view").textContent = (p.observer_team === 2 ? "天辉" : "夜魇") + "视角 · 指定玩家";
  $("hero").textContent = p.hero_id === 8 ? "主宰" : "英雄 " + p.hero_id;
  $("time").textContent = time(a.second);
  $("hp").textContent = a.health ?? "未知";
  $("mana").textContent = a.mana ?? "未知";
  $("hits").textContent = a.last_hits ?? "未知";
  draw(o);
  $("question").textContent = focus ? "要靠近这只小兵吗？" : "现在能确认兵线在哪吗？";
  const lines = [];
  if (a.status !== "located") lines.push("本人状态 · " + stateLabel[a.status]);
  if (focus) {
    const d = Math.hypot(focus.position[0]-a.position[0],focus.position[1]-a.position[1]);
    lines.push("能定位 " + creeps.length + " 个敌方小兵。最近的一个还剩 " + focus.health +
      " 点生命，直线距离约 " + Math.round(d) + " 个世界单位。");
  } else {
    lines.push(creeps.length ? "有可见小兵，缺少本人的确切位置。" : "目前没有能定位的敌方小兵，兵线去向仍需确认。");
  }
  lines.push(heroes.length ? "本方能定位 " + heroes.length + " 名敌方英雄。还要留意其他敌人可能从哪里接近。" :
    "本方暂时无法定位敌方英雄。附近仍可能有人。");
  $("facts").replaceChildren(...lines.map(t => el("p",t)));
  $("uncertain").textContent = focus ? "还要核对攻击能否及时到达，以及打完这一刀能否撤离。" :
    "缺少可见目标或位置证据，暂时无法比较继续接线和转野。";
  const proof = [
    ["局面", "合成对局 " + p.match_id + " · 槽位 " + p.player_slot + " · 英雄 " + p.hero_id],
    ["观察时刻", time(a.second) + (a.tick === null ? " · 缺少采样帧" : " · 本秒首个采样点，实体更新前")],
    ["原生时钟", "接收 tick " + (a.tick ?? "未知") + " · 网络 tick " + (a.net_tick ?? "未知")],
    ["本人实体", a.entity ? "索引 " + a.entity[0] + " · 序列 " + a.entity[1] : "未知"],
    ["标记小兵", focus ? "当前最近的可见敌兵 · 索引 " + focus.target.entity[0] +
      " · 序列 " + focus.target.entity[1] + " · 只标位置，不认定能补到" : "未选定"],
    ["演示格式", p.patch + " · build " + p.build + " · " + o.schema],
    ["案例标识", o.case_id]
  ];
  $("trace").replaceChildren(...proof.flatMap(([k,v]) => [el("dt",k),el("dd",v)]));
  $("scene").hidden = false;
}

function showReveal(o) {
  const article = el("article"), action = o.stage === "action";
  let fact, note;
  if (action) {
    const order = o.order;
    if (!order) {
      fact = "没有可核对的操作记录。";
      note = "不能据此认定玩家没有操作。之后的观察可以单独查看。";
    } else {
      fact = time(order.second) + " · " + (order.kind === "move"
        ? "下达移动指令，目标坐标为（" + order.destination.join("，") + "）。"
        : "下达攻击指令，目标是" + (same(order.target,current.point.focus) ? "标记的小兵。" : "另一个可见单位。"));
      note = "接收 tick " + order.tick + "。指令只能证明当时下达了操作，执行情况仍需核对。";
    }
  } else {
    const what = {missing:"没有窗末记录",entity_changed:"实体已更换，不能跨实体比较",unanchored:"无法核对起点实体"};
    fact = time(o.second) + " · " + (what[o.status] ?? stateLabel[o.status]);
    if (o.health !== null) fact += "，生命 " + o.health;
    if (o.last_hit_delta !== null) fact += o.last_hit_delta ? "，正补增加 " + o.last_hit_delta : "，正补数不变";
    fact += "。";
    note = o.last_hit_delta !== null
      ? "正补变化是两个时点的计数差，无法据此确认具体补到了哪只兵。"
      : "正补变化未知，不能按零计算。";
    note += "另一种选择的结果仍然未知。";
  }
  article.append(el("h3",action ? "实际操作" : "八秒后的状态"),el("p",fact),el("p",note,"note"));
  $("revealed").append(article);
}

function progress(index) {
  document.querySelectorAll(".steps li").forEach((li,i) => {
    li.classList.toggle("done",i<index);
    if (i===index) li.setAttribute("aria-current","step");
    else li.removeAttribute("aria-current");
  });
}

function controls() {
  const index = stages.indexOf(current.stage);
  progress(index);
  $("advance-text").textContent = ["揭晓实际操作","揭晓后续结果",
    current.number === items.length ? "回到第一个片段" : "查看下个片段"][index];
  $("hint").textContent = [
    "先想一想，哪些信息会让你改变选择？",
    "先判断可能的代价，再看八秒后的记录。",
    "下次回看时，分开核对当时的依据与后来的结果。"
  ][index];
  $("advance").disabled = false;
}

function clearScene() {
  $("scene").hidden = true;
  progress(0);
  $("evidence").open = false;
  for (const id of ["revealed","trace","markers","map-description","question","facts","uncertain","view",
                    "time","hero","hp","mana","hits","hint","advance-text"]) $(id).replaceChildren();
  $("advance").disabled = true;
  $("reset").disabled = true;
  $("fault").hidden = true;
  $("fault-text").textContent = "";
  $("retry").onclick = null;
  $("loading").hidden = false;
  current = null;
}

async function loadStage(stage,number) {
  const start = stage === "observation";
  if (start) {
    revision++;
    pending?.abort();
    clearScene();
    for (const btn of $("clips").children) btn.setAttribute("aria-current",String(Number(btn.value)===number));
  } else if (!current || pending || stages.indexOf(stage)!==stages.indexOf(current.stage)+1) return;
  const epoch = revision, controller = new AbortController();
  pending = controller;
  $("advance").disabled = true;
  $("fault").hidden = true;
  $("retry").onclick = null;
  const payload = {tab,revision:epoch,number};
  if (!start) Object.assign(payload,{case_id:current.point.case_id,ticket:current.ticket});
  try {
    const res = await fetch("/"+stage,{
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),
      cache:"no-store",redirect:"error",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(10000)])
    });
    if (epoch!==revision) return;
    requireValid(res.ok);
    const data = await res.json();
    if (epoch!==revision) return;
    const ticket = res.headers.get("X-Review-Ticket");
    requireValid(stage==="outcome" ? ticket===null : typeof ticket==="string" && hex.test(ticket));
    validate(data,stage,number,current?.point,current?.action);
    if (start) {
      showPoint(data);
      current = {number,point:data};
    } else {
      showReveal(data);
      if (stage==="action") current.action=data;
    }
    current.ticket = ticket;
    current.stage = stage;
    controls();
    if (!start) $("advance").scrollIntoView({block:"nearest"});
  } catch {
    if (epoch!==revision) return;
    $("fault-text").textContent = start ? "无法核对这个片段的观察。" : "当前记录无法核对，已保留此前内容。可重新盲看。";
    $("fault").hidden = false;
    $("retry").onclick = () => loadStage(stage,number);
    $("fault").scrollIntoView({block:"nearest"});
  } finally {
    if (epoch===revision) {
      pending = null;
      $("loading").hidden = true;
      $("reset").disabled = false;
    }
  }
}

async function start() {
  try {
    const res = await fetch("/catalog.json",{cache:"no-store",redirect:"error"});
    requireValid(res.ok);
    const catalog = await res.json();
    requireValid(exact(catalog,["schema","items"]) && catalog.schema === schema &&
      Array.isArray(catalog.items) && catalog.items.length &&
      catalog.items.every((item,i) => exact(item,["number","second","team","hero_id"]) &&
        item.number === i+1 && [2,3].includes(item.team) && count(item.hero_id) && item.hero_id > 0 &&
        count(item.second) && item.second >= 600 && item.second < 900));
    items=catalog.items;
    $("clips").replaceChildren(...items.map(item => {
      const btn = el("button",time(item.second));
      btn.type = "button";
      btn.value = String(item.number);
      btn.addEventListener("click",() => loadStage("observation",item.number));
      return btn;
    }));
    await loadStage("observation",1);
  } catch {
    $("loading").hidden=true;
    $("fault-text").textContent="无法读取合成片段目录。";
    $("fault").hidden=false;
    $("retry").onclick=start;
  }
}

$("advance").addEventListener("click",() => {
  if (!current || pending) return;
  if (current.stage==="outcome") {
    loadStage("observation",current.number%items.length+1);
    $("clips").scrollIntoView({block:"nearest"});
  } else loadStage(current.stage==="action" ? "outcome" : "action",current.number);
});
$("reset").addEventListener("click",() => {
  const active = Array.from($("clips").children).find(b => b.getAttribute("aria-current")==="true");
  if (active) loadStage("observation",Number(active.value));
});
window.addEventListener("pagehide",() => { revision++; pending?.abort(); clearScene(); });
window.addEventListener("pageshow",e => { if (e.persisted) location.reload(); });
start();
