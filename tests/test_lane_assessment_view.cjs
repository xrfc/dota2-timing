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
    URL, location:new URL("http://localhost/" + query), history:{replaceState(){}}
  });
  return {elements, calls, responses};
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
  assert.match(e.observations.text(), /0:24 · 已记录死亡.*具体最后一击归属未知/);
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
