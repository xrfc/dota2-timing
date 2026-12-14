"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const script = fs.readFileSync(path.join(__dirname,"../src/dota_items/workflow/lane_assessment_ui/app.js"),"utf8");

class Element {
  children = [];
  handlers = {};
  append(...nodes) { this.children.push(...nodes); }
  after(node) { this.next=node; }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute() {}
  scrollIntoView() {}
  addEventListener(name, listener) { this.handlers[name] = listener; }
}

function start(integrated, {missingLinks = false} = {}) {
  const calls = [], dom = {}, lifecycle=[], handlers={};
  const getElementById = id => dom[id] ??= new Element();
  const base = integrated ? "/single/" : "/";
  const location = new URL("http://localhost:18782"+base);
  const cases = [40,71].map(t => ({id:"9001-2-"+t,hero:"carry",match:9001,t,side:2}));
  const responses = {
    [base+"example"]:{case:"9001-2-71"},
    [base+"catalog.json"]:{cases,hero_names:{carry:"本人"}},
    [base+"summary.json"]:{cases:2,matches:1,metrics:[],goals:[],actions:[]},
    [base+"terrain.json"]:{north_up:true,bounds:{}}
  };
  for (const {id,t} of cases) {
    const focus = {key:"farm",label:"补刀",text:"观察兵"};
    const fingerprint = id+"-sealed";
    const frame = {t,heroes:[],creeps:[],enemies:[]};
    responses[base+"before/"+id+".json"] = {
      id,case:{id,t,team:2,lane:"bot",actor:"carry",partner:"friend",frames:[frame]},
      context:{}, assessment:{id,fingerprint,focus,claims:[],plans:[]}
    };
    responses[base+"after/"+id+".json"] = {
      id,review:{id,start:t,end:t+8,fingerprint,focus:{...focus,action_text:"缺证"},
        checks:[],goals:[],actions:[]},observations:{}
    };
  }
  vm.runInNewContext(script,{
    window:{addEventListener(type,fn){handlers[type]=fn;},
      carryChronology:integrated && !missingLinks ? {
        clear(){lifecycle.push("reset");}, show(...args){lifecycle.push(args);}
      }:undefined,carryMaps:integrated ? {asset:p=>"."+p} : undefined},
    document:{getElementById,createElement:()=>new Element(),
      documentElement:{dataset:integrated ? {chronology:"1"} : {}}},
    Image:class {set src(v){calls.push(new URL(v,location).pathname);} async decode(){}},
    async fetch(url){
      const p=new URL(url,location).pathname;
      calls.push(p);
      return {ok:Object.hasOwn(responses,p),json:()=>responses[p]};
    },
    URL,location,history:{replaceState(_state,_title,url){location.href=url.href;}}
  });
  async function traverse(url,both=true) {
    location.href=url;
    handlers.popstate?.({state:null});
    if (both) handlers.hashchange?.({});
    await new Promise(resolve=>setImmediate(resolve));
  }
  return {calls,dom,location,base,lifecycle,responses,traverse};
}

for (const integrated of [false,true]) {
  test("case selector and reveal with "+(integrated ? "integrated prefix" : "standalone root"), async()=>{
    const {calls,dom,location,base,lifecycle}=start(integrated);
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(calls,["terrain.png","catalog.json","terrain.json","before/9001-2-40.json"].map(x=>base+x));
    assert.equal(dom.moment.children.length,2);
    assert.equal(Boolean(dom.nav.next),integrated);
    assert.equal(dom.case.hidden,false);
    dom.moment.value="9001-2-71";
    await dom.moment.handlers.change();
    assert.equal(location.pathname,base);
    assert.equal(location.search,"?case=9001-2-71");
    assert.equal(calls.at(-1),base+"before/9001-2-71.json");
    assert.equal(calls.length,5);
    assert.equal(dom.results.hidden,true);
    assert.equal(dom["summary-button"].disabled,integrated);
    if (integrated) {
      await dom["summary-button"].handlers.click();
      assert.equal(calls.length,5);
    }
    await dom.reveal.handlers.click();
    assert.equal(calls.at(-1),base+"after/9001-2-71.json");
    assert.equal(dom.results.hidden,false);
    assert.equal(dom["summary-button"].disabled,false);
    assert.deepEqual(lifecycle,integrated?["reset","reset",["single","9001-2-71",true]]:[]);
    await dom.prev.handlers.click();
    if (integrated) {
      assert.equal(lifecycle.at(-1),"reset");
      assert.ok(dom["summary-button"].disabled && dom.summary.hidden);
    }
  });
}

test("revealed summary renders and is hidden on changing decisions", async () => {
  const {dom,calls,base} = start(true);
  await new Promise(resolve=>setImmediate(resolve));
  await dom.reveal.handlers.click();
  await dom["summary-button"].handlers.click();
  assert.equal(calls.at(-1),base+"summary.json");
  assert.equal(dom.summary.hidden,false);
  assert.match(dom.summary.children[0].textContent,/自动判断核验 · 2 例/);
  await dom.next.handlers.click();
  assert.equal(dom.summary.hidden,true);
  assert.equal(dom["summary-button"].disabled,true);
  await dom.reveal.handlers.click();
  await dom["summary-button"].handlers.click();
  assert.equal(dom.summary.hidden,false);
  assert.equal(calls.filter(p=>p.endsWith("summary.json")).length,1);
});

test("a summary that arrives after navigation cannot display or unlock itself", async () => {
  const {dom,base,responses} = start(true);
  await new Promise(resolve=>setImmediate(resolve));
  await dom.reveal.handlers.click();
  let resolve;
  const saved = responses[base+"summary.json"];
  responses[base+"summary.json"] = new Promise(done=>{resolve=done;});
  const request=dom["summary-button"].handlers.click();
  await dom.next.handlers.click();
  resolve(saved);
  await request;
  assert.equal(dom.summary.hidden,true);
  assert.equal(dom["summary-button"].disabled,true);
  assert.equal(dom.summary.children.length,0);
});

test("voluntary example selection opens only the decision and clears a previous reveal", async () => {
  const {calls,base,dom,location} = start(true);
  await new Promise(resolve=>setImmediate(resolve));
  const [button,info,status] = dom.nav.next.children;
  assert.match(button.textContent,/事后选例/);
  assert.match(info.textContent,/未必覆盖/);
  assert.equal(calls.includes(base+"example"),false);
  for (let n=0;n<2;n++) {
    await dom.reveal.handlers.click();
    await dom["summary-button"].handlers.click();
    assert.equal(dom.summary.hidden,false);
    const before=calls.length;
    await button.handlers.click();
    assert.deepEqual(calls.slice(before),[base+"example",base+"before/9001-2-71.json"]);
    assert.match(status.textContent,/已选示例/);
    assert.ok(dom.results.hidden && dom.summary.hidden && dom["summary-button"].disabled);
    assert.equal(location.search,"?case=9001-2-71");
    assert.equal(button.disabled,false);
  }
  await dom.prev.handlers.click();
  assert.equal(status.textContent,"");
});

for (const response of [null,{}, {case:"9001-2-9"}, {case:"9001-2-71",verdict:true}]) {
  test("invalid example leaves the displayed decision intact and permits retry: "+JSON.stringify(response), async () => {
    const {calls,base,dom,location,responses} = start(true);
    await new Promise(resolve=>setImmediate(resolve));
    const [button,,status] = dom.nav.next.children;
    const saved = responses[base+"example"];
    if (response) responses[base+"example"]=response;
    else delete responses[base+"example"];
    await button.handlers.click();
    assert.equal(location.search,"?case=9001-2-40");
    assert.equal(calls.at(-1),base+"example");
    assert.ok(!button.disabled && !dom.case.hidden);
    assert.match(status.textContent,/可重试/);
    responses[base+"example"]=saved;
    await button.handlers.click();
    assert.equal(location.search,"?case=9001-2-71");
  });
}

for (const action of ["next","reveal"]) {
  test("newer "+action+" wins over an example still being resolved", async () => {
    const {calls,base,dom,responses} = start(true);
    await new Promise(resolve=>setImmediate(resolve));
    const [button,,status] = dom.nav.next.children;
    let resolve;
    responses[base+"example"]=new Promise(done=>{resolve=done;});
    const pending=button.handlers.click();
    assert.ok(button.disabled);
    await dom[action].handlers.click();
    const count=calls.length;
    resolve({case:action==="next"?"9001-2-40":"9001-2-71"});
    await pending;
    assert.equal(calls.length,count);
    assert.equal(dom.results.hidden,action==="next");
    assert.equal(status.textContent,"");
    assert.equal(button.disabled,false);
  });
}

for (const integrated of [false,true]) {
  test("history selects a decision blind, #map alone preserves the reveal (integrated="+integrated+")", async()=>{
    const {calls,base,dom,location,lifecycle,traverse}=start(integrated);
    await new Promise(resolve=>setImmediate(resolve));
    const first=location.href;
    await dom.reveal.handlers.click();
    const shown=calls.length;
    await traverse(first+"#map");
    assert.equal(calls.length,shown);
    assert.equal(dom.results.hidden,false);
    await dom.next.handlers.click();
    const second=location.href;
    await dom.reveal.handlers.click();
    assert.equal(dom.results.hidden,false);
    const count=calls.length;
    await traverse(first);
    assert.equal(dom.moment.value,"9001-2-40");
    assert.equal(dom.results.hidden,true);
    if (integrated) {
      assert.equal(lifecycle.at(-1),"reset");
      assert.ok(dom["summary-button"].disabled && dom.summary.hidden);
    }
    await traverse(second,false);
    assert.equal(dom.moment.value,"9001-2-71");
    assert.equal(dom.results.hidden,true);
    assert.deepEqual(calls.slice(count),[base+"before/9001-2-40.json",base+"before/9001-2-71.json"]);
  });
}

test("history invalidates an unfinished reveal even when returning to that decision", async()=>{
  const {calls,base,dom,location,lifecycle,responses,traverse}=start(true);
  await new Promise(resolve=>setImmediate(resolve));
  const first=location.href;
  await traverse(first+"#map");
  await dom.next.handlers.click();
  const second=location.href;
  const route=base+"after/9001-2-71.json", record=responses[route];
  let finish;
  responses[route]=new Promise(resolve=>{finish=resolve;});
  const pending=dom.reveal.handlers.click();
  const count=calls.length;
  await traverse(first);
  await traverse(second);
  finish(record);
  await pending;
  assert.deepEqual(calls.slice(count),[base+"before/9001-2-40.json",base+"before/9001-2-71.json"]);
  assert.equal(dom.moment.value,"9001-2-71");
  assert.equal(dom.results.hidden,true);
  assert.equal(dom.reveal.disabled,false);
  assert.equal(lifecycle.at(-1),"reset");
});

function distanceText(el) {
  return [el.textContent, ...el.children.map(distanceText)].filter(Boolean).join(" ");
}

function distanceCase(integrated, expected, observed) {
  const ui = start(integrated), {base,responses} = ui;
  const before = responses[base+"before/9001-2-40.json"], after = responses[base+"after/9001-2-40.json"];
  const [farm,pressure,separation] = expected;
  const point = (id,x,y) => ({id,x,y});
  Object.assign(before.case, {target:"13-2", opponent:"foe"});
  const equal = farm === true;
  Object.assign(before.case.frames[0], {
    heroes:[point("carry",0,0),point("foe",0,400),point("friend",300,400)],
    creeps:[point("13-2",400,equal ? 0 : 16)]
  });
  before.assessment.claims = [
    {key:"farm", label:"补刀", expected:farm,
      text:"当前本人距观察兵不超过距这名对手，预期窗口内至少增加一个补刀。距观察兵 400，距这名对手 400。"},
    {key:"pressure", label:"施压", expected:pressure,
      text:"本人和这名对手的距离比两秒前缩短，预期本人将在窗口内对其造成可核实的伤害。距这名对手从 400 变为 400。"},
    {key:"separation", label:"拉开", expected:separation,
      text:"队友与这名对手过去两秒的距离已经拉开，预期八秒末的距离比现在更大。队友与这名对手的可见距离从 300 变为 300。"}
  ];
  const text = "决策秒距离 300，窗末距离 300。";
  after.review.checks = [{key:"separation",label:"拉开",expected:separation,observed,text,
    verdict:observed===null || separation===null ? "unknown" : observed===separation ? "supported" : "contradicted"}];
  after.review.goals = [{key:"cover_goal",label:"掩护",text:"队友存活。"+text}];
  Object.assign(after.review.focus,after.review.goals[0]);
  Object.assign(after.observations,{gap_start:300,gap_end:observed ? 300.2 : 300});
  return {...ui,before,after};
}

for (const integrated of [false,true]) {
  test("tied displayed distances use the sealed comparison for each phase, integrated="+integrated,async()=>{
    const {dom,calls,base,before,after} = distanceCase(integrated,[false,true,true],false);
    const sealed = JSON.stringify([before,after]);
    await new Promise(done=>setImmediate(done));
    const claims = distanceText(dom.claims);
    assert.match(claims,/补刀 不会.*距观察兵 400，距这名对手 400。取整前，焦点对手比观察兵更近/);
    assert.match(claims,/施压 会.*从 400 变为 400。取整前，过去两秒本人与焦点对手的距离缩短/);
    assert.match(claims,/拉开 会.*从 300 变为 300。取整前，过去两秒队友与焦点对手的距离增大/);
    assert.match(dom.distances.textContent,/取整前，焦点对手比观察兵更近/);
    assert.doesNotMatch(claims,/窗末距离不超过/);
    assert.ok(dom.results.hidden && !calls.some(p=>p.includes("/after/")));
    const count = calls.length;
    await dom.reveal.handlers.click();
    assert.deepEqual(calls.slice(count),[base+"after/9001-2-40.json"]);
    for (const id of ["checks","goals","review-focus","observations"])
      assert.match(distanceText(dom[id]),/取整前，窗末距离不超过决策秒距离/);
    assert.match(distanceText(dom.checks),/与预期相反.*实况 · 未发生/);
    assert.equal(distanceText(dom.claims),claims);
    assert.equal(JSON.stringify([before,after]),sealed);
  });
}

test("exact ties never imply strict movement, and a later increase is independent", async()=>{
  const {dom} = distanceCase(true,[true,false,false],true);
  await new Promise(done=>setImmediate(done));
  assert.match(distanceText(dom.claims),/更近或同距.*未缩短.*未增大/);
  await dom.reveal.handlers.click();
  assert.match(distanceText(dom.checks),/取整前，窗末距离大于决策秒距离.*实况 · 发生/);
});

test("a known endpoint never fills a missing predecision comparison",async()=>{
  const {dom} = distanceCase(true,[false,true,null],true);
  await new Promise(done=>setImmediate(done));
  const initial = distanceText(dom.claims.children[2]);
  assert.match(initial,/未作预期/);
  assert.doesNotMatch(initial,/取整前/);
  await dom.reveal.handlers.click();
  assert.equal(distanceText(dom.claims.children[2]),initial);
  assert.match(distanceText(dom.checks),/取整前，窗末距离大于决策秒距离.*未作预期.*实况 · 发生/);
});

test("no relation is invented for missing comparisons or visibly different values",async()=>{
  const {dom,before} = distanceCase(true,[null,null,null],null);
  before.assessment.claims[1].text = before.assessment.claims[1].text.replace("从 400","从 未知");
  await new Promise(done=>setImmediate(done));
  assert.doesNotMatch(distanceText(dom.claims)+dom.distances.textContent,/取整前/);
  assert.match(distanceText(dom.claims),/未作预期.*从 未知/);
  await dom.reveal.handlers.click();
  assert.match(distanceText(dom.checks),/实况 · 未知/);
  assert.doesNotMatch(distanceText(dom.checks)+distanceText(dom.observations),/取整前/);

  const other = distanceCase(false,[false,true,true],true);
  const [farm,pressure,gap] = other.before.assessment.claims;
  farm.text = farm.text.replace("距观察兵 400","距观察兵 410");
  pressure.text = pressure.text.replace("从 400","从 410");
  gap.text = gap.text.replace("从 300","从 290");
  other.before.case.frames[0].creeps[0].x = 410;
  other.after.review.checks[0].text = "决策秒距离 300，窗末距离 301。";
  other.after.review.focus.text = other.after.review.goals[0].text = other.after.review.checks[0].text;
  other.after.observations.gap_end=301;
  await new Promise(done=>setImmediate(done));
  await other.dom.reveal.handlers.click();
  for (const id of ["claims","distances","checks","goals","review-focus","observations"])
    assert.doesNotMatch(distanceText(other.dom[id]),/取整前/);
});

test("four-book page without chronology still needs a valid reveal to see totals", async () => {
  const {dom, calls, base, responses} = start(true, {missingLinks:true});
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(dom.nav.next.textContent, /跨图关联未加载/);
  const key = base+"after/9001-2-40.json";
  const packet = responses[key];
  const button = dom["summary-button"];
  delete responses[key];
  await dom.reveal.handlers.click();
  assert.equal(dom.results.hidden,true);
  assert.equal(button.disabled,true);
  await button.handlers.click();
  assert.equal(calls.includes(base+"summary.json"),false);
  responses[key] = packet;
  await dom.reveal.handlers.click();
  assert.equal(dom.results.hidden,false);
  assert.equal(button.disabled,false);
  await button.handlers.click();
  assert.equal(dom.summary.hidden,false);
  assert.match(dom.summary.children[0].textContent,/自动判断核验/);
  await dom.next.handlers.click();
  assert.ok(dom.results.hidden && dom.summary.hidden && button.disabled);
  await dom.reveal.handlers.click();
  await button.handlers.click();
  assert.equal(dom.summary.hidden,false);
  assert.equal(calls.filter(p=>p===base+"summary.json").length,1);
});

for (const failed of [false,true]) {
  test("missing chronology ignores late summary "+(failed?"errors":"data"), async () => {
    const {dom,base,responses} = start(true, {missingLinks:true});
    await new Promise(resolve=>setImmediate(resolve));
    await dom.reveal.handlers.click();
    const key = base+"summary.json", saved = responses[key];
    let end;
    responses[key] = new Promise((resolve,reject)=>{
      end = () => failed ? reject(new Error("旧例汇总失败")) : resolve(saved);
    });
    const pending = dom["summary-button"].handlers.click();
    await dom.next.handlers.click();
    end();
    await pending;
    assert.equal(dom.summary.hidden,true);
    assert.equal(dom.summary.children.length,0);
    assert.equal(dom["summary-button"].disabled,true);
  });
}

test("ambiguous or absent catalog entries forget a revealed decision and allow valid history",async()=>{
  const {dom,location,traverse,calls}=start(true);
  await new Promise(done=>setImmediate(done));
  const original=location.href;
  for (const query of ["?case=9001-2-40&case=9001-2-71","?case=missing"]) {
    await dom.reveal.handlers.click();
    const n=calls.length;
    await traverse(new URL(query,location));
    assert(dom.case.hidden && dom.results.hidden);
    assert.equal(calls.length,n);
    await traverse(original);
    assert(!dom.case.hidden && dom.results.hidden);
  }
});
