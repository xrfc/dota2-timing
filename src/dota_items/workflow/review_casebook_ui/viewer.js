"use strict";

// Standalone review UI. The archived v2 publisher continues to use casebook.js.

const byId = id => document.getElementById(id);
const actions = {stay_lane: "留在线上", move_to_jungle: "离线转野"};
const movementEvidence = {
  stay_lane: ["留在原兵线前沿附近", "七个位置中至少四次靠近决策时的兵线前沿，第六秒仍靠近。没有据此确认补刀或清线。"],
  move_to_jungle: ["远离原前沿并靠近营地方向", "按当时的兵线前沿和营地坐标，最早第 3 秒可满足条件。判定后的轨迹可能不全。尚未确认进入营地、攻击或清掉野怪。"],
};
const actionGaps = {
  ambiguous_geometry: "从决策时刻到第六秒的七个位置均有记录，但走法未满足留线或转野的判定条件。",
  jump_before_commitment: "判定走法前，英雄相邻两秒的位置相距超过 700 游戏单位，跳变原因未知。",
  interrupted_before_commitment: "判定走法前，至少一秒缺少可用的存活英雄位置。可能处于濒死或死亡状态，也可能缺少单位或坐标记录。",
};
const observationGaps = {
  truncated: "录像未覆盖完整观察窗",
  event_state_conflict: "死亡事件与英雄状态记录不一致",
};
const states = {met: "已核对", unmet: "当时不满足", unknown: "待核实"};
const gold = new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 1});
let clip;
let stage = "decision";
let navigation = 0;
let actionIdentity;
let decisionReady = false;

// Transport and parser errors can include excerpts from the response body.
class ViewerError extends Error {}

function resetReveals(departing) {
  ++navigation;
  actionIdentity = undefined;
  stage = departing ? "departing" : "decision";
  byId("action").replaceChildren();
  byId("outcome").replaceChildren();
  byId("action-button").disabled = false;
  byId("action-button").hidden = departing;
  byId("outcome-button").disabled = false;
  byId("outcome-button").hidden = true;
  byId("reveal-error").hidden = true;
  byId("reveal-error").textContent = "";
}

window.addEventListener("pagehide", () => resetReveals(true));
window.addEventListener("pageshow", event => {
  if (!event.persisted) return;
  if (!decisionReady) return location.reload();
  resetReveals(false);
  byId("case").hidden = false;
  byId("status").hidden = byId("retry").hidden = true;
});

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function time(second) {
  return Math.floor(second / 60) + ":" + String(second % 60).padStart(2, "0");
}

async function getJSON(path) {
  const response = await fetch(path, {cache: "no-store"});
  if (!response.ok) throw new ViewerError("这份本地记录暂时无法读取。");
  return response.json();
}

function openClip(id) {
  if (!id) return;
  resetReveals(true);
  byId("case").hidden = true;
  byId("status").hidden = byId("retry").hidden = false;
  byId("status").textContent = "正在切换片段。如已取消，可重新选择，或重新读取原片段。";
  try {
    location.assign("/?clip=" + encodeURIComponent(id));
  } catch {
    byId("status").textContent = "未能切换片段，可重新选择，或重新读取原片段。";
    if (decisionReady) {
      resetReveals(false);
      byId("case").hidden = false;
    }
  }
}

function option(value, text) {
  const row = el("option", text);
  row.value = value;
  return row;
}

function configureNavigation(catalog, wanted) {
  const matchSelect = byId("match-picker");
  const clipSelect = byId("clip-picker");
  const ordered = [];
  let current;
  for (const match of catalog.matches) {
    if (!match.clips.length) continue;
    const labels = [...new Set(match.clips.map(c => c.hero_label))].join("、");
    matchSelect.append(option(match.match, labels + " · " + match.match));
    for (const c of match.clips) {
      ordered.push(c.clip_id);
      if (c.clip_id === wanted) current = {match, c};
    }
  }
  if (!current) throw new ViewerError("片段链接与本册的比赛清单不符，可点页首标题回到清单第一段。");
  const {match, c} = current;
  matchSelect.value = String(match.match);
  for (const entry of match.clips) {
    clipSelect.append(option(entry.clip_id, time(entry.t) + " · " + entry.hero_label));
  }
  clipSelect.value = c.clip_id;
  matchSelect.addEventListener("change", () => {
    const chosen = catalog.matches.find(item => String(item.match) === matchSelect.value);
    matchSelect.value = String(match.match);
    openClip(chosen.clips[0].clip_id);
  });
  clipSelect.addEventListener("change", () => {
    const next = clipSelect.value;
    clipSelect.value = c.clip_id;
    openClip(next);
  });
  const index = ordered.indexOf(c.clip_id);
  for (const [button, offset] of [["previous", -1], ["next", 1]]) {
    const target = ordered[index + offset];
    byId(button).disabled = !target;
    byId(button).addEventListener("click", () => openClip(target));
  }
  byId("picker").hidden = false;
  return current;
}

function describeSituation(c) {
  const facts = c.reasons.filter(row => row.observed_at === c.decision_key.t);
  const health = facts.find(row => row.code === "current_health_and_damage");
  const wave = facts.find(row => row.code === "visible_lane_resources");
  const parts = [];
  if (health) parts.push(health.text.split("；")[0].replace(/[。.]$/, "") + "。");
  if (wave) {
    parts.push(wave.text.replace("眼前", "一号位附近"));
    byId("lane-radius").hidden = false;
  }
  if (c.decision_map) {
    const enemies = c.decision_map.points.filter(p => p.kind === "enemy");
    parts.push(enemies.length
      ? "当秒己方在全图能定位的存活敌方英雄有" + enemies.map(p => p.hero_label || p.hero).join("、") + "。"
      : "当秒己方在全图能定位的存活敌方英雄有 0 位。");
  }
  byId("situation").textContent = parts.join("");
}

// Keep the archived map and its shared terrain caption intact for other readers.
function clarifyMap(c) {
  const map = byId("decision-map");
  if (!map) return;
  byId("contact-window").textContent +=
    " 最后露头取最近一次己方能定位的存活记录。可见标记本身不能证明敌人存活，也无法判断玩家是否注意到。";
  const visible = c.enemy_contacts.enemies.filter(e => e.visibility === "visible");
  const uncertain = visible.filter(e => e.life === "unknown").length;
  const unlocated = visible.filter(e => e.life === "alive" && e.last_seen?.age_seconds !== 0).length;
  const extra = [];
  if (uncertain) extra.push(uncertain + " 人可见，生死未知");
  if (unlocated) extra.push(unlocated + " 人可见且存活，位置未知");
  if (extra.length) {
    const pressure = byId("pressure-read");
    pressure.textContent = pressure.textContent.replace("。", "，另有 " + extra.join("，") + "。");
  }
  for (const title of map.querySelectorAll(".dm-side h3")) {
    if (title.textContent === "当秒可见的敌方英雄") title.textContent = "当秒可定位的存活敌方英雄";
  }
  const caption = map.querySelector(".dm-caption");
  if (caption) caption.textContent = caption.textContent.replace(
    "营地库存、树木及建筑当秒状态未核实。",
    "敌方一塔的存毁见上方“三路敌方一塔”，也可打开“敌方一塔”查看紫色方框。其他建筑、树木和营地库存的当秒状态未核实。");
}

function showEvidence(c) {
  byId("match-info").textContent = "比赛 " + c.match;
  byId("moment").textContent = c.hero_label + " · " + time(c.decision_key.t);
  document.title = byId("moment").textContent + "｜一号位录像复盘";
  describeSituation(c);
  byId("headline").textContent = c.headline;
  const plans = c.conditional_plans.plans;
  if (!plans.length) {
    byId("plans").before(el("p", "这段缺少可核对的兵线目标，两种走法仍有以下条件需要确认。", "note"));
  }
  for (const [action, label] of Object.entries(actions)) {
    const plan = plans.find(p => p.action === action);
    const card = el("section", undefined, "route");
    const premises = el("ul");
    const conditions = plan ? plan.prerequisites : c.conditions.filter(p => p.action === action);
    for (const p of conditions) {
      premises.append(el("li", p.label + " · " + states[p.status]));
    }
    card.append(el("h3", label));
    if (plan) card.append(el("p", plan.statement));
    card.append(premises);
    if (plan) card.append(el("p", plan.limitation, "note"));
    byId("plans").append(card);
  }
  const facts = [...c.reasons, ...c.conditions.flatMap(row => row.evidence)];
  const seen = new Set();
  for (const row of facts.sort((a, b) => a.observed_at - b.observed_at)) {
    if (!Number.isFinite(row.observed_at) || row.observed_at > c.decision_key.t) continue;
    const line = time(row.observed_at) + " · " + row.text;
    if (!seen.has(line)) byId("facts").append(el("li", line));
    seen.add(line);
  }
  const estimates = byId("estimates");
  const grid = el("div", undefined, "comparison");
  for (const r of c.model_readings) {
    const item = el("div", undefined, "measure");
    const value = r.value === null ? "未提供估计"
      : r.unit === "probability" ? gold.format(r.value * 100) + "%" : gold.format(r.value) + " 金";
    item.append(el("span", r.label), el("strong", value));
    grid.append(item);
  }
  estimates.append(grid, el("p",
    "模型用这批开发比赛训练，未逐场留出。即使两路都显示金币数，同一局面改走另一条路能多拿多少仍未知。野怪收入和按局面估计的死亡风险均未达到开发门槛。两条走法各自的安全性也未知。",
    "note"), el("p",
    "地图只画己方能定位的存活队友。旧模型计算最近队友距离时没有要求可见，敌人最近十秒的可见标记也可能来自死亡状态。请用地图上的当时记录核对接应和敌情。",
    "note"));
}

function measure(parent, label, text, gap) {
  const item = el("div", undefined, "measure");
  item.append(el("span", label), el("strong", text));
  if (gap) item.append(el("small", gap, "note"));
  parent.append(item);
}

function measures(rows, horizon) {
  const group = el("div", undefined, "measures");
  for (const [type, label] of [
    ["income_creep", "线上及敌方召唤物实收"], ["income_neutral", "野怪实收"], ["risk_death", "期间是否死亡"],
  ]) {
    const row = rows.find(item => item.task === type + "_" + horizon);
    if (!row) throw new ViewerError("实况观察项目与时间窗不符。");
    if (row.value === null) {
      const resolved = horizon === 20 && row.missing_reason === "event_state_conflict" &&
        rows.some(r => r.task === "risk_death_30" && r.value === 1);
      measure(group, label, "未知", resolved
        ? "20 秒内的死亡事件缺少状态印证。延长到 30 秒后可确认发生过死亡。"
        : observationGaps[row.missing_reason]);
    } else {
      const text = type === "risk_death" ? (row.value === 1 ? "死亡" : "未死亡")
        : gold.format(row.value) + " 金";
      measure(group, label, text);
    }
  }
  return group;
}

function checkWindows(rows) {
  const horizons = [20, 30];
  const tasks = new Set(horizons.flatMap(h =>
    ["income_creep_", "income_neutral_", "risk_death_"].map(domain => domain + h)));
  if (!Array.isArray(rows) || rows.length !== tasks.size) {
    throw new ViewerError("实况观察记录重复或不完整。");
  }
  for (const row of rows) {
    if (!row || Object.keys(row).length !== 3 || !tasks.delete(row.task) ||
        !Object.hasOwn(row, "value") || !Object.hasOwn(row, "missing_reason")) {
      throw new ViewerError("实况观察记录重复或不完整。");
    }
    const risk = row.task.startsWith("risk_death_");
    if (row.value === null) {
      if (row.missing_reason !== "truncated" && !(risk && row.missing_reason === "event_state_conflict")) {
        throw new ViewerError("实况记录未能核对缺失原因。");
      }
    } else if (row.missing_reason !== null || !Number.isSafeInteger(row.value) || row.value < 0 ||
               (risk && row.value !== 0 && row.value !== 1)) {
      throw new ViewerError("实况数值与记录状态不符。");
    }
  }
  // Each duration uses a common cut for the three tasks in this publication.
  const cuts = horizons.map(seconds =>
    rows.filter(row => row.task.endsWith("_" + seconds) && row.missing_reason === "truncated").length);
  if (cuts.some(n => n !== 0 && n !== 3) || (cuts[0] && !cuts[1])) {
    throw new ViewerError("两段实况的观察时长无法核对。");
  }
  if (!cuts[1]) {
    for (const kind of ["income_creep_", "income_neutral_"]) {
      const [short, long] = horizons.map(h => rows.find(row => row.task === kind + h).value);
      if (long < short) throw new ViewerError("同一类别的 30 秒累计实收低于 20 秒，无法核对。");
    }
  }
  const death = seconds => rows.find(row => row.task === "risk_death_" + seconds).value;
  if (death(30) === 0 && death(20) !== 0) {
    throw new ViewerError("两个时段的死亡记录不一致。");
  }
  return cuts[1] === 3 && cuts[0] === 0;
}

async function reveal(kind) {
  if (kind === "action" ? stage !== "decision" : stage !== "action") return;
  const button = byId(kind + "-button");
  if (button.disabled) return;
  const ticket = navigation;
  byId("reveal-error").hidden = true;
  button.disabled = true;
  try {
    const record = await getJSON("/" + kind + "/" + encodeURIComponent(clip.clip_id) + ".json");
    if (ticket !== navigation) return;
    const seconds = kind === "action" ? 6 : 30;
    if (record?.schema !== "review-study-after-" + kind + "/1" ||
        ![record.input_sha256, record.protocol_sha256].every(value =>
          typeof value === "string" && /^[a-f0-9]{64}$/.test(value)) ||
        record.build !== 6999 || record.patch !== "7.42a" ||
        !Array.isArray(record.window_seconds) || record.window_seconds.length !== 2 ||
        record.window_seconds[0] !== 0 || record.window_seconds[1] !== seconds ||
        record.clip_id !== clip.clip_id || record.decision_key?.t !== clip.decision_key.t ||
        record.decision_key.match !== clip.match || record.decision_key.hero !== clip.decision_key.hero) {
      throw new ViewerError("这份录像记录与所选片段不符。");
    }
    const actual = byId(kind);
    if (kind === "action") {
      const unknown = record.action === null;
      if (unknown ? typeof record.missing_reason !== "string" || !Object.hasOwn(actionGaps, record.missing_reason)
          : typeof record.action !== "string" || !Object.hasOwn(actions, record.action) || record.missing_reason !== null) {
        throw new ViewerError("录像的走法记录无法识别。");
      }
      actionIdentity = {input:record.input_sha256, protocol:record.protocol_sha256, unknown};
      const [route, why] = unknown
        ? ["走法未知", actionGaps[record.missing_reason]]
        : movementEvidence[record.action];
      actual.replaceChildren(el("strong", "决策后六秒内 · " + route), el("p", why));
      if (unknown) actual.append(el("p", "走法和后续记录分开核对。走法未知时，实收与生死仍可能有记录。", "note"));
      byId("outcome-button").hidden = false;
    } else {
      if (record.unchosen_outcomes !== "unknown" || record.input_sha256 !== actionIdentity.input ||
          record.protocol_sha256 !== actionIdentity.protocol) {
        throw new ViewerError("走法与后续实况的记录无法配对。");
      }
      const onlyShort = checkWindows(record.observations);
      const extra = el("details");
      extra.open = onlyShort;
      extra.append(el("summary", "决策后 20 秒内"), measures(record.observations, 20));
      actual.replaceChildren(el("h3", "决策后 30 秒内"), measures(record.observations, 30), extra,
        el("p", "走法、实收与生死都从决策秒起算。即使后来复活，期间发生过死亡仍记为死亡。20 秒和 30 秒的实收均为英雄分类收入的累计增量，不能相加。", "note"),
        el("p", actionIdentity.unknown
          ? "走法未知。即使有实收记录，也无法把收入归到留线或转野。"
          : "实收与生死来自这一次录像。另一种走法会发生什么，仍然未知。", "note"));
    }
    stage = kind;
    button.hidden = true;
  } catch (error) {
    if (ticket !== navigation) return;
    const message = error instanceof ViewerError
      ? error.message : "这份实况记录暂时无法核对。";
    byId("reveal-error").textContent = message + " 可再点一次读取。";
    byId("reveal-error").hidden = false;
  } finally {
    if (ticket === navigation) button.disabled = false;
  }
}

async function start(ticket) {
  const catalog = await getJSON("/viewer-catalog.json");
  if (ticket !== navigation) return;
  const links = new URLSearchParams(location.search).getAll("clip");
  if (links.length > 1) throw new ViewerError("每次只能打开一个片段。");
  const id = links[0] ?? catalog.matches[0].clips[0].clip_id;
  const {match, c} = configureNavigation(catalog, id);
  const decision = await getJSON("/case/" + encodeURIComponent(id) + ".json");
  if (ticket !== navigation) return;
  clip = decision;
  if (clip.clip_id !== id || String(clip.match) !== String(match.match) ||
      clip.decision_key.t !== c.t || clip.hero_label !== c.hero_label) {
    throw new ViewerError("比赛清单与片段身份不符。");
  }
  showEvidence(clip);
  byId("situation").textContent += " 这是训练用开发比赛，按比赛、时间和英雄排序。";
  if (clip.decision_map) {
    const overlay = window.casebookLaneContext(clip);
    await window.renderDecisionMap(clip, overlay);
    if (ticket !== navigation) return;
    clarifyMap(clip);
  } else if (clip.map_missing_reason) {
    byId("situation").append(document.createTextNode(" 地图位置缺失：" + clip.map_missing_reason));
  } else {
    throw new ViewerError("本段的决策秒地图无法核对。");
  }
  decisionReady = true;
  byId("status").hidden = true;
  byId("case").hidden = false;
}

byId("action-button").addEventListener("click", () => reveal("action"));
byId("outcome-button").addEventListener("click", () => reveal("outcome"));
byId("retry").addEventListener("click", () => location.reload());
const initialNavigation = navigation;
start(initialNavigation).catch(error => {
  if (initialNavigation !== navigation) return;
  byId("status").textContent = error instanceof ViewerError ? error.message : "未能读取本地片段或地图。";
  byId("retry").hidden = false;
});
