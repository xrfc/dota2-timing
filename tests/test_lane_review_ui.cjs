const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../scripts/lane_decision_assets/app.js'), 'utf8');

function queuePage(pathname = '/lane/') {
  const storage = new Map();
  const nodes = new Map();
  const context = vm.createContext({
    document: {getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, {});
      return nodes.get(id);
    }},
    location: {pathname}, Image: class {},
    localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)},
    fetch: () => new Promise(() => {})
  });
  vm.runInContext(script, context);
  return code => vm.runInContext(code, context);
}

test('a fixed five-group budget uses decision-time evidence and preserves rare evidence values', () => {
  const run = queuePage();
  run(`
    function example(id, distance, saves, support) {
      return {id, ready_names: saves, support_opportunity: support, history: [{
        t: 900, ally: [distance, 'ally'], enemies: [{dead:true, distance:500}, {last_seen:900, distance:2000}]
      }], get outcome() {throw Error('future accessed')}, get action() {throw Error('action accessed')}};
    }
    cases = [example('a',500,[],null), example('b',600,[],null)];
    for (const d of [500,1200,1800]) {
      cases.push(example('save'+d,d,['blink'],null), example('target'+d,d,[],{hero:'ally'}));
    }
    reviewGroups = selectReviewGroups(cases);
  `);
  assert.equal(run('reviewGroups.length'), 5);
  assert.equal(run('reviewGroups[0].ids.join()'), 'a,b');
  assert.equal(run('reviewGroups[0].factors[1]'), 'other');
  assert.equal(run("reviewGroups.some(group => group.factors[2] === 'signal')"), true);
  assert.equal(run("reviewGroups.some(group => group.factors[3] === 'detected')"), true);
  assert.equal(run("scenarioFactors({}).join()"), 'unknown,unknown,unknown,unknown');
});

test('only an independent response completes a group, with explicit portal submission', () => {
  const run = queuePage();
  run("reviewer='one'; reviewGroups=[{ids:['a','b']},{ids:['c']}]; cases=[{id:'a'},{id:'b'},{id:'c'}];");
  run("committed.set('a', {first:'farm',previewed:true}); refreshReviewQueue()");
  assert.equal(run('nextReviewId'), 'b');
  run("localStorage.setItem(firstKey('b'),'unknown'); refreshReviewQueue()");
  assert.equal(run("el('next-review').textContent"), '打开待提交判断');
  run("committed.set('b',{first:'unknown',previewed:false}); refreshReviewQueue()");
  assert.equal(run('nextReviewId'), 'c');
  run("localStorage.setItem(exposureKey('c'),'1'); refreshReviewQueue()");
  assert.equal(run("el('next-review').disabled"), true);
  assert.match(run("el('review-progress').textContent"), /独立完成 1 组.*无可盲评片段 1 组/);
  run("reviewer='two'; committed.clear(); refreshReviewQueue()");
  assert.equal(run('nextReviewId'), 'a');
});

test('standalone review accepts a locally saved first opinion and can use an unseen alternate', () => {
  const run = queuePage('/local-report/');
  run("reviewGroups=[{ids:['a','b']}]; cases=[{id:'a'},{id:'b'}];");
  run("localStorage.setItem(storageKey('a'), JSON.stringify({previewed:true})); refreshReviewQueue()");
  assert.equal(run('nextReviewId'), 'b');
  run("localStorage.setItem(storageKey('b'), JSON.stringify({first:'unknown'})); refreshReviewQueue()");
  assert.equal(run("el('next-review').disabled"), true);
  assert.match(run("el('review-progress').textContent"), /独立完成 1 组/);
});

test('first independent choice survives viewing analysis and reloading before submission', async () => {
  const storage = new Map();
  const posts = [];
  function page() {
    const nodes = new Map();
    const context = vm.createContext({
      document: {getElementById(id) {
        if (!nodes.has(id)) nodes.set(id, {querySelectorAll: () => []});
        return nodes.get(id);
      }},
      location: {pathname:'/lane/'}, Image:class {},
      localStorage: {getItem:k => storage.get(k), setItem:(k,v) => storage.set(k,v)},
      fetch:async (url, options) => {
        if (url === '/reviews' && !options) return new Promise(() => {});
        if (options?.method === 'POST') posts.push(JSON.parse(options.body));
        return {ok:true, json:async () => ({ok:true})};
      }
    });
    vm.runInContext(script, context);
    vm.runInContext("current={id:'case'};reviewer='a';caseVersions.case='sha';", context);
    return context;
  }
  await vm.runInContext("judge('farm')", page());
  assert.equal(posts.length, 0);
  const reopened = page();
  await vm.runInContext("judge('retreat');", reopened);
  await vm.runInContext("submitReview()", reopened);
  assert.deepEqual([posts[0].choice, posts[0].first, posts[0].previewed], ['retreat','farm',false]);
});

test('support window is revealed with the outcome and older reports still open', async () => {
  const nodes = new Map();
  const urls = [];
  let outcome = {death_seconds: [], complete: true, lane_last_hits: 1};
  const element = id => {
    if (!nodes.has(id)) nodes.set(id, {});
    return nodes.get(id);
  };
  const context = vm.createContext({
    document: {getElementById: element}, location: {pathname: '/lane/'}, Image: class {},
    localStorage: {getItem: () => null, setItem: () => {}},
    fetch: async url => {
      if (url === '/reviews') return new Promise(() => {});
      urls.push(url);
      return {ok: true, json: async () => url.startsWith('actions/') ? {lean: 'unknown'} : outcome};
    }
  });
  vm.runInContext(script, context);
  vm.runInContext("current = {id:'case'}", context);
  await vm.runInContext('showAnalysis()', context);
  assert.deepEqual(urls, ['actions/case.json']);
  await vm.runInContext('reveal()', context);
  assert.doesNotMatch(element('outcome').textContent, /再刷六秒/);
  outcome = {...outcome, walk_hit_window: {now:'both_before_hit', after_six:'after_observed_hits'}};
  await vm.runInContext('reveal()', context);
  assert.match(element('outcome').textContent, /立即出发，.*同秒到达.*再刷六秒，.*晚于/);
});

test('changing case evidence cannot restore a previous version as a fresh blind choice', () => {
  const run = queuePage();
  run("reviewer='a'; current={id:'k'}; caseVersions.k='old'; save({choice:'farm',first:'farm'});");
  run("localStorage.setItem(lastAnalysisKey('k'), 'old'); drafts.clear(); caseVersions.k='new';");
  assert.equal(run("saved('k').first"), undefined);
  assert.equal(run("saved('k').previewed"), true);
  run("localStorage.setItem('review-first:a:legacy','farm'); caseVersions.legacy='new';");
  assert.equal(run("saved('legacy').first"), undefined);
  assert.equal(run("saved('legacy').previewed"), true);
});

test('survival and death counterexamples keep lane prompts, selection and actions identical', async () => {
  async function page(deaths) {
    const nodes = new Map(), urls = [];
    const element = id => {
      if (!nodes.has(id)) nodes.set(id, {});
      return nodes.get(id);
    };
    const context = vm.createContext({
      document: {getElementById: element}, location: {pathname: '/lane/'}, Image: class {},
      localStorage: {getItem: () => null, setItem: () => {}},
      fetch: async url => {
        if (url === '/reviews') return new Promise(() => {});
        urls.push(url);
        return {ok: true, json: async () => url.startsWith('actions/')
          ? {action: 'farm', lean: 'unknown', detail: '继续收线', reason: '敌方位置未知，证据不足。'}
          : {death_seconds: deaths, complete: true, lane_last_hits: 2}};
      }
    });
    vm.runInContext(script, context);
    vm.runInContext("current = {id:'case', history:[{t:900, ally:null, enemies:[]}], ready_names:[], support_opportunity:null}; cases=[current]", context);
    const selection = JSON.stringify(vm.runInContext('selectReviewGroups(cases)', context));
    await vm.runInContext('reveal()', context);
    assert.deepEqual(urls, [], 'a result cannot be revealed before its action');
    await vm.runInContext('showAnalysis()', context);
    assert.deepEqual(urls, ['actions/case.json']);
    assert.equal(element('result-stage').hidden, true);
    const action = ['advice', 'action', 'assessment'].map(id => element(id).textContent);
    await vm.runInContext('reveal()', context);
    assert.equal(element('result-stage').hidden, false);
    return {selection, action, outcome: element('outcome').textContent};
  }
  const alive = await page([]), dead = await page([915]);
  assert.deepEqual(alive.selection, dead.selection);
  assert.deepEqual(alive.action, dead.action);
  assert.notEqual(alive.outcome, dead.outcome);
});

const outcomeScript = fs.readFileSync(path.join(__dirname, '../scripts/outcome_viewer_assets/app.js'), 'utf8');
function outcomePage(death, mode = 'blind', stored = new Map()) {
  class Node {
    constructor(tag) { this.tag = tag; this.children = []; this.textContent = ''; this.dataset = {}; this.events = {}; this.style = {}; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    setAttribute() {}
    addEventListener(name, callback) { this.events[name] = callback; }
    querySelectorAll() { return []; }
    createTHead() { const node = new Node('thead'); this.append(node); return node; }
    createTBody() { const node = new Node('tbody'); this.append(node); return node; }
    insertRow() { const node = new Node('tr'); this.append(node); return node; }
    insertCell() { const node = new Node('td'); this.append(node); return node; }
    get childElementCount() { return this.children.length; }
  }
  const nodes = new Map();
  const document = {
    createElement: tag => new Node(tag),
    getElementById(id) { if (!nodes.has(id)) nodes.set(id, new Node('div')); return nodes.get(id); }
  };
  const context = vm.createContext({document, fetch: () => new Promise(() => {}), clearPerspective() {},
    URLSearchParams, location: {hash: '#match=123'}, history: {replaceState() {}},
    localStorage: {getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value)},
    mountPerspective(target, match, clip) { target.append(new Node(JSON.stringify({match, clip}))); }});
  vm.runInContext(outcomeScript, context);
  context.death = death;
  context.mode = mode;
  vm.runInContext(`
    var permitted = 'evidence';
    var accesses = [];
    var clip = {time:'15:00', hero:'斯温', domain:'支援',
      decision_context: {metrics:['线上与野怪补刀','死亡','队友受击时到场'],
        estimates:[{label:'接近队友估计',values:['1.57','10.0%','15.5%']},
                   {label:'留在原区域估计',values:['2.19','6.6%','7.4%']}],
        reasons:[], recommendation_available:false},
      get action() { accesses.push('action'); if (permitted === 'evidence') throw Error('action read too soon'); return '接近队友'; },
      get metrics() { if (permitted !== 'outcome') throw Error('metrics read too soon'); return ['线上与野怪补刀','死亡']; },
      get rows() { accesses.push('rows'); if (permitted !== 'outcome') throw Error('result read too soon'); return [{label:'录像实况', values:['2', death]}]; },
      get notes() { if (permitted !== 'outcome') throw Error('notes read too soon'); return []; }};
    current={id:'123',report_sha256:'original',clips:[clip]}; active=0; filter='全部'; readingMode=mode;
    var selected = preferredClip(current, () => true);
    var visible = visibleIndices();
    detail();
  `, context);
  function text(node = nodes.get('detail')) { return [node.tag, node.textContent, ...node.children.map(child => text(child))].join('|'); }
  function button(label, node = nodes.get('detail')) {
    if (node.tag === 'button' && node.textContent === label) return node;
    for (const child of node.children) { const found = button(label, child); if (found) return found; }
  }
  return {run: code => vm.runInContext(code, context), text, button};
}

test('B5 workbench reads no result or action before the corresponding reveal', () => {
  const alive = outcomePage('否'), dead = outcomePage('是');
  for (const page of [alive, dead]) {
    assert.equal(page.run('selected'), 0);
    assert.equal(page.run('JSON.stringify(visible)'), '[0]');
    assert.equal(page.run('accesses.length'), 0);
    assert.match(page.text(), /当时能看到什么.*哪条信息当时可见/);
    assert.ok(page.button('证据不足'));
    assert.equal(page.button('3 · 揭晓后来发生什么'), undefined);
  }
  assert.equal(alive.text(), dead.text());
  for (const page of [alive, dead]) {
    page.button('证据不足').events.click();
    page.run("permitted='action'");
    page.button('2 · 揭晓实际做了什么').events.click();
    assert.match(page.text(), /观察到的动作：「接近队友」/);
    assert.equal(page.run('accesses.join()'), 'action');
  }
  assert.equal(alive.text(), dead.text());
  for (const page of [alive, dead]) {
    page.run("permitted='outcome'");
    page.button('3 · 揭晓后来发生什么').events.click();
  }
  assert.match(alive.text(), /没有死亡/);
  assert.match(dead.text(), /发生了死亡/);
  assert.notEqual(alive.text(), dead.text());
});

test('B5 default conclusion compares estimates without consulting actual actions or outcomes', () => {
  const alive = outcomePage('否', 'summary'), dead = outcomePage('是', 'summary');
  for (const page of [alive, dead]) {
    assert.equal(page.run('accesses.length'), 0);
    assert.match(page.text(), /接近队友.*到场率估计更高，死亡风险也更高/);
    assert.match(page.text(), /目前暂无明确动作建议/);
    assert.match(page.text(), /15.5%/);
    assert.match(page.text(), /6.6%/);
    assert.equal(page.button('3 · 揭晓后来发生什么'), undefined);
    page.button('先自己判断').events.click();
    assert.match(page.text(), /看后练习/);
  }
  assert.equal(alive.text(), dead.text());
});

test('B5 comparison absence explains the gap and never invents an action recommendation', () => {
  const page = outcomePage('否', 'summary');
  page.run("clip.decision_context={metrics:[],estimates:[],reasons:['双动作比较证据不足。加权后最大标准化均值差0.316超过门槛']}; detail()");
  assert.match(page.text(), /暂不能建议该不该靠近队友/);
  assert.match(page.text(), /历史局势差别仍然较大，无法公平比较/);
  assert.doesNotMatch(page.text(), /15.5%/);
  assert.equal(page.run('accesses.length'), 0);
});

test('B5 records prior exposure across reloads without marking an unseen clip as viewed', () => {
  const stored = new Map();
  outcomePage('否', 'summary', stored);
  const resumed = outcomePage('否', 'blind', stored);
  assert.match(resumed.text(), /看后练习/);
  resumed.button('证据不足').events.click();
  assert.match(resumed.text(), /看后练习的判断：证据不足/);
  resumed.run("clip.time='16:00'; detail()");
  assert.doesNotMatch(resumed.text(), /看后练习/);
  resumed.run("permitted='action'");
  resumed.button('2 · 揭晓实际做了什么').events.click();
  resumed.button('证据不足').events.click();
  assert.match(resumed.text(), /看后练习的判断：证据不足/);
  resumed.run('detail()');
  assert.match(resumed.text(), /看后练习/);
  resumed.run("current.report_sha256='new-report'; detail()");
  assert.doesNotMatch(resumed.text(), /看后练习/);
});
