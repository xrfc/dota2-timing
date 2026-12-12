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
function boot(query = "") {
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
  const script = vm.createContext({URL,URLSearchParams,document:{getElementById:id => e[id],createElement:() => new Element()},
    Image:class { async decode() {} },window:{location:new URL("http://127.0.0.1/" + query),history:{replaceState:(a,b,url) => urls.push(String(url))},addEventListener:(key,handler) => {handlers[key]=handler;}},
    fetch:async route => { calls.push(route); return {ok:true,json:() => records[route]}; }});
  vm.runInContext(source,script);
  return {e,calls,urls,records,script,handlers};
}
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
  await e.totals.click(); assert.equal(e.summary.hidden,false); assert.match(e["summary-data"].text,/接线后补刀增量为 0 2/);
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
  const {e,script,handlers,calls} = boot("?case=wave-1#second=41"); await flush();
  vm.runInContext('window.carryMaps={clearForeignOrigin(){},lastHit(){}}',script);
  vm.runInContext('window.location.hash="second=41&target=missing"',script);
  handlers.hashchange();
  assert.equal(e.clip.hidden,true); assert.equal(e.wave.hidden,true);
  assert.match(e.notice.text,/缺失/);
  vm.runInContext('window.location.hash="second=41&target=enemy-2"',script);
  handlers.hashchange();
  assert.equal(e.clip.hidden,false); assert.equal(e.wave.hidden,false);
  assert.equal(e.notice.text,""); assert.equal(e.target.value,"enemy-2");
  assert.equal(e.result.hidden,true);
  assert.equal(calls.some(url => url.startsWith("/after/")),false);
});
