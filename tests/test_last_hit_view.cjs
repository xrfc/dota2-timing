// Exercise the shipped viewer with deliberately conflicting hidden coordinates
// and delayed case responses. Run with node --test tests/test_last_hit_view.cjs.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dir = path.join(__dirname, "../src/dota_items/workflow/last_hit_ui");
const html = fs.readFileSync(path.join(dir,"index.html"),"utf8");
const source = fs.readFileSync(path.join(dir,"app.js"),"utf8");
const navigation = fs.readFileSync(path.join(dir,"../carry_map_ui/navigation.js"),"utf8");
const flush = () => new Promise(resolve => setImmediate(resolve));
class Element {
  children = [];
  attrs = {};
  textContent = "";
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; this.value = items[0]?.value; }
  setAttribute(k,v) { this.attrs[k] = v; }
  getContext() { return null; }
  get text() { return [this.textContent,...this.children.map(c => c.text)].join(" "); }
  click() { if (!this.disabled) return this.onclick?.(); }
}
function boot(query = "", integrated = false) {
  const calls = [], e = {}, urls = [], handlers = {};
  for (const [tag,id] of html.matchAll(/<[^>]+ id="([^"]+)"[^>]*>/g)) {
    e[id] = new Element(); e[id].hidden = /\bhidden\b/.test(tag); e[id].disabled = /\bdisabled\b/.test(tag);
  }
  const cases = [1,2].map(i => ({id:"wave-" + i,match:i,actor:"hero",team:2,t:30}));
  const records = {
    "/catalog.json":{cases,hero_names:{hero:"一号位",foe:"敌人"}},
    "/terrain.json":{north_up:true,bounds:{min_x:-1000,max_x:1000,min_y:-1000,max_y:1000}},
    "/summary.json":{processed_matches:140,cases:2,matches:2,screening:{anchors:12,arrived:11,counted:10,zero:2,positive:8}}
  };
  for (const row of cases) {
    const enemy = {id:"foe",status:"hidden",x:9876,y:9876,last:{x:23,y:24,t:39}};
    const target = {id:"enemy-1",name:"ranged",kind:"ranged",hp:30,max_hp:200,range:125,
      distance:150,step:25,status:"step",damage:{low:50,high:65,basis:"伤害上界参照"},hp_band:"within_low",
      risk:{ally:null,enemies:[{id:"foe",kind:"last",age:2,origin:520,at_point:510}],unseen:5}};
    const second = t => ({t,observed:true,actor:{id:"hero",x:10,y:10,range:125},ally:null,
      enemies:[enemy,{id:"other",status:"unknown",last:{t:200,x:9876,y:9876}}],
      creeps:[],targets:t === 41 ? [target,{...target,id:"enemy-2",hp:10}] : []});
    const b = {...row,entry:41,start:40,end:42,fingerprint:"hash-" + row.id,seconds:[40,41,42].map(second)};
    records["/before/" + row.id + ".json"] = b;
    records["/after/" + row.id + ".json"] = {id:row.id,match:b.match,team:b.team,start:b.start,entry:b.entry,end:b.end,
      before_sha256:b.fingerprint,last_hits:0,damage_events:1,cohort_ids:["enemy-1"],
      seconds:b.seconds.map(s => ({t:s.t,observed:true,lh:12,delta:0,creeps:[{id:"enemy-1",hp:30}],damage:[{target:"ranged",value:33}]}))};
  }
  if (integrated) {
    e["map-links"] = new Element();
    for (const row of cases) {
      const [target] = records["/before/" + row.id + ".json"].seconds[1].targets;
      Object.assign(target, {distance:100,step:0,status:"in_range"});
      records["links/" + row.id] = {targets:[[41,target.id]],preferred:[41,target.id],entry:41};
    }
  }
  const script = vm.createContext({URL,URLSearchParams,document:{getElementById:id => e[id],createElement:() => new Element()},
    Image:class { async decode() {} },window:{location:new URL("http://127.0.0.1/" + query),history:{replaceState:(a,b,url) => urls.push(String(url))},addEventListener:(key,handler) => {handlers[key]=handler;}},
    fetch:async route => { calls.push(route); return {ok:true,json:() => records[route.replace(/^\.\//,"/")]}; }});
  script.window.history.replaceState = (a,b,url) => {
    urls.push(String(url));
    script.window.location.href = url.href;
  };
  if (integrated) {
    vm.runInContext(navigation,script);
  }
  vm.runInContext(source,script);
  return {e,calls,urls,records,script,handlers};
}
test("only this window's verified reveal enables its exact arrival link", async () => {
  const query = "window/?case=wave-1&waveSecond=90&revealed=1&world=1#second=41&target=enemy-1";
  const {e,calls,records,handlers,script} = boot(query, true);
  const links = e["map-links"];
  await flush();
  assert.equal(e.clip.hidden,false);
  assert.equal(e.result.hidden,true);
  assert.equal(links.hidden,true);
  assert.match(html,/按事后结果选出/);
  assert.doesNotMatch(html,/增量为 0/);
  assert.match(e.wave.href,/revealed=1/);
  await e.next.click(); await flush();
  assert.equal(e.moment.value,"wave-2");
  assert.equal(e.result.hidden,true);
  assert.equal(links.hidden,true);
  assert.doesNotMatch(e.wave.href,/revealed/);
  e.forward.click(); e.back.click();
  e.target.value="enemy-2"; e.target.onchange();
  e.target.value="enemy-1"; e.target.onchange();
  assert(!calls.some(p => p.includes("after/") || p.startsWith("links/")));
  const replay = records["/after/wave-2.json"];
  records["/after/wave-2.json"] = {...replay,before_sha256:"stale"};
  await e.reveal.click(); await flush();
  assert.equal(e.result.hidden,true);
  assert(!calls.some(p => p.startsWith("links/")));
  records["/after/wave-2.json"] = replay;
  await e.reveal.click(); await flush();
  assert.equal(e.result.hidden,false);
  assert.deepEqual(calls.filter(p => p.startsWith("links/")),["links/wave-2"]);
  assert.equal(links.hidden,false);
  assert.match(links.children[0].href,/\/arrival\/\?case=wave-2#second=41&target=enemy-1$/);
  e.target.value="enemy-2"; e.target.onchange(); await flush();
  assert.equal(links.hidden,true);
  e.target.value="enemy-1"; e.target.onchange(); await flush();
  assert.equal(links.hidden,false);
  vm.runInContext('window.location.hash="second=41"',script);
  handlers.hashchange(); await flush();
  assert.equal(e.result.hidden,true);
  assert.equal(links.hidden,true);
  assert.equal(links.children.length,0);
});

test("a pending arrival lookup cannot reappear during a case change", async () => {
  const {e,records,calls} = boot("window/?case=wave-1", true);
  const panel = e["map-links"], a = records["links/wave-1"], b = records["/before/wave-2.json"];
  let finishLink, finishBefore;
  records["links/wave-1"] = new Promise(resolve => { finishLink = resolve; });
  records["/before/wave-2.json"] = new Promise(resolve => { finishBefore = resolve; });
  await flush(); await e.reveal.click();
  assert(calls.includes("links/wave-1"));
  const switching = e.next.click();
  finishLink(a); await flush();
  assert.equal(panel.hidden,true);
  assert.equal(panel.children.length,0);
  finishBefore(b); await switching; await flush();
  assert.equal(e.clip.hidden,false);
  assert.equal(panel.hidden,true);
  assert(!calls.includes("links/wave-2"));
});
test("arrival time, visible targets and only the historical position of a missing enemy", async () => {
  const {e,calls,urls} = boot(); await flush();
  assert.deepEqual(calls,["/catalog.json","/terrain.json","/before/wave-1.json"]);
  assert.equal(e.clip.hidden,false); assert.equal(e.result.hidden,true);
  assert.equal(e.clock.text,"0:41"); assert.match(e.wave.href,/18776\/\?case=wave-1$/);
  assert.match(e.basis.text,/区间端点约 1 点.*取整余量/);
  assert.equal(e.target.children.length,2); assert.match(e.swing.text,/还需前移 25 单位/);
  assert.match(e.enemies.text,/0:39 · 2 秒前.*23，24/);
  assert.doesNotMatch(e.enemies.text,/9876|3:20/); assert.match(e.enemies.text,/最后位置未知/);
  assert.match(e.risk.text,/520 → 510/);
  e.target.value="enemy-2"; e.target.onchange();
  assert.match(e.swing.text,/10 \/ 200/);
  e.forward.click(); assert.equal(e.clock.text,"0:42");
  assert.equal(e.target.disabled,true); assert.match(e.verdict.text,/没有观察到/);
  assert(!calls.some(p => p.startsWith("/after/") || p === "/summary.json"));
  e.back.click(); await e.reveal.click();
  assert.equal(e.result.hidden,false); assert.match(e.actual.text,/整窗补刀增量 0/); assert.match(e.actual.text,/原波已核对的敌兵/);
  assert.match(e["actual-note"].text,/兵种/);
  await e.totals.click(); assert.equal(e.summary.hidden,false); assert.match(e["summary-data"].text,/交汇至窗末补刀增量为 0 2/);
  await e.next.click(); assert.equal(e.result.hidden,true); assert.equal(e.summary.hidden,true);
  assert.match(urls.at(-1),/case=wave-2#second=41/);
});
test("a mismatched receipt or a late response cannot reveal another case", async () => {
  const {e,records} = boot("?case=wave-2"); await flush();
  assert.equal(e.moment.value,"wave-2");
  const endpoint="/after/wave-2.json", original=records[endpoint];
  for (const replacement of [{id:"wave-1"},{before_sha256:"wrong"},{entry:40},{team:3},{end:43},{seconds:[]},
    {seconds:original.seconds.map(s => ({...s,t:s.t + 1}))}]) {
    records[endpoint]={...original,...replacement};
    await e.reveal.click(); assert.equal(e.result.hidden,true); assert.match(e.notice.text,/不匹配/);
  }
  let resolve;
  records[endpoint]=new Promise(done => {resolve=done;});
  const pending=e.reveal.click(); await e.prev.click(); resolve(original); await pending;
  assert.equal(e.moment.value,"wave-1"); assert.equal(e.result.hidden,true);
  await e.reveal.click(); assert.equal(e.result.hidden,false);
});

test("a link can open the precise observed second and creep", async () => {
  const {e,calls} = boot("?case=wave-2#second=41&target=enemy-2"); await flush();
  assert.equal(e.clock.text,"0:41"); assert.equal(e.target.value,"enemy-2");
  assert.equal(e.result.hidden,true); assert.deepEqual(calls,["/catalog.json","/terrain.json","/before/wave-2.json"]);
});

test("the nearest opposing tier-one site uses the same six workshop building origins as the terrain", async () => {
  const {script,e} = boot();
  await flush();
  // Workshop mapdata.json 6a5b63be1305a7e284b5716ac26fdfdb6c0eeed3362a1668547624632a7c256d.
  const sites = [[3,4860,-6379,"下路"],[3,-6336,1856,"上路"],[3,-1234,-1232,"中路"],
    [2,-5275,6036,"上路"],[2,832,848,"中路"],[2,6269,-2240,"下路"]];
  for (const [carryTeam,x,y,lane] of sites) {
    const site = vm.runInContext("nearestTower(" + carryTeam + ",{x:" + x + ",y:" + y + "})",script);
    assert.deepEqual([site.x,site.y,site.lane],[x,y,lane]);
  }
  assert.match(e.risk.text,/敌方中路一塔原址/);
});

test("the first sentence pairs reach and health, including uncertain rolls and missing damage", async () => {
  const {script} = boot(); await flush();
  function summary(status,hp_band) {
    const frame = {observed:true,actor:{x:1,y:1}}, target = {status,hp_band,step:25};
    return vm.runInContext("verdict(" + JSON.stringify(frame) + "," + JSON.stringify(target) + ")",script);
  }
  assert.match(summary("in_range","within_low"),/原地有一刀可试.*不高于参考伤害下界/);
  assert.match(summary("in_range","above_high"),/原地够得着.*高于参考伤害上界/);
  assert.match(summary("step","within_low"),/不高于参考伤害下界.*先前移 25/);
  assert.match(summary("step","within_roll"),/前移.*伤害浮动/);
  assert.match(summary("step","unknown"),/前移.*伤害证据不足/);
  assert.match(summary("unknown","unknown"),/出刀距离缺证.*伤害证据不足/);
});

test("following another bookmark in the same case selects that second and hides revealed results", async () => {
  const {e,script,handlers,calls}=boot("?case=wave-1#second=41"); await flush();
  await e.reveal.click(); assert.equal(e.result.hidden,false);
  vm.runInContext('window.location.hash="second=42"',script); handlers.hashchange();
  assert.equal(e.clock.text,"0:42"); assert.equal(e.result.hidden,true);
  assert.equal(calls.filter(route => route.startsWith("/after/")).length,1);
});

test("a valid deep link restores the wave link after a missing target", async () => {
  const {e,script,handlers,calls} = boot("window/?case=wave-1#second=41",true); await flush();
  vm.runInContext('window.location.hash="second=41&target=missing"',script);
  handlers.hashchange();
  assert.equal(e.clip.hidden,true); assert.equal(e.wave.hidden,true);
  assert.match(e.notice.text,/缺失/);
  vm.runInContext('window.location.hash="second=41&target=enemy-2"',script);
  handlers.hashchange();
  assert.equal(e.clip.hidden,false); assert.equal(e.wave.hidden,false);
  assert.equal(e.notice.text,""); assert.equal(e.target.value,"enemy-2");
  assert.equal(e.result.hidden,true);
  assert.equal(calls.some(url => url.includes("/after/")),false);
});

test("integrated window rejects missing or ambiguous seconds and targets without fallback", async () => {
  for (const fragment of [
      "target=enemy-2", "second=41&target=", "second=41&target=enemy-1&target=enemy-2",
      "second=41&second=42", "second=41.0&target=enemy-1", "second=40&target=enemy-1"
  ]) {
    const {e,calls,handlers,script} = boot("window/?case=wave-1#" + fragment, true);
    await flush();
    assert.equal(e.clip.hidden,true,fragment);
    assert.equal(e.wave.hidden,true);
    assert.equal(e.notice.hidden,false);
    assert.equal(script.window.location.hash,"#" + fragment);
    vm.runInContext('window.location.hash="second=41&target=enemy-2"',script);
    handlers.hashchange();
    assert.equal(e.target.value,"enemy-2");
    assert.equal(e.clip.hidden,false);
    assert.equal(e.notice.hidden,true);
    assert.equal(e["map-links"].hidden,true);
    assert(!calls.some(p => p.includes("after/") || p.startsWith("links/")));
  }
});

test("a newer same-case bookmark wins while the first snapshot is loading", async () => {
  const {e,calls,records,handlers,script} = boot("window/?case=wave-1#second=41&target=enemy-2", true);
  const key = "/before/wave-1.json", scene = records[key];
  let finish;
  records[key] = new Promise(resolve => { finish = resolve; });
  await flush();
  assert(calls.some(p => p.endsWith(key)));
  vm.runInContext('window.location.hash="second=42"',script);
  handlers.hashchange();
  finish(scene); await flush();
  assert.equal(script.window.location.hash,"#second=42");
  assert.equal(e.target.disabled,true);
  assert.equal(e["map-links"].hidden,true);
});

test("a previous window's pending summary cannot unlock or reveal the new one", async () => {
  const {e,calls,records} = boot("window/?case=wave-1",true);
  await flush();
  assert.equal(e.totals.disabled,true);
  await e.totals.onclick();
  assert(!calls.some(p => p.endsWith("/summary.json")));
  await e.reveal.click();
  assert.equal(e.totals.disabled,false);
  let resolve;
  const data = records["/summary.json"];
  records["/summary.json"] = new Promise(finish => { resolve = finish; });
  const pending = e.totals.click();
  await e.next.click(); await flush();
  resolve(data); await pending;
  assert.equal(e.summary.hidden,true);
  assert.equal(e.totals.disabled,true);
  assert.equal(e.result.hidden,true);
  await e.reveal.click(); await e.totals.click();
  assert.equal(e.summary.hidden,false);
});

for (const integrated of [false, true]) {
  const mode = integrated ? "integrated" : "standalone";
  test(mode + " separates the first counter from the following log intervals", async () => {
    const {e, records, calls} = boot("window/?case=wave-1#second=40", integrated);
    const after = records["/after/wave-1.json"];
    const [first, middle, end] = after.seconds;
    Object.assign(first,{damage:[], delta:null, attack_clock_advanced:null});
    Object.assign(middle,{damage:[
      {t:40,tick:1200,target:"foe_ranged",value:17,attack:"named_inflictor",inflictor:"test_spell"},
      {t:40,tick:1201,target:"foe_melee",value:33,attack:"no_named_inflictor",inflictor:null}
    ],attack_clock_advanced:true});
    Object.assign(end,{damage:[],attack_clock_advanced:false});
    after.damage_events = 2;
    await flush();
    assert.equal(e.result.hidden,true);
    assert(!calls.some(p=>p.includes("/after/")));
    await e.reveal.click();
    assert.equal(e.result.hidden,false);
    assert.match(e.actual.text,/首帧是比较基准/);
    assert.match(e.actual.text,/采样时补刀计数 12/);
    assert.doesNotMatch(e.actual.text,/未见对应|比较区间|最近攻击时间|两帧补刀增量/);
    e.forward.click();
    assert.match(e.actual.text,/0:40 采样后至 0:41 采样前/);
    assert.match(e.actual.text,/两帧补刀增量 0/);
    assert.match(e.actual.text,/最近攻击时间 有推进/);
    assert.match(e.actual.text,/远程兵 · 17 伤害 · 来源 test_spell/);
    assert.match(e.actual.text,/近战兵 · 33 伤害 · 未注明来源/);
    assert.doesNotMatch(e.actual.text,/当秒打兵伤害|当秒计数增量/);
    assert.match(e["actual-note"].text,/不指明目标.*兵种.*不能认定是普攻/);
    e.forward.click();
    assert.match(e.actual.text,/0:41 采样后至 0:42 采样前/);
    assert.match(e.actual.text,/最近攻击时间 未推进/);
    assert.match(e.actual.text,/未见对应记录/);
    assert.doesNotMatch(e.actual.text,/test_spell/);
  });
  test(mode + " a missing adjacent sample does not imply no damage or an unchanged clock", async () => {
    const {e,records}=boot("window/?case=wave-1#second=41",integrated);
    const [,middle,end]=records["/after/wave-1.json"].seconds;
    Object.assign(middle,{observed:false,damage:[],lh:null,delta:null,attack_clock_advanced:null});
    Object.assign(end,{observed:true,damage:[],delta:null,attack_clock_advanced:null});
    await flush(); await e.reveal.click();
    for (const second of [41,42]) {
      assert.equal(e.clock.text,"0:"+second);
      assert.match(e.actual.text,/两帧补刀增量 未知.*最近攻击时间 未知.*采样缺失/);
      assert.doesNotMatch(e.actual.text,/未见对应记录|未推进/);
      if(second===41) e.forward.click();
    }
  });
}

for (const integrated of [false,true]) {
  const mode = integrated ? "integrated" : "standalone";
  const prefix = integrated ? "window/" : "";

  test(mode+" invalid second or target never silently selects the first creep",async()=>{
    for (const mark of ["target=enemy-1","second=42&target=enemy-1","second=41&target=other",
      "second=41&target=enemy-2&target=enemy-1","second=41&second=40","second=041","second="]) {
      const {e,urls,calls,handlers,script}=boot(prefix+"?case=wave-1#"+mark,integrated);
      await flush();
      assert.equal(e.clip.hidden,true,mark);
      assert.equal(e.wave.hidden,true);
      assert.equal(e.notice.hidden,false);
      assert.equal(urls.length,0);
      assert.equal(script.window.location.hash,"#"+mark);
      script.window.location.hash="second=41&target=enemy-2";
      handlers.hashchange(); await flush();
      assert.equal(e.clip.hidden,false);
      assert.equal(e.target.value,"enemy-2");
      assert.equal(e.result.hidden,true);
      assert.equal(e.notice.hidden,true);
      assert(!calls.some(p=>p.includes("after/") || p.startsWith("links/")));
    }
  });

  test(mode+" the latest valid bookmark wins during first load and during pending next", async()=>{
    const {e,calls,records,handlers,script}=boot(prefix+"?case=wave-1#second=41&target=enemy-2",integrated);
    const key="/before/wave-1.json", first=records[key];
    let finish;
    records[key]=new Promise(resolve=>{finish=resolve;});
    await flush();
    script.window.location.hash="second=42";
    handlers.hashchange();
    finish(first); await flush();
    assert.equal(e.clock.text,"0:42");
    assert.equal(e.target.disabled,true);
    const second=records["/before/wave-2.json"];
    records["/before/wave-2.json"]=new Promise(resolve=>{finish=resolve;});
    const pending=e.next.click();
    assert(calls.some(url=>url.endsWith("/before/wave-2.json")));
    assert.equal(script.window.location.searchParams.get("case"),"wave-2");
    assert.equal(script.window.location.hash,"");
    script.window.location.hash="second=41&target=enemy-2";
    handlers.hashchange();
    await flush();
    finish(second); await pending; await flush();
    assert.equal(e.moment.value,"wave-2");
    assert.equal(e.target.value,"enemy-2");
    assert.equal(e.result.hidden,true);
    assert(!calls.some(url=>url.includes("after/") || url.startsWith("links/")));
  });

  test(mode+" a bookmark invalidates an in-flight reveal and allows an explicit retry",async()=>{
    const {e,records,handlers,script,calls}=boot(prefix+"?case=wave-1#second=41&target=enemy-1",integrated);
    await flush();
    const key="/after/wave-1.json", replay=records[key];
    let finish;
    records[key]=new Promise(resolve=>{finish=resolve;});
    const pending=e.reveal.click();
    script.window.location.hash="second=41&target=missing";
    handlers.hashchange();
    finish(replay); await pending; await flush();
    assert.equal(e.clip.hidden,true);
    assert.equal(e.result.hidden,true);
    assert.equal(e.notice.hidden,false);
    script.window.location.hash="second=41&target=enemy-2";
    handlers.hashchange(); await flush();
    assert.equal(e.result.hidden,true);
    assert.equal(e.target.value,"enemy-2");
    assert.equal(calls.filter(url=>url.includes("after/")).length,1);
    assert(!calls.some(url=>url.startsWith("links/")));
    await e.reveal.click();
    assert.equal(e.result.hidden,false);
    assert.equal(calls.filter(url=>url.includes("after/")).length,2);
  });
}

for (const different of [false,true]) {
  test("window history returns to the correct match once, hash changed="+different,async()=>{
    const {e,calls,handlers,script}=boot("window/?case=wave-1#second=40",true);
    await flush();
    const initial=script.window.location.href;
    // A bookmark creates another entry. Next then replaces that entry with B.
    script.window.location.hash="second=41&target=enemy-2";
    handlers.popstate?.(); handlers.hashchange();
    await flush();
    await e.next.click();
    if (!different) e.back.click(); // same second, no target in either match
    await e.reveal.click(); await flush();
    assert(!e.result.hidden);
    assert.equal(e.moment.value,"wave-2");
    assert.equal(script.window.location.hash!==new URL(initial).hash,different);
    const base=calls.length;
    script.window.location.href=initial;
    handlers.popstate?.();
    if (different) handlers.hashchange();
    await flush();
    assert.equal(e.moment.value,"wave-1");
    assert.equal(e.clock.text,"0:40");
    assert(e.result.hidden && e.summary.hidden && e.totals.disabled && e["map-links"].hidden);
    assert.match(e.wave.href,/case=wave-1$/);
    assert.deepEqual(calls.slice(base),["./before/wave-1.json"]);
  });
}

for (const integrated of [false, true]) {
  const mode = integrated ? "integrated" : "standalone";
  test(mode + " first contact stays out of earlier frames until a verified reveal", async () => {
    const {e,calls,records,script,handlers} = boot((integrated ? "window/" : "") + "?case=wave-1#second=40", integrated);
    await flush();
    function earlier() {
      assert.equal(e.clock.text, "0:40");
      assert.equal(e.result.hidden, true);
      assert.match(e.window.text, /采样 0:40–0:42/);
      assert.doesNotMatch(e.window.text + e.heading.text, /接线|0:41/);
    }
    earlier();
    e.forward.click();
    assert.match(e.window.text, /接线 0:41/);
    e.forward.click();
    assert.match(e.window.text, /接线 0:41/);
    e.time.value = "0"; e.time.oninput();
    earlier();
    assert(!calls.some(path => path.includes("/after/") || path.startsWith("links/")));
    const key = "/after/wave-1.json", replay = records[key];
    records[key] = {...replay, entry:42};
    await e.reveal.click();
    earlier();
    records[key] = replay;
    await e.reveal.click();
    assert.equal(e.result.hidden, false);
    assert.match(e.window.text, /接线 0:41/);
    e.forward.click(); e.back.click();
    assert.match(e.window.text, /接线 0:41/);
    // A duplicate event at the same address should not change the reveal.
    handlers.hashchange();
    assert.equal(e.result.hidden, false);
    script.window.location.hash = "second=41&target=enemy-2";
    handlers.hashchange();
    assert.equal(e.result.hidden, true);
    assert.equal(e.target.value, "enemy-2");
    script.window.location.hash = "second=40";
    handlers.hashchange();
    earlier();
  });
}

test("enemy visibility and historical positions stay distinct from current localization", async () => {
  const {e,records} = boot();
  const frame = records["/before/wave-1.json"].seconds[1];
  frame.enemies.push(
    {id:"live",status:"visible",x:12,y:13},
    {id:"unlocated",status:"unlocated",last:{t:38,x:10,y:11}},
    {id:"unknown",status:"unknown",last:{t:37,x:14,y:15}}
  );
  frame.targets[0].risk.unseen = 4;
  await flush();
  const rows = e.enemies.children.map(item => item.text);
  assert.match(rows[0], /当前视野外.*0:39 · 2 秒前.*23，24/);
  assert.match(rows[1], /可见性未知.*最后位置未知/);
  assert.match(rows[2], /当前可见.*12，13/);
  assert.match(rows[3], /标记可见，缺少当前定位.*0:38.*10，11/);
  assert.match(rows[4], /可见性未知.*0:37.*14，15/);
  assert.deepEqual(e.enemies.children.map(item => item.className), ["","","live","",""]);
  assert.doesNotMatch(e.enemies.text, /9876|3:20/);
  assert.match(e.risk.text, /2 秒前的位置.*520 → 510/);
  assert.match(e.risk.text, /当秒无法定位的敌人 4 名/);
  assert.doesNotMatch(e.risk.text, /当前未露头/);
});

for (const integrated of [false,true]) {
  const prefix=integrated ? "window/" : "";
  test("next window owns the URL on failure and reload, integrated="+integrated,async()=>{
    const {e,records,script}=boot(prefix+"?case=wave-1#second=41&target=enemy-2",integrated);
    await flush();
    await e.reveal.click();
    let fail;
    records["/before/wave-2.json"]=new Promise((_,reject)=>{fail=reject;});
    const waiting=e.next.click();
    const loc=script.window.location;
    assert.equal(loc.search,"?case=wave-2");
    assert.equal(loc.hash,"");
    assert.equal(e.target.children.length,0);
    assert(e.result.hidden && e.clip.hidden && e.wave.hidden);
    fail(Error("模拟中断"));
    await waiting;
    assert.equal(e.moment.value,"wave-2");
    assert.match(e.notice.text,/模拟中断/);
    const reload=boot(prefix+loc.search+loc.hash,integrated);
    await flush();
    assert.equal(reload.e.moment.value,"wave-2");
    assert(reload.e.result.hidden && !reload.e.clip.hidden);
  });

  test("ambiguous case cancels navigation before revealing a stale target, integrated="+integrated,async()=>{
    const {e,script,calls,handlers}=boot(prefix+"?case=wave-1&case=wave-1",integrated);
    await flush();
    assert(e.clip.hidden);
    assert(!calls.some(v=>v.includes("/before/")));
    script.window.location.search="?case=wave-2";
    handlers.popstate();
    await flush();
    assert(!e.clip.hidden);
    assert.equal(e.moment.value,"wave-2");
  });
}

test("three windows in rapid succession cannot show either earlier response",async()=>{
  const {e,records,handlers,script}=boot("window/?case=wave-1",true);
  const b=records["/before/wave-2.json"];
  const third={...b,id:"wave-3",match:3};
  records["/catalog.json"].cases.push(third);
  records["/before/wave-3.json"]=third;
  const releases=[];
  for (const key of ["/before/wave-1.json","/before/wave-2.json"]) {
    const original=records[key];
    records[key]=new Promise(ok=>releases.push(()=>ok(original)));
  }
  await flush();
  const second=e.next.click();
  const thirdRead=e.next.click();
  await thirdRead;
  script.window.location.hash="second=41&target=enemy-2";
  handlers.hashchange();
  releases[1]();
  await second;
  releases[0]();
  await flush();
  assert.equal(e.moment.value,"wave-3");
  assert.equal(e.target.value,"enemy-2");
  assert.equal(script.window.location.search,"?case=wave-3");
  assert(!e.clip.hidden && e.result.hidden);
});
