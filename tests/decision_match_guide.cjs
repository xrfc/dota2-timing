"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const file=path.join(__dirname,"../src/dota_items/workflow/review_casebook_ui/match-guide.js");
const g=vm.runInNewContext(fs.readFileSync(file,"utf8")+"\nMatchGuide",{
  MatchContract:require("../src/dota_items/workflow/review_casebook_ui/match-contract-v1.json")
});
const {rows,options}=JSON.parse(fs.readFileSync(0,"utf8"));
const sample=(match,t)=>structuredClone(rows.find(p=>p.item.match_id===match && p.item.second===t));
const compare=(p,code)=>g.conditions(p,options.find(o=>o.code===code));
const has=(card,flag,pattern)=>card.result.some(r=>r.flag===flag && pattern.test(r.text));
const errors=[];
let checks=0;
function check(label,ok) {
  if (!ok) errors.push(label);
  checks++;
}

// No operation, result or prediction is available to this script.
assert.equal(options.length,13);
for (const p of rows) {
  const before=JSON.stringify(p);
  assert.ok(g.factors(p).length);
  for (const option of options) {
    const {to,walk,result}=g.conditions(p,option);
    assert.ok(to && walk && result.length);
    assert.doesNotMatch(JSON.stringify({to,walk,result}),/undefined|NaN|Infinity/);
    assert.ok(result.every(r=>r.text && [true,false,null].includes(r.flag)));
    if (p.state.status==="missing")
      assert.ok(result.every(r=>r.flag===null),"missing observation cannot support or exclude a route");
  }
  assert.equal(JSON.stringify(p),before);
}

const opener=compare(sample(401,18),"cover"), away=compare(sample(406,18),"cover");
check("join at the observed retreat point",/后撤点/.test(opener.to) && /2\.6/.test(opener.walk));
check("teammate across the map",/另一条路/.test(away.to) && /15\.6/.test(away.walk));
check("an ally elsewhere cannot certify support",!has(away,true,/队友/) && has(away,null,/队友/));
check("unknown ally position cannot give a travel time",/未知/.test(compare(sample(402,18),"cover").walk));
check("mirror the teammate",opener.walk===compare(sample(404,18),"cover").walk);
check("following a lane swap needs an ally there",has(compare(sample(401,18),"rotate"),null,/队友/));
check("the other lane has an observed ally",has(compare(sample(406,18),"rotate"),true,/队友.*另一条路/));

const direct=compare(sample(401,41),"last_hit"), short=compare(sample(402,41),"last_hit");
check("already in range",/无需|已在/.test(direct.walk) && has(direct,true,/射程内/));
check("only 90 units to reach range",/90 单位/.test(short.walk) && has(short,false,/靠近/));
check("cover followed by a shot also needs range",has(compare(sample(402,41),"cover"),false,/靠近/));
check("last seen is not a current trading target",has(compare(sample(401,41),"trade"),null,/换血目标/));
const shifted=sample(401,41);
shifted.state.seen[0].xy=shifted.state.sites.river;
check("do not invent a last-seen flank",/河道/.test(g.threat(shifted)) && !/侧翼/.test(g.threat(shifted)));
const noTarget=sample(401,41);
noTarget.state.units=noTarget.state.units.filter(u=>u.entity[0]!==341);
check("another creep cannot prove range",/未知/.test(compare(noTarget,"last_hit").walk));
const previous=sample(401,41);
previous.state.units.find(u=>u.entity[0]===341).batch=0;
check("a different cohort is not the announced target",/未知/.test(compare(previous,"last_hit").walk));

check("no assistance established for a solo pull",has(compare(sample(407,46),"enter"),null,/队友|接应/));
check("stale camp",has(compare(sample(402,46),"enter"),null,/秒前/));
check("visible camp",has(compare(sample(401,46),"enter"),true,/野怪/));
const empty=sample(401,46);
empty.state.units=empty.state.units.filter(u=>u.kind!=="neutral");
check("camp observation alone does not prove stock",!has(compare(empty,"enter"),true,/近野|营地/));
check("cannot assert a pull with unobserved lane",has(compare(sample(410,2140),"enter"),null,/兵群/));
const displaced=sample(401,715), neutral=displaced.state.units.find(u=>u.kind==="neutral");
neutral.xy[0]+=180;
check("registered camp includes the boundary",has(compare(displaced,"clear"),true,/野怪/));
neutral.xy[0]++;
check("unregistered neutral beyond the camp",!has(compare(displaced,"clear"),true,/野怪/));
const back=compare(sample(401,715),"return");
check("estimate a return leg, not origin to origin",/营地/.test(back.walk) && /2\.8/.test(back.walk));
check("return compared with the next wave",has(back,true,/下波.*18 秒/));
check("clearing time remains unknown",has(compare(sample(401,715),"clear"),null,/清营/));
check("lost tower affects shelter",has(compare(sample(402,715),"last_hit"),false,/一塔/));
check("origin wave cannot establish siege help at the distant objective",
  !has(compare(sample(401,1140),"push"),true,/本方.*只/));
const nowAndThen=g.factors(sample(401,1140)).map(row=>row[1]).join(" ");
check("visible opponent and earlier sighting have different identities",
  /250\/120.*争夺点/.test(nowAndThen) && /210\/5.*现在位置未知/.test(nowAndThen));

for (const t of [188,189,1140,1141]) {
  const quick=compare(sample(401,t),"assist");
  check("separate walking and teleport deadlines "+t,
    has(quick,false,/步行.*队友/) && has(quick,true,/传送.*队友/));
  check("teleport on cooldown "+t,!has(compare(sample(402,t),"assist"),true,/传送.*秒/));
  check("no landing "+t,!has(compare(sample(406,t),"assist"),true,/传送.*秒/));
  check("unknown landing "+t,has(compare(sample(409,t),"assist"),null,/落点/));
  for (const code of ["assist","objective","push"]) {
    const card=compare(sample(407,t),code);
    check("narrow objective "+code+" "+t,!has(card,true,/目标.*秒/) && has(card,false,/步行.*目标/));
    if (code==="assist") check("late teleport "+t,has(card,false,/传送.*目标/));
    else check("unconfirmed tower or Roshan "+code+" "+t,has(card,null,code==="push"?/塔/:/肉山/));
  }
}
// A travel time that displays as 11.0 s can still exceed an 11 s deadline.
const near=sample(401,188);
near.state.sites.support=[3521,-4300];
check("unrounded lower bound",has(compare(near,"assist"),false,/步行.*队友/));
near.state.sites.support=[3520,-4300];
check("exact equality",has(compare(near,"assist"),true,/步行.*队友/));
near.state.tp_min=null;
check("unknown cast time",has(compare(near,"assist"),null,/传送.*下界/));
near.state.speed=null;
check("unknown walking time",has(compare(near,"assist"),null,/步行.*下界/));
const far=compare(sample(410,2290),"push");
check("cannot walk from home before respawn",has(far,false,/步行.*复活/));
check("no visible wave is not a denial",has(far,null,/兵群/));
check("a dead player has a known blocker",has(compare(sample(408,2290),"push"),false,/阵亡/));
check("unseen opposing buyback remains unknown",has(compare(sample(409,2290),"push"),null,/对手.*买活/));
assert.deepEqual(errors,[]);
console.log("Guidance checks:",checks,"on",rows.length*options.length,"blind choices");
