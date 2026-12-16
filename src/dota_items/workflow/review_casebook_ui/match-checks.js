"use strict";

// Untrusted JSON. Verify the exercise contract before a panel can consume a
// field. The page separately checks transport and case identity digests.
const MatchChecks=(()=>{
  const outcomes=typeof module!=="undefined"?require("./match-outcomes.js"):MatchOutcomes;
  const reviewChecks=typeof module!=="undefined"?require("./match-review.js"):MatchReview;
  const schema="carry-journey/1";
  const topics=["opening","hit","wave","support","exit","support","wave","siege"];
  const anchors=[18,41,46,188,715,1140,2140,2290];
  const cohorts=[1,1,1,80,100,120,140,160];
  const sites="lane front flank tower retreat camp lotus other base support objective high home river";
  const numbers="health mana hits gold speed attack_range camp_seen wave_eta ally_eta objective_eta tp_min respawn allies enemies";
  const flags="tower ready skill route tp landing buyback";
  const commands={
    opening:"move", hit:"cast attack", wave:"hold withdraw move",
    exit:"move attack", support:"walk teleport", siege:"push guard withdraw"
  };
  const results={
    opening:"join opposing station ally_left", hit:"launch impact lethal escape",
    wave:"pulling neutral engaged join opposing position",
    exit:"neutral next position clear resupply", support:"channel cancel arrive ally_left objective_end fight_end",
    siege:"contact defend spend escape buyback"
  };
  const common="spot damage taken payment hits death spawn gap close".split(" ");
  const directed=("cast attack teleport walk push spot join opposing ally_left launch impact lethal payment "+
    "damage taken pulling neutral engaged next channel cancel arrive objective_end fight_end contact defend buyback").split(" ");
  const measured="cast launch impact lethal payment damage taken hits engaged next resupply contact defend spend".split(" ");
  const base="schema stage number selection_id case_id ";
  const check=value=>{if (!value) throw new Error("Invalid practice record");};
  const exact=(v,fields)=>v && typeof v==="object" && !Array.isArray(v) &&
    Object.keys(v).length===fields.split(" ").length && fields.split(" ").every(k=>Object.hasOwn(v,k));
  const digest=v=>typeof v==="string" && /^[a-f0-9]{64}$/.test(v);
  const count=(v,max=999999)=>Number.isSafeInteger(v) && v>=0 && v<=max;
  const pos=v=>Array.isArray(v) && v.length===2 && v.every(n=>Number.isSafeInteger(n) && Math.abs(n)<=20000);
  const unit=v=>pos(v) && v.every(n=>n>=0);
  const actor=v=>unit(v) && v[0]===100 && v[1]===7;
  const same=(a,b)=>a===b || (a && b && typeof a==="object" && typeof b==="object" &&
    Array.isArray(a)===Array.isArray(b) && Object.keys(a).length===Object.keys(b).length &&
    Object.keys(a).every(k=>Object.hasOwn(b,k) && same(a[k],b[k])));
  const tick=second=>second*30+1;
  function stamp(v,atStart=false) {
    if (!Array.isArray(v) || v.length!==3 || !v.every(n=>count(n))) return false;
    const [second,simulation,network]=v;
    const step=simulation-tick(second);
    // Only this synthetic source has a declared 30-tick clock and 90 paused ticks.
    return count(step,atStart?0:29) && network===simulation+2984+(second>=1143?90:0);
  }

  function scheduled(item,number) {
    const n=number-1, match=401+Math.floor(n/16), index=Math.floor(n%16/2);
    check(exact(item,"number selection_id match_id player_slot hero_id team index second topic") &&
      count(n,159) && item.number===number && digest(item.selection_id) && item.match_id===match &&
      item.player_slot===(match===404?128:0) && item.hero_id===6 && item.team===(match===404?3:2) &&
      item.index===index && item.topic===topics[index] && item.second===anchors[index]+n%2);
  }

  function catalog(data) {
    check(exact(data,"schema items") && data.schema===schema && Array.isArray(data.items) &&
      data.items.length===160);
    const ids=new Set();
    for (const [i,item] of data.items.entries()) {
      scheduled(item,i+1);
      check(!ids.has(item.selection_id));
      ids.add(item.selection_id);
    }
    return data;
  }

  function perspective(s,item) {
    check(exact(s,"source clock status actor life xy sites units seen batch target trigger starting_pair "+numbers+" "+flags) &&
      digest(s.source) && stamp(s.clock,true) && s.clock[0]===item.second &&
      ["alive","missing","dead"].includes(s.status) && count(s.life,99) && s.life>0 &&
      (s.status==="missing"?s.actor===null:actor(s.actor)) &&
      (s.status==="alive"?pos(s.xy):s.xy===null) &&
      exact(s.sites,sites) && Object.values(s.sites).every(pos) &&
      Array.isArray(s.units) && Array.isArray(s.seen) &&
      (s.batch===null || count(s.batch,9999)) && (s.target===null || unit(s.target)) &&
      numbers.split(" ").every(k=>s[k]===null || count(s[k])) &&
      flags.split(" ").every(k=>s[k]===null || typeof s[k]==="boolean") &&
      (s.camp_seen===null || s.camp_seen<=item.second) && [null,"death","roshan"].includes(s.trigger) &&
      (s.status==="alive" || ["health","mana","hits","ready","skill"].every(k=>s[k]===null)) &&
      (s.status!=="missing" || !s.units.length && !s.seen.length && s.target===null));
    const first=s.starting_pair;
    if(item.topic==="opening" && s.status!=="missing") {
      check(exact(first,"clock actor life ally actor_xy ally_xy") &&
        stamp(first.clock,true) && first.clock[0]===0 && same(first.actor,s.actor) &&
        first.life===s.life && same(first.ally,[200,3]) && pos(first.actor_xy) && pos(first.ally_xy));
    } else check(first===null);
    const indices=new Set([100]);
    for (const u of s.units) {
      check(exact(u,"entity kind team xy hp batch") && unit(u.entity) && !indices.has(u.entity[0]) &&
        ["hero","neutral","lane","building"].includes(u.kind) &&
        (u.kind==="neutral"?u.team===4:[2,3].includes(u.team)) &&
        pos(u.xy) && count(u.hp) && u.hp>0 && (u.batch===null || count(u.batch,9999)));
      indices.add(u.entity[0]);
    }
    for (const u of s.seen) {
      check(exact(u,"entity xy at") && unit(u.entity) && !indices.has(u.entity[0]) &&
        pos(u.xy) && stamp(u.at,true) && u.at[0]<item.second);
      indices.add(u.entity[0]);
    }
    if (s.target) {
      const u=s.units.find(v=>same(v.entity,s.target));
      const kind=item.topic==="support"?"hero":item.topic==="siege"?"building":"lane";
      check(!same(s.actor,s.target) && (!u || u.team===5-item.team && u.kind===kind &&
        (kind!=="lane" || u.batch===s.batch)));
    }
  }

  function forecast(item,s) {
    const [goal,span]=outcomes.primary[item.topic];
    const ally=s.units.some(u=>u.team===item.team && u.kind==="hero");
    const wave=s.units.some(u=>u.team!==item.team && u.kind==="lane");
    const target=s.units.find(u=>same(u.entity,s.target));
    const clock=end=>end===null || s.tp_min===null?null:s.tp_min<=end;
    const tests={
      opening:()=>[wave,ally,s.route],
      hit:()=>[target?target.hp<=90:null,s.ready,
        !s.xy || !target || s.attack_range===null?null:
          Math.hypot(s.xy[0]-target.xy[0],s.xy[1]-target.xy[1])<=s.attack_range],
      wave:()=>[wave,ally,s.camp_seen===null?null:item.second-s.camp_seen<=5],
      support:()=>[s.tp,s.landing,clock(s.ally_eta),clock(s.objective_eta)],
      exit:()=>[s.tower,s.units.some(u=>u.kind==="neutral"),s.wave_eta===null?null:true],
      siege:()=>[s.buyback,s.skill,s.route]
    }[item.topic]();
    const prediction=s.status!=="alive"?"unknown":tests.includes(false)?"no":
      tests.every(v=>v===true)?"yes":"unknown";
    return {goal,span,prediction};
  }

  function eventShape(e,item,action) {
    check(exact(e,"id index actor life kind occurred received known target site batch value xy") &&
      count(e.index,7) && count(e.life,99) && e.life>0 && actor(e.actor) &&
      typeof e.id==="string" && /^[0-9]{4}$/.test(e.id.slice(-4)) &&
      e.id===[item.match_id,item.player_slot,e.index,e.life,e.id.slice(-4)].join(".") &&
      (e.target===null || unit(e.target)) && (e.site===null || sites.split(" ").includes(e.site)) &&
      (e.batch===null || count(e.batch,9999)) && (e.value===null || count(e.value)) &&
      (e.xy===null || pos(e.xy)) && stamp(e.occurred) && stamp(e.received) && stamp(e.known));
    const start=anchors[e.index], span=action?10:30, topic=topics[e.index];
    const permitted=(action?commands:results)[topic].split(" ");
    check(permitted.includes(e.kind) || !action && common.includes(e.kind));
    if (directed.includes(e.kind)) check(e.target);
    if (action && e.kind!=="cast") check(e.value===null);
    if (["spot","buyback"].includes(e.kind)) check(same(e.target,[210,5]));
    if (["ally_left","cast"].includes(e.kind) || topic==="hit" && e.kind==="escape")
      check(same(e.target,[200,3]));
    if (measured.includes(e.kind) || topic==="exit" && ["position","neutral"].includes(e.kind))
      check(e.value!==null);
    if (["launch","impact","lethal","payment"].includes(e.kind)) check(e.value>0);
    if (e.kind==="gap")
      check([e.xy,e.site,e.target].every(x=>x===null) && [0,1,2].includes(e.value));
    else check(e.batch!==null);
    if (action || !["gap","hits","spot","position","close","death"].includes(e.kind)) check(e.site);
    if (!["gap","close","hits","death","attack"].includes(e.kind)) check(e.xy);
    if (e.kind==="close") {
      check([6,7,8,9,20,21,30,31].includes(e.occurred[0]-start) && stamp(e.occurred,true) &&
        same(e.known,e.occurred) && [e.target,e.site,e.value,e.xy].every(x=>x===null));
    }
    check(e.occurred[1]>tick(Math.max(start,item.second)) &&
      e.occurred[1]<=e.received[1] && e.received[1]<=e.known[1] &&
      e.known[1]<=tick(Math.min(start+1,item.second)+span));
  }

  function stream(events,item,action,prior=[]) {
    check(Array.isArray(events));
    const ids=new Set(prior.map(e=>e.id));
    let last;
    for (const e of events) {
      eventShape(e,item,action);
      check(!ids.has(e.id));
      ids.add(e.id);
      check(!last || last.known[1]<e.known[1] || last.known[1]===e.known[1] &&
        (last.occurred[1]<e.occurred[1] || last.occurred[1]===e.occurred[1] && last.id<e.id));
      last=e;
    }
    for (const seal of events.filter(e=>e.kind==="close")) {
      check(!events.some(e=>e.index===seal.index && e.life===seal.life && e!==seal &&
        e.occurred[1]<=seal.occurred[1] && (e.kind==="gap" || e.known[1]>seal.occurred[1] ||
          e.kind==="close" && e.occurred[1]===seal.occurred[1])));
    }
  }

  // Verify the event's role and physical site independently of whether the
  // producer used it as a witness. Other chapters retain their own cohorts.
  function chapter(p,events,action) {
    const {item,state}=p;
    for (const e of events) {
      if (action && e.index===item.index) check(state.status==="alive" && e.life===state.life);
      const topic=topics[e.index], cohort=cohorts[e.index];
      if (topic==="exit") continue;
      if (action || ["close","escape","buyback","spend","ally_left"].includes(e.kind))
        check(e.batch===cohort);
      if (["join","opposing"].includes(e.kind)) {
        check(e.target[0]!==e.actor[0]);
        const observed=state.units.find(u=>u.entity[0]===e.target[0]);
        if (observed) check(observed.kind==="lane" &&
          observed.team===(e.kind==="join"?item.team:5-item.team));
        if (observed && e.batch===observed.batch)
          check(events.some(r=>r.kind===e.kind && r.occurred[1]===e.occurred[1] &&
            same(r.target,observed.entity)));
      }
      if (e.kind==="cast") check(e.site==="lane" && same(e.xy,state.sites.lane));
      if (topic==="wave" && ["pulling","neutral","engaged"].includes(e.kind) && e.site==="camp")
        check(same(e.xy,state.sites.camp));
      if (topic==="siege" && e.kind==="withdraw")
        check(e.site==="retreat" && same(e.xy,state.sites.retreat));
      if (e.kind==="defend") check(same(e.target,[291,cohort]));
      if (["contact","defend","spend"].includes(e.kind)) {
        const fixed={contact:["high"],defend:["home"],spend:["high","home"]};
        check(fixed[e.kind].includes(e.site) && same(e.xy,state.sites[e.site]));
      }
    }
  }

  function chronology(orders,results,p) {
    const all=[...orders,...results].sort((a,b)=>a.occurred[1]-b.occurred[1]);
    const killed=new Map(), unique=new Set();
    const heroes=new Set([100,200,210,...p.state.seen.map(u=>u.entity[0])]);
    const lanes=new Map();
    for(const u of p.state.units) {
      if (u.kind==="hero") heroes.add(u.entity[0]);
      if (u.kind==="lane") lanes.set(u.entity.join("."),[u.batch,u.team]);
    }
    function once(key) {
      check(!unique.has(key));
      unique.add(key);
    }
    const history=new Map(), shots=new Map();
    for (const e of all) {
      const {kind,index,life,target}=e, t=e.occurred[1];
      const topic=topics[index];
      if (kind==="death") {
        check(!killed.has(life));
        killed.set(life,t);
      }
      if (killed.get(life)<t) {
        // An arrow already in flight can still kill and pay out. The
        // player's subsequent commands cannot belong to the lost life.
        const shot=topic==="hit" && results.some(r=>r.kind==="launch" && r.life===life &&
          index===r.index && same(r.target,target) && r.occurred[1]<killed.get(life));
        check(!orders.includes(e) && !["launch","station","position","arrive","channel","contact",
          "defend","spend"].includes(kind) && !(kind==="escape" && topic==="siege") &&
          !(kind==="damage" && topic==="support") && (kind!=="payment" || shot));
      }
      if (["join","opposing"].includes(kind)) once([kind,t,...target].join("."));
      if (["hits","position","station"].includes(kind)) once(kind+"."+t);
      if (kind==="lethal") {
        once([kind,index,life,e.value].join("."));
        once(["victim",...target].join("."));
      }
      const allied=["join","pulling","engaged"].includes(kind);
      const opponent=kind==="opposing" || topic==="wave" && kind==="payment" && e.site==="lane";
      if (allied || opponent) {
        const key=target.join("."), value=[e.batch,allied?p.item.team:5-p.item.team];
        check(!heroes.has(target[0]) && (!lanes.has(key) || same(lanes.get(key),value)));
        lanes.set(key,value);
      } else if (topic==="hit" && ["attack","launch","impact","lethal","payment"].includes(kind)) {
        check(!heroes.has(target[0]));
        const slot=[index,life,t,target[0]].join(".");
        if (shots.has(slot)) check(shots.get(slot)===target[1]);
        else shots.set(slot,target[1]);
      }
      if (kind==="buyback") once(kind+"."+index);
      // Distinguish an earlier generation from A -> B -> A. A simultaneous
      // ambiguous encounter retains the conflict verdict of the meeting.
      if (!target || !["attack","launch","impact","lethal","damage","payment",
        "join","opposing"].includes(kind)) continue;
      const slot=life+"."+target[0];
      if (!history.has(slot)) history.set(slot,new Map());
      const snapshots=history.get(slot);
      if (!snapshots.has(t)) snapshots.set(t,new Set());
      snapshots.get(t).add(target[1]);
    }
    for (const snapshots of history.values()) {
      let previous=new Set();
      const expired=new Set();
      for (const generations of snapshots.values()) {
        for (const gen of generations) check(!expired.has(gen));
        for (const gen of previous) if (!generations.has(gen)) expired.add(gen);
        previous=generations;
      }
    }
  }

  // The departure source explicitly supplies one frame per second. Only
  // command and combat packets may be fractional. Health and mana readings
  // must describe the same location in the same life as the player sample.
  function departureSamples(events,state) {
    const samples=["position","hits","spawn","resupply","neutral","next","spot"];
    const positions=new Map(), seen=new Set(), holes=new Set();
    const membership=new Map(state.units.filter(u=>u.kind==="lane").map(u=>[u.entity.join("."),u.batch]));
    const deaths=events.filter(e=>e.kind==="death");
    const spawns=events.filter(e=>e.kind==="spawn");
    check(spawns.length<=1);
    const current=e=>e.life===state.life;
    const time=e=>e.occurred[1];
    const place=xy=>["lane","camp","base","other"].find(k=>same(state.sites[k],xy)) || null;
    for (const e of events) {
      const t=time(e);
      if (e.kind==="gap") {
        check(stamp(e.occurred,true) && !holes.has(t));
        holes.add(t);
      }
      if (!samples.includes(e.kind)) continue;
      check(stamp(e.occurred,true) && same(e.occurred,e.known));
      if (e.kind==="position") {
        check(!positions.has(t) && e.site===place(e.xy) && e.batch===state.batch &&
          !deaths.some(d=>d.life===e.life && time(d)<=t) &&
          (current(e) || spawns.some(s=>e.life===s.life && time(s)<=t)));
        positions.set(t,e);
      }
      if (e.target) {
        const key=t+"."+e.target[0];
        check(!seen.has(key));
        seen.add(key);
      }
      if (e.kind==="next") {
        const unit=e.target.join(".");
        check(!membership.has(unit) || membership.get(unit)===e.batch);
        membership.set(unit,e.batch);
      }
    }
    for (const t of holes) check(!positions.has(t));
    for (const e of events) {
      if (!["hits","resupply","spawn"].includes(e.kind)) continue;
      const pos=positions.get(time(e));
      check(pos && e.life===pos.life && e.batch===pos.batch && same(e.xy,pos.xy) && e.site===pos.site);
      if (e.kind==="spawn") check(e.life===state.life+1 && deaths.some(d=>current(d) && time(d)<time(e)));
    }
  }

  function binding(body,item,stage) {
    check(body && body.schema===schema && body.stage===stage && body.number===item.number &&
      body.selection_id===item.selection_id && digest(body.case_id));
  }
  function layer(body,item,stage,p=null,a=null) {
    scheduled(item,item.number);
    binding(body,item,stage);
    if (stage==="observation") {
      check(exact(body,base+"item state forecast") && same(body.item,item));
      perspective(body.state,item);
      check(same(body.forecast,forecast(item,body.state)));
    } else {
      check(body.case_id===p.case_id);
      if (stage==="action") {
        layer(p,item,"observation");
        check(exact(body,base+"events"));
        stream(body.events,item,true);
        chapter(p,body.events,true);
      } else {
        check(stage==="outcome" && exact(body,base+"events windows"));
        layer(a,item,"action",p);
        stream(body.events,item,false,a.events);
        chapter(p,body.events,false);
        if (item.topic==="exit") departureSamples(body.events,p.state);
        else chronology(a.events,body.events,p);
        check(same(body.windows,outcomes.windows(p,a,body)));
      }
    }
    return body;
  }

  function review(body,item,items,summary) {
    const group=items.filter(r=>r.match_id===item.match_id);
    check(group.length===16 && same(item,items[item.number-1]) && typeof summary==="boolean" &&
      exact(body,"schema purpose selection_id match_id scheduled clips"+(summary?" evidence":" positions")) &&
      body.schema===schema && body.purpose===(summary?"post_game_summary":"post_game_highlights") &&
      body.match_id===item.match_id && body.selection_id===item.selection_id && body.scheduled===group.length &&
      Array.isArray(body.clips) && body.clips.length<=5);
    const chosen=new Set();
    for (const c of body.clips) {
      check(exact(c,"selection_id second"+(summary?" topic role kind direct command":"")) &&
        group.some(x=>x.selection_id===c.selection_id && x.second===c.second) &&
        !chosen.has(c.selection_id));
      chosen.add(c.selection_id);
    }
    if (summary) {
      check(Array.isArray(body.evidence) && body.evidence.length===group.length);
      for (const [i,row] of body.evidence.entries()) {
        check(Array.isArray(row) && row.length===3);
        const [p,a,o]=row;
        layer(p,group[i],"observation");
        const opening=body.evidence[0][0].state.starting_pair;
        if(opening && p.state.starting_pair)check(same(opening,p.state.starting_pair));
        layer(a,group[i],"action",p);
        layer(o,group[i],"outcome",p,a);
      }
      check(same(body.clips,reviewChecks.clips(body.evidence)));
    } else {
      check(Array.isArray(body.positions) && body.positions.length===group.length &&
        group.every((x,i)=>body.positions[i]===body.clips.findIndex(c=>c.selection_id===x.selection_id)+1));
    }
    return body;
  }
  function practice(body,item,stage,p=null,a=null) {
    layer(body,item,stage,p,a);
    if (stage!=="observation") check(body.events.every(e=>e.index===item.index));
    if (stage==="outcome") check(a.events.every(e=>e.index===item.index));
  }
  return {catalog,layer,practice,review};
})();
if (typeof module!=="undefined") module.exports=MatchChecks;
