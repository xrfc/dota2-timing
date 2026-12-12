// Exercise the actual openCase blind display against in-memory packets only.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname,"../src/dota_items/workflow/whole_wave_ui/app.js"),"utf8");

function sample(a, b, expected, i=0) {
  return {
    id:"synthetic-"+i, match:1, team:i%2 ? 3 : 2, t:40+i*30,
    fingerprint:"synthetic", actor:"carry", front:{x:0,y:0},
    frames:[{t:40+i*30,heroes:[],creeps:[],neutrals:[]}],
    balance:{own:{n:2,hp_units:a},enemy:{n:1,hp_units:b}},
    action:{label:"控线"},
    options:[
      {key:"hold",label:"控线",text:"控线依据"},
      {key:"push",label:"推线",text:"旧说明，己方1.4，敌方0.4。"},
      {key:"pull",label:"拉野",text:"拉野依据"}
    ],
    claims:[
      {key:"meeting",label:"下一波交汇",expected,text:"旧说明，己方1.4，敌方0.4。"},
      {key:"access",label:"本人能否接线",expected:"接到兵线",text:"距参照点725。"}
    ]
  };
}

class Element {
  children=[];
  textContent="";
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
  addEventListener() {}
  setAttribute() {}
  text() { return [this.textContent,...this.children.map(child=>child.text())].join(" "); }
}

function viewer(packets, integrated=false) {
  const elements={}, requests=[];
  const get=id=>elements[id]??=new Element();
  const location=new URL("http://localhost/wave/");
  const window={addEventListener(){}};
  if (integrated) window.carryMaps={asset:p=>"."+p,wave(){}};
  const ctx=vm.createContext({
    window, location, history:{replaceState(){}},
    document:{getElementById:get,createElement:()=>new Element()},
    async fetch(url) {
      requests.push(url);
      const p=packets.find(p=>url.replace(/^\.\//,"/")==="/before/"+p.id+".json");
      return {ok:!!p,json:async()=>p};
    },
    list:packets
  });
  const js=source.replace(/\nstart\(\);\s*$/,"");
  assert.notEqual(js,source);
  vm.runInContext(js+"\ncatalog={cases:list};entries=list;",ctx);
  return {elements,requests,open:i=>ctx.openCase(i),panels:p=>ctx.waveBalancePanels(p)};
}

for (const integrated of [false,true]) {
  test("both panels use stored thousandths and keep the original direction, integrated="+integrated,async()=>{
    const cases=[sample(1.36,.4,"原地附近"),sample(.4,1.36,"原地附近",1),sample(null,.4,null,2)];
    const original=structuredClone(cases);
    const {elements:e,requests,open}=viewer(cases,integrated);
    for (const [i,values] of [
      [0,"己方 1.360，敌方 0.400，差值（己方减敌方）+0.960"],
      [1,"己方 0.400，敌方 1.360，差值（己方减敌方）-0.960"],
      [2,"己方 未知，敌方 0.400，差值（己方减敌方）未知"]
    ]) {
      await open(i);
      assert.equal(e.clip.hidden,false);
      assert.equal(e.results.hidden,true);
      for (const panel of [e.options,e.claims]) {
        assert.ok(panel.text().includes(values));
        assert.doesNotMatch(panel.text(),/旧说明|NaN|undefined/);
        assert.match(panel.text(),/满血兵当量（只）/);
      }
      assert.match(e.options.text(),/原前沿 1000 单位.*己方 2 只，敌方 1 只/);
      assert.match(e.options.text(),/控线依据.*拉野依据/);
      assert.match(e.claims.text(),/425 单位.*接到兵线.*距参照点725/);
      const frozen=cases[i].claims[0].expected ?? "未知";
      assert.ok(e.options.text().includes("本例冻结预期为"+frozen));
      assert.equal(e.claims.children[0].children[1].textContent,frozen);
      if (i===2) assert.match(e.options.text(),/无法核对兵力差/);
      else assert.match(e.options.text(),/己方多至少 1 只预计前推，敌方多至少 1 只预计回收/);
    }
    assert.deepEqual(cases,original);
    assert.deepEqual(requests,cases.map(c=>(integrated ? "." : "")+"/before/"+c.id+".json"));
  });
}

test("displaying the exact decimal gap never chooses a different frozen forecast",()=>{
  const {panels}=viewer([]);
  for (const [a,b,frozen,gap] of [
    [1.4,.4,"原地附近","+1.000"], [.4,1.4,"原地附近","-1.000"],
    [1.5,.5,"向敌方推进","+1.000"], [.5,1.5,"向己方回收","-1.000"],
    [.001,.001,"原地附近","0.000"], [1.005,.004,"向敌方推进","+1.001"],
    [.4,.4,null,"0.000"]
  ]) {
    const p=sample(a,b,frozen);
    p.claims.reverse();
    p.options.reverse();
    const original=structuredClone(p);
    const out=panels(p);
    assert.equal(out.claims[1].expected,frozen);
    assert.equal(out.claims[0],p.claims[0]);
    assert.equal(out.options[0],p.options[0]);
    assert.equal(out.options[2],p.options[2]);
    for (const text of [out.options[1].text,out.claims[1].text]) {
      assert.ok(text.includes("差值（己方减敌方）"+gap+"。"));
      assert.equal(text.includes("浮点计算"),a===1.4 || b===1.4);
    }
    assert.deepEqual(p,original);
  }
});

test("invalid or missing evidence is never coerced to a count of zero or a direction",()=>{
  const {panels}=viewer([]);
  for (const a of [null,undefined,"1.36",NaN,Infinity,-5,.1234,false]) {
    const p=sample(a,0,"向敌方推进");
    p.balance.own.n=null;
    const x=panels(p);
    assert.match(x.options[1].text,/己方 未知，敌方 1 只/);
    assert.match(x.claims[0].text,/己方 未知，敌方 0.000，差值（己方减敌方）未知/);
    assert.equal(x.claims[0].expected,"向敌方推进");
    assert.match(x.options[1].text,/本例冻结预期为向敌方推进/);
  }
  const absent=sample(0,0,null);
  delete absent.balance;
  assert.match(panels(absent).options[1].text,/当量不全/);
  const legacy={options:[{text:"原选项"}],claims:[{expected:null}]};
  assert.equal(panels(legacy).options[0],legacy.options[0]);
  assert.equal(panels(legacy).claims[0],legacy.claims[0]);
});
