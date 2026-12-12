"use strict";

const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const script = fs.readFileSync(path.join(__dirname, "../src/dota_items/workflow/carry_map_ui/chronology.js"), "utf8");
const id = "42-2-63", parent = "42-2-40";
const proof = {case: id, second:63, relation:"same_anchor"};
const context = {case:parent, second:40, relation:"in_access_window", window_second:63, window_target:"13-2"};
const sample = {case:id, second:63, relation:"same_target", tick_verified:true};

function setup(fetchBody) {
  const calls = [];
  let panel;
  const node = tag => ({
    tag, hidden:false, items:[], setAttribute() {},
    replaceChildren(...children) {this.items = children;},
    after(child){panel=child;}, before(child){panel=child;}, prepend(child){panel=child;}
  });
  const window = {location:{href:"http://localhost:18782/single/?case=42-2-63&revealed=1&world=1#target=bogus"}};
  const document = {
    getElementById:key=>key==="chronology-links"?panel:node("section"),
    querySelector:()=>node("section"), createElement:node
  };
  vm.runInNewContext(script, {window, document, URL, URLSearchParams, fetch:async path=>{
    calls.push(path);
    return {ok:true, json:()=>fetchBody(path)};
  }});
  return {
    ...window.carryChronology, calls, items:()=>panel?.items ?? [],
    links:()=>panel.items.filter(item=>item.tag==="a").map(a=>new URL(a.href)),
    hidden:()=>!panel || panel.hidden
  };
}

test("Decision review requires a reveal and then a separate retrospective request", async()=>{
  const ui=setup(path=>({layer:"single",id,rows:path==="chronology/"+id?[proof]:[proof,context]}));
  for(const v of [false,1,{},null,"true"]) await ui.show("single",id,v);
  assert.deepEqual(ui.calls,[]);
  await ui.show("single",id,true);
  assert.deepEqual(ui.calls,["chronology/"+id]);
  assert.deepEqual(ui.links().map(u=>u.pathname+u.search),["/wave/?case="+id]);
  const action=ui.items().find(i=>i.id==="chronology-context");
  action.onclick();
  await new Promise(done=>setImmediate(done));
  assert.deepEqual(ui.calls,["chronology/"+id,"chronology-context/"+id]);
  assert.deepEqual(ui.links().map(u=>u.pathname+u.search+u.hash),
    ["/wave/?case="+id,"/wave/?case="+parent,"/window/?case="+parent+"#second=63&target=13-2"]);
  ui.clear();
  action.onclick();
  assert.equal(ui.calls.length,2);
  assert.ok(ui.hidden());
});

test("Equal case keys can belong to different books", async()=>{
  const ui=setup(()=>({layer:"wave",id,rows:[proof]}));
  await ui.show("wave",id,false);
  assert.equal(ui.calls.length,0);
  await ui.show("wave",id,true);
  await ui.show("wave",id,true);
  assert.equal(ui.calls.length,1);
  assert.equal(ui.links()[0].href,"http://localhost:18782/single/?case="+id);
});

for(const layer of ["window","arrival"]) test(layer+" requires the exact target at this sample", async()=>{
  const ui=setup(()=>({layer,id:parent,second:63,target:"13-2",rows:[sample]}));
  for (const args of [[true,63,null],[false,63,"13-2"],[true,63,""],[true,"63","13-2"]])
    await ui.show(layer,parent,...args);
  assert.deepEqual(ui.calls,[]);
  await ui.show(layer,parent,true,63,"13-2");
  assert.deepEqual(ui.calls,["chronology/"+parent+"/63/13-2"]);
  assert.equal(ui.links()[0].href,"http://localhost:18782/single/?case="+id);
  await ui.show(layer,parent,true,63,"13-3");
  assert.equal(ui.links().length,0);
  assert.match(ui.items()[0].textContent,/无法核对/);
});

test("Failure is distinct from no matching decision, and retry keeps the same source", async()=>{
  let tries=0;
  const ui=setup(()=>{
    if (!tries++) throw Error("incomplete");
    return {layer:"single",id,rows:[]};
  });
  await ui.show("single",id,true);
  assert.match(ui.items()[0].textContent,/无法核对/);
  ui.items()[1].onclick();
  await new Promise(done=>setImmediate(done));
  assert.match(ui.items()[0].textContent,/未核对到/);
  assert.deepEqual(ui.calls,["chronology/"+id,"chronology/"+id]);
});

test("Only the active decision owns the results when requests finish out of order", async()=>{
  let finish;
  const late=new Promise(resolve=>{finish=resolve;});
  const ui=setup(path=>path==="chronology/"+id?late:{layer:"single",id:parent,rows:[]});
  const pending=ui.show("single",id,true);
  await ui.show("single",parent,true);
  finish({layer:"single",id,rows:[proof]});
  await pending;
  assert.deepEqual(ui.links(),[]);
  assert.match(ui.items()[0].textContent,/未核对到/);
});

test("Reject malformed responses before showing any partial result", async()=>{
  for (const changed of [{id:parent},{layer:"window"},{rows:null},{rows:[proof,context]},
      {rows:[proof,{...proof,case:"82-2-63"}]},{rows:[{...proof,case:"42-3-63"}]},
      {rows:[{...proof,second:64}]},{rows:[{...proof,window_target:"3-1"}]}]) {
    const ui=setup(()=>({layer:"single",id,rows:[proof],...changed}));
    await ui.show("single",id,true);
    assert.deepEqual(ui.links(),[]);
    assert.match(ui.items()[0].textContent,/无法核对/);
  }
});

test("Retrospective and retry actions retain keyboard focus without stealing it on completion", async()=>{
  for (const focused of [true, false]) {
    const body = {}, document = {activeElement:body}, moves = [], calls = [];
    let panel, finish;
    document.getElementById = key=>key==="chronology-links"?panel:{prepend(child){panel=child;}};
    document.createElement = tag=>({
      tag, items:[], setAttribute() {},
      focus(options) {
        if (tag==="nav") moves.push(options?.preventScroll);
        document.activeElement = this;
      },
      replaceChildren(...children) {
        if (this.items.includes(document.activeElement)) document.activeElement = body;
        this.items = children;
      }
    });
    const window = {location:{href:"http://localhost/single/?case="+id}};
    vm.runInNewContext(script, {window, document, URL, URLSearchParams, fetch:path=>{
      calls.push(path);
      if (path==="chronology/"+id) return {ok:true, json:()=>({layer:"single",id,rows:[]})};
      return new Promise(resolve=>{finish=resolve;});
    }});
    const other = document.createElement("select");
    other.focus();
    await window.carryChronology.show("single",id,true);
    assert.equal(document.activeElement,other);
    assert.deepEqual(calls,["chronology/"+id]);
    const button = panel.items.find(item=>item.id==="chronology-context");
    if (focused) button.focus();
    button.onclick();
    assert.equal(document.activeElement,focused?panel:other);
    assert.equal(panel.tabIndex,-1);
    finish({ok:false});
    await new Promise(done=>setImmediate(done));
    assert.equal(document.activeElement,focused?panel:other);
    const retry = panel.items.find(item=>item.tag==="button");
    if (focused) retry.focus();
    retry.onclick();
    assert.equal(document.activeElement,focused?panel:other);
    other.focus();
    finish({ok:true, json:()=>({layer:"single",id,rows:[context]})});
    await new Promise(done=>setImmediate(done));
    assert.equal(document.activeElement,other);
    assert.deepEqual(moves,focused?[true,true]:[]);
    assert.deepEqual(calls,["chronology/"+id,"chronology-context/"+id,"chronology-context/"+id]);
    assert.equal(panel.items.filter(item=>item.tag==="a").length,2);
  }
});
