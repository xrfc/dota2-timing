const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dir = path.join(__dirname, "../src/dota_items/workflow/attack_arrival_ui");
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
const source = fs.readFileSync(path.join(dir, "app.js"), "utf8");
const flush = () => new Promise(resolve => setImmediate(resolve));
class Element {
  children = [];
  attrs = {};
  textContent = "";
  append(...items) {
    this.children.push(...items);
  }
  replaceChildren(...items) {
    this.children = items;
    this.value = items[0]?.value;
  }
  setAttribute(key, value) {
    this.attrs[key] = value;
  }
  getContext() {
    return null;
  }
  get text() {
    return [this.textContent, ...this.children.map(el => el.text)].join(" ");
  }
  click() {
    if (!this.disabled) return this.onclick?.();
  }
}
function fixture() {
  const cases = ["first", "second"].map((id, i) => ({
    id,
    match: i,
    team: 2,
    actor: "carry",
    t: 31,
    targets: [[37, "left"], [38, "right"]]
  }));
  const records = {
    "/catalog.json": {
      cases,
      hero_names: {
        carry: "一号位"
      },
      opening: {
        id: "second",
        second: 38,
        target: "right"
      }
    },
    "/terrain.json": {
      bounds: {
        min_x: -900,
        max_x: 900,
        min_y: -900,
        max_y: 900
      }
    },
    "/summary.json": {
      cases: 2,
      matches: 2,
      opportunities: 4,
      verdict_counts: {
        conditional_before: 2,
        unknown: 2
      }
    }
  };
  for (const row of cases) {
    const seconds = row.targets.map(([t, id]) => ({
      t,
      actor: {
        x: 5,
        y: 8,
        range: 150
      },
      targets: [{
        id,
        x: 12,
        y: 10,
        kind: "melee",
        status: "in_range",
        hp_band: "within_low",
        hp: 9,
        max_hp: 400,
        range: 150,
        distance: 7
      }],
      creeps: [],
      enemies: []
    }));
    records["/before/" + row.id + ".json"] = {
      ...row,
      fingerprint: "before-" + row.id,
      seconds
    };
    records["/after/" + row.id + ".json"] = {
      ...row,
      before_sha256: "before-" + row.id,
      opportunities: row.targets.map(([t, target]) => ({
        t,
        target,
        case_id: row.id,
        verdict: "unknown",
        headline: "暂时无法判定",
        detail: "同一采样间隔内缺少先后证据",
        components: {},
        timeline: [{
          kind: "anchor",
          status: "observed",
          lo: 0,
          hi: 0,
          label: "决策这一刻",
          point: {
            x: 5,
            y: 8
          }
        }, {
          kind: "arrival",
          status: "conditional",
          lo: .12,
          hi: .18,
          label: "假设立即出刀",
          detail: "按面向条件推算"
        }, {
          kind: "death",
          status: "unknown",
          lo: .18,
          hi: null,
          label: "兵仍可见",
          detail: "失去观测以后去向不明"
        }]
      }))
    };
  }
  return records;
}
function boot(records = fixture(), address = "", integrated = false) {
  const e = {},
    calls = [],
    handlers = {};
  for (const [tag, id] of html.matchAll(/<[^>]+ id="([^"]+)"[^>]*>/g)) {
    e[id] = new Element();
    e[id].hidden = /\bhidden\b/.test(tag);
  }
  const location = new URL("http://localhost:8088/" + address);
  const context = vm.createContext({
    document: {
      getElementById: id => e[id],
      createElement: () => new Element()
    },
    fetch: async p => {
      calls.push(p);
      return {
        ok: true,
        json: async () => records[integrated ? p.slice(1) : p]
      };
    },
    window: {
      location,
      history: {
        replaceState: (_, __, u) => {
          location.href = u.href;
        }
      },
      addEventListener: (type, cb) => {
        handlers[type] = cb;
      }
    },
    URL,
    URLSearchParams,
    Image: class {
      async decode() {}
    }
  });
  if (integrated) {
    const navigation = fs.readFileSync(path.join(dir, "../carry_map_ui/navigation.js"), "utf8");
    vm.runInContext(navigation, context);
  }
  vm.runInContext(source, context);
  return {
    e,
    calls,
    location,
    handlers,
    context
  };
}
test("opens the locally nominated target and separates filmed events, estimates and missing times", async () => {
  const {
    e,
    location,
    calls
  } = boot();
  await flush();
  assert.equal(e.clip.hidden, false);
  assert.equal(e.anchor.value, "38/right");
  assert.equal(e.moment.value, "second");
  assert.match(e.verdict.text, /无法判定/);
  assert.match(e.events.text, /录像记录/);
  assert.match(e.events.text, /条件估算/);
  assert.match(e.events.text, /≥ \+0.18 秒/);
  assert.match(e.parent.href, /18778.*case=second#second=38&target=right/);
  e.events.children[1].children[0].click();
  assert.match(e["event-detail"].text, /面向条件/);
  assert.match(e["map-event"].text, /缺少可定位/);
  e.anchor.value = "37/left";
  e.anchor.onchange();
  assert.match(location.hash, /second=37&target=left/);
  assert.equal(e.events.children[0].children[0].attrs["aria-pressed"], "true");
  assert(!calls.includes("/summary.json"));
  e.numbers.open = true;
  await e.numbers.ontoggle();
  assert.match(e.totals.text, /4 个/);
});
test("rejects swapped case, target, timing window and fingerprint", async () => {
  for (const change of [r => {
    r.team = 3;
  }, r => {
    r.before_sha256 = "other";
  }, r => {
    r.opportunities[0].target = "other";
  }, r => {
    r.opportunities[0].timeline[0].lo = 8;
  }, r => {
    r.opportunities.pop();
  }, r => {
    r.opportunities[0].case_id = "other";
  }]) {
    const records = fixture();
    change(records["/after/second.json"]);
    const {
      e
    } = boot(records);
    await flush();
    assert.equal(e.clip.hidden, true);
    assert.match(e.notice.text, /无法打开/);
  }
});
test("delayed reads cannot replace a later selected case; fragment navigation uses its exact pair", async () => {
  const records = fixture(),
    key = "/after/second.json",
    original = records[key];
  let resolve;
  records[key] = new Promise(done => {
    resolve = done;
  });
  const {
    e,
    location,
    handlers
  } = boot(records);
  await flush();
  e.prev.click();
  await flush();
  assert.equal(e.moment.value, "first");
  assert.equal(e.clip.hidden, false);
  resolve(original);
  await flush();
  assert.equal(e.moment.value, "first");
  assert.equal(e.clip.hidden, false);
  location.hash = "second=38&target=right";
  handlers.hashchange();
  await flush();
  assert.equal(e.anchor.value, "38/right");
  location.hash = "second=39&target=right";
  handlers.hashchange();
  await flush();
  assert.equal(e.clip.hidden, true);
});
test("hidden enemy observations use their last observed point and never a future sighting", async () => {
  const {
    context
  } = boot();
  await flush();
  assert.equal(vm.runInContext('contact({status:"hidden",x:999,y:999,last:{x:30,y:31,t:8}},10).p.x', context), 30);
  assert.equal(vm.runInContext('contact({status:"hidden",x:999,y:999,last:{x:30,y:31,t:11}},10)', context), null);
  assert.equal(vm.runInContext('contact({status:"hidden",x:999,y:999,last:{x:30,y:31,t:10}},10).live', context), false);
  for(const t of [-1,1.5,true,null]) {
    assert.equal(context.contact({status:"hidden",last:{x:30,y:31,t}},10),null);
  }
});
test("a melee attack has no projectile flight; time of an unavailable event remains distinct", async () => {
  const {
    context
  } = boot();
  await flush();
  const result = vm.runInContext('["flight","unseen"].map(k=>timing(k==="flight"?{duration_s:0}:{lo:null,hi:null}))', context);
  assert.deepEqual(Array.from(result), ["耗时 0 秒", "时间未知"]);
  assert.equal(context.timing({lo:0.0001,hi:0.0001}),"此后不足 0.001 秒");
  assert.equal(context.timing({lo:-0.0001,hi:-0.0001}),"此前不足 0.001 秒");
  assert.deepEqual(Array.from(vm.runInContext("[0,0.04,null].map(units)",context)),["0","不足 1","未知"]);
});
test("event controls and component shortcuts preserve the explicit evidence category", async () => {
  const records = fixture();
  const r = records["/after/second.json"].opportunities[1];
  r.components.arrival = r.timeline[1];
  const {
    e
  } = boot(records);
  await flush();
  assert.equal(e["back-event"].disabled, true);
  e["next-event"].click();
  assert.equal(e["event-count"].text, "2 / 3");
  assert.match(e["event-detail"].text, /按面向条件推算/);
  e["next-event"].click();
  assert.equal(e["next-event"].disabled, true);
  assert.match(e["event-detail"].text, /去向不明/);
  const arrivalShortcut = e.steps.children.find(row => row.children[0].text === "本刀到达");
  arrivalShortcut.children[0].click();
  assert.equal(e["event-count"].text, "2 / 3");
  assert.match(e["event-detail"].text, /按面向条件推算/);
});

test("integrated timing rejects duplicate or incomplete target links, then restores an exact pair", async () => {
  for (const hash of ["second=38&target=right&target=left", "second=38&second=37&target=right",
    "second=38.0&target=right", "second=38", "target=right", "second=38&target="]) {
    const {e,handlers,location,calls} = boot(fixture(), "arrival/?case=second#" + hash, true);
    await flush();
    assert.equal(e.clip.hidden, true, hash);
    assert.equal(e.parent.hidden, true);
    assert.equal(e.notice.hidden, false);
    assert(!calls.some(p => p.includes("/after/")));
    location.hash = "second=38&target=right";
    handlers.hashchange();
    await flush();
    assert.equal(e.clip.hidden,false);
    assert.equal(e.anchor.value,"38/right");
    assert.match(e.parent.href,/\/window\/\?case=second#second=38&target=right/);
  }
});

function traceCanvas(canvas) {
  const labels = [];
  let segments = 0;
  const ctx = new Proxy({
    measureText: s => ({width: s.length * 12}),
    fillText: s => labels.push(s),
    lineTo: () => ++segments
  }, {get: (obj, key) => obj[key] ?? (() => {})});
  Object.assign(canvas, {clientWidth: 880, clientHeight: 500, getContext: () => ctx});
  return button => {
    labels.length = segments = 0;
    button.click();
    return {labels: [...labels], segments};
  };
}

for (const integrated of [false, true]) {
  const mode = integrated ? "integrated" : "standalone";
  test(mode + " map distinguishes alerts, launch, removal and conditional flight", async () => {
    const records = fixture(), r = records["/after/second.json"].opportunities[1];
    const point = {x: 12, y: 10}, origin = {x: -35, y: 8};
    const shot = {status:"observed", kind:"projectile", origin, point, lo:0.1, hi:0.1};
    r.timeline = [r.timeline[0],
      {...shot, label:"本人的普攻弹道指向这只兵"},
      {...shot, label:"追踪弹道终止", detail:"销毁原因和是否造成伤害未知。"},
      {...shot, label:"目标出现躲避弹道消息"},
      {...shot, label:"远程普通攻击飞行参考", status:"conditional"},
      {...shot, label:"其他控制者对该兵的出伤提示", kind:"other_attack", origin:null},
      {...shot, label:"本人控制者对该兵的出伤提示", kind:"own_damage", origin:null},
      {...shot, label:"目标掉血 40 → 20", kind:"hp", origin:null},
      {...shot, label:"本人正补 4 → 5", kind:"last_hits", point:null, detail:"累计计数记录，不单独绑定此兵。"},
      {...shot, label:"未知弹道消息"},
      {...shot, label:"己方小兵的追踪弹道指向这只兵", point:null}
    ];
    const {e} = boot(records, "arrival/?case=second#second=38&target=right", integrated);
    await flush();
    const draw = traceCanvas(e.map);
    const pick = n => draw(e.events.children[n].children[0]);
    const launch = pick(1);
    assert.equal(launch.labels[0], "弹道目标");
    assert.equal(launch.segments, 3); // One source-target segment and two cross strokes.
    assert.match(e["map-event"].text, /不能确认命中/);
    assert.equal(pick(2).segments, 0);
    assert.match(e["map-event"].text, /终止位置和是否命中均未知/);
    assert.match(e["event-detail"].text, /销毁原因/);
    assert.equal(pick(3).segments, 0);
    assert.match(e["map-event"].text, /无法确定躲避/);
    assert.match(pick(4).labels[0], /试算.*弹道/);
    assert.match(e["map-event"].text, /条件试算/);
    for (const n of [5, 6]) {
      const hint = pick(n);
      assert.equal(hint.labels[0], n === 5 ? "其他控制者出伤提示" : "本人控制者出伤提示");
      assert.equal(hint.segments, 2);
      assert.match(e["map-event"].text, /施伤单位和方式未知/);
    }
    assert.equal(pick(7).labels[0], "血量变动");
    assert.equal(pick(8).labels[0], "本人正补计数");
    assert.match(e["event-detail"].text, /不单独绑定/);
    assert.equal(pick(9).segments, 0);
    assert.equal(pick(10).labels[0], "发射源");
  });

  test(mode + " last live sample never becomes a death marker", async () => {
    for (const known of [false, true]) {
      const records = fixture(), r = records["/after/second.json"].opportunities[1];
      const death = {kind:"death", status:known ? "observed" : "unknown",
        label:known ? "这只兵的死亡区间" : "未见同一实体的死亡端点",
        lo:0.18, hi:known ? 0.24 : null, point:{x:12,y:10}};
      r.components.death = r.timeline[2] = death;
      r.timeline.push({kind:"turn", status:"unknown", origin:{x:5,y:8}, point:death.point, label:"转身用时未知"});
      const {e} = boot(records, "arrival/?case=second#second=38&target=right", integrated);
      await flush();
      const draw = traceCanvas(e.map);
      const result = draw(e.steps.children.at(-1).children[0]);
      assert.equal(e["event-count"].text, "3 / 4");
      if (known) {
        assert.equal(result.labels[0], "生命记录终点");
        assert.match(e["death-time"].text, /0\.18 至 \+0\.24/);
        assert.match(e["map-event"].text, /零血、濒死或死亡/);
        assert.match(e["event-detail"].text,/末次存活.*无法区分/);
        assert.match(e.steps.text,/生命记录.*零血、濒死或死亡/);
      } else {
        assert.equal(result.segments, 0);
        assert.doesNotMatch(result.labels.join(" "), /死亡/);
        assert.match(e["death-time"].text, /≥ \+0\.18/);
        assert.match(e["map-event"].text, /只有末次存活/);
      }
      assert.equal(draw(e.events.children[3].children[0]).segments, 0);
      assert.doesNotMatch(e["map-event"].text, /青色标记/);
    }
  });

  test(mode + " only compares conditional arrival with the sampled life bounds",async()=>{
    for(const [verdict,lo,hi,reason] of [
      ["conditional_before",0.5,0.55,/早于末次存活/],
      ["conditional_late",0.04,0.11,/晚于生命记录终点/],
      ["unknown",0.14,0.22,/区间重叠/],
      ["unknown",0.18,null,/只有末次存活/],
      ["unknown",0.5,0.55,/射程/]
    ]){
      const records=fixture(), row=records["/after/second.json"].opportunities[1];
      row.verdict=verdict;
      row.held_in_range_until_release=verdict==="conditional_before";
      row.headline="按所列条件，这一刀赶不上录像中的死亡";
      row.detail="已核实这只兵死亡。";
      row.assumptions=["攻速","转身","弹速","旧版死亡假设"];
      row.components.arrival=row.timeline[1];
      row.components.death={kind:"death",status:hi===null?"unknown":"observed",
        label:"这只兵的死亡区间",detail:"已确认死亡",lo,hi,tick:242};
      row.timeline[2]={...row.components.death,label:"任意旧文字"};
      records["/summary.json"].verdict_counts={conditional_before:1,conditional_late:1,unknown:2};
      const original=JSON.stringify(records);
      const {e}=boot(records, "arrival/?case=second#second=38&target=right", integrated);
      await flush();
      assert.equal(e.clip.hidden,false);
      e.steps.children.at(-1).children[0].click();
      assert.equal(e["event-count"].text,"3 / 3");
      e.numbers.open=true;
      await e.numbers.ontoggle();
      assert.match(e.verdict.text+" "+e.reason.text,reason);
      assert.match(e.assumptions.text,/攻速.*转身.*弹速.*改操作/);
      assert.match(e.totals.text,/早于末次存活.*1 个兵秒.*晚于生命记录终点.*1 个兵秒.*2 个兵秒/);
      const shown=["verdict","reason","assumptions","death-label","events","event-detail",
        "map-event","steps","totals"].map(id=>e[id].text).join(" ");
      assert.doesNotMatch(shown,/兵死前|已核实这只兵死亡|赶不上录像中的死亡|确认死亡|死亡时间|死亡区间|旧版死亡假设|任意旧文字/);
      assert.equal(JSON.stringify(records),original);
    }
  });

  test(mode + " unresolved arrival preserves the exact reason and refuses conflicting endpoints",async()=>{
    for(const bad of [null,"mismatch","no upper bound","too early","wrong category"]){
      const records=fixture(), row=records["/after/second.json"].opportunities[1];
      row.components.arrival=row.timeline[1]={kind:"arrival",status:"unknown",lo:null,hi:null,
        label:"到达未知",detail:"可能仍在抬手"};
      row.detail="已核实这只兵死亡";
      row.components.death={kind:"death",status:"observed",lo:0.18,hi:0.19,tick:401};
      row.timeline[2]={...row.components.death};
      if(bad==="mismatch")row.timeline[2].tick++;
      if(bad==="no upper bound")row.components.death.hi=row.timeline[2].hi=null;
      if(bad==="too early")row.components.death.lo=row.timeline[2].lo=-0.1;
      if(bad==="wrong category")row.verdict="conditional_late";
      const {e}=boot(records,"arrival/?case=second#second=38&target=right",integrated);
      await flush();
      assert.equal(e.clip.hidden,!!bad);
      if(bad)assert.match(e.notice.text,/生命记录/);
      else {
        assert.match(e.reason.text,/可能仍在抬手/);
        assert.doesNotMatch(e.reason.text,/已核实这只兵死亡/);
      }
    }
  });
}

for (const integrated of [false,true]) {
  test((integrated?"integrated":"standalone")+" timing rejects ambiguous or absent anchors before loading the replay",async()=>{
    for (const mark of ["target=right","second=38&target=left","second=38&target=right&target=left",
      "second=38&second=37&target=right","second=038&target=right","second=38", "second=38&target="]) {
      const prefix=integrated?"arrival/":"";
      const {e,calls,location,handlers}=boot(fixture(),prefix+"?case=second#"+mark,integrated);
      await flush();
      assert.equal(e.clip.hidden,true,mark);
      assert.equal(e.parent.hidden,true);
      assert.equal(e.notice.hidden,false);
      assert.equal(location.hash,"#"+mark);
      assert(!calls.some(p=>p.includes("/after/") || p.includes("/before/")));
      location.hash="second=38&target=right";
      handlers.hashchange(); await flush();
      assert.equal(e.clip.hidden,false);
      assert.equal(e.anchor.value,"38/right");
      assert.match(e.parent.href,/case=second#second=38&target=right/);
    }
  });
}

for (const different of [false,true]) {
  test("arrival history restores one exact pair once, hash changed="+different,async()=>{
    const {e,calls,handlers,location}=boot(fixture(),"arrival/?case=first#second=37&target=left",true);
    await flush();
    const initial=location.href;
    location.hash="second=38&target=right";
    handlers.popstate?.(); handlers.hashchange();
    await flush();
    e.next.click(); await flush();
    if (different) {
      e.anchor.value="38/right"; e.anchor.onchange();
    }
    assert.equal(e.moment.value,"second");
    assert.equal(location.hash!==new URL(initial).hash,different);
    const base=calls.length;
    location.href=initial;
    handlers.popstate?.();
    if (different) handlers.hashchange();
    await flush();
    assert.equal(e.moment.value,"first");
    assert.equal(e.anchor.value,"37/left");
    assert.match(e.parent.href,/case=first#second=37&target=left$/);
    assert.deepEqual(calls.slice(base),["./before/first.json","./after/first.json"]);
  });
}

for (const integrated of [false,true]) {
  const mode = integrated ? "integrated" : "standalone";
  test(mode + " separates the commanded unit from the issuer, release and hit", async () => {
    const records = fixture(), result = records["/after/second.json"].opportunities[1];
    const row = {
      kind:"command", status:"observed", lo:0.1, hi:0.1, tick:111,
      label:"本人下令攻击这只兵",
      detail:"录像的攻击目标索引当时对应同一实体。下令后仍可能被取消。",
      origin:{x:5,y:8}, point:{x:12,y:10}
    };
    result.timeline = [result.timeline[0], row,
      {...row,label:"敌方拉比克下令攻击这只兵"},
      {...row,label:"己方近战兵下令攻击这只兵",point:null},
      {...row,label:"本人下令攻击这只兵",origin:null,point:null},
      {...row,status:"unknown"}
    ];
    const original=JSON.stringify(records);
    const {e,calls} = boot(records, "arrival/?case=second#second=38&target=right", integrated);
    await flush();
    assert.equal(e.clip.hidden,false);
    assert.doesNotMatch(e.events.text,/下令攻击/);
    const draw=traceCanvas(e.map);
    const pick = n=>draw(e.events.children[n].children[0]);
    for (const [i,unit] of [[1,"本例英雄"],[2,"敌方拉比克"],[3,"己方近战兵"]]) {
      const proof=pick(i);
      assert.equal(proof.labels[0],i===3 ? "受令单位" : "指令目标");
      assert.equal(proof.segments,2); // Only the cross. No release-to-target segment.
      for (const text of [e.events.children[i].text,e["map-event"].text]) {
        assert.ok(text.includes("受令单位为"+unit));
        assert.doesNotMatch(text,/下令攻击/);
      }
      assert.match(e.events.children[i].text,/录像记录/);
      assert.match(e["event-detail"].text,/无法确认下令人.*可能取消/);
      assert.match(e["map-event"].text,/不能确认出手或命中/);
      if(i!==3)assert.match(e["map-event"].text,/圆圈为受令单位，十字为指令目标/);
    }
    assert.equal(pick(4).segments,0);
    assert.match(e["map-event"].text,/缺少可定位/);
    assert.equal(pick(5).segments,0);
    assert.doesNotMatch(e["map-event"].text,/本人下令|本例英雄/);
    assert.match(e["event-detail"].text,/未核实/);
    assert.equal(e.verdict.text,"暂时无法判定");
    assert.equal(JSON.stringify(records),original);
    assert.equal(calls.filter(p=>p.includes("/after/")).length,1);
  });

  test(mode + " merged unresolved order units do not imply distinct orders or a common source", async () => {
    const records=fixture(), result=records["/after/second.json"].opportunities[1];
    const group={
      kind:"command", status:"observed", lo:0.1, hi:0.1,
      origin:null, point:{x:12,y:10},
      label:"来源未知单位下令攻击这只兵",
      detail:"同一单位多次下达同目标攻击指令，区间列出首尾，期间仍可能改令。"
    };
    result.timeline = [result.timeline[0],group,{...group,hi:0.2},
      {...group,hi:0.2,label:"本人下令攻击这只兵",origin:{x:5,y:8}},
      {...group,label:"未识别的旧说明",origin:{x:5,y:8}},
      {...group,detail:"录像的攻击目标索引当时对应同一实体。下令后仍可能被取消。"}
    ];
    const original=JSON.stringify(result);
    const {e}=boot(records,"arrival/?case=second#second=38&target=right",integrated);
    await flush();
    const draw=traceCanvas(e.map);
    for (const i of [1,2,4]) {
      const map=draw(e.events.children[i].children[0]);
      assert.equal(map.labels[0],"指令目标");
      assert.equal(map.segments,2);
      assert.match(e.events.children[i].text,/受令单位未知/);
      assert.match(e["map-event"].text,/受令单位未知/);
      assert.doesNotMatch(e["map-event"].text,/圆圈/);
      assert.match(e["event-detail"].text,/多条记录.*首尾.*无法确认受令单位是否相同/);
      assert.doesNotMatch(e["event-detail"].text,/同一单位多次|多次下令/);
    }
    assert.match(e.events.children[1].text,/\+0\.1 秒/);
    assert.match(e.events.children[2].text,/\+0\.1 至 \+0\.2 秒/);
    draw(e.events.children[3].children[0]);
    assert.match(e["map-event"].text,/受令单位为本例英雄/);
    assert.match(e["event-detail"].text,/多条记录.*首尾.*无法确认下令人/);
    assert.doesNotMatch(e["event-detail"].text,/受令单位是否相同/);
    draw(e.events.children[5].children[0]);
    assert.doesNotMatch(e["event-detail"].text,/多条记录|是否相同/);
    assert.equal(e["event-count"].text,"6 / 6");
    assert.equal(JSON.stringify(result),original);
  });
}

test("Only explicit offscreen map shortcuts move the viewport, retaining a useful keyboard target", async()=>{
  for (const integrated of [false,true]) {
    const records = fixture();
    const r = records["/after/second.json"].opportunities[1];
    r.timeline[1].point = {x:12,y:10};
    r.components.arrival = r.timeline[1];
    const address = integrated ? "arrival/?case=second#second=38&target=right" : "";
    const {e,context,location,calls} = boot(records,address,integrated);
    const {document,window} = context;
    window.innerWidth = 390;
    window.innerHeight = 844;
    const panel = document.createElement("section"), moves = [];
    let height = 660, visible = false;
    e.map.closest = selector=>selector===".map-panel"?panel:null;
    panel.getBoundingClientRect = ()=>({height});
    e.map.getBoundingClientRect = ()=>visible?{top:20,bottom:450}:{top:-630,bottom:-200};
    for (const [node,name] of [[panel,"panel"],[e.map,"map"]]) {
      node.focus = options=>{
        document.activeElement = node;
        moves.push([name,"focus",options?.preventScroll]);
      };
      node.scrollIntoView = options=>moves.push([name,"scroll",options?.block]);
    }
    await flush();
    const shortcut = e.steps.children.find(row=>row.children[0].text==="本刀到达").children[0];
    const initial = location.href, requests = calls.length;
    e.events.children[2].children[0].click();
    e["back-event"].click();
    e["next-event"].click();
    visible = true;
    document.activeElement = shortcut;
    shortcut.click();
    assert.equal(document.activeElement,shortcut);
    assert.deepEqual(moves,[]);
    e["back-event"].click();
    visible = false;
    shortcut.click();
    assert.equal(e["event-count"].text,"2 / 3");
    assert.match(e["map-event"].text,/假设立即出刀/);
    assert.equal(document.activeElement,panel);
    assert.equal(panel.tabIndex,-1);
    assert.equal(panel.attrs["aria-describedby"],"map-event");
    assert.deepEqual(moves,[["panel","focus",true],["panel","scroll","center"]]);
    moves.length = 0;
    height = 910;
    document.activeElement = null;
    shortcut.click();
    assert.deepEqual(moves,[["map","scroll","center"]]);
    assert.equal(document.activeElement,null);
    assert.equal(location.href,initial);
    assert.equal(calls.length,requests);
  }
});

for (const integrated of [false,true]) {
  test((integrated?"integrated":"standalone")+" destruction handle alone does not prove an exact shot",async()=>{
    const records=fixture(), r=records["/after/second.json"].opportunities[1];
    const old={kind:"projectile",status:"observed",label:"追踪弹道终止",lo:0.11,hi:0.11,
      origin:{x:-35,y:8},point:{x:12,y:10},detail:"与发射时的弹道编号 5 配对；销毁原因和是否造成伤害未知。"};
    r.timeline=[r.timeline[0],old];
    const {e}=boot(records,"arrival/?case=second#second=38&target=right",integrated);
    await flush();
    const line=e.events.children[1].children[0];
    assert.match(line.text,/同编号弹道销毁消息/);
    assert.equal(traceCanvas(e.map)(line).segments,0);
    assert.match(e["map-event"].text,/对应发射未核实.*是否命中均未知/);
    assert.match(e["event-detail"].text,/无法确认对应哪次发射/);
    assert.doesNotMatch(e["event-detail"].text,/配对/);
    assert.equal(old.label,"追踪弹道终止");
  });
}

test("blind review keeps private evidence out of prediction and qualifies feedback messages",async()=>{
  const content=fs.readFileSync(path.resolve(__dirname,"../scripts/arrival_blind.html"),"utf8");
  const body=content.split("<script>")[1].split("</script>")[0];
  const nodes={}, noop=()=>{};
  const styles=[];
  const canvas=new Proxy({},{get:(_,key)=>key==="stroke" || key==="fill"?()=>styles.push(key):noop});
  const getElementById=id=>nodes[id]??={
    reset:noop, getContext:()=>canvas,
    replaceChildren(...rows){this.rows=rows;}
  };
  const document={getElementById,createElement:()=>({})};
  const scene={team:2,second:86,actor:{name:"甲",x:4,y:8},target:{x:8,y:8},
    creeps:[],contacts:[
      {name:"乙",has_current_position:true,age:0,x:11,y:12},
      {name:"丙",has_current_position:false,age:0,x:21,y:22},
      {name:"丁",age:null}
    ],allies:[]};
  const view={step:"answer",scene,position:0,total:6};
  const calls=[];
  const fetch=async path=>{calls.push(path);return {ok:true,json:async()=>view};};
  const ctx=vm.createContext({document,window:{scrollTo:noop},fetch});
  vm.runInContext(body,ctx);
  await flush();
  assert.equal(nodes.evidence.hidden,true);
  assert.equal(nodes.events?.rows,undefined);
  assert.match(nodes.contacts.textContent,/乙（当前可见）.*丙（本秒最后露头，当前位置未知）.*丁（位置未知）/);
  assert.deepEqual(styles,["fill","stroke","fill","stroke"]);
  assert.deepEqual([{duration_s:0},{lo:0,hi:0},{lo:0.0001,hi:0.0001},{lo:0.04},{hi:0.12},
    {lo:-1,hi:0},{}].map(ctx.replayTime),
    ["耗时 0 秒","0 秒","此后不足 0.001 秒","≥ 0.04 秒","≤ 0.12 秒","-1 至 0 秒","时间未知"]);
  const command={kind:"command",status:"observed",label:"本人下令攻击这只兵",lo:0,hi:0};
  const shot={kind:"projectile",status:"observed",label:"追踪弹道终止",lo:0.1,hi:0.1};
  ctx.display({...view,step:"feedback",answer:{action:"a",reason:"b",change:"c"},
    replay:{headline:"条件",detail:"说明",assumptions:[],timeline:[
      command,{...command,label:"己方远程兵下令攻击这只兵"},
      {...command,label:"来源未知单位下令攻击这只兵"},{...command,status:"unknown"},
      shot,{...shot,label:"本人的普攻弹道指向这只兵"}]}});
  const labels=nodes.events.rows.map(row=>row.textContent);
  assert.equal(nodes.evidence.hidden,false);
  assert.match(labels[0],/受令单位为本例英雄.*下令人未知/);
  assert.match(labels[1],/受令单位为己方远程兵/);
  assert.match(labels[2],/受令单位未知/);
  assert.match(labels[3],/受令单位和下令人均未核实/);
  assert.match(labels[4],/同编号弹道销毁消息.*无法确认对应发射或是否命中/);
  assert.match(labels[5],/本人的普攻弹道指向这只兵/);
  assert.doesNotMatch(labels.join(""),/下令攻击这只兵|追踪弹道终止/);
  assert.deepEqual(calls,["/state"]);
});

for(const integrated of [false,true]) {
  const base=integrated?"arrival/":"";
  test("arrival changes case before the pair arrives and preserves it after read failure "+integrated, async()=>{
    const records=fixture();
    const {e,location}=boot(records,base+"?case=first#second=37&target=left",integrated);
    await flush();
    let fail;
    records["/after/second.json"]=new Promise((_,bad)=>{fail=bad;});
    e.next.click();
    assert.equal(location.search,"?case=second");
    assert.equal(location.hash,"");
    assert(e.clip.hidden && e.parent.hidden);
    assert.equal(e.anchor.children.length,0);
    assert.equal(e.steps.children.length,0);
    assert(e["back-event"].disabled && e["next-event"].disabled);
    fail(Error("测试中断"));
    await flush();
    assert.match(e.notice.textContent,/测试中断/);
    assert.equal(e.moment.value,"second");
    const reload=boot(fixture(),base+location.search+location.hash,integrated);
    await flush();
    assert(!reload.e.clip.hidden);
    assert.equal(reload.e.moment.value,"second");
  });

  test("duplicate cases and a newer target while reading, arrival "+integrated,async()=>{
    const records=fixture();
    const {e,calls,handlers,location}=boot(records,base+"?case=first&case=second",integrated);
    await flush();
    assert(e.clip.hidden);
    assert(!calls.some(path=>path.includes("before/")));
    location.search="?case=first";
    handlers.popstate();
    await flush();
    const key="/before/second.json",original=records[key];
    let done;
    records[key]=new Promise(resolve=>{done=()=>resolve(original);});
    e.next.click();
    location.hash="second=38&target=right";
    handlers.hashchange();
    done();
    await flush();
    assert.equal(e.moment.value,"second");
    assert.equal(e.anchor.value,"38/right");
    assert(!e.clip.hidden);
  });
}
