"use strict";

const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const records=require("../src/dota_items/workflow/review_casebook_ui/decision-schema.js");
const rules=require("../src/dota_items/workflow/review_casebook_ui/center-schema.js");

for (const {catalog,library,layers,summary,expected} of JSON.parse(readFileSync(0,"utf8"))) {
  const items=records.catalog(catalog), [item]=items;
  const {guide}=rules.library(library,items);
  const validate=([p,a,o])=>{
    rules.layer(p,"observation",item,null,null,guide);
    rules.layer(a,"action",item,p,null,guide);
    rules.layer(o,"outcome",item,p,a,guide);
  };
  validate(layers);
  assert.deepEqual(layers[2].practice.cues,expected ?
    (expected[0]==="advance" ? ["support","tower"] : ["withdraw"]) : []);
  rules.highlights(summary,items,item,true,guide);
  assert.equal(summary.clips.length,expected ? 1 : 0);
  const spans=rules.towerMotions(...layers);
  assert.deepEqual(spans.map(s=>[s.family,s.first-item.second,s.last-item.second]),expected?[expected]:[]);
  if (expected) {
    const bad=structuredClone(summary);
    bad.clips[0].evidence[2].practice.cues=[];
    bad.clips[0].also=[];
    assert.throws(()=>rules.highlights(bad,items,item,true,guide));
  }
  for (const mutate of [
    o=>o.practice.cues=expected?[]:["support","tower"],
    o=>o.practice.facts.tower.closest+=0.1,
    o=>o.practice.facts.tower.start-=0.1
  ]) {
    const wrong=structuredClone(layers);
    mutate(wrong[2]);
    assert.throws(()=>validate(wrong));
  }
}
