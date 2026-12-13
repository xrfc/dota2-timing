"use strict";

const el = id => document.getElementById(id);
const finite = Number.isFinite;
const placed = p => p && finite(p.x) && finite(p.y);
const clock = t => Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
const sides = {
  2: "天辉",
  3: "夜魇"
};
const creeps = {
  melee: "近战兵",
  ranged: "远程兵",
  flagbearer: "旗兵",
  siege: "攻城车"
};
const proof = {
  observed: "录像记录",
  conditional: "条件估算",
  unknown: "证据不足"
};
const proofClass = {
  observed: "known",
  conditional: "estimate",
  unknown: "unknown"
};
const verdictNames = {
  conditional_before: "假设到达早于末次存活采样",
  conditional_late: "假设到达晚于生命记录终点",
  unknown: "暂时无法判定"
};
const kindNames = {
  previous_attack: "上一次普攻",
  ready: "再次可出手",
  turn: "转身",
  windup: "抬手",
  projectile: "弹道",
  other_attack: "其他控制者出伤提示",
  hp: "血量变动",
  death: "目标兵生命记录",
  command: "操作指令",
  own_damage: "本人控制者出伤提示",
  last_hits: "本人正补计数",
  damage: "受击信息",
  gold: "金钱提示",
  deny: "反补提示",
  anchor: "决策时刻",
  arrival: "假设到达"
};
let catalog, terrain, background, before, after, overview;
let handledAddress;
let active = 0,
  token = 0,
  selected,
  eventIndex = -1,
  world = false;
const name = id => catalog.hero_names?.[id] || id;
const creepName = unit => creeps[unit.kind] || "线兵";
const units = n => !finite(n) ? "未知" : n>0 && n<0.5 ? "不足 1" : String(Math.round(n));
function make(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}
function option(value, label) {
  const o = make("option", label);
  o.value = String(value);
  return o;
}
function table(id, rows) {
  el(id).replaceChildren(...rows.flatMap(([key, value]) => [make("dt", key), make("dd", value)]));
}
function notice(message = "") {
  el("notice").textContent = message;
  el("notice").hidden = !message;
}
async function read(path) {
  const response = await fetch(window.carryMaps?.asset(path) ?? path);
  if (!response.ok) throw Error("读取本地文件失败（" + response.status + "）");
  return response.json();
}
function rel(t) {
  if (!finite(t)) return "时间未知";
  if (t === 0) return "0";
  if (Math.abs(t)<0.001) return t<0 ? "此前不足 0.001" : "此后不足 0.001";
  return (t < 0 ? "−" : "+") + Math.abs(t).toFixed(3).replace(/\.?0+$/, "");
}
function timing(e) {
  if (e?.duration_s === 0 && !finite(e.lo) && !finite(e.hi)) return "耗时 0 秒";
  if (!e || !finite(e.lo) && !finite(e.hi)) return "时间未知";
  if (!finite(e.lo)) return "≤ " + rel(e.hi) + " 秒";
  if (!finite(e.hi)) return "≥ " + rel(e.lo) + " 秒";
  return e.lo === e.hi ? rel(e.lo) + " 秒" : rel(e.lo) + " 至 " + rel(e.hi) + " 秒";
}
const anchorKey = (t, id) => t + "/" + id;
function view() {
  const frame = before?.seconds.find(s => s.t === selected?.t);
  const target = frame?.targets.find(u => u.id === selected.target);
  const analysis = after?.opportunities.find(o => o.t === selected.t && o.target === selected.target);
  return {
    frame,
    target,
    analysis,
    event: analysis?.timeline[eventIndex]
  };
}
function choices() {
  return before.seconds.flatMap(f => f.targets.map(u => ({
    t: f.t,
    target: u.id,
    label: clock(f.t) + " · " + creepName(u) + " · " + units(u.hp) + " 血 · " + u.id
  })));
}
// The frozen label names the unit addressed by the order, not the issuer.
function commandUnit(e) {
  const unit = /^(.+)下令攻击这只兵$/.exec(e.label)?.[1];
  if (!unit || unit === "来源未知单位") return null;
  return unit === "本人" ? "本例英雄" : unit;
}
// In the registered book "death" also includes zero HP and the dying state.
// The published point contains only coordinates. Never reconstruct a cause from its label.
function lifeRecord(e) {
  if (e.status === "observed" && finite(e.hi)) return {
    ...e, label:"末次存活至生命记录终点",
    detail:"区间从末次存活采样到首次见到零血、濒死或死亡。旧记录无法区分这三种情况，实际死亡时刻与致死单位未知。"
  };
  return {...e, label:"只有末次存活采样", detail:"只核实到末次存活采样，此后去向不明。目标消失或录像截止都不能证明死亡。"};
}
function sameStep(a,b) {
  return a.kind === b.kind && a.status === b.status && a.tick === b.tick &&
    a.lo === b.lo && a.hi === b.hi;
}
function checkLife(analysis) {
  const {arrival,death} = analysis.components || {};
  const points = analysis.timeline.filter(e => e.kind === "death");
  if (points.length > 1 || points.some(e => !finite(e.lo) || e.lo < 0 ||
    !(e.status === "observed" && finite(e.hi) || e.status === "unknown" && e.hi == null)) ||
    death && (!points.length || !sameStep(points[0],death)))
    throw Error("目标兵的生命记录与时间线不一致");
  const estimates = analysis.timeline.filter(e => e.kind === "arrival");
  const timed = arrival?.status === "conditional" && finite(arrival.lo) && finite(arrival.hi) &&
    arrival.lo >= 0 && arrival.lo <= arrival.hi;
  if (arrival && (estimates.length !== 1 || !sameStep(estimates[0],arrival) ||
      !(timed || arrival.status === "unknown" && arrival.lo == null && arrival.hi == null)))
    throw Error("到达时间与生命记录的对照不完整");
  if (analysis.verdict === "unknown") return;
  if (!death || !timed || (analysis.verdict === "conditional_before" ?
    !(arrival.hi < death.lo && analysis.held_in_range_until_release === true) :
    !(finite(death.hi) && arrival.lo > death.hi)))
    throw Error("条件比较与目标兵生命记录不一致");
}
function comparison(analysis) {
  const {arrival,death} = analysis.components || {};
  const bounds = death ? lifeRecord(death).detail : "缺少同一只兵的生命记录。";
  if (analysis.verdict === "conditional_before")
    return "录像中目标到最晚出手时仍在参考射程内。不能据此确认命中或正补。" + bounds;
  if (analysis.verdict === "conditional_late") return "这里只比较到达时间，无法判定是否漏补。" + bounds;
  if (!finite(arrival?.hi)) return (arrival?.detail || "无法确定到达时间。") + bounds;
  if (finite(death?.lo) && arrival.hi < death.lo)
    return "到达估计虽早于末次存活采样，但无法确认目标到出手时仍在参考射程内。" + bounds;
  return (finite(death?.hi) ? "到达估计和生命采样区间重叠。" :
    death ? "只有末次存活采样，无法排定先后。" : "") + bounds;
}
function timingAssumptions(analysis) {
  // The first three registered assumptions describe the attack, the fourth the old endpoint.
  const assumptions = (analysis.assumptions || []).slice(0,3);
  if (assumptions.length) assumptions.push("对照录像中的存活与掉血记录。改操作可能改变其他单位的行动。");
  return assumptions;
}
function eventForDisplay(e) {
  if (e?.kind === "death") return lifeRecord(e);
  if (e?.kind === "projectile" && e.label === "追踪弹道终止" && e.status === "observed") {
    return {...e, label:"同编号弹道销毁消息",
      detail:"记录只保留涉及本人或这只兵的发射。无法确认对应哪次发射，销毁原因和是否造成伤害未知。"};
  }
  if (e?.kind !== "command") return e;
  if (e.status !== "observed")
    return {...e, label:"攻击指令待核对", detail:"受令单位和下令人均未核实。"};
  const unit = commandUnit(e);
  // A single message may list multiple unresolved units at the very same tick.
  const grouped = e.detail?.startsWith("同一单位多次下达同目标攻击指令") ||
    (finite(e.lo) && finite(e.hi) && e.hi > e.lo);
  const label = "对该兵的攻击指令 · 受令单位" + (unit ? "为" + unit : "未知");
  const records = grouped ? "多条记录指向这只兵，合并显示首尾时刻。" +
    (unit ? "" : "无法确认受令单位是否相同。") : "指令目标已核对为这只兵。";
  return {...e, label, detail:records + "本页记录无法确认下令人。指令可能取消，实际出手和命中需另查。"};
}
function mapEvent(e) {
  if (!e) return null;
  if (e.kind === "death" && (e.status !== "observed" || !finite(e.hi)))
    return {note: "只有末次存活采样，不能把当时位置标成终点。"};
  if (e.status === "unknown" || e.kind === "command" && e.status !== "observed") return {note: "证据不足，不显示实况标记。"};
  let marker = kindNames[e.kind] || "事件";
  let note = "青色标记为相关单位的参考位置。";
  if (e.status === "conditional") {
    marker = "试算 · " + marker;
    note = "金色标记为条件试算位置。";
  } else if (e.kind === "command") {
    const origin = commandUnit(e) ? e.origin : null;
    const target = placed(e.point), unit = placed(origin);
    if (!target && !unit) return {note:"缺少可定位的指令坐标。"};
    const symbols = target && unit ? "圆圈为受令单位，十字为指令目标。" :
      target ? "十字为指令目标。" : "仅标出受令单位。";
    return {kind:e.kind, origin, point:e.point, marker:target ? "指令目标" : "受令单位",
      note:symbols + "位置取自首条记录，不能确认出手或命中。"};
  } else if (e.kind === "projectile") {
    // Frozen rows share a kind. Only the two launch labels establish a direction.
    if (e.label === "追踪弹道终止") return {note: "对应发射未核实，终止位置和是否命中均未知。"};
    if (e.label === "目标出现躲避弹道消息") return {note: "无法确定躲避的是哪一发。"};
    if (!/的(?:普攻|追踪)弹道指向这只兵$/.test(e.label)) return {note: "没有可标注的发射方向。"};
    marker = placed(e.point) ? "弹道目标" : "发射源";
    note = "标记仅供核对发射源和目标的位置，不能确认命中。";
  } else if (e.kind === "other_attack" || e.kind === "own_damage") {
    // A controller hint identifies the victim but supplies no attacking entity.
    return {point:e.point, marker, note:"提示关联到控制者，施伤单位和方式未知。"};
  } else if (e.kind === "death") {
    if (!placed(e.point)) return {note:"缺少终点采样坐标。"};
    return {kind:e.kind, point:e.point, marker:"生命记录终点",
      note:"标记为首次记录到零血、濒死或死亡时的兵位，具体状态未知。"};
  }
  return {...e, marker, note:placed(e.point) || placed(e.origin) ? note : "缺少可定位的事件坐标。"};
}
function contact(enemy, t) {
  if (enemy.status === "visible" && placed(enemy)) return {
    p: enemy,
    live: true
  };
  if (placed(enemy.last) && Number.isInteger(enemy.last.t) && enemy.last.t >= 0 && enemy.last.t <= t) return {
    p: enemy.last,
    live: false,
    age: t - enemy.last.t
  };
  return null;
}
function localBounds(frame, target, event) {
  const b = terrain.bounds,
    a = frame.actor;
  if (world || !placed(a)) return [b.min_x, b.max_x, b.min_y, b.max_y];
  const near = p => placed(p) && Math.hypot(a.x - p.x, a.y - p.y) <= 1000;
  const points = [a, target, frame.ally, ...frame.creeps.filter(near), ...frame.enemies.map(e => contact(e, frame.t)?.p).filter(near), event?.origin, event?.point].filter(placed);
  const xs = points.map(p => p.x),
    ys = points.map(p => p.y);
  if (finite(a.range)) {
    xs.push(a.x - a.range, a.x + a.range);
    ys.push(a.y - a.range, a.y + a.range);
  }
  const l = Math.min(...xs),
    r = Math.max(...xs),
    d = Math.min(...ys),
    u = Math.max(...ys);
  const cx = (l + r) / 2,
    cy = (d + u) / 2,
    hw = Math.max(320, (r - l) / 2 + 110),
    hh = Math.max(300, (u - d) / 2 + 110);
  return [cx - hw, cx + hw, cy - hh, cy + hh];
}
function draw() {
  if (!selected || !before || el("clip").hidden) return;
  const {
      frame,
      target,
      event: selectedEvent
    } = view(),
    event = mapEvent(selectedEvent),
    canvas = el("map"),
    ctx = canvas.getContext("2d");
  if (!ctx || !canvas.clientWidth || !canvas.clientHeight) return;
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(w * ratio);
  canvas.height = Math.round(h * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const [x0, x1, y0, y1] = localBounds(frame, target, event);
  const scale = Math.min(w / (x1 - x0), h / (y1 - y0));
  const x = p => w / 2 + (p - (x1 + x0) / 2) * scale,
    y = p => h / 2 - (p - (y1 + y0) / 2) * scale;
  const gold = "#ffdd9c",
    red = "#ffab97",
    green = "#9de2ad",
    blue = "#8de5ed",
    b = terrain.bounds;
  ctx.fillStyle = "#203128";
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(background, x(b.min_x), y(b.max_y), (b.max_x - b.min_x) * scale, (b.max_y - b.min_y) * scale);
  ctx.fillStyle = "rgba(14,21,17,.12)";
  ctx.fillRect(0, 0, w, h);
  function ring(p, r, stroke, fill, dash = []) {
    if (!placed(p)) return;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 2;
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.arc(x(p.x), y(p.y), r, 0, 2 * Math.PI);
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function shape(p, vertices, color) {
    if (!placed(p)) return;
    ctx.beginPath();
    vertices.forEach(([dx, dy], i) => i ? ctx.lineTo(x(p.x) + dx, y(p.y) + dy) : ctx.moveTo(x(p.x) + dx, y(p.y) + dy));
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = "#15231b";
    ctx.lineWidth = 1.25;
    ctx.stroke();
  }
  const boxes = [];
  function label(p, s, color) {
    if (!placed(p)) return;
    const px = x(p.x),
      py = y(p.y);
    if (px < 0 || px > w || py < 0 || py > h) return;
    ctx.font = '600 12px "Microsoft YaHei",sans-serif';
    const width = ctx.measureText(s).width + 8,
      l = Math.max(1, Math.min(w - width - 1, px - width / 2));
    for (const dy of [-28, 10, -46, 28, -64, 46]) {
      const top = py + dy;
      if (top < 0 || top + 17 > h || boxes.some(k => l < k[0] + k[2] && l + width > k[0] && top < k[1] + 17 && top + 17 > k[1])) continue;
      ctx.fillStyle = "#111c17ed";
      ctx.fillRect(l, top, width, 17);
      ctx.fillStyle = color;
      ctx.fillText(s, l + 4, top + 13);
      boxes.push([l, top, width]);
      return;
    }
  }
  if (placed(frame.actor) && finite(frame.actor.range) && frame.actor.range > 0) ring(frame.actor, frame.actor.range * scale, gold, "#ffdd9c0a", [5, 4]);
  for (const u of frame.creeps.filter(placed)) {
    ctx.fillStyle = u.team === before.team ? green : red;
    ctx.fillRect(x(u.x) - 2.5, y(u.y) - 2.5, 5, 5);
  }
  for (const ally of frame.allies || []) shape(ally, [[0, -5], [5, 0], [0, 5], [-5, 0]], green);
  shape(frame.ally, [[0, -7], [7, 0], [0, 7], [-7, 0]], green);
  for (const e of frame.enemies) {
    const s = contact(e, frame.t);
    if (!s) continue;
    if (s.live) shape(s.p, [[0, -6], [6, 5], [-6, 5]], red);else ring(s.p, 6, red, null, [2, 3]);
  }
  ring(frame.actor, 5.5, "#322c1f", gold);
  ring(target, 9, gold);
  const facing = event && finite(event.facing_deg) && placed(event.origin) ? event : view().analysis.components?.turn;
  if (facing && finite(facing.facing_deg) && placed(facing.origin)) {
    const angle = facing.facing_deg * Math.PI / 180;
    const ax = x(facing.origin.x),
      ay = y(facing.origin.y);
    const dx = Math.cos(angle),
      dy = -Math.sin(angle),
      ex = ax + 23 * dx,
      ey = ay + 23 * dy;
    ctx.beginPath();
    ctx.moveTo(ax, ay);
    ctx.lineTo(ex, ey);
    ctx.lineTo(ex - 7 * dx + 4 * dy, ey - 7 * dy - 4 * dx);
    ctx.moveTo(ex, ey);
    ctx.lineTo(ex - 7 * dx - 4 * dy, ey - 7 * dy + 4 * dx);
    ctx.strokeStyle = gold;
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  if (event) {
    const color = event.status === "conditional" ? gold : blue,
      dash = event.status === "conditional" ? [3, 4] : [];
    const a = event.origin,
      p = event.point;
    if (event.kind !== "command" && placed(a) && placed(p)) {
      ctx.beginPath();
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      ctx.setLineDash(dash);
      ctx.moveTo(x(a.x), y(a.y));
      ctx.lineTo(x(p.x), y(p.y));
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (placed(a)) ring(a, 7, color, null, dash);
    const spot = placed(p) ? p : a;
    if (placed(spot)) {
      const px = x(spot.x),
        py = y(spot.y);
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(px - 8, py);
      ctx.lineTo(px + 8, py);
      ctx.moveTo(px, py - 8);
      ctx.lineTo(px, py + 8);
      ctx.stroke();
      label(spot, event.marker, color);
    }
  }
  label(target, creepName(target) + " · " + units(target.hp) + " 血", gold);
  label(frame.actor, name(before.actor), gold);
  if (frame.ally) label(frame.ally, name(frame.ally.id), green);
  for (const e of frame.enemies) {
    const s = contact(e, frame.t);
    if (s) label(s.p, name(e.id) + (s.live ? "" : s.age === 0 ? " · 本秒最后露头" : " · " + s.age + " 秒前"), red);
  }
}
function validatePair(row, scene, replay) {
  if (!["id", "match", "team", "t", "actor"].every(k => scene[k] === row[k] && replay[k] === row[k]) || !scene.fingerprint || replay.before_sha256 !== scene.fingerprint) throw Error("时序与所选录像的身份或指纹不一致");
  if (!Array.isArray(scene.seconds) || !Array.isArray(replay.opportunities)) throw Error("时序文件缺少目标清单");
  const keys = new Set();
  for (const frame of scene.seconds) {
    if (!Number.isInteger(frame.t) || !Array.isArray(frame.targets) || !frame.targets.length) throw Error("决策秒缺少合格目标");
    for (const target of frame.targets) {
      const key = anchorKey(frame.t, target.id);
      if (keys.has(key) || target.status !== "in_range" || !["within_low", "within_roll"].includes(target.hp_band)) throw Error("出现重复或不合格的目标");
      keys.add(key);
    }
  }
  if (!keys.size || keys.size !== replay.opportunities.length || !Array.isArray(row.targets) || row.targets.length !== keys.size || new Set(row.targets.map(([t, id]) => anchorKey(t, id))).size !== keys.size || row.targets.some(([t, id]) => !keys.has(anchorKey(t, id)))) throw Error("时序目标清单与目录不一致");
  for (const opp of replay.opportunities) {
    if (opp.case_id !== row.id || !keys.delete(anchorKey(opp.t, opp.target)) || !Object.hasOwn(verdictNames, opp.verdict) || !Array.isArray(opp.timeline) || !opp.timeline.every(e => Object.hasOwn(proof, e.status) && (e.lo == null || finite(e.lo)) && (e.hi == null || finite(e.hi)) && (!finite(e.lo) || !finite(e.hi) || e.lo <= e.hi))) throw Error("时序事件未绑定到当前决策秒和目标");
    checkLife(opp);
  }
}
function updateURL() {
  const u = new URL(window.location.href);
  window.carryMaps?.clearForeignOrigin(u, before.id);
  u.searchParams.set("case", before.id);
  u.hash = new URLSearchParams({
    second: selected.t,
    target: selected.target
  }).toString();
  window.history.replaceState(null, "", u);
  handledAddress = window.location.href;
  const parent = new URL("http://127.0.0.1:18778/");
  parent.searchParams.set("case", before.id);
  parent.hash = u.hash;
  el("parent").href = parent.href;
  el("parent").hidden = false;
  window.carryMaps?.arrival(before.id, selected.t, selected.target);
}
function selectEvent(i) {
  const {
    frame,
    analysis
  } = view();
  const raw = analysis.timeline[i], e = eventForDisplay(raw);
  eventIndex = e ? i : -1;
  Array.from(el("events").children).forEach((li, n) => li.children[0].setAttribute("aria-pressed", String(n === eventIndex)));
  el("event-detail").textContent = e ? e.detail || e.label : "";
  el("back-event").disabled = eventIndex <= 0;
  el("next-event").disabled = eventIndex < 0 || eventIndex === analysis.timeline.length - 1;
  el("event-count").textContent = e ? eventIndex + 1 + " / " + analysis.timeline.length : "0 条";
  const list = el("events"),
    current = list.children[eventIndex];
  if (current && list.clientHeight && (current.offsetTop < list.scrollTop || current.offsetTop + current.offsetHeight > list.scrollTop + list.clientHeight)) {
    list.scrollTop = Math.max(0, current.offsetTop - list.clientHeight / 2);
  }
  const note = e ? (e.label || kindNames[e.kind] || "选中事件") + " · " + timing(e) + "。" + mapEvent(raw).note : "";
  el("map-event").textContent = "站位为 " + clock(frame.t) + " 决策秒。" + note;
  draw();
}
function displayTimeline(analysis) {
  const rows = analysis.timeline.map((event, i) => {
    const e = eventForDisplay(event);
    const li = make("li", ""),
      button = make("button", "");
    const status = make("span", proof[e.status]);
    status.className = "proof " + proofClass[e.status];
    button.append(make("time", timing(e)), status, make("span", e.label || kindNames[e.kind] || "录像事件"));
    button.onclick = () => selectEvent(i);
    li.append(button);
    return li;
  });
  el("events").replaceChildren(...rows);
  const decision = analysis.timeline.findIndex(e => e.kind === "anchor");
  selectEvent(decision >= 0 ? decision : rows.length ? 0 : -1);
}
function jumpToStep(i, button) {
  selectEvent(i);
  const map = el("map"), box = map.getBoundingClientRect?.();
  if (!box || (box.top >= 0 && box.bottom <= window.innerHeight)) return;
  const panel = map.closest(".map-panel");
  const area = panel && panel.getBoundingClientRect().height <= window.innerHeight ? panel : map;
  if (document.activeElement === button) {
    area.tabIndex = -1;
    area.setAttribute("aria-describedby", "map-event");
    area.focus({preventScroll:true});
  }
  area.scrollIntoView({block:"center"});
}
function displaySteps(analysis) {
  const fields = [["previous_attack", "上次普攻"], ["ready", "再次可出手"], ["turn", "转身"], ["windup", "抬手"], ["flight", "飞行"], ["arrival", "本刀到达"], ["death", "生命记录"]];
  const steps = fields.map(([key, label]) => {
    const raw = analysis.components?.[key];
    const e = key === "death" && raw ? lifeRecord(raw) : raw;
    const row = make("div", "");
    row.className = "step";
    const text = make("div", "");
    if (e) {
      const tag = make("span", (proof[e.status] || "证据不足") + " · " + (finite(e.lo) || finite(e.hi) || e.duration_s === 0 ? timing(e) : e.label));
      tag.className = "proof " + (proofClass[e.status] || "unknown");
      text.append(tag);
      if (finite(e.duration_s) && e.duration_s > 0) text.append(make("small",
        e.duration_s < 0.001 ? "用时不足 0.001 秒" : "用时约 " + Number(e.duration_s.toFixed(3)) + " 秒"));
      if (e.detail) text.append(make("p", e.detail));
    } else text.append(make("span", "缺少可核对的记录"));
    const i = e ? analysis.timeline.findIndex(item => sameStep(item,e) &&
      (key === "death" || item.label === e.label)) : -1;
    const keyButton = i >= 0 ? make("button", label) : make("b", label);
    if (i >= 0) {
      keyButton.setAttribute("aria-label", "在地图上查看" + label);
      keyButton.onclick = () => jumpToStep(i, keyButton);
    }
    row.append(keyButton, text);
    return row;
  });
  el("steps").replaceChildren(...steps);
}
function selectAnchor(key) {
  const anchors = choices();
  selected = anchors.find(a => anchorKey(a.t, a.target) === key) || anchors[0];
  el("anchor").value = anchorKey(selected.t, selected.target);
  const {
    frame,
    target,
    analysis
  } = view();
  el("map-heading").textContent = clock(frame.t) + " 决策秒站位";
  el("heading").textContent = name(before.actor) + " · " + clock(frame.t);
  el("case-meta").textContent = sides[before.team] + " · 比赛 " + before.match;
  el("reference").textContent = clock(frame.t) + " 为 0 秒，显示到毫秒。先后按取整前的区间比较，同一采样间隔内可能无法分辨。";
  el("verdict").textContent = verdictNames[analysis.verdict];
  el("reason").textContent = comparison(analysis);
  const death = analysis.components?.death;
  el("arrival-time").textContent = timing(analysis.components?.arrival);
  el("death-time").textContent = timing(death);
  el("death-label").textContent = finite(death?.hi) ? "末次存活至生命记录终点" : "已知存活时间下限";
  const assumptions = timingAssumptions(analysis);
  el("assumptions").replaceChildren(...assumptions.map(text => make("li", text)));
  el("conditions").hidden = !assumptions.length;
  el("conditions").open = false;
  table("facts", [["目标兵", creepName(target) + " · " + target.id], ["目标血量", units(target.hp) + " / " + units(target.max_hp)], ["兵距 / 参考射程", units(target.distance) + " / " + units(target.range) + " 单位"]]);
  displaySteps(analysis);
  displayTimeline(analysis);
  updateURL();
}
function clearSelection() {
  selected = before = after = null;
  eventIndex = -1;
  window.carryMaps?.cancelSelection?.();
  for (const id of ["anchor","map-heading","heading","case-meta","reference","verdict","reason",
                    "arrival-time","death-time","death-label","assumptions","facts","steps",
                    "events","event-detail","event-count","map-event"]) el(id).replaceChildren();
  el("back-event").disabled = el("next-event").disabled = true;
  el("conditions").open = false;
  const map = el("map");
  map.getContext("2d")?.clearRect(0,0,map.width,map.height);
  el("clip").hidden = true;
  el("parent").hidden = true;
  el("parent").removeAttribute?.("href");
}

async function openCase(index, bookmark) {
  if (index < 0 || index >= catalog.cases.length) return;
  const request = ++token;
  active = index;
  clearSelection();
  notice("正在读取这一段…");
  const row = catalog.cases[index];
  el("match").value = String(row.match);
  const family = catalog.cases.filter(c => c.match === row.match);
  el("moment").replaceChildren(...family.map(c => option(c.id, clock(c.t) + " 波 · " + sides[c.team] + " " + name(c.actor))));
  el("moment").value = row.id;
  el("prev").disabled = index === 0;
  el("next").disabled = index === catalog.cases.length - 1;
  el("page").textContent = index + 1 + " / " + catalog.cases.length;
  try {
    if (bookmark === undefined) {
      if (window.carryMaps) window.carryMaps.selectCase(row.id);
      else window.history.replaceState(null, "", new URL("?case="+encodeURIComponent(row.id), window.location.href));
      handledAddress = window.location.href;
    }
    const [scene, replay] = await Promise.all(["before", "after"].map(group => read("/" + group + "/" + encodeURIComponent(row.id) + ".json")));
    if (request !== token) return;
    validatePair(row, scene, replay);
    before = scene;
    after = replay;
    const anchors = choices();
    const wanted = bookmark ? anchorKey(Number(bookmark.second), String(bookmark.target)) : "";
    if (bookmark && !anchors.some(a => anchorKey(a.t, a.target) === wanted)) throw Error("链接指定的决策秒与兵未收入本段");
    el("anchor").replaceChildren(...anchors.map(a => option(anchorKey(a.t, a.target), a.label)));
    el("clip").hidden = false;
    notice();
    selectAnchor(wanted);
  } catch (error) {
    if (request !== token) return;
    clearSelection();
    notice("无法打开这段录像 · " + error.message);
  }
}
function locationCase() {
  if (handledAddress === window.location.href) return;
  handledAddress = window.location.href;
  const url = new URL(window.location.href);
  const wanted = url.searchParams.get("case") ?? catalog.opening?.id ?? catalog.cases[0].id;
  const idx = catalog.cases.findIndex(row => row.id === wanted);
  const mark = new URLSearchParams(url.hash.slice(1));
  const seconds = mark.getAll("second"), targets = mark.getAll("target");
  const linked = seconds.length || targets.length;
  const badMark = linked && (seconds.length !== 1 || targets.length !== 1 || !targets[0] ||
    !/^(0|[1-9]\d*)$/.test(seconds[0]));
  const missing = linked && !badMark && idx >= 0 && !catalog.cases[idx].targets?.some(
    ([t, target]) => String(t) === seconds[0] && String(target) === targets[0]);
  const ambiguous = url.searchParams.getAll("case").length > 1;
  if (idx < 0 || ambiguous || badMark || missing) {
    ++token;
    clearSelection();
    el("moment").value = "";
    notice(ambiguous ? "时序链接只能指定一个案例。" : badMark ? "时序链接需要唯一的采样秒和目标兵。" :
      missing ? "链接指定的决策秒与兵未收入本段。" : "链接中的窗口未收入本机目录");
    return;
  }
  const pair = linked ? {second: seconds[0], target: targets[0]} :
    (!url.searchParams.has("case") ? catalog.opening : null);
  openCase(idx, pair);
}
async function showTotals() {
  if (!el("numbers").open) return;
  try {
    overview ||= await read("/summary.json");
    if (overview.cases !== catalog.cases.length) throw Error("汇总与目录不一致");
    const rows = [["原录像窗口", overview.cases + " 段"], ["涉及比赛", overview.matches + " 场"], ["合格兵秒", overview.opportunities + " 个"]];
    for (const [key, value] of Object.entries(overview.verdict_counts || {})) rows.push([verdictNames[key] || key, units(value) + " 个兵秒"]);
    table("totals", rows);
  } catch (error) {
    table("totals", [["读取失败", error.message]]);
  }
}
async function init() {
  try {
    [catalog, terrain] = await Promise.all([read("/catalog.json"), read("/terrain.json")]);
    if (!Array.isArray(catalog.cases) || !catalog.cases.length) throw Error("本机没有可用窗口");
    background = new Image();
    background.src = window.carryMaps?.asset("/terrain.png") ?? "/terrain.png";
    await background.decode();
    const matches = [...new Set(catalog.cases.map(c => c.match))];
    el("match").replaceChildren(...matches.map(m => option(m, String(m))));
    el("match").onchange = () => openCase(catalog.cases.findIndex(c => String(c.match) === el("match").value));
    el("moment").onchange = () => openCase(catalog.cases.findIndex(c => c.id === el("moment").value));
    el("prev").onclick = () => {
      if (active > 0) openCase(active - 1);
    };
    el("next").onclick = () => {
      if (active < catalog.cases.length - 1) openCase(active + 1);
    };
    el("anchor").onchange = () => selectAnchor(el("anchor").value);
    el("back-event").onclick = () => {
      if (eventIndex > 0) selectEvent(eventIndex - 1);
    };
    el("next-event").onclick = () => {
      if (eventIndex + 1 < view().analysis.timeline.length) selectEvent(eventIndex + 1);
    };
    for (const id of ["world", "local"]) el(id).onclick = () => {
      world = id === "world";
      el("world").setAttribute("aria-pressed", String(world));
      el("local").setAttribute("aria-pressed", String(!world));
      draw();
    };
    el("numbers").ontoggle = showTotals;
    window.addEventListener("resize", draw);
    window.addEventListener("popstate", locationCase);
    window.addEventListener("hashchange", locationCase);
    locationCase();
  } catch (error) {
    notice("无法载入出刀时序地图 · " + error.message);
  }
}
init();
