"use strict";

// Reuse the original projection checks, then validate the separate practice context.
// No result metadata or answer field is permitted on an earlier projection.
const CenterRecords = (() => {
  const records = typeof module !== "undefined" ? require("./decision-schema.js") : DecisionRecords;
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
    check(exact(info,"schema case_id situation options") &&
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
    for (const s of seen) {
      if (!s.units.some(u=>distance(a.position,u.position)<=500)) continue;
      const keys=s.units.map(u=>u.target.entity.join("/"));
      if (ids.size && !keys.some(k=>ids.has(k))) break;
      keys.forEach(k=>ids.add(k));
      passages.push(s);
    }
    const w=f.next_wave;
    if (!passages.length) return check(w===null);
    const first=passages[0].second, last=passages.at(-1).second;
    const complete=last-first+1===passages.length && continuous(last);
    const credited=body.events.some(e=>e.kind==="lane_gold" && ids.has(e.target.entity.join("/")) &&
      e.end.second>=first && e.end.second<=last && eq(e.entity,a.entity));
    check(exact(w,"first last observations close credited targets") &&
      w.first===first && w.last===last && w.observations===passages.length &&
      w.close===(complete ? passages.some(near) : null) && w.credited===credited &&
      list(w.targets,t=>entity(t) && ids.delete(t.join("/"))) && !ids.size);
  }

  function hindsight(body,info,point,action) {
    const f=info.facts;
    check(exact(info,"schema case_id facts cues unknown") &&
      list(info.cues,k=>known(kinds,k)) && distinct(info.cues) &&
      Array.isArray(info.unknown) && exact(f,"case_id wave_contacts next_wave fountain_after_death other_area tower competition neutral_damage camp_entered attack_observed clear_confirmed return_after_clear exit_safe") &&
      f.case_id===point.case_id && f.exit_safe===null);
    const event = kind=>action.events.find(e=>e.kind===kind)?.end.second ?? null;
    check(f.camp_entered===event("enter_camp_area") && f.attack_observed===event("attack_neutral") &&
      f.clear_confirmed===(body.events.find(e=>e.kind==="camp_clear")?.known.second ?? null) &&
      f.return_after_clear===(body.episodes.find(e=>e.phase==="return_after_clear")?.known.second ?? null));
    waves(body,point,f);
    const home=point.actor.player.observer_team===2 ? [-6750,-6450] : [6750,6450];
    const respawn=body.samples.find(r=>r.position && eq(r.entity,point.actor.entity) &&
      distance(r.position,home)<=200 && body.events.some(e=>e.kind==="respawn_observed" && e.end.second===r.second));
    check(f.fountain_after_death===(respawn?.second ?? null));
    const records=body.attack_income?.records ?? [];
    const damage=records.filter(r=>r.kind==="damage" && eq(r.hero.entity,point.actor.entity))
      .reduce((sum,r)=>sum+r.amount,0);
    check(f.neutral_damage===(damage || null));
    const competition=new Set(records.filter(r=>["credit","damage"].includes(r.kind) &&
      !eq(r.hero.entity,point.actor.entity) && action.events.some(e=>e.kind==="attack_neutral" &&
       eq(e.target.entity,r.target.entity))).map(r=>r.target.entity.join("/")));
    check(list(f.competition,t=>entity(t) && competition.delete(t.join("/"))) && !competition.size);
    const tower=point.practice.situation.tower, path=[];
    for (const r of action.positions.slice(0,5)) {
      if (!tower || !r.position || !["initial","continuous"].includes(r.connection)) break;
      path.push(distance(r.position,tower));
    }
    check(path.length<=1 ? f.tower===null : exact(f.tower,"start closest end") &&
      [path[0],Math.min(...path),path.at(-1)].every((v,i)=>{
        const reported=f.tower[["start","closest","end"][i]];
        return count(reported) && Math.abs(v-reported)<=0.5;
      }));
    const missing=action.source_present ? [] : ["no_activity"];
    missing.push(...(body.source_present ? body.windows.at(-1).missing : ["no_outcome"]));
    if (f.camp_entered!==null && f.attack_observed===null) missing.push("unconfirmed_attack");
    if (f.attack_observed!==null && f.neutral_damage===null) missing.push("no_neutral_damage");
    if (body.attack_income?.targets.some(t=>t.credited_sequence===null && t.gold!==null)) missing.push("unlinked_shot");
    check(missing.length===info.unknown.length && missing.every((k,i)=>info.unknown[i]===k));
    // The server alone ranks clips. A single revealed exercise must carry
    // exactly the explanations warranted by its evidence, including cutoffs.
    const [short,eight,middle]=body.windows;
    const zero=(w,k)=>w.amounts[k].complete && w.amounts[k].value===0;
    const s=point.practice.situation, wave=f.next_wave;
    const focus=point.units.find(u=>recordsSame(u.target,point.focus));
    const observed=point.actor.second, hurt=short.amounts.damage_received.value;
    const edge=body.samples[short.span]?.tick;
    const forward=f.tower && f.tower.closest<=850 && f.tower.start-f.tower.closest>=150;
    const left=event("leave_wave_area");
    const clear=body.events.find(e=>e.kind==="camp_clear");
    const returned=body.episodes.find(e=>e.phase==="return_after_clear");
    const entered=action.events.find(e=>e.kind==="enter_camp_area");
    const warrants={
      survival:()=>body.windows.some(w=>w.death_evidence==="confirmed") || hurt>=300,
      costly_hit:()=>focus && hurt>=200 && body.events.some(e=>e.kind==="lane_gold" &&
        recordsSame(e.target,point.focus) && (e.known.second<short.end ||
        e.known.second===short.end && edge!=null && e.known.tick<=edge)),
      clear_and_catch:()=>wave?.close && wave.credited && entered && returned && clear &&
        returned.evidence[0]===clear.event_id && returned.known.second<=wave.first &&
        body.events.some(e=>e.kind==="neutral_gold" && eq(e.entity,point.actor.entity) &&
          entered.end.tick<=e.end.tick && e.end.tick<=clear.end.tick && e.known.tick<=returned.known.tick &&
          action.events.some(shot=>shot.kind==="attack_neutral" && eq(shot.entity,point.actor.entity) &&
            recordsSame(shot.target,e.target) && entered.end.tick<=shot.end.tick && shot.end.tick<=e.end.tick)),
      withdraw:()=>f.tower && f.tower.start<=850 && f.tower.end-f.tower.start>=500 && eight.continuous_positions &&
        eight.death_evidence==="none_recorded" && zero(eight,"damage_received"),
      contest:()=>f.competition.length,
      late_wave:()=>wave?.close===false && wave.observations>=2 && clear && clear.end.second>=wave.first &&
        f.clear_confirmed<=wave.last && wave.last<=middle.end && middle.continuous_positions &&
        clear.known.tick<=body.samples[wave.last-observed].tick && zero(middle,"lane_gold"),
      tower:()=>forward && point.last_seen.filter(u=>observed-u.second>=10).length>=2,
      support:()=>forward && s.support_departed!==null && observed-s.support_departed<=12 &&
        !point.units.some(u=>u.target.kind==="hero" && u.target.team===point.actor.player.observer_team),
      no_replacement:()=>left!==null && left<middle.end && middle.observation_complete &&
        !middle.missing.includes("entity_changed") && zero(middle,"lane_gold") && zero(middle,"neutral_gold"),
      low_creep:()=>focus?.health<=100 && eight.last_hit_delta===0 && zero(eight,"lane_gold"),
      changed:()=>point.wave.length && s.camp_seen===point.actor.second &&
        action.events.some(e=>e.kind==="enemy_visible" && e.end.second>point.actor.second),
      movement:()=>missing.includes("unconfirmed_attack") || f.other_area!==null || event("wave_moved_out")!==null
    };
    check(Object.keys(kinds).every(k=>info.cues.includes(k)===Boolean(point.actor.entity && warrants[k]())));
  }

  function layer(data,stage,item,point,action,guide) {
    if (stage==="action") {
      records.validate(data,stage,item,point);
    } else {
      const {practice,...core}=data;
      records.validate(core,stage,item,point,action);
      check(practice?.schema==="synthetic-review-center/1" && practice.case_id===core.case_id);
      if (stage==="observation") situation(core,practice,guide);
      else hindsight(core,practice,point,action);
    }
    return data;
  }

  function summaryFacts(clip) {
    const f=clip.figures, start=clip.second;
    const stamp=t=>t===null || count(t) && start<=t && t<900 && t<=start+30;
    const amount=(a,gold)=>exact(a,"value complete") && typeof a.complete==="boolean" &&
      (a.value===null ? !a.complete : (gold ? count(a.value) : Number.isFinite(a.value)) &&
        (a.complete ? a.value>=0 : a.value>0));
    check(exact(f,"start damage_6 lane_20 neutral_20 verified_20 death cleared wave") &&
      f.start===start && [f.death,f.cleared,f.wave].every(stamp) &&
      amount(f.damage_6,false) && amount(f.lane_20,true) && amount(f.neutral_20,true) &&
      (!f.damage_6.complete || start+6<900) &&
      (!(f.lane_20.complete || f.neutral_20.complete) || start+20<900) &&
      (f.verified_20===null || count(f.verified_20) && f.verified_20>0 && f.neutral_20.value===null));
    const signals=[clip.kind,...clip.also];
    if (signals.includes("survival")) check(f.death!==null || f.damage_6.value>=300);
    if (signals.includes("costly_hit")) check(f.damage_6.value>=200);
    if (signals.includes("no_replacement")) check(f.lane_20.value===0 && f.neutral_20.value===0);
    if (signals.includes("clear_and_catch")) check(f.cleared!==null && f.wave!==null && f.cleared<=f.wave);
    if (signals.includes("late_wave")) check(f.wave!==null && f.cleared!==null &&
      f.wave<=f.cleared && f.cleared<=start+20 && f.lane_20.value===0);
    return true;
  }
  function highlights(data,items,item,summary) {
    const group=items.filter(x=>x.match_id===item.match_id && x.player_slot===item.player_slot);
    check(exact(data,"schema purpose selection_id match_id scheduled eligible merged clips") &&
      data.schema==="synthetic-highlights/1" && data.selection_id===item.selection_id &&
      data.purpose===(summary ? "post_game_summary" : "post_game_highlights") &&
      data.match_id===item.match_id && data.scheduled===group.length && count(data.merged) &&
      count(data.eligible) && data.eligible<=group.length && list(data.clips,c=>
        exact(c,summary ? "selection_id second kind category also figures" : "selection_id second") &&
        group.some(x=>x.selection_id===c.selection_id && x.second===c.second) &&
        (!summary || known(kinds,c.kind) && c.category===kinds[c.kind] &&
          list(c.also,k=>known(kinds,k) && k!==c.kind) && distinct(c.also) && summaryFacts(c))) &&
      data.clips.length===Math.min(5,data.eligible) && distinct(data.clips.map(c=>c.selection_id)));
    return data;
  }
  return {layer,library,highlights,kinds,names,gear};
})();
if (typeof module!=="undefined") module.exports=CenterRecords;
