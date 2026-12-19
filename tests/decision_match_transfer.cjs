"use strict";

// Read the exact registration served at /transfer/. Node's default require()
// path is deliberately the older catalog and must reject the new identities.
const fs=require("node:fs"), assert=require("node:assert/strict"), vm=require("node:vm");
const ui="../src/dota_items/workflow/review_casebook_ui/";
const input=JSON.parse(fs.readFileSync(0,"utf8"));
const original=require(ui+"match-checks.js");
original.catalog(input.original);
assert.throws(()=>original.catalog(input.catalog));
const context=vm.createContext({});
vm.runInContext(input.contract,context);
for(const key of ["outcomes","review","checks","coach","guide"]) {
  const js=fs.readFileSync(require.resolve(ui+"match-"+key+".js"),"utf8");
  vm.runInContext(js,context);
}
const {checks,coach,review,guide}=vm.runInContext(
  "({checks:MatchChecks,coach:MatchCoach,review:MatchReview,guide:MatchGuide})",context);
const {catalog,games}=input;
checks.catalog(catalog);
assert.throws(()=>checks.catalog(input.original));
for(const n of [0,64]) {
  const bad=structuredClone(catalog);
  bad.items[n].team=5-bad.items[n].team;
  bad.items[n].player_slot=128-bad.items[n].player_slot;
  assert.throws(()=>checks.catalog(bad));
}

let count=0, waitCount=0;
for(const group of games) {
  const {item,summary,brief,study,waits}=group;
  checks.review(brief,item,catalog.items,false);
  checks.review(summary,item,catalog.items,true);
  const changed=structuredClone(summary);
  changed.evidence[0][0].item.match_id=401;
  assert.throws(()=>checks.review(changed,item,catalog.items,true));
  const result=coach.arrange(review.retained(summary.evidence));
  assert.deepEqual(JSON.parse(JSON.stringify(result)),study);
  for(const [i,[p,a,o]] of summary.evidence.entries()) {
    const local=layer=>({...layer,events:layer.events.filter(e=>e.index===p.item.index)});
    checks.practice(p,p.item,"observation");
    checks.practice(local(a),p.item,"action",p);
    checks.practice(local(o),p.item,"outcome",p,local(a));
    if(o.events.some(e=>e.index!==p.item.index))
      assert.throws(()=>checks.practice(o,p.item,"outcome",p,local(a)));
    assert(guide.factors(p).length>0);
    const bare={item:p.item,state:p.state};
    const actual=Array.from({length:p.forecast.span+1},(_,delay)=>coach.timing(bare,delay));
    assert.deepEqual(JSON.parse(JSON.stringify(actual)),waits[i]);
    if(input.premise.includes(item.match_id)) {
      const flags=checks.premises(p.item,p.state);
      assert.equal(flags.filter(x=>x===false).length,1);
      assert.equal(flags.includes(null),false);
      const target=[1,2,2,0,0,0,2,0][p.item.index];
      assert.equal(flags[target],false);
    }
    count++;
    waitCount+=actual.length;
  }
}
assert.equal(count,384);
assert.equal(waitCount,9408);
process.stdout.write(JSON.stringify([games.length,count,waitCount]));
