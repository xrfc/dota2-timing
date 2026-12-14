"use strict";

const $ = id => document.getElementById(id);
const teamName = side => side === 2 ? "天辉" : "夜魇";
const clock = t => Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
const creepNames = {melee: "近战兵", ranged: "远程兵", siege: "攻城车", flagbearer: "旗手兵", lane: "线兵"};
const hpText = unit => Number.isFinite(unit.hp) ? Math.round(unit.hp) + (Number.isFinite(unit.max_hp) ? " / " + Math.round(unit.max_hp) : "") : "血量未知";
const manaText = unit => Number.isFinite(unit.mana) ? Math.floor(unit.mana) + (Number.isFinite(unit.max_mana) ? " / " + Math.floor(unit.max_mana) : "") : "未知";
const notes = new Map();
let catalog, terrain, background, entry, clip, frameIndex, globalView, picked, marks = [];
let generation = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function hero(id) {
  return catalog.hero_names?.[id] || id.replace(/^npc_dota_hero_/, "").replaceAll("_", " ");
}

async function read(path) {
  const response = await fetch(path, {cache: "no-store"});
  if (!response.ok) throw Error("读取本地资料失败，请刷新后重试。");
  return response.json();
}

function setNotice(message) {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}

const current = () => clip.frames[frameIndex];
const decision = () => frameIndex === clip.frames.length - 1;
const hasPoint = unit => unit && Number.isFinite(unit.x) && Number.isFinite(unit.y);
const localUnit = (id, frame) => [...frame.heroes, ...frame.creeps].find(unit => unit.id === id);
const kindName = unit => creepNames[unit.kind] || "线兵";

function option(value, text) {
  const node = element("option", text);
  node.value = value;
  return node;
}

function casePicker() {
  const matches = [...new Set(catalog.cases.map(item => item.match))];
  $("match").replaceChildren(...matches.map(match => option(match, String(match))));
  $("nav").hidden = false;
}

function rejectEntry(error, serial) {
  if (serial !== generation) return;
  $("case").hidden = true;
  setNotice(error.message || "无法读取该片段。");
}

async function openCase(index) {
  const serial = ++generation;
  const item = catalog.cases[index];
  $("case").hidden = true;
  $("map").title = "";
  clip = null;
  entry = item;
  $("match").value = item.match;
  const inMatch = catalog.cases.filter(other => other.match === item.match);
  $("moment").replaceChildren(...inMatch.map(other => option(other.id, clock(other.t) + " · " + teamName(other.side) + " · " + hero(other.hero))));
  $("moment").value = item.id;
  $("counter").textContent = (index + 1) + " / " + catalog.cases.length;
  $("prev").disabled = index === 0;
  $("next").disabled = index === catalog.cases.length - 1;
  setNotice("正在打开这波兵…");
  try {
    const data = await read("case/" + encodeURIComponent(item.id) + ".json");
    if (serial !== generation) return;
    if (data.id !== item.id || data.t !== item.t || data.team !== item.side || data.actor !== item.hero ||
        !data.frames.length || data.frames.at(-1).t !== data.t ||
        data.frames.some((frame, i) => frame.t > data.t || (i > 0 && data.frames[i-1].t >= frame.t))) {
      throw Error("时刻或视角与选中片段不符。");
    }
    clip = data;
    frameIndex = data.frames.length - 1;
    globalView = false;
    picked = null;
    const url = new URL(location.href);
    url.searchParams.set("case", item.id);
    history.replaceState(null, "", url);
    $("view-title").textContent = clock(data.t) + " · " + hero(data.actor);
    $("subtitle").textContent = teamName(data.team) + "视角 · " + (data.lane === "top" ? "上路" : "下路") + " · 比赛 " + item.match;
    $("frame").max = frameIndex;
    $("earliest").textContent = "最早 " + clock(data.frames[0].t);
    document.querySelector(".more").open = false;
    setNotice("");
    $("case").hidden = false;
    renderFrame();
    showNote();
  } catch (error) {
    rejectEntry(error, serial);
  }
}

function enemyStatus(enemy, t) {
  if (enemy.status === "visible" && enemy.last?.t === t) return "当帧可见";
  const state = {hidden:"视野外", visible:"可见 · 当前坐标未知"}[enemy.status] || "可见性未知";
  if (!enemy.last) return state + " · 无已见坐标";
  return state + " · " + clock(enemy.last.t) + " 露头（" + (t - enemy.last.t) + " 秒前）";
}

function healthLine(box, unit, label, enemy) {
  const line = element("div", undefined, "vitals");
  line.append(element("span", label), element("span", unit ? "生命 " + hpText(unit) : "位置及血量未知"));
  box.append(line);
  if (!unit || !Number.isFinite(unit.max_hp) || unit.max_hp <= 0 || !Number.isFinite(unit.hp)) return;
  const meter = element("div", undefined, "health" + (enemy ? " enemy-hp" : ""));
  const bar = element("i");
  bar.style.width = (100 * Math.max(0, Math.min(1, unit.hp / unit.max_hp))) + "%";
  meter.append(bar);
  box.append(meter);
}

function choosePoint(id, full) {
  picked = id;
  globalView = full;
  draw();
}

function renderFrame() {
  const frame = current();
  $("frame").value = frameIndex;
  $("time").textContent = clock(frame.t) + (decision() ? " · 决策秒" : " · 此前 " + (clip.t - frame.t) + " 秒");
  $("frame").setAttribute("aria-valuetext", $("time").textContent);
  $("back").disabled = frameIndex === 0;
  $("forward").disabled = decision();
  $("reset-time").disabled = decision();
  const target = decision() && frame.creeps.find(unit => unit.id === clip.target);
  $("role-note").textContent = decision() ? "操控视角取决策秒同路正补领先者。此刻补刀 " + clip.actor_lh + " 对 " + clip.partner_lh + "。" : "正在回看同路两人的此前站位。";
  const allies = frame.creeps.filter(unit => unit.team === clip.team).length;
  $("counts").textContent = (decision() ? "距观察兵 1800 内" : "距当帧同路英雄 1800 内") + " · 己方 " + allies + " / 可见敌方 " + (frame.creeps.length - allies);
  const targetBox = $("target-info");
  targetBox.replaceChildren();
  if (target) healthLine(targetBox, target, "◎ 观察兵 · " + kindName(target), true);
  else targetBox.textContent = decision() ? "该帧未记录观察兵的位置。" : "拖至决策秒查看观察兵。";
  $("duo").replaceChildren();
  for (const [id, label] of [[clip.actor, "你"], [clip.partner, "队友"]]) {
    const visible = localUnit(id, frame);
    healthLine($("duo"), visible, label + " · " + hero(id), false);
    if (visible) $("duo").append(element("small", "法力 " + manaText(visible), "mana"));
  }
  $("enemies").replaceChildren();
  for (const enemy of frame.enemies) {
    const unit = frame.heroes.find(h => h.id === enemy.id);
    const place = (enemy.status === "visible" && hasPoint(unit)) || hasPoint(enemy.last);
    const line = element("li");
    const name = element(place ? "button" : "span", hero(enemy.id), place ? "link" : "");
    if (place) {
      name.type = "button";
      name.title = "在全图标出该英雄已知的位置";
      name.addEventListener("click", () => choosePoint(enemy.id, true));
    }
    const status = element("small", enemyStatus(enemy, frame.t));
    if (unit) status.append(element("span", "生命 " + hpText(unit) + " · 法力 " + manaText(unit), "resources"));
    line.append(name, status);
    $("enemies").append(line);
  }
  $("creeps").replaceChildren();
  for (const unit of frame.creeps) {
    const label = (unit.team === clip.team ? "己" : "敌") + " · " + kindName(unit) + " · " + hpText(unit);
    const li = element("li"), button = element("button", label);
    button.title = "在局部地图标出这只线兵";
    button.type = "button";
    button.addEventListener("click", () => choosePoint(unit.id, false));
    li.append(button);
    $("creeps").append(li);
  }
  draw();
}

function extent(frame, width, height) {
  const b = terrain.bounds;
  if (globalView) {
    return {cx: (b.min_x + b.max_x) / 2, cy: (b.min_y + b.max_y) / 2,
      scale: Math.min(width / (b.max_x - b.min_x), height / (b.max_y - b.min_y))};
  }
  const ids = decision() ? [clip.actor, clip.partner, clip.target, clip.opponent, picked] : [clip.actor, clip.partner, picked];
  const focus = ids.filter(Boolean).map(id => localUnit(id, frame)).filter(hasPoint);
  if (!focus.length) {
    return {cx:(b.min_x + b.max_x) / 2, cy:(b.min_y + b.max_y) / 2,
      scale:Math.min(width / (b.max_x - b.min_x), height / (b.max_y - b.min_y))};
  }
  const xs = focus.map(p => p.x), ys = focus.map(p => p.y);
  const left = Math.min(...xs), right = Math.max(...xs), bottom = Math.min(...ys), top = Math.max(...ys);
  return {cx: (left + right) / 2, cy: (bottom + top) / 2,
    scale: Math.min(width / Math.max(1400, right - left + 540), height / Math.max(1100, top - bottom + 450))};
}

function draw() {
  if (!clip || $("case").hidden) return;
  const canvas = $("map"), width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ctx = canvas.getContext("2d");
  const dpr = Math.min(window.devicePixelRatio || 1, 3);
  canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
  ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
  const frame = current(), {cx, cy, scale} = extent(frame, width, height);
  const x = unit => width / 2 + (unit.x - cx) * scale;
  const y = unit => height / 2 - (unit.y - cy) * scale;
  const b = terrain.bounds;
  ctx.drawImage(background, x({x:b.min_x}), y({y:b.max_y}), (b.max_x - b.min_x) * scale, (b.max_y - b.min_y) * scale);
  ctx.fillStyle = "rgba(7,16,13,.29)"; ctx.fillRect(0, 0, width, height);
  marks = [];
  const gold = "#ffe194", ally = "#86e3c5", enemy = "#ff998b";
  const labels = [];
  function mark(unit, type, color, label = "") {
    if (!hasPoint(unit)) return;
    const px = x(unit), py = y(unit);
    if (px < 0 || py < 0 || px > width || py > height) return;
    marks.push({id:unit.id, x:px, y:py, label});
    const isGhost = type === "ghost", isHero = type === "hero";
    const r = isGhost ? 6 : isHero ? (globalView ? 5 : 7) : (globalView ? 2 : 3.7);
    ctx.save(); ctx.beginPath();
    if (isGhost || (isHero && unit.team === clip.team)) ctx.arc(px, py, r, 0, 2 * Math.PI);
    else if ((isHero && unit.team !== clip.team) || unit.kind === "ranged") {
      ctx.moveTo(px, py-r-1); ctx.lineTo(px+r+1, py); ctx.lineTo(px, py+r+1); ctx.lineTo(px-r-1,py); ctx.closePath();
    } else ctx.rect(px-r, py-r, r*2, r*2);
    ctx.fillStyle = isGhost ? "rgba(30,20,15,.55)" : color;
    ctx.fill();
    ctx.strokeStyle = isGhost ? color : "#14201c"; ctx.lineWidth = isGhost ? 2 : 1.5;
    if (isGhost) ctx.setLineDash([3,2]); ctx.stroke(); ctx.setLineDash([]);
    const isTarget = decision() && unit.id === clip.target;
    if (isTarget || picked === unit.id) {
      ctx.beginPath(); ctx.arc(px, py, r+4, 0, Math.PI*2); ctx.lineWidth = 2;
      ctx.strokeStyle = picked === unit.id ? "#fff" : gold; ctx.stroke();
    }
    if (isHero || isTarget || picked === unit.id) {
      if (!globalView || picked === unit.id)
        labels.push({px,py,r,color,text:label, priority:picked === unit.id ? 0 : isTarget ? 1 : unit.id === clip.actor ? 2 : 3});
    }
    ctx.restore();
  }
  for (const e of frame.enemies) {
    if (e.last && !frame.heroes.some(unit => unit.id === e.id)) mark({...e.last, id:e.id}, "ghost", enemy, hero(e.id) + " · " + clock(e.last.t));
  }
  for (const unit of frame.creeps) mark(unit, "creep", unit.team === clip.team ? ally : enemy, (decision() && unit.id === clip.target ? "观察兵 " : "") + kindName(unit) + " " + (unit.hp ?? "?"));
  for (const unit of frame.heroes) {
    const color = unit.id === clip.actor ? gold : unit.team === clip.team ? ally : enemy;
    mark(unit, "hero", color, (unit.id === clip.actor ? "你 · " : "") + hero(unit.id));
  }
  // Keep the labels linked to their marks even when four heroes stand together.
  const placed = [];
  ctx.font = "600 12px system-ui, sans-serif";
  for (const {px,py,r,color,text} of labels.sort((a,b) => a.priority - b.priority)) {
    const w = ctx.measureText(text).width + 10, h = 19;
    const lx = Math.max(1, Math.min(width-w-1, px-w/2));
    const tries = [-1,1,-2,2,-3,3,-4,4];
    let ly;
    for (const step of tries) {
      const top = step < 0 ? py-r-4+step*h : py+r+4+(step-1)*h;
      if (top < 0 || top+h > height || placed.some(p => lx<p.x+p.w+2 && lx+w+2>p.x && top<p.y+h+1 && top+h+1>p.y)) continue;
      ly = top; break;
    }
    if (ly === undefined) continue;
    ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(Math.min(lx+w,Math.max(lx,px)), ly > py ? ly : ly+h);
    ctx.strokeStyle = color;ctx.lineWidth = 1;ctx.stroke();
    ctx.fillStyle = "#14221ff2";ctx.fillRect(lx,ly,w,h);ctx.fillStyle = color;ctx.fillText(text,lx+5,ly+14);
    placed.push({x:lx,y:ly,w});
  }
  $("local").setAttribute("aria-pressed", String(!globalView));
  $("whole").setAttribute("aria-pressed", String(globalView));
  canvas.setAttribute("aria-label", teamName(clip.team) + "视角 " + clock(frame.t) + " · " + (globalView ? "全图" : "兵线附近") + "，单位状态见地图旁列表");
}

function moveFrame(index) {
  frameIndex = Math.max(0, Math.min(clip.frames.length - 1, index));
  picked = null;
  renderFrame();
}

function note() {
  if (!notes.has(entry.id)) notes.set(entry.id, {answer:"", locked:false, reveal:null});
  return notes.get(entry.id);
}

function paintReveal(data) {
  const box = $("observed");
  box.replaceChildren(element("h3", "录像记录 · " + clock(data.start) + " 至 " + clock(data.end)));
  box.append(element("p", Number.isFinite(data.last_hits) ? hero(clip.actor) + "的补刀计数增加 " + data.last_hits + "。计数涵盖此窗口的全部补刀。" : "这段的补刀计数变化未知。"));
  const target = data.target_state;
  if (target?.status === "dead") box.append(element("p", "观察兵在 " + clock(target.t) + " 被记为未存活，旧记录合并了濒死与死亡。最后一击归属仍待核实。"));
  else if (target?.status === "visible_alive") box.append(element("p", "观察兵在 " + clock(target.t) + " 仍可见并存活，剩余生命 " + (target.hp ?? "未知") + "。"));
  else box.append(element("p", "此窗口内未能确认观察兵的最终状态。"));
  box.append(element("p", data.damage_window_known ? "涉及同路两人的可核实英雄伤害 · " + data.damage.length + " 条" : "此时段的英雄伤害记录覆盖未知。"));
  const list = element("ul", undefined, "event-list");
  for (const hit of data.damage) list.append(element("li", clock(hit.t) + "　" + hero(hit.attacker) + " → " + hero(hit.target) + "　" + hit.value + " 伤害"));
  box.append(list);
  if (data.damage_uncertain) box.append(element("p", "另有 " + data.damage_uncertain + " 条伤害记录未能核实归属。"));
  box.append(element("p", "录像能核对实际发生的事。是否放弃某一刀、玩家原本的意图和另一选择的后果仍未知。", "hint"));
}

function showNote() {
  const record = note();
  $("answer").value = record.answer;
  $("answer").readOnly = record.locked;
  $("lock").disabled = Boolean(record.reveal);
  $("lock").textContent = record.reveal ? "判断已锁定" : record.locked ? "重试读取录像记录" : "锁定判断，揭示录像";
  $("observed").hidden = !record.reveal;
  $("observed").replaceChildren();
  if (record.reveal) paintReveal(record.reveal);
}

async function reveal() {
  const serial = generation, record = note(), id = entry.id;
  record.answer = $("answer").value;
  record.locked = true;
  $("answer").readOnly = true;
  $("lock").disabled = true;
  $("lock").textContent = "正在读取录像…";
  try {
    const data = await read("reveal/" + encodeURIComponent(id) + ".json");
    if (serial !== generation) return;
    if (data.id !== id || data.start !== clip.t || !(data.end > data.start) || !Array.isArray(data.damage)) throw Error("录像记录与片段时刻不符。");
    record.reveal = data;
    showNote();
  } catch (error) {
    if (serial !== generation) return;
    showNote();
    $("observed").textContent = error.message;
    $("observed").hidden = false;
  }
}

async function start() {
  try {
    [catalog, terrain] = await Promise.all([read("catalog.json"), read("terrain.json")]);
    const b = terrain.bounds;
    if (!b || ![b.min_x,b.max_x,b.min_y,b.max_y].every(Number.isFinite) || b.max_x <= b.min_x || b.max_y <= b.min_y) throw Error("地图坐标范围无效。");
    background = new Image(); background.src = "terrain.png"; await background.decode();
    if (!catalog.cases.length) { setNotice("已处理的比赛中没有满足条件的片段。"); return; }
    casePicker();
    const id = new URLSearchParams(location.search).get("case");
    const index = catalog.cases.findIndex(item => item.id === id);
    await openCase(Math.max(index, 0));
    if (id && index < 0 && clip) setNotice("链接指定的片段不存在，当前已打开第一例。");
  } catch (error) {
    setNotice(error.message || "无法加载复盘资料。");
  }
}

$("match").addEventListener("change", e => openCase(catalog.cases.findIndex(item => String(item.match) === e.target.value)));
$("moment").addEventListener("change", e => openCase(catalog.cases.findIndex(item => item.id === e.target.value)));
$("prev").addEventListener("click", () => openCase(catalog.cases.indexOf(entry)-1));
$("next").addEventListener("click", () => openCase(catalog.cases.indexOf(entry)+1));
$("back").addEventListener("click", () => moveFrame(frameIndex-1));
$("forward").addEventListener("click", () => moveFrame(frameIndex+1));
$("reset-time").addEventListener("click", () => moveFrame(clip.frames.length-1));
$("frame").addEventListener("input", e => moveFrame(Number(e.target.value)));
$("local").addEventListener("click", () => choosePoint(null, false));
$("whole").addEventListener("click", () => choosePoint(null, true));
$("map").addEventListener("click", e => {
  const box = e.currentTarget.getBoundingClientRect();
  const near = marks.map(m => ({m, distance:Math.hypot(e.clientX-box.left-m.x,e.clientY-box.top-m.y)}))
    .sort((a,b) => a.distance-b.distance)[0];
  if (near?.distance <= 13) choosePoint(near.m.id, globalView);
});
$("answer").addEventListener("input", e => { if (!note().locked) note().answer = e.target.value; });
$("lock").addEventListener("click", reveal);
new ResizeObserver(draw).observe($("map"));
start();
