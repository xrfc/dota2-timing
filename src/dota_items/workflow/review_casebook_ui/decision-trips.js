"use strict";

// Both the original sequence view and the practice cards need the same visit boundaries.
const DecisionTrips=(()=>{
  const breaks=["death","dead_observed","dying_observed","respawn_observed","entity_changed",
    "position_lost","displacement_jump"];
  const resets=[...breaks,"wave_no_longer_observable","wave_moved_in","enter_wave_area"];
  const priority=k=>resets.includes(k) ? -1 : ({
    leave_wave_area:0, leave_camp_area:1, enter_camp_area:2, return_to_wave:3
  }[k]??4);
  const byTime=(a,b)=>a.end.second-b.end.second || (a.end.tick??0)-(b.end.tick??0) ||
    priority(a.kind)-priority(b.kind) || (a.event_id<b.event_id ? -1 : 1);
  function replay(all) {
    const trips=[],broken=new Set(all.filter(e=>breaks.includes(e.kind)).map(e=>e.end.tick));
    let active=null,visit=null,approaching=[];
    function open(depart) {
      active={depart,visits:[],contact:[],stop:null,catch:[],overlap:[]};
      trips.push(active);
    }
    for (const e of all) {
      const k=e.kind,ref=e.event_id;
      if (broken.has(e.end.tick) && !breaks.includes(k)) continue;
      if (resets.includes(k) || ["leave_wave_area","return_to_wave"].includes(k)) {
        if (active) active.stop=ref;
        active=visit=null;
        approaching=[];
        if (k==="leave_wave_area") open(ref);
      } else if (k==="enter_camp_area" || k==="camp_at_start") {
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

  function confirmedReturns(events,eq) {
    const returns=new Map();
    for (const trip of replay([...events.values()].sort(byTime))) {
      const left=events.get(trip.depart),back=events.get(trip.stop);
      if (!left || back?.kind!=="return_to_wave" || !trip.visits.length) continue;
      for (const ref of trip.visits.at(-1).events) {
        const e=events.get(ref);
        if (e.kind==="camp_clear" && eq(left.entity,e.entity) && eq(e.entity,back.entity) &&
            left.end.tick<e.end.tick && e.known.tick<back.end.tick) returns.set(back,ref);
      }
    }
    return returns;
  }
  return {byTime,breaks,replay,confirmedReturns};
})();
if (typeof module!=="undefined") module.exports=DecisionTrips;
