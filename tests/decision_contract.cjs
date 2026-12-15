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
const duel = payload.examples.findIndex(([p])=>p.actor.second===864);
assert.equal(duel,6);
for (const variant of payload.income) verify(variant,duel);
// The totals and links are still correct in this variant. Only the two
// inconsistent hero identities for the same recipient slot are corrupted.
const doubleClaim = structuredClone(payload.income.find(([, ,o])=>
  o.attack_income?.targets.length === 2 && !o.attack_income.records.some(r=>r.kind==="payment")));
const outcome = doubleClaim[2].attack_income;
const receipts = outcome.records.filter(r=>r.kind === "credit");
for (const [i,r] of receipts.entries()) {
  Object.assign(r,{hero:{...r.hero,entity:[94+i,8]},slot:1});
  Object.assign(outcome.targets[i],{balance:"other_player",credited_sequence:null});
}
assert.throws(()=>verify(doubleClaim,duel), /Invalid decision record/);
receipts[1].slot = 2;
verify(doubleClaim,duel);
const bill = payload.examples[duel][2].attack_income;
const disputed=payload.income.filter(([, ,o])=>o.attack_income?.targets[0]?.balance==="ambiguous_payment");
assert.equal(disputed.length,3);
const rivals=payload.income.filter(([, ,o])=>o.attack_income?.targets[0]?.balance==="ambiguous_credit");
assert.equal(rivals.length,2);
for(const v of [...disputed,...rivals]) {
  const p=structuredClone(v);
  assert.deepEqual(p[2].attack_income.targets.map(r=>r.gold),[null,18]);
  p[2].attack_income.targets[0]=structuredClone(bill.targets[0]);
  p[2].attack_income.windows=structuredClone(bill.windows);
  assert.throws(()=>verify(p,duel),/Invalid decision record/);
}
assert.deepEqual(bill.targets.map(t=>[t.lethal_sequence,t.credited_sequence,t.gold]),[[2,2,26],[null,null,18]]);
assert.deepEqual(bill.windows.map(w=>[w.confirmed_gold,w.linked_gold]),Array(4).fill([44,26]));
assert.deepEqual(payload.income.at(-1)[2].attack_income.windows.slice(0,2).map(w=>w.confirmed_gold),[26,44]);
const alterRecord = (id,edits)=>p=>Object.assign(p.records.find(r=>r.id===id),edits);
const hero=bill.records[0].hero, victim=bill.records[0].target;
const badBooks = [
  p=>{alterRecord(13,{parent:23})(p);alterRecord(19,{parent:23})(p);},
  p=>{alterRecord(12,{parent:99})(p);alterRecord(16,{parent:99,cause:"attack"})(p);},
  p=>alterRecord(16,{hero:{...hero,entity:[hero.entity[0],999]}})(p),
  p=>p.schema="synthetic-attack-income/9", p=>p.records=[],p=>p.records.reverse(),
  p=>p.records[2].future=true,p=>p.records[0].at.net_tick+=20,
  p=>p.records[1].at.net_tick++,p=>p.records[2].ordinal--,p=>p.records[3].elapsed-=5,
  p=>p.records[1].hero.entity[1]++, p=>p.records[2].target.entity[1]++,
  alterRecord(12,{id:11}), alterRecord(11,{parent:2}), alterRecord(11,{case_id:"f".repeat(64)}),
  alterRecord(11,{hero:{...hero,entity:payload.examples[duel][0].units.find(u=>u.target.kind==="lane").target.entity}}),
  alterRecord(12,{hero:victim}),alterRecord(12,{target:hero}),alterRecord(12,{amount:0}),
  alterRecord(12,{cause:"spell"}),alterRecord(12,{cause:null}),alterRecord(11,{amount:true}),
  alterRecord(12,{amount:2**53}),alterRecord(11,{elapsed:-1}),alterRecord(12,{parent:3}),
  alterRecord(13,{hero}),alterRecord(13,{amount:24}),alterRecord(13,{parent:11}),
  alterRecord(13,{parent:16}),alterRecord(13,{parent:15}),alterRecord(14,{parent:null}),
  alterRecord(14,{slot:1}),alterRecord(14,{slot:false}),alterRecord(14,{parent:17}),
  alterRecord(15,{amount:25}),alterRecord(15,{parent:11}),alterRecord(15,{slot:128}),
  alterRecord(15,{hero:{...hero,entity:[90,6]},slot:1}),alterRecord(19,{parent:14}),
  alterRecord(19,{target:null}),alterRecord(19,{target:victim}),alterRecord(19,{parent:null}),
  p=>p.targets.pop(),p=>p.targets.reverse(),p=>p.targets[1].credited_sequence=3,
  p=>p.targets[0].credited_sequence=1,p=>p.targets[1].lethal_sequence=3,p=>p.targets[0].lethal_sequence=null,
  p=>p.targets[0].gold=18,p=>p.targets[0].balance="missing_counter",
  p=>p.targets[0].payment_id=19,p=>p.targets[1].credit_id=14,p=>p.targets[0].death_id=17,
  p=>p.windows[0].linked_gold=44,p=>p.windows[0].confirmed_gold=0,p=>p.windows.reverse(),
  p=>p.windows[1].total=44
];
const shot=e=>e.events.filter(e=>e.attack)[1];
const badLayers = [
  [0,b=>b.attack_income=bill],[1,b=>b.attack_income=bill],[1,b=>shot(b).attack.payment=26],
  [1,b=>shot(b).attack.method="order"],[1,b=>shot(b).attack.schema="synthetic-release/9"],
  [1,b=>shot(b).attack.case_id="b".repeat(64)],[1,b=>shot(b).attack.sequence=true],
  [1,b=>shot(b).attack.sequence=1],[1,b=>shot(b).attack.elapsed=7],
  [1,b=>b.events.filter(e=>e.attack)[2].target.entity[1]++],
  [1,b=>{
    const seen=structuredClone(b.events.find(e=>e.kind==="neutral_observed" && e.target.entity[0]===411));
    seen.event_id="f".repeat(64);
    const {second,tick,net_tick}=b.positions.at(-1);
    seen.end=seen.known=seen.start={second,tick,net_tick};
    b.events.push(seen);
  }],
  [1,b=>{
    const [,second,third]=b.events.filter(e=>e.attack);
    second.attack.elapsed=39;
    third.attack.elapsed=72;
  }],
  [1,b=>b.events[0].attack=shot(b).attack],[1,b=>delete shot(b).attack],
  [2,b=>b.attack_income=null],[2,b=>delete b.neutral_evidence],
  [2,b=>b.neutral_evidence.intervals[1].gold_after++],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].received.tick++],
  ...badBooks.map(change=>[2,b=>change(b.attack_income)])
];
for (const [stage,alter] of badLayers) {
  const copy = structuredClone(payload.examples[duel]);
  alter(copy[stage]);
  assert.throws(()=>verify(copy,duel),/Invalid decision record/,String(alter));
}
console.log("Independent attack and income checks:",payload.income.length,"controls,",badLayers.length,"rejections");

const visit = payload.examples.findIndex(([p]) => p.actor.second === 860);
assert.equal(visit,5);
const neutral = payload.examples[visit][2].neutral_evidence;
assert.equal(neutral.intervals.length,3);
assert(!("neutral_evidence" in payload.examples[visit][0] || "neutral_evidence" in payload.examples[visit][1]));
const invalidIntervals = [
  [0,b=>b.neutral_evidence=neutral],
  [1,b=>b.neutral_evidence=neutral],
  [1,b=>{
    const [first,other] = b.events.filter(e=>e.kind==="neutral_observed");
    other.target.entity[0]=first.target.entity[0];
  }],
  [1,b=>{
    const [first,other] = b.events.filter(e=>e.kind==="neutral_observed");
    other.target.entity=[first.target.entity[0],first.target.entity[1]+1];
  }],
  [2,b=>b.neutral_evidence=null],
  [2,b=>b.neutral_evidence.schema="synthetic-neutral/2"],
  [2,b=>b.neutral_evidence.intervals=[]],
  [2,b=>b.neutral_evidence.intervals.reverse()],
  [2,b=>b.neutral_evidence.intervals.push(neutral.intervals[2])],
  [2,b=>b.neutral_evidence.intervals[0].target=neutral.intervals[0].entity],
  [2,b=>b.neutral_evidence.intervals[1].player.source_identity="b".repeat(64)],
  [2,b=>b.neutral_evidence.intervals[0].entity[1]++],
  [2,b=>b.neutral_evidence.intervals[1].gold_before=null],
  [2,b=>b.neutral_evidence.intervals[1].gold_after=0],
  [2,b=>b.neutral_evidence.intervals[2].gold_after=1.5],
  [2,b=>b.neutral_evidence.intervals[0].start.tick++],
  [2,b=>b.neutral_evidence.intervals[0].end.second++],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].received=neutral.intervals[1].end],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].received.net_tick++],
  [2,b=>b.neutral_evidence.intervals[2].receipts.reverse()],
  [2,b=>b.neutral_evidence.intervals[1].receipts.push(neutral.intervals[1].receipts[0])],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].gold=true],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].gold=null],
  [2,b=>b.neutral_evidence.intervals[1].receipts[0].gold=0],
  [2,b=>b.neutral_evidence.intervals[2].receipts[0].gold=Number.MAX_SAFE_INTEGER],
  [2,b=>b.neutral_evidence.intervals[2].receipts[1].received.net_tick-=6],
  [2,b=>b.neutral_evidence.intervals[0].receipts[0].damage=-1],
  [2,b=>Object.assign(b.windows[3].amounts.neutral_gold,{complete:true,value:0})]
];
for (const [stage,alter] of invalidIntervals) {
  const copy = structuredClone(payload.examples[visit]);
  alter(copy[stage]);
  assert.throws(()=>verify(copy,visit),String(alter));
}
// Without an independent class ledger, all existing layers must still validate.
const partial = structuredClone(payload.examples[visit]);
delete partial[2].neutral_evidence;
verify(partial,visit);
console.log("Rejected",invalidIntervals.length,"neutral receipt, ownership and disclosure contradictions");
for (const extra of payload.extras) verify(extra,0);
for (const item of Object.values(payload.feedback)) verify(item,0);
const crossings = payload.feedback.crossings[1].events;
const stamps = kind => crossings.filter(e => e.kind === kind).map(e => e.end.second);
assert.deepEqual(stamps("enter_camp_area"),[621]);
assert.deepEqual(stamps("leave_camp_area"),[622]);
assert.deepEqual(stamps("entity_changed"),[624]);
assert.deepEqual(stamps("enemy_visible"),[620,621,622,624]);
assert.deepEqual(stamps("enemy_visibility_lost"),[621,622,623]);
console.log("Feedback evidence checked", Object.keys(payload.feedback).length, "cases");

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
for (const record of payload.evidence.filter(([, ,o])=>
  o.events.some(e=>e.kind==="camp_clear") && o.events.some(e=>e.kind==="death"))) {
  const copy=structuredClone(record), o=copy[2];
  const first=o.episodes.find(p=>["back_to_wave","return_after_clear"].includes(p.phase));
  if (o.events.find(e=>e.kind==="death").end.second===copy[0].actor.second+3) {
    assert.equal(first.phase,"back_to_wave");
    first.phase="return_after_clear";
    first.evidence.unshift(o.events.find(e=>e.kind==="camp_clear").event_id);
  } else {
    assert.equal(first.phase,"return_after_clear");
    first.phase="back_to_wave";
    first.evidence.shift();
  }
  assert.throws(()=>verify(copy,0));
}
console.log("Life and return evidence checked",payload.evidence.length,"cases,",rewrites,"window rewrites, one stale clear");
// A different visible target is a legitimate choice. A recycled entity is not.
const other = structuredClone(payload.examples[0]);
other[1].order.target = other[0].wave[1];
verify(other,0);
// Each edit below preserves local types. Keep associated episode pointers plausible as well.
const sampled = [
  [0,"replace initial enemy serial",a=>a.events.find(e=>e.kind==="enemy_visible").target.entity[1]++],
  [4,"omit initial neutral",a=>a.events=a.events.filter(e=>e.kind!=="neutral_observed")],
  [0,"remove initial position",a=>a.events=a.events.filter(e=>e.kind!=="position_available")],
  [1,"invent an extra recovery",a=>{
    const last = structuredClone(a.events.at(-1));
    last.event_id="1".repeat(64);
    a.events.push(last);
  }],
  [4,"invent entry from stationary origin",a=>{
    const e = a.events.find(e=>e.kind==="position_available");
    e.kind="enter_camp_area"; e.source="camp";
    a.episodes=[{phase:"inside_camp",known:e.known,evidence:[e.event_id]}];
  }],
  [2,"shift an entry by one second",a=>{
    const e = a.events.find(e=>e.kind==="enter_camp_area");
    const stamp = ({second,tick,net_tick})=>({second,tick,net_tick});
    e.start=stamp(a.positions[6]); e.end=e.known=stamp(a.positions[7]);
    a.episodes.find(x=>x.phase==="inside_camp").known=e.known;
  }],
  [2,"hide an observed entry",a=>{
    a.events=a.events.filter(e=>e.kind!=="enter_camp_area");
    a.episodes=a.episodes.filter(x=>x.phase!=="inside_camp");
  }],
  [1,"shorten an approach to one step",a=>{
    a.events.find(e=>e.kind==="approach_camp").start=a.events.find(e=>e.kind==="leave_wave_area").end;
  }],
  [0,"span movement in a stationary event",a=>{
    a.events.find(e=>e.kind==="stationary").start=a.events.find(e=>e.kind==="attack_lane_creep").start;
  }],
  [1,"start a position loss at the wrong sample",a=>{
    a.events.find(e=>e.kind==="position_lost").start=a.events[0].start;
  }],
  [2,"hide action sequence",a=>a.episodes=[{phase:"unknown",known:null,evidence:[]}]],
  [2,"reorder action sequence",a=>a.episodes.reverse()],
  [1,"repeat action phase",a=>a.episodes.push(a.episodes.at(-1))],
  [3,"approach by a different enemy",a=>a.events.find(e=>e.kind==="enemy_approaching").target.entity[1]++],
  [3,"approach without observed contact",a=>a.events=a.events.filter(e=>e.kind!=="enemy_visible")],
  [3,"invent wave movement without registered creeps",a=>{
    const e = a.events.find(e=>e.kind==="enemy_approaching");
    Object.assign(e,{kind:"leave_wave_area",target:null,source:"wave",change:{player:12,reference:0}});
    a.episodes.splice(1,0,{phase:"left_wave",known:e.known,evidence:[e.event_id]});
  }],
  [2,"hide supporting distance change",a=>a.events.find(e=>e.kind==="leave_wave_area").change=null],
  [2,"invert observed direction",a=>a.events.find(e=>e.kind==="move_away_from_wave").change.player=-900],
];
const accepted = [];
for (const [i,name,change] of sampled) {
  const [p,a] = structuredClone(payload.examples[i]);
  change(a);
  try {
    validate(a,"action",items[i],p);
    accepted.push(name);
  } catch (error) {
    assert.match(error.message,/Invalid decision record/);
  }
}
assert.deepEqual(accepted,[]);
for (const layer of [1,2]) {
  const copy = withinSecond([8,8],[9,9]);
  copy[layer].events.find(e=>e.kind===(layer===1 ? "attack_lane_creep" : "lane_gold")).target.entity[1]++;
  assert.throws(()=>verify(copy,0),/Invalid decision record/);
}
console.log("Rejected", sampled.length+2, "contact, movement and phase contradictions");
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
