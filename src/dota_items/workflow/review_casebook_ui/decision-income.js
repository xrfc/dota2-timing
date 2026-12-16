"use strict";
// Only references carried by the independent event records can connect these ledgers.
// The receiving clock and the amount provide consistency checks, never an ID.
function decisionIncomeChecks({check,exact,count,entity,eq,target,same,ordered,fits}) {
  const earlier = (a,b) => a.at.tick < b.at.tick || a.at.tick === b.at.tick && a.ordinal < b.ordinal;
  const key = u => u.entity.join("/");
  const rowFields = "case_id id kind at elapsed ordinal target parent hero slot amount cause";
  const summaryFields = "death_id credit_id payment_id balance gold lethal_sequence credited_sequence";
  const references = {death:"damage",credit:"death",payment:"credit"};

  function add(index,k,row) {
    check(!index.has(k));
    index.set(k,row);
  }

  function releases(point,action,records=[]) {
    const shots = new Map();
    for (const e of action.events) {
      if (!Object.hasOwn(e,"attack")) continue;
      const a = e.attack;
      check(action.source_present && e.source === "event_log" && e.kind === "attack_neutral" &&
        eq(e.entity,point.actor.entity) && exact(a,"case_id sequence method elapsed schema") &&
        a.case_id === point.case_id && a.schema === "synthetic-release/1" &&
        ["ranged_release","melee_start"].includes(a.method) && count(a.sequence) && count(a.elapsed));
      // Only the server has the entire visible set per sample. Also check the
      // most recent sighting of this slot in the already revealed journal.
      const seen = action.events.findLast(c => c.kind === "neutral_observed" &&
        c.end.tick <= e.end.tick && c.target.entity[0] === e.target.entity[0]);
      check(same(seen?.target,e.target) && e.entity[0] !== e.target.entity[0]);
      add(shots,a.sequence,{target:e.target,at:e.end,known:e.known,ordinal:e.ordinal,elapsed:a.elapsed});
    }
    const stamps = [...shots.values(),...records].sort((a,b)=>a.at.tick-b.at.tick || a.ordinal-b.ordinal);
    // A single unknown starting phase must explain all 30 Hz observations, even after pauses.
    let earliest = 0, latest = 29;
    stamps.forEach((b,i)=>{
      const offset = (b.at.second-point.actor.second)*30-b.elapsed;
      earliest = Math.max(earliest,offset);
      latest = Math.min(latest,offset+29);
      check(earliest<=latest);
      if (!i) return;
      const a = stamps[i-1];
      check(earlier(a,b) && a.elapsed <= b.elapsed && (a.at.tick !== b.at.tick || a.elapsed === b.elapsed));
    });
    return shots;
  }

  function balances(rows,intervals) {
    const gold = new Map();
    for (const r of rows) {
      if (r.kind !== "payment" || !intervals.some(s=>s.start.second===r.at.second)) continue;
      const total = (gold.get(r.at.tick) ?? 0) + r.amount;
      check(count(total));
      gold.set(r.at.tick,total);
    }
    return payment=>{
      const row = intervals.find(s=>s.start.second === payment.at.second);
      if (!row) return "missing_interval";
      const received = row.receipts.find(p=>p.received.tick === payment.at.tick);
      if (received?.gold !== gold.get(payment.at.tick)) return "packet_mismatch";
      if (row.gold_before === null || row.gold_after === null) return "missing_counter";
      const paid = row.receipts.reduce((n,p)=>n+(p.gold ?? 0),0);
      return paid === row.gold_after-row.gold_before ? "matched" : "counter_mismatch";
    };
  }

  function result(point,action,body) {
    const proof = body.attack_income, {actor} = point;
    const intervals = body.neutral_evidence?.intervals ?? [];
    check(body.source_present && entity(actor.entity) && exact(proof,"schema records targets windows") &&
      proof.schema === "synthetic-attack-income/1" && Array.isArray(proof.records) && proof.records.length &&
      Array.isArray(proof.targets) && intervals.every(i=>eq(i.entity,actor.entity)) &&
      !body.events.some(e=>e.kind === "neutral_gold") &&
      !body.windows.some(w=>w.amounts.neutral_gold.complete));
    const owner = {entity:actor.entity,team:actor.player.observer_team,kind:"hero"};
    const units = new Map([[key(owner),owner]]), slots = new Map();
    const recipients = new Map(), parents = new Map(), attacks = new Map();
    const rows = new Map(), deaths = new Map(), lethal = new Set(), last = new Map();
    const credits = new Map(), claim = new Map(), payments = new Map();
    const perVictim = new Map();
    function register(t) {
      check(target(t) && (!units.has(key(t)) || same(units.get(key(t)),t)));
      units.set(key(t),t);
    }
    proof.records.forEach((r,i)=>{
      check(exact(r,rowFields) && r.case_id === point.case_id && count(r.id) &&
        ["damage","death","credit","payment"].includes(r.kind) && (r.parent === null || count(r.parent)) &&
        count(r.elapsed) && count(r.ordinal) && exact(r.at,"second tick net_tick") && ordered(actor,r.at) &&
        fits(r.at,body.samples) && eq(body.samples[r.at.second-actor.second].entity,actor.entity) &&
        (!i || earlier(proof.records[i-1],r)));
      add(rows,r.id,r);
      if (r.kind === "payment" && r.parent === null) check(r.target === null);
      else {
        register(r.target);
        check(r.target.kind === "neutral" && r.target.entity[0] !== actor.entity[0]);
      }
      if (r.kind === "death") check(r.hero === null);
      else {
        register(r.hero);
        check(r.hero.kind === "hero" && r.hero.entity[0] !== r.target?.entity[0]);
        check(r.hero.entity[0] !== owner.entity[0] || same(r.hero,owner));
      }
      if (r.kind === "credit" || r.kind === "payment") {
        check(count(r.slot) && r.slot%128 < 5 && Math.floor(r.slot/128) === r.hero.team-2 &&
          (r.slot === actor.player.player_slot) === same(r.hero,owner) &&
          (!recipients.has(r.slot) || same(recipients.get(r.slot),r.hero)) &&
          (!slots.has(key(r.hero)) || slots.get(key(r.hero)) === r.slot));
        slots.set(key(r.hero),r.slot);
        recipients.set(r.slot,r.hero);
      } else check(r.slot === null);
      check(["payment","damage"].includes(r.kind) ? count(r.amount) && r.amount > 0 : r.amount === null);
      if (r.kind === "damage") {
        check([null,"attack","spell"].includes(r.cause) && (r.parent === null || r.cause === "attack"));
        last.set(key(r.target),r);
      } else check(r.cause === null);
      if (r.kind === "death") {
        add(deaths,key(r.target),r);
        if (r.parent !== null) {
          check(!lethal.has(r.parent));
          lethal.add(r.parent);
        }
      } else if (r.kind === "credit") {
        check(r.parent !== null);
        const owners=claim.get(key(r.target))??new Set();
        check(!owners.has(key(r.hero)));
        owners.add(key(r.hero));
        claim.set(key(r.target),owners);
        credits.set(r.parent,r);
      } else if (r.kind === "payment") {
        check(same(r.hero,owner));
        if (r.parent !== null) {
          add(payments,r.parent,r);
          const victim=key(r.target);
          perVictim.set(victim,1+(perVictim.get(victim)??0));
        }
      }
    });
    const shots = releases(point,action,proof.records);
    const balance = balances(proof.records,intervals);
    for (const u of point.units) if (units.has(key(u.target))) register(u.target);
    // Receipt ticks do not attest to a live target. Check only sightings for
    // reuse of a retired serial in the records for individual neutrals.
    const observed=new Map(),retired=new Set();
    for (const e of action.events) {
      if (e.target && units.has(key(e.target))) register(e.target);
      if (e.kind !== "neutral_observed" && e.kind !== "attack_neutral") continue;
      if (e.kind==="neutral_observed") {
        const index=e.target.entity[0],id=key(e.target),old=observed.get(index);
        if (old!==id && units.has(old)) retired.add(old);
        check(!retired.has(id));
        observed.set(index,id);
      }
      const end = deaths.get(key(e.target));
      if (end) check(e.end.tick <= end.at.tick);
    }
    for (const s of shots.values()) {
      const end = deaths.get(key(s.target));
      if (end) check(earlier(s,end));
    }
    for (const r of rows.values()) {
      const end = r.target && deaths.get(key(r.target));
      if (r.kind === "damage") {
        if (end) check(earlier(r,end));
        if (r.parent !== null) {
          const ref = key(r.hero)+"/"+r.parent;
          check(!attacks.has(ref) || same(attacks.get(ref),r.target));
          attacks.set(ref,r.target);
        }
        const s = same(r.hero,owner) && shots.get(r.parent);
        if (s) check(same(s.target,r.target) && earlier(s,r));
        continue;
      }
      if (r.kind === "credit" && end && claim.get(key(r.target)).size===1) check(r.parent === end.id);
      if (r.parent !== null) {
        const prior = parents.get(r.parent);
        check(!prior || prior.kind === r.kind && same(prior.target,r.target));
        parents.set(r.parent,r);
      }
      const p = rows.get(r.parent);
      if (!p) continue;
      check(p.kind === references[r.kind] && same(p.target,r.target) && earlier(p,r));
      if (r.kind === "payment") check(same(p.hero,r.hero) && p.slot === r.slot);
      if (r.kind === "death") check(last.get(key(r.target)) === p);
    }
    check(proof.targets.length === deaths.size);
    [...deaths.values()].forEach((d,i)=>{
      const ambiguous=claim.get(key(d.target))?.size>1;
      const t = proof.targets[i], hit = rows.get(d.parent), credit = ambiguous?null:credits.get(d.id);
      const mine = credit && same(credit.hero,owner), pay = credit && payments.get(credit.id);
      const lethal = hit && same(hit.hero,owner) && shots.has(hit.parent) ? hit.parent : null;
      const reason = ambiguous ? "ambiguous_credit" : !credit ? "missing_credit" : !mine ? "other_player" : !pay ? "missing_payment" :
        perVictim.get(key(d.target))>1 ? "ambiguous_payment" : balance(pay);
      check(exact(t,summaryFields) && t.death_id === d.id && t.lethal_sequence === lethal &&
        t.credited_sequence === (mine ? lethal : null) &&
        t.credit_id === (credit?.id ?? null) &&
        t.payment_id === (reason==="ambiguous_payment" ? null : pay?.id ?? null) &&
        t.balance === reason && t.gold === (reason === "matched" ? pay.amount : null));
    });

    // A receipt inside the last sampled second still needs the *next* cumulative counter.
    check(Array.isArray(proof.windows) && proof.windows.length === body.windows.length);
    body.windows.forEach((w,i)=>{
      const at = body.samples[w.last_sample-actor.second], totals = proof.windows[i];
      let paid = 0, linked = 0;
      for (const t of proof.targets) {
        if (t.gold === null || rows.get(t.payment_id).at.second >= at.second) continue;
        paid += t.gold;
        const known = shots.get(t.credited_sequence)?.known;
        if (known && (known.second < at.second || at.tick !== null && known.tick <= at.tick)) linked += t.gold;
      }
      check(count(paid) && exact(totals,"span confirmed_gold linked_gold") && totals.span === w.span &&
        totals.confirmed_gold === (paid || null) && totals.linked_gold === (linked || null));
    });
  }
  return {releases,result};
}
if (typeof module !== "undefined") module.exports = decisionIncomeChecks;
