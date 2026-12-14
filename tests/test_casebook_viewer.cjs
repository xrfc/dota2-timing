"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ui = path.resolve(__dirname, "../src/dota_items/workflow/review_casebook_ui");
const html = readFileSync(path.join(ui,"index.html"),"utf8");
const script = readFileSync(path.join(ui,"viewer.js"),"utf8");
const first = "a".repeat(64), next = "b".repeat(64);
const flush = () => new Promise(resolve => setImmediate(resolve));

class Element {
  children = [];
  listeners = {};
  hidden = false;
  disabled = false;
  textContent = "";
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(type, f) { this.listeners[type] = f; }
  click() { if (!this.disabled) return this.listeners.click(); }
  get text() { return [this.textContent,...this.children.map(e=>e.text)].join(" "); }
}
function fields(seconds, status) {
  return ["income_creep","income_neutral","risk_death"].map(task => {
    const missing = status === "truncated" || (task === "risk_death" && status !== "available");
    return {task:task+"_"+seconds, value:missing ? null : task==="income_creep" ? seconds : 0,
      missing_reason:missing ? status : null};
  });
}
async function page({
  id=first, reason="ambiguous_geometry", twenty="available", thirty="available",
  homepage=false, start=first, requested=id, malformed, waitFor, navigate, render, enemies
}={}) {
  const e = {}, calls=[], destinations=[];
  for (const [tag,key] of html.matchAll(/<[^>]* id="([^"]+)"[^>]*>/g)) {
    e[key] = Object.assign(new Element(), {hidden:/\bhidden\b/.test(tag)});
  }
  const clips = [first,next].map((clip_id,k)=>({clip_id,t:900+120*k,hero_label:"合成英雄"}));
  const c = clips.find(r=>r.clip_id===id);
  const decision_key = {t:c.t,hero:"test"};
  const identity = {clip_id:id,decision_key:{...decision_key,match:1},build:6999,patch:"7.42a",
    protocol_sha256:"d".repeat(64),input_sha256:"e".repeat(64)};
  const responses = {
    "viewer-catalog.json": {matches:[{match:1,clips}],start},
    case:{...c,match:1,decision_key,reasons:[],conditions:[],model_readings:[],headline:"举例",
      decision_map:{t:c.t,points:[]},conditional_plans:{plans:[{action:"stay_lane",prerequisites:[]}] }},
    action:{...identity,schema:"review-study-after-action/1",window_seconds:[0,6],
      action:reason===null?"stay_lane":null,missing_reason:reason},
    outcome:{...identity,schema:"review-study-after-outcome/1",window_seconds:[0,30],unchosen_outcomes:"unknown",
      observations:[...fields(20,twenty),...fields(30,thirty)]}
  };
  const events = {};
  let reloads = 0;
  const window = {casebookLaneContext:()=>({}),renderDecisionMap:render || (async()=>{}),
    addEventListener(name, handler){events[name] = handler;}};
  if (enemies) installMap(window, e, calls, responses.case, enemies);

  vm.runInNewContext(script,{
    URLSearchParams,window,Error,
    location:{search:homepage?"":"?clip="+requested,assign(url){
      destinations.push(url);
      if (navigate) navigate();
    },reload(){reloads++;}},
    document:{getElementById:key=>e[key],createElement:()=>new Element()},
    fetch:async route=>{
      const layer = route.split("/")[1];
      calls.push(layer);
      if (layer!=="viewer-catalog.json") assert.equal(route,"/"+layer+"/"+id+".json");
      return {ok:true,json:async()=>{
        if (waitFor && layer==="case") await waitFor;
        if (malformed===layer) throw new SyntaxError("非法响应，包含不应展示的片段");
        return responses[layer];
      }};
    }
  });
  await flush();
  if (requested===id && !waitFor && !render && malformed!=="case") assert.equal(e.case.hidden,false);
  return {e,calls,destinations,responses,events,reloads:()=>reloads};
}

// Use both shared scripts to build the actual labels with the article still hidden.
function installMap(window, e, calls, clip, enemies) {
  const t = clip.decision_key.t, observer_team = "radiant";
  const contacts = enemies.map(([visibility,life,age], i)=>({
    hero:"opponent"+i,hero_label:"对手"+i,visibility,life,
    last_seen:{x:i,y:10,t:t-age,age_seconds:age}
  }));
  clip.enemy_contacts = {t,observer_team,window_start:0,enemies:contacts};
  clip.decision_map = {t,observer_team,points:[
    {kind:"self",hero:"test",x:0,y:0},
    ...contacts.filter(p=>p.last_seen.age_seconds===0).map(({hero,hero_label,last_seen})=>
      ({kind:"enemy",hero,hero_label,x:last_seen.x,y:last_seen.y}))
  ]};
  clip.tower_context = {nearest_lane:"top",wave_lane:"top",towers:
    ["top","mid","bot"].map((lane,i)=>({
      lane,state:["standing","destroyed","unknown"][i],x:700+i*2000,y:0,
      hero_distance:700+i*2000,wave_distance:690+i*2000
    }))};
  const terrain = {north_up:true,bounds:{min_x:-5000,min_y:-5000,max_x:5000,max_y:5000},
    caption:"底图按 7.42a 同图地形绘制。浅线为兵线路径，空心菱形为营地刷新点，方块为塔与基地。"+
      "树木和建筑按初始位置绘制，营地库存、树木及建筑当秒状态未核实。"};
  const nodes = [];
  const make = tag=>{
    const item = Object.assign(new Element(),{tag,dataset:{},clientWidth:0,
      setAttribute(){},after(){},getContext(){return {};}});
    nodes.push(item);
    return item;
  };
  e["pressure-read"].parentElement = make("section");
  const document = {
    createElement:make, createTextNode:text=>Object.assign(make("text"),{textContent:text}),
    getElementById:key=>e[key],
    querySelector:selector=>{
      assert.equal(selector,"#case .intro");
      return {after(section){
        e[section.id] = section;
        section.querySelectorAll = s=>{
          assert.equal(s,".dm-side h3");
          return nodes.find(n=>n.className==="dm-side").children.map(n=>n.children[0]);
        };
        section.querySelector = s=>nodes.find(n=>"."+n.className===s);
      }};
    }
  };
  const context = {window,document,Image:class{async decode(){}},ResizeObserver:class{observe(){}},
    fetch:async route=>{
      assert.equal(route,"/terrain.json");
      calls.push("terrain.json");
      return {ok:true,json:async()=>terrain};
    }};
  for (const name of ["../review_player_ui/map.js","lane-context.js"]) {
    vm.runInNewContext(readFileSync(path.join(ui,name),"utf8"),context);
  }
}

test("visible enemies with unknown life stay in the summary but not the live map roster",async()=>{
  const {e,calls}=await page({enemies:[
    ["visible","alive",0],["visible","unknown",5],["visible","unknown",3],
    ["hidden","unknown",10],["visible","dead",7]
  ]});
  assert.deepEqual(calls,["viewer-catalog.json","case","terrain.json"]);
  assert.match(e["pressure-read"].text,/定位 1 名存活敌人，1 人未露头，1 人已确认阵亡，另有 2 人可见，生死未知。/);
  assert.match(e["pressure-read"].text,/已靠近敌方上路一塔/);
  assert.equal(e["enemy-contacts"].text.match(/可见，生死未知/g).length,2);
  assert.match(e.situation.text,/能定位的存活敌方英雄有对手0。/);
  assert.match(e["contact-window"].text,/能定位的存活记录.*玩家是否注意到/);
  assert.match(e.estimates.text,/最近队友距离时没有要求可见.*死亡状态/);
  const map=e["decision-map"];
  const headings=map.querySelectorAll(".dm-side h3").map(n=>n.text);
  assert.deepEqual(headings,["己方英雄","当秒可定位的存活敌方英雄","兵线标记"]);
  const roster=map.querySelector(".dm-side").children[1].text;
  assert.match(roster,/对手0/);
  assert.doesNotMatch(roster,/对手[1-4]/);
});

test("the terrain caption identifies the separate tower overlay without asserting every state",async()=>{
  const {e}=await page({enemies:Array(5).fill(["hidden","unknown",5])});
  assert.match(e["tower-list"].text,/上路一塔（仍在）.*中路一塔原址（确认已毁.*下路一塔原址（存毁未知）/);
  const caption=e["decision-map"].querySelector(".dm-caption").text;
  assert.match(caption,/空心菱形为营地刷新点.*初始位置.*三路敌方一塔.*紫色方框.*其他建筑、树木和营地库存/);
  assert.doesNotMatch(caption,/树木及建筑当秒状态未核实/);
});

test("visible but unlocated is separate from hidden, uncertain life and uncertain vision",async()=>{
  const {e}=await page({enemies:[
    ["visible","alive",4],["visible","unknown",3],["unknown","unknown",8],
    ["hidden","unknown",10],["visible","dead",7]
  ]});
  assert.match(e["pressure-read"].text,/定位 0 名存活敌人，1 人未露头，1 人已确认阵亡，1 人的视野状态未知，另有 1 人可见，生死未知，1 人可见且存活，位置未知。/);
  assert.match(e["decision-map"].querySelector(".dm-side").text,/没有可绘制的敌方英雄位置/);
});

test("five hidden enemies keep the original exposure warning",async()=>{
  const {e}=await page({enemies:Array(5).fill(["hidden","unknown",5])});
  assert.match(e["pressure-read"].text,/敌方五人都在己方视野外。.*防塔前补兵/);
  assert.doesNotMatch(e["pressure-read"].text,/另有|生死未知/);
  assert.equal(e["pressure-read"].parentElement.dataset.pressure,"exposed");
});

test("homepage uses the first ordered clip without reading a retrospective example",async()=>{
  const {e,calls}=await page({homepage:true, start:next});
  assert.doesNotMatch(e.situation.text,/事后选取/);
  assert.match(e.estimates.text,/未逐场留出/);
  assert.deepEqual(calls,["viewer-catalog.json","case"]);
  await e["action-button"].click();
  await e["outcome-button"].click();
  assert.match(e.outcome.text,/从决策秒起算.*不能相加/);
});

test("a retrospective start cannot mark a clip on paging, bookmark or reload",async()=>{
  const example = {id:next, start:next, reason:null};
  const home = await page(example);
  assert.doesNotMatch(home.e.situation.text,/事后选取/);
  await home.e["action-button"].click();
  let finish;
  const outcome = home.responses.outcome;
  home.responses.outcome = new Promise(resolve=>{finish=resolve;});
  const pending = home.e["outcome-button"].click();
  home.e.previous.click();
  assert.deepEqual(home.destinations,["/?clip="+first]);
  const other = await page({start:next});
  assert.doesNotMatch(other.e.situation.text,/事后选取/);
  other.e.next.click();
  assert.deepEqual(other.destinations,["/?clip="+next]);
  const bookmarked = await page(example);
  finish(outcome);
  await pending;
  assert.equal(home.e.action.children.length+home.e.outcome.children.length,0);
  assert.doesNotMatch(bookmarked.e.situation.text,/事后选取/);
  assert.equal(bookmarked.e.action.children.length+bookmarked.e.outcome.children.length,0);
  for (const p of [other,bookmarked]) assert.deepEqual(p.calls,["viewer-catalog.json","case"]);
});

test("an unknown bookmark points to the first catalog entry",async()=>{
  const {e,calls} = await page({start:next, requested:"c".repeat(64)});
  assert.deepEqual(calls,["viewer-catalog.json"]);
  assert(e.case.hidden && !e.status.hidden);
  assert.match(e.status.text,/清单第一段/);
  assert.doesNotMatch(e.status.text,/首页示例/);
});

for (const failure of ["interrupted","exception"]) {
  test("navigation can be retried after "+failure,async()=>{
    const {e,destinations,reloads}=await page({navigate(){
      if (failure==="exception") throw new Error("unavailable");
    }});
    await e["action-button"].click();
    e.next.click();
    assert.equal(e.action.children.length,0);
    assert.equal(e.case.hidden,failure==="interrupted");
    assert.equal(e["action-button"].hidden,failure==="interrupted");
    assert(!e.retry.hidden && !e.status.hidden);
    e.next.click();
    assert.deepEqual(destinations,["/?clip="+next,"/?clip="+next]);
    e.retry.click();
    assert.equal(reloads(),1);
  });
}

for(const stage of ["case","map"]) {
  for(const result of ["success","error"]) {
    test("late "+stage+" "+result+" cannot paint a departing page",async()=>{
      let finish;
      const pending = new Promise((resolve,reject)=>{
        finish=()=>result==="success"?resolve():reject(new Error("late"));
      });
      const {e,events,reloads}=await page(stage==="case"?{waitFor:pending}:{render:()=>pending});
      assert(e.case.hidden && !e.picker.hidden);
      e.next.click();
      const status=e.status.text;
      finish();
      await flush();
      assert(e.case.hidden);
      assert.equal(e.status.text,status);
      events.pagehide({persisted:true});
      events.pageshow({persisted:true});
      assert.equal(reloads(),1);
    });
  }
}

for (const layer of ["case","action","outcome"]) {
  test("malformed "+layer+" cannot expose raw response text",async()=>{
    const {e}=await page({malformed:layer});
    if (layer!=="case") await e["action-button"].click();
    if (layer==="outcome") await e["outcome-button"].click();
    const panel=e[layer==="case"?"status":"reveal-error"];
    assert(!panel.hidden);
    assert.match(panel.text,/未能读取|暂时无法核对/);
    assert.doesNotMatch(panel.text,/不应展示/);
  });
}

for (const [reason,label] of [
  ["ambiguous_geometry",/区分留线和转野|留线.*转野/],
  ["jump_before_commitment",/跳变|超过 700/],
  ["interrupted_before_commitment",/中断|缺少.*位置/],
]) {
  test(reason+" does not hide available zero values or cause a premature request",async()=>{
    const {e,calls}=await page({reason});
    assert.equal(e["outcome-button"].hidden,true);
    await e["outcome-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case"]);
    assert.equal(e.action.children.length+e.outcome.children.length,0);
    await e["action-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case","action"]);
    assert.match(e.action.text,/走法未知/);
    assert.match(e.action.text,label);
    assert.equal(e.outcome.children.length,0);
    await e["outcome-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case","action","outcome"]);
    assert.match(e.outcome.text,/30 金.*野怪实收.*0 金.*未死亡/);
    assert.match(e.outcome.text,/20 金.*野怪实收.*0 金.*未死亡/);
  });
}

for (const [twenty,thirty] of [
  ["available","truncated"],["truncated","truncated"],["available","event_state_conflict"],
  ["event_state_conflict","truncated"],["event_state_conflict","event_state_conflict"]
]) {
  test("20="+twenty+", 30="+thirty,async()=>{
    const {e}=await page({twenty,thirty});
    await e["action-button"].click();
    await e["outcome-button"].click();
    assert.equal(e.outcome.children[0].text,"决策后 30 秒内");
    assert.equal(e.outcome.children[2].children[0].text,"决策后 20 秒内");
    assert.equal(e.outcome.children[2].open,thirty==="truncated" && twenty!=="truncated");
    for(const [group,status] of [[e.outcome.children[1],thirty],[e.outcome.children[2].children[1],twenty]]){
      if(status==="truncated"){
        assert.equal(group.text.match(/录像未覆盖完整观察窗/g)?.length,3);
        assert.doesNotMatch(group.text,/未死亡|0 金/);
      }else{
        assert.match(group.text,/野怪实收.*0 金/);
        assert.match(group.text,status==="available"?/未死亡/:/未知.*死亡事件与英雄状态记录不一致/);
      }
    }
  });
}

test("a mismatched clip fails closed and can be retried", async()=>{
  const {responses,e}=await page();
  responses.action.clip_id=next;
  await e["action-button"].click();
  assert.equal(e["reveal-error"].hidden,false);
  assert.equal(e["outcome-button"].hidden,true);
  assert.equal(e.action.children.length,0);
  responses.action.clip_id=first;
  await e["action-button"].click();
  assert.equal(e["reveal-error"].hidden,true);
  assert.equal(e["outcome-button"].hidden,false);
});

test("a conflict at the short endpoint stays unknown after the longer window confirms death",async()=>{
  const {e,responses}=await page({twenty:"event_state_conflict"});
  responses.outcome.observations.find(r=>r.task==="risk_death_30").value=1;
  await e["action-button"].click();
  await e["outcome-button"].click();
  const [,long,details]=e.outcome.children;
  assert.equal(long.children[2].children[1].text,"死亡");
  assert.equal(details.children[1].children[2].children[1].text,"未知");
  assert.match(details.text,/20 秒内的死亡事件缺少状态印证。延长到 30 秒后可确认发生过死亡/);
  assert.doesNotMatch(e.outcome.text,/未死亡/);
});

for (const thirty of ["event_state_conflict","truncated"]) {
  test("a death in the short window does not fill a longer "+thirty+" window",async()=>{
    const {e,responses}=await page({thirty});
    responses.outcome.observations.find(r=>r.task==="risk_death_20").value=1;
    await e["action-button"].click();
    await e["outcome-button"].click();
    const [,long,details]=e.outcome.children;
    assert.equal(long.children[2].children[1].text,"未知");
    assert.equal(details.children[1].children[2].children[1].text,"死亡");
    assert.doesNotMatch(e.outcome.text,/延长到 30 秒后可确认/);
  });
}

test("navigation opens a fresh page independent of late predecessor responses",async()=>{
  const {responses,e,destinations}=await page();
  let done;
  const record=responses.action;
  responses.action=new Promise(r=>{done=r;});
  const pending=e["action-button"].click();
  e.next.click();
  assert.deepEqual(destinations,["/?clip="+next]);
  const b=await page({id:next});
  done(record); await pending;
  assert.equal(b.e.action.children.length+b.e.outcome.children.length,0);
  assert.deepEqual(b.calls,["viewer-catalog.json","case"]);
});

for(const layer of ["action","outcome"]){
  test("old "+layer+" cannot appear in the outgoing document after pressing next",async()=>{
    const {responses,e,destinations}=await page();
    if(layer==="outcome") await e["action-button"].click();
    let done;
    const record=responses[layer];
    responses[layer]=new Promise(r=>{done=r;});
    const pending=e[layer+"-button"].click();
    e.next.click();
    assert.equal(destinations.length,1);
    done(record); await pending;
    assert(e.case.hidden || !e[layer].children.length, "outgoing page rendered: "+e[layer].text);
  });
}

for(const [name,damage] of [
  ["omitted value", row=>{delete row.value;}],
  ["contradictory conflict",row=>{row.value=0;}],
  ["invalid death flag",row=>{row.missing_reason=null;row.value=2;}],
]){
  test("never turn "+name+" into observed survival",async()=>{
    const {responses,e}=await page({thirty:"event_state_conflict"});
    damage(responses.outcome.observations.find(r=>r.task==="risk_death_30"));
    await e["action-button"].click(); await e["outcome-button"].click();
    assert.doesNotMatch(e.outcome.children[1]?.text||"",/未死亡/);
    assert.equal(e["reveal-error"].hidden,false);
    assert.equal(e["outcome-button"].hidden,false);
    responses.outcome.observations=[...fields(20,"available"),...fields(30,"event_state_conflict")];
    await e["outcome-button"].click();
    assert.match(e.outcome.children[1].text,/死亡事件与英雄状态记录不一致/);
  });
}

test("the income windows cannot be silently swapped or duplicated",async()=>{
  const {responses,e}=await page({reason:null});
  await e["action-button"].click();
  const item=responses.outcome.observations.find(r=>r.task==="income_creep_30");
  for (const task of ["income_creep_20","income_creep_40"]){
    item.task=task;
    await e["outcome-button"].click();
    assert.equal(e.outcome.children.length,0);
    assert.equal(e["outcome-button"].hidden,false);
  }
});

test("failed requests that arrive during navigation cannot re-open the old error panel",async()=>{
  const {responses,e}=await page();
  let reject;
  responses.action = new Promise((_,fail)=>{reject=fail;});
  const pending=e["action-button"].click();
  e.next.click();
  reject(new Error("old request failed"));
  await pending;
  assert.equal(e["reveal-error"].hidden,true);
});

test("after full reveal, changing clip clears both visible stages immediately",async()=>{
  const {e,calls,destinations}=await page();
  await e["action-button"].click();
  await e["outcome-button"].click();
  assert.match(e.outcome.text,/野怪实收/);
  const currentCalls = calls.slice();
  e["clip-picker"].value=next;
  e["clip-picker"].listeners.change();
  assert.deepEqual(destinations,["/?clip="+next]);
  assert.equal(e.action.children.length+e.outcome.children.length,0);
  await e["action-button"].click();
  await e["outcome-button"].click();
  assert.deepEqual(calls,currentCalls);
});

test("browser history restoration resets stage and invalidates the old response",async()=>{
  const {e,calls,responses,events}=await page();
  let released;
  const observed=responses.outcome;
  responses.outcome=new Promise(res=>{released=res;});
  await e["action-button"].click();
  const pending=e["outcome-button"].click();
  events.pagehide({persisted:true});
  events.pageshow({persisted:true});
  released(observed);
  await pending;
  assert.equal(e.action.children.length+e.outcome.children.length,0);
  assert.equal(e["outcome-button"].hidden,true);
  assert.equal(e["action-button"].hidden,false);
  await e["action-button"].click();
  assert.deepEqual(calls,["viewer-catalog.json","case","action","outcome","action"]);
});

for (const [what,mutate] of [
  ["hero", action=>{action.decision_key.hero="other";}],
  ["wrong time", action=>{action.decision_key.t++;}],
  ["wrong window", action=>{action.window_seconds=[0,30];}],
  ["unknown reason", action=>{action.missing_reason="missing_case";}],
  ["known action with reason", action=>{action.action="move_to_jungle";}],
  ["wrong build", action=>{action.build=6993;}]
]) {
  test("invalid action "+what+" blocks the later stage and can be retried",async()=>{
    const {e,responses,calls}=await page();
    const original=structuredClone(responses.action);
    mutate(responses.action);
    await e["action-button"].click();
    await e["outcome-button"].click();
    assert.equal(e["reveal-error"].hidden,false);
    assert.equal(e.action.children.length+e.outcome.children.length,0);
    assert.deepEqual(calls,["viewer-catalog.json","case","action"]);
    responses.action=original;
    await e["action-button"].click();
    assert.match(e.action.text,/分开核对/);
    assert.equal(e["reveal-error"].hidden,true);
  });
}

test("unknown route hint does not predict availability",async()=>{
  const notes=[];
  for(const [twenty,thirty] of [
    ["available","available"],["available","truncated"],["truncated","truncated"],
    ["available","event_state_conflict"]
  ]){
    const {e,calls}=await page({twenty,thirty});
    await e["action-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case","action"]);
    assert.match(e.action.text,/实收与生死仍可能有记录/);
    notes.push(e.action.text);
    await e["outcome-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case","action","outcome"]);
    assert.match(e.outcome.text,/无法把收入归到留线或转野/);
    assert.doesNotMatch(e.action.text,/下一步/);
    assert.doesNotMatch(e.outcome.text,/另一种走法/);
    if (twenty==="truncated") assert.doesNotMatch(e.outcome.text,/\d 金|未死亡/);
    else assert.match(e.outcome.text,/20 金.*野怪实收.*0 金/);
  }
  assert.equal(new Set(notes).size,1);
});

for (const route of ["stay_lane","move_to_jungle"]) {
  test("identified "+route+" keeps the original outcome caveat",async()=>{
    const {e,calls,responses}=await page({reason:null});
    responses.action.action=route;
    await e["action-button"].click();
    assert.deepEqual(calls,["viewer-catalog.json","case","action"]);
    assert.doesNotMatch(e.action.text,/走法未知/);
    await e["outcome-button"].click();
    assert.match(e.outcome.text,/实收与生死来自这一次录像。另一种走法会发生什么，仍然未知。/);
    assert.doesNotMatch(e.outcome.text,/走法未知/);
  });
}

test("an outcome reason for death cannot stand in for missing income",async()=>{
  const {e,responses}=await page();
  const income=responses.outcome.observations.find(row=>row.task==="income_neutral_20");
  income.value=null;
  income.missing_reason="event_state_conflict";
  await e["action-button"].click();
  await e["outcome-button"].click();
  assert.equal(e["reveal-error"].hidden,false);
  assert.equal(e.outcome.children.length,0);
});

for (const [what, mutate] of [
  ["death by 20s missing at 30s", row => { row.observations[2].value=1; }],
  ["death conflict at 20s followed by no death at 30s", row => {
    row.observations = [...fields(20,"event_state_conflict"), ...fields(30,"available")];
  }],
  ["missing life state treated as a conflict", row => {
    Object.assign(row.observations[2], {value:null,missing_reason:"missing_life_state"});
    row.observations[5].value=1;
  }],
  ["inconsistent input", row => { row.input_sha256 = "0".repeat(64); }],
  ["different protocol", row => { row.protocol_sha256 = "1".repeat(64); }],
  ["truncation on only one task", row => {
    Object.assign(row.observations[4], {value:null, missing_reason:"truncated"});
  }],
  ["30s available with truncated 20s", row => {
    row.observations = [...fields(20,"truncated"), ...fields(30,"available")];
  }],
  ["30s death with truncated 20s", row => {
    row.observations = [...fields(20,"truncated"), ...fields(30,"available")];
    row.observations[5].value=1;
  }],
  ["30s death conflict with truncated 20s", row => {
    row.observations = [...fields(20,"truncated"), ...fields(30,"event_state_conflict")];
  }],
  ["invented counterfactual", row => { row.unchosen_outcomes = "observed"; }],
  ["incorrect death status", row => { row.observations[5].value = false; }],
  ["missing observed income", row => { row.observations[4].value = null; }],
  ["extra task", row => { row.observations.push(row.observations[0]); }],
]) {
  test("reject " + what + " without revealing a partial result", async () => {
    const {e,responses,calls} = await page({reason:null});
    const original = structuredClone(responses.outcome);
    mutate(responses.outcome);
    await e["action-button"].click();
    await e["outcome-button"].click();
    assert.match(e.action.text,/留在原兵线前沿附近/);
    assert.equal(e.outcome.children.length,0);
    assert.equal(e["reveal-error"].hidden,false);
    assert.equal(e["outcome-button"].disabled,false);
    responses.outcome = original;
    await e["outcome-button"].click();
    assert.equal(e["reveal-error"].hidden,true);
    assert.match(e.outcome.text,/野怪实收/);
    assert.deepEqual(calls,["viewer-catalog.json","case","action","outcome","outcome"]);
  });
}

test("an array cannot stand in for a route or reason", async () => {
  const {responses,e} = await page();
  responses.action.missing_reason = ["ambiguous_geometry"];
  await e["action-button"].click();
  assert.equal(e.action.children.length,0);
  responses.action.action = ["move_to_jungle"];
  responses.action.missing_reason = null;
  await e["action-button"].click();
  assert.equal(e.action.children.length,0);
  responses.action.action = "move_to_jungle";
  await e["action-button"].click();
  assert.match(e.action.text,/远离原前沿.*第 3 秒.*尚未确认进入营地/);
});

test("deaths are cumulative over the window even if the hero returns",async()=>{
  for(const twenty of [0,1]){
    const {e,responses}=await page({reason:null});
    responses.outcome.observations[2].value=twenty;
    responses.outcome.observations[5].value=1;
    await e["action-button"].click();
    await e["outcome-button"].click();
    assert.equal(e["reveal-error"].hidden,true);
    assert.equal(e.outcome.children[1].children[2].children[1].text,"死亡");
    assert.equal(e.outcome.children[2].children[1].children[2].children[1].text,twenty?"死亡":"未死亡");
    assert.equal(e.outcome.children[2].open,false);
  }
});

const income = JSON.parse(readFileSync(path.join(__dirname, "fixtures/review_income_windows.json"), "utf8"));
for (const [name, a, b, c, d, accepted] of income.cases) {
  test("cumulative income · " + name, async () => {
    const {e, responses, calls} = await page();
    const rows = responses.outcome.observations.reverse();
    const values = new Map(income.columns.slice(1, -1).map((k, i) => ["income_" + k,[a,b,c,d][i]]));
    for (const row of rows) {
      const pair = row.task.endsWith("_20") ? [a,b] : [c,d];
      if (values.has(row.task)) row.value = values.get(row.task);
      if (pair.every(x => x === null)) row.value = null;
      if (row.value === null) row.missing_reason = "truncated";
    }
    const original = structuredClone(rows);
    await e["action-button"].click();
    assert.deepEqual(calls, ["viewer-catalog.json","case","action"]);
    await e["outcome-button"].click();
    assert.deepEqual(rows, original);
    assert.equal(e["reveal-error"].hidden, accepted);
    if (!accepted) {
      assert.equal(e.outcome.children.length, 0);
      assert.equal(e["outcome-button"].disabled, false);
      responses.outcome.observations = [...fields(20,"available"), ...fields(30,"available")];
      await e["outcome-button"].click();
      assert.match(e.outcome.text, /30 金/);
    } else if (c === null) {
      assert.doesNotMatch(e.outcome.children[1].text, /金/);
      if (a === 0) assert.match(e.outcome.children[2].text, /0 金/);
    }
  });
}

const matrix = JSON.parse(readFileSync(path.join(__dirname, "fixtures/review_death_windows.json"), "utf8"));
for (const [short, long, accepted] of matrix.cases) {
  test("same prefix decision as Python for " + short + " → " + long, async () => {
    const {e, responses, calls} = await page({reason:null});
    const observations = matrix.horizons.flatMap((seconds, i) => {
      const state = [short, long][i];
      const rows = fields(seconds, typeof state === "number" ? "available" : state);
      if (typeof state === "number") rows[2].value = state;
      return rows;
    }).reverse();
    responses.outcome.observations = observations;
    const original = structuredClone(observations);
    await e["action-button"].click();
    assert.deepEqual(calls, ["viewer-catalog.json", "case", "action"]);
    await e["outcome-button"].click();
    assert.deepEqual(observations, original);
    assert.equal(e["reveal-error"].hidden, accepted);
    if (!accepted) {
      assert.equal(e.outcome.children.length, 0);
      assert.equal(e["outcome-button"].disabled, false);
      return;
    }
    const [thirty, twenty] = [e.outcome.children[1], e.outcome.children[2].children[1]];
    for (const [group, state] of [[twenty, short], [thirty, long]]) {
      const expected = state === 0 ? "未死亡" : state === 1 ? "死亡" : "未知";
      assert.equal(group.children[2].children[1].text, expected);
      if (state === "truncated") assert.doesNotMatch(group.text, /金|未死亡/);
    }
  });
}

test("ambiguous bookmarks stop before any clip or reveal request",async()=>{
  const {e,calls}=await page({requested:first+"&clip="+next});
  assert.deepEqual(calls, ["viewer-catalog.json"]);
  assert(e.case.hidden && !e.status.hidden);
  assert.match(e.status.text,/只能打开一个片段/);
});

test("reject malformed observation rows before showing any numbers",async()=>{
  const {e,responses}=await page({reason:null});
  const rows=responses.outcome.observations;
  const good=structuredClone(rows[0]);
  await e["action-button"].click();
  for (const bad of [null, [], {}, {...good, extra:1}, {...good, task:[good.task]},
    {...good, value:false}, {...good, missing_reason:"truncated"}, {...good, value:null, missing_reason:"event_state_conflict"}]){
    rows[0]=bad;
    await e["outcome-button"].click();
    assert.equal(e.outcome.children.length,0);
    assert.equal(e["reveal-error"].hidden,false);
  }
  rows[0]=good;
  await e["outcome-button"].click();
  assert.equal(e["reveal-error"].hidden,true);
});
