"use strict";
// The mutations here use real, separately projected event IDs from the same
// exercise. Replacing the conclusion and all of its summary fields must fail.
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const records=require("../src/dota_items/workflow/review_casebook_ui/decision-schema.js");
const rules=require("../src/dota_items/workflow/review_casebook_ui/center-schema.js");
const cases=JSON.parse(readFileSync(0,"utf8"));
let rejected=0;
function checkCase(name) {
  const exercise=cases[name], items=records.catalog(exercise.catalog);
  const {guide}=rules.library(exercise.library,items), [item]=items;
  function stage([p,a,o]) {
    rules.layer(p,"observation",item,null,null,guide);
    rules.layer(a,"action",item,p,null,guide);
    return ()=>rules.layer(o,"outcome",item,p,a,guide);
  }
  stage(exercise.layers)();
  const summary=value=>rules.highlights(value,items,item,true,guide);
  summary(exercise.summary);
  rules.highlights(exercise.highlights,items,item,false,guide);
  function reject(change,base=name) {
    const layers=structuredClone(exercise.layers), [,a,o]=layers;
    change(a,o,o.practice.facts);
    assert.throws(stage(layers),undefined,name+" outcome");
    rejected++;
    if (!cases[base].summary.clips.length) return;
    const report=structuredClone(cases[base].summary), [clip]=report.clips;
    clip.evidence=layers;
    clip.figures.lane_20=o.windows[2].amounts.lane_gold;
    clip.figures.neutral_20=o.windows[2].amounts.neutral_gold;
    assert.throws(()=>summary(report),undefined,name+" summary");
    rejected++;
  }
  if (["lane","neutral","changed","delayed"].includes(name)) reject((a,o,f)=>{
    const prior=cases.ordinary.layers[2].practice;
    f.trips[0].catch=prior.facts.trips[0].catch;
    f.next_wave.credited=true;
    o.practice.cues=prior.cues;
  },"ordinary");
  if (name==="split") reject((a,o,f)=>{
    const prior=cases.contest.layers[2].practice;
    for (const k of ["contest_pairs","competition","contest_shots"]) f[k]=prior.facts[k];
    o.practice.cues=prior.cues;
  },"contest");
  if (name==="focus") reject((a,o)=>o.practice.cues.push("costly_hit"));
  if (name==="lane" || name==="delayed")
    reject((a,o)=>o.events.filter(e=>e.kind==="lane_gold")[1].ordinal=0);
  if (name==="separate") {
    const o=exercise.layers[2], ids=o.practice.facts.trips[0].catch;
    const one=o.events.find(e=>e.event_id===ids.at(-1));
    assert.deepEqual(one.target.entity,[362,715]);
    assert.equal(one.amount,33);
    reject((a,o,f)=>f.trips[0].catch[6]=o.events.find(e=>e.amount===41).event_id);
    reject((a,o)=>o.events.filter(e=>e.kind==="lane_gold")[0].ordinal=3);
  }
  if (name==="another") reject((a,o,f)=>{
    const [t]=f.trips;
    t.catch[2]=a.events.find(e=>e.kind==="attack_neutral" && e.target.entity[0]===411).event_id;
    t.catch[3]=o.events.find(e=>e.amount===32).event_id;
  });
  if (name==="contest" || name==="ordinary") reject((a,o,f)=>{
    const [i,id]=name==="contest"?[2,412]:[5,411];
    f.observations[i].units.find(u=>u.target.entity[0]===id).target.entity[1]++;
  });
  if (name==="record") reject((a,o,f)=>{
    const seen=a.events.find(e=>e.kind==="neutral_observed" && e.target.entity[0]===412);
    f.observations[2].units.find(u=>u.target.entity[0]===412).target.entity[1]++;
    for (const i of [2,3]) {
      const {second,tick,net_tick}=a.positions[i], at={second,tick,net_tick};
      const target=f.observations[i].units.find(u=>u.target.entity[0]===412).target;
      a.events.push({...seen,event_id:String(i).repeat(64),target,start:at,end:at,known:at});
    }
    a.events.sort((a,b)=>a.known.tick-b.known.tick);
  });
}
Object.keys(cases).forEach(checkCase);
assert(rejected>=25);
console.log("Target identity:",Object.keys(cases).length,"case books,",rejected,"rejected projections");
