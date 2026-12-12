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

function start(integrated) {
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
      carryChronology:integrated?{
        clear(){lifecycle.push("reset");}, show(...args){lifecycle.push(args);}
      }:undefined,carryMaps:integrated ? {asset:p=>"."+p} : undefined},
    document:{getElementById,createElement:()=>new Element()},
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
