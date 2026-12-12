"use strict";

const byId = id => document.getElementById(id);
const actions = {stay_lane: "留在线上", move_to_jungle: "离线转野"};
const actionGaps = {
  ambiguous_geometry: "这六秒里的移动轨迹不足以区分留线和转野。",
  jump_before_commitment: "在走法能够辨认之前，英雄位置发生了跳变。",
  interrupted_before_commitment: "在走法能够辨认之前，连续的位置记录中断了。",
};
const observationGaps = {
  truncated: "录像未覆盖完整观察窗",
  event_state_conflict: "死亡事件与英雄状态记录不一致",
};
const states = {met: "已核对", unmet: "当时不满足", unknown: "待核实"};
const gold = new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 1});
let clip;
let stage = "decision";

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
  if (!response.ok) throw new Error("这份本地记录暂时无法读取。");
  return response.json();
}

function openClip(id) {
  if (id) location.assign("/?clip=" + encodeURIComponent(id));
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
  if (!current) throw new Error("片段链接与本册的比赛清单不符，可点页首标题打开第一段。");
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
      ? "当秒己方在全图能定位的敌方英雄有" + enemies.map(p => p.hero_label || p.hero).join("、") + "。"
      : "当秒己方在全图能定位的存活敌方英雄有 0 位。");
  }
  byId("situation").textContent = parts.join("");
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
    "这些读数来自开发比赛中的条件估计。即使两路都显示金币数，同一局面改走另一条路能多拿多少仍未知。野怪收入和按局面估计的死亡风险均未达到开发门槛。两条走法各自的安全性也未知。",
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
    ["income_creep", "线上及敌方召唤物实收"], ["income_neutral", "野怪实收"], ["risk_death", "是否死亡"],
  ]) {
    const row = rows.find(item => item.task === type + "_" + horizon);
    if (!row || row.value === null) {
      const why = row && observationGaps[row.missing_reason];
      measure(group, label, "未知", why || "没有可核对的观察值");
    } else {
      const text = type === "risk_death" ? (row.value === 1 ? "死亡" : "未死亡")
        : gold.format(row.value) + " 金";
      measure(group, label, text);
    }
  }
  return group;
}

async function reveal(kind) {
  if (kind === "action" ? stage !== "decision" : stage !== "action") return;
  const button = byId(kind + "-button");
  if (button.disabled) return;
  byId("reveal-error").hidden = true;
  button.disabled = true;
  try {
    const record = await getJSON("/" + kind + "/" + encodeURIComponent(clip.clip_id) + ".json");
    if (record.clip_id !== clip.clip_id || record.decision_key.t !== clip.decision_key.t ||
        String(record.decision_key.match) !== String(clip.match) || record.decision_key.hero !== clip.decision_key.hero) {
      throw new Error("这份录像记录与所选片段不符。");
    }
    const actual = byId(kind);
    if (kind === "action") {
      const route = record.action === null ? "走法未知" : actions[record.action];
      if (!route) throw new Error("录像的走法记录无法识别。");
      const why = record.action === null
        ? (actionGaps[record.missing_reason] || "没有足够记录辨认这六秒内的走法。")
        : "根据决策后六秒的移动轨迹识别。";
      actual.replaceChildren(el("strong", "随后六秒 · " + route), el("p", why));
      byId("outcome-button").hidden = false;
    } else {
      const extra = el("details");
      extra.append(el("summary", "查看决策后 20 秒"), measures(record.observations, 20));
      actual.replaceChildren(el("h3", "随后 30 秒"), measures(record.observations, 30), extra,
        el("p", "金币来自英雄分类收入的累计增量。六秒内的走法和随后二十／三十秒的收入，观察时长不同。", "note"),
        el("p", "实收与生死来自这一次录像。另一种走法会发生什么，仍然未知。", "note"));
    }
    stage = kind;
    button.hidden = true;
  } catch (error) {
    byId("reveal-error").textContent = error.message + " 可再点一次读取。";
    byId("reveal-error").hidden = false;
  } finally {
    button.disabled = false;
  }
}

async function start() {
  const catalog = await getJSON("/catalog.json");
  const id = new URLSearchParams(location.search).get("clip") || catalog.start;
  const {match, c} = configureNavigation(catalog, id);
  clip = await getJSON("/case/" + encodeURIComponent(id) + ".json");
  if (clip.clip_id !== id || String(clip.match) !== String(match.match) ||
      clip.decision_key.t !== c.t || clip.hero_label !== c.hero_label) {
    throw new Error("比赛清单与片段身份不符。");
  }
  showEvidence(clip);
  if (clip.decision_map) {
    const overlay = window.casebookLaneContext(clip);
    await window.renderDecisionMap(clip, overlay);
  } else if (clip.map_missing_reason) {
    byId("situation").append(document.createTextNode(" 地图位置缺失：" + clip.map_missing_reason));
  } else {
    throw new Error("本段的决策秒地图无法核对。");
  }
  byId("status").hidden = true;
  byId("case").hidden = false;
}

byId("action-button").addEventListener("click", () => reveal("action"));
byId("outcome-button").addEventListener("click", () => reveal("outcome"));
byId("retry").addEventListener("click", () => location.reload());
start().catch(error => {
  byId("status").textContent = error.message;
  byId("retry").hidden = false;
});
