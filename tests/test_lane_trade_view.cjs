// Exercise the blind/reveal boundary with synthetic data only.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dir = path.join(__dirname, "../src/dota_items/workflow/lane_trade_ui");
const source = fs.readFileSync(path.join(dir, "lane.js"), "utf8");
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");

function boot() {
  class Element {
    constructor() {
      this.children = []; this.attrs = {}; this.listeners = {}; this.style = {};
      this.hidden = false; this.value = ""; this.textContent = "";
    }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; this.textContent = ""; }
    addEventListener(name, fn) { this.listeners[name] = fn; }
    setAttribute(k, v) { this.attrs[k] = v; }
    click() { if (!this.disabled) return this.listeners.click?.(); }
  }
  const elements = Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], new Element()]));
  const document = {getElementById: id => elements[id], createElement: () => new Element(), querySelector: () => new Element()};
  const calls = [], cases = [1,2].map(i => ({id:"wave"+i, match:i, t:40, hero:"actor", side:2}));
  const frame = t => ({t, heroes:[], creeps:[], enemies:[{id:"enemy",status:"hidden",last:{x:1,y:1,t:4}}]});
  const payloads = {
    "catalog.json":{cases, hero_names:{actor:"我方英雄",enemy:"敌方英雄"}},
    "terrain.json":{bounds:{min_x:-2,max_x:2,min_y:-2,max_y:2}},
  };
  for (const item of cases) {
    payloads["case/"+item.id+".json"] = {id:item.id,t:40,team:2,lane:"bot",actor:"actor",partner:"support",actor_lh:5,partner_lh:2,frames:[frame(10),frame(40)]};
    payloads["reveal/"+item.id+".json"] = {id:item.id,start:40,end:48,last_hits:null,damage:[],damage_uncertain:0,damage_window_known:false};
  }
  const location = new URL("http://localhost/");
  vm.runInNewContext(source, {document, window:{}, location, history:{replaceState(){}}, URL, URLSearchParams,
    ResizeObserver:class {observe(){}}, Image:class {async decode(){}},
    fetch:async url => { calls.push(url); return {ok:true,json:async () => payloads[url]}; },
  });
  return {elements,calls,payloads};
}
const flush = () => new Promise(resolve => setImmediate(resolve));
const content = node => [node.textContent, ...node.children.map(content)].join(" ");

test("legacy creep evidence cannot distinguish dying from a confirmed death", async () => {
  const {elements:e,payloads}=boot();
  payloads["reveal/wave1.json"].target_state={status:"dead",t:43,hp:null};
  await flush();
  await e.lock.click();
  assert.match(content(e.observed),/未存活.*合并了濒死与死亡.*归属仍待核实/);
  assert.doesNotMatch(content(e.observed),/确认死亡/);
});

test("frames, navigation and oral judgement keep post-decision data behind the lock", async () => {
  const {elements:e,calls} = boot(); await flush();
  assert.deepEqual(calls, ["catalog.json","terrain.json","case/wave1.json"]);
  assert.equal(e.case.hidden, false);
  assert.equal(e.observed.hidden, true);
  assert.match(e.time.textContent,/决策秒/);
  e.back.click();
  assert.match(e.time.textContent,/此前 30 秒/);
  assert.match(content(e.enemies),/6 秒前/);
  await e.next.click();
  assert.equal(calls.at(-1),"case/wave2.json");
  assert.equal(e.answer.value,"");
  await e.lock.click();
  assert.equal(calls.at(-1),"reveal/wave2.json");
  assert.equal(e.answer.readOnly,true);
  assert.match(content(e.observed),/补刀计数变化未知/);
  assert.match(content(e.observed),/伤害记录覆盖未知/);
  await e.prev.click();
  assert.equal(e.observed.hidden,true);
  assert.equal(e.answer.readOnly,false);
  assert.ok(!calls.includes("reveal/wave1.json"));
});

test("cross-case reveal is rejected; switching while a reveal is pending never exposes it on another case", async () => {
  const {elements:e,payloads} = boot(); await flush();
  payloads["reveal/wave1.json"].id = "unrelated";
  await e.lock.click();
  assert.match(content(e.observed),/片段时刻不符/);
  let resolve;
  payloads["reveal/wave1.json"] = new Promise(done => {resolve = done;});
  const pending = e.lock.click();
  await e.next.click();
  resolve({id:"wave1",start:40,end:48,last_hits:1,damage:[]});
  await pending;
  assert.equal(e.observed.hidden,true);
  assert.equal(e.answer.readOnly,false);
});
