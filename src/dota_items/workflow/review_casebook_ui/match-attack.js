// Recompute the visible part of a disclosed practice copy, one enemy at a time.
"use strict";
const MatchAttack=(()=>{
  const wave=typeof module!=="undefined"?require("./match-wave.js"):MatchWave;
  const phases=["order","windup","cancel","release","flight","impact","miss"];
  const parent={damage:"impact",hp:"damage",kill:"damage",award:"kill",payment:"award"};
  const markers=["gap","fall","respawn","close"];
  const id=x=>x.join("/");
  const own=r=>id(r.actor)==="100/7";
  const time=r=>r.occurred[1];
  const sort=(a,b)=>time(a)-time(b)||a.id-b.id;
  const result=(reason,status="unknown",fields={})=>({reason,status,...fields});
  const check=b=>{if(!b)throw Error("Inconsistent attack evidence");};
  const count=n=>Number.isSafeInteger(n)&&n>0&&n<1000000;
  function same(x,y) {
    if(x===y)return true;
    if(!x||!y||typeof x!=="object"||typeof y!=="object"||Array.isArray(x)!==Array.isArray(y))return false;
    const keys=Object.keys(x);
    return keys.length===Object.keys(y).length && keys.every(k=>Object.hasOwn(y,k)&&same(x[k],y[k]));
  }
  function stamp(t) {
    const [s,n,p]=t;
    return t.length===3 && t.every(Number.isSafeInteger) && s>=0 && s===Math.floor((n-1)/30)
      && p===n+2984+(s>=1143?90:0);
  }

  function crossing(base) {
    const {events,window:w,state}=base, rows=new Map(events.map(r=>[r.id,r]));
    const targets=new Map();
    for(const [,b] of w.crossing.pairs)targets.set(id(rows.get(b).target),rows.get(b));
    function earlier(enemy) {
      if(w.pull.status!=="yes")return "pull";
      if(w.fight.status!=="yes")return "fight";
      const before=([,b])=>time(rows.get(b))<time(enemy);
      if(w.pull.routes.filter(before).length<2||!w.fight.pairs.some(before))return "order";
      if(w.barriers.length)return "gap";
      const d=w.position.squared[enemy.id];
      return d===undefined?"position":d<=500**2?"ready":"far";
    }
    return [...targets.values()].map(e=>({target:e.target,upstream:earlier(e),life:state.life,batch:state.batch+1}));
  }

  function witnesses(base,targets) {
    const {events,window:w}=base, rows=new Map(events.map(e=>[e.id,e]));
    return targets.map(t=>{
      if(t.upstream!=="ready")return [];
      const pairs=w.crossing.pairs.filter(([,b])=>same(rows.get(b).target,t.target));
      const when=time(rows.get(pairs[0][1]));
      const first=([,b])=>time(rows.get(b))<when;
      const fight=w.fight.pairs.find(first), who=rows.get(fight[1]).target;
      const routes=w.pull.routes.filter(first);
      const participant=([,b])=>same(rows.get(b).target,who);
      const a=routes.find(participant), other=routes.find(r=>!participant(r));
      return [...new Set([...a,...other,...fight,...pairs.flat(),w.position.here])];
    });
  }

  function phase(rows,shared) {
    const kinds=rows.map(r=>r.kind), has=k=>kinds.includes(k);
    const bullets=rows.filter(r=>r.projectile);
    if(new Set(rows.map(r=>id(r.target)+"."+r.life)).size>1
      ||new Set(bullets.map(r=>r.projectile)).size>1||bullets.some(r=>shared.has(r.projectile))
      ||kinds.some((k,i)=>k!=="flight"&&kinds.indexOf(k)!==i)
      ||has("cancel")&&bullets.length||has("miss")&&has("impact"))return "collision";
    if(new Set(rows.map(time)).size!==rows.length)return "tie";
    const rank={order:1,windup:2,release:3,cancel:3,flight:4,impact:5,miss:5};
    if(kinds.some((k,i)=>i&&rank[k]<rank[kinds[i-1]]))return "reversed";
    if(has("cancel"))return "cancel";
    if(has("miss"))return "miss";
    for(const k of ["order","windup","release","impact"])if(!has(k))return "missing_"+k;
    return "hit";
  }

  function attempts(visible) {
    const groups=new Map(), users=new Map(), shared=new Set();
    for(const r of visible.filter(r=>phases.includes(r.kind))) {
      const key=id(r.actor)+"."+r.seq;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(r);
      if(r.projectile) {
        if(users.has(r.projectile)&&users.get(r.projectile)!==key)shared.add(r.projectile);
        users.set(r.projectile,key);
      }
    }
    return [...groups.values()].map(rows=>{
      const first=rows[0], how=phase(rows,shared);
      function duration(a,b) {
        const start=rows.find(r=>r.kind===a), end=rows.find(r=>r.kind===b);
        return start&&end&&!["collision","tie","reversed"].includes(how)?time(end)-time(start):null;
      }
      return {actor:first.actor,life:first.life,seq:first.seq,refs:rows.map(r=>r.id),phase:how,
        windup:duration("windup","release"),flight:duration("release","impact")};
    });
  }

  function health(facts) {
    const damage=facts.filter(r=>r.kind==="damage"), hp=facts.filter(r=>r.kind==="hp");
    let previous=null;
    return damage.map(hit=>{
      const reads=hp.filter(r=>r.ref===hit.id), read=reads[0];
      let status="missing_hp", expected=null, overkill=null;
      if(reads.length>1)status="duplicate_hp";
      else if(read) {
        expected=Math.max(read.before-hit.value,0);
        overkill=Math.max(hit.value-read.before,0);
        if(time(read)!==time(hit))status="hp_time";
        else if(damage.some(r=>r!==hit&&time(r)===time(hit)))status="simultaneous_damage";
        else if(read.value!==expected)status="bad_hp";
        else if(previous&&(previous.value!==read.before||time(previous)>time(hit)))status="broken_hp";
        else status=expected===0?"zero":"alive";
      }
      previous=reads.length===1?read:null;
      return {damage:hit.id,readings:reads.map(r=>r.id),expected,overkill,status};
    });
  }

  function lethal(context,rows,facts,shots,changes,byId) {
    const kills=facts.filter(r=>r.kind==="kill");
    const damage=facts.filter(r=>r.kind==="damage");
    if(!kills.length) {
      if(damage.length)return result(changes.some(h=>h.status==="zero")?"missing_kill":"no_kill");
      if(!shots.length)return result("no_attack");
      const how=shots.at(-1).phase;
      if(["miss","cancel"].includes(how)&&shots.length===1)return result(how,"no");
      return result(how==="hit"?"no_damage":how);
    }
    if(kills.length!==1)return result("duplicate_kill","conflict");
    const death=kills[0], hit=byId.get(death.ref);
    if(!hit)return result("no_lethal_ref");
    if(damage.some(r=>time(r)>time(hit)))return result("later_damage","conflict");
    if(facts.some(r=>["order","windup","release","impact"].includes(r.kind)&&time(r)>time(death)))
      return result("dead_target","conflict");
    const impact=byId.get(hit.ref);
    if(!impact)return result("no_direct_ref");
    if(damage.filter(r=>r.ref===impact.id).length>1)return result("repeated_damage","conflict");
    const shot=shots.find(s=>s.refs.includes(impact.id)), how=shot.phase;
    if(how!=="hit")return result(how,["collision","reversed"].includes(how)?"conflict":"unknown");
    const release=shot.refs.map(k=>byId.get(k)).find(r=>r.kind==="release");
    if(own(hit)&&hit.life!==context.life)return result("life");
    for(const r of rows) {
      if(time(r)>time(death))break;
      if(r.kind==="gap"||r.kind==="replace"&&r.target[0]===hit.target[0])return result(r.kind);
      if(own(hit)&&["fall","respawn"].includes(r.kind)&&time(r)<=time(release))return result(r.kind);
    }
    if(facts.some(r=>r.kind==="hp"&&!byId.has(r.ref)))return result("orphan_hp");
    for(const change of changes) {
      const k=change.status;
      if(["missing_hp","simultaneous_damage","hp_time"].includes(k))return result(k);
      if(!["zero","alive"].includes(k))return result(k,"conflict");
      if((change.damage===hit.id)!==(k==="zero"))return result("nonlethal","conflict");
    }
    const refs=[...shot.refs,hit.id,...changes.at(-1).readings,death.id];
    return result(own(hit)?"own":"ally","yes",{seq:shot.seq,actor:hit.actor,refs});
  }

  function award(facts,byId) {
    const claims=facts.filter(r=>r.kind==="award");
    if(claims.length>1)return result("duplicate_award","conflict");
    if(!claims.length)return result("no_award");
    if(facts.filter(r=>r.kind==="kill").length>1)return result("duplicate_kill","conflict");
    const a=claims[0];
    if(!byId.has(a.ref))return result("no_kill_ref");
    return result(own(a)?"own":"ally","yes",{refs:[a.ref,a.id]});
  }

  function payment(context,rows,facts,byId,kill,claim,seal) {
    const cash=facts.filter(r=>r.kind==="payment");
    if(cash.length>1)return result("duplicate_payment","conflict");
    if(claim.status==="conflict")return claim;
    if(kill.status==="conflict")return kill;
    if(!cash.length)return result("no_payment",seal?"no":"unknown");
    const paid=cash[0], a=byId.get(paid.ref);
    if(!a)return result("no_award_ref");
    if(!same(a.actor,paid.actor))return result("beneficiary","conflict");
    if(a.value!==paid.value)return result("amount","conflict");
    if(paid.site!=="lane")return result("site","conflict");
    if(paid.batch!==context.batch)return result("batch","conflict");
    if(claim.status!=="yes")return claim;
    if(kill.status!=="yes")return kill;
    if(!same(a.actor,kill.actor))return result("killer","conflict");
    if(!own(paid))return result("ally","no");
    for(const r of rows) {
      if(time(r)>time(paid))break;
      if(["fall","respawn","gap"].includes(r.kind))return result(r.kind);
      if(r.kind==="replace"&&r.target[0]===context.target[0])return result("replace");
    }
    const proof=[...kill.refs,a.id,paid.id];
    if(proof.map(k=>byId.get(k)).some(r=>r.actor&&own(r)&&r.life!==context.life))return result("life");
    if(!seal)return result("pending");
    return result("linked","yes",{amount:paid.value,refs:[...proof,seal]});
  }

  function analyze(view,step) {
    check(Number.isInteger(step)&&step>=0&&step<=view.end);
    const rows=view.events.filter(r=>r.known[1]<=view.at[1]+step).sort(sort);
    const byId=new Map(rows.map(r=>[r.id,r]));
    const seal=rows.find(r=>r.kind==="close")?.id??null;
    const attacks=attempts(rows);
    const targets=crossing(view.wave).map(context=>{
      const {target,upstream}=context;
      const facts=rows.filter(r=>same(r.target,target));
      const shots=attacks.filter(s=>s.refs.some(k=>same(byId.get(k).target,target)));
      const h=health(facts), kill=lethal(context,rows,facts,shots,h,byId), claim=award(facts,byId);
      const paid=payment(context,rows,facts,byId,kill,claim,seal);
      const whole=paid.status==="yes"&&upstream!=="ready"?
        result(upstream,upstream==="far"?"no":"unknown"):paid;
      return {target,upstream,health:h,lethal:kill,award:claim,payment:paid,whole};
    });
    const sum=(list,zero)=>list.length||zero?list.reduce((n,a)=>n+a,0):null;
    const total=k=>sum(targets.filter(t=>t[k].status==="yes").map(t=>t[k].amount),
      seal&&targets.every(t=>t[k].status==="no"));
    const raw=sum(rows.filter(r=>r.kind==="payment"&&own(r)).map(r=>r.value),seal);
    return {step,seal,visible:[...byId.keys()],attacks,targets,raw,linked:total("payment"),whole:total("whole")};
  }

  function validateEvents(view,targets) {
    const source=new Map(), allowed=new Set(targets.map(c=>id(c.target)));
    const start=view.at[1], player=view.wave.item.player_slot;
    let closure=null;
    for(const r of view.events) {
      const k=r.kind;
      check(count(r.id)&&!source.has(r.id)&&typeof k==="string");
      source.set(r.id,r);
      check(stamp(r.occurred)&&stamp(r.received)&&stamp(r.known)&&time(r)>start&&
        time(r)<=r.received[1]&&r.received[1]<=r.known[1]&&r.known[1]<=start+view.end);
      if(k==="replace")check(r.target.length===2&&r.target.every(count)&&
        !allowed.has(id(r.target))&&targets.some(c=>c.target[0]===r.target[0]));
      else if(!markers.includes(k))check(allowed.has(id(r.target)));
      const fields=["id","kind","occurred","received","known"];
      if(!markers.includes(k))fields.push("target");
      if(phases.includes(k)||["fall","respawn","damage","award","payment"].includes(k)) {
        fields.push("actor","life");
        check((same(r.actor,[100,7])||same(r.actor,[101,8]))&&count(r.life));
        if(k==="fall"||k==="respawn")check(own(r));
      }
      if(phases.includes(k)) {
        fields.push("seq");check(count(r.seq));
        if(["release","flight","impact","miss"].includes(k)) {
          fields.push("projectile");check(count(r.projectile));
        }
      } else if(Object.hasOwn(parent,k)) {
        if(Object.hasOwn(r,"ref")){fields.push("ref");check(count(r.ref)&&r.id!==r.ref);}
        if(k==="hp") {
          fields.push("before","value");
          check(count(r.before)&&(count(r.value)||r.value===0));
        } else if(k!=="kill") {
          fields.push("value");check(count(r.value));
        }
        if(k==="payment"||k==="award") {
          fields.push("slot");check(r.slot===player+(own(r)?0:1));
        }
        if(k==="payment") {
          fields.push("site","batch");check(typeof r.site==="string"&&count(r.batch));
        }
      } else if(k==="close") {
        check(!closure&&time(r)===r.known[1]);closure=r;
      } else check(k==="replace"||markers.includes(k));
      check(same(Object.keys(r).sort(),fields.sort()));
    }
    for(const r of source.values()) {
      if(closure)check(r.kind!=="gap"&&r.known[1]<=time(closure));
      const p=source.get(r.ref);
      if(p) {
        check(p.kind===parent[r.kind]&&same(p.target,r.target)&&time(p)<=time(r));
        if(r.kind==="damage")check(same(p.actor,r.actor)&&p.life===r.life);
      }
    }
  }

  function verifyDrill(c,v,original) {
    const b=v.wave, window=b.window;
    const {number,selection_id,...item}=original.item;
    check(same(item,b.item)&&same(original.state,b.state)&&stamp(v.at));
    check(v.at[1]===b.state.clock[1]+window.step&&count(v.end)&&v.end+window.step<=900);
    check(b.events.every(r=>!["payment","close"].includes(r.kind)&&r.known[1]<=v.at[1]));
    if(c.base===c.original) {
      const rows=original.events.filter(r=>!["payment","close"].includes(r.kind)&&r.known[1]<=v.at[1]);
      check(same(b.events,rows));
    }
    check(same(wave.analyze(b,window.step),window)&&window.crossing.status==="yes");
    const contact=b.events.find(r=>r.id===window.crossing.pairs[0][1]);
    check(same(contact.occurred,v.at));
    const targets=crossing(b);
    check(same(b.witnesses,witnesses(b,targets)));
    validateEvents(v,targets);
    const stops=[...new Set([0,...v.events.map(r=>r.known[1]-v.at[1])])].sort((x,y)=>x-y);
    check(same(v.frames.map(f=>f.step),stops));
    for(const frame of v.frames)check(same(analyze(v,frame.step),frame));
  }

  function verify(book,session=null) {
    check(book.schema==="carry-attack/1"&&book.scope==="synthetic-only");
    const map=new Map(book.originals.map(c=>[c.key,c]));
    check(map.size===book.originals.length&&map.size>0);
    check(new Set(book.examples.map(c=>c.key)).size===book.examples.length);
    if(session) {
      check(book.case_id===session.p.case_id&&map.size===1&&session.item.topic==="wave");
      const v=book.originals[0].starts[0];
      check(same(v.item,session.item)&&same(v.state,session.p.state));
      const order=(a,b)=>a.id.localeCompare(b.id);
      check(same([...v.events].sort(order),[...session.a.events,...session.o.events].sort(order)));
    }
    for(const c of book.originals) {
      check(c.starts.length===(session?1:2));
      for(const v of c.starts) {
        check(c.key===v.item.match_id+"-"+(v.item.second-v.offset));
        check(same(v.windows.map(f=>f.step),[180,240,600,900]));
        for(const f of v.windows)check(same(wave.analyze(v,f.step),f));
        const last=v.windows.at(-1);
        const receipts=v.events.filter(e=>e.kind==="payment").map(e=>({
          id:e.id,target:e.target,amount:e.value,crossing:last.credit.reasons[e.id],
          chain:last.chain.paid.includes(e.id),attack:null,reason:"no_attack"
        }));
        check(same(v.receipts,receipts));
      }
    }
    for(const c of book.examples) {
      const original=map.get(c.original);
      check(original&&c.starts.length===original.starts.length);
      c.starts.forEach((v,i)=>verifyDrill(c,v,original.starts[i]));
    }
  }
  return {analyze,crossing,verify,same,own};
})();
if(typeof module!=="undefined")module.exports=MatchAttack;
