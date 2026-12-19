"use strict";

(() => {
  const $=id=>document.getElementById(id), g=MatchGuide, view=MatchView;
  const transfer=MatchContract.matches[0]===501;
  const root=transfer?"/transfer/":"/match/";
  const catalogDigest=transfer?
    "e030dfb1e4940b8218b3b22557c148e389dbb1d7be3a1f9825181405fff00010":
    "5f36c99244fd7b5144e3526412e0b1bfbb0ce2ad08c6e369dcdbdc27ce490793";
  if(transfer) {
    document.title="跨场练习 · Dota 2 复盘中心";
    document.querySelector(".tag").textContent="合成 · 跨场";
    document.querySelector('label[for="game"]').textContent="跨场练习 · 24 场";
  }
  const guideDigest="b5f63ea3377fcbbea00fe3cfe54c4d680969390c78567cc41103aacb6782c47d";
  const hex=data=>Array.from(new Uint8Array(data),x=>x.toString(16).padStart(2,"0")).join("");
  const sha=async data=>hex(await crypto.subtle.digest("SHA-256",data));
  const tab=hex(crypto.getRandomValues(new Uint8Array(16)));
  const check=value=>{if(!value)throw Error("Unrecognized exercise response");};
  const main=n=>g.route.includes(n);
  const at=(m,n,t=null)=>items.find(row=>row.match_id===m && row.index===n && (t===null||row.second===t));
  const following=i=>at(i.match_id,g.nextIndex(i.index));
  const group=i=>items.filter(r=>r.match_id===i.match_id && r.index===i.index);
  let serial=0, current=null, pending=null, items=[], guide=null, item=null;
  let origin=false, mode="blind";
  // Keep only public chapter keys, never answers or evidence, in this document.
  const revealedLists=new Map();
  const seen=new Map();
  const chapter=i=>i.match_id+"."+i.index;
  function canon(x) {
    if(Array.isArray(x))return x.map(canon);
    if(x && typeof x==="object")return Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])]));
    return x;
  }
  async function identity(p) {
    const source=JSON.stringify([p.schema,"simulated-perspective",p.item.match_id],null,2);
    check(p.state.source===await sha(new TextEncoder().encode(source)));
    const canonical=JSON.stringify(canon([p.schema,p.item,p.state]),null,2);
    check(p.case_id===await sha(new TextEncoder().encode(canonical)));
  }
  async function request(path,signal,body=null,pin=null) {
    const opts={signal,cache:"no-store",credentials:"omit",redirect:"error",referrerPolicy:"no-referrer"};
    if(body)Object.assign(opts,{method:"POST",body:JSON.stringify(body),headers:{"Content-Type":"application/json"}});
    const r=await fetch(root+path,opts);
    check(r.ok && r.headers.get("Content-Type")==="application/json; charset=utf-8");
    const bytes=await r.arrayBuffer(),hash=await sha(bytes);
    check(hash===r.headers.get("X-Review-SHA256") && (!pin||hash===pin));
    return {data:JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes)),ticket:r.headers.get("X-Review-Ticket")};
  }
  let supplement=null;
  async function attacks(s) {
    check(current===s&&s.step===3&&s.item.topic==="wave"&&s.o);
    supplement?.abort();
    const controller=supplement=new AbortController();
    const {data,ticket}=await request("attacks",controller.signal,{...s.req,case_id:s.p.case_id});
    check(!ticket&&current===s&&s.step===3&&supplement===controller);
    return MatchAttackView.create(data,s);
  }
  function clear() {
    supplement?.abort();supplement=null;
    ++serial; pending?.abort(); pending=null;
    current=null;
    $("panel").inert=false;
    $("practice").hidden=$("review").hidden=$("fault").hidden=true;
    $("retry").onclick=null;
    for (const name of ["map","legend","stats","panel","steps","expanded","seek","source","review",
      "times","question","step","hint","warning","side","hero","heading"]) $(name).replaceChildren();
    $("origin").hidden=true;
  }
  function busy(text) {
    pending=new AbortController();
    $("pending").textContent=text;
    $("pending").hidden=false;$("fault").hidden=true;
    $("next").disabled=$("skip").disabled=true;
    return pending.signal;
  }
  function ready() {
    $("pending").hidden=true;
    pending=null;$("next").disabled=$("skip").disabled=false;
  }
  function fail(retry) {
    clear();ready();
    $("warning").textContent="本次读取中断或依据校验失败。已清除作答，请从首看重新进入。";
    $("fault").hidden=false;
    $("retry").onclick=retry;
    view.focus($("retry"),$("fault"));
  }
  function menu() {
    const i=item;
    $("game").value=i.match_id;
    $("moment").value=i.index;
    $("heading").textContent="第 "+i.match_id+" 场　/　"+g.time(i.second)+"　/　"+g.topics[i.topic].title;
    for (const key of ["blind","picks","summary"]) {
      if(key===mode)$(key).setAttribute("aria-current","page");
      else $(key).removeAttribute("aria-current");
    }
    for (const n of document.querySelectorAll("aside [data-index]")) {
      if(+n.dataset.index===i.index && mode==="blind")n.setAttribute("aria-current","page");
      else n.removeAttribute("aria-current");
    }
  }
  function setup() {
    const matches=[...new Set(items.map(r=>r.match_id))];
    const option=(v,label)=>new Option(label,v);
    $("game").replaceChildren(...matches.map(m=>option(m,m+" · "+(at(m,0).team===2?"天辉":"夜魇"))));
    $("moment").replaceChildren();$("chapters").replaceChildren();$("other").replaceChildren();
    const captions=[];
    for (const r of items.filter(i=>i.match_id===matches[0] && !captions.includes(i.index))) {
      const n=r.index;
      if(captions.includes(n))continue;
      captions.push(n);
      const title=main(n)?g.topics[r.topic].title:n===3?"提前支援":"后期整波";
      const b=view.button("",()=>navigate(at(item.match_id,n)));
      b.dataset.index=n;
      const stamp=view.el("time",g.time(r.second));
      if(main(n))b.append(view.el("b",g.route.indexOf(n)+1,"node"),view.el("span",title),stamp);
      else b.append(stamp,view.el("span",title));
      $(main(n)?"chapters":"other").append(b);
      $("moment").add(option(n,g.time(r.second)+" · "+title));
    }
    for (const key of ["game","moment","blind","picks","summary"]) $(key).disabled=false;
  }
  function show(n,via=null,move=true) {
    if(pending||!current)return;
    const s=current;
    const next=following(s.item);
    supplement?.abort();supplement=null;
    view.draw(s,n,{
      show, attacks, go:(index,m=s.item.match_id)=>navigate(at(m,index,index===s.item.index?s.item.second:null)),
      nextLabel:()=>next.index===0?"重新从接线开始 →":"下一题 · "+g.topics[next.topic].title+" →"
    },via,move);
  }
  function link(i,post=false) {
    history.pushState({post},"",root+"?case="+i.selection_id);
  }
  async function navigate(i,post=false,push=true,move=true) {
    clear();
    item=i; mode="blind"; origin=post;
    if(push)link(i,post);
    menu();
    const generation=serial;
    const signal=busy("正在读取本方观察…");
    const req={tab,number:i.number,selection_id:i.selection_id,revision:generation};
    try {
      const {data:p,ticket}=await request("observation",signal,req);
      MatchChecks.practice(p,i,"observation");
      await identity(p);
      check(/^[a-f0-9]{64}$/.test(ticket));
      if(generation!==serial)return;
      current={p,a:null,o:null,req,ticket,item:i,step:0,furthest:0,topic:g.topics[i.topic],labels:guide,
        timed:MatchCoach.timing(p),guess:null,choices:[],times:{},reason:"",cursor:null,span:null};
      ready();
      const revisiting=seen.get(chapter(i));
      $("origin").hidden=!(post || revisiting);
      $("origin").textContent=post ? "来自赛后选例 · 已清空作答，从当时视角复习" :
        revisiting ? revisiting+" · 已清空作答，本次为复习" : "";
      $("blind").textContent=post || revisiting ? "自由复习" : "自由盲看";
      $("reset").textContent=post || revisiting ? "重新复习" : "重新盲看";
      $("practice").hidden=false;
      $("question").textContent=current.topic.question;
      $("times").replaceChildren(...group(i).map(sec=>{
        const b=view.button(g.time(sec.second),()=>navigate(sec));
        b.setAttribute("aria-pressed",String(sec.number===i.number));
        return b;
      }));
      show(0,null,move);
    } catch {
      if(generation===serial) fail(()=>navigate(i,post,false));
    }
  }
  async function advance(skip=false) {
    const s=current;
    if(!s||pending)return;
    const n=s.step+1;
    if (n===6)return navigate(following(item));
    if (n===2 && !s.a) {
      if (skip) { s.choices=[];s.guess=null;s.reason="";s.times={}; }
      else {
        if(!s.choices.length&&!s.guess)return;
        if(!s.choices.length){s.reason="";s.times={};}
        else for (const input of document.querySelectorAll("[data-estimate]"))
          if(!input.reportValidity())return;
      }
    }
    if(n!==2 && n!==3 || n===2&&s.a || n===3&&s.o)return show(n);
    const stage=n===2?"action":"outcome";
    const signal=busy(n===2?"校验操作…":"核对证据…");
    $("panel").inert=true;
    try {
      const body={...s.req,case_id:s.p.case_id,ticket:s.ticket};
      const {data,ticket}=await request(stage,signal,body);
      if(current!==s)return;
      MatchChecks.practice(data,s.item,stage,s.p,s.a);
      check(n===2 ? /^[a-f0-9]{64}$/.test(ticket) && ticket!==s.ticket : ticket===null);
      s[n===2?"a":"o"]=data;s.ticket=ticket;
      seen.set(chapter(s.item),"本题或相邻秒已揭晓");
      ready();$("panel").inert=false;
      show(n);
    } catch {
      if(current===s) {
        $("panel").inert=false;
        fail(()=>navigate(s.item,origin,false));
      }
    }
  }
  async function retrospective(summary=false) {
    const i=item;
    clear();mode=summary?"summary":"picks";menu();
    const generation=serial,signal=busy("正在核验本场赛后资料…");
    try {
      const purpose=summary?"post_game_summary":"post_game_highlights";
      const {data,ticket}=await request("highlights",signal,{purpose,selection_id:i.selection_id});
      check(!ticket);
      MatchChecks.review(data,i,items,summary);
      if(summary)await Promise.all(data.evidence.map(([p])=>identity(p)));
      if(serial!==generation)return;
      const ids=data.clips.map(c=>c.selection_id).join(",");
      if (revealedLists.has(i.match_id) && ids!==revealedLists.get(i.match_id)) {
        revealedLists.delete(i.match_id);
        throw Error("Inconsistent post-game selections");
      }
      revealedLists.set(i.match_id,ids);
      if(summary)for(const [p] of data.evidence)seen.set(chapter(p.item),"已查看本场总结");
      ready();
      view.retrospective(data,summary,items,row=>navigate(row,true));
    } catch {
      if(generation===serial) fail(()=>navigate(i,false,false));
    }
  }
  function restore(move=false) {
    const key=new URL(location.href).searchParams.get("case");
    const target=key===null ? items[0] : items.find(i=>i.selection_id===key);
    if(!target) {
      item=items[0];
      fail(()=>navigate(item));
      $("warning").textContent="这个练习地址与当前预排目录不符。可以从第一题开始。";
      return;
    }
    navigate(target,history.state?.post===true,false,move);
  }
  async function boot() {
    clear();
    const generation=serial,signal=busy("正在读取合成练习…");
    try {
      const [c,info]=await Promise.all([request("catalog.json",signal,null,catalogDigest),
        request("guide.json",signal,null,guideDigest)]);
      MatchChecks.catalog(c.data);
      check(!c.ticket && !info.ticket && info.data.length===13);
      if(generation!==serial)return;
      items=c.data.items;guide=info.data;setup();restore();
    } catch {if(serial===generation)fail(boot);}
  }
  $("game").onchange=()=>navigate(at(Number($("game").value),item.index));
  $("moment").onchange=()=>navigate(at(item.match_id,Number($("moment").value)));
  $("blind").onclick=()=>navigate(item);
  $("picks").onclick=()=>retrospective();
  $("summary").onclick=()=>retrospective(true);
  $("reset").onclick=()=>navigate(item,origin,false);
  $("next").onclick=()=>advance();
  $("skip").onclick=()=>advance(true);
  $("map-link").onclick=()=>view.focus($("field"));
  $("back").onclick=()=>view.focus($("coach"));
  window.addEventListener("popstate",()=>items.length?restore(true):boot());
  window.addEventListener("pagehide",()=>{revealedLists.clear();seen.clear();clear();});
  window.addEventListener("pageshow",e=>{if(e.persisted)boot();});
  window.addEventListener("resize",()=>{
    if(!current||pending)return;
    const c=current.cursor;
    MatchMap.render(current.p,c?.event,c?.at,c?.initial);
  });
  boot();
})();
