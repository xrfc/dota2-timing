"use strict";

// Replay the excursion boundaries over witnesses from the two revealed layers.
// Do not trust the order in which a delayed receipt was appended.
const CenterTrips=(()=>{
  const records=typeof module!=="undefined" ? require("./decision-schema.js") : DecisionRecords;
  const {check,eq,same}=records;
  const breaks=["death","dead_observed","dying_observed","respawn_observed","entity_changed",
    "position_lost","displacement_jump"];
  const resets=[...breaks,"wave_no_longer_observable","wave_moved_in","enter_wave_area"];
  const priority=k=>resets.includes(k) ? -1 : ({
    leave_wave_area:0, enter_camp_area:1, leave_camp_area:2, return_to_wave:3
  }[k]??4);
  const byTime=(a,b)=>a.end.second-b.end.second || (a.end.tick??0)-(b.end.tick??0) ||
    priority(a.kind)-priority(b.kind) || (a.event_id<b.event_id ? -1 : 1);
  const equal=(a,b)=>a===b || !!a && !!b && typeof a==="object" && typeof b==="object" &&
    Array.isArray(a)===Array.isArray(b) && Object.keys(a).length===Object.keys(b).length &&
    Object.entries(a).every(([key,v])=>Object.hasOwn(b,key) && equal(v,b[key]));

  function replay(all) {
    const trips=[];
    let active=null,visit=null,approaching=[];
    function open(depart) {
      active={depart,visits:[],contact:[],stop:null,catch:[],overlap:[]};
      trips.push(active);
    }
    for (const e of all) {
      const k=e.kind,ref=e.event_id;
      if (resets.includes(k) || ["leave_wave_area","return_to_wave"].includes(k)) {
        if (active) active.stop=ref;
        active=visit=null;
        approaching=[];
        if (k==="leave_wave_area" && !all.some(r=>breaks.includes(r.kind) && r.end.tick===e.end.tick)) open(ref);
      } else if (k==="enter_camp_area") {
        if (!active) open(null);
        const approach=approaching.filter(r=>r.site===e.site).map(r=>r.event_id);
        visit={site:e.site,enter:ref,exit:null,approach,events:[]};
        approaching=[];
        active.visits.push(visit);
      } else if (active && !visit && k==="attack_neutral") {
        approaching.push(e);
      } else if (active && ["enemy_visible","enemy_visibility_lost","damage_received","attack_hero"].includes(k)) {
        active.contact.push(ref);
      } else if (visit && e.site===visit.site) {
        if (k==="leave_camp_area") {
          visit.exit=ref;
          visit=null;
        } else if (["attack_neutral","attack_cancelled","neutral_gold","neutral_damage",
          "competing_damage","camp_clear","camp_empty"].includes(k)) visit.events.push(ref);
      }
    }
    return trips;
  }

  function validate(f,point,action,body) {
    const all=[...action.events,...body.events].sort(byTime);
    const events=new Map(all.map(e=>[e.event_id,e]));
    const w=f.next_wave,actor=point.actor,mid=body.windows[2],trips=replay(all);
    const sample=t=>body.samples[t-actor.second];
    for (const trip of trips) {
      if (!w || !trip.depart || !eq(events.get(trip.depart).entity,actor.entity)) continue;
      const back=events.get(trip.stop);
      const credit=back?.kind==="return_to_wave" && back.end.second<=w.first && w.close && w.credited &&
        body.events.find(e=>{
          const t=e.end.second;
          if (e.kind!=="lane_gold" || !eq(e.entity,actor.entity) || t<w.first || t>w.last ||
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
    check(equal(trips,f.trips));
  }
  function competition(records,point,action,body) {
    const rivals=records.filter(r=>(r.kind==="damage" || body.attack_income.targets.some(t=>t.credit_id===r.id)) &&
      !eq(r.hero.entity,point.actor.entity)).concat(body.events.filter(e=>e.kind==="competing_damage"));
    const boundaries=[...action.events,...body.events].filter(e=>
      [...breaks,"leave_camp_area","return_to_wave","enter_wave_area"].includes(e.kind));
    return action.events.filter(e=>e.kind==="attack_neutral" && rivals.some(r=>{
      const at=r.at??r.end;
      return same(e.target,r.target) && Math.abs(at.second-e.end.second)<=6 &&
        at.second<=action.positions.at(-1).second && !boundaries.some(b=>b.end.tick!==null &&
          Math.min(at.tick,e.end.tick)<=b.end.tick && b.end.tick<=Math.max(at.tick,e.end.tick));
    }));
  }
  function observations(f,p,a,o) {
    const {list,exact,target,pair}=records;
    const frames=f.observations, team=p.actor.player.observer_team;
    const locations=[p.camp,...p.practice.timeline.camps];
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
      if (i && p.wave.length && p.actor.position && r.wave.length &&
          r.wave.every(t=>p.wave.every(y=>!same(y,t))))
        contacts.push({second:r.second,units:r.units.filter(u=>r.wave.some(t=>same(u.target,t)))});
      return true;
    }) && frames.length===o.samples.length && equal(contacts,f.wave_contacts));
    for (const e of [...a.events,...o.events]) {
      const frame=frames[e.end.second-p.actor.second];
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
  return {validate,equal,competition,observations};
})();
if (typeof module!=="undefined") module.exports=CenterTrips;
