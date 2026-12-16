"use strict";

const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const path=require("node:path");
const ui=path.join(__dirname,"../src/dota_items/workflow/review_casebook_ui");
const schema=require(path.join(ui,"match-contract-v1.json"));
const logic=require(path.join(ui,"match-outcomes.js"));
const browser=vm.createContext({});
vm.runInContext(fs.readFileSync(0,"utf8"),browser);
assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(MatchContract)",browser)),schema);
for (const name of ["outcomes","guide"]) {
  vm.runInContext(fs.readFileSync(path.join(ui,"match-"+name+".js"),"utf8"),browser);
}
const guide=vm.runInContext("MatchGuide",browser);
const screen=vm.runInContext("MatchOutcomes",browser);
assert.deepEqual(Object.keys(guide.unknownText).sort(),
  [...schema.unknown.context,...schema.unknown.specific].sort());
assert(Object.values(guide.unknownText).every(t=>t.trim().length>0));
assert.deepEqual(schema.chapters.map((_,i)=>guide.nextIndex(i)),[1,2,4,4,5,7,7,0]);
assert.deepEqual(Object.keys(guide.kinds).sort(),[...new Set([
  ...schema.common,...Object.values(schema.commands).flat(),...Object.values(schema.results).flat()
])].sort());
for (const [k,keys] of Object.entries(schema.goals)) {
  assert.deepEqual(Object.keys(guide.topics[k].goals),keys);
  assert(keys.includes(logic.primary[k][0]) && schema.spans.includes(logic.primary[k][1]));
}
assert.match(guide.stamp([1142,34290,37274]),/29 步/);
assert.equal(guide.stamp([1143,34291,37365]),"19:03");
for (const evaluator of [logic,screen]) {
  const check=(expected,goal,state="alive",kinds=[],status="unknown")=>{
    const p={state:{status:state},item:{topic:"hit"}};
    const refs=kinds.map((kind,i)=>({id:String(i),kind}));
    assert.equal(evaluator.unresolved(p,goal,{status,refs:refs.map(e=>e.id)},refs),expected);
  };
  const context=["dead","missing","gap","unsealed_credit","incomplete"];
  assert.deepEqual(schema.unknown.context,context);
  check("dead","credit","dead",["gap"]);
  check("missing","credit","missing",["gap"]);
  check("gap","credit","alive",["gap"]);
  check("unsealed_credit","credit","alive",["payment","lethal","impact"]);
  check("credit","credit","alive",["payment","lethal","impact","close"]);
  check("incomplete","launch");
  check(null,"arrival","alive",[],"yes");
  for (const key of schema.unknown.specific) check(key,key);
}
// Tiny hand-timed traces. No Python window, expected clip or forecast is supplied.
const time=t=>[t,t*30+1,t*30+2985];
const state={status:"alive",clock:time(0),actor:[100,7],life:1,target:[250,80],batch:80,
  sites:{support:[4800,0]},xy:[0,0],speed:320,tp_min:4,camp_seen:null};
const event=(kind,t)=>({id:kind,index:3,life:1,kind,occurred:time(t),known:time(t),
  actor:state.actor,target:state.target,batch:80,site:"support",xy:state.sites.support});
const point={item:{topic:"support",index:3},state};
const actions={events:[event("walk",9),event("teleport",1)]};
const facts={events:[event("arrive",6),event("channel",2),event("close",20),
  {...event("damage",8),value:25,known:time(10)}]};
for(const engine of [logic,screen]){
  const result=engine.windows(point,actions,facts);
  assert(result.every(w=>w.goals.arrive.status==="yes"));
  assert.equal(result.find(w=>w.span===20).goals.participate.status,"yes");
}
const review=require(path.join(ui,"match-review.js"));
const readouts=last=>[90,null,last].map((hits,t)=>[
  {item:{topic:"support"},state:{...state,clock:time(t),hits}},{events:[]},{events:[]}
]);
assert.throws(()=>review.clips(readouts(75)),/Inconsistent practice summary/);
assert.deepEqual(review.clips(readouts(91)),[]);
console.log("Contract, chapter successors, events, unknown reasons and hand-timed traces checked");
