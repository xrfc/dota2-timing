"use strict";

// Reuse the original projection checks, then validate the separate practice context.
// No result metadata or answer field is permitted on an earlier projection.
const CenterRecords = (() => {
  const records = typeof module !== "undefined" ? require("./decision-schema.js") : DecisionRecords;
  const trips=typeof module!=="undefined" ? require("./center-trips.js") : CenterTrips;
  const {check,exact,count,eq,entity,list,pair,target,same:recordsSame} = records;
  const kinds = {
    survival:"risk",costly_hit:"result",clear_and_catch:"positive",withdraw:"positive",
    contest:"result",late_wave:"result",tower:"risk",support:"risk",no_replacement:"result",
    low_creep:"result",changed:"question",movement:"question"
  };
  const names = {
    position:"本人位置已知",wave:"当前可见兵线",attack:"普攻就绪",access:"能接到兵",exit:"有安全退路",
    clearance:"清线时间足够",camp:"野怪当前可见",route:"能进入营地",camp_clear:"能及时清营",
    escape:"防身技能资源就绪",ally:"有队友可定位",enemy:"有敌人可定位",fallback:"有撤退参考点",
    next_wave:"有下波时间估计",objective:"有目标时间估计",transport:"转移手段可用",
    equilibrium:"能维持交汇位置",other_lane:"别路有可接兵线",support:"队友能及时接应"
  };
  const gear = {boots:"速度之靴",wand:"魔杖",tp:"传送卷轴",treads:"动力鞋",band:"系带"};
  const description = "code label needs benefit risk timing cost reconsider";
  const known = (o,k)=>typeof k==="string" && Object.hasOwn(o,k);
  const keys = "last_hit hold push trade cover retreat enter clear return rotate base assist objective".split(" ");
  const distance = (a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const distinct = list=>new Set(list).size===list.length;
  function library(data,items) {
    check(exact(data,"archives guide topics") && exact(data.archives,"maps viewer") &&
      Object.values(data.archives).every(x=>["disabled","ready","unavailable"].includes(x)));
    const matches=[...new Set(items.map(i=>i.match_id))];
    check(exact(data.topics,matches.join(" ")) && matches.every(id=>{
      const topics=data.topics[id];
      return exact(topics,"opening wave support objective") && Object.values(topics).every(key=>
        items.some(item=>item.selection_id===key && item.match_id===id));
    }));
    check(list(data.guide,(g,i)=>exact(g,description) && g.code===keys[i] &&
      Object.entries(g).every(([k,v])=>k==="needs" ?
        list(v,c=>known(names,c)) && distinct(v) && v.length>0 :
        typeof v==="string" && v.trim().length && v.length<=80)) && data.guide.length===keys.length);
    return data;
  }
  function situation(body,info,guide) {
    const {actor,readiness:r,units,camp}=body, s=info.situation;
    if (Object.hasOwn(info,"timeline")) {
      const t=info.timeline;
      check(exact(t,"span camps lane") && t.span===30 && (t.lane===null || pair(t.lane)) && camp &&
        list(t.camps,(c,i)=>exact(c,"site center radius") && count(c.site) && pair(c.center) &&
          Number.isFinite(c.radius) && c.radius>0 && [camp,...t.camps.slice(0,i)].every(prev=>
            c.site!==prev.site && distance(c.center,prev.center)>c.radius+prev.radius)));
    }
    check(exact(info,"schema case_id situation options"+(info.timeline ? " timeline" : "")) &&
      exact(s,"case_id recorded_second role tower retreat flank speed next_wave_eta refresh_eta camp_seen support_departed objective_eta escape_slot items") &&
      s.case_id===body.case_id && s.recorded_second===actor.second &&
      ["assigned_carry","no_assignment","disputed_assignment"].includes(s.role) &&
      [s.tower,s.retreat,s.flank].every(p=>p===null || pair(p)) &&
      [s.next_wave_eta,s.refresh_eta,s.objective_eta].every(n=>n===null || count(n)) &&
      [s.camp_seen,s.support_departed].every(n=>n===null || count(n) && n<=actor.second) &&
      (s.speed===null || Number.isFinite(s.speed) && s.speed>0) &&
      (s.escape_slot===null || count(s.escape_slot) && s.escape_slot===r?.skill_slot) &&
      (s.items===null || list(s.items,(v,i)=>Array.isArray(v) && v.length===2 &&
        v[0]===r?.equipped_slots?.[i] && known(gear,v[1])) && s.items.length===r?.equipped_slots?.length));
    const checks=Object.fromEntries(body.candidate_actions.flatMap(a=>a.conditions.map(c=>[c.name,c.status])));
    check((s.camp_seen===actor.second)===(checks.camp_resource_present==="met") &&
      (s.camp_seen===null || !!camp));
    const seen = team=>units.some(u=>u.target.kind==="hero" && u.target.team===team);
    const met = value=>value ? "met" : "unknown";
    const status = {
      position:met(actor.position),wave:checks.lane_resource_present,attack:checks.attack_ready,
      access:checks.lane_accessible,clearance:checks.lane_clearance_feasible,
      camp:checks.camp_resource_present,route:checks.jungle_route_reachable,camp_clear:checks.camp_clearance_feasible,
      escape:s.escape_slot===null ? "unknown" : checks.skill_resources,ally:met(seen(actor.player.observer_team)),
      enemy:met(seen(5-actor.player.observer_team)),fallback:met(s.retreat),
      next_wave:met(s.next_wave_eta!==null),objective:met(s.objective_eta!==null)
    };
    check(Array.isArray(info.options) && info.options.length===guide.length);
    info.options.forEach((o,i)=>{
      const g = guide[i];
      check(exact(o,description+" walk_seconds") && Object.keys(g).every(k=>k==="needs" ||
        o[k]===g[k]) && list(o.needs,(n,j)=>exact(n,"code status") && n.code===g.needs[j] &&
        n.status===(status[n.code] ?? "unknown")) && o.needs.length===g.needs.length);
      let walk=null;
      if (actor.position && s.speed) {
        if (o.code==="retreat" && s.retreat) walk=distance(actor.position,s.retreat)/s.speed;
        if (["enter","clear"].includes(o.code) && camp)
          walk=Math.max(0,distance(actor.position,camp.center)-camp.radius)/s.speed;
      }
      check(walk===null ? o.walk_seconds===null :
        Number.isFinite(o.walk_seconds) && o.walk_seconds>=0 && Math.abs(o.walk_seconds-walk)<=0.0500001);
    });
  }

  // Replay the spatial checks on the visible cohort witnesses only. No lane ETA
  // or elapsed wall time is allowed to fill a gap in these samples.
  function waves(body,point,f) {
    const a=point.actor, at=t=>body.samples[t-a.second];
    const continuous=t=>body.samples.slice(1,t-a.second+1).every(r=>r.connection==="continuous");
    const seen=f.wave_contacts;
    check(list(seen,(s,i)=>exact(s,"second units") && count(s.second) && point.wave.length &&
      s.second>(i ? seen[i-1].second : a.second) && at(s.second)?.second===s.second && at(s.second).tick!==null &&
      list(s.units,(u,j)=>exact(u,"target position health") && Number.isFinite(u.health) && u.health>0 &&
        pair(u.position) && target(u.target) && ["lane","siege"].includes(u.target.kind) &&
        u.target.team!==a.player.observer_team && u.target.entity[0]!==at(s.second).entity?.[0] &&
        (!j || u.target.entity[0]>s.units[j-1].target.entity[0]) &&
        point.wave.every(t=>!eq(t.entity,u.target.entity))) && s.units.length));
    const near=s=>s.units.some(u=>distance(at(s.second).position,u.position)<=500);
    const other=seen.find(s=>continuous(s.second) && distance(a.position,at(s.second).position)>1000 && near(s));
    check(f.other_area===(other?.second ?? null));
    const ids=new Set(), passages=[];
    let shared;
    for (const s of seen) {
      if (!s.units.some(u=>distance(point.practice.timeline?.lane??a.position,u.position)<=500)) continue;
      const keys=s.units.map(u=>u.target.entity.join("/"));
      if (shared && !keys.some(k=>shared.has(k))) break;
      shared=new Set(keys.filter(k=>!shared || shared.has(k)));
      keys.forEach(k=>ids.add(k));
      passages.push(s);
    }
    const w=f.next_wave;
    if (!passages.length) return check(w===null);
    const first=passages[0].second, last=passages.at(-1).second;
    const complete=last-first+1===passages.length && continuous(last);
    const credited=body.events.some(e=>e.kind==="lane_gold" && eq(e.entity,a.entity) &&
      !trips.paymentIssue(e,body,f) &&
      passages.some(s=>s.second===e.end.second && s.units.some(u=>recordsSame(u.target,e.target))));
    check(exact(w,"first last observations close credited targets") &&
      w.first===first && w.last===last && w.observations===passages.length &&
      w.close===(complete ? passages.some(near) : null) && w.credited===credited &&
      list(w.targets,t=>entity(t) && ids.delete(t.join("/"))) && !ids.size);
  }

  function towerPath(point,action) {
    const tower=point.practice.situation.tower, path=[];
    for (const r of action.positions.slice(0,5)) {
      if (!tower || !r.position || !["initial","continuous"].includes(r.connection)) break;
      const x=r.position[0]-tower[0],y=r.position[1]-tower[1];
      const d=Math.sqrt(x*x+y*y);
      check(Number.isFinite(d));
      path.push(d);
    }
    return path;
  }
  // Exhaustively test the ten possible subintervals using the raw coordinates.
  // Stop or reversal within a candidate invalidates that interval.
  function towerRun(path,origin,family) {
    const ahead=family==="advance";
    let best=null;
    for (let i=0;i<path.length;i++) for (let j=i+1;j<path.length;j++) {
      const change=ahead?path[i]-path[j]:path[j]-path[i];
      if (change<(ahead?150:500) || (ahead?path[j]:path[i])>850 ||
          best && change<=best.change) continue;
      if (path.slice(i,j).every((d,k)=>ahead?d>path[i+k+1]:d<path[i+k+1]))
        best={family,first:origin+i,last:origin+j,start:path[i],end:path[j],change};
    }
    return best;
  }
  function towerMotions(point,action,outcome) {
    const path=towerPath(point,action), {cues}=outcome.practice;
    const families=[];
    if (cues.includes("tower") || cues.includes("support")) families.push("advance");
    if (cues.includes("withdraw")) families.push("withdraw");
    return families.map(f=>towerRun(path,point.actor.second,f)).sort((a,b)=>a.first-b.first);
  }
  // Re-derive these three claims from the validated windows. Provenance
  // (a complete feed) and sufficiency to decide the threshold are distinct.
  function verifyThresholds(info,body) {
    const [short,eight]=body.windows, data=info.thresholds;
    check(exact(data,"received_300 received_200 zero_hits"));
    const claim=(key,value,complete,status)=>{
      const row=data[key];
      check(exact(row,"value complete status") && row.value===value &&
        row.complete===complete && row.status===status);
    };
    const damage=short.amounts.damage_received;
    const closed=short.continuous_positions && damage.complete;
    for (const threshold of [200,300]) {
      const above=short.continuous_positions && damage.value!==null && damage.value>=threshold;
      claim("received_"+threshold,damage.value,closed,above?"yes":closed?"no":"unknown");
    }
    const observed=body.samples.slice(0,9).filter(s=>s.last_hits!==null);
    // Regressions and cross-actor deltas have already been checked in DecisionRecords.
    const anyGain=observed.length>1 && observed[0].last_hits<observed.at(-1).last_hits;
    claim("zero_hits",eight.last_hit_delta,eight.continuous_positions && observed.length===9,
      !eight.continuous_positions?"unknown":anyGain?"no":eight.last_hit_delta===0?"yes":"unknown");
  }

  function hindsight(body,info,point,action) {
    const f=info.facts;
    check(exact(info,"schema case_id facts cues unknown thresholds") &&
      list(info.cues,k=>known(kinds,k)) && distinct(info.cues) &&
      Array.isArray(info.unknown) && exact(f,"case_id wave_contacts next_wave trips camp_timing contest_pairs fountain_after_death other_area tower competition contest_shots neutral_damage camp_entered attack_observed clear_confirmed return_after_clear exit_safe"+
        (body.source_present?" observations":"")) &&
      f.case_id===point.case_id && f.exit_safe===null);
    const event = kind=>action.events.find(e=>e.kind===kind)?.end.second ?? null;
    check(f.camp_entered===event("enter_camp_area") && f.attack_observed===event("attack_neutral") &&
      f.clear_confirmed===(body.events.find(e=>e.kind==="camp_clear")?.known.second ?? null) &&
      f.return_after_clear===(body.episodes.find(e=>e.phase==="return_after_clear")?.known.second ?? null));
    waves(body,point,f);
    if (Object.hasOwn(f,"observations")) trips.observations(f,point,action,body);
    const home=point.actor.player.observer_team===2 ? [-6750,-6450] : [6750,6450];
    const respawn=body.samples.find(r=>r.position && eq(r.entity,point.actor.entity) &&
      distance(r.position,home)<=200 && body.events.some(e=>e.kind==="respawn_observed" && e.end.second===r.second));
    check(f.fountain_after_death===(respawn?.second ?? null));
    const records=body.attack_income?.records ?? [];
    const damage=records.filter(r=>r.kind==="damage" && eq(r.hero.entity,point.actor.entity))
      .concat(body.events.filter(e=>e.kind==="neutral_damage"))
      .reduce((sum,r)=>sum+r.amount,0);
    check(f.neutral_damage===(damage || null));
    const shots=trips.competition(records,point,action,body,f);
    check(trips.equal(f.contest_shots,shots.map(e=>e.event_id)));
    const competition=new Set(shots.map(e=>e.target.entity.join("/")));
    check(list(f.competition,t=>entity(t) && competition.delete(t.join("/"))) && !competition.size);
    const path=towerPath(point,action);
    check(path.length<=1 ? f.tower===null : exact(f.tower,"start closest end") &&
      f.tower.start===path[0] && f.tower.closest===Math.min(...path) && f.tower.end===path.at(-1));
    const missing=action.source_present ? [] : ["no_activity"];
    missing.push(...(body.source_present ? body.windows.at(-1).missing : ["no_outcome"]));
    trips.validate(f,point,action,body);
    if (trips.unconfirmedVisits(f.trips,action.events).length) missing.push("unconfirmed_attack");
    if (f.attack_observed!==null && f.neutral_damage===null) missing.push("no_neutral_damage");
    if (body.attack_income?.targets.some(t=>t.credited_sequence===null && t.gold!==null)) missing.push("unlinked_shot");
    check(missing.length===info.unknown.length && missing.every((k,i)=>info.unknown[i]===k));
    // The server alone ranks clips. A single revealed exercise must carry
    // exactly the explanations warranted by its evidence, including cutoffs.
    verifyThresholds(info,body);
    const [short,eight,middle]=body.windows;
    const zero=(w,k)=>w.amounts[k].complete && w.amounts[k].value===0;
    const s=point.practice.situation;
    const focus=point.units.find(u=>recordsSame(u.target,point.focus));
    const observed=point.actor.second, hurt=short.continuous_positions && short.amounts.damage_received.value;
    const edge=body.samples[short.span]?.tick;
    const forward=towerRun(path,observed,"advance");
    const left=event("leave_wave_area");
    const warrants={
      survival:()=>body.windows.some(w=>w.death_evidence==="confirmed" &&
        body.samples.slice(1,w.first_confirmed_death.second-observed).every(r=>r.connection==="continuous")) || hurt>=300,
      costly_hit:()=>focus && hurt>=200 && body.events.some(e=>e.kind==="lane_gold" &&
        eq(e.entity,point.actor.entity) && !trips.paymentIssue(e,body,f) &&
        recordsSame(e.target,point.focus) && (e.known.second<short.end ||
        e.known.second===short.end && edge!=null && e.known.tick<=edge)),
      clear_and_catch:()=>f.trips.some(trip=>trip.catch.length),
      withdraw:()=>towerRun(path,observed,"withdraw") && eight.continuous_positions &&
        eight.death_evidence==="none_recorded" && zero(eight,"damage_received"),
      contest:()=>f.competition.length,
      late_wave:()=>f.trips.some(trip=>trip.overlap.length),
      tower:()=>forward && point.last_seen.filter(u=>observed-u.second>=10).length>=2,
      support:()=>forward && s.support_departed!==null && observed-s.support_departed<=12 &&
        !point.units.some(u=>u.target.kind==="hero" && u.target.team===point.actor.player.observer_team),
      no_replacement:()=>left!==null && left<middle.end && middle.continuous_positions &&
        zero(middle,"lane_gold") && zero(middle,"neutral_gold"),
      low_creep:()=>focus?.health<=100 && eight.continuous_positions && eight.last_hit_delta===0 && zero(eight,"lane_gold"),
      changed:()=>point.wave.length && s.camp_seen===point.actor.second &&
        action.events.some(e=>e.kind==="enemy_visible" && e.end.second>point.actor.second),
      movement:()=>missing.includes("unconfirmed_attack") || f.other_area!==null || event("wave_moved_out")!==null
    };
    check(Object.keys(kinds).every(k=>info.cues.includes(k)===Boolean(point.actor.position && warrants[k]())));
  }

  function layer(data,stage,item,point,action,guide) {
    if (stage==="action") {
      records.validate(data,stage,item,point);
    } else {
      const {practice,...core}=data;
      records.validate(core,stage,item,point,action);
      check(practice?.schema==="synthetic-review-center/2" && practice.case_id===core.case_id);
      if (stage==="observation") situation(core,practice,guide);
      else hindsight(core,practice,point,action);
    }
    return data;
  }

  function summaryFacts(clip,item,guide) {
    check(Array.isArray(clip.evidence) && clip.evidence.length===3);
    const [p,a,o]=clip.evidence;
    layer(p,"observation",item,null,null,guide);
    layer(a,"action",item,p,null,guide);
    layer(o,"outcome",item,p,a,guide);
    const {facts:f,cues}=o.practice, [short,,mid]=o.windows;
    const ref=trips.cueClear(f.trips,"clear_and_catch")??trips.cueClear(f.trips,"late_wave");
    const clear=o.events.find(e=>e.event_id===ref);
    const expected={
      start:short.start, damage_6:short.amounts.damage_received,
      lane_20:mid.amounts.lane_gold,neutral_20:mid.amounts.neutral_gold,
      verified_20:o.attack_income?.windows.find(w=>w.span===20)?.confirmed_gold??null,
      death:o.windows.find(w=>w.death_evidence==="confirmed")?.first_confirmed_death.second??null,
      cleared:clear?.known.second??null, clear_site:clear?.site??null, clear_event:ref??null,
      wave:f.next_wave?.first??null
    };
    check(trips.equal(expected,clip.figures) && cues.includes(clip.kind) &&
      trips.equal(clip.also,cues.filter(k=>k!==clip.kind)));
    return true;
  }
  function highlights(data,items,item,summary,guide) {
    const group=items.filter(x=>x.match_id===item.match_id && x.player_slot===item.player_slot);
    check(exact(data,"schema purpose selection_id match_id scheduled eligible merged clips") &&
      data.schema==="synthetic-highlights/1" && data.selection_id===item.selection_id &&
      data.purpose===(summary ? "post_game_summary" : "post_game_highlights") &&
      data.match_id===item.match_id && data.scheduled===group.length && count(data.merged) &&
      count(data.eligible) && data.eligible<=group.length && list(data.clips,c=>
        exact(c,summary ? "selection_id second kind category also figures evidence" : "selection_id second") &&
        group.some(x=>x.selection_id===c.selection_id && x.second===c.second) &&
        (!summary || known(kinds,c.kind) && c.category===kinds[c.kind] &&
          list(c.also,k=>known(kinds,k) && k!==c.kind) && distinct(c.also) &&
          summaryFacts(c,group.find(x=>x.selection_id===c.selection_id),guide))) &&
      data.clips.length===Math.min(5,data.eligible) && distinct(data.clips.map(c=>c.selection_id)));
    return data;
  }
  return {layer,library,highlights,kinds,names,gear,towerMotions};
})();
if (typeof module!=="undefined") module.exports=CenterRecords;
