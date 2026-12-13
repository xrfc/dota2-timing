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

// The order is six ticks into this second. Separate, locally valid sources
// must agree even between two sampled frames. Network time may pause.
function withinSecond(attack,credit) {
  const copy = structuredClone(payload.examples[0]);
  const [{actor},a,r] = copy;
  const at = ([d,n]) => ({second:actor.second,tick:actor.tick+d,net_tick:actor.net_tick+n});
  const hit = a.events.find(e => e.kind === "attack_lane_creep");
  const gold = r.events.find(e => e.kind === "lane_gold");
  hit.start = hit.end = hit.known = at(attack);
  gold.start = gold.end = at(credit);
  for (const stage of [a,r]) stage.episodes.find(e => e.phase === "lane_attack").known = hit.known;
  return copy;
}
for (const pair of [[6,6],[9,6],[10,8]]) verify(withinSecond(pair,pair),0);
for (const pair of [[6,7],[7,5],[5,7]]) {
  const [p,a] = withinSecond(pair,[11,11]);
  assert.throws(()=>validate(a,"action",items[0],p));
}
for (const pair of [[9,10],[10,8],[8,10]]) {
  const [p,a,r] = withinSecond([9,9],pair);
  validate(a,"action",items[0],p);
  assert.throws(()=>validate(r,"outcome",items[0],p,a));
}
console.log("Joined clocks checked 3 shared/paused controls and rejected 6 conflicts");

// Recompute the death status from the sampled episode and independently observed log.
// Change all dependent flags together so a validator checking only fields cannot pass.
let rewrites = 0;
for (const record of payload.evidence) {
  verify(record,0);
  for (const index of [0,1]) {
    const copy = structuredClone(record), w = copy[2].windows[index];
    const wasConflict = w.death_evidence === "conflict";
    w.missing = w.missing.filter(k => !["uncorroborated","conflict","incomplete_log"].includes(k));
    if (wasConflict) {
      w.death_evidence = w.death_event_observed ?
        w.first_confirmed_death ? "confirmed" : "uncorroborated" :
        w.death_log_complete ? "none_recorded" : "incomplete_log";
      if (w.death_event_observed !== true && w.death_log_complete) w.death_event_observed = false;
    } else {
      w.death_evidence = "conflict";
      if (w.death_event_observed === false) w.death_event_observed = null;
    }
    if (["uncorroborated","conflict","incomplete_log"].includes(w.death_evidence)) w.missing.push(w.death_evidence);
    assert.throws(()=>verify(copy,0),w.death_evidence);
    rewrites++;
  }
}
const stale = structuredClone(payload.evidence.find(([, ,o]) =>
  o.events.some(e => e.kind === "camp_clear" && e.known.tick > e.end.tick)));
const lastReturn = stale[2].episodes.findLast(p => p.phase === "back_to_wave");
lastReturn.phase = "return_after_clear";
lastReturn.evidence.unshift(stale[2].events.find(e => e.kind === "camp_clear").event_id);
assert.throws(()=>verify(stale,0));
console.log("Life and return evidence checked",payload.evidence.length,"cases,",rewrites,"window rewrites, one stale clear");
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
  [2,0,x=>{
    const extra = structuredClone(x.last_seen[0]);
    extra.target.entity[0] = 900;
    extra.net_tick++;
    x.last_seen.push(extra);
  }],
  [0,1,x=>x.order.tick=x.positions[0].tick],
  [0,1,x=>x.order.entity[1]++],
  [0,1,x=>x.order.target.entity[1]++],
  [0,1,x=>x.positions[2].health=0],
  [0,1,x=>x.positions[2].displacement[1]++],
  [0,1,x=>x.events[0].kind="death"],
  [0,1,x=>x.events.find(e=>e.kind==="attack_lane_creep").target.team=2],
  [0,1,x=>x.events.find(e=>e.kind==="attack_lane_creep").target=null],
  [0,1,x=>x.events.find(e=>e.kind==="enemy_visible").target.team=2],
  [0,2,x=>x.events.find(e=>e.kind==="lane_gold").target=payload.examples[0][0].units[0].target],
  [3,2,x=>x.events.find(e=>e.kind==="health_decreased").amount++],
  [3,2,x=>x.events.find(e=>e.kind==="death").target=payload.examples[0][0].focus],
  [3,2,x=>x.events=x.events.filter(e=>e.kind!=="respawn_observed")],
  [3,2,x=>x.events.find(e=>e.kind==="dead_observed").kind="dying_observed"],
  [3,2,x=>x.events.find(e=>e.kind==="damage_received").target.kind="lane"],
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
  [0,2,x=>Object.assign(x.links.at(-1),{tick:x.samples[0].tick+6,net_tick:x.samples[0].net_tick+8})],
  [0,2,x=>Object.assign(x.links.at(-1),{tick:x.samples[2].tick,net_tick:x.samples[2].net_tick})],
  [0,2,x=>Object.assign(x.links.at(-1),{tick:x.samples[0].tick-1,net_tick:x.samples[0].net_tick-1})],
  [0,2,x=>Object.assign(x.links.at(-1),{second:x.samples[1].second,same_second:false,
    tick:x.samples[1].tick-1,net_tick:x.samples[1].net_tick-1})],
  [0,2,x=>{
    const {second,tick,net_tick} = x.samples[0];
    x.events[0].start = {second,tick,net_tick};
  }],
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
