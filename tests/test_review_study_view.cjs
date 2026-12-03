// Synthetic DOM/network boundary checks; these do not certify browser layout.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../scripts/review_study_assets/app.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../scripts/review_study_assets/index.html'), 'utf8');
const hash = 'a'.repeat(64), input = 'c'.repeat(64);
const all = node => [node, ...node.children.flatMap(all)];
const content = node => all(node).map(row => row.textContent).join(' ');
const flush = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); };

function clip(index = 0) {
  const evidence = {code: 'synthetic', text: '<script>合成事前记录</script>', observed_at: 899, source_sha256: input, kind: 'visible'};
  return {
    schema: 'review-study-conclusion/1', clip_id: String(index + 1).repeat(64),
    decision_key: {match: 123 + index, hero: 'synthetic_carry_' + index, t: 900}, patch: '7.42a', build: 6999,
    protocol_sha256: hash, input_sha256: input, level: 'insufficient_evidence',
    headline: '先核对收线与转野的条件', preferred_action: null,
    reasons: [{...evidence, action: 'stay_lane', direction: 'supports'}],
    conditions: Object.entries({
      stay_lane: ['lane_resource_present', 'lane_accessible', 'lane_clearance_feasible', 'lane_exit_feasible'],
      move_to_jungle: ['camp_resource_present', 'jungle_route_reachable', 'camp_clearance_feasible', 'jungle_exit_feasible'],
    }).flatMap(([action, names]) => names.map(name => ({action, name, label: name, status: 'unknown', evidence: []}))),
    tradeoffs: [], change_conditions: ['敌方信息改变时重看'], missing_evidence: ['目标营地未知'], retreat_conditions: [],
    model_readings: [{task: 'risk_death_30', kind: 'risk', label: '30秒观察性风险', action_condition: null,
      value: 0, unit: 'probability', horizon_seconds: 30, meaning: '观察性风险，不是动作风险。', missing_reason: null, artifact_sha256: hash}],
    eligibility: {capability: 'research-prediction', receipt_sha256: hash, reason_codes: []},
    limits: ['不是因果效果。'],
  };
}

function report() { return {schema: 'review-study-report/1', patch: '7.42a', protocol_sha256: hash, clips: [clip(0), clip(1)]}; }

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
  data.clips[0].reasons = [{...evidence, action: null, direction: 'diagnostic'}];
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
