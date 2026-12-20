// The page selects precomputed evidence. It never estimates a missing action or payment.
const $ = id => document.getElementById(id);
const put = (id,...children) => $(id).replaceChildren(...children);
const el = (tag,value,cls) => {
  const node = document.createElement(tag);
  if (value!==undefined) node.textContent=value;
  if (cls) node.className=cls;
  return node;
};
const opt = (v,label) => new Option(label,String(v));
const button = (label,go,cls) => {
  const b=el("button",label,cls); b.type="button"; b.addEventListener("click",go); return b;
};
const fmt = t => String(Math.floor(t/60)).padStart(2,"0")+":"+String(t%60).padStart(2,"0");
const sec = t => t==null?"待核":t+" 秒";
const at = (p,t) => p[t-600];
const stack = (...nodes) => {const wrap=el("div"); wrap.append(...nodes);return wrap;};
const focusOn = id => {$(id).focus({preventScroll:true});$(id).scrollIntoView({block:"start"});};
const text = s => el("p",s);
const muted = s => el("p",s,"muted");
const entries = o => Object.entries(o).sort((a,b)=>b[1]-a[1]);
const palette = {
  line:["收线",["creep","mixed"]], farm:["打野",["neutral"]], walk:["移动",["walk","small"]],
  fight:["接战与支援",["battle","support","near_fight"]],
  map:["塔与位移",["tower","tp","cast","return","fire"]],
  rest:["泉边",["refill","fountain","respawn"]], wait:["资源旁",["near","wait"]],
  lost:["死亡或断点",["dead","gap","jump"]], other:["待核",["unknown","remote"]]
};
const tone={};
for(const [key,[,kinds]] of Object.entries(palette)) for(const k of kinds) tone[k]=key;
let who, mode="farm", t=600, slot=0, compare=-1;
const team=()=>model.teams[who];
const track=()=>team().track;
const ledger=()=>track().batches;
const series=()=>track().clocks[mode];
const segment=()=>series().spans[slot];
const facts=second=>at(track().facts,second);
const point=second=>at(track().frames,second).map(i=>track().views[i]);
function timeOf(s) {
  if(!s.elapsed)return ledger()[s.right]?.at ?? 1499;
  const list=s.pivots.slice().sort((a,b)=>Number(a.pressure)-Number(b.pressure)
      || b.seconds-a.seconds || b.until-a.until);
  return list[0]?.at ?? s.first ?? s.start;
}

function chart(start,end,wide) {
  const ns="http://www.w3.org/2000/svg", svg=document.createElementNS(ns,"svg");
  const length=end-start;
  if(!length) return muted("没有可分配的整秒。请查看收款顺序。");
  const unit=900/length;
  const obj=(kind,props,cls) => {
    const child=document.createElementNS(ns,kind);
    for(const [k,v] of Object.entries(props)) child.setAttribute(k,String(v));
    if(cls) child.setAttribute("class",cls);
    svg.append(child);
  };
  svg.setAttribute("viewBox","0 0 900 52");
  svg.setAttribute("preserveAspectRatio","none");
  svg.setAttribute("aria-hidden","true");
  svg.setAttribute("class","ribbon");
  for(let a=start;a<end;){
    const kind=tone[facts(a)[0]];
    let b=a+1;
    while(b<end&&tone[facts(b)[0]]===kind) b++;
    obj("rect",{x:(a-start)*unit,y:23,width:(b-a)*unit+.1,height:22},"ink-"+kind);
    a=b;
  }
  for(const b of ledger()) {
    if(b.at<start||b.at>=end) continue;
    const value=mode==="farm"?b.farm:b.gold;
    if(value<=0)continue;
    const height=Math.min(19,5+Math.sqrt(value)*1.5);
    obj("rect",{x:(b.at-start+.5)*unit-1.5,y:20-height,width:3,height},"gain");
  }
  const s=segment();
  if(wide && s.start<end && s.end>start && s.elapsed) {
    const a=Math.max(s.start,start),b=Math.min(end,s.end);
    obj("rect",{x:(a-start)*unit,y:21,width:(b-a)*unit,height:26},"selection");
  }
  if(t>=start&&t<end) {
    const x=(t-start+.5)*unit;
    obj("path",{d:"M"+x+" 2V50"},"needle-edge");
    obj("path",{d:"M"+x+" 2V50"},"needle");
  }
  function locate(e) {
    const box=svg.getBoundingClientRect();
    return start+Math.min(length-1,Math.max(0,Math.floor((e.clientX-box.left)/box.width*length)));
  }
  svg.addEventListener("pointermove",e=>{
    const u=locate(e);
    svg.parentElement.title=fmt(u)+" · "+model.act[facts(u)[0]];
  });
  svg.addEventListener("click",e=>goTime(locate(e)));
  return svg;
}
function swatch(cls,label) {
  const item=el("span",undefined,"chip");
  item.append(el("i",undefined,"ink-"+cls),label);return item;
}
function chips(values) {
  const box=el("div",undefined,"chips");
  for(const [k,n] of entries(values)) box.append(swatch(tone[k],model.act[k]+" "+sec(n)));
  if(!box.childElementCount)box.append(muted("无整秒"));
  return box;
}
function ruler() {
  const nodes=[];
  for(const p of track().periods){
    const row=el("div",undefined,"period");
    row.append(el("span",fmt(p.start)),chart(p.start,p.end,true),el("span",fmt(p.end)));
    nodes.push(row);
  }
  put("overview",...nodes);
}
function stageLines(prompts) {
  const block=el("div",undefined,"plans");
  if(prompts.length>1)block.append(muted("同一秒有多项比较。先看最新情况，较早的问题仍按各自条件列出。"));
  for(const p of prompts.slice().sort((a,b)=>b.origin-a.origin)) {
    const item=el("div");
    item.append(el("small",model.stage[p.stage]+" · 起点 "+fmt(p.origin)),
                el("strong",p.name),text(p.why));
    block.append(item);
  }
  if(!prompts.length)block.append(muted("本秒没有已成立的选路比较。可按眼前条件自行判断。"));
  return block;
}
function sheet() {
  const [v,...options]=point(t), [act,events,ok]=facts(t);
  put("now",fmt(t)+"　"+model.act[act]);
  put("moment",text(v),muted(events.length?events.join(" · "):"本秒没有其他可核的动作。"),
      ...(ok?[]:[el("p","本秒所在账期未对平或缺少收账采样。","flag")]));
  put("plans",stageLines(options));
  const s=segment();
  $("cursor").min=s.elapsed?s.start:t;
  $("cursor").max=s.elapsed?s.end-1:t;
  $("cursor").disabled=s.elapsed<=1;
  $("cursor").value=t;
  $("cursor").setAttribute("aria-valuetext",fmt(t));
  $("back").disabled=t<=600;$("forward").disabled=t>=1499;
}
function showBlind() {
  for(const id of ["desk","intro","role"])$(id).hidden=true;
  $("blind").hidden=false;
  put("blindTime",fmt(t)+"　此刻该不该改道？");
  const [v,...prompts]=point(t);
  const context=prompts.sort((a,b)=>b.origin-a.origin).map(p=>
    text(model.stage[p.stage]+" · "+fmt(p.origin)+" 起　"+p.scene));
  put("scene",text(v),...context);
  for(const b of $("options").children)b.setAttribute("aria-pressed","false");
  put("advice");syncHash();focusOn("blind");
}
function vote(b) {
  for(const btn of $("options").children)btn.setAttribute("aria-pressed",String(btn===b));
  put("advice",muted("你选择了"+b.dataset.vote+"。以下只使用暂停时可见的条件。"),
      stageLines(point(t).slice(1)));
}
function restore() {
  for(const id of ["intro","role"])$(id).hidden=false;
  $("blind").hidden=true;
  put("advice");
}
function metric(name,value,detail) {
  const m=el("div");
  m.append(el("small",name),el("b",value),el("span",detail));
  return m;
}
function statistics() {
  const a=track().total, summary=series().summary;
  const sum=mode==="farm"?a.farm:ledger().reduce((v,b)=>v+b.gold,0);
  put("stats",
    metric(mode==="farm"?"线野实收":"全部正向收入",sum+" 金",a.linked+" 金有线野出手与对账"),
    metric("相邻间隔",summary.all.count+" 段","中位数 "+sec(summary.all.median)),
    metric("可追踪至新出手",summary.located.count+" 段","其中 "+summary.switched.count+" 段有其他任务"),
    metric("位置可见",a.located+" 秒","900 秒中有 "+a.balanced+" 秒可对账"));
  for(const k of ["farm","all"])$(k).setAttribute("aria-pressed",String(mode===k));
}
function receipt(i,label) {
  const b=ledger()[i];
  if(!b)return muted(label+"　窗口边界，缺少收款。");
  const r=el("div",undefined,"receipt");
  r.append(el("strong",label+"　"+b.name),...b.items.map(muted));
  return r;
}
function routeLabel(s) {
  return s.title+" · "+sec(s.elapsed)+" · "+model.status[s.status];
}
function short(s) {
  const box=el("article",undefined,"short");
  box.append(el("strong",s.title+"　"+sec(s.elapsed)),chips(s.budget),
             muted(model.status[s.status]+"。"+s.diagnosis.join("")));
  if(s.split)box.append(muted(s.split));
  return box;
}
function duel() {
  if(compare<0||compare===slot) {put("duel",muted("暂无不同的间隔可选。"));return;}
  const a=segment(),b=series().spans[compare];
  put("duel",short(a),short(b),button("切换到对照段",()=>{
    const old=slot;
    goSpan(compare,true,old);
  }));
}
function steps(s) {
  const lines=[];
  for(let u=s.start;u<s.end;u++) {
    const [act,events]=facts(u);
    const jobs=point(u).slice(1).map(p=>model.stage[p.stage]+" · "+p.name);
    const details=[...jobs,...events];
    const row=el("div",undefined,"stamp");
    row.append(button(fmt(u)+" "+model.act[act],()=>{goTime(u);focusOn("review");}),
               el("span",details.join("，")||"—"));
    lines.push(row);
  }
  return lines.length?lines:[muted("这段没有单独的采样秒。")];
}
function designCompare() {
  const list=series().spans;
  const opts=list.map((s,i)=>opt(i,routeLabel(s)));
  opts[slot].disabled=true;
  put("other",...opts);
  $("other").disabled=list.length<2;
  if(compare<0||compare===slot||compare>=list.length) {
    let best=Infinity;
    compare=-1;
    list.forEach((s,i)=>{
      if(i===slot||!s.elapsed||s.status==="edge")return;
      const cost=Math.abs(s.elapsed-segment().elapsed)+(s.status===segment().status ? 0.5 : 0);
      if(cost<best){compare=i;best=cost;}
    });
    if(compare<0)compare=list.findIndex((s,i)=>i!==slot);
  }
  $("other").value=compare;
  duel();
}
function drawSpan() {
  const s=segment();
  $("prev").disabled=slot===0;
  $("next").disabled=slot===series().spans.length-1;
  $("interval").value=slot;
  put("fromto",s.title+"　"+sec(s.elapsed));
  put("diagnosis",model.status[s.status]);
  const edge=(i,head)=>el("div",ledger()[i]?.name || (head?"10:00 · 窗口开始":"25:00 · 窗口截止"));
  put("edges",edge(s.left,true),edge(s.right,false));
  put("budget",chips(s.budget));
  put("readout",...s.diagnosis.map(text),el("p",s.question,"ask"));
  put("parts",s.split?"分段计时　"+s.split:"");
  const pivots=[];
  for(const p of s.pivots) {
    pivots.push(button(fmt(p.at)+(p.pressure?" 回看受击":" 回看改道"),()=>goTime(p.at)));
    if(p.nearby!=null)pivots.push(button(fmt(p.nearby)+" 资源已在身边",()=>goTime(p.nearby)));
    pivots.push(button(fmt(p.resume)+" 新出手",()=>goTime(p.resume)));
  }
  if(!pivots.length&&s.first!=null)pivots.push(button(fmt(s.first)+" 第一次出手",()=>goTime(s.first)));
  if(s.hit!=null&&s.hit!==s.first)pivots.push(button(fmt(s.hit)+" 可核的命中",()=>goTime(s.hit)));
  put("pivots",...pivots);
  put("book",...(s.left==null?[]:[receipt(s.left,"前一批")]),
    ...s.received.map(i=>receipt(i,i===s.right?"本段终点":"期间其他收入")),
    ...(s.right==null?[muted("窗口内没有下一批。")]:[]));
  $("moments").open=false;
  put("trace");
  designCompare();
}
function longView() {
  put("periods",...track().periods.map(p=>{
    const card=el("article");
    card.append(el("small",fmt(p.start)+" — "+fmt(p.end)),
      el("h3",p.farm+" 金 · 每分 "+p.per_minute),
      muted("线野 "+p.batches+" 批，有出手与账目 "+p.linked+" 金。"),
      chips(p.budget),button("定位到 "+fmt(p.start),()=>{goTime(p.start);focusOn("review");}));
    return card;
  }));
  const a=track().total;
  const visits=track().visits.map(v=>{
    const name=model.act[v.kind];
    const hp=v.hp==null?"待核":v.hp+" 个百分点";
    const mana=v.mana==null?"待核":v.mana+" 个百分点";
    return muted(fmt(v.start)+" 至 "+fmt(v.last)+"　"+name+"。生命变化 "+hp+"，魔法变化 "+mana+"。");
  });
  put("audit",el("h3","按线野实收复核"),...track().overview.map(text),chips(a.budget),...visits);
  put("sensitivity",muted("对同一段位移分别取每秒 50、100、200 单位。默认使用 100。只看活动分类怎样改变，收款时刻和当时的候选路线不变。"),
      ...Object.entries(track().scales).map(([n,v])=>stack(el("h3",n+" 单位"),chips(v))));
  put("allMoney",...(ledger().length ? ledger().map((b,i)=>receipt(i,"第 "+(i+1)+" 组")) :
       [muted("窗口内未见符合条件的正向收款。")]));
}
function priorities() {
  const list=series().spans, summary=series().summary, cards=[];
  for(const pick of summary.review) {
    const s=list[pick.index], p=s.pivots[pick.block];
    const card=el("article",undefined,"pick");
    card.append(button(fmt(p.at)+"　"+model.job[p.kind],()=>{goTime(p.at);focusOn("review");}),
      text(s.diagnosis[pick.block]),muted(s.question));
    cards.push(card);
  }
  if(!cards.length)cards.push(muted("没有符合核对条件的任务段，仍可逐秒回看。"));
  if(summary.longest!=null){
    const i=summary.longest,s=list[i];
    cards.push(button("最长间隔　"+routeLabel(s),()=>goSpan(i,true),"longest"));
  }
  put("picks",...cards);
  const checks=summary.reentry.map(d=>{
    const p=list[d.index].pivots[d.block];
    return button(fmt(d.at)+" → "+fmt(p.resume)+"　连续 "+sec(d.seconds),()=>{
      goTime(d.at);focusOn("review");
    });
  });
  put("recheck",...(checks.length?checks:[muted("本口径下没有符合条件的连续时间。")]));
}
function showTrail() {
  const topic=$("topic").value;
  const rows=[];
  for(const entry of track().trail) {
    if(topic!=="any"&&!entry.topics.includes(topic))continue;
    const row=el("div",undefined,"stamp");
    const details=el("div");
    if(entry.plans.length)details.append(el("p","当时比较　"+entry.plans.join("，")));
    if(entry.facts.length)details.append(el("p","观察　"+entry.facts.join("，")));
    if(entry.receipts.length)details.append(el("p","到账　"+entry.receipts.join("，"),"amount"));
    row.append(button(fmt(entry.at),()=>{goTime(entry.at);focusOn("review");}),details);
    rows.push(row);
  }
  put("milestones",...(rows.length?rows:[text("这一项没有可列的节点。")]));
  $("milestones").scrollTop=0;
}
function waypoints() {
  const pts=track().facts;
  const tabs=[];
  if(team().code==="exercise-a") {
    for(const [u,label] of [[642,"支援"],[650,"离场"],[652,"收线"],[658,"转野换区"],
            [659,"交接"],[660,"回防"],[733,"折返"],[748,"等兵"],[800,"等长对照"],[827,"回补"]]) {
      tabs.push(button(label,()=>{
        compare=u===800?series().spans.findIndex(s=>s.end===901&&s.elapsed===20):-1;
        goTime(u,true);focusOn("review");
      }));
    }
  }else{
    // Index real evidence only. There is no placeholder case or inferred trigger.
    const prior=new Set();
    const marks=Object.keys(model.stage);
    const filter=["quiet","rotation","switch","refill","contact","landed","ally_hit"];
    const titles=["离场","换区","线野切换","回补","接战","传塔相符","接线出手"];
    for(let i=0;i<pts.length;i++) {
      const u=600+i;
      const kinds=point(u).slice(1).map(p=>p.stage);
      for(const k of [...marks,...filter]) {
        if(prior.has(k)||(!kinds.includes(k)&&!pts[i][3].includes(k)))continue;
        tabs.push(button(fmt(u)+" "+(model.stage[k]||titles[filter.indexOf(k)]),()=>{
          goTime(u);focusOn("review");
        }));prior.add(k);
      }
    }
  }
  put("jump",...tabs);
  $("topic").value="any";put("milestones");
}
function resetList() {
  put("interval",...series().spans.map((s,i)=>opt(i,routeLabel(s))));
  statistics();priorities();
}
function update(redraw) {
  if(redraw)drawSpan();
  ruler();sheet();
  put("detail",chart(segment().start,segment().end,false));
  const s=segment();
  let message="";
  if(!s.elapsed)message="这一段没有独立的采样秒。下方显示相邻的实际采样，未再计时。";
  put("compare",...(message?[muted(message)]:[]));
  syncHash();
}
function goTime(u,force=false) {
  t=Math.min(1499,Math.max(600,u));
  const index=series().spans.findIndex(s=>s.start<=t&&t<s.end);
  if(index<0)throw Error("Missing second");
  const changed=index!==slot;
  if(changed&&!force)compare=-1;
  slot=index;
  update(changed||force);
}
function goSpan(i,focus=false,other=-1){
  if(!Number.isInteger(i)||!series().spans[i])return;
  slot=i;
  t=timeOf(segment());
  compare=other;
  update(true);
  if(focus)focusOn("review");
}
function setClock(key) {
  mode=key;compare=-1;
  resetList();goTime(t,true);
}
function select(index,u,key="farm",chosen) {
  restore();
  who=index;mode=key;compare=-1;slot=0;
  $("source").value=index;
  $("empty").hidden=!!track();$("desk").hidden=!track();
  put("role",team().role);
  for(const d of document.querySelectorAll("details"))d.open=false;
  if(!track()){
    location.replace("#"+team().code);
    return;
  }
  resetList();longView();waypoints();
  const suggested=series().summary.review[0]?.at;
  const initial=team().code==="exercise-a"?642:(suggested??600);
  if(series().spans[chosen]&&!series().spans[chosen].elapsed&&u===timeOf(series().spans[chosen])){
    goSpan(chosen);return;
  }
  goTime(u??initial,true);
}
function address(){
  if(!track())return "#"+team().code;
  return "#"+team().code+"-"+t+"-"+mode+"-"+slot+($("blind").hidden?"":"-pause");
}
function syncHash(){
  if(location.hash!==address())location.replace(address());
}
function visit(){
  const result=location.hash.slice(1).match(/^(exercise|prior|review)-([ab])(?:-(\d{3,4})(?:-(farm|all)-(\d+))?)?(-pause)?$/);
  let i=result ? model.teams.findIndex(k=>k.code===result[1]+"-"+result[2]) : -1;
  if(i<0)i=Math.max(0,model.teams.findIndex(k=>k.track));
  select(i,result?.[3]?Number(result[3]):null,result?.[4]||"farm",Number(result?.[5]));
  if(result?.[6]&&track())showBlind();
}
put("source",...model.teams.map((s,i)=>opt(i,s.name+(s.track?"":" · 身份待核"))));
put("legend",...Object.entries(palette).map(([k,[label]])=>swatch(k,label)));
put("topic",opt("any","所有节点"),...["support","exit","route","relay","defense","life","money"].map(k=>opt(k,model.topics[k])));
$("trail").ontoggle=()=>{if($("trail").open)showTrail();};
$("topic").onchange=showTrail;
$("source").onchange=e=>select(Number(e.target.value));
$("interval").onchange=e=>goSpan(Number(e.target.value));
$("other").onchange=e=>{compare=Number(e.target.value);duel();};
$("farm").onclick=()=>setClock("farm");$("all").onclick=()=>setClock("all");
$("practice").onclick=showBlind;
$("reveal").onclick=()=>{restore();$("desk").hidden=false;syncHash();focusOn("review");};
for(const b of $("options").children)b.onclick=()=>vote(b);
$("back").onclick=()=>goTime(t-1);$("forward").onclick=()=>goTime(t+1);
$("cursor").oninput=e=>goTime(Number(e.target.value));
$("prev").onclick=()=>goSpan(slot-1);$("next").onclick=()=>goSpan(slot+1);
$("moments").ontoggle=()=>{if($("moments").open)put("trace",...steps(segment()));};
window.addEventListener("hashchange",()=>{
  if(location.hash!==address())visit();
});
visit();
