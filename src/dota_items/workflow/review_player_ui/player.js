"use strict";

const byId = id => document.getElementById(id);
const actionLabels = {stay_lane: "继续收线", move_to_jungle: "离线转野"};
const conditionStates = {met: "已核对", unmet: "前提不满足", unknown: "未知"};
const initialFields = ["choice", "basis", "change"];
const followupFields = ["risk-explanation", "alternative-explanation"];
let session, clip, busy = false;

function node(tag, content, className) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (className) item.className = className;
  return item;
}

function clock(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function showFacts() {
  const current = byId("facts");
  const history = byId("history");
  current.replaceChildren();
  history.replaceChildren();
  const seen = new Set();
  const records = [...clip.reasons, ...clip.conditions.flatMap(row => row.evidence || [])];
  for (const row of records) {
    const time = row.observed_at;
    if (!Number.isFinite(time) || time > clip.decision_key.t) continue;
    const identity = time + "\n" + row.text;
    if (seen.has(identity)) continue;
    seen.add(identity);
    const fact = node("li");
    if (time < clip.decision_key.t) fact.append(node("span", clock(time), "fact-time"));
    fact.append(document.createTextNode(row.text));
    (time === clip.decision_key.t ? current : history).append(fact);
  }
  if (!current.childElementCount) current.append(node("li", "当前秒没有可展示的记录。"));
  byId("history-panel").hidden = !history.childElementCount;
  byId("conditions").replaceChildren();
  for (const [action, label] of Object.entries(actionLabels)) {
    const group = node("section");
    group.append(node("h4", label));
    for (const row of clip.conditions.filter(entry => entry.action === action)) {
      const line = node("div", undefined, "condition-row condition-top");
      const state = node("span", conditionStates[row.status], "condition-state");
      state.dataset.state = row.status;
      line.append(node("strong", row.label), state);
      group.append(line);
    }
    byId("conditions").append(group);
  }
}

function prediction(label, value) {
  const line = node("div", undefined, "prediction");
  line.append(node("span", label), node("strong", value));
  return line;
}

function showEstimates() {
  const panel = byId("predictions");
  panel.replaceChildren();
  for (const [kind, title] of [["income", "按路线估计的收入"], ["risk", "局面的观察性风险"]]) {
    const group = node("section", undefined, "prediction-group");
    group.append(node("h4", title));
    const rows = clip.model_readings.filter(reading => reading.kind === kind);
    if (rows.length) group.append(node("p", rows[0].meaning, "fine-print"));
    for (const row of rows) {
      let value = "未提供估计";
      if (row.value !== null) {
        value = row.unit === "probability" ? (row.value * 100).toFixed(1) + "%" : row.value.toFixed(1) + " 金";
      }
      group.append(prediction(row.label, value));
      if (row.value === null && row.missing_reason) group.append(node("p", row.missing_reason, "fine-print"));
    }
    if (kind === "income" && !rows.some(row => row.task === "income_neutral_30")) {
      group.append(prediction("野怪30秒收入", "未提供估计"));
    }
    if (kind === "risk" && !rows.some(row => row.task === "risk_death_30")) {
      group.append(prediction("局面公共死亡风险（30秒）", "未提供估计"));
    }
    panel.append(group);
  }
  panel.append(
    node("p", "本局面两条路线的可比样本量：报告未提供。", "fine-print"),
    node("p", "野怪30秒收入和30秒死亡风险的模型均未达到开发门槛。", "fine-print"),
  );
}

function createFollowup() {
  const form = node("form");
  form.id = "clarification-form";
  for (const [index, prompt] of [
    "这页关于死亡风险的信息能支持什么判断？你的理由是什么？",
    "对于另一种选择之后会怎样，你能从这段录像判断到什么？为什么？",
  ].entries()) {
    const input = node("textarea");
    input.id = followupFields[index];
    input.rows = 2;
    input.maxLength = 12000;
    input.required = true;
    const label = node("label", prompt);
    label.htmlFor = input.id;
    form.append(label, input);
  }
  const button = node("button", "保存补充说明", "primary");
  button.id = "clarify";
  button.type = "submit";
  form.append(button);
  byId("followup-panel").replaceChildren(
    node("h2", "补充说明"),
    node("p", "如果暂时说不出，可以照实写下。", "fine-print"),
    form,
  );
  submitAnswers(form, "clarify", followupFields);
}

function showAnswers(fields, saved) {
  for (const [index, id] of fields.entries()) {
    const input = byId(id);
    if (saved) input.value = saved[index];
    input.readOnly = Boolean(saved);
  }
}

function renderState() {
  const {number, total, stage, answers, clarification} = session;
  byId("case").hidden = stage === "complete";
  byId("complete").hidden = stage !== "complete";
  byId("status").hidden = true;
  if (stage === "complete") return;
  byId("progress").textContent = "第 " + number + " 例 / 共 " + total + " 例";
  byId("moment").textContent = (clip.hero_label || clip.decision_key.hero) + " · " + clock(clip.decision_key.t);
  showAnswers(initialFields, answers);
  byId("saved").hidden = !answers;
  byId("lock").hidden = stage !== "decision";
  byId("followup-panel").hidden = stage === "decision";
  if (stage !== "decision") {
    if (!byId("clarification-form")) createFollowup();
    showAnswers(followupFields, clarification);
    byId("clarify").hidden = stage !== "locked";
  }
  byId("reveals").hidden = stage === "decision" || stage === "locked";
  byId("reveal-action").hidden = stage !== "clarified";
  byId("reveal-outcome").hidden = true;
  byId("next").hidden = true;
  byId("next").textContent = number === total ? "结束试读" : "下一例";
}

async function request(path, payload) {
  const options = {cache: "no-store"};
  if (payload !== undefined) {
    options.method = "POST";
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(payload);
  }
  const response = await fetch("/" + path, options);
  if (!response.ok) throw new Error("本地试读状态未能确认，请重新读取本例。");
  return response.json();
}

async function showReveal(kind) {
  const data = await request("after-" + kind + "/" + encodeURIComponent(clip.clip_id) + ".json");
  if (data.clip_id !== clip.clip_id) throw new Error("揭示记录与当前片段不一致。");
  const target = byId("actual-" + kind);
  target.replaceChildren(node("p", "观察窗：决策后 " + data.window_seconds.join("–") + " 秒", "fine-print"));
  if (kind === "action") {
    const reasons = {
      ambiguous_geometry: "这段位移无法区分两条路线。",
      jump_before_commitment: "明确走法之前发生了位置跳变。",
      interrupted_before_commitment: "明确走法之前记录中断。",
    };
    const text = data.action === null ? "走法未知。" + (reasons[data.missing_reason] || "") : actionLabels[data.action];
    target.append(node("p", "实际走法：" + text));
  } else {
    for (const row of data.observations) {
      const seconds = row.task.split("_").at(-1);
      const risk = row.task.startsWith("risk_");
      const label = risk ? seconds + "秒内死亡" : (row.task.includes("neutral") ? "野怪" : "线上及敌方召唤物") + seconds + "秒实收";
      let value = "未知";
      if (row.value !== null) value = risk ? (row.value === 1 ? "发生" : "未发生") : row.value.toFixed(1) + " 金";
      target.append(node("p", label + "：" + value));
    }
    if (!data.observations.length) target.append(node("p", "没有可核对的实际结果记录。"));
  }
  target.hidden = false;
}

async function showStage() {
  renderState();
  if (session.stage === "action" || session.stage === "outcome") {
    await showReveal("action");
    byId("reveal-outcome").hidden = session.stage !== "action";
  }
  if (session.stage === "outcome") {
    await showReveal("outcome");
    byId("next").hidden = false;
  }
}

function reportError(error) {
  byId("failure").hidden = false;
  byId("error").textContent = error.message;
  byId("failure").scrollIntoView({block: "center"});
}

async function advance(path, answers) {
  if (busy) return;
  busy = true;
  byId("failure").hidden = true;
  const button = document.activeElement;
  if (button instanceof HTMLButtonElement) button.disabled = true;
  try {
    const payload = {number: session.number};
    if (answers) payload.answers = answers;
    session = await request(path, payload);
    if (path === "next") {
      location.reload();
      return;
    }
    await showStage();
    const next = {lock: "risk-explanation", clarify: "reveal-action", action: "reveal-outcome", outcome: "next"};
    byId(next[path]).focus();
  } catch (error) {
    reportError(error);
  } finally {
    busy = false;
    if (button instanceof HTMLButtonElement) button.disabled = false;
  }
}

function submitAnswers(form, path, fields) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    const answers = fields.map(id => byId(id).value);
    const empty = answers.findIndex(text => !text.trim());
    if (empty !== -1) {
      const input = byId(fields[empty]);
      input.setCustomValidity("请写下此时的想法。");
      input.reportValidity();
      input.addEventListener("input", () => input.setCustomValidity(""), {once: true});
      return;
    }
    advance(path, answers);
  });
}

async function start() {
  session = await request("session");
  if (session.stage !== "complete") {
    const report = await request("review.json");
    if (report.number !== session.number || report.clips.length !== 1) throw new Error("当前片段已更新，请重新读取本例。");
    clip = report.clips[0];
    if (clip.decision_map) await window.renderDecisionMap(clip);
    showFacts();
    showEstimates();
  }
  await showStage();
}

submitAnswers(byId("decision-form"), "lock", initialFields);
byId("reveal-action").addEventListener("click", () => advance("action"));
byId("reveal-outcome").addEventListener("click", () => advance("outcome"));
byId("next").addEventListener("click", () => advance("next"));
byId("retry").addEventListener("click", () => location.reload());
start().catch(reportError);
