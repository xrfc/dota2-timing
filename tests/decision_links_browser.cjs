"use strict";
// Optional DOM replay on the same projections as decision_stream_contract.cjs.
// This complements the end-to-end journeys. No network access to exercise results.
const assert=require("node:assert/strict");
const {createInterface}=require("node:readline");
const {scenario,host}=require("./loopback_browser.cjs");

function checkProjection([point,action,outcome]) {
  try {
    const panel=document.querySelector("#step-content"),revealed=document.querySelector("#revealed");
    const f=outcome.practice.facts,timing=f.camp_timing,t=point.actor.second;
    const result={cases:1,sites:Number(!!timing.entry),clear:Number(!!timing.clear),back:Number(!!timing.back),
      motionCues:outcome.practice.cues.filter(k=>["tower","support","withdraw"].includes(k)).length,
      motionRuns:0,motionLinks:0,
      links:0,visits:0,contests:0,timing:0,tables:0,estimates:0};
    const events=new Map([...action.events,...outcome.events].map(e=>[e.event_id,e]));
    const check=(ok,label)=>{if (!ok) throw new Error(label);};
    function render(i,state) {
      panel.replaceChildren(); revealed.replaceChildren();
      [null,CenterPanels.choose,CenterPanels.actual,CenterPanels.result,CenterPanels.revision][i](panel,state);
      CenterTimeline.show(state,i);
    }
    function checkLinks() {
      for (const b of panel.querySelectorAll(".visit-link")) {
        check(!b.disabled,"disabled "+b.outerHTML);
        b.click();
        const active=document.querySelector(".event-jump[aria-current=true]");
        const proof=document.querySelector(".witness");
        check(active && !active.parentElement.hidden && active.dataset.kind===b.dataset.witnessKind,
          "wrong witness type "+b.outerHTML);
        check(proof.querySelector("code")?.textContent===b.dataset.witness,"wrong ID "+b.outerHTML);
        const e=events.get(b.dataset.witness);
        if (e.site!=null)
          check(proof.querySelector(".note").textContent.split(" · ").includes("营地 "+e.site),"site "+b.outerHTML);
        const at=b.dataset.confirm?e.known:e.end;
        check(active.querySelector("time").textContent===DecisionPanels.time(at.second),"clock "+b.outerHTML);
        result.links++;
        if(b.closest(".visit-overview")) result.visits++;
        if(b.closest(".contest-proof")) result.contests++;
        if(b.closest(".timing-evidence")) result.timing++;
      }
    }
    function checkMotions() {
      const {cues}=outcome.practice, tower=point.practice.situation.tower;
      const expected=new Set();
      if (cues.includes("tower") || cues.includes("support")) expected.add("advance");
      if (cues.includes("withdraw")) expected.add("withdraw");
      for (const box of panel.querySelectorAll(".motion-proof")) {
        const anchors=[...box.querySelectorAll(".motion-link")];
        const family=anchors[0]?.dataset.witnessKind;
        check(anchors.length===2 && expected.delete(family),"duplicate or absent motion anchors");
        const [begin,end]=anchors.map(b=>{
          check(!b.disabled,"disabled motion anchor");
          b.click();
          const active=document.querySelector(".event-jump[aria-current=true]");
          const proof=document.querySelector(".witness");
          const idx=document.querySelector(".trace-bar input").valueAsNumber-t;
          const row=action.positions[idx];
          check(idx>=0 && idx<=4 && row && active===document.activeElement &&
            active.dataset.kind===family && active.querySelector("time").textContent===DecisionPanels.time(row.second),
            "motion focus or timestamp");
          check(proof.textContent.includes(row.position.join("，")) &&
            proof.textContent.includes("采样 tick "+row.tick+" · 网络 tick "+row.net_tick) &&
            proof.querySelector("code").textContent===b.dataset.witness,"wrong motion sample");
          result.motionLinks++;
          return idx;
        });
        check(begin<end && action.positions.slice(1,end+1).every(r=>r.connection==="continuous"),
          "motion past gap");
        const path=action.positions.slice(begin,end+1).map(r=>Math.hypot(
          r.position[0]-tower[0],r.position[1]-tower[1]));
        const sign=family==="advance"?1:-1;
        check(path.slice(1).every((d,i)=>sign*(path[i]-d)>0) &&
          sign*(path[0]-path.at(-1))>=(sign>0?150:500) && Math.min(...path)<=850,
          "motion endpoints cannot prove cue");
      }
      check(!expected.size,"missing motion evidence");
    }
    for (const code of ["clear","enter"]) {
      const choice=point.practice.options.find(o=>o.code===code);
      const allowed=point.practice.situation.next_wave_eta!==null && choice.walk_seconds!==null;
      const s={point,action:null,outcome:null,choice,reason:"",clearing:null,returning:null};
      render(1,s);
      check(!!panel.querySelector(".budget")===allowed,"estimate availability");
      if (allowed) {
        for (const [key,value] of [["clearing",6],["returning",4]]) {
          const input=panel.querySelector("#"+key);
          input.value=value;
          input.dispatchEvent(new Event("input"));
          check(s[key]===value,"estimate input");
        }
      }
      s.action=action;
      render(2,s);
      check(!panel.querySelector(".timing-check,.contest-proof,.windows,.motion-proof"),"premature reveal");
      if(action.source_present && point.camp)
        check(panel.querySelector(".comparison")?.textContent.includes("营地 "+point.camp.site),"action target");
      s.outcome=outcome;
      if(code==="clear") {
        render(3,s);
        result.motionRuns=panel.querySelectorAll(".motion-proof").length;
        checkMotions();
        check(panel.querySelectorAll(".contest-proof").length===f.contest_pairs.length,"pairs");
        checkLinks();
      }
      render(4,s);
      checkMotions();
      const table=panel.querySelector(".timing-check");
      if(!allowed) {check(!table,"unknown estimate");continue;}
      result.estimates++;
      const card=panel.querySelector(".timing-evidence");
      check(card.textContent.includes("目标营地 "+point.camp.site),"target");
      if(!table) {check(!timing.entry && !f.next_wave,"missing timing table");continue;}
      const refs=[timing.entry,timing.clear,timing.back].filter(Boolean);
      const ids=[...card.querySelectorAll(".visit-link")].map(b=>b.dataset.witness);
      check(JSON.stringify(ids)===JSON.stringify(refs),"timing refs");
      const e=events.get(timing.entry),c=events.get(timing.clear),b=events.get(timing.back);
      const expected=[timing.status==="entered"?e.end.second:null,c?.known.second,b?.end.second,f.next_wave?.first]
        .map(at=>at==null?"未确认":String(at-t));
      const seen=[...table.tBodies[0].rows].map(r=>r.cells[2].textContent);
      check(JSON.stringify(expected)===JSON.stringify(seen),"timing data");
      result.tables++;
      checkLinks();
    }
    return result;
  } catch (error) {return {error:String(error),at:point.actor.second,n:point.number,stack:error.stack};}
}

async function sweep({send,run,until,failures,paths}) {
  for (const api of ["Page","Runtime","Network"]) await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1440,height:960,deviceScaleFactor:1,mobile:false});
  await send("Page.navigate",{url:host+"/continuous/"});
  await until(()=>document.querySelector("#progress [aria-current] b")?.textContent==="1");
  const totals={},probes={};
  for await (const line of createInterface({input:process.stdin,crlfDelay:Infinity})) {
    const value=JSON.parse(line);
    if (value.catalog) continue;
    const row=await run(checkProjection,value.probe?value.layers:value);
    if (row.error) throw new Error(JSON.stringify({probe:value.probe,...row}));
    const counts=value.probe?probes:totals;
    for (const key of Object.keys(row)) counts[key]=(counts[key]??0)+row[key];
    assert.deepEqual(failures,[]);
  }
  assert(!paths.some(path=>/\/(action|outcome|highlights)$/.test(path)));
  assert.equal(totals.cases,900);
  assert.equal(totals.motionCues,24);
  assert.equal(totals.motionRuns,20);
  assert.equal(totals.motionLinks,6*totals.motionRuns);
  assert.equal(totals.timing,2*(totals.sites+totals.clear+totals.back));
  assert.equal(totals.links,totals.visits+totals.contests+totals.timing);
  assert(totals.clear && totals.back && totals.visits && totals.contests && probes.contests);
  console.log("Browser event links",JSON.stringify({totals,probes}));
}
scenario(sweep,1440,960,["/continuous/observation"]).catch(e=>{console.error(e);process.exitCode=1;});
