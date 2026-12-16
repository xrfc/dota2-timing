// Retrospective only. A summary must account for omissions as well as clips.
// No pre-game estimates or hand-labeled exercise answers participate in ranking.
"use strict";
const MatchReview=(()=>{
  const outcomes=typeof module!=="undefined"?require("./match-outcomes.js"):MatchOutcomes;
  const {clock:{rate},actionSeconds,spans}=outcomes.contract;
  const full=spans.at(-1);
  const check=v=>{if (!v) throw new Error("Inconsistent practice summary");};
  const same=(a,b)=>a && b && a[0]===b[0] && a[1]===b[1];
  const ascii=(a,b)=>a===b?0:a<b?-1:1;
  const at=e=>e.occurred[1];

  // At the second departure prompt the first result stream carries that
  // exact frame. Only compare fields this stream actually projects.
  function departureFrame({state,item},events) {
    const frame=events.filter(e=>e.index===item.index && at(e)===state.clock[1]);
    const here=frame.find(e=>e.kind==="position");
    check(Boolean(here)===(state.status==="alive"));
    if (here) check(here.life===state.life && same(state.actor,here.actor) &&
      same(state.xy,here.xy) && state.health===here.value);
    for (const [kind,type] of [["next","lane"],["neutral","neutral"],["spot","hero"]]) {
      const units=state.units.filter(u=>u.kind===type && u.team!==item.team);
      const samples=frame.filter(e=>e.kind===kind);
      check(samples.length===units.length && units.every(u=>samples.some(e=>
        e.life===state.life && same(e.target,u.entity) && same(e.xy,u.xy) && e.value===u.hp &&
        (kind!=="next" || e.batch===u.batch))));
    }
  }

  function earlierObservations([p],results,previous,coveredUntil) {
    const {item,state}=p;
    const now=state.clock[1];
    const known=results.filter(e=>e.known[1]<=now);
    if (item.topic==="exit" && previous?.item.index===item.index) departureFrame(p,known);
    for (const e of known) {
      if (e.kind==="death" && e.life===state.life) check(state.status!=="alive");
      if (e.kind==="lethal") check(!state.units.some(u=>same(e.target,u.entity)));
      if (e.kind==="spot") {
        const seen=state.seen.find(u=>same(e.target,u.entity));
        if (state.status!=="missing" && coveredUntil.get(e.id)>=item.second)
          check(seen || state.units.some(u=>same(e.target,u.entity)));
        if (seen) check(seen.at[1]>at(e) || seen.at[1]===at(e) && same(seen.xy,e.xy));
      }
    }
  }

  // The caller has bound a single observer. Check all disclosed starts and
  // unique packets in game time, including packets received out of order.
  function cumulativeHits(evidence,results) {
    const observations=results.filter(e=>e.kind==="hits").map(e=>[at(e),e,e.value]);
    for (const [{state}] of evidence)
      if (state.hits!==null) observations.push([state.clock[1],state,state.hits]);
    const latest=new Map();
    for (const [tick,subject,value] of observations.sort((a,b)=>a[0]-b[0])) {
      const key=JSON.stringify([subject.actor,subject.life]);
      const prior=latest.get(key);
      check(Number.isSafeInteger(value) && value>=0);
      if (prior) check(tick===prior.tick?value===prior.value:value>=prior.value);
      latest.set(key,{tick,value});
    }
  }

  // Build one ledger per revealed layer. Distinct JSON key order makes no
  // difference. Equal source IDs have equal values in every overlapping view.
  function compareViews(evidence) {
    const source=evidence[0][0].state.source;
    const ledgers=[null,new Map(),new Map()];
    const ids=new Map(), camps=new Map(), coveredUntil=new Map();
    let life=0;
    for (const [p,a,o] of evidence) {
      check(p.state.source===source && p.state.life>=life);
      life=p.state.life;
      if (p.state.camp_seen!==null) {
        const camp=p.state.sites.camp.join(".");
        check(!camps.has(camp) || camps.get(camp)<=p.state.camp_seen);
        camps.set(camp,p.state.camp_seen);
      }
      for (const [stage,layer] of [[1,a],[2,o]]) for (const e of layer.events) {
        if(stage===2 && e.kind==="spot")coveredUntil.set(e.id,p.item.second+full);
        const wire=JSON.stringify(e,Object.keys(e).sort());
        if (ids.has(e.id)) check(ids.get(e.id)===wire && ledgers[stage].has(e.id));
        else {
          ids.set(e.id,wire);
          ledgers[stage].set(e.id,e);
        }
      }
    }
    const results=[...ledgers[2].values()];
    cumulativeHits(evidence,results);
    for (const [index,row] of evidence.entries()) {
      earlierObservations(row,results,evidence[index-1]?.[0],coveredUntil);
      const now=row[0].state.clock[1];
      for (const [stage,seconds] of [[1,actionSeconds],[2,full]]) {
        const actual=new Set(row[stage].events.map(e=>e.id));
        for (const e of ledgers[stage].values())
          check(actual.has(e.id)===(at(e)>now && e.known[1]<=now+rate*seconds));
      }
    }
  }

  function candidates([p,a,o]) {
    const {item,state}=p;
    if (state.status!=="alive") return [];
    const {selection_id,second,topic}=item;
    const subject=e=>e.index===item.index && e.life===state.life && same(e.actor,state.actor);
    const sites={
      opening:{move:["front","tower"]},
      hit:{cast:["lane"],attack:["front","lane"]},
      wave:{hold:["lane"],withdraw:["lane"],move:["camp","retreat"]},
      exit:{move:["camp","base","other","lane"],attack:["camp","lane"]},
      support:{walk:["support"],teleport:["support"]},
      siege:{guard:["home"],push:["high"],withdraw:["retreat"]}
    }[topic];
    function related(e) {
      if (!subject(e) || !sites[e.kind]?.includes(e.site)) return false;
      const camp=topic==="exit" && e.site==="camp";
      if (e.batch!==(camp?9:state.batch)) return false;
      if (e.kind==="attack") return e.target && (camp || same(e.target,state.target));
      if (!same(e.xy,state.sites[e.site])) return false;
      if (e.kind==="cast") return same(e.target,[200,3]);
      if (["push","teleport","walk"].includes(e.kind)) return same(e.target,state.target);
      return e.target===null;
    }
    const orders=a.events.filter(related).sort((l,r)=>at(l)-at(r) || ascii(l.id,r.id));
    if (!orders.length) return [];
    const results=o.events.filter(subject);
    const stops=results.filter(e=>["death","gap","spawn"].includes(e.kind));
    const focus=e=>same(e.target,state.target) && e.batch!==null && e.batch===state.batch;
    const support=e=>topic==="support" && e.site==="support" && focus(e);
    const atPoint=e=>support(e) && same(e.xy,state.sites.support);
    const [goal,span]=outcomes.primary[topic];
    const window=o.windows.find(w=>w.span===span);
    const verdict=window.goals[goal];
    const evidence=new Map([...a.events,...results].filter(subject).map(e=>[e.id,e]));
    const pool=[];
    function chain(kind,direct,refs,commands,limit) {
      const known=results.filter(e=>e.known[1]<=limit);
      const channelBefore=last=>known.some(e=>e.kind==="channel" && atPoint(e) && at(e)<at(last) &&
        commands.some(c=>c.kind==="teleport" && at(c)<at(e)));
      if (kind==="cancel") {
        if (!atPoint(direct)) return false;
        const point=known.filter(atPoint);
        return point.some(start=>{
          if (start.kind!=="channel" || at(start)>=at(direct)) return false;
          const cast=commands.findLast(c=>c.kind==="teleport" && at(c)<at(start));
          return cast && !point.some(e=>
            e.kind==="channel" && at(cast)<=at(e) && at(e)<at(start) ||
            e.kind==="cancel" && e!==direct && at(cast)<=at(e) && at(e)<=at(direct) ||
            e.kind==="arrive" && state.tp_min!==null && at(start)<at(e) &&
              at(e)-at(start)>=rate*state.tp_min && at(e)<at(direct));
        });
      }
      if (direct.kind==="payment" && refs.some(e=>e.kind==="payment" &&
          known.filter(k=>k.kind==="payment" && same(k.target,e.target)).length!==1)) return false;
      if (kind==="credit") {
        const hits=refs.filter(e=>e.kind==="impact" && focus(e));
        const fatal=refs.filter(e=>e.kind==="lethal" && focus(e));
        if (hits.length!==1 || fatal.length!==1) return false;
        const impact=hits[0], death=fatal[0];
        if (impact.value!==death.value || at(impact)>at(death)) return false;
        const closed=refs.some(e=>e.kind==="close" && e.batch===state.batch &&
          e.occurred[0]>direct.occurred[0]);
        if (direct.kind==="payment" && (!closed || !focus(direct) || !direct.value || at(death)>at(direct) ||
            impact.occurred[0]!==direct.occurred[0] || death.occurred[0]!==direct.occurred[0])) return false;
        return known.some(e=>e.kind==="launch" && focus(e) && e.value===impact.value &&
          at(e)<at(impact) && commands.some(c=>c.kind==="attack" && at(c)<=at(e)));
      }
      if (direct.kind==="close") return true;
      if (kind==="participate") return support(direct) && direct.value &&
        refs.some(r=>r.kind==="close" && r.batch===state.batch && at(r)>=at(direct)) &&
        refs.some(e=>e.kind==="arrive" && atPoint(e) &&
        at(e)<=at(direct) && (channelBefore(e) || commands.some(c=>c.kind==="walk" && at(c)<at(e))));
      if (kind==="catch") return commands.some(c=>c.kind==="attack" && c.site==="camp" &&
        refs.includes(c) && refs.some(r=>r.kind==="payment" && r.site==="camp" &&
          r.batch===c.batch && same(r.target,c.target) && at(c)<at(r) && at(r)<at(direct)));
      if (kind==="escape") return commands.some(c=>c.kind==="withdraw" &&
        refs.includes(c) && at(c)<at(direct));
      return true;
    }
    function propose(direct,kind,role) {
      const main=kind===goal;
      const limit=state.clock[1]+rate*(main?span:full);
      const commands=orders.filter(e=>e.known[1]<=limit);
      const first=commands[0];
      if (!first || !direct || at(direct)<at(first) || (!main && at(direct)===at(first)) ||
          stops.some(e=>e!==direct && at(first)<=at(e) && at(e)<=at(direct))) return;
      const refs=main?verdict.refs.map(k=>evidence.get(k)):[direct];
      if (refs.some(r=>!r || r.known[1]>limit)) return;
      if (main) {
        if (direct.kind==="close") {
          if (role!=="risk" || !window.complete || at(direct)!==limit) return;
        } else {
          const expected={contact:"station",credit:"payment",reach:"position",catch:"payment",
            participate:"damage",escape:"escape"};
          if (direct.kind!==expected[goal] || (role==="risk" && !["reach","contact"].includes(goal))) return;
        }
      }
      if (!chain(kind,direct,refs,commands,limit)) return;
      pool.push({selection_id,second,topic,role,kind,direct:direct.id,command:first.id});
    }
    if (["yes","no"].includes(verdict.status)) {
      // Ranking can run independently of page validation. Rebuild the
      // primary evidence even if a seal and all its IDs are present.
      const observed=outcomes.windows(p,a,o).find(w=>w.span===span);
      const needed=goal==="catch"?["leave","enter","clear","return","next_wave"]:
        goal==="participate"?["arrive"]:[];
      const supported=[goal,...needed].every(key=>{
        const actual=observed.goals[key], claim=window.goals[key];
        return actual.status===claim.status && actual.refs.length===claim.refs.length &&
          actual.refs.every((id,i)=>id===claim.refs[i]);
      });
      if (supported) {
        const direct=results.find(e=>e.id===verdict.refs.at(-1));
        propose(direct,goal,verdict.status==="yes"?"positive":"risk");
      }
    }
    const arrivals=results.filter(e=>e.kind==="arrive" && support(e));
    for (const e of results) {
      const risk=e.kind==="death" || e.kind==="cancel" && support(e) ||
        e.kind==="buyback" && topic==="siege" && same(e.target,[210,5]) ||
        e.kind==="ally_left" && ["opening","support"].includes(topic) && same(e.target,[200,3]) &&
          arrivals.every(r=>at(r)>at(e));
      if (risk) propose(e,e.kind,"risk");
    }
    return pool;
  }

  function retained(evidence) {
    compareViews(evidence);
    const ordered=evidence.flatMap(candidates).sort((a,b)=>
      Number(b.role==="risk")-Number(a.role==="risk") || a.second-b.second ||
      ascii(a.kind,b.kind) || ascii(a.direct,b.direct));
    const commands=new Set(), chosen=[];
    for (const c of ordered) {
      if (commands.has(c.command)) continue;
      commands.add(c.command);
      if (chosen.some(r=>r.direct===c.direct || r.selection_id===c.selection_id)) continue;
      chosen.push(c);
    }
    return chosen;
  }
  const clips=evidence=>retained(evidence).slice(0,5);
  return {clips,retained};
})();
if (typeof module!=="undefined") module.exports=MatchReview;
