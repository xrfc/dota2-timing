// Rebuild the four independent result sheets from revealed observations.
// Event times are ordered by occurrence within each confirmed prefix. The
// packet delay and the synthetic pause never extend a decision horizon.
"use strict";
const MatchOutcomes=(()=>{
  const contract=typeof module!=="undefined"?require("./match-contract-v1.json"):MatchContract;
  const {primary,goals:questions,spans,clock:{rate},unknown}=contract;
  const same=(u,v)=>u && v && u[0]===v[0] && u[1]===v[1];
  const at=e=>e.occurred[1];
  const near=(a,b,r)=>a && b && (a[0]-b[0])**2+(a[1]-b[1])**2<=r*r;
  const order=(a,b)=>at(a)-at(b) || (a.id<b.id?-1:1);
  const targetOrder=(a,b)=>a.target[0]-b.target[0] || a.target[1]-b.target[1];
  const proof=(status,...refs)=>({
    status, refs:[...new Set(refs.flat().filter(Boolean).map(e=>e.id))]
  });
  const yes=(...refs)=>proof("yes",...refs);
  const unsure=(...refs)=>proof("unknown",...refs);
  const conflict=(...refs)=>proof("conflict",...refs);
  const test=(v,...refs)=>proof(v?"yes":"no",...refs);

  function frame(item,state,rows,end) {
    const types=new Map();
    for (const e of rows) {
      if (!types.has(e.kind)) types.set(e.kind,[]);
      types.get(e.kind).push(e);
    }
    const all=(kind,predicate)=>predicate?(types.get(kind)||[]).filter(predicate):types.get(kind)||[];
    const first=(kind,predicate)=>all(kind,predicate)[0];
    const gap=first("gap"), seal=first("close",e=>at(e)===end), death=first("death");
    const complete=Boolean(seal && !gap);
    const absent=(...refs)=>complete?proof("no",...refs,seal):unsure(...refs,gap);
    const observed=e=>e?yes(e):absent();
    const alive=death?proof("no",death):complete?yes(seal):unsure(gap);
    const breaks=rows.filter(e=>["gap","death","spawn"].includes(e.kind)).map(at);
    const linked=(a,b)=>!breaks.some(t=>at(a)<=t && t<=at(b));
    return {item,state,end,rows,all,first,gap,death,complete,absent,observed,alive,linked};
  }

  // A formation is identified before evaluating where the observer stood.
  // Mixing cohorts obscures the meeting. Reuse of a slot with two different
  // generations is an identity conflict even without a second nearby pair.
  function meeting(f,batch,position) {
    const group=e=>e.batch===batch && e.site==="lane";
    const allies=f.all("join",group), enemies=f.all("opposing",group);
    const pairs=[];
    for (const ally of allies) {
      if (pairs.length && at(ally)!==at(pairs[0][0])) break;
      for (const enemy of enemies) {
        if (at(ally)===at(enemy) && !same(ally.target,enemy.target) && near(ally.xy,enemy.xy,250))
          pairs.push([ally,enemy]);
      }
    }
    if (!pairs.length) return {verdict:f.absent(allies,enemies)};
    // Source ordinals only identify records. They cannot choose a winner
    // between two eligible enemies at the first crossing.
    pairs.sort((a,b)=>targetOrder(a[0],b[0]) || targetOrder(a[1],b[1]));
    const members=pairs.flat(), time=at(members[0]);
    const registered=new Map(members.map(e=>e.target));
    if ([...allies,...enemies].some(e=>registered.has(e.target[0]) &&
      registered.get(e.target[0])!==e.target[1])) return {verdict:conflict(allies,enemies)};
    const mixed=f.rows.filter(e=>["join","opposing"].includes(e.kind) && e.site==="lane" &&
      at(e)===time && e.batch!==batch);
    if (mixed.length) return {verdict:unsure(members,mixed)};
    const here=f.first(position,e=>group(e) && at(e)===time);
    const touched=pairs.find(([,enemy])=>near(here?.xy,enemy.xy,500));
    const reach=touched?yes(touched,here):here?.xy?proof("no",members,here):unsure(members);
    return {verdict:yes(members),reach,pairs};
  }

  function opening(f) {
    const {verdict,reach}=meeting(f,f.state.batch,"station");
    const named=target=>e=>same(e.target,target) && e.batch===f.state.batch;
    return {
      sighting:f.observed(f.first("spot",named([210,5]))), meeting:verdict,
      contact:reach || verdict, departure:f.observed(f.first("ally_left",named([200,3])))
    };
  }

  function counter(f) {
    const samples=f.all("hits",e=>e.value!==null);
    let last=f.state.hits, gain;
    if (last!==null) {
      for (const e of samples) {
        if (e.value<last) return conflict(samples);
        if (e.value>last && !gain) gain=e;
        last=e.value;
      }
      if (gain) return yes(gain);
      if (samples.length && at(samples.at(-1))===f.end) return proof("no",samples.at(-1));
    }
    return unsure(samples);
  }

  function shot(f,start) {
    const onTarget=e=>same(e.target,f.state.target) && e.batch===f.state.batch;
    const incoming=f.all("impact",onTarget);
    const cover=f.first("cast",e=>same(e.target,[200,3]) && e.batch===f.state.batch);
    const receipts=f.all("payment",e=>same(e.target,f.state.target));
    const paid=receipts.filter(onTarget);
    const serial=e=>start && e.value===start.value;
    const sends=f.all("launch",serial), arrivals=f.all("impact",serial);
    const connected=start?.value && incoming.find(e=>serial(e) && at(e)>at(start) && f.linked(start,e));
    const lethal=f.first("lethal",e=>onTarget(e) && serial(e));
    const receipt=paid[0];
    let arrival=connected?yes(start,connected):unsure(start,incoming), credit;
    if (sends.length>1 || arrivals.length>1) {
      credit=arrival=conflict(sends,arrivals);
    } else if (receipts.length>1) credit=conflict(receipts);
    else if (!connected || !lethal || receipt && !f.linked(connected,receipt))
      credit=unsure(start,connected,lethal,paid);
    else {
      const chain=receipt?.value && at(connected)<=at(lethal) && at(lethal)<=at(receipt) &&
        connected.occurred[0]===receipt.occurred[0];
      const closed=f.first("close",e=>e.occurred[0]>lethal.occurred[0]);
      credit=chain?(closed?yes:unsure)(start,connected,lethal,closed,receipt):f.absent(connected,lethal);
    }
    let first=unsure(cover,start);
    if (cover && start) first=at(cover)===at(start)?unsure(cover,start):test(at(cover)<at(start),cover,start);
    return {
      launch:start?yes(start):f.absent(), arrival, credit, cover_first:first
    };
  }

  function hit(f) {
    const starts=f.all("launch",e=>same(e.target,f.state.target) && e.batch===f.state.batch);
    let chosen, best=-1;
    for (const start of starts.sort((a,b)=>at(a)-at(b) || a.value-b.value)) {
      const attempt=shot(f,start);
      const strength=attempt.credit.status==="yes"?2:attempt.arrival.status==="yes"?1:0;
      if (strength>best) {
        chosen=attempt;
        best=strength;
      }
    }
    return {...(chosen || shot(f,null)),increase:counter(f),
      escape:f.observed(f.first("escape",e=>same(e.target,[200,3]))),alive:f.alive};
  }

  function nextPayment(f,pairs) {
    const members=new Map(pairs.map(([,enemy])=>[enemy.target.join("."),enemy]));
    const disputed=[], supported=[];
    for (const enemy of members.values()) {
      const receipts=f.all("payment",e=>same(e.target,enemy.target));
      if (receipts.length>1) disputed.push(...receipts);
      else if (receipts.some(e=>e.site==="lane" && e.batch===enemy.batch && at(e)>=at(enemy)))
        supported.push([enemy,receipts[0]]);
    }
    if (!supported.length) return disputed.length?conflict(disputed):f.absent(...members.values());
    supported.sort((a,b)=>at(a[1])-at(b[1]) || targetOrder(a[0],b[0]));
    return yes(supported[0]);
  }

  function wave(f) {
    const batch=f.state.batch, lane=e=>e.batch===batch && e.site==="lane";
    const camp=e=>e.batch===batch && e.site==="camp";
    const origins=f.all("pulling",lane), destinations=f.all("pulling",camp);
    const own=f.state.units.filter(u=>u.kind==="lane" && u.team===f.item.team && u.batch===batch);
    const pairs=new Map();
    for (const member of origins) {
      if (!own.some(u=>same(member.target,u.entity))) continue;
      if (pairs.has(member.target.join("."))) continue;
      const dest=destinations.find(e=>same(member.target,e.target) && at(member)<at(e) && f.linked(member,e));
      if (dest) pairs.set(member.target.join("."),[member,dest]);
    }
    const pull=pairs.size>=2?yes(...pairs.values()):
      origins.length+destinations.length?unsure(origins,destinations):f.absent();
    const neutral=f.all("neutral",camp);
    const contacts=f.all("engaged",e=>camp(e) && e.value && pairs.has(e.target?.join(".")));
    let fight=neutral.length || contacts.length?unsure(neutral,contacts):f.absent();
    for (const contact of contacts) {
      const entrance=pairs.get(contact.target.join("."))[1];
      const unit=neutral.find(e=>same(e.target,[411,batch]) && at(e)===at(contact));
      if (unit && at(entrance)<=at(contact)) {
        fight=yes(entrance,unit,contact);
        break;
      }
    }
    const {verdict,pairs:crossing,reach}=meeting(f,batch+1,"position");
    if (!crossing) return {pull,fight,shift:verdict,reach:verdict,credit:verdict};
    const towardsTower=([,enemy])=>(f.state.sites.lane[0]-enemy.xy[0])*(f.item.team===2?1:-1)>=300;
    const moves=new Set(crossing.map(towardsTower));
    const shift=moves.size===1?test(moves.has(true),crossing.flat()):unsure(crossing.flat());
    return {pull,fight,shift,reach,credit:nextPayment(f,crossing)};
  }

  // A trip has two independent receipts. Confirm the camp payment against
  // one tracked neutral during this visit, then the lane payment against a
  // member visible on the receipt second. Counter changes never stand in.
  const sec=e=>e.occurred[0];
  const inCamp=e=>e.site==="camp" && e.batch===9;
  function campReceipts(f,start,end,back) {
    const during=e=>inCamp(e) && at(start)<=at(e) && at(e)<=at(end);
    const disputed=[];
    let untimely=false;
    for (const attack of f.all("attack",during)) {
      const unit=e=>same(e.target,attack.target);
      const cash=f.all("payment",unit);
      if (cash.length>1) {
        disputed.push(...cash);
        continue;
      }
      const payment=cash[0];
      if (!payment || !inCamp(payment)) continue;
      if (!during(payment) || at(attack)>=at(payment) ||
          attack.known[1]>at(back) || payment.known[1]>at(back)) {
        untimely=true;
        continue;
      }
      const damage=f.first("damage",e=>during(e) && unit(e) && e.value &&
        at(attack)<=at(e) && at(e)<=at(payment));
      const samples=f.all("neutral",e=>inCamp(e) && e.target[0]===attack.target[0] &&
        at(e)<=at(payment));
      const known=f.state.units.some(u=>same(u.entity,attack.target));
      // Ignore predecessors up to the first appearance of this generation.
      const first=known?0:samples.findIndex(unit);
      if (first<0) continue;
      const tracked=samples.slice(first);
      if (!tracked.every(unit)) {
        disputed.push(...tracked);
        continue;
      }
      const seen=new Set(tracked.map(sec));
      if (seen.has(sec(attack)) && seen.has(sec(payment))) return [attack,damage,payment];
    }
    return disputed.length?conflict(disputed):untimely?f.absent():unsure(start,end);
  }

  function catchWave(f,{entry,clear,back,wave,track,station,next,positions}) {
    if (!clear || !back || !wave || clear.known[1]>=at(back) || at(wave)<at(back)) return f.absent();
    const visits=f.all("position",e=>at(clear)<at(e) && at(e)<at(back));
    const left=visits.findIndex(e=>!near(e.xy,f.state.sites.camp,180));
    if (left>=0 && visits.slice(left+1).some(e=>near(e.xy,f.state.sites.camp,180))) return f.absent();
    const income=campReceipts(f,entry,clear,back);
    if (!Array.isArray(income)) return income;
    const receipts=f.all("payment",next), disputed=[];
    for (const paid of receipts) {
      if (!paid.value || at(paid)<Math.max(at(back),at(wave))) continue;
      const sameTarget=f.all("payment",e=>same(e.target,paid.target));
      if (sameTarget.length>1) {
        disputed.push(...sameTarget);
        continue;
      }
      const samples=f.all("next",e=>next(e) && at(wave)<=at(e) && at(e)<=at(paid) &&
        e.target[0]===paid.target[0]);
      if (samples.some(e=>!same(e.target,paid.target))) {
        disputed.push(...samples,paid);
        continue;
      }
      const member=samples.find(e=>same(e.target,paid.target) && sec(e)===sec(paid) && station(e) &&
        near(positions.get(sec(e))?.xy,e.xy,500));
      const start={occurred:f.state.clock,xy:f.state.xy};
      if (!f.linked(start,paid)) return unsure(entry,back,f.gap);
      let last=start;
      for (let t=sec(start)+1;t<=sec(paid);t++) {
        const here=positions.get(t);
        if (!here || !near(last.xy,here.xy,700)) return unsure(entry,back,f.gap);
        last=here;
      }
      if (!member || !track(back,paid,station)) continue;
      const active=new Set(f.all("next",e=>next(e) && station(e) && at(wave)<=at(e) && at(e)<=at(paid)).map(sec));
      if (active.size===sec(paid)-sec(wave)+1) return yes(entry,income,clear,back,wave,member,paid);
    }
    return disputed.length?conflict(disputed):f.absent();
  }

  function departure(f) {
    const {lane,camp,base}=f.state.sites;
    const records=f.all("position"), positions=new Map(records.map(e=>[sec(e),e]));
    const first=positions.get(f.item.second+1);
    // No interpolation. Each integer second in the path must have exactly
    // one sample of the same life, including both ends of the interval.
    const track=(from,to,inside=()=>true)=>{
      if (!from || !to || at(to)<at(from) || !f.linked(from,to)) return false;
      let t=sec(from);
      for (const row of records) {
        if (sec(row)<sec(from) || sec(row)>sec(to)) continue;
        if (sec(row)!==t++ || !inside(row)) return false;
      }
      return t===sec(to)+1;
    };
    const station=e=>near(e.xy,lane,500), inside=e=>near(e.xy,camp,180);
    const leave=records.find(e=>!station(e));
    const entry=leave && records.find(e=>at(e)>=at(leave) && inside(e));
    const clear=entry && f.first("clear",e=>inCamp(e) && track(entry,e,inside));
    const returned=entry && records.find(e=>at(e)>at(entry) && station(e));
    const back=track(entry,returned)?returned:null;
    const next=e=>e.batch===f.state.batch+1 && e.site==="lane";
    const wave=f.first("next",e=>next(e) && station(e));
    const home=f.spawn && f.death && at(f.death)<at(f.spawn) && near(f.spawn.xy,base,200);
    let rotate=f.absent(), resupply=f.absent();
    for (const other of f.all("next",e=>e.site==="other" && e.batch!==f.state.batch)) {
      const here=positions.get(sec(other));
      if (here && near(here.xy,other.xy,500) && !near(here.xy,lane,1000) && track(first,here)) {
        rotate=yes(other,here);
        break;
      }
    }
    const resources=f.all("resupply",e=>e.site==="base");
    for (let i=1;i<resources.length;i++) {
      const x=resources[i-1], y=resources[i], a=positions.get(sec(x)), b=positions.get(sec(y));
      if (a && b && sec(b)===sec(a)+1 && near(a.xy,base,200) && near(b.xy,base,200) &&
        b.value>a.value && y.value>x.value && track(first,b)) {
        resupply=yes(a,x,b,y);
        break;
      }
    }
    return {
      leave:f.observed(leave),enter:f.observed(entry),clear:clear?yes(entry,clear):f.absent(),
      return:back?yes(entry,back):f.absent(),next_wave:f.observed(wave),
      catch:catchWave(f,{entry,clear,back,wave,track,station,next,positions}),
      fountain:home?yes(f.death,f.spawn):f.absent(),resupply,rotate
    };
  }

  function support(f) {
    const matches=e=>same(e.target,f.state.target) && e.batch===f.state.batch;
    const local=e=>matches(e) && e.site==="support";
    const {sites,xy,speed,tp_min:minimum}=f.state;
    const atPoint=e=>local(e) && same(e.xy,sites.support);
    const casts=f.all("teleport",atPoint);
    const attempts=f.all("channel",atPoint);
    const cancels=f.all("cancel",atPoint);
    const trips=f.all("walk",atPoint);
    let channel=attempts.length?unsure(attempts[0]):f.absent(casts[0]);
    let previous=-1;
    for (const start of attempts) {
      const cast=casts.findLast(e=>previous<at(e) && at(e)<at(start));
      previous=at(start);
      if (!cast || !f.linked(cast,start) ||
          cancels.some(e=>at(cast)<=at(e) && at(e)<at(start))) continue;
      if (channel.status!=="yes") channel=yes(cast,start);
      trips.push(start);
    }
    trips.sort(order);
    const arrivals=f.all("arrive",local);
    const ally=f.first("ally_left",e=>same(e.target,[200,3]));
    const end=f.first("objective_end",e=>matches(e) && e.site==="objective");
    const cutoff=[end,f.first("fight_end",local),ally,f.death].filter(Boolean).sort(order)[0];
    const stop=cancels[0];
    const travel=Math.hypot(sites.support[0]-xy[0],sites.support[1]-xy[1]);
    let here, arrive=arrivals.length?
      unsure(trips.find(e=>at(e)<at(arrivals[0])),arrivals[0]):f.absent(stop);
    for (const landing of arrivals) {
      if (!atPoint(landing)) continue;
      const start=trips.find(e=>{
        const elapsed=at(landing)-at(e);
        if (elapsed<=0 || !f.linked(e,landing)) return false;
        if (e.kind==="walk") return speed!==null && travel*rate<=speed*elapsed;
        if (minimum===null || elapsed<rate*minimum) return false;
        const interrupted=cancels.find(r=>at(e)<=at(r) && at(r)<=at(landing));
        if (interrupted && arrive.status!=="conflict") arrive=conflict(interrupted,landing);
        return !interrupted;
      });
      if (start) {
        here=landing;
        arrive=yes(start,here);
        break;
      }
    }
    const damage=f.first("damage",e=>here && local(e) && e.value && at(here)<=at(e) &&
      (!cutoff || at(e)<at(cutoff)) && f.linked(here,e));
    // A known channel ending late can precede this damage in game time.
    // A seal through the damage rules that out even if a later gap exists.
    const sealed=damage && f.first("close",e=>at(e)>=at(damage));
    const participate=["unknown","conflict"].includes(arrive.status)?arrive:
      !damage?f.absent(here,cutoff || stop):sealed?yes(here,sealed,damage):unsure(here,damage);
    const paid=f.all("payment",e=>same(e.target,f.state.target));
    return {
      channel,arrive,participate,credit:paid.length>1?conflict(paid):paid.some(local)?yes(paid):f.absent(),
      ally_left:f.observed(ally),objective_end:f.observed(end)
    };
  }

  function siege(f) {
    const paid=e=>e.value>0 && e.batch===f.state.batch;
    const contact=f.observed(f.first("contact",e=>paid(e) && e.site==="high" && same(e.target,f.state.target)));
    const defend=f.observed(f.first("defend",e=>paid(e) && e.site==="home"));
    const orders=f.all("withdraw");
    const exits=f.all("escape",e=>e.site==="retreat" && !e.target);
    const back=f.first("buyback",e=>same(e.target,[210,5]));
    let escape=exits.length?unsure(orders[0],exits[0]):f.absent(orders[0],f.death);
    for (const exit of exits) {
      const prior=orders.find(e=>at(e)<at(exit) && f.linked(e,exit));
      if (prior && near(exit.xy,f.state.sites.retreat,200)) {
        escape=yes(prior,exit);
        break;
      }
    }
    return {contact,defend,spend:f.observed(f.first("spend",paid)),escape,alive:f.alive,buyback:back?yes(back):unsure()};
  }

  function windows(p,a,o) {
    const {state,item}=p;
    const events=[...a.events,...o.events].filter(e=>e.index===item.index && e.life===state.life &&
      same(e.actor,state.actor)).sort(order);
    return spans.map(span=>{
      const end=state.clock[1]+span*rate;
      const f=frame(item,state,events.filter(e=>e.known[1]<=end),end);
      // Reappearance alone is allowed to cite the next life. Later position,
      // damage and resources must stay outside the old life.
      if (item.topic==="exit") f.spawn=o.events.find(e=>e.index===item.index &&
        same(e.actor,state.actor) && e.life===state.life+1 && e.kind==="spawn" && e.known[1]<=end);
      const goals=state.status==="alive" && state.batch!==null?
        ({opening,hit,wave,exit:departure,support,siege})[item.topic](f):
        Object.fromEntries(questions[item.topic].map(k=>[k,unsure(f.gap)]));
      const payments=f.all("payment",e=>e.value);
      const cash=payments.length || f.complete?payments.reduce((n,e)=>n+e.value,0):null;
      const samples=f.all("hits",e=>at(e)===end && e.value!==null);
      const delta=samples.length===1 && state.hits!==null?samples[0].value-state.hits:-1;
      return {span,goals,complete:f.complete,cash,receipts:payments.map(e=>e.id),hit_delta:delta>=0?delta:null};
    });
  }
  function unresolved(p,key,verdict,rows) {
    if (verdict.status!=="unknown") return null;
    if (p.state.status!=="alive") return p.state.status;
    const evidence=new Set(rows.filter(e=>verdict.refs.includes(e.id)).map(e=>e.kind));
    if (evidence.has("gap")) return "gap";
    if (key==="credit" && p.item.topic==="hit" && !evidence.has("close") &&
        ["payment","lethal","impact"].every(k=>evidence.has(k))) return "unsealed_credit";
    return unknown.specific.includes(key)?key:"incomplete";
  }
  return {contract,primary,windows,unresolved};
})();
if (typeof module!=="undefined") module.exports=MatchOutcomes;
