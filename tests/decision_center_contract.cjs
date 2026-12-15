"use strict";
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const records=require("../src/dota_items/workflow/review_casebook_ui/decision-schema.js");
const rules=require("../src/dota_items/workflow/review_casebook_ui/center-schema.js");
const input=JSON.parse(readFileSync(0,"utf8"));
const items=records.catalog(input.catalog);
const {guide}=rules.library(input.library,items);
function verify([p,a,o],index) {
  const s=items[index];
  rules.layer(p,"observation",s,null,null,guide);
  rules.layer(a,"action",s,p,null,guide);
  rules.layer(o,"outcome",s,p,a,guide);
}
input.examples.forEach(verify);
input.after.forEach((r,i)=>rules.highlights(r,items,items[Math.floor(i/2)],i%2===1,guide));

let rejected=0;
function expectReject(check) {
  assert.throws(check);
  ++rejected;
}
function invalid(t,change) {
  const index=items.findIndex(row=>row.second===t);
  assert(index>=0);
  const rows=structuredClone(input.examples[index]);
  change(...rows);
  expectReject(()=>verify(rows,index));
}
for (const {index,layers,forbidden} of input.alternatives) {
  verify(layers,index);
  layers[2].practice.cues.push(forbidden);
  expectReject(()=>verify(layers,index));
}
for (const {index,layers,offset} of input.endpoints) {
  verify(layers,index);
  const o=layers[2],f=o.practice.facts;
  const id=o.events.find(e=>e.kind==="camp_clear").event_id;
  assert.equal(f.clear_confirmed,722);
  assert.equal(f.camp_timing.clear,offset===0?id:null);
  f.camp_timing.clear=offset===0?null:id;
  expectReject(()=>verify(layers,index));
}
for (const {index,layers,linked} of input.cutoffs) {
  verify(layers,index);
  const review=layers[2].practice;
  assert.equal(review.cues.includes("clear_and_catch"),linked);
  assert(review.facts.next_wave.credited);
  if (!linked) {
    review.facts.trips[0].catch=input.cutoffs[0].layers[2].practice.facts.trips[0].catch;
    review.cues.push("clear_and_catch");
    expectReject(()=>verify(layers,index));
  }
}
for (const {index,layers} of input.waves) {
  verify(layers,index);
  const wave=layers[2].practice.facts.next_wave;
  assert.equal(wave.credited,false);
  assert(!layers[2].practice.cues.includes("clear_and_catch"));
  wave.credited=true;
  expectReject(()=>verify(layers,index));
}
// The same valid receipts and the same action layer cannot override a later detour.
{
  const [held,detour]=input.late;
  for (const {index,layers} of [...input.late,input.delayed]) verify(layers,index);
  assert(input.delayed.layers[2].practice.cues.includes("clear_and_catch"));
  assert.deepEqual(held.layers[1],detour.layers[1]);
  const positive=held.layers[2].practice, broken=detour.layers[2].practice;
  assert.equal(positive.facts.trips[0].catch.length,7);
  assert.equal(broken.facts.trips[0].catch.length,0);
  assert(broken.facts.next_wave.credited);
  broken.facts.trips[0].catch=positive.facts.trips[0].catch;
  broken.cues=positive.cues;
  expectReject(()=>verify(detour.layers,detour.index));
}
for (const {index,layers} of input.trips) {
  verify(layers,index);
  const facts=layers[2].practice.facts;
  assert(!layers[2].practice.cues.includes("clear_and_catch"));
  const entries=facts.trips.flatMap(t=>t.visits);
  assert.equal(entries.length,2);
  assert(!facts.trips.at(-1).catch.length);
  for(const fake of [
    (t,v)=>v[1].events.unshift(...v[0].events),
    (t,v)=>v[1].enter=v[0].enter,
    (t,v)=>t.at(-1).catch=[v[0].enter,...v[0].events,...v[1].events,t.at(-1).stop],
    (t,v)=>v[0].site=777
  ]) {
    const bad=structuredClone(layers);
    const t=bad[2].practice.facts.trips;
    fake(t,t.flatMap(row=>row.visits));
    expectReject(()=>verify(bad,index));
  }
  layers[2].practice.cues.push("clear_and_catch");
  expectReject(()=>verify(layers,index));
}
// Compare every presence/absence bit to the Python result. One missing
// warning matters just as much as an unearned positive example.
for (const {second} of items) {
  for (const kind of Object.keys(rules.kinds)) {
    invalid(second,(_p,_a,o)=>{
      const current=o.practice.cues;
      o.practice.cues=current.includes(kind) ? current.filter(k=>k!==kind) : [...current,kind];
    });
  }
}
for(const mutate of [
  lib=>lib.archives.maps="ready/../../elsewhere",
  lib=>lib.guide[0].answer="win",
  lib=>lib.guide[3].needs.push("damage_received"),
  lib=>lib.guide[1].needs.push(lib.guide[1].needs[0]),
  lib=>lib.guide.reverse(),
  lib=>lib.topics[201].objective=lib.topics[202].wave,
  lib=>lib.topics[202].summary=lib.topics[202].opening,
  lib=>lib.guide[2].risk="",
  lib=>lib.guide.pop()
]) {
  const copy=structuredClone(input.library);
  mutate(copy);
  expectReject(()=>rules.library(copy,items));
}
for(const bad of [
  {recorded_second:611},{tower:[42]},{tower:[1,NaN]},{camp_seen:611},{camp_seen:610},
  {case_id:"f".repeat(64)},{role:"carry_by_income"},{escape_slot:2},{speed:0},
  {items:[[0,"boots"],[2,"wand"],[3,"gold"]]},{items:[]},{items:[[0,"boots"],[0,"wand"],[3,"band"]]},
  {objective_eta:-1},{support_departed:615},{next_wave_eta:1.1},{refresh_eta:2**53}
]) invalid(610,p=>Object.assign(p.practice.situation,bad));
for(const change of [
  p=>p.practice.schema="synthetic-review-center/1",
  p=>p.practice.case_id="b".repeat(64),
  p=>p.actor.player.player_slot=128,
  p=>p.actor.player.build=7000,
  p=>p.practice.options.splice(6,1),
  p=>p.practice.options[0].benefit="必定可以补到",
  p=>p.practice.options[7].needs.pop(),
  p=>p.practice.options[0].needs[0].status="unmet",
  p=>p.practice.options[6].walk_seconds=0,
  p=>p.practice.options[4].needs.at(-1).status="met",
  p=>p.practice.situation.outcome={},
  p=>p.practice.cues=[],
  p=>p.practice.options[0].preferred=true,
  p=>p.practice.situation.score=42,
  p=>p.practice.options[3].needs[0].result="death",
  (p,a)=>a.practice=p.practice,
  (p,a)=>a.events[0].amount=32,
  (p,a)=>a.selection_id=items[1].selection_id,
  (p,a,o)=>delete o.practice.thresholds,
  (p,a,o)=>o.practice.thresholds.received_300.status="unknown",
  (p,a,o)=>o.practice.thresholds.received_200.value++,
  (p,a,o)=>o.practice.thresholds.zero_hits.complete=false,
  (p,a,o)=>o.practice.cues.push("clear_and_catch"),
  (p,a,o)=>o.practice.unknown.push("partial_amounts"),
  (p,a,o)=>o.practice.facts.case_id="a".repeat(64),
  (p,a,o)=>o.practice.facts.tower.closest=1,
  (p,a,o)=>o.practice.facts.camp_entered=611,
  (p,a,o)=>o.practice.facts.attack_observed=611,
  (p,a,o)=>o.practice.facts.exit_safe=true,
  (p,a,o)=>o.practice.facts.estimated_reward=999,
  (p,a,o)=>o.practice.cues.push("survival"),
  (p,a,o)=>o.practice.cues.push("__proto__")
]) invalid(610,change);
for(const change of [
  f=>f.clear_confirmed=null,
  f=>f.return_after_clear=null,
  f=>f.next_wave.first--,
  f=>f.next_wave.credited=false,
  f=>f.next_wave.close=false,
  f=>f.next_wave.targets.push([341,715]),
  f=>f.wave_contacts[0].units[0].target.team=2,
  f=>f.wave_contacts[0].units[0].target.kind="hero",
  f=>f.wave_contacts[0].units[0].position[0]=7000,
  f=>f.wave_contacts.reverse(),
  f=>f.wave_contacts.pop()
]) invalid(715,(p,a,o)=>change(o.practice.facts));
invalid(785,(p,a,o)=>o.practice.facts.wave_contacts.splice(1,1));
invalid(750,(p,a,o)=>o.practice.facts.neutral_damage=32);
invalid(750,(p,a,o)=>o.practice.facts.competition[0][1]++);
invalid(750,(p,a,o)=>o.practice.unknown.pop());
invalid(750,(p,a,o)=>o.attack_income.targets[1].credited_sequence=3);
invalid(820,(p,a,o)=>o.practice.cues.push("low_creep","contest"));
invalid(855,(p,a,o)=>o.practice.facts.fountain_after_death++);
invalid(831,(p,a,o)=>o.practice.facts.other_area=null);
invalid(759,(p,a,o)=>o.practice.unknown=[]);
invalid(890,(p,a,o)=>o.practice.cues.push("no_replacement"));
for(const change of [
  r=>r.selection_id=items[1].selection_id,
  r=>r.match_id++,
  r=>r.merged=-1,
  r=>r.scheduled--,
  r=>r.eligible=10,
  r=>r.purpose="prediction",
  r=>r.clips.push(r.clips[0]),
  r=>r.clips[1]=r.clips[0],
  r=>r.clips[0].second++,
  r=>r.clips[0].selection_id=items[1].selection_id,
  r=>r.clips[0].kind="survival",
  r=>r.clips[0].figures=input.after[1].clips[0].figures,
  r=>r.clips[0].consequence="death"
]) {
  const copy=structuredClone(input.after[0]);
  change(copy);
  expectReject(()=>rules.highlights(copy,items,items[0],false));
}
const summary=structuredClone(input.after[1]);
const retreat=input.after[3];
assert.equal(retreat.clips[0].kind,"withdraw");
for(const change of [
  c=>c.figures.death=c.second+5,
  c=>c.figures.damage_6.value=10,
  c=>c.evidence[2].windows[1].amounts.damage_received.value=13,
  c=>c.evidence[2].windows[1].first_confirmed_death={second:c.second+5,tick:1,net_tick:2},
  c=>c.evidence=summary.clips[0].evidence
]) {
  const bad=structuredClone(retreat);
  change(bad.clips[0]);
  expectReject(()=>rules.highlights(bad,items,items[1],true,guide));
}
for (const edit of [
  rows=>rows.find(r=>r.figures.cleared).figures.clear_site++,
  rows=>rows.find(r=>r.figures.cleared).figures.clear_event="a".repeat(64),
  rows=>delete rows[0].figures,
  rows=>rows[0].figures=rows[1].figures,
  rows=>rows[0].figures.damage_6.value=299,
  rows=>rows[0].figures.damage_6.value=337,
  rows=>rows[0].figures.lane_20.value=0,
  rows=>rows[2].figures.neutral_20.value=0,
  rows=>rows[2].figures.lane_20.value=0,
  rows=>rows[2].evidence[2].practice.facts.trips[0].catch.reverse(),
  rows=>rows[2].evidence[2].practice.facts.return_after_clear=rows[2].second+1,
  rows=>delete rows[2].evidence,
  rows=>rows[1].figures.death=920,
  rows=>rows[2].figures.wave=719,
  rows=>rows[2].figures.cleared=null,
  rows=>rows[2].figures.lane_20.value=-1,
  rows=>rows[2].figures.neutral_20.value=2.2,
  rows=>rows[3].figures.verified_20=0,
  rows=>rows[3].figures.neutral_20={value:18,complete:true},
  rows=>rows[3].figures.neutral_20={value:0,complete:false},
  rows=>rows[4].figures.lane_20.value=1,
  rows=>rows[4].figures.cleared=788
]) {
  const bad=structuredClone(summary);
  edit(bad.clips);
  expectReject(()=>rules.highlights(bad,items,items[0],true,guide));
}
summary.clips[0].category="positive";
expectReject(()=>rules.highlights(summary,items,items[0],true,guide));
for (const also of [["survival"],["future"],["support","support"],"result"]) {
  const bad=structuredClone(input.after[1]);
  bad.clips[0].also=also;
  expectReject(()=>rules.highlights(bad,items,items[0],true,guide));
}
expectReject(()=>rules.highlights(input.after[1],items,items[0],false));
console.log("Center practice projections:",input.examples.length,"cases,",input.after.length,
  "opt-in views,",rejected,"invalid projections rejected");
