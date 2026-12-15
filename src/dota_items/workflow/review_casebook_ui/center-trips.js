"use strict";

// Replay the excursion boundaries over witnesses from the two revealed layers.
// Do not trust the order in which a delayed receipt was appended.
const CenterTrips=(()=>{
  const records=typeof module!=="undefined" ? require("./decision-schema.js") : DecisionRecords;
  const {check,eq,same}=records;
  const {breaks,byTime,replay}=typeof module!=="undefined" ? require("./decision-trips.js") : DecisionTrips;
  const equal=(a,b)=>a===b || !!a && !!b && typeof a==="object" && typeof b==="object" &&
    Array.isArray(a)===Array.isArray(b) && Object.keys(a).length===Object.keys(b).length &&
    Object.entries(a).every(([key,v])=>Object.hasOwn(b,key) && equal(v,b[key]));

  const withinAction=(at,last)=>at.second<last.second || (at.second===last.second &&
    at.tick!=null && last.tick!=null && at.tick<=last.tick);
  function visitEvents(action,body) {
    const last=action.positions.at(-1);
    return [...action.events,...(body?.events??[]).filter(e=>
      e.site==null || withinAction(e.end,last))].sort(byTime);
  }

  // Choose the first comparable visit from the observation, never from the outcome.
  function targetVisit(point,action,body=null) {
    const all=visitEvents(action,body);
    const events=new Map(all.map(e=>[e.event_id,e]));
    const site=point.camp?.site??null;
    const result={site,status:"unobserved",trip:null,visit:null,entry:null,clear:null,back:null};
    if (site===null || !action.source_present) return result;
    const broken=all.filter(e=>breaks.includes(e.kind));
    if (broken.length || !point.actor.position) result.status="interrupted";
    for (const [i,trip] of replay(all).entries()) {
      const j=trip.visits.findIndex(v=>v.site===site);
      if (j<0) continue;
      const visit=trip.visits[j],entry=events.get(visit.enter);
      if (!point.actor.position || !eq(entry.entity,point.actor.entity) ||
        broken.some(b=>b.end.second<=entry.end.second &&
          (b.end.tick===null || b.end.tick<=entry.end.tick))) return result;
      Object.assign(result,{status:entry.kind==="camp_at_start"?"inside":"entered",
        trip:i+1,visit:j+1,entry:visit.enter});
      const clear=visit.events.map(k=>events.get(k)).find(e=>e.kind==="camp_clear" &&
        eq(e.entity,point.actor.entity) && withinAction(e.end,action.positions.at(-1)));
      if (clear) {
        result.clear=clear.event_id;
        if (body.episodes.some(p=>p.phase==="return_after_clear" &&
          equal(p.evidence,[result.clear,trip.stop]))) result.back=trip.stop;
      }
      return result;
    }
    return result;
  }

  // A retrospective cue may be about a later visit than the player's estimate.
  function cueClear(trips,kind) {
    if (kind==="clear_and_catch") return trips.find(t=>t.catch.length)?.catch[4];
    if (kind==="late_wave") return trips.find(t=>t.overlap.length)?.overlap[2];
  }

  function unconfirmedVisits(trips,activity) {
    const entries=new Set(activity.filter(e=>e.kind==="enter_camp_area").map(e=>e.event_id));
    const shots=new Set(activity.filter(e=>e.kind==="attack_neutral").map(e=>e.event_id));
    return trips.flatMap((trip,i)=>trip.visits.flatMap((v,j)=>
      entries.has(v.enter) && !v.approach.length && !v.events.some(id=>shots.has(id))
        ? [{site:v.site,trip:i+1,visit:j+1}] : []));
  }

  // An old generation may return to sight, but cannot return after another
  // generation was positively observed on the same index. End at occurrence.
  function replacement(frames,target,first,last) {
    const initial=frames.find(r=>r.units.some(u=>same(u.target,target)));
    const begin=Math.min(first,initial?.second??first);
    return frames.find(r=>r.second>=begin && r.second<=last && r.units.some(u=>
      u.target.entity[0]===target.entity[0] && u.target.entity[1]!==target.entity[1]));
  }
  function changedUnit(action,target,frame) {
    return frame && action.events.find(e=>e.kind==="neutral_observed" &&
      e.end.second===frame.second && e.target.entity[0]===target.entity[0]);
  }
  function paymentIssue(e,body,f) {
    const rows=body.events.filter(r=>r.kind.endsWith("_gold") && eq(r.target.entity,e.target.entity));
    const frame=replacement(f.observations,e.target,e.end.second,e.end.second);
    return rows.length!==1 || frame ? {rows,frame} : null;
  }

  function validate(f,point,action,body) {
    const all=visitEvents(action,body);
    const events=new Map(all.map(e=>[e.event_id,e]));
    const w=f.next_wave,actor=point.actor,mid=body.windows[2],trips=replay(all);
    const sample=t=>body.samples[t-actor.second];
    // Result samples can outlast the action log. A second departure still
    // breaks the link even when no action event can describe it.
    const lane=point.practice.timeline?.lane ?? actor.position;
    const camps=[point.camp,...(point.practice.timeline?.camps ?? [])].filter(Boolean);
    const credits=body.events.filter(e=>e.kind==="lane_gold" && !paymentIssue(e,body,f))
      .sort((a,b)=>a.end.tick-b.end.tick || a.ordinal-b.ordinal);
    function originalWave(second) {
      if (point.practice.timeline?.lane || !point.wave.length) return null;
      const units=f.observations[second-actor.second].units.filter(u=>point.wave.some(t=>same(t,u.target)));
      if (units.length!==point.wave.length) return null;
      return [0,1].map(i=>units.reduce((n,u)=>n+u.position[i],0)/units.length);
    }
    const interrupted=(back,at)=>body.samples.slice(1,at-actor.second+1).some(s=>{
      if (s.connection!=="continuous") return true;
      if (s.second<back) return false;
      if (!eq(s.entity,actor.entity) || !s.position || !lane) return true;
      const distance=xy=>Math.hypot(s.position[0]-xy[0],s.position[1]-xy[1]);
      if (distance(lane)>500 || camps.some(c=>distance(c.center)<=c.radius)) return true;
      if (s.second===back) return false;
      const a=originalWave(s.second-1),b=originalWave(s.second),prior=sample(s.second-1).position;
      return a && b && Math.hypot(prior[0]-a[0],prior[1]-a[1])<=500 && distance(a)>500 && distance(b)>500;
    });
    for (const trip of trips) {
      if (!w || !trip.depart || !eq(events.get(trip.depart).entity,actor.entity)) continue;
      const back=events.get(trip.stop);
      const credit=back?.kind==="return_to_wave" && back.end.second<=w.first && w.credited &&
        credits.find(e=>{
          const t=e.end.second;
          if (!eq(e.entity,actor.entity) || t<w.first || t>w.last ||
            interrupted(back.end.second,t) ||
            f.wave_contacts.filter(r=>r.second>=w.first && r.second<=t && r.units.some(u=>
              Math.hypot(u.position[0]-lane[0],u.position[1]-lane[1])<=500)).length!==t-w.first+1 ||
            !w.targets.some(target=>eq(target,e.target.entity))) return false;
          if (all.some(a=>[...breaks,"leave_wave_area","enter_camp_area"].includes(a.kind) &&
            back.end.tick<=a.end.tick && a.end.tick<=e.end.tick)) return false;
          const pos=sample(t).position;
          return f.wave_contacts.some(c=>c.second===t && c.units.some(u=>same(u.target,e.target) &&
            Math.hypot(pos[0]-u.position[0],pos[1]-u.position[1])<=500));
        });
      for (const v of trip.visits) {
        const rows=v.events.map(id=>events.get(id));
        for (const c of rows.filter(r=>r.kind==="camp_clear")) {
          if (w.close===false && !all.some(r=>breaks.includes(r.kind) &&
            events.get(trip.depart).end.second<=r.end.second && r.end.second<=w.last) &&
            (!back || c.known.tick<back.end.tick) && w.observations>=2 && w.first<=c.end.second &&
            c.known.second<=w.last && w.last<=mid.end && mid.continuous_positions &&
            c.known.tick<=sample(w.last).tick && mid.amounts.lane_gold.complete && mid.amounts.lane_gold.value===0)
            trip.overlap=[trip.depart,v.enter,c.event_id];
          if (!credit || v!==trip.visits.at(-1) || trip.catch.length || c.known.tick>=back.end.tick) continue;
          for (const p of rows) {
            if (p.kind!=="neutral_gold" || p.end.tick>c.end.tick || p.known.tick>back.end.tick) continue;
            if (paymentIssue(p,body,f)) continue;
            const hit=rows.find(e=>e.kind==="attack_neutral" && same(e.target,p.target) &&
              e.end.tick<p.end.tick && e.known.tick<=back.end.tick);
            if (hit) {
              trip.catch=[trip.depart,v.enter,hit.event_id,p.event_id,c.event_id,back.event_id,credit.event_id];
              break;
            }
          }
        }
      }
    }
    check(equal(trips,f.trips) && equal(targetVisit(point,action,body),f.camp_timing));
  }
  function competition(records,point,action,body,f) {
    const rivals=records.filter(r=>(r.kind==="damage" || body.attack_income.targets.some(t=>t.credit_id===r.id)) &&
      !eq(r.hero.entity,point.actor.entity)).concat(body.events.filter(e=>e.kind==="competing_damage"));
    const boundaries=[...action.events,...body.events].filter(e=>
      [...breaks,"leave_camp_area","return_to_wave","enter_wave_area"].includes(e.kind)).sort(byTime);
    const pairs=[];
    for (const shot of action.events.filter(e=>e.kind==="attack_neutral")) {
      for (const r of rivals) {
        const at=r.at??r.end;
        if (!same(shot.target,r.target) || Math.abs(at.second-shot.end.second)>6 ||
          !withinAction(at,action.positions.at(-1))) continue;
        const [a,b]=[at,shot.end].sort((x,y)=>x.tick-y.tick);
        const changed=replacement(f.observations,shot.target,a.second,b.second);
        const boundary=boundaries.find(({end:t})=>t.tick===null ? a.second<=t.second && t.second<=b.second :
          a.tick<=t.tick && t.tick<=b.tick)?.event_id??changedUnit(action,shot.target,changed)?.event_id??null;
        const joined=!changed && boundary===null && b.second<=f.observations.at(-1).second &&
          action.positions.slice(a.second-point.actor.second,b.second-point.actor.second+1)
          .every((s,i)=>s.position && eq(s.entity,shot.entity) && (!i || s.connection==="continuous"));
        pairs.push({shot:shot.event_id,rival:r.event_id??r.id,boundary,joined});
      }
    }
    check(equal(f.contest_pairs,pairs));
    return action.events.filter(e=>pairs.some(p=>p.joined && p.shot===e.event_id));
  }
  function observations(f,p,a,o) {
    const {list,exact,target,pair}=records;
    const frames=f.observations, team=p.actor.player.observer_team;
    const locations=[p.camp,...(p.practice.timeline?.camps??[])].filter(Boolean);
    const inside=(u,c)=>u.target.kind==="neutral" &&
      Math.hypot(u.position[0]-c.center[0],u.position[1]-c.center[1])<=c.radius;
    const identities=new Map(),contacts=[];
    check(list(frames,(r,i)=>{
      const sample=o.samples[i];
      check(sample && exact(r,"second units wave unit_feed") && r.second===sample.second &&
        typeof r.unit_feed==="boolean" && list(r.units,(u,j)=>{
          check(exact(u,"target position health") && pair(u.position) && target(u.target) &&
            Number.isFinite(u.health) && u.health>0 && (r.unit_feed || u.target.kind==="hero") &&
            u.target.entity[0]!==sample.entity?.[0] &&
            (!j || u.target.entity[0]>r.units[j-1].target.entity[0]));
          const id=u.target.entity.join("/");
          check(!identities.has(id) || same(identities.get(id),u.target));
          identities.set(id,u.target);
          return true;
        }) && list(r.wave,(t,j)=>target(t) && ["lane","siege"].includes(t.kind) && t.team!==team &&
          r.units.some(u=>same(u.target,t)) && (!j || r.wave[j-1].entity[0]<t.entity[0])));
      if (!i) check(equal(r.units,p.units) && equal(r.wave,p.wave) && r.unit_feed===p.unit_feed);
      if (a.source_present && i<a.positions.length) {
        for (const u of r.units.filter(u=>u.target.kind==="neutral")) {
          const observed=a.events.some(e=>e.kind==="neutral_observed" && e.end.second===r.second &&
            same(e.target,u.target));
          check(observed===!frames[i-1]?.units.some(v=>same(v.target,u.target)));
        }
      }
      if (i && p.wave.length && p.actor.position && r.wave.length &&
          r.wave.every(t=>p.wave.every(y=>!same(y,t))))
        contacts.push({second:r.second,units:r.units.filter(u=>r.wave.some(t=>same(u.target,t)))});
      return true;
    }) && frames.length===o.samples.length && equal(contacts,f.wave_contacts));
    for (const r of o.attack_income?.records??[]) {
      if (!r.target) continue;
      const last=frames.findLast(row=>row.units.some(u=>same(u.target,r.target)));
      if (!last) continue;
      check(!replacement(frames,r.target,last.second,last.second));
      if (r.kind==="death") check(o.samples[last.second-p.actor.second].tick<=r.at.tick);
    }
    for (const e of [...a.events,...o.events]) {
      const frame=frames[e.end.second-p.actor.second];
      if (!frame && e.end.second>o.samples.at(-1).second) continue;
      if (e.kind==="camp_empty") check(frame.unit_feed &&
        !frame.units.some(u=>inside(u,locations.find(c=>c.site===e.site))));
      if (!e.target) continue;
      const current=frame.units.find(u=>same(u.target,e.target));
      if (e.kind==="enemy_visibility_lost") {
        check(!current && frames[e.start.second-p.actor.second].units.some(u=>same(u.target,e.target)));
        continue;
      }
      check(current);
      if (e.source==="event_log" && e.target.kind==="neutral")
        check(e.site===locations.find(c=>inside(current,c))?.site);
      if (e.contributor) check(frame.units.some(u=>same(u.target,e.contributor)));
    }
  }
  return {validate,equal,competition,observations,targetVisit,cueClear,unconfirmedVisits,
    paymentIssue,changedUnit,replacement};
})();
if (typeof module!=="undefined") module.exports=CenterTrips;
