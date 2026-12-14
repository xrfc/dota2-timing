"use strict";

const byId = id => document.getElementById(id);
const clock = seconds => Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
const numberOrUnknown = value => Number.isFinite(value) ? String(Math.round(value)) : "未知";
const yesNo = value => value === true ? "会" : value === false ? "不会" : "未作预期";
const creepNames = {melee: "近战兵", ranged: "远程兵", siege: "攻城车", flagbearer: "旗手兵", lane: "线兵"};
const badges = {
  available: ["基础条件有依据", "positive"], conditional: ["有条件", ""], unknown: ["缺证", "unknown"],
  observed: ["已记录", "positive"], not_observed: ["未观察到", ""],
  met: ["达成", "positive"], missed: ["未达成", "negative"],
  supported: ["吻合", "positive"], contradicted: ["与预期相反", "negative"]
};

// Only the first sentence in the frozen claims describes the general rule.
// Keep the exact case evidence, the expected value and the sealed assessment intact.
const claimRules = new Map([
  ["farm", [
    "当前本人距观察兵不超过距这名对手，预期窗口内至少增加一个补刀。",
    "若本人到观察兵的距离不超过到焦点对手的距离，就预计八秒内补刀数会增加。"
  ]],
  ["pressure", [
    "本人和这名对手的距离比两秒前缩短，预期本人将在窗口内对其造成可核实的伤害。",
    "若本人比两秒前更靠近焦点对手，就预计八秒内会对其造成可核实的伤害。"
  ]],
  ["partner_alive", [
    "将队友过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "按过去两秒的净生命变化速度推算，若队友八秒后生命值仍大于零，就预计队友在窗末存活。"
  ]],
  ["self_alive", [
    "将本人过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "按过去两秒的净生命变化速度推算，若本人八秒后生命值仍大于零，就预计本人在窗末存活。"
  ]],
  ["separation", [
    "队友与这名对手过去两秒的距离已经拉开，预期八秒末的距离比现在更大。",
    "若队友与焦点对手的距离比两秒前更远，就预计八秒后两人之间的距离比现在更大。"
  ]]
]);

// The published integer distances may coincide. Use the sealed comparison
// without inferring strict inequality from a non-strict rule.
function farmDistanceNote(expected) {
  if (typeof expected !== "boolean") return "";
  return expected ? "取整前，观察兵比焦点对手更近或同距。" : "取整前，焦点对手比观察兵更近。";
}

function claimDistanceNote({key, expected}, evidence) {
  if (typeof expected !== "boolean") return "";
  if (key === "farm" && /^距观察兵 (\d+)，距这名对手 \1。$/.test(evidence)) return farmDistanceNote(expected);
  if (key === "pressure" && /^距这名对手从 (\d+) 变为 \1。$/.test(evidence))
    return "取整前，过去两秒本人与焦点对手的距离" + (expected ? "缩短了。" : "未缩短。");
  if (key === "separation" && /^队友与这名对手的可见距离从 (\d+) 变为 \1。$/.test(evidence))
    return "取整前，过去两秒队友与焦点对手的距离" + (expected ? "增大了。" : "未增大。");
  return "";
}

function displayClaim(claim) {
  const rule = claimRules.get(claim.key);
  if (!rule || !claim.text.startsWith(rule[0])) return claim;
  const evidence = claim.text.slice(rule[0].length);
  return {...claim, text: rule[1] + " 本例依据 · " + evidence + claimDistanceNote(claim, evidence)};
}

let catalog;
let terrain;
let background;
let index = 0;
let current = null;
let generation = 0;
let wholeMap = false;
let summaryLoaded = false;
// The server marks four-book pages even if the optional link script failed to load.
const summaryNeedsReveal = document.documentElement?.dataset?.chronology === "1" ||
  Boolean(window.carryChronology);

function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = String(text);
  if (className) item.className = className;
  return item;
}

async function getJson(url) {
  const response = await fetch(window.carryMaps?.asset(url) ?? url, {cache: "no-store"});
  if (!response.ok) throw Error("本地文件读取失败，请重试。");
  return response.json();
}

function nameOf(id) {
  return catalog.hero_names[id] || String(id).replace(/^npc_dota_hero_/, "").replaceAll("_", " ");
}

function localizeAbilities(text) {
  return text.replace(/[a-z][a-z0-9]*_[a-z0-9_]+/g, name => catalog.ability_names?.[name] || name);
}

function option(value, text) {
  const item = node("option", text);
  item.value = value;
  return item;
}

function notice(text) {
  byId("notice").textContent = text;
  byId("notice").hidden = !text;
}

function distance(first, second) {
  if (![first?.x,first?.y,second?.x,second?.y].every(Number.isFinite)) return "未知";
  return numberOrUnknown(Math.hypot(first.x - second.x, first.y - second.y));
}

function cooldown(value) {
  if (!Number.isFinite(value) || value < 0) return "未知";
  if (value === 0) return "0 秒";
  return value < .1 ? "不足 0.1 秒，仍在冷却" : value.toFixed(1) + " 秒";
}

// The original cover sentence rounded positive cooldowns to a whole second.
// Use only the spell in the decision snapshot. Keep the sealed status unchanged.
function displayPlan(plan) {
  if (plan.key !== "cover") return plan;
  const state = current.context.actor_state;
  const spell = state?.abilities?.find(item => item.name === "medusa_gorgon_grasp");
  if (!spell) return plan;
  if (spell.hidden !== false || !(spell.level > 0))
    return {...plan, text:"当前无法核实已学且可见的箭网。仍需另查基础普攻距离和移动代价。"};
  const target = current.case.frames.at(-1).heroes;
  const unit = id => target.find(h => h.id === id);
  const gap = distance(unit(current.case.actor), unit(current.case.opponent));
  const text = "箭网等级 " + numberOrUnknown(spell.level) + "，冷却 " + cooldown(spell.cd) +
    "。当前法力 " + numberOrUnknown(state.mana) + "，耗蓝 " + numberOrUnknown(spell.mana_cost) +
    "，基础施法距离 " + numberOrUnknown(spell.base_cast_range) + "，" +
    (gap === "未知" ? "对手距离未知" : "距对手约 " + gap) +
    "。还需核对施法限制、朝向和对手移动。掩护条件也可能来自基础普攻距离。";
  return {...plan, text};
}

function listFacts(container, title, entries) {
  const list = node("ul", undefined, "facts");
  for (const entry of entries) list.append(node("li", entry));
  container.append(node("h4", title), list);
}

function rows(id, items, display, detail) {
  const box = byId(id);
  box.replaceChildren();
  for (const item of items) {
    const row = node("div", undefined, "row");
    const header = node("header");
    const [status, color] = display(item);
    header.append(node("strong", item.label), node("span", status, ("badge " + color).trim()));
    row.append(header, node("p", localizeAbilities(item.text)));
    if (detail) row.append(node("p", detail(item)));
    box.append(row);
  }
}

function statusOf(item) {
  return badges[item.status] || badges.unknown;
}

function lastSeenText(enemy, t) {
  const state = {hidden: "视野外", visible: "可见，位置未知"}[enemy.status] || "可见性未知";
  if (!enemy.last) return state + " · 没有已见坐标";
  const age = t - enemy.last.t;
  if (enemy.status === "visible" && age === 0) return "当秒可见";
  return state + " · " + clock(enemy.last.t) + " 最后露头，距今 " + age + " 秒";
}

function renderMapFacts() {
  const {case: clip, context} = current;
  const frame = clip.frames.at(-1);
  const {heroes, creeps} = frame;
  const actor = heroes.find(unit => unit.id === clip.actor);
  const partner = heroes.find(unit => unit.id === clip.partner);
  const opponent = heroes.find(unit => unit.id === clip.opponent);
  const target = creeps.find(unit => unit.id === clip.target);
  const creepDistance = distance(actor, target), enemyDistance = distance(actor, opponent);
  const note = creepDistance !== "未知" && creepDistance === enemyDistance
    ? farmDistanceNote(current.assessment.claims.find(item => item.key === "farm")?.expected) : "";
  byId("distances").textContent = "本人距观察兵 " + creepDistance + " · 距" +
    nameOf(clip.opponent) + " " + enemyDistance + " 游戏单位" + (note ? "。" + note : "");
  byId("units").textContent = target
    ? "观察兵 · " + (creepNames[target.kind] || "线兵") + "　生命 " +
      numberOrUnknown(target.hp) + " / " + numberOrUnknown(target.max_hp)
    : "观察兵当前状态未知";
  const visible = frame.enemies.filter(enemy => enemy.status === "visible").length;
  byId("gank").textContent = "敌方当秒可见 " + visible + " / " + frame.enemies.length + "。 " +
    (visible === frame.enemies.length ? "可在全图查看已知站位。" : "视野外敌人的移动方向未知，无法确认是否有人来抓。");
  const vitals = byId("vitals");
  vitals.replaceChildren();
  listFacts(vitals, "决策秒血蓝", [actor, partner, opponent].filter(Boolean).map(unit =>
    nameOf(unit.id) + " · 生命 " + numberOrUnknown(unit.hp) + " / " + numberOrUnknown(unit.max_hp) +
    "，法力 " + numberOrUnknown(unit.mana) + " / " + numberOrUnknown(unit.max_mana)));
  const spells = byId("abilities");
  spells.replaceChildren();
  const learned = (context.actor_state?.abilities || []).filter(spell =>
    spell.level > 0 && spell.hidden !== true && !spell.name.startsWith("special_bonus"));
  const visibleSkills = learned.filter(spell => spell.hidden === false);
  const uncertainSkills = learned.filter(spell => spell.hidden !== false);
  function spellText(spell) {
    const label = catalog.ability_names?.[spell.name] || spell.name;
    return label + " · 等级 " + spell.level + "，冷却 " + cooldown(spell.cd) +
      "，耗蓝 " + numberOrUnknown(spell.mana_cost) +
      (Number.isFinite(spell.base_cast_range) ? "，基础施法距离 " + spell.base_cast_range : "");
  }
  listFacts(spells, "本人已学习的可见技能", visibleSkills.length
    ? visibleSkills.map(spellText) : ["未确认有可见的已学技能。"]);
  if (uncertainSkills.length) {
    listFacts(spells, "已学技能 · 隐藏状态未知", uncertainSkills.map(spellText));
  }
  const enemies = byId("sightings");
  enemies.replaceChildren();
  listFacts(enemies, "敌方五人的当时信息", frame.enemies.map(enemy =>
    nameOf(enemy.id) + " · " + lastSeenText(enemy, clip.t)));
}

function drawMap() {
  if (!current || !terrain || !background) return;
  const clip = current.case;
  const frame = clip.frames.at(-1);
  const canvas = byId("map");
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const b = terrain.bounds;
  const {heroes, creeps} = frame;
  const actor = heroes.find(unit => unit.id === clip.actor);
  const partner = heroes.find(unit => unit.id === clip.partner);
  let lowX = b.min_x, highX = b.max_x, lowY = b.min_y, highY = b.max_y;
  if (!wholeMap && actor && partner) {
    const near = heroes.filter(unit => [actor, partner].some(ally =>
      Math.hypot(unit.x - ally.x, unit.y - ally.y) <= 1150));
    const points = [...near, ...creeps.filter(unit => unit.id === clip.target)];
    lowX = Math.min(...points.map(p => p.x)) - 210;
    highX = Math.max(...points.map(p => p.x)) + 210;
    lowY = Math.min(...points.map(p => p.y)) - 210;
    highY = Math.max(...points.map(p => p.y)) + 210;
  }
  const scale = Math.min(width / (highX - lowX), height / (highY - lowY));
  const px = x => (x - (lowX + highX) / 2) * scale + width / 2;
  const py = y => ((highY + lowY) / 2 - y) * scale + height / 2;
  ctx.fillStyle = "#202e24";
  ctx.fillRect(0, 0, width, height);
  ctx.drawImage(background, px(b.min_x), py(b.max_y),
    (b.max_x - b.min_x) * scale, (b.max_y - b.min_y) * scale);
  const labels = [];
  function label(text, x, y, color) {
    ctx.font = '600 12px "Microsoft YaHei",sans-serif';
    const w = ctx.measureText(text).width + 8, h = 17;
    const left = Math.max(0, Math.min(width - w, x - w / 2));
    const positions = [y - 25, y + 7, y - 42, y + 24].map(n => Math.max(0, Math.min(height - h, n)));
    const top = positions.find(n => labels.every(r => left + w <= r.x || left >= r.x + r.w ||
      n + h <= r.y || n >= r.y + r.h)) ?? positions[0];
    ctx.fillStyle = "#121b16";
    ctx.fillRect(left, top, w, h);
    ctx.fillStyle = color;
    ctx.fillText(text, left + 4, top + 13);
    labels.push({x:left, y:top, w, h});
  }
  for (const unit of creeps) {
    const x = px(unit.x), y = py(unit.y);
    ctx.fillStyle = unit.team === clip.team ? "#8ed6ac" : "#f6a297";
    ctx.fillRect(x - 2.5, y - 2.5, 5, 5);
    if (unit.id === clip.target) {
      ctx.strokeStyle = "#f2cf81";
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(x, y, 7, 0, 2 * Math.PI); ctx.stroke();
      if (!wholeMap) label("观察兵 " + numberOrUnknown(unit.hp), x, y, "#f2cf81");
    }
  }
  if (wholeMap) {
    for (const enemy of frame.enemies) {
      if (!enemy.last || enemy.last.t >= frame.t) continue;
      const x = px(enemy.last.x), y = py(enemy.last.y);
      ctx.strokeStyle = "#f6a297";
      ctx.setLineDash([2, 2]); ctx.beginPath(); ctx.arc(x, y, 6, 0, 2 * Math.PI); ctx.stroke();
      ctx.setLineDash([]);
      label(nameOf(enemy.id) + " · " + clock(enemy.last.t), x, y, "#f6a297");
    }
  }
  for (const hero of heroes) {
    const x = px(hero.x), y = py(hero.y);
    if (x < 0 || x > width || y < 0 || y > height) continue;
    const ally = hero.team === clip.team;
    const color = hero.id === clip.actor ? "#f2cf81" : ally ? "#8ed6ac" : "#f6a297";
    ctx.fillStyle = color; ctx.strokeStyle = "#142019"; ctx.lineWidth = 1.5; ctx.beginPath();
    if (ally) ctx.arc(x, y, 5, 0, 2 * Math.PI);
    else {
      ctx.moveTo(x, y - 6); ctx.lineTo(x + 6, y); ctx.lineTo(x, y + 6); ctx.lineTo(x - 6, y); ctx.closePath();
    }
    ctx.fill(); ctx.stroke();
    const hp = !wholeMap && Number.isFinite(hero.hp) ? " " + numberOrUnknown(hero.hp) + "血" : "";
    label((hero.id === clip.actor ? "你 · " : "") + nameOf(hero.id) + hp, x, y, color);
  }
  byId("local").setAttribute("aria-pressed", String(!wholeMap));
  byId("world").setAttribute("aria-pressed", String(wholeMap));
}

function displayBefore() {
  const {case: clip, assessment} = current;
  const entry = catalog.cases[index];
  byId("heading").textContent = clock(clip.t) + " · " + nameOf(clip.actor);
  byId("context-line").textContent = (clip.team === 2 ? "天辉" : "夜魇") + "视角 · " +
    (clip.lane === "bot" ? "下路" : "上路") + " · 同路队友 " + nameOf(clip.partner);
  byId("original").href = "http://127.0.0.1:18772/?case=" + encodeURIComponent(entry.id);
  byId("priority").replaceChildren(node("strong", assessment.focus.label), node("p", assessment.focus.text));
  rows("plans", assessment.plans.map(displayPlan), statusOf);
  rows("claims", assessment.claims.map(displayClaim), claim =>
    [yesNo(claim.expected), claim.expected === null ? "unknown" : ""]);
  renderMapFacts();
  byId("case").hidden = false;
  drawMap();
}

let sampleControl, sampleInfo, sampleTicket = 0;

function resetSample(selected = false) {
  ++sampleTicket;
  if (!sampleControl) return;
  sampleControl.disabled = false;
  sampleInfo.textContent = selected ?
    "已选示例。先看当秒判断，再查看实况和事后关联，按同秒同兵进入出刀窗口。" : "";
}

async function showSample() {
  const ticket = ++sampleTicket;
  sampleControl.disabled = true;
  sampleInfo.textContent = "正在核对四张图…";
  try {
    const data = await getJson("/example");
    if (ticket !== sampleTicket) return;
    const next = catalog.cases.findIndex(row => row.id === data.case);
    if (next === -1 || Object.keys(data).length !== 1) throw Error();
    await openCase(next, true);
  } catch {
    if (ticket !== sampleTicket) return;
    sampleInfo.textContent = "未能核对示例。当前选择不变，可重试。";
    sampleControl.disabled = false;
  }
}

function offerSample() {
  const group = node("div", undefined, "map-note");
  sampleControl = node("button", "打开四图示例（事后选例）");
  sampleControl.id = "chronology-example";
  sampleControl.type = "button";
  sampleControl.addEventListener("click", showSample);
  sampleInfo = node("p");
  sampleInfo.setAttribute("role", "status");
  group.append(sampleControl,
    node("p", "按目录顺序选首个能核对到同兵、同一决策时刻的案例。出刀窗口未必覆盖整段八秒。"),
    sampleInfo);
  byId("nav").after(group);
}

function clearResults() {
  byId("results").hidden = true;
  for (const key of ["review-time","review-focus","actions","goals","checks","observations"])
    byId(key).replaceChildren();
}

async function openCase(next, sample = false) {
  if (next < 0 || next >= catalog.cases.length) return;
  resetSample(sample);
  const own = ++generation;
  window.carryChronology?.clear();
  if (summaryNeedsReveal) {
    byId("summary").hidden = true;
    const button = byId("summary-button");
    button.disabled = true;
    button.setAttribute("aria-expanded", "false");
    button.textContent = "查看全体案例的自动核验（需先查看本例实况）";
  }
  index = next;
  current = null;
  wholeMap = false;
  const entry = catalog.cases[index];
  byId("match").value = entry.match;
  byId("moment").replaceChildren(...catalog.cases.filter(item => item.match === entry.match)
    .map(item => option(item.id, clock(item.t) + " · " + nameOf(item.hero))));
  byId("moment").value = entry.id;
  byId("page").textContent = (index + 1) + " / " + catalog.cases.length;
  byId("prev").disabled = index === 0;
  byId("next").disabled = index === catalog.cases.length - 1;
  byId("case").hidden = true;
  clearResults();
  byId("reveal").disabled = false;
  byId("reveal").textContent = "查看后八秒的自动评估";
  byId("reveal-status").textContent = "";
  notice("正在读取决策秒…");
  try {
    // Keep reload and the selector on the same case even if the read fails.
    const url = new URL(location.href);
    if (url.searchParams.get("case") !== entry.id) url.hash = "";
    url.searchParams.set("case", entry.id);
    history.replaceState(null, "", url);
    const data = await getJson("/before/" + encodeURIComponent(entry.id) + ".json");
    if (own !== generation) return;
    if (data.id !== entry.id || data.case.id !== entry.id || data.assessment.id !== entry.id ||
        data.case.actor !== entry.hero || data.case.team !== entry.side || data.case.t !== entry.t ||
        !data.case.frames.length || data.case.frames.at(-1).t !== entry.t ||
        data.case.frames.some(frame => frame.t > entry.t)) throw Error("片段身份、视角或时间不一致。");
    current = data;
    displayBefore();
    notice("");
  } catch (error) {
    if (own === generation) {
      current = null;
      byId("case").hidden = true;
      notice(error.message || "该片段无法打开。");
    }
  }
}

// Frozen receipts expose a merged false flag. Do not parse their Chinese explanations
// or infer a kill event from a status, a counter, or the last HP value.
function endpointEvidence(review, observed, clip) {
  if (["id","start","end"].some(key => Object.hasOwn(observed,key) && observed[key] !== review[key]) ||
      ["actor","partner","opponent"].some(role => observed[role+"_state"]?.hero != null &&
        observed[role+"_state"].hero !== clip[role])) throw Error("窗末观察与本例身份或时间不匹配。");
  const same = observed.id === review.id && observed.start === review.start && observed.end === review.end;
  const check = key => review.checks.find(item => item.key === key)?.observed;
  function life(role, key) {
    const state = observed[role+"_state"];
    if (!same || !state || state.hero !== clip[role] || typeof state.alive !== "boolean" ||
        state.alive !== check(key) || (state.alive && !(Number.isFinite(state.hp) && state.hp > 0))) {
      return {result:"unknown", reason_code:"endpoint_unconfirmed"};
    }
    return state.alive
      ? {result:"alive", reason_code:"visible_alive"}
      : {result:"not_alive", reason_code:"legacy_dying_or_dead"};
  }
  const actor = life("actor","self_alive"), partner = life("partner","partner_alive");
  const increases = observed.last_hit_increases || [];
  let previous = review.start, bound = 0;
  for (const item of increases) {
    if (!Number.isSafeInteger(item.increase) || item.increase <= 0 ||
        !Number.isSafeInteger(item.from_t) || !Number.isSafeInteger(item.to_t) ||
        item.from_t < previous || item.to_t <= item.from_t || item.to_t > review.end) {
      throw Error("补刀增加区间不一致。");
    }
    previous = item.to_t;
    bound += item.increase;
  }
  const value = observed.last_hits;
  const known = Number.isSafeInteger(value) && value >= 0;
  if (!Number.isSafeInteger(bound) || (value != null && !known) || (known && actor.result === "not_alive") ||
      (known && observed.last_hit_increases && bound !== value)) {
    throw Error("补刀计数与增加区间不一致。");
  }
  const counter = {
    result:known ? value : null, known_lower_bound:bound || null,
    evidence_status:known ? "complete" : bound ? "partial" : "unknown",
    reason_code:known ? "endpoint_counter" : actor.result === "not_alive"
      ? "actor_not_alive_at_endpoint" : "counter_unavailable"
  };
  return {actor, partner, counter, pressure:check("pressure"), separation:check("separation")};
}

function lifeText(who, state) {
  if (state.result === "alive") return "窗末" + who + "存活。";
  if (state.result === "not_alive") return "窗末" + who + "未存活，旧记录合并了濒死与死亡。";
  return "窗末" + who + "的生命状态无法确认。";
}

function reviewWording(review, observed) {
  const facts = endpointEvidence(review, observed, current.case);
  const {actor, partner, counter, separation} = facts;
  const missing = counter.reason_code === "actor_not_alive_at_endpoint"
    ? lifeText("本人", actor) + "原规则不采用该帧的补刀计数，总增量未知。"
    : "窗末没有可用的补刀计数，总增量未知。";
  const increment = counter.evidence_status === "complete"
    ? "窗口内计数增量 · " + counter.result + "。"
    : (counter.known_lower_bound ? "中间采样已确认至少增加 " + counter.known_lower_bound + " 个正补。" : "") + missing;
  const pressure = facts.pressure === false
    ? "本人对指定对手（" + nameOf(current.case.opponent) + "）未检出可归属的正伤害" : "";
  const start = numberOrUnknown(observed.gap_start), end = numberOrUnknown(observed.gap_end);
  const gapNote = start !== "未知" && start === end && typeof separation === "boolean"
    ? "取整前，窗末距离" + (separation ? "大于" : "不超过") + "决策秒距离。" : "";
  const gap = "决策秒距离 " + start + "，窗末距离 " + end + "。" + gapNote +
    (typeof separation === "boolean" ? "" : "距离变化无法核对。");
  const hit = pressure ? pressure + "。" : review.checks.find(item => item.key === "pressure")?.text;
  function description(key, fallback) {
    switch (key) {
      case "self_alive": return lifeText("本人", actor);
      case "partner_alive": return lifeText("同路队友", partner);
      case "cover_goal": return lifeText("同路队友", partner) + gap;
      case "separation": return gap;
      case "farm": return increment + "计数未指明具体小兵。";
      case "pressure": return hit || fallback;
      case "dual_goal": return increment + (hit || "指定对手的受伤情况未知。");
      case "damage_then_farm":
        if (pressure) return pressure + "，无法核实先伤害该对手再补刀。";
    }
    return fallback;
  }
  const row = item => ({...item, text:description(item.key,item.text)});
  const forecast = item => item.key === "pressure" && pressure
    ? {...item, text:"只核对己方可见、双方身份与阵营均能确认的伤害记录。"} : row(item);
  function actionText(focus) {
    const key = current.assessment.focus.action_key ?? (
      focus.key === "dual_goal" ? "damage_then_farm" : focus.key);
    if (focus.key === "self_alive") return "缺少移动指令与意图证据，无法认定主动撤退。";
    const action = review.actions.find(item => item.key === key);
    if (!action) return focus.action_text;
    const note = focus.key === "cover_goal" ? "无法把队友的状态归因于这一步。" :
      focus.key === "dual_goal" ? "只核对先后顺序，无法确认意图。" : "";
    return description(key,action.text) + note;
  }
  function result(item) {
    if (item.key === "pressure" && pressure) return pressure;
    if (item.key === "self_alive" || item.key === "partner_alive") {
      return item.observed === true ? "存活" : item.observed === false ? "未存活（濒死或死亡）" : "未知";
    }
    return item.observed === true ? "发生" : item.observed === false ? "未发生" : "未知";
  }
  return {increment, pressure, gapNote, row, forecast, actionText, result};
}

function sourceEvents(observed, wording) {
  const box = byId("observations");
  box.replaceChildren();
  const groups = [["本人", current.context.actor_state, observed.actor_state],
    ["同路队友", current.context.partner_state, observed.partner_state],
    ["焦点敌人", current.context.opponent_state, observed.opponent_state]];
  listFacts(box, "窗口首尾生命", groups.map(([label, before, after]) =>
    label + " · " + numberOrUnknown(before?.hp) + " → " + numberOrUnknown(after?.hp)));
  const start = numberOrUnknown(observed.gap_start), end = numberOrUnknown(observed.gap_end);
  listFacts(box, "队友与焦点敌人的距离", [
    start + " → " + end + " 游戏单位" + (start !== "未知" && start === end && wording.gapNote ? "。" + wording.gapNote : "")
  ]);
  const increases = observed.last_hit_increases || [];
  listFacts(box, "本人补刀", [wording.increment,
    ...increases.map(e => clock(e.from_t) + " 至 " + clock(e.to_t) + " · 增加 " + e.increase)]);
  const target = observed.target_state;
  const targetStatus = {dead: "未存活（旧记录合并了濒死与死亡）", visible_alive: "可见且存活"}[target?.status];
  listFacts(box, "地图上的观察兵", [
    targetStatus ? clock(target.t) + " · " + targetStatus + "，生命 " + numberOrUnknown(target.hp) : "后续状态未知",
    "具体最后一击归属未知。本人补刀计数涵盖窗口内所有兵。"
  ]);
  const castEvents = (observed.casts || []).map(e => ({
    t: e.t, tick: e.tick, text: nameOf(e.actor) + "施放 " + (catalog.ability_names?.[e.ability] || e.ability)
  }));
  const damageEvents = (observed.damage || []).map(e => ({
    t: e.t, tick: e.tick, text: nameOf(e.attacker) + " → " + nameOf(e.target) + "，" + numberOrUnknown(e.value) + " 伤害"
  }));
  const events = [...castEvents, ...damageEvents].sort((a, b) => a.tick - b.tick);
  if (wording.pressure) box.append(node("p", wording.pressure + "。", "map-note"));
  listFacts(box, "可核实的施法与英雄伤害", events.length
    ? events.map(e => clock(e.t) + "　" + e.text)
    : ["窗口内没有可展示的可归属事件。"]);
}

async function reveal() {
  if (!current) return;
  if (sampleControl?.disabled) resetSample();
  const own = generation;
  const id = current.id;
  byId("reveal").disabled = true;
  byId("reveal-status").textContent = "正在读取后八秒记录…";
  try {
    const data = await getJson("/after/" + encodeURIComponent(id) + ".json");
    if (own !== generation) return;
    const review = data.review;
    if (data.id !== id || review.id !== id || review.start !== current.case.t ||
        review.end !== current.case.t + 8 || !review.fingerprint ||
        review.fingerprint !== current.assessment.fingerprint) throw Error("录像与已固定的事前判断不匹配。");
    byId("review-time").textContent = clock(review.start) + " 至 " + clock(review.end);
    const wording = reviewWording(review, data.observations);
    const focus = review.focus;
    const verdict = statusOf(focus)[0];
    byId("review-focus").replaceChildren(node("strong", focus.label + " · " + verdict),
      node("p", wording.row(focus).text));
    const sameAction = ["farm","pressure"].includes(focus.key) &&
      review.actions.some(item => item.key === focus.key && item.status === focus.action_status);
    if (!sameAction) byId("review-focus").append(node("p", "行动证据 · " +
      (badges[focus.action_status] || badges.unknown)[0] + "。 " + localizeAbilities(wording.actionText(focus))));
    byId("review-focus").append(node("p", "窗末状态只描述第八秒的采样。区间内是否发生过死亡事件，旧记录无法单独确认。", "map-note"));
    rows("actions", review.actions.map(wording.row), statusOf);
    rows("goals", review.goals.map(wording.row), statusOf);
    rows("checks", review.checks.map(wording.forecast), item => badges[item.verdict] || badges.unknown, item =>
      "事前判断 · " + yesNo(item.expected) + "　实况 · " + wording.result(item));
    sourceEvents(data.observations, wording);
    byId("results").hidden = false;
    byId("reveal-status").textContent = "已核对该例事前判断";
    byId("reveal").textContent = "已展示后八秒";
    if (summaryNeedsReveal) {
      byId("summary-button").disabled = false;
      byId("summary-button").textContent = "查看全体案例的自动核验";
      window.carryChronology?.show("single", id, true);
    }
    byId("results").scrollIntoView({block: "start"});
  } catch (error) {
    if (own === generation) {
      byId("reveal").disabled = false;
      byId("reveal-status").textContent = error.message;
    }
  }
}

function share(value) {
  return Number.isFinite(value) ? (value * 100).toFixed(1) + "%" : "分母为零";
}

function table(parent, headings, entries) {
  const scroll = node("div", undefined, "table-scroll");
  const table = node("table");
  const head = node("tr");
  for (const title of headings) head.append(node("th", title));
  table.append(head);
  for (const cells of entries) {
    const row = node("tr");
    for (const cell of cells) row.append(node("td", cell));
    table.append(row);
  }
  scroll.append(table);
  parent.append(scroll);
}

function renderSummary(summary) {
  const panel = byId("summary");
  panel.replaceChildren(node("h3", "自动判断核验 · " + summary.cases + " 例 / " + summary.matches + " 场"));
  panel.append(node("p", "每项只比较同时有事前预期和事后观察的案例。固定猜法在同一批可核验案例上计分。", "map-note"));
  panel.append(node("p", "旧记录把濒死与死亡合记为窗末未存活。这里核对存活状态，不能据此统计死亡事件次数。", "map-note"));
  table(panel, ["核验问题", "吻合 / 可核验", "与预期相反", "缺证", "固定猜法及吻合数", "可核验比赛"],
    summary.metrics.map(metric => [metric.label, metric.supported + " / " + metric.scored,
      metric.contradicted, metric.unknown,
      yesNo(metric.baseline_expected) + " · " + metric.baseline_correct + " / " + metric.scored,
      metric.scored_matches + " / " + metric.matches]));
  const more = node("details");
  more.append(node("summary", "查看缺证分母与按比赛平均的吻合率"));
  more.append(node("p", "同一案例可同时缺少预期和观察。先在每场比赛内算吻合率，再对可核验比赛取平均，每场权重相同。", "map-note"));
  table(more, ["核验问题", "总例数", "缺预期", "缺观察", "两者都缺", "规则 / 固定猜法（按场）"],
    summary.metrics.map(metric => [metric.label, metric.cases, metric.no_prediction, metric.no_observation,
      metric.both_missing, share(metric.match_accuracy) + " / " + share(metric.match_baseline_accuracy)]));
  panel.append(more);
  const results = node("details");
  results.append(node("summary", "查看各行动记录与目标达成例数"));
  table(results, ["目标", "达成", "未达成", "未知"], summary.goals.map(g => [g.label, g.met, g.missed, g.unknown]));
  table(results, ["行动", "已记录", "未观察到", "未知"], summary.actions.map(a => [a.label, a.observed, a.not_observed, a.unknown]));
  panel.append(results);
}

async function toggleSummary() {
  const button = byId("summary-button");
  const panel = byId("summary");
  if (summaryNeedsReveal && (button.disabled || byId("results").hidden)) return;
  const ticket = generation;
  if (panel.hidden && !summaryLoaded) {
    button.disabled = true;
    try {
      const summary = await getJson("/summary.json");
      if (summaryNeedsReveal && ticket !== generation) return;
      renderSummary(summary);
      summaryLoaded = true;
    } catch (error) {
      if (summaryNeedsReveal && ticket !== generation) return;
      panel.replaceChildren(node("p", error.message));
    } finally {
      if (!summaryNeedsReveal || ticket === generation) button.disabled = false;
    }
  }
  panel.hidden = !panel.hidden;
  button.setAttribute("aria-expanded", String(!panel.hidden));
  button.textContent = panel.hidden ? "查看全体案例的自动核验" : "收起全体案例的自动核验";
}

function followCase() {
  // Only the case query selects a decision. Scrolling to #map must not cancel a reveal.
  const query = new URL(location.href).searchParams;
  const id = query.get("case");
  const next = id === null ? 0 : catalog.cases.findIndex(item => item.id === id);
  if (next < 0 || query.getAll("case").length > 1) {
    ++generation;
    resetSample();
    current = null;
    index = -1;
    window.carryChronology?.clear();
    byId("moment").value = "";
    byId("case").hidden = byId("summary").hidden = true;
    clearResults();
    byId("summary-button").disabled = summaryNeedsReveal;
    notice("链接中的案例重复或不在本地目录，可从上方重新选择。");
    return;
  }
  if (next !== index) return openCase(next);
}

async function start() {
  try {
    background = new Image();
    background.src = window.carryMaps?.asset("/terrain.png") ?? "/terrain.png";
    [catalog, terrain] = await Promise.all([getJson("/catalog.json"), getJson("/terrain.json"), background.decode()]);
    if (!catalog.cases.length || !terrain.north_up || !terrain.bounds) throw Error("缺少可用的案例或地图。");
    const matches = [...new Set(catalog.cases.map(item => item.match))];
    byId("match").replaceChildren(...matches.map(value => option(value, "比赛 " + value)));
    byId("terrain-note").textContent = terrain.caption;
    byId("nav").hidden = false;
    if (window.carryChronology) offerSample();
    else if (summaryNeedsReveal) {
      byId("nav").after(node("p", "跨图关联未加载。可继续核验本例，或刷新页面重试。", "map-note"));
    }
    byId("summary-button").disabled = summaryNeedsReveal;
    index = -1;
    window.addEventListener("popstate", followCase);
    window.addEventListener("hashchange", followCase);
    await followCase();
  } catch (error) {
    notice(error.message || "本地入口无法打开。");
  }
}

byId("match").addEventListener("change", () =>
  openCase(catalog.cases.findIndex(item => String(item.match) === byId("match").value)));
byId("moment").addEventListener("change", () =>
  openCase(catalog.cases.findIndex(item => item.id === byId("moment").value)));
byId("prev").addEventListener("click", () => openCase(index - 1));
byId("next").addEventListener("click", () => openCase(index + 1));
byId("world").addEventListener("click", () => { wholeMap = true; drawMap(); });
byId("local").addEventListener("click", () => { wholeMap = false; drawMap(); });
byId("reveal").addEventListener("click", reveal);
byId("summary-button").addEventListener("click", toggleSummary);
window.addEventListener("resize", drawMap);
start();
