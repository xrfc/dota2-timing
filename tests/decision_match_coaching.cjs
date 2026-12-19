"use strict";
// Compare two independent calculations. The browser implementation receives
// only the public observations, then the end-of-game data in a separate call.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const coach=require("../src/dota_items/workflow/review_casebook_ui/match-coach.js");
const review=require("../src/dota_items/workflow/review_casebook_ui/match-review.js");
const {points,games,pools}=JSON.parse(fs.readFileSync(0,"utf8"));

for(const delay of [-1,21,null,"0",true,0.1])assert.throws(()=>coach.timing(points[0],delay));
const results=points.map(p=>{
  assert.deepEqual(Object.keys(p).sort(),["item","state"]);
  const before=structuredClone(p);
  const initial=coach.timing(p);
  const waits=Array.from({length:initial.span+1},(_,i)=>coach.timing(p,i));
  assert.deepEqual(initial,waits[0]);
  assert.deepEqual(p,before);
  assert.throws(()=>coach.timing(p,initial.span+1));
  return waits;
});

const orders=games.map(rows=>{
  const retained=review.retained(rows);
  assert.deepEqual(retained.slice(0,5),review.clips(rows));
  return {retained,order:coach.arrange(retained)};
});
const arrangements=pools.map(pool=>{
  const before=structuredClone(pool);
  const a=coach.arrange(pool);
  assert.deepEqual(pool,before);
  return a;
});
process.stdout.write(JSON.stringify({results,orders,arrangements}));
