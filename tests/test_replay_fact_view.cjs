// Minimal DOM checks exercise actual controls and rendered text, without a browser library.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {mount, segments} = require('../scripts/replay_fact_report_assets/app.js');

class Element {
  constructor(tag = 'div') { this.tag = tag; this.children = []; this.listeners = {}; this.attributes = {}; this.value = ''; this._text = ''; }
  set textContent(text) { this._text = String(text); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set innerHTML(_) { throw Error('Untrusted markup must never be interpreted'); }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; this._text = ''; }
  setAttribute(key, value) { this.attributes[key] = value; }
  addEventListener(event, fn) { this.listeners[event] = fn; }
  fire(event, payload = {}) { this.listeners[event]?.(payload); }
}
function boot(data, view) {
  const elements = {};
  const document = {
    defaultView: view,
    getElementById: id => elements[id] || (elements[id] = new Element()),
    createElement: tag => new Element(tag),
    createElementNS: (_, tag) => new Element(tag)
  };
  document.getElementById('time-start').value = '0';
  mount(document, data);
  return elements;
}
const ref = t => ({role: 'state', t, data_row_index: t, pointer: '/heroes/0'});
const point = (t, hp, other = {}) => ({t, hp, max_hp: 1000, mana: null, level: 1, life_state: 0, cash_balance: 0, items: {}, source_ref: ref(t), ...other});
const event = (t, from = 1, to = 2) => ({t, previous_t: t - 1, from, to, source_refs: [ref(t - 1), ref(t)]});
function facts() {
  return {match_id: 123, patch: '7.42a', game_build: 6999, duration: 240, checkpoint_seconds: 60,
    coverage: {state_rows: 241, extras_rows: 241, expected_rows: 241, hero_observations: 2410},
    heroes: [
      {player_id: 0, hero: 'npc_dota_hero_axe', team: 2, checkpoints: [point(0, 400), point(60, 500), point(120, null), point(180, 200), point(240, 300)], level_changes: [event(60)], life_state_changes: [event(61, 0, 2)], item_changes: [event(62, {'0': 'item_boots'}, {'0': 'item_blink'})]},
      {player_id: 1, hero: 'npc_dota_hero_lina', team: 3, checkpoints: [point(0, 900)], level_changes: [], life_state_changes: [], item_changes: []}
    ]};
}

test('hero selection, inclusive time interval, event kind and reset update visible facts', () => {
  const e = boot(facts());
  assert.equal(e.checkpoints.children.length, 5);
  assert.equal(e.events.children.length, 3);
  assert.match(e.identity.textContent, /7\.42a.*6999.*04:00/);
  e['time-start'].value = '60'; e['time-end'].value = '61'; e['apply-range'].fire('click');
  assert.equal(e.checkpoints.children.length, 1);
  assert.match(e.checkpoints.textContent, /01:00.*500/);
  assert.equal(e.events.children.length, 2);
  assert.match(e.events.textContent, /00:59 → 01:00/); // pre-range source retained
  e['event-select'].value = 'life_state_changes'; e['event-select'].fire('change');
  assert.equal(e.events.children.length, 1);
  assert.match(e.events.textContent, /存活 → 死亡/);
  e['reset-range'].fire('click');
  assert.equal(e.checkpoints.children.length, 5);
  e['hero-select'].value = '1'; e['hero-select'].fire('change');
  assert.equal(e.checkpoints.children.length, 1);
  assert.match(e.checkpoints.textContent, /900/);
  assert.doesNotMatch(e.checkpoints.textContent, /500/);
  assert.match(e['event-count'].textContent, /0 条变化/);
});

test('viewport resizing redraws the selected trend without replacing expanded evidence', () => {
  const view = new Element(), e = boot(facts(), view);
  e['time-start'].value = '60'; e['time-end'].value = '180'; e['apply-range'].fire('click');
  e['metric-select'].value = 'level'; e['metric-select'].fire('change');
  const rows = [...e.checkpoints.children];
  const balance = rows[0].children[5].children[0]; balance.open = true;
  e.trend.clientWidth = 318; view.fire('resize');
  assert.equal(e.trend.attributes.viewBox, '0 0 318 240');
  const circles = e.trend.children.filter(node => node.tag === 'circle');
  assert.equal(circles.length, 3);
  assert.ok(circles.every(node => +node.attributes.cx >= 72 && +node.attributes.cx <= 300));
  assert.match(e['trend-status'].textContent, /^等级：3 个有效/);
  assert.deepEqual(e.checkpoints.children, rows);
  assert.equal(balance.open, true);
  e.trend.clientWidth = 1000; view.fire('resize');
  assert.equal(e.trend.attributes.viewBox, '0 0 1000 240');
  assert.equal(e['time-start'].value, '60');
  assert.equal(balance.open, true);
});

test('unknown and absent checkpoints split SVG lines; metric change preserves unknown', () => {
  const data = facts(), e = boot(data);
  const lines = () => e.trend.children.filter(node => node.tag === 'polyline');
  assert.equal(lines().length, 2);
  assert.equal(e.trend.children.filter(node => node.tag === 'circle').length, 4);
  assert.match(e['trend-status'].textContent, /4 个有效.*1 个未知/);
  assert.deepEqual(segments([point(0, 1), point(120, 2)], 'hp', 60).map(group => group.length), [1, 1]);
  e['metric-select'].value = 'mana'; e['metric-select'].fire('change');
  assert.equal(lines().length, 0);
  assert.match(e.trend.textContent, /没有有效检查点/);
  assert.match(e['trend-status'].textContent, /0 个有效.*5 个未知/);
});

test('cash null remains unknown and small negative observed balances are not rounded to zero', () => {
  const data = facts();
  data.heroes[0].checkpoints = [point(0, 400, {cash_balance: null}), point(60, 400, {cash_balance: -0.001})];
  const e = boot(data);
  assert.match(e.checkpoints.children[0].children[5].textContent, /^未知/);
  assert.match(e.checkpoints.children[1].children[5].textContent, /^-0\.001/);
  e['metric-select'].value = 'cash_balance'; e['metric-select'].fire('change');
  assert.equal(e.trend.children.filter(node => node.tag === 'circle').length, 1);
  assert.match(e.trend.textContent, /-0\.001/);
});

test('long lists cap DOM at 200 and narrower filters reveal later observations', () => {
  const data = facts(); data.duration = 18000;
  data.heroes[0].checkpoints = Array.from({length: 301}, (_, i) => point(i * 60, i));
  data.heroes[0].level_changes = Array.from({length: 1000}, (_, i) => event(i + 1));
  data.heroes[0].life_state_changes = []; data.heroes[0].item_changes = [];
  const e = boot(data);
  assert.equal(e.checkpoints.children.length, 200);
  assert.equal(e.events.children.length, 200);
  assert.match(e['checkpoint-count'].textContent, /301.*前 200.*缩小/);
  assert.match(e['event-count'].textContent, /1000.*前 200.*缩小/);
  e['time-start'].value = '990'; e['time-end'].value = '1000'; e['apply-range'].fire('click');
  assert.equal(e.events.children.length, 11);
  assert.match(e.events.textContent, /16:39 → 16:40/);
});

test('invalid, blank and fractional ranges clear stale data, Enter applies valid range', () => {
  const e = boot(facts());
  for (const [start, end] of [['100', '0'], ['', '60'], ['0', '241'], ['0.5', '60'], ['-1', '10']]) {
    e['time-start'].value = start; e['time-end'].value = end; e['apply-range'].fire('click');
    assert.match(e['range-status'].textContent, /区间无效.*已清空/);
    assert.match(e['event-count'].textContent, /0 条变化/);
    assert.match(e.checkpoints.textContent, /没有检查点/);
  }
  e['time-start'].value = '0'; e['time-end'].value = '0'; e['time-end'].fire('keydown', {key: 'Enter'});
  assert.match(e['range-status'].textContent, /00:00 至 00:00/);
  assert.match(e.checkpoints.textContent, /400/);
});

test('untrusted names remain text, missing slots are unknown rather than purchases or empty slots', () => {
  const data = facts(), attack = '<img src=x onerror=alert(1)>';
  data.heroes[0].hero = attack;
  data.heroes[0].item_changes = [event(62, {'0': null, '1': attack}, {'0': 'item_boots'})];
  data.provenance = {manifest: {path: attack}, sources: [], producer: {}, integrity_and_quality_verified: false};
  const e = boot(data);
  assert.ok(e['hero-select'].textContent.includes(attack));
  assert.ok(e.provenance.textContent.includes(attack));
  assert.match(e.events.textContent, /物品名未知 → item_boots/);
  assert.ok(e.events.textContent.includes(attack + ' → 未记录'));
  assert.doesNotMatch(e.events.textContent, /购买|卖出|空槽/);
  assert.match(e.quality.textContent, /未提供已核验凭据/);
  const allNodes = node => [node, ...node.children.flatMap(allNodes)];
  assert.ok(Object.values(e).flatMap(allNodes).every(node => node.tag !== 'img'));
});

test('empty heroes and absent provenance are explicit and do not claim verification', () => {
  const e = boot({duration: 0, heroes: [], coverage: {extras_missing_fields: {creeps: 1, watchers: 2}}});
  assert.equal(e['hero-select'].disabled, true);
  assert.match(e['hero-diagnostics'].textContent, /没有可显示/);
  assert.match(e.provenance.textContent, /未提供来源清单/);
  assert.match(e.quality.textContent, /未提供已核验凭据/);
  assert.match(e['checkpoint-count'].textContent, /0 个检查点/);
  assert.match(e.diagnostics.textContent, /兵线小兵 1.*监视者（灯笼） 2/);
  assert.doesNotMatch(e.diagnostics.textContent, /野怪|营地/);
});
