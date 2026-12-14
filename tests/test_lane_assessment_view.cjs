// Drive the actual viewer against synthetic, in-memory receipts. No match data is needed.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ui = path.join(__dirname, "../src/dota_items/workflow/lane_assessment_ui");
const source = fs.readFileSync(path.join(ui, "app.js"), "utf8");
const html = fs.readFileSync(path.join(ui, "index.html"), "utf8");

class Element {
  children = [];
  listeners = {};
  attrs = {};
  textContent = "";
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; this.textContent = ""; }
  addEventListener(key, fn) { this.listeners[key] = fn; }
  setAttribute(key, value) { this.attrs[key] = value; }
  click() { if (!this.disabled) return this.listeners.click?.(); }
  scrollIntoView() {}
  text() { return [this.textContent, ...this.children.map(child => child.text())].join(" "); }
}

function boot(query = "") {
  const elements = {};
  for (const [tag, id] of html.matchAll(/<[^>]+ id="([^"]+)"[^>]*>/g)) {
    elements[id] = new Element();
    elements[id].hidden = /\bhidden\b/.test(tag);
    elements[id].disabled = /\bdisabled\b/.test(tag);
  }
  const cases = [1, 2].map(i => ({id:"wave-" + i, match:i, side:2, hero:"carry", t:20}));
  const calls = [];
  const location = new URL("http://localhost/" + query);
  const history = {replaceState(_state, _title, url) { location.href = new URL(url, location).href; }};
  const responses = {
    "/catalog.json": {cases, hero_names:{carry:"一号位"}},
    "/terrain.json": {north_up:true, bounds:{min_x:-1, max_x:1, min_y:-1, max_y:1}},
    "/summary.json": {cases:2,matches:2,goals:[],actions:[],metrics:[{label:"补刀",cases:2,scored:1,
      supported:1,contradicted:0,unknown:1,baseline_expected:true,baseline_correct:1,
      matches:2,scored_matches:1,no_prediction:0,no_observation:1,both_missing:0,
      match_accuracy:1,match_baseline_accuracy:1}]}
  };
  for (const {id} of cases) {
    const metric = {label:"补刀增加", key:"farm", expected:true, text:"当前站位更靠近兵线。"};
    const focus = {label:"关注补刀", key:"farm", text:"核查能否补刀。"};
    const assessment = {id, fingerprint:id + "-sealed", focus,
      plans:[{label:"补刀", text:"当时存在观察兵。", status:"conditional"}],claims:[metric]};
    const frame = {t:20, heroes:[], creeps:[], enemies:[{id:"opponent",status:"hidden",last:null}]};
    responses["/before/" + id + ".json"] = {id,case:{id,team:2,t:20,actor:"carry",partner:"friend",
      opponent:"opponent",frames:[frame]}, context:{},assessment};
    responses["/after/" + id + ".json"] = {id,review:{id, start:20, end:28, fingerprint:assessment.fingerprint,
      focus:{...focus, status:"unknown", action_text:"缺目标身份。"}, actions:[{label:"补刀记录",status:"unknown",text:"未知"}],
      goals:[{...metric,status:"unknown"}],checks:[{...metric,observed:null,verdict:"unknown"}]},
      observations:{target_state:{status:"dead", t:24, hp:0}}};
  }
  vm.runInNewContext(source, {
    fetch:async url => {calls.push(url); return {ok:true, json:() => responses[url]};},
    document:{getElementById:id => elements[id],createElement:() => new Element()},
    Image:class {async decode(){}}, window:{addEventListener(){}},
    URL, location, history
  });
  return {elements, calls, responses, location};
}

const flush = () => new Promise(resolve => setImmediate(resolve));

test("default opening is blind; actual actions, outcomes and comparison only load on demand", async () => {
  const {elements:e, calls} = boot();
  await flush();
  assert.deepEqual(calls, ["/catalog.json","/terrain.json","/before/wave-1.json"]);
  assert.equal(e.case.hidden, false);
  assert.equal(e.results.hidden, true);
  assert.equal(e.summary.hidden, true);
  assert.match(e.priority.text(), /关注补刀/);
  assert.match(e.plans.text(), /有条件/);
  assert.match(e.claims.text(), /会/);
  assert.match(e.sightings.text(), /视野外.*没有已见坐标/);
  assert.match(e.original.href, /18772\/\?case=wave-1$/);
  assert.doesNotMatch(html, /<textarea|<input\b/i);
  await e.reveal.click();
  assert.equal(e.results.hidden, false);
  assert.match(e.actions.text(), /补刀记录/);
  assert.match(e.checks.text(), /实况 · 未知/);
  assert.match(e.observations.text(), /0:24 · 未存活.*濒死与死亡.*具体最后一击归属未知/);
  assert.match(e["review-focus"].text(), /缺目标身份/);
  assert.equal(e.reveal.disabled, true);
  assert.equal(e.summary.hidden, true);
  await e["summary-button"].click();
  assert.equal(e.summary.hidden, false);
  assert.match(e.summary.text(), /1 \/ 1/);
  assert.match(e.summary.text(), /100\.0%/);
  await e["summary-button"].click();
  await e.next.click();
  assert.equal(e.summary.hidden, true);
  assert.equal(e.results.hidden, true);
  assert.equal(e.next.disabled, true);
  assert.deepEqual(calls.slice(3), ["/after/wave-1.json","/summary.json","/before/wave-2.json"]);
});

test("deep link pins the decision; stale responses and mismatched fingerprints never open a result", async () => {
  const {elements:e, calls, responses} = boot("?case=wave-2");
  await flush();
  assert.equal(calls.at(-1), "/before/wave-2.json");
  const after = responses["/after/wave-2.json"];
  after.review.fingerprint = "another-rule";
  await e.reveal.click();
  assert.match(e["reveal-status"].text(), /不匹配/);
  assert.equal(e.results.hidden, true);
  let complete;
  responses["/after/wave-2.json"] = new Promise(resolve => { complete = resolve; });
  const pending = e.reveal.click();
  await e.prev.click();
  after.review.fingerprint = "wave-2-sealed";
  complete(after);
  await pending;
  assert.equal(e.results.hidden, true);
  assert.equal(e.moment.value, "wave-1");
  assert.equal(e["reveal-status"].textContent, "");
  assert.ok(!calls.includes("/after/wave-1.json"));
});

// The first sentence is a rule in the published record. The rest belongs to this case.
const claims = [
  ["farm", "当前本人距观察兵不超过距这名对手，预期窗口内至少增加一个补刀。",
    "距观察兵 300，距这名对手 200。"],
  ["pressure", "本人和这名对手的距离比两秒前缩短，预期本人将在窗口内对其造成可核实的伤害。",
    "距这名对手从 未知 变为 200。"],
  ["partner_alive", "将队友过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "两秒前生命 100，当前 60，按净变化外推至窗末为 -100。"],
  ["self_alive", "将本人过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "两秒前生命 250，当前 240，按净变化外推至窗末为 200。"],
  ["separation", "队友与这名对手过去两秒的距离已经拉开，预期八秒末的距离比现在更大。",
    "队友与这名对手的可见距离从 未知 变为 110。"]
];

test("conditional rules preserve the sealed forecast, evidence, order and independent review", async () => {
  const {elements:e, responses, calls} = boot();
  const before = responses["/before/wave-1.json"];
  const after = responses["/after/wave-1.json"];
  const expected = [false, null, false, true, null];
  before.assessment.claims = claims.map(([key, rule, detail], i) =>
    ({key, label:key, expected:expected[i], text:rule + detail}));
  const answers = [true, false, true, true, null];
  after.review.checks = before.assessment.claims.map((item, i) => ({
    ...item, text:"实况依据 " + i, observed:answers[i],
    verdict: ["contradicted","unknown","contradicted","supported","unknown"][i]
  }));
  const saved = JSON.stringify([before, after]);
  await flush();
  assert.equal(e.claims.children.length, 5);
  claims.forEach(([key, rule, detail], i) => {
    const row = e.claims.children[i];
    assert.equal(row.children[0].children[0].textContent, key);
    assert.equal(row.children[0].children[1].textContent, ["不会","未作预期","不会","会","未作预期"][i]);
    assert.match(row.text(), /若.*本例依据/);
    assert.ok(row.text().includes(detail));
    assert.ok(!row.text().includes(rule));
  });
  assert.ok(!calls.some(url => url.startsWith("/after/") || url === "/summary.json"));
  await e.reveal.click();
  assert.equal(e.results.hidden, false);
  assert.match(e.checks.text(), /farm 与预期相反.*事前判断 · 不会.*实况 · 发生/);
  assert.match(e.checks.text(), /pressure 缺证.*事前判断 · 未作预期.*实况 · 本人对指定对手.*未检出可归属的正伤害/);
  assert.match(e.checks.text(), /self_alive 吻合.*事前判断 · 会.*实况 · 存活/);
  assert.match(e.checks.text(), /separation 缺证.*事前判断 · 未作预期.*实况 · 未知/);
  assert.doesNotMatch(e.checks.text(), /本例依据/);
  assert.equal(JSON.stringify([before, after]), saved);
});

test("unrecognized text and exact ties do not produce new verdicts", async () => {
  const {elements:e, responses} = boot();
  const [key, rule] = claims[0];
  const tie = "距观察兵 200，距这名对手 200。";
  responses["/before/wave-1.json"].assessment.claims = [
    {key, label:key, expected:true, text:rule + tie},
    {key:"pressure", label:"施压", expected:false, text:"有另一种已登记说明。保留原样。"}
  ];
  await flush();
  assert.match(e.claims.children[0].text(), /farm 会.*若.*本例依据.*距观察兵 200，距这名对手 200/);
  assert.match(e.claims.children[1].text(), /施压 不会 有另一种已登记说明。保留原样。/);
});

test("unknown skill visibility stays separate from visible and hidden skills", async () => {
  const {elements:e, responses} = boot();
  const spell = {name:"learned", level:1, hidden:false, cd:0, mana_cost:50};
  responses["/before/wave-1.json"].context.actor_state = {abilities:[
    {...spell,name:"missing", hidden:null}, spell, {...spell,name:"secret", hidden:true},
    {...spell,name:"unlearned",level:0}, {...spell,name:"special_bonus_hidden"}
  ]};
  await flush();
  assert.match(e.abilities.text(), /可见技能.*learned.*隐藏状态未知.*missing/);
  assert.doesNotMatch(e.abilities.text(), /secret|unlearned|special_bonus/);
});

test("a missing final counter can still leave verified increases without a named last hit", async () => {
  const {elements:e, responses} = boot();
  const src = responses["/after/wave-1.json"].observations;
  src.last_hits = null;
  src.last_hit_increases = [{from_t:20,to_t:21,increase:1}, {from_t:22,to_t:24,increase:2}];
  responses["/after/wave-2.json"].observations.last_hits = 0;
  await flush();
  await e.reveal.click();
  assert.match(e.observations.text(), /至少增加 3.*总增量未知.*0:20 至 0:21.*0:22 至 0:24.*具体最后一击归属未知/);
  await e.next.click();
  await e.reveal.click();
  assert.match(e.observations.text(), /窗口内计数增量 · 0/);
  assert.doesNotMatch(e.observations.text(), /至少增加/);
});

function endpointRecord(responses, partial) {
  const after = responses["/after/wave-1.json"];
  const {review, observations} = after;
  Object.assign(observations, {id:review.id, start:review.start, end:review.end,
    actor_state:{hero:"carry", alive:false, hp:0}, last_hits:null,
    last_hit_increases: partial ? [{from_t:20,to_t:21,increase:1}, {from_t:22,to_t:24,increase:2}] : []});
  const farm = {key:"farm", label:"本人补刀数增加",
    text:partial ? "中间可见帧至少增加 3 个补刀，窗末累计值缺失。"
      : "窗末缺少本人补刀累计值，中间帧也未能证实补刀数增加。"};
  review.actions = [{...farm,status:partial?"observed":"unknown"}];
  review.goals = [{...farm,status:partial?"met":"unknown"}];
  review.focus = {...review.goals[0],action_text:farm.text,action_status:review.actions[0].status};
  review.checks = [{...farm,expected:true,observed:partial?true:null,verdict:partial?"supported":"unknown"},
    {key:"self_alive",label:"窗末本人存活",text:"窗末可见生命状态为死亡，生命值 0。",
      expected:false,observed:false,verdict:"supported"}];
  return after;
}

for (const partial of [true,false]) {
  test("a merged endpoint flag cannot establish a death event, earlier increase="+partial, async()=>{
    const {elements:e,responses,calls} = boot();
    const after = endpointRecord(responses, partial);
    const saved = JSON.stringify(after);
    await flush();
    assert(!calls.some(url=>url.startsWith("/after/")));
    await e.reveal.click();
    for (const key of ["observations","review-focus","goals","actions","checks"]) {
      const text = e[key].text();
      assert.match(text,/窗末本人未存活.*濒死与死亡.*不采用该帧.*补刀计数.*总增量未知/);
      assert.doesNotMatch(text,/窗末累计值缺失|窗末缺少本人补刀累计值|本人已死亡|生命状态为死亡/);
      if (partial) assert.match(text,/至少增加 3/);
      else assert.doesNotMatch(text,/至少增加|增加 0/);
    }
    assert.match(e.checks.children[0].text(),partial?/吻合.*实况 · 发生/:/缺证.*实况 · 未知/);
    assert.equal(e["review-focus"].text().split("总增量未知").length,2);
    assert.match(e.observations.text(),/具体最后一击归属未知/);
    assert.equal(JSON.stringify(after),saved);
    await e.next.click();
    assert.equal(e.results.hidden,true);
    assert.equal(e["review-focus"].children.length,0);
    assert.equal(e.observations.children.length,0);
    await e.reveal.click();
    assert.doesNotMatch(e.observations.text(),/不采用该帧|至少增加/);
  });
}

test("an unknown or conflicting endpoint cannot explain why the counter is absent",async()=>{
  for (const change of [
    a=>{a.observations.actor_state.alive=null;},
    a=>{a.observations.actor_state.alive=true;},
    a=>{a.review.checks[1].observed=null;},
    a=>{a.review.checks.pop();}
  ]) {
    const {elements:e,responses} = boot();
    change(endpointRecord(responses, true));
    await flush();
    await e.reveal.click();
    for (const key of ["observations","review-focus","goals","actions","checks"]) {
      assert.match(e[key].text(),/至少增加 3.*没有可用的补刀计数.*总增量未知/);
      assert.doesNotMatch(e[key].text(),/不采用该帧|窗末本人已死亡/);
    }
  }
});

test("reject another actor, window or inconsistent intervals before showing the lower bound",async()=>{
  for (const change of [
    a=>{a.observations.actor_state.hero="friend";},
    a=>{a.observations.id="wave-2";},
    a=>{a.observations.end++;},
    a=>{a.observations.start++;},
    a=>{a.observations.last_hit_increases[1].from_t=20;},
    a=>{a.observations.last_hit_increases[1].increase=-1;},
    a=>{a.observations.last_hit_increases[1].to_t=29;},
    a=>{a.observations.last_hits=0;}
  ]) {
    const {elements:e,responses} = boot();
    change(endpointRecord(responses,true));
    await flush();
    await e.reveal.click();
    assert.equal(e.results.hidden,true);
    assert.match(e["reveal-status"].text(),/不匹配|不一致/);
  }
});

for (const [self,friend] of [[true,null],[false,true],[true,false],[false,false]]) {
  test("sealed flags control focus and cover even if historical prose changes: "+self+"/"+friend, async()=>{
    const {elements:e,responses}=boot();
    const {review,observations}=endpointRecord(responses,true);
    const stale="旧文案已变，不应显示。窗末生命状态为死亡。";
    for (const [key,role,hero,value] of [
      ["self_alive","actor","carry",self],["partner_alive","partner","friend",friend]
    ]) {
      observations[role+"_state"]={hero,alive:value,hp:value?200:0};
      review.checks=review.checks.filter(x=>x.key!==key);
      const row={key,text:stale,label:hero,observed:value,verdict:"unknown",expected:null};
      review.checks.push(row);
      review.goals.push({...row,status:value===true?"met":value===false?"missed":"unknown"});
    }
    const pair={key:"cover_goal",text:stale,label:"护住队友",status:"unknown"};
    review.goals.push(pair);
    review.focus={...(self?pair:review.goals[1]),action_status:"unknown",action_text:"意图未知。"};
    review.goals[0].text=review.actions[0].text=review.checks[0].text=stale;
    const saved=JSON.stringify(review);
    await flush();
    await e.reveal.click();
    assert.equal(e.results.hidden,false);
    for (const k of ["review-focus","goals","actions","checks"])
      assert.doesNotMatch(e[k].text(),/旧文案已变|状态为死亡|已死亡/);
    const own = self ? /窗末本人存活/ : /窗末本人未存活.*濒死与死亡/;
    const partner = friend===null ? /同路队友的生命状态无法确认/ :
      friend ? /同路队友存活/ : /同路队友未存活.*濒死与死亡/;
    for (const key of ["goals","checks"]) {
      assert.match(e[key].text(),own);
      assert.match(e[key].text(),partner);
      assert.match(e[key].text(),/至少增加 3/);
    }
    assert.match(e["review-focus"].text(),self?partner:own);
    assert.match(e["review-focus"].text(),/事件.*无法单独确认/);
    assert.equal(JSON.stringify(review),saved);
  });
}

test("zero, short and unconfirmed cooldowns differ, including the archived cover plan",async()=>{
  for (const [cd,expected] of [[0,/冷却 0 秒/],[.04,/冷却 不足 0\.1 秒，仍在冷却/],[null,/冷却 未知/],[-1,/冷却 未知/]]) {
    const {elements:e,responses}=boot();
    const b=responses["/before/wave-1.json"];
    b.context.actor_state={abilities:[{name:"medusa_gorgon_grasp",cd,level:1,hidden:false}]};
    b.assessment.plans=[{key:"cover",status:"conditional",label:"掩护",text:"冷却 0 秒"}];
    Object.assign(b.case,{target:"lane"});
    Object.assign(b.case.frames[0],{heroes:[{id:"carry",x:0,y:0},{id:"opponent",x:null,y:0}],
      creeps:[{id:"lane",x:0,y:null}]});
    await flush();
    assert.match(e.distances.text(),/距观察兵 未知.*距opponent 未知/);
    for (const k of ["plans","abilities"]) assert.match(e[k].text(),expected);
  }
});

test("no retained focal damage is distinct from no damage anywhere, including combined goals",async()=>{
  const {elements:e,responses} = boot();
  const after = endpointRecord(responses,true);
  const {review,observations} = after;
  observations.damage = [{attacker:"carry",target:"other",tick:2100,t:21,value:52}];
  const hit = {key:"pressure",label:"本人对这名敌人造成伤害",text:"完整窗口内没有检出本人对这名对手的正伤害。"};
  const order = {key:"damage_then_farm",label:"本人对这名敌人造成伤害，随后补刀数增加",
    status:"not_observed",text:"窗口内至少一项没有检出可核实的记录（本人对这名敌人造成伤害、补刀增加）。"};
  const pair = {key:"dual_goal",label:"补到兵且本人对这名敌人造成伤害",status:"missed",
    text:review.goals[0].text+hit.text};
  review.focus = {...pair,action_status:order.status,action_text:order.text+"只核对先后顺序。"};
  review.actions.push({...hit,status:"not_observed"},order);
  review.goals.push({...hit,status:"missed"},pair);
  review.checks.push({...hit,expected:true,observed:false,verdict:"contradicted"});
  const saved = JSON.stringify(after);
  await flush();
  await e.reveal.click();
  for (const element of [e["review-focus"],e.actions.children[1],e.actions.children[2],
    e.goals.children[1],e.goals.children[2],e.checks.children[2],e.observations]) {
    assert.match(element.text(),/本人对指定对手（opponent）未检出可归属的正伤害/);
    assert.doesNotMatch(element.text(),/完整窗口内|未发生|没有造成伤害/);
  }
  assert.match(e.checks.children[2].text(),/与预期相反.*事前判断 · 会/);
  assert.match(e["review-focus"].text(),/至少增加 3.*只核对先后顺序/);
  assert.match(e.observations.text(),/一号位 → other，52 伤害/);
  assert.equal(JSON.stringify(after),saved);
});

for (const observed of [true,null]) {
  test("a focal hit and an unresolved report keep their own status, observed="+observed, async()=>{
    const {elements:e,responses} = boot();
    const {review} = responses["/after/wave-1.json"];
    review.checks = [{key:"pressure",label:"施压",expected:true,observed,
      text:observed?"本人对这名对手有 1 条可归属的正伤害，共 52。":"伤害窗口或事件归属有缺口。",
      verdict:observed?"supported":"unknown"}];
    await flush();
    await e.reveal.click();
    assert.match(e.checks.text(),observed?/吻合.*52.*实况 · 发生/:/缺证.*归属有缺口.*实况 · 未知/);
    assert.doesNotMatch(e.checks.text()+e.observations.text(),/未检出可归属的正伤害/);
  });
}

test("a failed selection keeps the requested bookmark and ignores a late answer from another case", async () => {
  const {elements:e, responses, location, calls} = boot();
  await flush();
  let finish, fail;
  const old = responses["/after/wave-1.json"];
  responses["/after/wave-1.json"] = new Promise(resolve => { finish = resolve; });
  const pending = e.reveal.click();
  await flush();
  responses["/before/wave-2.json"] = new Promise((_, reject) => { fail = reject; });
  const next = e.next.click();
  await flush();
  assert.equal(location.searchParams.get("case"), "wave-2");
  assert.equal(e.case.hidden, true);
  fail(Error("读取中断"));
  await next;
  finish(old);
  await pending;
  assert.equal(location.searchParams.get("case"), e.moment.value);
  assert.equal(e.results.hidden, true);
  assert.match(e.notice.text(), /读取中断/);
  assert.ok(!calls.includes("/after/wave-2.json"));
  await e.prev.click();
  assert.equal(location.searchParams.get("case"), "wave-1");
  assert.equal(e.case.hidden, false);
  assert.equal(e.results.hidden, true);
});

test("a late decision response cannot replace the selected case or its bookmark", async () => {
  const {elements:e, responses, location} = boot();
  await flush();
  const record = responses["/before/wave-2.json"];
  let finish;
  responses["/before/wave-2.json"] = new Promise(resolve => { finish = resolve; });
  const pending = e.next.click();
  await flush();
  await e.prev.click();
  finish(record);
  await pending;
  assert.equal(e.moment.value, "wave-1");
  assert.equal(location.searchParams.get("case"), "wave-1");
  assert.match(e.original.href, /case=wave-1$/);
  assert.equal(e.results.hidden, true);
});
