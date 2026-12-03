"use strict";

// Display identity only, from 7.42a hero-registry.json (97fc67cd1918d9520eee18dc1159893ce63fac42c80510792c061a1ab3540878).
// No mechanics, capability admission, or research keys are derived from this map.
const heroNames = Object.freeze({
  "npc_dota_hero_antimage": "敌法师",
  "npc_dota_hero_axe": "斧王",
  "npc_dota_hero_bane": "祸乱之源",
  "npc_dota_hero_bloodseeker": "血魔",
  "npc_dota_hero_crystal_maiden": "水晶室女",
  "npc_dota_hero_drow_ranger": "卓尔游侠",
  "npc_dota_hero_earthshaker": "撼地者",
  "npc_dota_hero_juggernaut": "主宰",
  "npc_dota_hero_mirana": "米拉娜",
  "npc_dota_hero_nevermore": "影魔",
  "npc_dota_hero_morphling": "变体精灵",
  "npc_dota_hero_phantom_lancer": "幻影长矛手",
  "npc_dota_hero_puck": "帕克",
  "npc_dota_hero_pudge": "帕吉",
  "npc_dota_hero_razor": "雷泽",
  "npc_dota_hero_sand_king": "沙王",
  "npc_dota_hero_storm_spirit": "风暴之灵",
  "npc_dota_hero_sven": "斯温",
  "npc_dota_hero_tiny": "小小",
  "npc_dota_hero_vengefulspirit": "复仇之魂",
  "npc_dota_hero_windrunner": "风行者",
  "npc_dota_hero_zuus": "宙斯",
  "npc_dota_hero_kunkka": "昆卡",
  "npc_dota_hero_lina": "莉娜",
  "npc_dota_hero_lich": "巫妖",
  "npc_dota_hero_lion": "莱恩",
  "npc_dota_hero_shadow_shaman": "暗影萨满",
  "npc_dota_hero_slardar": "斯拉达",
  "npc_dota_hero_tidehunter": "潮汐猎人",
  "npc_dota_hero_witch_doctor": "巫医",
  "npc_dota_hero_riki": "力丸",
  "npc_dota_hero_enigma": "谜团",
  "npc_dota_hero_tinker": "修补匠",
  "npc_dota_hero_sniper": "狙击手",
  "npc_dota_hero_necrolyte": "瘟疫法师",
  "npc_dota_hero_warlock": "术士",
  "npc_dota_hero_beastmaster": "兽王",
  "npc_dota_hero_queenofpain": "痛苦女王",
  "npc_dota_hero_venomancer": "剧毒术士",
  "npc_dota_hero_faceless_void": "虚空假面",
  "npc_dota_hero_skeleton_king": "冥魂大帝",
  "npc_dota_hero_death_prophet": "死亡先知",
  "npc_dota_hero_phantom_assassin": "幻影刺客",
  "npc_dota_hero_pugna": "帕格纳",
  "npc_dota_hero_templar_assassin": "圣堂刺客",
  "npc_dota_hero_viper": "冥界亚龙",
  "npc_dota_hero_luna": "露娜",
  "npc_dota_hero_dragon_knight": "龙骑士",
  "npc_dota_hero_dazzle": "戴泽",
  "npc_dota_hero_rattletrap": "发条技师",
  "npc_dota_hero_leshrac": "拉席克",
  "npc_dota_hero_furion": "自然先知",
  "npc_dota_hero_life_stealer": "噬魂鬼",
  "npc_dota_hero_dark_seer": "黑暗贤者",
  "npc_dota_hero_clinkz": "克林克兹",
  "npc_dota_hero_omniknight": "全能骑士",
  "npc_dota_hero_enchantress": "魅惑魔女",
  "npc_dota_hero_huskar": "哈斯卡",
  "npc_dota_hero_night_stalker": "暗夜魔王",
  "npc_dota_hero_broodmother": "育母蜘蛛",
  "npc_dota_hero_bounty_hunter": "赏金猎人",
  "npc_dota_hero_weaver": "编织者",
  "npc_dota_hero_jakiro": "杰奇洛",
  "npc_dota_hero_batrider": "蝙蝠骑士",
  "npc_dota_hero_chen": "陈",
  "npc_dota_hero_spectre": "幽鬼",
  "npc_dota_hero_doom_bringer": "末日使者",
  "npc_dota_hero_ancient_apparition": "远古冰魄",
  "npc_dota_hero_ursa": "熊战士",
  "npc_dota_hero_spirit_breaker": "裂魂人",
  "npc_dota_hero_gyrocopter": "矮人直升机",
  "npc_dota_hero_alchemist": "炼金术士",
  "npc_dota_hero_invoker": "祈求者",
  "npc_dota_hero_silencer": "沉默术士",
  "npc_dota_hero_obsidian_destroyer": "殁境神蚀者",
  "npc_dota_hero_lycan": "狼人",
  "npc_dota_hero_brewmaster": "酒仙",
  "npc_dota_hero_shadow_demon": "暗影恶魔",
  "npc_dota_hero_lone_druid": "独行德鲁伊",
  "npc_dota_hero_chaos_knight": "混沌骑士",
  "npc_dota_hero_meepo": "米波",
  "npc_dota_hero_treant": "树精卫士",
  "npc_dota_hero_ogre_magi": "食人魔魔法师",
  "npc_dota_hero_undying": "不朽尸王",
  "npc_dota_hero_rubick": "拉比克",
  "npc_dota_hero_disruptor": "干扰者",
  "npc_dota_hero_nyx_assassin": "司夜刺客",
  "npc_dota_hero_naga_siren": "娜迦海妖",
  "npc_dota_hero_keeper_of_the_light": "光之守卫",
  "npc_dota_hero_wisp": "艾欧",
  "npc_dota_hero_visage": "维萨吉",
  "npc_dota_hero_slark": "斯拉克",
  "npc_dota_hero_medusa": "美杜莎",
  "npc_dota_hero_troll_warlord": "巨魔战将",
  "npc_dota_hero_centaur": "半人马战行者",
  "npc_dota_hero_magnataur": "马格纳斯",
  "npc_dota_hero_shredder": "伐木机",
  "npc_dota_hero_bristleback": "钢背兽",
  "npc_dota_hero_tusk": "巨牙海民",
  "npc_dota_hero_skywrath_mage": "天怒法师",
  "npc_dota_hero_abaddon": "亚巴顿",
  "npc_dota_hero_elder_titan": "上古巨神",
  "npc_dota_hero_legion_commander": "军团指挥官",
  "npc_dota_hero_ember_spirit": "灰烬之灵",
  "npc_dota_hero_earth_spirit": "大地之灵",
  "npc_dota_hero_terrorblade": "恐怖利刃",
  "npc_dota_hero_phoenix": "凤凰",
  "npc_dota_hero_oracle": "神谕者",
  "npc_dota_hero_techies": "工程师",
  "npc_dota_hero_winter_wyvern": "寒冬飞龙",
  "npc_dota_hero_arc_warden": "天穹守望者",
  "npc_dota_hero_abyssal_underlord": "孽主",
  "npc_dota_hero_monkey_king": "齐天大圣",
  "npc_dota_hero_pangolier": "石鳞剑士",
  "npc_dota_hero_dark_willow": "邪影芳灵",
  "npc_dota_hero_grimstroke": "天涯墨客",
  "npc_dota_hero_mars": "玛尔斯",
  "npc_dota_hero_void_spirit": "虚无之灵",
  "npc_dota_hero_snapfire": "电炎绝手",
  "npc_dota_hero_hoodwink": "森海飞霞",
  "npc_dota_hero_dawnbreaker": "破晓辰星",
  "npc_dota_hero_marci": "玛西",
  "npc_dota_hero_primal_beast": "獸",
  "npc_dota_hero_muerta": "琼英碧灵",
  "npc_dota_hero_ringmaster": "百戏大王",
  "npc_dota_hero_kez": "凯",
  "npc_dota_hero_largo": "朗戈",
});
function heroName(canonical) { return Object.hasOwn(heroNames, canonical) ? heroNames[canonical] : canonical; }

const byId = id => document.getElementById(id);
const actionLabels = {stay_lane: "继续收线", move_to_jungle: "离线转野"};
const levelLabels = {conditional_tendency: "条件倾向", tradeoff: "存在取舍", insufficient_evidence: "路线排序未确定"};
const conditionStates = {met: "已核对", unmet: "前提不满足", unknown: "未知"};
const conditionNames = {
  stay_lane: ["lane_resource_present", "lane_accessible", "lane_clearance_feasible", "lane_exit_feasible"],
  move_to_jungle: ["camp_resource_present", "jungle_route_reachable", "camp_clearance_feasible", "jungle_exit_feasible"],
};
const conditionLabels = Object.freeze({
  "lane_resource_present": "眼前兵线资源存在",
  "lane_accessible": "兵线位置可达",
  "lane_clearance_feasible": "具备在窗口内收线的能力",
  "lane_exit_feasible": "收线后的撤离条件可核对",
  "camp_resource_present": "目标营地当前资源存在",
  "jungle_route_reachable": "到达目标营地的路径与耗时可核对",
  "camp_clearance_feasible": "具备清理目标营地的能力",
  "jungle_exit_feasible": "转野后的撤离条件可核对"
});
const conditionalPlanText = Object.freeze({
  "statements": {
    "stay_lane": "若这些具体兵线单位可交互，且可在计划停留窗口内处理并确认撤离办法，可将短留收线列为候选。",
    "move_to_jungle": "若确认一个具体营地的当前资源、到达通路、清理能力及离开办法，可将离线转野列为候选。"
  },
  "limitations": {
    "stay_lane": "可见目标仅证明当前选择场景；未满足或未知的执行前提仍须核对，不表示现在能处理完、能安全撤离或此方案更优。",
    "move_to_jungle": "当前兵线事实只说明为何比较这两条路线，不证明野怪存在；目标营地尚未确认，不表示转野现在可执行或更优。"
  },
  "blink": "本快照闪烁的新施放受冷却限制，暂不能计作就绪退路；冷却、刷新或升级等状态变化后重新核对，不据此否定整条路线或未来30秒。",
  "nextChecks": [
    "核对这些具体兵线单位能否交互、计划停留多久，以及处理后准备从哪里离开。",
    "若考虑转野，先确认具体目标营地及其当前资源，再核对到达、清理和离开办法。",
    "目标、敌方露头、路径或拟用手段变化后重新核对；当前两条方案保持并列。"
  ],
  "noAnchor": "缺少具体可见兵线目标与同源资源事实的完整锚点，暂不生成通用路线方案；先核对当前快照，未见或未知不证明资源不存在。",
  "limits": [
    "方案列出的执行前提仍须核实；未知仍为未知，不表示当前已经可执行。",
    "方案不排序，不证明某条路线更安全、收益更高或改变动作的因果优势。",
    "条件方案只依据当时事实；预测效果与局部可比性须分别核验，后续结果不作为事前理由。"
  ]
});
const taskNames = new Set(["behavior_route", ...[30, 20].flatMap(h => [`income_creep_${h}`, `income_neutral_${h}`, `risk_death_${h}`])]);
const digest = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
const text = value => typeof value === "string" && value.trim().length > 0;
const integer = value => Number.isSafeInteger(value) && value >= 0;
const strings = value => Array.isArray(value) && value.every(text);
let report, selected, generation = 0, actionRevealed = false;
const viewed = new Set();

function requireValue(condition, message = "复盘数据的结构或身份不匹配。") {
  if (!condition) throw new Error(message);
}

function fields(value, required, optional = []) {
  requireValue(value && typeof value === "object" && !Array.isArray(value));
  requireValue(required.every(key => Object.hasOwn(value, key)) &&
    Object.keys(value).every(key => required.includes(key) || optional.includes(key)));
}

function validateKey(key) {
  fields(key, ["match", "hero", "t"]);
  requireValue(integer(key.match) && key.match > 0 && text(key.hero) && integer(key.t));
}

function sameKey(a, b) {
  return a.match === b.match && a.hero === b.hero && a.t === b.t;
}

function validateIdentity(value) {
  validateKey(value.decision_key);
  requireValue(digest(value.clip_id) && digest(value.protocol_sha256) && digest(value.input_sha256));
  requireValue(value.patch === "7.42a" && integer(value.build) && value.build > 0);
}

function validateEvidence(evidence, clip, directional = false) {
  fields(evidence, ["code", "text", "observed_at", "source_sha256", "kind",
    ...(directional ? ["action", "direction"] : [])]);
  requireValue(text(evidence.code) && text(evidence.text));
  if (evidence.kind === "diagnostic") {
    requireValue(directional && evidence.action === null && evidence.direction === "diagnostic" &&
      evidence.observed_at === null && evidence.source_sha256 === null);
  } else {
    requireValue(["visible", "derived"].includes(evidence.kind) && integer(evidence.observed_at) &&
      evidence.observed_at <= clip.decision_key.t && digest(evidence.source_sha256));
    if (directional) requireValue(
      (evidence.action === null && evidence.direction === "diagnostic") ||
      (Object.hasOwn(actionLabels, evidence.action) && ["supports", "opposes"].includes(evidence.direction)));
  }
}

function validateReading(reading) {
  fields(reading, ["task", "kind", "label", "action_condition", "value", "unit", "horizon_seconds", "meaning", "missing_reason", "artifact_sha256"]);
  requireValue(taskNames.has(reading.task) && text(reading.label) && text(reading.meaning) && digest(reading.artifact_sha256));
  const expected = reading.task.startsWith("income_") ? "income" : reading.task.startsWith("risk_") ? "risk" : "behavior";
  requireValue(reading.kind === expected);
  requireValue(reading.unit === (expected === "income" ? "gold" : "probability"));
  requireValue(reading.horizon_seconds === (expected === "behavior" ? null : Number(reading.task.split("_").at(-1))));
  requireValue(expected === "income" ? Object.hasOwn(actionLabels, reading.action_condition) : reading.action_condition === null);
  requireValue(reading.value === null ? text(reading.missing_reason) : typeof reading.value === "number" &&
    Number.isFinite(reading.value) && reading.value >= 0 && (expected === "income" || reading.value <= 1) && reading.missing_reason === null);
}

function planAnchors(clip) {
  return [...clip.reasons, ...clip.conditions.flatMap(condition => condition.evidence)]
    .filter(evidence => evidence.code === "visible_lane_resources");
}

function sameStrings(value, expected) {
  return Array.isArray(value) && value.length === expected.length && value.every((text, index) => text === expected[index]);
}

function validateConditionalPlans(value, clip) {
  fields(value, ["schema", "status", "scope", "rule", "source_sha256", "tick", "observer_team",
    "plans", "next_checks", "limits"]);
  requireValue(value.schema === "review-study-conditional-plans/1" &&
    value.scope === "explicit_premises_not_current_feasibility" && value.rule === "visible_lane_choice/1" &&
    ["available", "insufficient_anchors"].includes(value.status));
  requireValue(digest(value.source_sha256) && integer(value.tick) && [2, 3].includes(value.observer_team) &&
    Array.isArray(value.plans) && sameStrings(value.limits, conditionalPlanText.limits));
  const facts = [...clip.reasons, ...clip.conditions.flatMap(condition => condition.evidence)];
  requireValue(facts.some(evidence => evidence.source_sha256 === value.source_sha256 && evidence.observed_at === clip.decision_key.t) &&
    facts.every(evidence => evidence.source_sha256 === null || evidence.source_sha256 === value.source_sha256));
  const anchors = planAnchors(clip);
  requireValue(anchors.every(evidence => evidence.kind === "visible" &&
    evidence.source_sha256 === value.source_sha256 && evidence.observed_at === clip.decision_key.t));
  const resource = clip.conditions.find(condition => condition.name === "lane_resource_present");
  const resourceAnchors = resource.evidence.filter(evidence => evidence.code === "visible_lane_resources");
  requireValue(resourceAnchors.length <= 1 && clip.reasons.filter(evidence => evidence.code === "visible_lane_resources").length <= 1);
  const blinkCode = "method_cooldown_limited_antimage_blink";
  const blinkFacts = facts.filter(evidence => evidence.code === blinkCode);
  requireValue(blinkFacts.every(evidence => evidence.kind === "derived" && evidence.observed_at === clip.decision_key.t));
  const sameEvidence = (left, right) => ["code", "text", "observed_at", "source_sha256", "kind"].every(name => left[name] === right[name]);
  const boundBlinkFacts = [];
  for (const reason of clip.reasons) if (["visible_lane_resources", blinkCode].includes(reason.code)) {
    requireValue(reason.action === null && reason.direction === "diagnostic");
  }
  for (const condition of clip.conditions) if (condition.evidence.some(evidence => evidence.code === blinkCode)) {
    requireValue(["lane_exit_feasible", "jungle_exit_feasible"].includes(condition.name));
    for (const evidence of condition.evidence.filter(evidence => evidence.code === blinkCode)) {
      requireValue(clip.reasons.some(reason => sameEvidence(reason, evidence)));
      boundBlinkFacts.push(evidence);
    }
  }
  requireValue(blinkFacts.every(evidence => boundBlinkFacts.some(bound => sameEvidence(bound, evidence))));
  if (value.status === "insufficient_anchors") {
    requireValue(value.plans.length === 0 && sameStrings(value.next_checks, [conditionalPlanText.noAnchor]) &&
      (resourceAnchors.length === 0 || resource.status !== "met"));
    return;
  }
  requireValue(value.plans.length === 2 && anchors.length > 0 && resourceAnchors.length === 1 &&
    sameStrings(value.next_checks, conditionalPlanText.nextChecks));
  for (const [index, plan] of value.plans.entries()) {
    fields(plan, ["action", "target", "anchor_codes", "statement", "prerequisites", "limitation"]);
    requireValue(plan.action === Object.keys(actionLabels)[index] && plan.statement === conditionalPlanText.statements[plan.action] &&
      plan.limitation === conditionalPlanText.limitations[plan.action] + (blinkFacts.length ? conditionalPlanText.blink : ""));
    requireValue(Array.isArray(plan.anchor_codes) && plan.anchor_codes.length === 1 &&
      plan.anchor_codes[0] === "visible_lane_resources");
    fields(plan.target, ["kind", "entities"]);
    requireValue(Array.isArray(plan.target.entities));
    const lane = plan.action === "stay_lane";
    requireValue(plan.target.kind === (lane ? "visible_lane_units" : "unconfirmed_camp") &&
      (lane ? plan.target.entities.length > 0 : plan.target.entities.length === 0));
    const identities = new Set();
    for (const entity of plan.target.entities) {
      fields(entity, ["entity_index", "entity_serial", "pos"]);
      requireValue(integer(entity.entity_index) && integer(entity.entity_serial) &&
        Array.isArray(entity.pos) && entity.pos.length === 2 &&
        entity.pos.every(number => typeof number === "number" && Number.isFinite(number)) &&
        !identities.has(entity.entity_index));
      identities.add(entity.entity_index);
    }
    requireValue(Array.isArray(plan.prerequisites) && plan.prerequisites.length === 4);
    for (const [position, prerequisite] of plan.prerequisites.entries()) {
      fields(prerequisite, ["name", "status", "label"]);
      const expected = clip.conditions.find(condition => condition.action === plan.action &&
        condition.name === conditionNames[plan.action][position]);
      requireValue(prerequisite.name === expected.name && prerequisite.status === expected.status &&
        prerequisite.label === expected.label);
    }
    if (lane) {
      const message = `眼前可见${plan.target.entities.length}个敌方兵线单位。`;
      requireValue(resource.status === "met" && resource.evidence.some(evidence => evidence.code === "visible_lane_resources") &&
        anchors.every(evidence => evidence.text === message) &&
        clip.reasons.some(evidence => evidence.code === "visible_lane_resources" &&
          evidence.action === null && evidence.direction === "diagnostic"));
    }
  }
}

function validateClip(clip, protocol) {
  fields(clip, ["schema", "clip_id", "decision_key", "patch", "build", "protocol_sha256", "input_sha256",
    "level", "headline", "preferred_action", "reasons", "conditions", "tradeoffs", "change_conditions",
    "missing_evidence", "retreat_conditions", "model_readings", "eligibility", "limits", "conditional_plans"]);
  requireValue(clip.schema === "review-study-conclusion/2" && clip.protocol_sha256 === protocol);
  validateIdentity(clip);
  requireValue(Object.hasOwn(levelLabels, clip.level) && text(clip.headline));
  requireValue(clip.level === "conditional_tendency" ? Object.hasOwn(actionLabels, clip.preferred_action) : clip.preferred_action === null);
  for (const field of ["change_conditions", "missing_evidence", "retreat_conditions", "limits"]) requireValue(strings(clip[field]));
  requireValue(Array.isArray(clip.reasons) && Array.isArray(clip.tradeoffs));
  clip.reasons.forEach(e => validateEvidence(e, clip, true));
  clip.tradeoffs.forEach(e => validateEvidence(e, clip));
  requireValue(Array.isArray(clip.conditions) && clip.conditions.length === 8);
  const identities = new Set();
  for (const [index, condition] of clip.conditions.entries()) {
    fields(condition, ["action", "name", "label", "status", "evidence"]);
    const action = Object.keys(actionLabels)[Math.floor(index / 4)];
    requireValue(condition.action === action && condition.name === conditionNames[action][index % 4] &&
      condition.label === conditionLabels[condition.name] &&
      Object.hasOwn(conditionStates, condition.status) && Array.isArray(condition.evidence));
    requireValue(condition.status === "unknown" || condition.evidence.length > 0);
    const key = condition.action + ":" + condition.name;
    requireValue(!identities.has(key)); identities.add(key);
    condition.evidence.forEach(e => validateEvidence(e, clip));
  }
  validateConditionalPlans(clip.conditional_plans, clip);
  requireValue(Array.isArray(clip.model_readings));
  const readings = new Set();
  for (const reading of clip.model_readings) {
    validateReading(reading);
    const key = reading.task + ":" + reading.action_condition;
    requireValue(!readings.has(key)); readings.add(key);
  }
  fields(clip.eligibility, ["capability", "receipt_sha256", "reason_codes"]);
  const scope = clip.eligibility.capability;
  requireValue(["unavailable", "research-prediction", "product-advice"].includes(scope) && strings(clip.eligibility.reason_codes));
  if (scope === "unavailable") requireValue(clip.model_readings.length === 0 && clip.eligibility.reason_codes.length > 0);
  else requireValue(digest(clip.eligibility.receipt_sha256) && clip.eligibility.reason_codes.length === 0);
  requireValue(scope === "product-advice" || clip.level === "insufficient_evidence");
  if (clip.level !== "insufficient_evidence") requireValue(clip.missing_evidence.length === 0 && clip.conditions.every(c => c.status !== "unknown"));
}

function validateReport(value) {
  fields(value, ["schema", "patch", "protocol_sha256", "clips"], ["title"]);
  requireValue(value.schema === "review-study-report/2" && value.patch === "7.42a" && digest(value.protocol_sha256) && Array.isArray(value.clips));
  requireValue(value.title === undefined || text(value.title));
  const identities = new Set();
  for (const clip of value.clips) {
    validateClip(clip, value.protocol_sha256);
    requireValue(!identities.has(clip.clip_id)); identities.add(clip.clip_id);
  }
  return value;
}

function validateReveal(value, clip, kind) {
  const base = ["schema", "clip_id", "decision_key", "patch", "build", "protocol_sha256", "input_sha256", "window_seconds"];
  fields(value, [...base, ...(kind === "action" ? ["action", "missing_reason"] : ["observations", "unchosen_outcomes"])]);
  validateIdentity(value);
  requireValue(value.schema === `review-study-after-${kind}/1` && sameKey(value.decision_key, clip.decision_key) &&
    ["clip_id", "patch", "build", "protocol_sha256", "input_sha256"].every(key => value[key] === clip[key]), "揭示记录与当前片段来源不匹配。");
  requireValue(Array.isArray(value.window_seconds) && value.window_seconds.length === 2 &&
    value.window_seconds.every(integer) && value.window_seconds[0] < value.window_seconds[1]);
  if (kind === "action") {
    requireValue(value.action === null ? text(value.missing_reason) : Object.hasOwn(actionLabels, value.action) && value.missing_reason === null);
  } else {
    requireValue(Array.isArray(value.observations) && value.unchosen_outcomes === "unknown");
    const identities = new Set();
    for (const observation of value.observations) {
      fields(observation, ["task", "value"]);
      requireValue(taskNames.has(observation.task) && observation.task !== "behavior_route" && !identities.has(observation.task));
      identities.add(observation.task);
      requireValue(observation.value === null || typeof observation.value === "number" && Number.isFinite(observation.value) &&
        observation.value >= 0 && (!observation.task.startsWith("risk_") || [0, 1].includes(observation.value)));
    }
  }
  return value;
}

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined) node.textContent = value;
  return node;
}

function list(id, items, emptyText) {
  const target = byId(id);
  target.replaceChildren();
  for (const item of items.length ? items : [emptyText]) target.append(element("li", "", item));
}

function clockLabel(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function viewKey(clip) { return "review-study-viewed:" + clip.clip_id + ":" + clip.input_sha256; }

function updateExposure(clip) {
  let seen = viewed.has(viewKey(clip));
  try { seen ||= localStorage.getItem(viewKey(clip)) === "revealed"; } catch (_) { /* Optional local memory. */ }
  byId("exposure").textContent = seen ? "已看后续 · 再判断属于看后练习" : "尚未揭示后续";
}

function markRevealed(clip) {
  viewed.add(viewKey(clip));
  try { localStorage.setItem(viewKey(clip), "revealed"); } catch (_) { /* This session still remembers. */ }
  updateExposure(clip);
}

function renderConditions(clip) {
  byId("conditions").replaceChildren();
  for (const [action, label] of Object.entries(actionLabels)) {
    const group = element("section");
    group.append(element("h4", "", label));
    for (const condition of clip.conditions.filter(row => row.action === action)) {
      const row = element("div", "condition-row"), top = element("div", "condition-top");
      const state = element("span", "condition-state", conditionStates[condition.status]);
      state.setAttribute("data-state", condition.status);
      top.append(element("strong", "", condition.label), state);
      row.append(top);
      for (const evidence of condition.evidence) {
        const note = element("p", "evidence-note", `${clockLabel(evidence.observed_at)} · ${evidence.text}`);
        note.append(evidenceSource(evidence));
        row.append(note);
      }
      group.append(row);
    }
    byId("conditions").append(group);
  }
}

function evidenceSource(evidence) {
  const note = element("span", "evidence-source",
    `${evidence.kind === "derived" ? "事前记录汇总" : "可见记录"} · 来源 ${evidence.source_sha256.slice(0, 12)}`);
  note.title = `${evidence.code} · SHA-256 ${evidence.source_sha256}`;
  return note;
}

function renderReasons(clip) {
  const target = byId("reasons"); target.replaceChildren();
  for (const reason of clip.reasons) {
    const observed = reason.observed_at !== null;
    const row = element("li", "", (observed ? clockLabel(reason.observed_at) + " · " : "") + reason.text);
    if (observed) row.append(evidenceSource(reason));
    target.append(row);
  }
  if (!clip.reasons.length) target.append(element("li", "empty", "尚无足够的方向性证据。"));
}

function renderConditionalPlans(clip) {
  const value = clip.conditional_plans, target = byId("conditional-plan-cards");
  target.replaceChildren();
  byId("conditional-plan-summary").textContent = value.status === "available"
    ? "下面是带前提的两种方案，未确认当前可执行，也未确定哪条更好。条件方案不代表模型验收通过；模型状态见上方说明。"
    : "当前缺少可绑定的具体目标，不生成路线方案。先补齐下列信息，再讨论行动。";
  for (const plan of value.plans) {
    const card = element("section", "conditional-plan");
    card.setAttribute("data-action", plan.action);
    card.append(element("h4", "", actionLabels[plan.action]), element("p", "plan-statement", plan.statement));
    card.append(element("h5", "", "已知事实"));
    const facts = element("ul", "plan-facts");
    const anchor = planAnchors(clip)[0];
    const fact = element("li", "", `${clockLabel(anchor.observed_at)} · ${anchor.text}`);
    fact.append(evidenceSource(anchor)); facts.append(fact); card.append(facts);
    const lane = plan.target.kind === "visible_lane_units";
    card.append(element("p", "plan-target", lane
      ? `方案目标：眼前这组可见兵线，共${plan.target.entities.length}个单位。`
      : "方案目标：待确认的一个具体营地；当前没有该营地的资源证据。"));
    if (lane) {
      const details = element("details", "plan-target-details");
      details.append(element("summary", "", "核对目标身份与位置"));
      const identities = element("ul");
      for (const entity of plan.target.entities) identities.append(element("li", "",
        `单位 ${entity.entity_index} · 序号 ${entity.entity_serial} · 位置 (${entity.pos.join(", ")})`));
      details.append(identities); card.append(details);
    }
    card.append(element("h5", "", "执行前需要成立的条件"));
    const prerequisites = element("ul", "plan-prerequisites");
    for (const prerequisite of plan.prerequisites) {
      const row = element("li", "", prerequisite.label + "：");
      const labels = {met: "已核对", unmet: "当前不满足", unknown: "待确认"};
      const state = element("span", "plan-prerequisite-state", labels[prerequisite.status]);
      state.setAttribute("data-state", prerequisite.status); row.append(state); prerequisites.append(row);
    }
    card.append(prerequisites, element("p", "plan-limitation", plan.limitation));
    target.append(card);
  }
  list("conditional-next-checks", value.next_checks, "");
  byId("conditional-plan-limits").textContent = value.limits.join("\n");
}

function renderPredictions(clip) {
  const target = byId("predictions"); target.replaceChildren();
  for (const [kind, title] of [["behavior", "行为参照"], ["income", "按路线条件估计的收入"], ["risk", "局面的观察性风险"]]) {
    const rows = clip.model_readings.filter(row => row.kind === kind);
    if (!rows.length) continue;
    const group = element("section", "prediction-group");
    group.append(element("h4", "", title), element("p", "fine-print", rows[0].meaning));
    for (const reading of rows) {
      const line = element("div", "prediction");
      const value = reading.value === null ? "未知" : reading.unit === "probability" ? (reading.value * 100).toFixed(1) + "%" : reading.value.toFixed(1) + " 金";
      line.append(element("span", "", reading.label), element("strong", "", value));
      group.append(line);
      if (reading.value === null) group.append(element("p", "fine-print", reading.missing_reason));
    }
    target.append(group);
  }
  if (!clip.model_readings.length) target.append(element("p", "empty", "当前片段没有通过资格核对的模型估计。"));
  else target.append(element("p", "fine-print", "尚未认证两条路线在这个局面的局部可比性，也没有单个片段的置信区间；全局指标不能代替这些证据。"));
  const scopes = {unavailable: "仅展示事前证据诊断。", "research-prediction": "模型用于研究性复盘，不能据此给出产品行动建议。", "product-advice": "已通过本次目标版本的模型使用资格；行动结论仍受所列证据条件限制。"};
  byId("eligibility").textContent = scopes[clip.eligibility.capability];
}

function selectClip(clip) {
  selected = clip; generation += 1; actionRevealed = false;
  byId("case-context").textContent = `${clockLabel(clip.decision_key.t)} · ${heroName(clip.decision_key.hero)} · 对局 ${clip.decision_key.match} · build ${clip.build}`;
  byId("case-context").title = clip.decision_key.hero;
  byId("headline").textContent = clip.headline;
  byId("level").textContent = levelLabels[clip.level];
  byId("level").setAttribute("data-level", clip.level);
  renderReasons(clip);
  list("tradeoffs", clip.tradeoffs.map(row => row.text), "当前没有可展示的代价比较；请先核对两条路线的成立条件。");
  list("change-conditions", clip.change_conditions, "补充当前资源与撤离条件后重新比较。");
  list("missing", clip.missing_evidence, "");
  byId("missing-panel").hidden = clip.missing_evidence.length === 0;
  list("retreat", clip.retreat_conditions, "");
  byId("retreat-panel").hidden = clip.retreat_conditions.length === 0;
  byId("limits").textContent = clip.limits.join("\n");
  renderConditionalPlans(clip); renderConditions(clip); renderPredictions(clip);
  byId("actual-action").replaceChildren(); byId("actual-action").hidden = true;
  byId("actual-outcome").replaceChildren(); byId("actual-outcome").hidden = true;
  byId("reveal-action").disabled = false;
  byId("reveal-outcome").disabled = false; byId("reveal-outcome").hidden = true;
  byId("reveal-status").textContent = "";
  updateExposure(clip);
  for (const button of byId("clips").children) button.setAttribute("aria-current", String(button.dataset.clip === clip.clip_id));
}

async function loadJSON(path) {
  const response = await fetch(path, {cache: "no-store"});
  if (!response.ok) throw new Error("本机复盘文件读取失败，请检查导出是否完整。");
  return response.json();
}

async function reveal(kind) {
  if (!selected || kind === "outcome" && !actionRevealed) return;
  const button = byId("reveal-" + kind);
  if (button.disabled) return;
  const clip = selected, ticket = generation;
  button.disabled = true; byId("reveal-status").textContent = "正在核对揭示记录…";
  try {
    const data = validateReveal(await loadJSON(`after-${kind}/${clip.clip_id}.json`), clip, kind);
    if (ticket !== generation) return;
    markRevealed(clip);
    const target = byId("actual-" + kind); target.replaceChildren(); target.hidden = false;
    target.append(element("p", "fine-print", `观察窗：决策后 ${data.window_seconds[0]}–${data.window_seconds[1]} 秒`));
    if (kind === "action") {
      target.append(element("p", "", data.action === null ? "实际路线未知：" + data.missing_reason : "实际路线：" + actionLabels[data.action]));
      actionRevealed = true; byId("reveal-outcome").hidden = false;
    } else {
      for (const row of data.observations) {
        const horizon = Number(row.task.split("_").at(-1));
        const label = row.task.startsWith("risk_") ? `${horizon}秒内死亡` : `${row.task.includes("neutral") ? "野怪" : "线上及敌方召唤物"}${horizon}秒实收`;
        const value = row.value === null ? "未知" : row.task.startsWith("risk_") ? (row.value === 1 ? "发生" : "未发生") : row.value.toFixed(1) + " 金";
        target.append(element("p", "", label + "：" + value));
      }
      if (!data.observations.length) target.append(element("p", "", "没有可核对的实际结果记录。"));
      target.append(element("p", "fine-print", "未选路线的结果未知。一次成功或失败不能证明原先判断必然正确或错误。"));
    }
    byId("reveal-status").textContent = "";
  } catch (error) {
    if (ticket !== generation) return;
    button.disabled = false; byId("reveal-status").textContent = error.message;
  }
}

byId("reveal-action").addEventListener("click", () => reveal("action"));
byId("reveal-outcome").addEventListener("click", () => reveal("outcome"));

async function start() {
  try {
    // The only initial request. Actual actions and outcomes have separate payloads.
    report = validateReport(await loadJSON("review.json"));
    byId("clips").replaceChildren();
    byId("clip-count").textContent = String(report.clips.length);
    if (!report.clips.length) { byId("status").textContent = "这份复盘还没有可展示的片段。"; return; }
    for (const clip of report.clips) {
      const button = element("button", "clip"); button.type = "button"; button.dataset.clip = clip.clip_id;
      button.append(element("span", "clip-time", clockLabel(clip.decision_key.t)), element("span", "clip-hero", heroName(clip.decision_key.hero)),
        element("span", "clip-note", `对局 ${clip.decision_key.match} · ${levelLabels[clip.level]}`));
      button.addEventListener("click", () => selectClip(clip)); byId("clips").append(button);
    }
    byId("app").hidden = false; byId("status").hidden = true;
    selectClip(report.clips[0]);
  } catch (error) {
    byId("app").hidden = true; byId("status").textContent = error.message;
  }
}

start();
