"use strict";

const assert=require("node:assert/strict");
const {createInterface}=require("node:readline");
const records=require("../src/dota_items/workflow/review_casebook_ui/decision-schema.js");
const rules=require("../src/dota_items/workflow/review_casebook_ui/center-schema.js");
let items,guide,n=0,rejected=0;
function verify([p,a,o],item) {
  rules.layer(p,"observation",item,null,null,guide);
  rules.layer(a,"action",item,p,null,guide);
  rules.layer(o,"outcome",item,p,a,guide);
}
function examine(rows,item) {
  function reject(revise) {
    const corrupt=structuredClone(rows);
    revise(...corrupt);
    assert.throws(()=>verify(corrupt,item));
    rejected++;
  }
  const [p,a,o]=rows;
  const f=o.practice.facts, timing=f.camp_timing;
  assert.equal(timing.site,p.camp.site);
  if (timing.entry) {
    const v=f.trips[timing.trip-1].visits[timing.visit-1];
    assert.equal(v.site,p.camp.site);
    assert.equal(v.enter,timing.entry);
    assert(!timing.clear || v.events.includes(timing.clear));
    assert(!timing.back || timing.clear && f.trips[timing.trip-1].stop===timing.back);
    reject((p,a,o)=>o.practice.facts.camp_timing.visit++);
    reject((p,a,o)=>o.practice.facts.camp_timing.clear=timing.clear?null:timing.entry);
  }
  if (f.contest_pairs.length) reject((p,a,o)=>o.practice.facts.contest_pairs[0].joined=!f.contest_pairs[0].joined);
  if (p.units.length)
    reject((p,a,o)=>o.practice.facts.observations[0].units[0].health+=1);
  const incident=o.events.find(e=>e.contributor);
  if (incident) reject((p,a,o)=>o.events.find(e=>e.event_id===incident.event_id).contributor.entity[0]=16231);
  if (a.events.some(e=>e.kind==="attack_neutral"))
    reject((p,a)=>{const e=a.events.find(e=>e.kind==="attack_neutral");e.site=e.site===9?10:9;});
  if (a.events.some(e=>e.source==="lane")) {
    reject(p=>p.practice.timeline.lane=[12345,6789]);
    reject((p,a)=>a.events.find(e=>e.source==="lane").change.player+=1);
  }
  const delayed=o.events.find(e=>e.received && e.known.second>e.end.second);
  if (delayed) reject((p,a,o)=>o.events.find(e=>e.event_id===delayed.event_id).received=p.last_seen[0]??null);
  if (o.practice.facts.trips.some(t=>t.catch.length)) {
    reject((p,a,o)=>o.practice.facts.trips.find(t=>t.catch.length).catch.reverse());
    reject((p,a,o)=>o.practice.facts.trips[0].stop=null);
  }
}
const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
lines.on("line",line=>{
  const value=JSON.parse(line);
  if (!items) {
    items=records.catalog(value.catalog);
    guide=rules.library(value.library,items).guide;
    return;
  }
  if (value.probe) {
    const [p,a,o]=value.layers, item=items[p.number-1];
    verify(value.layers,item);
    assert.equal(o.practice.cues.includes("contest"),value.joined,value.probe);
    const pair=o.practice.facts.contest_pairs[0];
    if (pair) {
      const boundary=pair.boundary;
      pair.boundary=boundary===null?pair.shot:null;
      assert.throws(()=>verify([p,a,o],item));
      pair.boundary=boundary;
      pair.joined=!pair.joined;
      o.practice.facts.contest_shots=pair.joined?[pair.shot]:[];
      o.practice.facts.competition=pair.joined?[a.events.find(e=>e.event_id===pair.shot).target.entity]:[];
      o.practice.cues=pair.joined?["contest"]:[];
      assert.throws(()=>verify([p,a,o],item));
    }
    return;
  }
  try {verify(value,items[n]);examine(value,items[n]);}
  catch (e) {console.error(items[n]);throw e;}
  n++;
});
lines.on("close",()=>{
  assert.equal(n,900);
  assert(rejected>200);
  console.log("Validated",n,"overlapping exercises and rejected",rejected,"mutations");
});
