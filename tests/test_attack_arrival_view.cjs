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
});
test("a melee attack has no projectile flight; time of an unavailable event remains distinct", async () => {
  const {
    context
  } = boot();
  await flush();
  const result = vm.runInContext('["flight","unseen"].map(k=>timing(k==="flight"?{duration_s:0}:{lo:null,hi:null}))', context);
  assert.deepEqual(Array.from(result), ["耗时 0 秒", "时间未知"]);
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
