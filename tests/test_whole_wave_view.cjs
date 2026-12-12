// Run the actual viewer with synthetic local responses, including delayed reveals.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const directory = path.join(__dirname, "../src/dota_items/workflow/whole_wave_ui");
const source = fs.readFileSync(path.join(directory, "app.js"), "utf8");
const html = fs.readFileSync(path.join(directory, "index.html"), "utf8");
const flush = () => new Promise(resolve => setImmediate(resolve));

class Element {
  children = [];
  attrs = {};
  listeners = {};
  textContent = "";
  clientWidth = 0;
  clientHeight = 0;
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; this.textContent = ""; this.value = children[0]?.value; }
  addEventListener(event, fn) { this.listeners[event] = fn; }
  setAttribute(k,v) { this.attrs[k] = v; }
  scrollIntoView() {}
  click() { if (!this.disabled) return this.listeners.click?.(); }
  text() { return [this.textContent,...this.children.map(child => child.text())].join(" "); }
}

function boot(query="", integrated=false) {
  const elements = {};
  for (const [tag,id] of html.matchAll(/<[^>]+ id="([^"]+)"[^>]*>/g)) {
    elements[id] = new Element();
    elements[id].hidden = /\bhidden\b/.test(tag);
  }
  const cases = [1,2].map(i => ({id:"wave-"+i,match:i,team:2,t:60,actor:"carry"}));
  const calls = [];
  const records = {
    "/catalog.json": {cases,hero_names:{carry:"一号位"}},
    "/terrain.json": {north_up:true,bounds:{min_x:-2,max_x:2,min_y:-2,max_y:2}},
    "/outcome-index.json": {cases:cases.map((row,i) => ({id:row.id,keys:i?["hold","pull"]:["push"]}))},
    "/summary.json": {processed_matches:140,matches:2,cases:2,metrics:[],actions:[]}
  };
  for (const row of cases) {
    const frame = t => ({t,heroes:[{id:"carry",x:1,y:0,team:2}],creeps:[],neutrals:[]});
    const before = {...row,lane:"bottom",fingerprint:"hash"+row.id,frames:[frame(56),frame(60)],
      action:{label:"当前波次"},options:[{label:"推线",text:"兵力占优"}],
      claims:[{label:"下波交汇",expected:"推远"},{label:"接线",expected:null}]};
    records["/before/"+row.id+".json"] = before;
    records["/after/"+row.id+".json"] = {id:row.id,start:60,end:93,before_sha256:before.fingerprint,
      frames:[frame(63),frame(88),frame(93)],meeting:{x:1,y:2,t:88},access:{text:"到场接线"},
      action:{label:"实际形态"},evidence:[{label:"兵野交战",text:"缺证"}],
      checks:[{label:"接线",expected:null,observed:"到场",verdict:"unknown"}]};
  }
  const location = new URL("http://localhost/"+query);
  const window = {location,addEventListener(){}};
  const context = vm.createContext({
    document:{getElementById:id=>elements[id],createElement:()=>new Element(),
      querySelector:selector=>selector===".intro > p"?elements.intro:null},
    fetch:async route=>{calls.push(route);return {ok:true,json:()=>records[route.replace(/^\.\//,"/")]};},
    Image:class {async decode(){}},window,URL,URLSearchParams,location,
    history:{replaceState(_state,_title,url){location.href=new URL(url,location).href;}}
  });
  if (integrated) {
    elements.intro = new Element();
    elements["map-links"] = new Element();
    vm.runInContext(fs.readFileSync(path.join(directory,"../carry_map_ui/navigation.js"), "utf8"),context);
  }
  vm.runInContext(source,context);
  return {e:elements,calls,records,location};
}

test("integrated wave names the fixed example without loading its related targets", async () => {
  const {e,calls} = boot("wave/?case=wave-2",true);
  await flush();
  assert.equal(e.clip.hidden,false);
  assert.match(e.intro.textContent,/主宰.*事后|事后.*主宰/);
  assert.equal(e["map-links"].hidden,true);
  assert(!calls.some(path=>path.includes("after/") || path.startsWith("links/")));
  assert.equal(e.moment.value,"wave-2");
});

test("first load and navigating stay blind; reveal binds both endpoints and resets on changing waves", async () => {
  const {e,calls} = boot();
  await flush();
  assert.deepEqual(calls,["/catalog.json","/terrain.json","/before/wave-1.json"]);
  assert.equal(e.clip.hidden,false);
  assert.equal(e.results.hidden,true);
  assert.match(e.options.text(),/推线/);
  assert.match(e.claims.text(),/未知/);
  assert.equal(e.time.value,1);
  await e.reveal.click();
  assert.equal(e.results.hidden,false);
  assert.equal(calls.at(-1),"/after/wave-1.json");
  assert.match(e.meeting.textContent,/1:28/);
  assert.match(e.checks.text(),/证据不足/);
  assert.equal(e.time.value,3);
  e["at-decision"].click();
  assert.equal(e.time.value,1);
  await e.next.click();
  assert.equal(e.results.hidden,true);
  assert.equal(e["meeting-key"].hidden,true);
  assert.equal(e.page.textContent,"2 / 2");
  assert.equal(calls.filter(p=>p.startsWith("/after/")).length,1);
});

test("outcome context is opt-in, supports overlapping categories, empty categories and return to blind browsing", async () => {
  const {e,calls} = boot();
  await flush();
  await e["filter-button"].click();
  assert.equal(e.filters.hidden,false);
  assert(calls.includes("/outcome-index.json"));
  assert(!calls.includes("/summary.json"));
  for (const key of ["pull","hold"]) {
    e.category.value=key;
    e.category.listeners.change();
    await flush();
    assert.equal(e.moment.value,"wave-2");
    assert.equal(e.page.textContent,"1 / 1");
  }
  e.category.value="unknown";
  e.category.listeners.change();
  await flush();
  assert.equal(e.clip.hidden,true);
  assert.match(e.notice.text(),/没有记录/);
  await e.blind.click();
  assert.equal(e.filters.hidden,true);
  assert.equal(e.moment.value,"wave-1");
  await e["summary-button"].click();
  assert.match(e.summary.text(),/140 场/);
  assert.equal(calls.filter(p=>p.startsWith("/after/")).length,0);
});

test("foreign, mixed-time and stale follow-up records cannot be rendered", async () => {
  const {e,records} = boot("?case=wave-2");
  await flush();
  const endpoint="/after/wave-2.json", record=records[endpoint];
  for (const mutation of [{id:"wrong"},{before_sha256:"changed"},{frames:[{t:59,heroes:[],creeps:[],neutrals:[]}]}]) {
    records[endpoint]={...record,...mutation};
    await e.reveal.click();
    assert.equal(e.results.hidden,true);
    assert.match(e["reveal-status"].text(),/不符/);
  }
  let unblock;
  records[endpoint]=new Promise(resolve=>{unblock=resolve;});
  const pending=e.reveal.click();
  await e.prev.click();
  unblock(record);
  await pending;
  assert.equal(e.moment.value,"wave-1");
  assert.equal(e.results.hidden,true);
});

test("a pull candidate links only evidence seconds present on the local timeline", async () => {
  const {e,records} = boot();
  await flush();
  records["/after/wave-1.json"].pull = {
    key:"pull_candidate", route_t:52, camp_hit_t:63, contact_t:88, t:93
  };
  await e.reveal.click();
  assert.equal(e["pull-trace"].hidden,false);
  const steps = e["pull-steps"].children;
  assert.equal(steps.length,4);
  assert.match(steps[0].text(),/无对应地图快照/);
  assert.match(steps[1].text(),/1:03 · 己方英雄伤害野怪/);
  assert.match(steps[3].text(),/疑似拉野证据齐备/);
  steps[1].click();
  assert.equal(e["time-label"].text(),"1:03");
});

for (const integrated of [false, true]) {
  test("local counts exclude distant tracked units, with links=" + integrated, async () => {
    const {e,records} = boot("",integrated);
    const decision = records["/before/wave-1.json"];
    decision.front = {x:1000,y:-1000};
    const shot = records["/after/wave-1.json"].frames[0];
    shot.creeps = [
      {team:2,x:1000,y:-1000}, {team:3,x:3700,y:-1000}, {team:3,x:2620,y:1160},
      {team:2,x:3700.01,y:-1000}, {team:2,x:2620,y:1161}
    ];
    shot.neutrals = [{x:1000,y:1700},{x:1000,y:1701}];
    const original = JSON.stringify(shot);
    await flush();
    assert.match(e.units.textContent,/己方线兵 0，敌方线兵 0，野怪 0/);
    assert.doesNotMatch(e.units.textContent,/追踪/);
    await e.reveal.click();
    e.time.value="2";
    e.time.listeners.input();
    assert.equal(e["time-label"].textContent,"1:03");
    assert.match(e.units.textContent,/己方线兵 1，敌方线兵 2，野怪 1。另有 2 只范围外/);
    const display = e.units.textContent;
    e.world.click();
    assert.equal(e.units.textContent,display);
    assert.equal(JSON.stringify(shot),original);
    e["at-decision"].click();
    assert.doesNotMatch(e.units.textContent,/追踪/);
  });
}

test("missing front or invalid unit evidence never looks like an empty lane",async () => {
  const {e,records} = boot();
  await flush();
  assert.match(e.units.textContent,/无法核对/);
  const decision=records["/before/wave-1.json"];
  decision.front={x:0,y:0};
  for (const unit of [{x:0,y:NaN,team:2},{x:0,y:0,team:4}]) {
    decision.frames.at(-1).creeps = [unit];
    e["at-decision"].click();
    assert.match(e.units.textContent,/无法核对/);
  }
});

for (const integrated of [false,true]) {
  const mode=integrated?"integrated":"standalone";
  const prefix=integrated?"wave/":"";

  test(mode+" old filter response cannot undo navigation, reveal or a newer filter",async()=>{
    for (const rejected of [false,true]) {
      const {e,records,calls}=boot(prefix+"?case=wave-1",integrated); await flush();
      const key="/outcome-index.json", original=records[key];
      let finish;
      records[key]=new Promise((resolve,reject)=>{
        finish=()=>rejected?reject(Error("old failure")):resolve(original);
      });
      const pending=e["filter-button"].click();
      await e.next.click();
      await e.reveal.click();
      assert.equal(e["filter-button"].disabled,false);
      records[key]=original;
      await e["filter-button"].click();
      e.category.value="pull"; e.category.listeners.change(); await flush();
      finish(); await pending; await flush();
      assert.equal(e.notice.hidden,true);
      assert.equal(e.moment.value,"wave-2");
      assert.equal(e.page.textContent,"1 / 1");
      assert.equal(e.category.value,"pull");
      assert.equal(e.results.hidden,false);
      assert.equal(calls.filter(x=>x.endsWith("/before/wave-1.json")).length,1);
      assert.equal(calls.filter(x=>x.includes("/after/")).length,1);
    }
  });

  test(mode+" switching to a disjoint category cancels a pending reveal and keeps browsing blind",async()=>{
    const {e,records,calls}=boot(prefix+"?case=wave-1",integrated);
    await flush(); await e["filter-button"].click();
    assert(!calls.some(url=>url.includes("/after/") || url.startsWith("links/")));
    let finish;
    const evidence=records["/after/wave-1.json"];
    records["/after/wave-1.json"]=new Promise(resolve=>{finish=resolve;});
    const pending=e.reveal.click();
    e.category.value="hold"; e.category.listeners.change(); await flush();
    finish(evidence); await pending; await flush();
    assert.equal(e.results.hidden,true);
    assert.equal(e.moment.value,"wave-2");
    assert(!calls.some(url=>url.includes("/after/wave-2") || url.startsWith("links/")));
  });
}

test("old valid return URLs still restore the clock, camera and previous reveal without any filter read",async()=>{
  const {e,calls}=boot("wave/?case=wave-2&waveSecond=56&revealed=1&world=1",true);
  await flush();
  assert.equal(e.results.hidden,false);
  assert.equal(e.moment.value,"wave-2");
  assert.equal(e.filters.hidden,true);
  assert.equal(e.world.attrs["aria-pressed"],"true");
  assert.equal(e["time-label"].textContent,"0:56");
  assert(!calls.some(url=>url.includes("outcome-index")));
});

test("an explicit filtered return restores its scope; manual exit clears the scope and results",async()=>{
  const journey="wave/?case=wave-2&waveSecond=88&revealed=1&world=1&waveFilter=";
  for (const key of ["pull","all"]) {
    const {e,records,calls}=boot(journey+key,true);
    records["links/wave-2"]={entry:63,preferred:[63,"creep"]};
    await flush();
    assert.equal(e.filters.hidden,false);
    assert.equal(e.category.value,key==="all"?"":key);
    assert.equal(e.page.textContent,key==="all"?"2 / 2":"1 / 1");
    assert.equal(e.results.hidden,false);
    assert.equal(e["time-label"].textContent,"1:28");
    const links=e["map-links"];
    assert.equal(new URL(links.children[0].href).searchParams.get("waveFilter"),key);
    e.category.value="hold";e.category.listeners.change();await flush();
    assert.equal(e.results.hidden,false);
    assert.equal(new URL(links.children[0].href).searchParams.get("waveFilter"),"hold");
    await e.blind.click();
    assert.equal(e.moment.value,"wave-2");
    assert.equal(e.filters.hidden,true);
    assert.equal(e.results.hidden,true);
    assert.equal(links.hidden,true);
    assert.equal(calls.filter(url=>url.includes("/after/")).length,1);
    await e.reveal.click(); await flush();
    assert.equal(new URL(links.children[0].href).searchParams.has("waveFilter"),false);
  }
});

test("bad or inconsistent return context cannot open a different wave or request its outcome",async()=>{
  for(const query of [
    "waveFilter=pull","revealed=1","world=1&waveSecond=88",
    "revealed=1&waveSecond=88&waveFilter=push","revealed=1&waveSecond=999",
    "revealed=1&waveSecond=88&waveFilter=other","revealed=1&waveSecond=88&world=2",
    "revealed=1&waveSecond=88&waveFilter=pull&waveFilter=push",
    "revealed=1&waveSecond=88&waveSecond=63"
  ]){
    const {e,calls}=boot("wave/?case=wave-2&"+query,true); await flush();
    assert.equal(e.moment.value,"wave-2",query);
    assert.equal(e.notice.hidden,false,query);
    assert.equal(e.results.hidden,true,query);
    assert(!calls.some(url=>url.includes("/after/") || url.startsWith("links/")),query);
    if(!query.endsWith("waveFilter=push") || query.includes("pull"))
      assert(!calls.some(url=>url.includes("outcome-index")),query);
    await e.reveal.click();
    assert.equal(e.results.hidden,false,query);
  }
});

test("a missing but well-formed return second cannot substitute the default meeting",async()=>{
  const {e,calls}=boot("wave/?case=wave-2&revealed=1&waveSecond=70",true);await flush();
  assert.equal(e.results.hidden,true);
  assert.match(e["reveal-status"].textContent,/缺失/);
  assert.equal(e["time-label"].textContent,"1:00");
  assert(!calls.some(url=>url.startsWith("links/")));
  await e.reveal.click();
  assert.equal(e.results.hidden,false);
});

test("a newer map selection while restoration loads outranks the older saved position",async()=>{
  const {e,records}=boot("wave/?case=wave-2&revealed=1&waveSecond=88&world=0",true);
  let finish;
  const key="/after/wave-2.json", stage=records[key];
  records[key]=new Promise(resolve=>{finish=resolve;});
  await flush();
  e.time.value="0"; e.time.listeners.input();
  e.world.click();
  finish(stage); await flush();
  assert.equal(e.world.attrs["aria-pressed"],"true");
  assert.equal(e["time-label"].textContent,"0:56");
});

function evidenceCanvas(canvas, width, height) {
  const ctx = {
    setTransform() { this.lineWidth=1; this.frames=[]; this.labels=[]; this.paint=[]; },
    drawImage(_image,x,y,w,h) { this.background=[x,y,w,h]; },
    fillRect(x,y,w,h) { if (this.fillStyle==="#142019") this.labels.push([x,y,w,h]); },
    strokeRect(x,y,w,h) {
      if (this.strokeStyle==="#fff") this.mark("creep",x+w/2,y+h/2,w/2);
    },
    beginPath() { this.circle=null; },
    arc(x,y,r) { this.circle={x,y,r}; },
    stroke() {
      const c=this.circle;
      if (!c) return;
      if (this.strokeStyle==="#fff") this.mark("neutral",c.x,c.y,c.r);
      if (this.strokeStyle==="#f0cc84") this.mark("front",c.x,c.y,c.r);
    },
    mark(kind,x,y,r) { this.frames.push({kind,x,y,r:r+this.lineWidth/2}); this.paint.push(kind); },
    fill() { this.paint.push("fill"); }, fillText() { this.paint.push("text"); },
    moveTo(){}, lineTo(){}, closePath(){}, setLineDash(){}, measureText(){return {width:96};}
  };
  Object.assign(canvas,{clientWidth:width,clientHeight:height,getContext:()=>ctx});
  return ctx;
}

function evidenceScene(width,height,farHero=false) {
  const {records,e,calls}=boot();
  const ctx=evidenceCanvas(e.map,width,height);
  records["/terrain.json"].bounds={min_x:-8192,max_x:8192,min_y:-8192,max_y:8192};
  const decision=records["/before/wave-1.json"], reveal=records["/after/wave-1.json"];
  decision.front={x:0,y:0};
  reveal.pull={key:"pull_candidate",route_t:52,camp_hit_t:63,contact_t:88,t:93,
    creep_id:"soldier",neutral_id:"camp"};
  reveal.evidence.push({key:"pull_candidate",text:"原判定文案",label:"疑似拉野"});
  const shot=reveal.frames.at(-1);
  if (farHero) shot.heroes[0].x=-7900;
  shot.creeps.push({id:"soldier",team:2,x:3035,y:0});
  shot.neutrals.push({id:"camp",team:4,x:2600,y:0});
  shot.heroes.push({id:"ally",team:2,x:2600,y:0});
  return {e,ctx,reveal,shot,calls};
}

for (const [w,h,far] of [[671,408,false],[334,238,false],[334,238,true]]) {
  test("revealed pull evidence keeps both outlines and front in view "+[w,h,far].join("/"),async()=>{
    const {e,ctx,shot,calls}=evidenceScene(w,h,far);
    const original=JSON.stringify(shot);
    await flush();
    assert(e["at-pull"].hidden);
    assert(!calls.some(path=>path.includes("/after/")));
    assert.doesNotMatch(e.units.text(),/白圆圈|白方框/);
    await e.reveal.click();
    assert(!e["at-pull"].hidden);
    assert.match(e["after-text"].text(),/同名野怪.*近接无法证明/);
    assert.match(e.evidence.text(),/0:52.*采样点.*1:28.*1:33.*1:03.*同名野怪/);
    assert.doesNotMatch(e.evidence.text(),/原判定文案/);
    e["at-pull"].click();
    assert.equal(e["time-label"].text(),"1:33");
    const counts=e.units.text(), view=ctx.background;
    assert.match(counts,/己方线兵 0，敌方线兵 0，野怪 1。另有 1 只范围外/);
    assert.match(counts,/白方框.*白圆圈/);
    assert.deepEqual(ctx.frames.map(v=>v.kind),["front","creep","neutral"]);
    assert.deepEqual(ctx.paint.slice(-2),["creep","neutral"]);
    assert(ctx.labels.length>0);
    for (const {kind,x,y,r} of ctx.frames) {
      assert(Math.min(x,y,w-x,h-y)>r,kind);
      if (kind!=="front") for (const [left,top,width,height] of ctx.labels) {
        assert(left>x+r || left+width<x-r || top>y+r || top+height<y-r,kind);
      }
    }
    e.world.click();
    assert.equal(e.units.text(),counts);
    assert.equal(ctx.background[2],Math.min(w,h));
    e.local.click();
    assert.deepEqual(ctx.background,view);
    e.time.value="2"; e.time.listeners.input();
    assert.equal(e["time-label"].text(),"1:03");
    assert.deepEqual(ctx.frames.map(v=>v.kind),["front"]);
    assert.doesNotMatch(e.units.text(),/白圆圈|白方框/);
    e.time.value="4"; e.time.listeners.input();
    assert.deepEqual(ctx.background,view);
    assert.equal(JSON.stringify(shot),original);
    await e.next.click();
    assert(e.results.hidden && e["at-pull"].hidden);
    assert.doesNotMatch(e.units.text(),/白圆圈|白方框|该线兵|该野怪/);
  });
}

test("pull trace separates absent frames and absent identities without using a nearby unit",async()=>{
  const {e,ctx,reveal,shot}=evidenceScene(334,238);
  reveal.frames[1].creeps.push({...shot.creeps[0]});
  shot.neutrals[0].id="another";
  await flush();
  await e.reveal.click();
  const steps=e["pull-steps"].children;
  assert.match(steps[0].text(),/无对应地图快照/);
  assert.match(steps[1].text(),/仅核同名.*此帧缺少该线兵和该野怪/);
  assert.match(steps[2].text(),/此帧缺少该野怪/);
  steps[1].click();
  assert.match(e.units.text(),/此帧缺少该线兵和该野怪/);
  steps[3].click();
  assert.match(e.units.text(),/白方框.*此帧缺少该野怪/);
  assert.doesNotMatch(e.units.text(),/白圆圈/);
  assert.deepEqual(ctx.frames.map(v=>v.kind),["front","creep"]);
});

test("no nearest-second substitution if the evidence frame is absent",async()=>{
  const {e,reveal}=evidenceScene(334,238);
  reveal.pull.t=92;
  await flush();
  await e.reveal.click();
  const second=e["time-label"].text();
  assert(e["at-pull"].hidden);
  assert.match(e["pull-steps"].children.at(-1).text(),/无对应地图快照/);
  e["at-pull"].click();
  assert.equal(e["time-label"].text(),second);
});

for (const [label,choose,clock,world] of [
  ["returning to the initial second",e=>{
    e.time.value="0"; e.time.listeners.input(); e["at-decision"].click();
  },"1:00",true],
  ["returning to the initial camera",e=>{
    e.world.click(); e.local.click();
  },"1:28",false],
  ["explicitly choosing both initial values",e=>{
    e["at-decision"].click(); e.local.click();
  },"1:00",false],
  ["redrawing only for a filter change",e=>{
    e.category.value="hold"; e.category.listeners.change();
  },"1:28",true]
]) {
  test("pending wave return honors "+label+" independently",async()=>{
    const {e,records,calls}=boot(
      "wave/?case=wave-2&revealed=1&waveSecond=88&world=1&waveFilter=all",true);
    let finish;
    const key="/after/wave-2.json", stage=records[key];
    records[key]=new Promise(resolve=>{finish=resolve;});
    records["links/wave-2"]={entry:63,preferred:[63,"creep"]};
    await flush();
    assert.equal(e.results.hidden,true);
    assert.equal(e["time-label"].textContent,"1:00");
    assert.equal(e.world.attrs["aria-pressed"],"false");
    choose(e);
    finish(stage); await flush();
    assert.equal(e.results.hidden,false);
    assert.equal(e["time-label"].textContent,clock);
    assert.equal(e.world.attrs["aria-pressed"],String(world));
    assert.equal(e.local.attrs["aria-pressed"],String(!world));
    const link=new URL(e["map-links"].children[0].href);
    assert.equal(link.searchParams.get("waveSecond"),clock==="1:00" ? "60" : "88");
    assert.equal(link.searchParams.get("world"),world ? "1" : null);
    assert.equal(link.searchParams.get("waveFilter"),e.category.value || "all");
    assert.equal(calls.filter(p=>p.includes("after/")).length,1);
  });
}

for (const integrated of [false,true]) {
  test("a failed wave selection keeps the requested bookmark, integrated="+integrated,async()=>{
    const prefix=integrated?"wave/":"";
    const {e,records,calls,location}=boot(prefix+"?case=wave-1",integrated);
    await flush();
    let fail;
    records["/before/wave-2.json"]=new Promise((_,reject)=>{fail=reject;});
    const change=e.next.click();
    await flush();
    const pendingAddress=location.href;
    fail(Error("读取中断"));
    await change;
    assert.equal(e.moment.value,"wave-2");
    assert.equal(e.clip.hidden,true);
    assert.match(e.notice.textContent,/读取中断/);
    assert.equal(pendingAddress,"http://localhost/"+prefix+"?case=wave-2");
    assert.equal(location.href,pendingAddress);
    assert(!calls.some(p=>p.includes("/after/")));
    const retry=boot(location.pathname.slice(1)+location.search,integrated);
    await flush();
    assert.equal(retry.e.moment.value,"wave-2");
    assert.equal(retry.e.results.hidden,true);
    assert(!retry.calls.some(p=>p.includes("/after/") || p.includes("outcome-index")));
  });
}

test("returning to blind browsing removes the saved reveal before the decision fetch settles",async()=>{
  const route="wave/?case=wave-2&waveSecond=88&revealed=1&world=1&waveFilter=pull";
  const {e,calls,records,location}=boot(route,true);
  let finish;
  const key="/before/wave-2.json", saved=records[key];
  records[key]=new Promise(resolve=>{finish=resolve;});
  await flush();
  assert.equal(e.filters.hidden,false);
  assert.equal(e.category.value,"pull");
  assert.equal(location.href,"http://localhost/"+route);
  const pending=e.blind.click();
  const refreshAt=location.pathname.slice(1)+location.search;
  assert.equal(e.filters.hidden,true);
  assert.equal(calls.filter(p=>p.includes("/before/")).length,2);
  const refreshed=boot(refreshAt,true);
  await flush();
  finish(saved);
  await pending;
  await flush();
  assert.equal(refreshAt,"wave/?case=wave-2");
  assert.equal(location.href,"http://localhost/"+refreshAt);
  assert.equal(e.results.hidden,true);
  assert(!calls.some(p=>p.includes("/after/") || p.startsWith("links/")));
  assert.equal(refreshed.e.moment.value,"wave-2");
  assert.equal(refreshed.e.filters.hidden,true);
  assert.equal(refreshed.e.results.hidden,true);
  assert(!refreshed.calls.some(p=>p.includes("/after/") || p.startsWith("links/") || p.includes("outcome-index")));
});

// The two original paragraphs are intentionally ambiguous. They must not leak into revised copy.
function endpointResponse(records, kind) {
  // [meeting, entry, observed, farm, access.last_hits, hero_creep_hits]
  const [m, entry, observed, farm, delta, hits] = {
    delayed: [60, 62, "接到兵线", 2, 0, 2],
    outside: [60, null, "未接到兵线", 0, 1, 0],
    gap: [60, null, null, 0, 1, 0],
    missing: [60, 60, "接到兵线", null, null, 0],
    short: [88, null, null, 1, 0, 0],
    short_entry: [88, 89, "接到兵线", 1, 0, 0],
    no_meeting: [null, null, null, 4, null, 7]
  }[kind];
  const b = records["/before/wave-1.json"], a = records["/after/wave-1.json"];
  const frame = t => ({...b.frames[0], t});
  records["/catalog.json"].cases[0].t = 40;
  Object.assign(b,{t:40,actor_lh:11,frames:[28,34,40].map(frame),balance:{own:{n:1},enemy:{n:1}}});
  const access = {t:entry,text:"缺少已核验的下一波交汇，无法确定接线窗口。"};
  if (m !== null) {
    const text = entry !== null ? entry+"秒距该批可见敌兵650单位。" :
      observed ? "完整12秒内始终在可见的该批敌兵650单位以外。" : "视野、兵或本人位置不连续，接线未知。";
    Object.assign(access, {start:m,end:Math.min(89,m+12),enemy_id:entry===null?null:"b0",last_hits:delta,
      text:text+(delta===null?"该窗补刀增量未知。":"该窗本人补刀增量"+delta+"，计数无法指认某只兵。")});
  }
  const text = "40秒原前沿有己方1、敌方1只可见兵。"+(m??89)+"秒相同范围有己方3、敌方3只。"+
    "期间本人的可核实打兵正伤害"+hits+"条；"+(farm===null?"本人补刀增量未知。":"本人补刀数增加"+farm+"。");
  const times = new Set([40,48,56,64,72,80,89]);
  if (m !== null) for (const t of [m-1,m,m+1]) times.add(t);
  if (entry !== null) times.add(entry);
  Object.assign(a,{start:40,end:89,frames:[...times].sort((x,y)=>x-y).map(frame),
    balance:{own:{n:3},enemy:{n:3}},meeting:m===null?null:{x:1,y:0,t:m,own_id:"a0",enemy_id:"b0"},
    farm,hero_creep_hits:hits,access,evidence:[{key:"balance",label:"原前沿的兵数和本人操作",text}],
    checks:[{key:"meeting",label:"下一波交汇",expected:"原地附近",observed:m===null?null:"原地附近",
      verdict:m===null?"unknown":"supported"},
      {key:"access",label:"本人能否接线",expected:"接到兵线",observed,text:access.text,
       verdict:observed===null?"unknown":entry===null?"contradicted":"supported"}]});
  return a;
}

for (const integrated of [false,true]) {
  for (const kind of ["delayed","outside","gap","missing","short","short_entry","no_meeting"]) {
    test("farm endpoints "+kind+(integrated?" linked":" standalone"),async()=>{
      const {e,calls,records}=boot(integrated?"wave/?case=wave-1":"",integrated);
      const a=endpointResponse(records,kind);
      const frozen=JSON.stringify(a);
      await flush();
      assert.equal(e.results.hidden,true);
      assert(!calls.some(p=>p.includes("after/")));
      await e.reveal.click(); await flush();
      assert.equal(e.results.hidden,false);
      assert.equal(JSON.stringify(a),frozen);
      assert.equal(calls.filter(p=>p.includes("after/")).length,1);
      const first=e.evidence.text(), second=e.access.text();
      assert(e.checks.text().includes(second));
      assert.doesNotMatch(second+first,/该窗|期间本人/);
      assert.match(first,/伤害条数和补刀数无法一一对应/);
      assert.match(first,new RegExp("正伤害 "+a.hero_creep_hits+" 条"));
      assert.equal(e["at-access"].hidden,a.access.t===null);
      if (kind==="no_meeting") {
        assert.match(first,/决策至整波观察末.*0:40 至 1:29.*补刀增加 4/);
        assert.match(second,/无法划出/);
        assert.doesNotMatch(second,/补刀增加/);
        return;
      }
      const short=kind.startsWith("short");
      assert.match(first,short?/决策至交汇.*0:40 至 1:28/:/决策至交汇.*0:40 至 1:00/);
      assert.match(second,short?/1:28 至 1:29.*未满 12 秒/:/1:00 至 1:12/);
      if (short) assert.doesNotMatch(second,/不连续|完整 12/);
      if (kind==="missing") {
        for (const displayed of [first,second]) {
          assert.match(displayed,/补刀增量未知/);
          assert.doesNotMatch(displayed,/补刀增加 0/);
        }
      } else {
        assert(first.includes("补刀增加 "+a.farm));
        assert(second.includes("补刀增加 "+a.access.last_hits));
      }
      if (kind==="gap") assert.match(second,/位置不连续.*接线未知/);
      if (kind==="outside") assert.match(second,/完整 12 秒.*超过 650/);
      if (kind==="short") assert.match(second,/接线仍未知/);
      if (kind==="short_entry") assert.match(second,/1:29 首次核到接线/);
      if (kind==="delayed") {
        assert.match(second,/1:02 首次核到接线.*650 单位.*包含接线前/);
        await e.next.click(); await flush();
        assert.equal(e.results.hidden,true);
      }
    });
  }
}

test("missing endpoints never become default twelve-second windows",async()=>{
  const {e,records}=boot();
  const a=endpointResponse(records,"delayed");
  delete a.access.end;
  await flush();
  await e.reveal.click();
  assert.match(e.access.text(),/起止时间缺证，补刀增量未知/);
  assert.doesNotMatch(e.access.text(),/12 秒|补刀增加/);
});
