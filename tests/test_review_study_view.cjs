// Synthetic DOM/network boundary checks; these do not certify browser layout.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../scripts/review_study_assets/app.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../scripts/review_study_assets/index.html'), 'utf8');
const hash = 'a'.repeat(64), input = 'c'.repeat(64);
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
const all = node => [node, ...node.children.flatMap(all)];
const content = node => all(node).map(row => row.textContent).join(' ');
const flush = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); };

function clip(index = 0) {
  const evidence = {code: 'synthetic', text: '<script>合成事前记录</script>', observed_at: 899, source_sha256: input, kind: 'visible'};
  const resource = {code: 'visible_lane_resources', text: '眼前可见1个敌方兵线单位。', observed_at: 900, source_sha256: input, kind: 'visible'};
  const value = {
    schema: 'review-study-conclusion/2', clip_id: String(index + 1).repeat(64),
    decision_key: {match: 123 + index, hero: 'synthetic_carry_' + index, t: 900}, patch: '7.42a', build: 6999,
    protocol_sha256: hash, input_sha256: input, level: 'insufficient_evidence',
    headline: '先核对收线与转野的条件', preferred_action: null,
    reasons: [{...evidence, action: 'stay_lane', direction: 'supports'}, {...resource, action: null, direction: 'diagnostic'}],
    conditions: Object.entries({
      stay_lane: ['lane_resource_present', 'lane_accessible', 'lane_clearance_feasible', 'lane_exit_feasible'],
      move_to_jungle: ['camp_resource_present', 'jungle_route_reachable', 'camp_clearance_feasible', 'jungle_exit_feasible'],
    }).flatMap(([action, names]) => names.map(name => ({action, name, label: conditionLabels[name], status: 'unknown', evidence: []}))),
    tradeoffs: [], change_conditions: ['敌方信息改变时重看'], missing_evidence: ['目标营地未知'], retreat_conditions: [],
    model_readings: [{task: 'risk_death_30', kind: 'risk', label: '30秒观察性风险', action_condition: null,
      value: 0, unit: 'probability', horizon_seconds: 30, meaning: '观察性风险，不是动作风险。', missing_reason: null, artifact_sha256: hash}],
    eligibility: {capability: 'research-prediction', receipt_sha256: hash, reason_codes: []},
    limits: ['不是因果效果。'],
  };
  value.conditions[0].status = 'met'; value.conditions[0].evidence = [resource];
  value.conditional_plans = {
    schema: 'review-study-conditional-plans/1', status: 'available',
    scope: 'explicit_premises_not_current_feasibility', rule: 'visible_lane_choice/1',
    source_sha256: input, tick: 27000, observer_team: 2,
    plans: ['stay_lane', 'move_to_jungle'].map(action => ({action,
      target: action === 'stay_lane'
        ? {kind: 'visible_lane_units', entities: [{entity_index: 702, entity_serial: 4, pos: [120, -80]}]}
        : {kind: 'unconfirmed_camp', entities: []},
      anchor_codes: ['visible_lane_resources'],
      statement: conditionalPlanText.statements[action],
      prerequisites: value.conditions.filter(condition => condition.action === action)
        .map(({name, status, label}) => ({name, status, label})),
      limitation: conditionalPlanText.limitations[action],
    })),
    next_checks: [...conditionalPlanText.nextChecks], limits: [...conditionalPlanText.limits],
  };
  return value;
}

function report() { return {schema: 'review-study-report/2', patch: '7.42a', protocol_sha256: hash, clips: [clip(0), clip(1)]}; }

function after(clip, kind = 'action') {
  const binding = Object.fromEntries(['clip_id', 'decision_key', 'patch', 'build', 'protocol_sha256', 'input_sha256'].map(key => [key, clip[key]]));
  return {schema: `review-study-after-${kind}/1`, ...binding, window_seconds: [0, 30],
    ...(kind === 'action' ? {action: 'move_to_jungle', missing_reason: null}
      : {observations: [{task: 'risk_death_30', value: 1}, {task: 'income_neutral_30', value: 0}], unchosen_outcomes: 'unknown'})};
}

function boot(data = report(), storage = new Map()) {
  const elements = {}, requests = [];
  class Element {
    constructor() { this.children = []; this.dataset = {}; this.attrs = {}; this.textContent = ''; this.listeners = {}; this.hidden = false; this.disabled = false; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = [...nodes]; }
    setAttribute(key, value) { this.attrs[key] = value; }
    addEventListener(name, fn) { this.listeners[name] = fn; }
    click() { if (!this.disabled) return this.listeners.click?.(); }
  }
  const document = {getElementById: id => elements[id] ||= new Element(), createElement: () => new Element()};
  for (const match of html.matchAll(/\bid="([^"]+)"[^>]*>/g)) {
    const node = document.getElementById(match[1]); node.hidden = /\bhidden\b/.test(match[0]);
  }
  const sandbox = {document, console, localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)}};
  let resolver = async url => {
    if (url === 'review.json') return data;
    const [folder, filename] = url.split('/');
    const item = data.clips.find(row => row.clip_id + '.json' === filename);
    return after(item, folder === 'after-action' ? 'action' : 'outcome');
  };
  sandbox.fetch = async url => { requests.push(url); return {ok: true, json: async () => resolver(url)}; };
  vm.createContext(sandbox); vm.runInContext(source, sandbox);
  return {elements, requests, data, storage, setResolver: value => { resolver = value; }};
}

test('initial load requests only predecision payload and renders plain text plus actual zero', async () => {
  const p = boot(); await flush();
  assert.deepEqual(p.requests, ['review.json']);
  assert.equal(p.elements.app.hidden, false);
  assert.equal(p.elements['actual-action'].hidden, true);
  assert.equal(p.elements['actual-outcome'].hidden, true);
  assert.match(content(p.elements.reasons), /<script>合成事前记录<\/script>/);
  assert.match(content(p.elements.predictions), /0\.0%/);
  assert.ok(!content(p.elements.detail).includes('实际路线：'));
  assert.ok(!html.includes('after-action/') && !html.includes('after-outcome/'));
  assert.ok(!source.includes('innerHTML'));
});

test('hero display uses Chinese identity names while keys and unknown-name fallback stay intact', async () => {
  const data = report();
  data.clips[0].decision_key.hero = 'npc_dota_hero_antimage';
  const p = boot(data); await flush();
  assert.match(p.elements['case-context'].textContent, /敌法师/);
  assert.equal(p.elements['case-context'].title, 'npc_dota_hero_antimage');
  assert.match(content(p.elements.clips.children[0]), /敌法师/);
  assert.equal(p.data.clips[0].decision_key.hero, 'npc_dota_hero_antimage');
  p.elements.clips.children[1].click();
  assert.match(p.elements['case-context'].textContent, /synthetic_carry_1/);
  assert.deepEqual(p.requests, ['review.json']);
});

test('training and task validation limits are visible before any reveal and follow clip selection', async () => {
  const data = report();
  data.clips[0].limits = ['训练样本回看，不能作为独立泛化验证。', '野怪30秒收入：未完成独立验收。'];
  data.clips[1].limits = ['独立验证流程失败。', '30秒观察性死亡风险：独立验收未通过。'];
  const p = boot(data); await flush();
  assert.equal(p.elements.limits.hidden, false);
  assert.match(p.elements.limits.textContent, /训练样本回看[\s\S]*未完成独立验收/);
  assert.ok(html.indexOf('id="headline"') < html.indexOf('id="limits"'));
  assert.ok(html.indexOf('id="limits"') < html.indexOf('class="reading-grid"'));
  p.elements.clips.children[1].click();
  assert.match(p.elements.limits.textContent, /独立验证流程失败[\s\S]*独立验收未通过/);
  assert.ok(!p.elements.limits.textContent.includes('训练样本回看'));
  assert.deepEqual(p.requests, ['review.json']);
});

test('neutral predecision facts keep their time and source without becoming action support', async () => {
  const data = report();
  const evidence = {code: 'visible_history_minus_10', text: '队伍视野内未见存活敌方英雄（0名）；最近存活队友直线距离未知。',
    observed_at: 890, source_sha256: input, kind: 'derived'};
  data.clips[0].reasons = [...data.clips[0].reasons.filter(reason => reason.code === 'visible_lane_resources'),
    {...evidence, action: null, direction: 'diagnostic'}];
  data.clips[0].conditions[3].evidence = [evidence];
  const p = boot(data); await flush();
  assert.equal(p.elements.app.hidden, false);
  assert.match(content(p.elements.reasons), /14:50 · 队伍视野内未见[\s\S]*0名[\s\S]*距离未知/);
  assert.match(content(p.elements.reasons), /事前记录汇总 · 来源 cccccccccccc/);
  assert.ok(all(p.elements.reasons).some(row => row.title?.includes(input)));
  assert.ok(all(p.elements.conditions).some(row => row.title?.includes('visible_history_minus_10')));
  assert.equal(data.clips[0].conditions[3].status, 'unknown');
  assert.deepEqual(p.requests, ['review.json']);
});

test('actual action and outcome require separate ordered clicks with exact source bindings', async () => {
  const p = boot(); await flush();
  await p.elements['reveal-outcome'].click();
  assert.deepEqual(p.requests, ['review.json']);
  await p.elements['reveal-action'].click(); await flush();
  assert.equal(p.requests[1], `after-action/${p.data.clips[0].clip_id}.json`);
  assert.equal(p.elements['actual-action'].hidden, false);
  assert.equal(p.elements['actual-outcome'].hidden, true);
  assert.match(content(p.elements['actual-action']), /离线转野/);
  assert.match(p.elements.exposure.textContent, /看后练习/);
  await p.elements['reveal-outcome'].click(); await flush();
  assert.equal(p.requests[2], `after-outcome/${p.data.clips[0].clip_id}.json`);
  assert.match(content(p.elements['actual-outcome']), /死亡：发生/);
  assert.match(content(p.elements['actual-outcome']), /未选路线的结果未知/);
  p.elements.clips.children[1].click();
  assert.equal(p.elements['actual-action'].hidden, true);
  assert.equal(p.elements['actual-outcome'].hidden, true);
  assert.equal(p.elements['actual-outcome'].children.length, 0);
  assert.match(p.elements.exposure.textContent, /尚未揭示/);
});

test('late response cannot reveal another currently selected clip', async () => {
  const p = boot(); await flush(); let release;
  p.setResolver(() => new Promise(resolve => { release = resolve; }));
  const pending = p.elements['reveal-action'].click(); await flush();
  p.elements.clips.children[1].click();
  release(after(p.data.clips[0])); await pending; await flush();
  assert.equal(p.elements['actual-action'].hidden, true);
  assert.equal(p.elements['reveal-outcome'].hidden, true);
  assert.match(p.elements['case-context'].textContent, /synthetic_carry_1/);
  assert.equal(p.storage.size, 0);
});

test('source mismatch rejects a reveal and permits a corrected retry', async () => {
  const p = boot(); await flush();
  p.setResolver(() => ({...after(p.data.clips[0]), input_sha256: 'f'.repeat(64)}));
  await p.elements['reveal-action'].click(); await flush();
  assert.equal(p.elements['actual-action'].hidden, true);
  assert.match(p.elements['reveal-status'].textContent, /来源不匹配/);
  assert.equal(p.elements['reveal-action'].disabled, false);
  p.setResolver(() => after(p.data.clips[0]));
  await p.elements['reveal-action'].click(); await flush();
  assert.equal(p.elements['actual-action'].hidden, false);
});

test('viewing memory follows source identity across reloads without prefetching outcomes', async () => {
  const storage = new Map(), first = boot(report(), storage); await flush();
  await first.elements['reveal-action'].click(); await flush();
  const again = boot(report(), storage); await flush();
  assert.match(again.elements.exposure.textContent, /看后练习/);
  assert.equal(again.elements['actual-action'].hidden, true);
  assert.deepEqual(again.requests, ['review.json']);
  const changed = report(); changed.clips[0].input_sha256 = 'd'.repeat(64);
  const revised = boot(changed, storage); await flush();
  assert.match(revised.elements.exposure.textContent, /尚未揭示/);
});

test('storage failure does not prevent reveal or lose current-session exposure warning', async () => {
  const denied = () => { throw new Error('storage denied'); };
  const p = boot(report(), {get: denied, set: denied}); await flush();
  await p.elements['reveal-action'].click(); await flush();
  p.elements.clips.children[1].click(); p.elements.clips.children[0].click();
  assert.match(p.elements.exposure.textContent, /看后练习/);
});

for (const [name, mutate] of [
  ['future actual action', data => { data.clips[0].actual_action = 'move_to_jungle'; }],
  ['excluded outcome list', data => { data.excluded = [{death: 1}]; }],
  ['unknown patch', data => { data.clips[0].patch = '7.41f'; }],
  ['future reason', data => { data.clips[0].reasons[0].observed_at = 901; }],
  ['unbound protocol', data => { data.clips[0].protocol_sha256 = 'f'.repeat(64); }],
  ['action-specific risk', data => { data.clips[0].model_readings[0].action_condition = 'stay_lane'; }],
  ['unsupported product advice', data => { data.clips[0].level = 'conditional_tendency'; data.clips[0].preferred_action = 'stay_lane'; }],
]) {
  test(`rejects ${name} in initial payload without reading after-data`, async () => {
    const data = report(); mutate(data); const p = boot(data); await flush();
    assert.equal(p.elements.app.hidden, true);
    assert.deepEqual(p.requests, ['review.json']);
    assert.notEqual(p.elements.status.textContent, '');
  });
}

test('unknown actual route stays unknown and later outcome still needs its own click', async () => {
  const p = boot(); await flush();
  p.setResolver(() => ({...after(p.data.clips[0]), action: null, missing_reason: '合成：未识别路线'}));
  await p.elements['reveal-action'].click(); await flush();
  assert.match(content(p.elements['actual-action']), /实际路线未知/);
  assert.equal(p.requests.length, 2);
  assert.equal(p.elements['actual-outcome'].hidden, true);
});

test('conditional plans separate visible facts from unconfirmed premises and never rank routes', async () => {
  const data = report(); data.clips[0].limits = ['尚未完成独立验收。'];
  const p = boot(data); await flush();
  assert.equal(p.elements.app.hidden, false);
  assert.deepEqual(p.requests, ['review.json']);
  const cards = p.elements['conditional-plan-cards'].children;
  assert.equal(cards.length, 2);
  assert.deepEqual(cards.map(card => card.attrs['data-action']), ['stay_lane', 'move_to_jungle']);
  assert.match(content(cards[0]), /已知事实[\s\S]*眼前可见1个[\s\S]*执行前需要成立的条件/);
  assert.match(content(cards[0]), /眼前兵线资源存在：[\s\S]*已核对/);
  assert.match(content(cards[0]), /兵线位置可达：[\s\S]*待确认/);
  assert.match(content(cards[1]), /待确认的一个具体营地[\s\S]*没有该营地的资源证据/);
  assert.match(content(cards[0]), /单位 702 · 序号 4 · 位置 \(120, -80\)/);
  assert.match(p.elements.level.textContent, /路线排序未确定/);
  assert.match(p.elements['conditional-plan-summary'].textContent, /未确认当前可执行[\s\S]*不代表模型验收通过/);
  assert.match(p.elements.limits.textContent, /尚未完成独立验收/);
  assert.match(content(p.elements.predictions), /局部可比性[\s\S]*没有单个片段的置信区间/);
  assert.equal(data.clips[0].level, 'insufficient_evidence');
  assert.equal(data.clips[0].preferred_action, null);
  assert.equal(data.clips[0].eligibility.capability, 'research-prediction');
  assert.ok(html.indexOf('id="limits"') < html.indexOf('id="conditional-plan-cards"'));
  assert.ok(html.indexOf('id="conditional-plan-cards"') < html.indexOf('class="reading-grid"'));
});

test('missing anchors show concrete next checks without retaining another clip’s plans or loading futures', async () => {
  const data = report(), other = data.clips[1];
  other.conditional_plans.status = 'insufficient_anchors'; other.conditional_plans.plans = [];
  other.conditional_plans.next_checks = [conditionalPlanText.noAnchor];
  other.conditions[0].status = 'unknown';
  const p = boot(data); await flush();
  p.elements.clips.children[1].click();
  assert.equal(p.elements['conditional-plan-cards'].children.length, 0);
  assert.match(p.elements['conditional-plan-summary'].textContent, /不生成路线方案/);
  assert.match(content(p.elements['conditional-next-checks']), /缺少具体可见兵线目标/);
  assert.equal(p.elements['actual-action'].hidden, true);
  assert.equal(p.elements['actual-outcome'].hidden, true);
  assert.deepEqual(p.requests, ['review.json']);
});

test('an absent resource anchor remains displayable when current source facts still bind the clip', async () => {
  const data = report(), value = data.clips[0];
  value.conditions[0].status = 'unknown'; value.conditions[0].evidence = [];
  value.reasons = [{code: 'current_health_and_damage', text: '当前生命情况待核对。', observed_at: 900,
    source_sha256: input, kind: 'derived', action: null, direction: 'diagnostic'}];
  value.conditional_plans.status = 'insufficient_anchors'; value.conditional_plans.plans = [];
  value.conditional_plans.next_checks = [conditionalPlanText.noAnchor];
  const p = boot(data); await flush();
  assert.equal(p.elements.app.hidden, false);
  assert.equal(p.elements['conditional-plan-cards'].children.length, 0);
  assert.match(content(p.elements['conditional-next-checks']), /未见或未知不证明资源不存在/);
  assert.deepEqual(p.requests, ['review.json']);
});

test('known unmet premises stay visibly unmet rather than becoming permission to execute a plan', async () => {
  const data = report(), value = data.clips[0];
  value.conditions[1].status = 'unmet';
  value.conditions[1].evidence = [{code: 'synthetic_unmet', text: '合成：交互条件当前不成立。', observed_at: 900,
    source_sha256: input, kind: 'derived'}];
  value.conditional_plans.plans[0].prerequisites[1].status = 'unmet';
  const p = boot(data); await flush();
  assert.equal(p.elements.app.hidden, false);
  assert.match(content(p.elements['conditional-plan-cards'].children[0]), /兵线位置可达：[\s\S]*当前不满足/);
  assert.match(content(p.elements['conditional-plan-cards'].children[0]), /不表示现在能处理完/);
  assert.equal(value.preferred_action, null);
  assert.deepEqual(p.requests, ['review.json']);
});

function withBlink(value) {
  const evidence = {code: 'method_cooldown_limited_antimage_blink', text: '合成：当前闪烁新施放受冷却限制。',
    observed_at: 900, source_sha256: input, kind: 'derived'};
  value.conditions[3].evidence.push(evidence); value.conditions[7].evidence.push(evidence);
  value.reasons.push({...evidence, action: null, direction: 'diagnostic'});
  for (const plan of value.conditional_plans.plans) plan.limitation += conditionalPlanText.blink;
}

test('a bound Blink restriction qualifies the plan wording without changing either exit status', async () => {
  const data = report(); withBlink(data.clips[0]);
  const p = boot(data); await flush();
  assert.equal(p.elements.app.hidden, false);
  for (const card of p.elements['conditional-plan-cards'].children) {
    assert.match(content(card), /本快照闪烁的新施放受冷却限制/);
    assert.match(content(card), /撤离条件可核对：[\s\S]*待确认/);
    assert.match(content(card), /不据此否定整条路线或未来30秒/);
  }
  assert.equal(data.clips[0].conditions[3].status, 'unknown');
  assert.equal(data.clips[0].conditions[7].status, 'unknown');
  assert.deepEqual(p.requests, ['review.json']);
});

for (const [name, mutate] of [
  ['old conclusion schema', value => { value.schema = 'review-study-conclusion/1'; }],
  ['missing conditional plan contract', value => { delete value.conditional_plans; }],
  ['future plan payload', value => { value.conditional_plans.plans[0].actual_outcome = {death: 1}; }],
  ['future target payload', value => { value.conditional_plans.plans[0].target.entities[0].future_hp = 0; }],
  ['unknown packet field', value => { value.conditional_plans.ranking = ['stay_lane']; }],
  ['unknown rule', value => { value.conditional_plans.rule = 'model_prefers_lane/1'; }],
  ['statement claiming future success', value => { value.conditional_plans.plans[0].statement = '接下来30秒会安全收完这波。'; }],
  ['removed limitation', value => { value.conditional_plans.plans[0].limitation = '当前可以执行。'; }],
  ['forged next-check recommendation', value => { value.conditional_plans.next_checks = ['立即去野区，收益更高。']; }],
  ['removed global limit', value => { value.conditional_plans.limits.pop(); }],
  ['unbound source', value => { value.conditional_plans.source_sha256 = 'f'.repeat(64); }],
  ['mixed nonanchor source', value => { value.reasons[0].source_sha256 = 'f'.repeat(64); }],
  ['stale scene anchor', value => { value.conditions[0].evidence[0].observed_at = 899; }],
  ['nonvisible anchor', value => { value.conditions[0].evidence[0].kind = 'derived'; }],
  ['resource fact changed into action support', value => { value.reasons[1].action = 'stay_lane'; value.reasons[1].direction = 'supports'; }],
  ['duplicate resource reason', value => { value.reasons.push({...value.reasons[1]}); }],
  ['unsupported anchor code', value => { value.conditional_plans.plans[0].anchor_codes = ['current_health_and_damage']; }],
  ['reordered routes', value => { value.conditional_plans.plans.reverse(); }],
  ['single ranked route', value => { value.conditional_plans.plans.pop(); }],
  ['camp presented as known target', value => { value.conditional_plans.plans[1].target.kind = 'visible_lane_units'; }],
  ['camp given invented inventory', value => { value.conditional_plans.plans[1].target.entities = [{entity_index: 900, entity_serial: 2, pos: [0, 0]}]; }],
  ['missing lane target', value => { value.conditional_plans.plans[0].target.entities = []; }],
  ['duplicate target entity', value => { value.conditional_plans.plans[0].target.entities.push({...value.conditional_plans.plans[0].target.entities[0]}); }],
  ['reused target index with different serial', value => { value.conditional_plans.plans[0].target.entities.push({...value.conditional_plans.plans[0].target.entities[0], entity_serial: 5}); }],
  ['third position coordinate', value => { value.conditional_plans.plans[0].target.entities[0].pos.push(0); }],
  ['nonfinite position', value => { value.conditional_plans.plans[0].target.entities[0].pos[0] = Infinity; }],
  ['boolean identity', value => { value.conditional_plans.plans[0].target.entities[0].entity_serial = true; }],
  ['changed prerequisite status', value => { value.conditional_plans.plans[0].prerequisites[1].status = 'met'; }],
  ['changed prerequisite label', value => { value.conditional_plans.plans[0].prerequisites[1].label = '当前肯定安全'; }],
  ['reordered prerequisites', value => { value.conditional_plans.plans[0].prerequisites.reverse(); }],
  ['missing prerequisite', value => { value.conditional_plans.plans[0].prerequisites.pop(); }],
  ['anchor count mismatch', value => { value.conditional_plans.plans[0].target.entities.push({entity_index: 703, entity_serial: 1, pos: [0, 0]}); }],
  ['plans despite insufficient anchors', value => { value.conditional_plans.status = 'insufficient_anchors'; }],
  ['insufficient status despite a met resource anchor', value => { value.conditional_plans.status = 'insufficient_anchors'; value.conditional_plans.plans = []; value.conditional_plans.next_checks = [conditionalPlanText.noAnchor]; }],
  ['Blink wording without a bound observation', value => { value.conditional_plans.plans[0].limitation += conditionalPlanText.blink; }],
  ['Blink reason without an exit attachment', value => { withBlink(value); value.conditions[3].evidence = []; value.conditions[7].evidence = []; }],
  ['Blink condition without its reason', value => { withBlink(value); value.reasons = value.reasons.filter(reason => reason.code !== 'method_cooldown_limited_antimage_blink'); }],
  ['Blink condition and reason differ', value => { withBlink(value); value.reasons.at(-1).text = '合成：另一个不匹配的观察。'; }],
  ['Blink attached to a clearance premise', value => { withBlink(value); value.conditions[2].evidence.push(value.conditions[3].evidence[0]); }],
  ['future Blink observation', value => { withBlink(value); value.conditions[3].evidence[0].observed_at = 901; }],
  ['null scene identity', value => { value.conditional_plans.tick = null; }],
  ['unregistered observer team', value => { value.conditional_plans.observer_team = 1; }],
]) {
  test(`rejects conditional plan ${name} before displaying or fetching future data`, async () => {
    const data = report(); mutate(data.clips[0]);
    const p = boot(data); await flush();
    assert.equal(p.elements.app.hidden, true);
    assert.deepEqual(p.requests, ['review.json']);
    assert.equal(p.elements['conditional-plan-cards'].children.length, 0);
  });
}
