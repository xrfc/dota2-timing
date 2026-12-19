// After reveal, derive only from this ticket's original, checked events.
// Keep a browser implementation independent of the Python witness builder.
"use strict";
const MatchWave=(()=>{
  const at=e=>e.occurred[1], key=v=>v.join("/");
  const squared=(a,b)=>(a.xy[0]-b.xy[0])**2+(a.xy[1]-b.xy[1])**2;
  const order=(a,b)=>at(a)-at(b)||(a.id===b.id?0:a.id<b.id?-1:1);
  const targetOrder=(a,b)=>a.target[0]-b.target[0]||a.target[1]-b.target[1];
  const ids=events=>[...new Set(events.map(e=>e.id))];

  function checkTargets(rows,state,enemies,paid) {
    const places=new Map(), roles=new Map(), slots=new Map(), first=new Map();
    for (const u of state.units) {
      if (u.kind!=="lane" && u.kind!=="neutral") continue;
      first.set(key(u.entity),state.clock[1]);
      roles.set(key(u.entity),u.kind==="neutral");
    }
    for (const r of rows) {
      if (!["pulling","engaged","neutral","join","opposing","damage","taken","payment"].includes(r.kind)) continue;
      const slot=r.target[0];
      if (!slots.has(slot)) slots.set(slot,[]);
      slots.get(slot).push(r);
    }
    const replaced=(r,start)=>slots.get(r.target[0]).some(e=>
      e.target[1]!==r.target[1] && start<=at(e) && at(e)<=at(r));
    for (const slot of slots.values()) {
      for (const r of slot) {
        if (["damage","taken","payment"].includes(r.kind)) continue;
        const k=key(r.target), neutral=r.kind==="neutral";
        if (roles.has(k) && roles.get(k)!==neutral) throw Error("Conflicting unit roles");
        roles.set(k,neutral);
        const id=k+"@"+at(r), place=r.site+"/"+key(r.xy);
        if (places.has(id) && places.get(id)!==place) throw Error("Conflicting unit locations");
        places.set(id,place);
        if (neutral && k==="411/"+state.batch && !first.has(k)) first.set(k,at(r));
        if (first.has(k) && replaced(r,first.get(k))) throw Error("A replaced pull target returned");
      }
    }
    for (const r of paid) {
      if (replaced(r,at(enemies.get(key(r.target))))) throw Error("A replaced crossing target returned for payment");
    }
  }

  function passage(rows,own,batch,barriers,absent) {
    const tracks=rows.filter(e=>e.kind==="pulling" && e.batch===batch && ["lane","camp"].includes(e.site));
    const lanes=new Map(), entries=new Map();
    for (const e of tracks) {
      const k=key(e.target);
      if (!own.has(k)) continue;
      if (e.site==="lane") lanes.set(k,e);
      if (e.site!=="camp" || !lanes.has(k) || entries.has(k)) continue;
      const a=lanes.get(k);
      if (at(a)<at(e) && !barriers.some(r=>at(a)<=at(r) && at(r)<=at(e))) entries.set(k,[a,e]);
    }
    const contacts=rows.filter(e=>["neutral","engaged"].includes(e.kind) && e.site==="camp" && e.batch===batch);
    const fights=[];
    for (const r of contacts) {
      if (r.kind!=="engaged" || !r.value) continue;
      const camp=entries.get(key(r.target))?.[1];
      if (!camp || at(camp)>at(r)) continue;
      const n=contacts.find(e=>e.kind==="neutral" && key(e.target)==="411/"+batch && at(e)===at(r));
      if (n) fights.push([n,r]);
    }
    const pull={refs:ids(tracks),routes:[...entries.values()].map(ids),
      status:entries.size>=2?"yes":tracks.length?"unknown":absent};
    const fight={refs:ids(contacts),pairs:fights.map(ids),
      status:fights.length?"yes":contacts.length?"unknown":absent};
    return {pull,fight,entries,fights};
  }

  function crossing(rows,batch,absent) {
    const signals=rows.filter(r=>r.kind==="join" || r.kind==="opposing");
    const lane=signals.filter(r=>r.site==="lane" && r.batch===batch);
    let first=null, status=absent;
    const pairs=[];
    for (const a of lane) {
      if (a.kind!=="join" || (first!==null && at(a)>first)) continue;
      for (const b of lane) {
        if (b.kind!=="opposing" || at(a)!==at(b) || key(a.target)===key(b.target) || squared(a,b)>250**2) continue;
        first=at(a);
        pairs.push([a,b]);
      }
    }
    if (pairs.length) {
      pairs.sort(([a,b],[c,d])=>targetOrder(a,c)||targetOrder(b,d));
      const members=new Map(pairs.flat().map(e=>e.target));
      const changed=lane.some(e=>members.has(e.target[0]) && members.get(e.target[0])!==e.target[1]);
      const mixed=signals.some(e=>e.site==="lane" && at(e)===first && e.batch!==batch);
      status=changed?"conflict":mixed?"unknown":"yes";
      if (status!=="yes") pairs.length=0;
    }
    return {pairs,crossing:{status,refs:ids(signals),pairs:pairs.map(ids)}};
  }

  function position(rows,enemies,batch,status) {
    const samples=rows.filter(r=>r.kind==="position");
    const first=enemies.values().next().value;
    const here=first && samples.find(r=>r.site==="lane" && r.batch===batch && at(r)===at(first));
    const gaps={};
    if (here) {
      for (const r of enemies.values()) gaps[r.id]=squared(here,r);
      status=Object.values(gaps).some(d=>d<=500**2)?"yes":"no";
    } else if (first) status="unknown";
    return {status,refs:ids(samples),here:here?.id??null,squared:gaps};
  }

  function receipts(rows,enemies,batch,status,absent) {
    const list=rows.filter(r=>r.kind==="payment"), counts=new Map();
    for (const r of list) counts.set(key(r.target),(counts.get(key(r.target))||0)+1);
    const paid=[], disputed=[], reasons={};
    for (const r of list) {
      const k=key(r.target), enemy=enemies.get(k);
      if (counts.get(k)>1) {
        reasons[r.id]="duplicate";
        if (enemy) disputed.push(r);
      } else if (r.site!=="lane") reasons[r.id]="site";
      else if (r.batch!==batch) reasons[r.id]="batch";
      else if (!enemies.size) reasons[r.id]="unbound";
      else if (!enemy) {
        const reused=[...enemies.values()].some(e=>e.target[0]===r.target[0]);
        reasons[r.id]=reused?"generation":"target";
      } else if (at(r)<at(enemy)) reasons[r.id]="early";
      else {
        reasons[r.id]="matched";
        paid.push(r);
      }
    }
    if (enemies.size) status=paid.length?"yes":disputed.length?"conflict":absent;
    const total=(items,zero)=>items.length||zero?items.reduce((s,e)=>s+e.value,0):null;
    const credit={status,reasons,amount:total(paid,status==="no"),raw:total(list,absent==="no")};
    return {paid,disputed,credit};
  }

  function link(report,entries,fights,pairs,paid,disputed,barriers,alive) {
    const stop=(stage,reason,status="unknown")=>({stage,reason,status,refs:[],paid:[],amount:null});
    if (!alive) return stop("start","start");
    for (const k of ["pull","fight","crossing"]) {
      if (report[k].status!=="yes") return stop(k,k,report[k].status);
    }
    const when=at(pairs[0][0]);
    const routes=[...entries.values()].filter(([,camp])=>at(camp)<when);
    const fight=fights.find(([n])=>at(n)<when);
    if (routes.length<2 || !fight) return stop("crossing","order");
    for (const k of ["position","credit"]) {
      if (report[k].status!=="yes") return stop(k,k,report[k].status);
    }
    const near=new Set(pairs.filter(([,b])=>report.position.squared[b.id]<=500**2).map(([,b])=>key(b.target)));
    const close=e=>near.has(key(e.target)), nearby=paid.filter(close);
    if (!nearby.length) return disputed.some(close)?stop("credit","duplicate","conflict"):
      stop("credit","other_enemy",report.seal?"no":"unknown");
    const later=nearby.filter(r=>at(r)>when);
    if (!later.length) return stop("credit","simultaneous");
    const final=later.filter(p=>!barriers.some(r=>at(r)<=at(p)));
    if (!final.length) return stop("credit","interrupted");
    const main=key(fight[1].target), other=routes.find(([r])=>key(r.target)!==main);
    const relevant=pairs.filter(([,b])=>final.some(r=>key(b.target)===key(r.target)));
    const refs=ids([...entries.get(main),...other,...fight,...relevant.flat()]);
    refs.push(report.position.here,...ids(final));
    return {stage:"credit",reason:"linked",status:"yes",refs,paid:ids(final),
      amount:final.reduce((n,e)=>n+e.value,0)};
  }

  function analyze({item,state,events},step) {
    if (item.topic!=="wave" || !Number.isInteger(step) || step<0 || step>900) throw Error("Invalid wave cutoff");
    const end=state.clock[1]+step, alive=state.status==="alive" && state.batch!==null;
    const known=events.filter(r=>r.index===item.index && r.known[1]<=end).sort(order);
    const rows=alive?known.filter(r=>r.life===state.life && key(r.actor)===key(state.actor)):[];
    const barriers=known.filter(r=>["gap","death","spawn"].includes(r.kind) &&
      (r.life===state.life || r.kind==="spawn" && r.life===state.life+1));
    const seal=rows.find(r=>r.kind==="close" && at(r)===end)?.id??null;
    const absent=seal?"no":"unknown", next=alive?state.batch+1:null;
    const own=new Set(state.units.filter(u=>u.kind==="lane" && u.team===item.team &&
      u.batch===state.batch).map(u=>key(u.entity)));
    const start=passage(rows,own,state.batch,barriers,absent);
    const c=crossing(rows,next,absent);
    const enemies=new Map(c.pairs.map(([,r])=>[key(r.target),r]));
    const reach=position(rows,enemies,next,c.crossing.status);
    const cash=receipts(rows,enemies,next,c.crossing.status,absent);
    checkTargets(rows,state,enemies,cash.paid);
    const report={step,seal,barriers:ids(barriers),commands:ids(rows.filter(r=>["hold","withdraw","move"].includes(r.kind))),
      pull:start.pull,fight:start.fight,crossing:c.crossing,position:reach,credit:cash.credit};
    report.chain=link(report,start.entries,start.fights,c.pairs,cash.paid,cash.disputed,barriers,alive);
    return report;
  }
  return {analyze};
})();
if(typeof module!=="undefined")module.exports=MatchWave;
