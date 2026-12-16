"use strict";

const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const checker=require("../src/dota_items/workflow/review_casebook_ui/match-checks.js");
const input=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const {catalog,rows,summaries,highlights,variants,sparse}=input;
assert.equal(checker.catalog(catalog),catalog);
const items=catalog.items;
const event=(row,kind)=>row[2].events.find(e=>e.index===row[0].item.index && e.kind===kind);
const windowAt=(row,span)=>row[2].windows.find(w=>w.span===span);
const query=(row,span,name)=>windowAt(row,span).goals[name];
const when=(t,step=0)=>[t,30*t+1+step,30*t+2985+step+(t>=1143?90:0)];
const byConfirmation=(a,b)=>a.known[1]-b.known[1] || a.occurred[1]-b.occurred[1] || (a.id<b.id?-1:1);
// A consistent case digest is a transport prerequisite. A forged but
// reissued record must still fail on content alone, including in summaries.
function reissue(row) {
  const ordered=x=>Array.isArray(x)?x.map(ordered):x && typeof x==="object"?
    Object.fromEntries(Object.keys(x).sort().map(k=>[k,ordered(x[k])])):x;
  const {schema,item,state}=row[0];
  const canonical=JSON.stringify(ordered([schema,item,state]),null,2);
  const key=createHash("sha256").update(canonical).digest("hex");
  for (const layer of row) layer.case_id=key;
  return key;
}
let rejected=0;
function bad(name,original,change,verify) {
  const copy=structuredClone(original);
  change(copy);
  assert.throws(()=>verify(copy),Error,name);
  rejected++;
}

function validate([p,a,o]) {
  const item=items[p.number-1];
  checker.layer(p,item,"observation");
  checker.layer(a,item,"action",p);
  checker.layer(o,item,"outcome",p,a);
}

function individual() {
  const sample=(m,t)=>rows.find(([p])=>p.item.match_id===m && p.item.second===t);
  const first=sample(401,18), hit=sample(401,41), wave=sample(401,46);
  const support=sample(401,1140), siege=sample(401,2290);
  for(const [p,a,o] of rows) checker.practice(o,p.item,"outcome",p,a);
  // A valid neighboring record belongs in the explicit post-game ledger only.
  const contaminated=structuredClone(first);
  contaminated[2].events.push(structuredClone(event(hit,"payment")));
  contaminated[2].events.sort(byConfirmation);
  validate(contaminated);
  assert.throws(()=>checker.practice(contaminated[2],first[0].item,"outcome",first[0],first[1]));
  const reject=(name,row,edit)=>bad(name,row,edit,validate);

  bad("extra public route",catalog,c=>c.items[0].answer="yes",checker.catalog);
  bad("short route",catalog,c=>c.items.pop(),checker.catalog);
  bad("duplicate selector",catalog,c=>c.items[2].selection_id=c.items[1].selection_id,checker.catalog);
  bad("mirrored observer",catalog,c=>c.items[48].team=2,checker.catalog);
  bad("hidden reorder",catalog,c=>[c.items[0],c.items[1]]=[c.items[1],c.items[0]],checker.catalog);

  for (const row of rows) {
    validate(row);
    const [p,a,o]=row;
    for (const w of o.windows) {
      for (const claim of Object.values(w.goals)) {
        // Try a valid but unsupported opposite for every displayed statement.
        const original=claim.status;
        claim.status=original==="yes"?"no":"yes";
        assert.throws(()=>checker.layer(o,p.item,"outcome",p,a),Error);
        rejected++;
        claim.status=original;
      }
    }
  }
  assert.equal(query(first,6,"contact").status,"no");
  assert.equal(query(first,8,"contact").status,"yes");
  assert.equal(query(sample(408,18),20,"contact").status,"conflict");
  assert.equal(query(sample(403,18),20,"contact").status,"unknown");
  assert.equal(query(hit,6,"credit").status,"unknown");
  assert.equal(windowAt(hit,6).cash,null);
  assert.equal(windowAt(hit,8).cash,41);
  assert.equal(windowAt(sample(405,41),8).cash,75);
  assert.equal(query(sample(408,41),8,"credit").status,"conflict");
  assert.equal(query(sample(410,41),8,"increase").status,"yes");
  assert.equal(query(sample(410,41),8,"credit").status,"no");
  assert.equal(query(sample(404,46),20,"shift").status,"yes");
  assert.equal(query(sample(409,46),30,"reach").status,"unknown");
  assert.equal(query(sample(405,188),20,"participate").status,"no");
  assert.equal(query(sample(409,188),20,"arrive").status,"yes");
  assert.equal(query(sample(409,188),20,"participate").status,"no");
  assert.equal(query(sample(405,2290),30,"buyback").status,"yes");
  assert.equal(query(sample(408,2290),30,"alive").status,"unknown");
  assert.equal(query(sample(410,2290),30,"defend").status,"yes");

  reject("future flag",first,([p])=>p.state.rewards=[]);
  reject("future opening pair",first,([p])=>p.state.starting_pair.clock=when(19));
  reject("other prior life",first,([p])=>p.state.starting_pair.life++);
  reject("teammate replaced",first,([p])=>p.state.starting_pair.ally[1]++);
  reject("past not current",hit,([p])=>p.state.starting_pair=first[0].state.starting_pair);
  reject("future sighting",hit,([p])=>p.state.seen[0].at=p.state.clock);
  reject("hidden stale entity",hit,([p])=>p.state.seen[0].entity=p.state.units[0].entity);
  for (const second of [18,41,46,188,715,1140,2140,2290]) {
    for (const m of [401,404]) {
      const example=sample(m,second);
      const unit=([p])=>p.state.units.find(u=>String(u.entity)===String(p.state.target));
      for(const change of ["kind","batch"]) {
        if(change==="batch" && unit(example).kind!=="lane") continue;
        bad("wrong visible target "+change,example,row=>{
          const u=unit(row);
          if(change==="batch") u.batch++;
          else u.kind=u.kind==="building"?"lane":"building";
          reissue(row);
        }, ([p])=>checker.layer(p,p.item,"observation"));
      }
    }
  }
  reject("reused slot",hit,([p])=>p.state.units[0].entity=[100,8]);
  reject("wrong slot generation",hit,([p])=>p.state.actor=[100,6]);
  reject("non-integer clock",hit,([p])=>p.state.clock[1]+=0.1);
  reject("unsupported forecast",wave,([p])=>p.forecast.prediction="no");
  reject("mixed perspectives",first,([p])=>p.item=sample(404,18)[0].item);
  reject("substituted case",hit,([,a])=>a.case_id=siege[0].case_id);
  reject("missing has unit",sample(403,41),([p])=>p.state.units=hit[0].state.units);
  reject("dead can cast",sample(408,2290),([p])=>p.state.skill=true);
  reject("same second foreign chapter",hit,([,a])=>a.events[0].index=0);
  reject("action leaks result",hit,([,a])=>a.events[0].kind="launch");
  reject("action has extra field",hit,([,a])=>a.events[0].payment=41);
  reject("wrong command",hit,([,a])=>a.events[1].kind="teleport");
  reject("unsupported attack",hit,([,a])=>a.events[1].target=null);
  reject("observation as command",hit,([p,a])=>a.events[0].occurred=p.state.clock);
  reject("out of order",hit,([,a])=>a.events.reverse());
  reject("duplicate event",hit,([,,o])=>o.events.unshift(o.events[0]));
  reject("paused clock",support,row=>event(row,"arrive").known[2]-=90);
  reject("future receipt",hit,row=>event(row,"payment").received=event(row,"close").known.map(n=>n+1));
  reject("reversed clock",hit,row=>event(row,"impact").known=event(row,"launch").known);
  reject("unsupported proof",hit,row=>query(row,8,"credit").refs.reverse());
  reject("incomplete proof",hit,row=>query(row,8,"credit").refs.shift());
  reject("order as direct result",hit,row=>query(row,8,"credit").refs.push(row[1].events[0].id));
  reject("undeclared verdict",hit,row=>windowAt(row,8).goals.score=1);
  reject("wrong horizon",hit,row=>windowAt(row,8).span=7);
  reject("late confirmation",hit,row=>windowAt(row,6).cash=41);
  reject("counter estimated from prior",sample(409,41),row=>windowAt(row,8).hit_delta=1);
  reject("different cohort",hit,row=>event(row,"impact").batch++);
  reject("different generation",hit,row=>event(row,"impact").target[1]++);
  reject("different launch",hit,row=>event(row,"impact").value++);
  reject("different life",hit,row=>{
    const e=event(row,"payment");
    e.life++;
    e.id=e.id.replace(".1.1.",".1.2.");
  });
  reject("same tick as launch",hit,row=>event(row,"impact").occurred=event(row,"launch").occurred);
  reject("no payment token",hit,row=>event(row,"payment").value=null);
  reject("wrong station",first,row=>event(row,"station").xy=[1500,-4350]);
  reject("own hero as enemy",first,row=>event(row,"spot").target=[200,3]);
  reject("enemy as support",sample(407,18),row=>event(row,"ally_left").target=[210,5]);
  reject("wrong batch for position",wave,row=>event(row,"position").batch--);
  reject("changed neutral",wave,row=>event(row,"neutral").target=[412,1]);
  reject("intruder",wave,row=>event(row,"engaged").target=[349,1]);
  reject("other lane",wave,row=>event(row,"opposing").site="other");
  reject("other target",support,row=>event(row,"arrive").target[1]++);
  reject("other objective",support,row=>event(row,"objective_end").batch++);
  reject("cancel at wrong site",sample(405,188),row=>event(row,"cancel").site="camp");
  reject("unsupported retreat",siege,row=>event(row,"escape").xy=[1500,100]);
  reject("forged buyback",sample(405,2290),row=>event(row,"buyback").target=[210,6]);
  reject("no window seal",siege,([,,o])=>o.events=o.events.filter(e=>e.kind!=="close"));
  reject("non-empty evidence at unknown",sample(403,41),row=>query(row,6,"credit").refs=["fake"]);
  reject("evidence assigned to another chapter",hit,row=>event(row,"payment").index=0);

  // These edits change the evidence *and* its consequences. The consumer
  // must accept supported alternatives, not compare against recorded answers.
  const later=structuredClone(hit);
  event(later,"payment").value+=5;
  for (const w of later[2].windows) if (w.cash!==null) w.cash+=5;
  validate(later);
  const tied=structuredClone(hit);
  const cast=tied[1].events.find(e=>e.kind==="cast");
  cast.occurred=cast.received=cast.known=event(tied,"launch").occurred;
  tied[1].events.sort((a,b)=>a.known[1]-b.known[1]);
  for (const w of tied[2].windows) w.goals.cover_first.status="unknown";
  validate(tied);
  const distant=structuredClone(wave);
  event(distant,"position").xy=[1200,-4300];
  for (const w of distant[2].windows) if (w.span>=20) w.goals.reach.status="no";
  validate(distant);

  const trip=sample(401,715), death=sample(408,715), home=sample(409,715);
  const at=(row,kind,t)=>row[2].events.find(e=>e.kind===kind && e.occurred[0]===t);
  assert.equal(query(trip,20,"catch").status,"unknown");
  assert.equal(query(trip,30,"catch").status,"yes");
  assert.equal(query(sample(404,715),30,"catch").status,"yes");
  assert.equal(query(sample(406,715),30,"leave").status,"no");
  assert.equal(query(sample(407,715),30,"rotate").status,"yes");
  assert.equal(query(death,30,"fountain").status,"yes");
  assert.equal(query(death,30,"resupply").status,"no");
  assert.equal(query(home,30,"resupply").status,"yes");
  assert.equal(query(home,30,"fountain").status,"no");
  assert.equal(query(sample(410,715),30,"return").status,"unknown");
  reject("missing trip sample",trip,row=>{
    const r=at(row,"position",727);
    row[2].events=row[2].events.filter(e=>e!==r);
  });
  reject("interrupted return",trip,row=>at(row,"position",728).xy=[1200,-4300]);
  reject("different neutral",trip,row=>at(row,"neutral",721).target[1]++);
  reject("different order",trip,([,a])=>a.events[1].target[0]++);
  reject("different payment camp",trip,row=>at(row,"payment",721).batch++);
  reject("different wave member",trip,row=>at(row,"payment",734).target[1]++);
  reject("same slot next generation",trip,row=>at(row,"next",734).target[1]++);
  reject("post-mortem supply",death,row=>query(row,30,"resupply").status="yes");
  reject("new life without new spawn",death,row=>{
    const e=event(row,"spawn");
    e.life=1;
    e.id=e.id.replace(".4.2.",".4.1.");
  });
  reject("wrong fountain",death,row=>event(row,"spawn").xy=[0,0]);
  reject("flat mana",home,row=>event(row,"resupply").value=300);
  reject("other lane does not rotate",sample(407,715),row=>{
    for (const e of row[2].events) if (e.kind==="next" && e.site==="other") e.batch=100;
  });
  reject("amount used before receipt",sample(405,715),row=>windowAt(row,20).cash+=29);
  reject("subsecond frame",trip,row=>{
    const e=at(row,"position",727);
    for (const clock of [e.occurred,e.received,e.known]) { clock[1]++; clock[2]++; }
  });
  reject("position carries a false place",trip,row=>at(row,"position",727).site="base");
  reject("hit count at another station",trip,row=>at(row,"hits",721).xy[0]++);
  reject("observed after death",death,row=>{
    const e=at(row,"position",741);
    e.life=1;
    e.id=e.id.replace(".4.2.",".4.1.");
  });
  departureBoundaries(trip,at,reject);
  ingress(sample);
}

function ingress(sample) {
  const first=sample(401,18), hit=sample(401,41), trip=sample(401,715);
  const accepted=[];
  function reject(label,original,stage,edit) {
    const row=structuredClone(original);
    const [p,a,o]=row;
    assert.equal(reissue(row),original[0].case_id);
    edit(row);
    reissue(row);
    const target=[p,a,o][stage];
    try {
      checker.layer(target,items[original[0].number-1],target.stage,p,a);
      accepted.push(label);
    } catch (e) {
      assert.match(e.message,/Invalid practice record/);
      rejected++;
    }
  }
  // Test the action ticket on its own. Checking rejection only at outcome
  // would allow an unsupported command to reach the intermediate display.
  for (const [t,kind,change] of [
    [18,"move",{value:100}], [41,"attack",{value:0}], [41,"attack",{kind:"teleport"}],
    [41,"cast",{target:null}], [41,"cast",{target:[210,5]}], [41,"attack",{site:null}],
    [46,"hold",{kind:"guard"}], [715,"attack",{target:null}],
    [1140,"teleport",{target:null}], [2290,"push",{site:null}]
  ]) reject(kind+" "+JSON.stringify(change),sample(401,t),1,([,a])=>
    Object.assign(a.events.find(e=>e.kind===kind),change));
  for (const [t,kind,change] of [
    [18,"spot",{target:[200,3]}], [18,"join",{target:null}], [18,"station",{xy:null}],
    [18,"close",{value:0}], [18,"close",{known:when(24,1)}],
    [41,"payment",{value:null}], [41,"payment",{value:0}], [41,"impact",{value:null}],
    [41,"launch",{value:0}], [41,"hits",{value:null}], [46,"engaged",{site:null}],
    [46,"position",{xy:null}], [715,"position",{site:"base"}], [715,"next",{target:[361,101]}],
    [1140,"damage",{target:null}], [1140,"channel",{kind:"cast"}], [2290,"spend",{value:null}],
    [2290,"contact",{site:null}], [2290,"contact",{kind:"lethal"}]
  ]) reject(kind+" "+JSON.stringify(change),sample(401,t),2,row=>Object.assign(event(row,kind),change));
  const setLife=(e,life)=>{
    e.life=life;
    const parts=e.id.split(".");
    parts[3]=life;
    e.id=parts.join(".");
  };
  reject("other life command",first,1,([,a])=>setLife(a.events[0],2));
  reject("reissued life",first,1,([p])=>p.state.life++);
  reject("command on missing player",sample(403,18),1,([,a])=>{
    const other=structuredClone(first[1].events[0]);
    other.id=other.id.replace(/^401/,"403");
    setLife(other,2);
    a.events.push(other);
  });
  reject("out of reveal",hit,1,([,a])=>a.events.at(-1).known=when(51,1));
  reject("wrong observer",hit,1,([,a])=>a.events[0].actor[1]++);
  reject("wrong chapter start",first,2,([,,o])=>{
    const e=structuredClone(event(hit,"payment"));
    e.occurred=e.received=e.known=when(40);
    o.events.push(e);
    o.events.sort(byConfirmation);
  });
  reject("preexisting slot",hit,0,([p])=>p.state.seen[0].entity=[100,8]);
  reject("new event hidden in observation",hit,0,([p])=>p.state.units[0].known=when(52));
  reject("receipt horizon substituted",hit,2,([,,o])=>o.windows[0]=o.windows[1]);
  reject("fabricated buyback target",sample(405,2290),2,row=>{
    event(row,"buyback").target=[210,6];
    for (const w of row[2].windows) w.goals.buyback={status:"unknown",refs:[]};
  });
  reject("enemy as protected ally",hit,2,row=>{
    event(row,"escape").target=[210,5];
    for (const w of row[2].windows) w.goals.escape=w.complete?
      {status:"no",refs:w.goals.alive.refs}:{status:"unknown",refs:[]};
  });
  for (const [key,value] of [["target",[200,3]],["xy",[0,0]],["site","lane"],["value",3],["value",null]])
    reject("gap includes "+key+" "+value,sample(403,18),2,row=>event(row,"gap")[key]=value);
  for (const key of ["life","batch","xy"])
    reject("resource from another "+key,trip,2,row=>{
      const e=event(row,"hits");
      if (key==="life") setLife(e,2);
      else if (key==="batch") e.batch=8;
      else e.xy[1]++;
    });
  function duplicate(row,kind) {
    const clone=structuredClone(event(row,kind));
    clone.id=clone.id.slice(0,-4)+"8900";
    row[2].events.push(clone);
    row[2].events.sort(byConfirmation);
  }
  reject("second spawn",sample(408,715),2,row=>duplicate(row,"spawn"));
  reject("duplicate seal",first,2,row=>duplicate(row,"close"));
  reject("duplicate member at one tick",trip,2,row=>duplicate(row,"next"));
  reject("unregistered seal",first,2,row=>{
    const e=row[2].events.find(r=>r.kind==="close" && r.occurred[0]===25);
    e.occurred=e.received=e.known=when(28);
    row[2].events.sort(byConfirmation);
  });
  const pending=row=>{
    event(row,"payment").known=when(49,1);
    row[2].events.sort(byConfirmation);
    const w=windowAt(row,8);
    w.receipts=[];
    w.cash=0;
    w.goals.credit={status:"no",refs:[...query(row,6,"credit").refs,...w.goals.alive.refs]};
  };
  reject("sealed with pending payment",hit,2,pending);
  // Once unsealed, the same delayed packet is legitimate. The unrelated
  // opening and wave channels stay closed.
  const late=structuredClone(hit);
  pending(late);
  late[2].events=late[2].events.filter(e=>e.index!==1 || e.kind!=="close" || e.occurred[0]>49);
  const partial=windowAt(late,8);
  partial.complete=false;
  partial.cash=null;
  partial.goals.credit=query(late,6,"credit");
  partial.goals.alive={status:"unknown",refs:[]};
  const seal=late[2].events.find(e=>e.index===1 && e.kind==="close");
  assert.equal(seal.occurred[0],50);
  for (const span of [20,30]) query(late,span,"credit").refs.splice(3,1,seal.id);
  validate(late);
  assert.equal(windowAt(late,20).cash,41);
  assert.deepEqual(accepted,[],"invalid records accepted at the requested reveal stage");
}

function departureBoundaries(trip,at,reject) {
  const supported=change=>{
    const row=structuredClone(trip);
    change(row);
    validate(row);
  };
  const reposition=(row,t,x)=>{
    for (const e of row[2].events) if (["position","hits"].includes(e.kind) && e.occurred[0]===t) {
      e.xy=[x,-4300];
      e.site=null;
    }
  };
  const swing=(row,x)=>{
    reposition(row,726,-350);
    reposition(row,727,x);
  };
  const clock=(t,step=0)=>[t,t*30+1+step,t*30+2985+step];
  const order=row=>row[2].events.sort((a,b)=>a.known[1]-b.known[1] ||
    a.occurred[1]-b.occurred[1] || (a.id<b.id?-1:1));
  const confirmClear=(row,when)=>{
    event(row,"clear").known=when;
    if (when[1]>clock(723)[1]) {
      const seal=at(row,"close",723);
      row[2].events=row[2].events.filter(e=>e!==seal);
      const w=windowAt(row,8);
      w.complete=false;
      for (const k of Object.keys(w.goals)) if (!["leave","enter"].includes(k))
        w.goals[k]={status:"unknown",refs:[]};
    }
    order(row);
  };
  const member=(row,x)=>{
    at(row,"next",734).xy=[x,-4300];
    at(row,"payment",734).xy=[x,-4300];
  };
  supported(row=>swing(row,350));
  supported(row=>reposition(row,734,-175));
  supported(row=>member(row,500));
  supported(row=>reposition(row,735,550)); // Left after the receipt occurred, before confirmation.
  supported(row=>confirmClear(row,clock(723,29)));
  supported(row=>row[1].events[1].known=clock(724));
  supported(row=>{
    const damage=event(row,"damage");
    row[2].events=row[2].events.filter(e=>e!==damage);
    const proof=query(row,30,"catch");
    proof.refs=proof.refs.filter(id=>id!==damage.id);
  });
  reject("701 units between consecutive samples",trip,row=>swing(row,351));
  reject("same wave 501 from player",trip,row=>reposition(row,734,-176));
  reject("same wave 501 from station",trip,row=>member(row,501));
  reject("clear confirmed on return",trip,row=>confirmClear(row,clock(724)));
  reject("command confirmed after return",trip,row=>row[1].events[1].known=clock(724,1));
  reject("early neutral generation conflict",trip,row=>at(row,"neutral",718).target[1]++);
  reject("same entity already in old wave",trip,row=>at(row,"next",718).target=[361,101]);
  reject("missing sample before visit",trip,row=>{
    const r=at(row,"position",718);
    row[2].events=row[2].events.filter(e=>e!==r);
  });
}

function retrospective() {
  assert.equal(summaries.length,10);
  assert.equal(highlights.length,10);
  const review=(report,index=0,summary=true)=>checker.review(report,items[index*16],items,summary);
  for (const [i,report] of summaries.entries()) {
    assert.equal(review(report,i),report);
    assert.equal(review(highlights[i],i,false),highlights[i]);
    assert.deepEqual(highlights[i].clips,report.clips.map(({second,selection_id})=>({second,selection_id})));
  }
  assert.deepEqual(summaries[0].clips.map(c=>c.second),[18,41,46,188,715]);
  assert.deepEqual(summaries[2].clips,[]);
  assert.deepEqual(summaries[4].clips.slice(0,3).map(c=>c.kind),["cancel","cancel","buyback"]);
  const reject=(name,edit)=>bad(name,summaries[0],edit,review);
  reject("clipped results",r=>r.clips.pop());
  reject("duplicate clip",r=>r.clips.push(r.clips[0]));
  reject("wrong order",r=>r.clips.reverse());
  reject("same result twice",r=>r.clips[0].direct=r.clips[1].direct);
  reject("wrong command",r=>r.clips[1].command=r.evidence[2][1].events[1].id);
  reject("risk becomes win",r=>r.clips[0].role="risk");
  reject("shadow command",r=>r.clips[0].command=r.clips[0].direct);
  reject("unscheduled",r=>r.scheduled--);
  reject("short evidence",r=>r.evidence.splice(1,1));
  reject("missing representative",r=>r.evidence[0]=r.evidence[1]);
  reject("wrong missed claim",r=>query(r.evidence.at(-1),30,"escape").status="no");
  reject("changed source",r=>r.evidence[2][0].state.source="f".repeat(64));
  reject("shared command changed",r=>r.evidence[1][1].events[0].xy[0]++);
  reject("missing second view of shared event",r=>{
    const o=r.evidence[1][2];
    o.events=o.events.filter(e=>e.kind!=="damage");
  });
  reject("inconsistent overlapping chapter",r=>{
    const e=r.evidence[0][2].events.find(e=>e.kind==="payment");
    e.value++;
  });
  for (const edit of [
    r=>r.clips[0].role="risk", r=>r.evidence=[], r=>r.clips[0].selection_id=items[16].selection_id,
    r=>r.clips.push(r.clips[0]), r=>r.selection_id=items[1].selection_id,
    r=>r.clips.pop(), r=>r.clips.reverse(), r=>r.clips[4]={selection_id:items[15].selection_id,second:items[15].second},
    r=>r.positions[0]++, r=>r.positions.pop(), r=>r.positions[15]=false
  ]) bad("bad highlight",highlights[0],edit,r=>review(r,0,false));
  const accepted=[];
  function falsify(label,t,edit) {
    const report=structuredClone(summaries[0]);
    const row=report.evidence.find(([p])=>p.item.second===t);
    edit(row,report);
    reissue(row);
    try {
      review(report);
      accepted.push(label);
    } catch {
      rejected++;
    }
  }
  falsify("same unsupported order in both views",18,([,a],r)=>{
    a.events[0].value=r.evidence[1][1].events[0].value=1;
  });
  falsify("wrong boundary position",716,([p])=>p.state.xy[0]++);
  falsify("wrong boundary health",716,([p])=>p.state.health--);
  falsify("wrong boundary unit",716,([p])=>p.state.units.find(u=>u.kind==="neutral").hp--);
  falsify("missing boundary member",716,([p])=>{
    p.state.units=p.state.units.filter(u=>u.entity[0]!==343);
  });
  falsify("wrong cumulative count",46,([p])=>p.state.hits=0);
  falsify("opening history changed",19,([p])=>p.state.starting_pair.ally_xy[1]++);
  falsify("camp report regressed",41,([p])=>p.state.camp_seen=18);
  falsify("same life restarted after its recorded death",188,([p,a],r)=>{
    const loss={...a.events[0],id:"401.0.3.1.0771",kind:"death",target:null,site:null,xy:null,
      occurred:when(218),received:when(218),known:when(218)};
    for (const [,,o] of r.evidence.filter(([point])=>point.item.index===3)) {
      o.events.push(loss);
      o.events.sort(byConfirmation);
    }
    const cue=r.clips.splice(r.clips.findIndex(c=>c.selection_id===p.selection_id),1)[0];
    r.clips.unshift({...cue,direct:loss.id,kind:"death",role:"risk"});
  });
  falsify("forgotten just-confirmed opponent",41,([p])=>p.state.seen=[]);
  falsify("old enemy sighting",41,([p])=>p.state.seen[0].at=when(20));
  falsify("resurrected creep",46,([p],r)=>{
    p.state.units.push(r.evidence[2][0].state.units.find(u=>u.entity[0]===341));
  });
  assert.deepEqual(accepted,[],"contradictions accepted after rebuilding case digests");

  // A later observation can supply information outside the overlapping
  // windows. A reused slot is evidence of the new unit alone.
  const later=structuredClone(summaries[0]);
  const hit=later.evidence[2][0].state;
  const replacement=structuredClone(hit.units.find(u=>u.entity[0]===341));
  replacement.entity[1]++;
  later.evidence[4][0].state.units.push(replacement);
  reissue(later.evidence[4]);
  later.evidence[6][0].state.seen[0].at=when(183);
  reissue(later.evidence[6]);
  assert.equal(review(later),later);
}

function alteredDepartures() {
  const expected={
    no_damage:"yes",reentry:"no",successor:"conflict", late_clear:"no", tied_clear:"no", late_neutral:"no", tied_neutral:"yes",
    early_wave:"no", too_far:"no", jump:"unknown", no_position:"unknown", gap:"unknown", later_departure:"yes",
    predecessor:"yes", unseen:"yes", after_payment:"yes", simultaneous:"no", wave_gap:"no", later_gap:"yes",
    lane_0:"yes", lane_1:"yes", camp_0:"yes", camp_1:"yes"
  };
  for (const [change,status] of Object.entries(expected)) {
    const pair=variants[change];
    assert.deepEqual(pair.map(([p])=>p.item.second),[715,716]);
    for (const row of pair) {
      const label=change+" "+row[0].item.second;
      const claim=query(row,30,"catch"), window=windowAt(row,30);
      assert.equal(claim.status,status,label);
      const cash=change.startsWith("camp_")?108:change.startsWith("lane_")?118:73;
      assert.equal(window.cash,cash,label);
      if (status==="yes") {
        const payments=claim.refs.filter(id=>window.receipts.includes(id))
          .map(id=>row[2].events.find(e=>e.id===id).value);
        assert.deepEqual(payments,[change==="camp_0"?23:32,change.startsWith("lane_")?33:41],label);
      }
      assert.doesNotThrow(()=>validate(row),label);
      bad(label,row,copy=>query(copy,30,"catch").status=status==="yes"?"unknown":"yes",validate);
    }
  }
}

function sparseControls() {
  const sample=(t,m=401)=>sparse.find(([p])=>p.item.match_id===m && p.item.second===t);
  const failures=[];
  function probe(name,original,change,valid=false,stage=2) {
    const row=structuredClone(original);
    change(row);
    reissue(row);
    let ok=true;
    try {
      checker.layer(row[stage],original[0].item,row[stage].stage,row[0],row[1]);
    } catch (e) {
      assert.match(e.message,/Invalid practice record/);
      ok=false;
    }
    if (ok!==valid) failures.push(name+(ok?" accepted":" rejected"));
    if (!ok && !valid) rejected++;
  }
  function add(row,base,fields,ordinal="0765") {
    const copy={...base,id:base.id.slice(0,-4)+ordinal,...fields};
    row[2].events.push(copy);
    row[2].events.sort(byConfirmation);
    return copy;
  }
  const clock=t=>({occurred:t,received:t,known:t});
  function death(row,t,chapter=row[0].item.index) {
    const base=row[2].events.find(e=>e.index===chapter);
    return add(row,base,{kind:"death",site:null,xy:null,target:null,value:null,...clock(t)});
  }
  const open=sample(18), hit=sample(41), wave=sample(46), siege=sample(2290);
  for (const [kind,target] of [["join",[342,1]],["opposing",[346,1]],["opposing",[100,7]]])
    probe("team "+kind+target,open,r=>event(r,kind).target=target);
  probe("first meeting sole witness is another generation",open,r=>event(r,"opposing").target[1]++);
  probe("two player positions",open,r=>add(r,event(r,"station"),{xy:[5000,5000]}));
  probe("two friendly formations at one tick",open,r=>add(r,event(r,"join"),{xy:[5000,5000]}));
  probe("duplicate same-tick count",hit,r=>add(r,event(r,"hits"),{}));
  probe("second death of one life",sample(2290,405),r=>add(r,event(r,"death"),{}));
  probe("foreign seal in overlapping chapter",hit,r=>{
    r[2].events.find(e=>e.index===2 && e.kind==="close").batch=999;
  });
  probe("second enemy buyback",sample(2290,405),r=>{
    const buyback=event(r,"buyback");
    add(r,buyback,{occurred:when(buyback.occurred[0],1)});
  });
  probe("death before meeting",open,r=>death(r,when(24)));
  probe("prior chapter death",wave,r=>death(r,when(47,3),1));
  probe("same chapter death",wave,r=>death(r,when(47,3)));
  probe("death between wave and receipt",wave,r=>death(r,when(64,7)));
  probe("death precedes every attack",hit,r=>{
    const d=death(r,when(42));
    for (const w of r[2].windows) w.goals.alive={status:"no",refs:[d.id]};
  });
  probe("unrelated ally reference",sample(18,407),r=>event(r,"ally_left").batch++);
  for (const [row,kind] of [[open,"close"],[hit,"escape"],[siege,"spend"],[siege,"escape"],
      [sample(2290,405),"buyback"]])
    probe("foreign batch "+kind,row,r=>event(r,kind).batch=999);
  probe("foreign retreat",siege,([,a])=>a.events.find(e=>e.kind==="withdraw").batch=999,false,1);
  probe("withdraw to wrong coordinates",siege,([p,a])=>{
    a.events.find(e=>e.kind==="withdraw").xy=p.state.sites.base;
  },false,1);
  probe("hero as defended building",sample(2290,410),r=>event(r,"defend").target=[100,7]);
  for (const [row,kind] of [[wave,"engaged"],[wave,"neutral"],[wave,"pulling"],
      [siege,"contact"],[siege,"spend"],[sample(2290,410),"defend"]])
    probe(kind+" at base",row,r=>{
      const e=r[2].events.find(e=>e.kind===kind && (kind!=="pulling" || e.site==="camp"));
      e.xy=r[0].state.sites.base;
    });
  probe("cover from other lane",hit,([p,a])=>{
    const cast=a.events.find(e=>e.kind==="cast");
    cast.site="other";
    cast.xy=p.state.sites.other;
  },false,1);
  probe("two victims of one lethal impact",hit,r=>add(r,event(r,"lethal"),{target:[342,1]}));
  probe("intervening generation",hit,r=>add(r,event(r,"impact"),
    {value:12,target:[341,2],...clock(when(44,8))}));
  probe("wave victim changes generation",wave,r=>add(r,event(r,"position"),
    {kind:"damage",value:22,target:[352,3],...clock(when(64,8))}));
  probe("forged first-hit target",hit,([p])=>{
    p.state.target=[345,1];
    p.forecast.prediction="no";
  },false,0);
  probe("observer is own target",hit,([p])=>{
    p.state.target=p.state.actor;
    p.forecast.prediction="unknown";
  },false,0);
  probe("another generation gives no current target",hit,([p])=>{
    p.state.target=[341,2];
    p.forecast.prediction="unknown";
  },true,0);

  // Deliberately keep the unsupported old result first. A second projection
  // using only the available witnesses must still reach the display.
  for (const valid of [false,true]) {
    probe("no commands",hit,r=>{
      r[1].events=[];
      for (const w of r[2].windows) {
        const refs=[event(r,"launch").id];
        const uncertain=valid || !w.complete;
        w.goals.cover_first=uncertain?{status:"unknown",refs}:
          {status:"no",refs:[...refs,...w.goals.alive.refs]};
      }
    },valid);
    for (const t of [188,1140]) for (const mode of ["short","place","walk"]) {
      const original=sample(t,mode==="walk"?406:401);
      probe(mode+" "+t,original,r=>{
        const arrival=event(r,"arrive");
        if (mode==="place") arrival.xy=r[0].state.xy;
        else Object.assign(arrival,clock(mode==="walk"?when(t+18):when(t+5,29)));
        r[2].events.sort(byConfirmation);
        if (valid) for (const w of r[2].windows) {
          if (arrival.known[1]>when(t+w.span)[1]) continue;
          const departure=mode==="walk"?r[1].events.find(e=>e.kind==="walk"):event(r,"channel");
          const partial={status:"unknown",refs:[departure.id,arrival.id]};
          w.goals.arrive=w.goals.participate=partial;
        }
      },valid);
    }
  }
  for (const t of [188,1140]) {
    const original=sample(t);
    for (const valid of [false,true]) probe("support proof order "+t,original,row=>{
      const arrival=event(row,"arrive"), damage=event(row,"damage");
      for (const w of row[2].windows) if (w.span>=20) {
        const seal=row[2].events.find(e=>e.kind==="close" && e.occurred[1]>=damage.occurred[1]);
        w.goals.participate.refs=valid?[arrival.id,seal.id,damage.id]:[arrival.id,damage.id];
      }
    },valid);
    for (const offset of [4,6,12]) probe("ally leaving at "+offset+" "+t,original,row=>{
      const arrival=event(row,"arrive");
      const ally=add(row,arrival,{kind:"ally_left",target:[200,3],site:"retreat",
        xy:row[0].state.sites.retreat,...clock(when(t+offset))});
      for (const w of row[2].windows) if (w.span>=offset) {
        w.goals.ally_left={status:"yes",refs:[ally.id]};
        if (offset<=6) {
          const seal=row[2].events.find(e=>e.kind==="close" && e.occurred[0]===t+w.span);
          w.goals.participate={status:"no",refs:[arrival.id,ally.id,seal.id]};
        }
      }
    },true);
    for (const valid of [false,true]) for (const kind of ["ally_left","objective_end","fight_end"]) {
      probe("late "+kind+" "+t,original,row=>{
        const o=row[2], arrival=event(row,"arrive");
        const late=add(row,arrival,{kind,occurred:when(t+4),received:when(t+21),known:when(t+22),
          target:kind==="ally_left"?[200,3]:arrival.target,
          site:kind==="ally_left"?"retreat":kind==="objective_end"?"objective":"support",
          xy:row[0].state.sites[kind==="ally_left"?"retreat":kind==="objective_end"?"objective":"support"]});
        o.events=o.events.filter(e=>(e.kind!==kind || e===late) &&
          (e.kind!=="close" || e.occurred[0]>=t+22));
        for (const w of o.windows) {
          if (w.span<30) {
            w.complete=false;
            if (kind==="objective_end") w.goals.objective_end={status:"unknown",refs:[]};
            if (!w.receipts.length) w.cash=null;
            for (const goal of Object.values(w.goals)) if (goal.status==="no") {
              goal.status="unknown";
              goal.refs.pop();
            }
            if (w.span===20) w.goals.participate={status:valid?"unknown":"yes",
              refs:[arrival.id,event(row,"damage").id]};
          } else {
            const seal=o.events.find(e=>e.kind==="close" && e.occurred[0]===t+30);
            if (kind!=="fight_end") w.goals[kind]={status:"yes",refs:[late.id]};
            w.goals.participate={status:"no",refs:[arrival.id,late.id,seal.id]};
          }
        }
      },valid);
    }
    probe("gap after sealed participation "+t,original,row=>{
      const gap=add(row,event(row,"arrive"),{kind:"gap",target:null,site:null,xy:null,value:1,...clock(when(t+22))});
      row[2].events=row[2].events.filter(e=>e.kind!=="close" || e.occurred[0]<t+22);
      const w=windowAt(row,30);
      w.complete=false;
      w.goals.ally_left={status:"unknown",refs:[gap.id]};
    },true);
  }
  for (const step of [3,7]) probe("posthumous arrival "+step,hit,row=>{
    // Retain the in-flight shot without inventing a later wave command
    // during this same life.
    row[1].events=row[1].events.filter(e=>e.index===1);
    row[2].events=row[2].events.filter(e=>e.index===1 && e.kind!=="damage");
    const d=death(row,when(44,step)), start=event(row,"launch"), end=event(row,"impact");
    for (const w of row[2].windows) {
      w.goals.alive={status:"no",refs:[d.id]};
      w.goals.arrival={status:"unknown",refs:[start.id,end.id]};
      w.goals.credit={status:"unknown",refs:[start.id,event(row,"lethal").id,...w.receipts]};
    }
  },step>3);
  probe("borrow a prior attack on a different target after death",hit,row=>{
    row[1].events=row[1].events.filter(e=>e.index===1);
    row[2].events=row[2].events.filter(e=>e.index===1 && e.kind!=="damage");
    const d=death(row,when(44,7)), start=event(row,"launch");
    event(row,"payment").target=[342,1];
    for (const w of row[2].windows) {
      w.goals.alive={status:"no",refs:[d.id]};
      w.goals.arrival={status:"unknown",refs:[start.id,event(row,"impact").id]};
      w.goals.credit={status:"unknown",refs:[start.id,event(row,"lethal").id]};
    }
  });
  probe("death after receipt but before confirmation",hit,row=>{
    row[1].events=row[1].events.filter(e=>e.index===1);
    row[2].events=row[2].events.filter(e=>e.index===1);
    const d=death(row,when(46,2));
    for (const w of row[2].windows) w.goals.alive={status:"no",refs:[d.id]};
  },true);
  for (const valid of [false,true]) for (const step of [4,6])
    probe("death between impact and receipt "+step,hit,row=>{
      row[1].events=row[1].events.filter(e=>e.index===1);
      row[2].events=row[2].events.filter(e=>e.index===1 && e.kind!=="damage");
      const d=death(row,when(45,step));
      for (const w of row[2].windows) {
        if (w.receipts.length) {
          const proof=w.goals.credit;
          if (valid) {
            proof.status="unknown";
            // A broken life segment is enough to stop before checking uniqueness.
            proof.refs.splice(3,1);
          }
          else w.goals.credit={status:"no",refs:[...proof.refs.slice(1,3),...w.goals.alive.refs]};
        }
        w.goals.alive={status:"no",refs:[d.id]};
      }
    },valid);
  assert.deepEqual(failures,[],"sparse source movement, identity and chronology");
}

if (input.confirmed || input.inconsistent) {
  for (const report of input.confirmed || input.inconsistent) {
    const item=items.find(r=>r.selection_id===report.selection_id);
    for (const row of report.evidence) validate(row);
    const verify=()=>checker.review(report,item,items,true);
    if (input.inconsistent) assert.throws(verify,/Inconsistent practice summary/);
    else verify();
  }
} else if (sparse) sparseControls();
else if (rows) individual();
else if (variants) alteredDepartures();
else retrospective();
console.log("Validated practice projections and rejected",rejected,"unsupported edits");
