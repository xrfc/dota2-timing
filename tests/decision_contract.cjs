"use strict";
// Real Python service projections, never a second set of hand-written JS fixtures.
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {catalog,validate} = require("../src/dota_items/workflow/review_casebook_ui/decision-schema.js");
const payload = JSON.parse(readFileSync(0,"utf8"));
const items = catalog(payload.catalog);
function verify([point,action,outcome],i) {
  const item = items[i];
  validate(point,"observation",item);
  validate(action,"action",item,point);
  validate(outcome,"outcome",item,point,action);
}
payload.examples.forEach(verify);
for (const extra of payload.extras) verify(extra,0);
// A different visible target is a legitimate choice. A recycled entity is not.
const other = structuredClone(payload.examples[0]);
other[1].order.target = other[0].wave[1];
verify(other,0);
const mutations = [
  [0,0,x=>x.future_gold=1],
  [0,0,x=>x.units[0].future_position=[0,0]],
  [0,0,x=>x.actor.player.player_slot=1],
  [0,0,x=>x.actor.player.match_id++],
  [0,0,x=>x.actor.player.build++],
  [0,0,x=>x.actor.health=Infinity],
  [0,0,x=>x.actor.status="dead"],
  [0,0,x=>x.focus.entity[1]++],
  [0,0,x=>x.wave[1].entity[0]++],
  [0,0,x=>x.selection_id=items[1].selection_id],
  [0,0,x=>x.schema="transition-decision/1"],
  [0,0,x=>x.readiness.cooldown_s=-.001],
  [0,0,x=>x.candidate_actions[0].conditions[1].tick++],
  [0,0,x=>x.candidate_actions[1].feasibility_status="met"],
  [0,0,x=>Object.assign(x.candidate_actions[0].conditions[1],{source:"units",status:"met",reason:"visible_resource"})],
  [0,0,x=>x.candidate_actions[0].conditions[5].status="unknown"],
  [2,0,x=>x.readiness.cooldown_s=0],
  [0,0,x=>x.candidate_actions[1].conditions[0].reason="paid_in_future"],
  [0,0,x=>x.candidate_actions[1].resource_entities.push([1,2])],
  [2,0,x=>x.last_seen[0].second=x.actor.second],
  [2,0,x=>x.last_seen[0].tick=x.actor.tick],
  [0,1,x=>x.order.tick=x.positions[0].tick],
  [0,1,x=>x.order.entity[1]++],
  [0,1,x=>x.order.target.entity[1]++],
  [0,1,x=>x.positions[2].health=0],
  [0,1,x=>x.positions[2].displacement[1]++],
  [0,1,x=>x.events[0].kind="death"],
  [0,1,x=>x.events[0].amount=12],
  [0,1,x=>x.events[2].known.tick=1],
  [0,1,x=>x.episodes[0].phase="lane_credit"],
  [0,1,x=>x.episodes[0].evidence[0]="b".repeat(64)],
  [0,1,x=>x.case_id=payload.examples[1][0].case_id],
  [0,2,x=>x.unchosen_outcome=42],
  [0,2,x=>x.events[0].amount=999999],
  [0,2,x=>x.windows[1].amounts.lane_gold.value=0],
  [0,2,x=>x.windows[0].last_hit_delta=2],
  [0,2,x=>x.windows[0].last_sample=x.windows[3].last_sample],
  [0,2,x=>x.samples[0].health=0],
  [0,2,x=>x.samples[1].entity[1]++],
  [0,2,x=>x.windows.pop()],
  [0,2,x=>x.links.find(l=>!l.exact_tick).exact_tick=true],
  [0,2,x=>x.links.find(l=>!l.covers).covers=true],
  [0,2,x=>x.links[0].player.source_identity="a".repeat(64)],
  [0,2,x=>x.links.push(x.links[0])],
  [1,2,x=>x.windows[0].observation_complete=true],
  [1,2,x=>x.windows[0].missing=[]],
  [1,2,x=>x.windows[0].last_hit_delta=0],
  [1,2,x=>x.windows[0].death_event_observed=false],
  [3,2,x=>x.windows[0].first_confirmed_death=x.windows[1].first_confirmed_death],
  [3,2,x=>x.windows[0].death_event_observed=true],
  [3,2,x=>{const w=x.windows[0];w.death_log_complete=true;w.death_evidence="none_recorded";
    w.death_event_observed=false;w.missing=w.missing.filter(m=>m!=="incomplete_log");}],
  [3,2,x=>x.windows[1].life_end="alive"],
  [3,2,x=>x.windows[1].first_confirmed_at=x.windows[1].first_confirmed_death],
  [3,2,x=>x.windows[3].death_event_observed=false],
  [4,2,x=>x.windows[3].amounts.lane_gold.value=0]
];
for (const [i,stage,change] of mutations) {
  const copy = structuredClone(payload.examples[i]);
  change(copy[stage]);
  assert.throws(()=>verify(copy,i),String(change));
}
for (const edit of [
  x=>x.items[0].has_outcome=true,x=>x.items[1].selection_id=x.items[0].selection_id,
  x=>x.items.reverse(),x=>x.items[0].player_slot=128,x=>x.items[1].second=900
]) {
  const copy = structuredClone(payload.catalog);
  edit(copy);
  assert.throws(()=>catalog(copy),String(edit));
}
console.log("JS contract checked",payload.examples.length+payload.extras.length,"cases and",mutations.length+5,"mutations");
