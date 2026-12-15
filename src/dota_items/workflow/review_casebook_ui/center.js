"use strict";

(() => {
  const $=id=>document.getElementById(id);
  const {el,time}=DecisionPanels;
  const {check,digest,catalog}=DecisionRecords;
  const {button,block}=CenterPanels;
  const continuous=location.pathname==="/continuous/";
  const root=continuous ? "/continuous/" : "/";
  document.querySelector('.practice-mode a[href="'+root+'"]').setAttribute("aria-current","page");
  const tab=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,"0")).join("");
  const sections={
    highlights:["本场重点","M12 2l3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1z"],
    opening:["开局与对线","M5 22V3m0 1c5-5 9 5 15 0v10c-7 4-9-5-15 0"],
    wave:["兵线与补刀","M2 6q5-5 10 0t10 0M2 12q5-5 10 0t10 0M2 18q5-5 10 0t10 0"],
    transition:["离线与转野","M6 20a3 3 0 1 0 0-6 3 3 0 1 0 0 6M18 10a3 3 0 1 0 0-6 3 3 0 1 0 0 6M6 14V8q0-3 4-3M18 10v6q0 3-4 3"],
    support:["发育与支援","M8 11a4 4 0 1 0 0-8 4 4 0 1 0 0 8M1 21v-3q0-4 7-4t7 4v3M15 4q8 3 0 7M18 14q5 1 5 7"],
    objective:["地图目标","M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 1v4m0 14v4M1 12h4m14 0h4"],
    summary:["本场总结","M4 21V3h12l4 4v14H4M8 10h8m-8 4h8m-8 4h5"]
  };
  const topics={
    opening:["第一波兵会在哪里相遇？","从出门时间、可见兵群与交汇方向开始。开局地图需要本机已核验的开发档案。",
      "带到过渡期","先找原兵群的位置。距离增大时，区分本人离开与兵群主动远离。"],
    wave:["补这一刀要付出多少？","先看目标剩余生命和普攻状态，再看敌人、退路与出手时机。正补变化无法独自证明某只兵的归属。",
      "带到过渡期","选择留线、控线或推线。揭晓后，核对补兵收入与承伤是否发生在同一短窗。"],
    support:["换区之前，谁能接应？","队友出现在地图上，仍需确认抵达时间、技能和资源竞争。支援与继续发育可以反复交替。",
      "带到过渡期","比较掩护、支援与换路的到场条件。队友改变方向时，再想一次。"],
    objective:["赶得上目标窗口吗？","只有预期时间不足以决定参战。先确认目标状态、双方人数、落点与兵线机会。",
      "带到过渡期","练习里可以选择争夺目标，核对到场条件。尚无独立的目标争夺结果模型。"]
  };
  const steps=["看局面","做判断","看操作","核结果","找依据","下一局"];
  const stepsText=["做出判断","确认选择，看操作","揭晓实际结果","复查判断依据","带到下一局","下一个时刻"];
  const hints=["只展示当时的观察。尚未读取操作和结果。","理由只在本页内存中，换例即清除。",
    "想一想代价，再继续揭晓。","实际结果不能说明其他走法会怎样。","选择和结果都没有对错分数。","下一片段将重新盲看。"];
  let items=[], library=null, state=null, revision=0, pending=null;
  const group=item=>items.filter(i=>i.match_id===item.match_id && i.player_slot===item.player_slot);
  const hero=item=>({6:"卓尔游侠",8:"主宰"})[item.hero_id] ?? "英雄 "+item.hero_id;
  function icon(d) {
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    const path=document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d",d);
    svg.append(path);
    return svg;
  }
  function focus(node,scroll=true) {
    node.focus({preventScroll:true});
    if (!scroll) return;
    const target=node===$("guide") && matchMedia("(min-width:816px)").matches ? $("progress") : node;
    target.scrollIntoView({behavior:"instant",block:"start"});
  }
  function centerActive(node) {
    const parent=node.parentElement;
    parent.scrollLeft+=node.getBoundingClientRect().left-parent.getBoundingClientRect().left-
        (parent.clientWidth-node.offsetWidth)/2;
  }
  function clear() {
    ++revision;
    pending?.abort();
    state=pending=null;
    $("session").hidden=$("overview").hidden=$("scene").hidden=$("fault").hidden=$("reset").hidden=true;
    $("retry").onclick=null;
    $("notice").hidden=true;
    $("decision-map").hidden=false;
    $("journey").hidden=$("selection-origin").hidden=true;
    for (const id of ["overview","progress","step-content","revealed","markers","facts","question","trace","context",
      "uncertain","premises","map-description","readiness","gear","view","hero","time","hp","mana","hits",
      "fault-text","hint","step-name","moments","go-step","history","sighting","notice","journey","selection-origin"]) $(id).replaceChildren();
    $("show-history").hidden=true;
    CenterPanels.showHistory(false);
    $("conditions").open=$("evidence").open=false;
  }
  function fail(message,fn,label="重试") {
    $("notice").hidden=true;
    $("fault").hidden=false;
    $("fault-text").textContent=message;
    $("retry").textContent=label;
    $("retry").onclick=fn;
    focus($("retry"),false);
    $("fault").scrollIntoView({block:"nearest"});
  }

  function showStep(n,move=true) {
    const s=state, panel=$("step-content");
    $("fault").hidden=true;
    $("retry").onclick=null;
    s.step=n;
    s.seen=Math.max(n,s.seen);
    $("observation").hidden=n!==0;
    panel.replaceChildren();
    $("revealed").replaceChildren();
    $("hint").textContent=hints[n];
    if (!n && s.action) $("hint").textContent="已揭晓过这段操作。点击“重新盲看”可清除本次选择。";
    if (n===2 && s.outcome) $("hint").textContent="已揭晓过结果，可以返回查看。";
    $("step-name").textContent="步骤 "+(n+1)+" / 6　"+steps[n];
    $("next").textContent=stepsText[n];
    if (n===5 && group(s.item).at(-1)===s.item) $("next").textContent="回到首个时刻";
    $("skip").hidden=n!==1 || !!s.action;
    $("skip").disabled=$("next").disabled=false;
    $("progress").replaceChildren(...steps.map((label,i)=>{
      const b=button(label,()=>{if (!pending && state===s) showStep(i);},"step");
      b.prepend(el("b",String(i+1)));
      if (i===n) b.setAttribute("aria-current","step");
      else if (i<=s.seen) b.classList.add("past");
      b.disabled=i>s.seen;
      return b;
    }));
    centerActive($("progress").children[n]);
    if (n) {
      [null,CenterPanels.choose,CenterPanels.actual,CenterPanels.result,
        CenterPanels.revision,CenterPanels.question][n](panel,s);
      if (n===1 && s.action) {
        for (const b of panel.querySelectorAll("button,textarea,input")) b.disabled=true;
        $("next").disabled=false;
        $("hint").textContent="已揭晓操作。如需重新选择，请重新盲看。";
      }
    }
    $("go-step").textContent=(n===0 ? $("question").textContent : steps[n])+" ↓";
    CenterTimeline.show(s,n);
    if (move) focus(!n && matchMedia("(max-width:815px)").matches ? $("map-card") : $("guide"));
  }

  async function request(url,method,data,controller) {
    const options={method,cache:"no-store",redirect:"error",signal:AbortSignal.any([
      controller.signal,AbortSignal.timeout(continuous ? 30000 : 10000)])};
    if (data) Object.assign(options,{headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    return fetch(root+url.slice(1),options);
  }
  async function readJSON(response) {
    // A payload checksum catches truncated or mismatched bytes. Selection,
    // layers and facts are still checked independently after parsing.
    const bytes=await response.arrayBuffer();
    const hash=await crypto.subtle.digest("SHA-256",bytes);
    const hex=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join("");
    check(hex===response.headers.get("X-Review-SHA256"));
    return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
  }
  async function loadStage(stage) {
    if (pending || !state) return;
    const s=state, {item}=s, start=stage==="observation";
    const controller=pending=new AbortController();
    const payload={tab,revision,number:item.number,selection_id:item.selection_id};
    if (!start) Object.assign(payload,{case_id:s.point.case_id,ticket:s.ticket});
    $("fault").hidden=true;
    $("next").disabled=$("skip").disabled=true;
    const locked=[...$("step-content").querySelectorAll("button,textarea,input")].filter(b=>!b.disabled);
    for (const b of locked) b.disabled=true;
    let restart=false;
    try {
      const res=await request("/"+stage,"POST",payload,controller);
      if (s!==state) return;
      restart=!start && (res.ok || res.status===409);
      check(res.ok);
      const data=await readJSON(res);
      if (s!==state) return;
      const ticket=res.headers.get("X-Review-Ticket");
      check(stage==="outcome" ? ticket===null : digest(ticket));
      CenterRecords.layer(data,stage,item,s.point,s.action,library.guide);
      if (s.origin?.evidence)
        check(CenterTrips.equal(data,s.origin.evidence[["observation","action","outcome"].indexOf(stage)]));
      s.ticket=ticket;
      if (start) {
        s.point=data;
        CenterPanels.observation(data);
        $("scene").hidden=false;
        showStep(0,false);
      } else {
        s[stage]=data;
        showStep(stage==="action" ? 2 : 3);
      }
    } catch {
      if (s!==state) return;
      if (start || restart) {
        clear();
        fail(start ? "此刻的观察未能核实。" : "回复与本局证据不符，未展示新内容。",
          ()=>visit(item,"transition",false,s.origin),start ? "重试" : "重新盲看");
      } else {
        showStep(s.step,false);
        fail("本机请求未完成，已保留当前步骤。",()=>loadStage(stage));
      }
    } finally {
      if (s===state) {
        pending=null;
        $("notice").hidden=true;
      }
    }
  }

  async function sift(summary) {
    if (!state || pending) return;
    const s=state, body={selection_id:s.item.selection_id,
      purpose:summary ? "post_game_summary" : "post_game_highlights"};
    const controller=pending=new AbortController();
    $("fault").hidden=true;
    const trigger=$("sift");
    trigger.disabled=true;
    trigger.textContent="正在核对本场记录…";
    try {
      const res=await request("/highlights","POST",body,controller);
      check(res.ok);
      const selection=await readJSON(res);
      if (state!==s) return;
      const checked=CenterRecords.highlights(selection,items,s.item,summary,library.guide);
      const area=el("div");
      CenterPanels.highlights(area,checked,summary,id=>{
        if (s===state) visit(items.find(i=>i.selection_id===id),"transition",true,{
          from:summary?"summary":"highlights",evidence:checked.clips.find(c=>c.selection_id===id).evidence});
      });
      $("overview").replaceChildren(area);
      focus($("practice"));
    } catch {
      if (state===s) fail("本场筛选未完成，没有采用其他场次的结果。",()=>sift(summary));
    } finally {
      if (s===state) {
        trigger.disabled=false;
        trigger.textContent=summary?"展开赛后总结":"按赛后证据筛重点";
        pending=null;
      }
    }
  }

  function overview(section) {
    const panel=$("overview");
    panel.hidden=false;
    if (Object.hasOwn(topics,section)) {
      const [title,info,label,body]=topics[section];
      const start=items.find(i=>i.selection_id===library.topics[state.item.match_id][section]);
      panel.append(block(title,info),block(label,body,"positive"),
        button("从 "+time(start.second)+" 练习 →",()=>visit(start,"transition"),"primary"));
      if (start!==state.item) panel.append(button("回到 "+time(state.item.second),()=>visit(state.item)));
      panel.append(el("p","主题练习使用预排时刻。其他阶段的机制问题可以在过渡期再次遇到。","note"));
    } else {
      const summary=section==="summary", first=group(state.item)[0];
      const b=button(summary ? "展开赛后总结" : "按赛后证据筛重点",()=>sift(summary),"primary");
      b.id="sift";
      panel.append(block(summary ? "准备好看本场结果了吗？" : "找出值得重看的一刻",
        summary ? "总结会读本场所有合成片段，并说明哪些结果已证实、还有哪些条件需要核对。":
          "这一步会读取本场所有合成时刻的操作和结果。每场最多选 5 段，证据少时可以少于 3 段。"),
        el("p","按事后证据选择会泄露哪些时刻值得关注，这种排序不能用于检验预测能力。","uncertain"),
        b,button("按时间从 "+time(first.second)+" 开始盲看",()=>visit(first,"transition")));
    }
    CenterPanels.archives(panel,library.archives);
  }

  function visit(item,section="transition",push=true,origin=null) {
    if (!origin && section==="transition" && state?.item===item) origin=state.origin;
    clear();
    const url=root+"?case="+item.selection_id+(origin ? "#post-"+origin.from : section==="transition" ? "" : "#"+section);
    if (push && location.search+location.hash!==url.slice(root.length)) history.pushState(null,"",url);
    else history.replaceState(null,"",url);
    state={item,section,origin,choice:null,reason:"",clearing:null,returning:null,seen:0,step:0};
    $("match").value=item.match_id;
    for (const b of $("sections").children) {
      if (b.value===section) {
        b.setAttribute("aria-current","page");
        centerActive(b);
      } else b.removeAttribute("aria-current");
    }
    $("section-caption").textContent="合成 "+item.match_id+"  /  "+hero(item)+"  /  10:00 – 14:59";
    $("section-title").textContent=sections[section][0];
    document.title=sections[section][0]+" · "+hero(item)+" · Dota 2 复盘中心";
    if (push) focus($("practice"));
    if (section!=="transition") return overview(section);
    $("notice").hidden=$("session").hidden=$("reset").hidden=false;
    $("notice").textContent="正在读取当时的局面…";
    if (origin) {
      $("selection-origin").hidden=false;
      $("selection-origin").textContent=(origin.from==="summary"?"来自本场总结":"来自本场重点")+
        " · 此片段已用赛后信息选取。可以重新练习，不能用于盲测。";
    }
    const moments=group(item);
    if (continuous) CenterTimeline.navigate(item,moments,i=>visit(i));
    else {
      $("moments").replaceChildren(...moments.map(i=>{
      const b=button(time(i.second),()=>visit(i),"moment");
      b.value=i.selection_id;
      if (item===i) b.setAttribute("aria-current","true");
      return b;
    }));
      centerActive($("moments").querySelector("[aria-current]"));
    }
    loadStage("observation");
  }

  function restore() {
    if (!items.length) return;
    const item=location.search ? items.find(i=>location.search==="?case="+i.selection_id) : items[0];
    const hash=location.hash.slice(1);
    const origin=["post-summary","post-highlights"].includes(hash) ? {from:hash.slice(5)} : null;
    const section=origin ? "transition" : hash || "transition";
    if (!item || !Object.hasOwn(sections,section)) {
      clear();
      fail("此书签未对应当前的合成案例。",()=>visit(items[0],"transition",false),"回到第一个时刻");
      return;
    }
    visit(item,section,false,origin);
  }

  async function start() {
    clear();
    const epoch=revision,controller=pending=new AbortController();
    $("notice").textContent="正在读取合成比赛…";
    $("notice").hidden=false;
    try {
      const read=async path=>{
        const response=await request(path,"GET",null,controller);
        check(response.ok);
        return readJSON(response);
      };
      const [schedule,resources]=await Promise.all([read("/catalog.json"),read("/library.json")]);
      if (epoch!==revision) return;
      items=catalog(schedule);
      library=CenterRecords.library(resources,items);
      const matches=[...new Set(items.map(i=>i.match_id))];
      $("match").replaceChildren(...matches.map(id=>{
        const first=items.find(i=>i.match_id===id);
        if (continuous) check(group(first).length===300 && group(first).every((r,i)=>r.second===600+i));
        check(group(first).length===items.filter(i=>i.match_id===id).length &&
          new Set(group(first).map(i=>i.second)).size===group(first).length &&
          group(first).every(i=>i.hero_id===first.hero_id && i.team===first.team));
        const option=el("option",id+" · "+hero(first));
        option.value=id;
        return option;
      }));
      $("match").disabled=false;
      $("sections").replaceChildren(...Object.entries(sections).map(([key,[name,path]])=>{
        const b=button(name,()=>visit(state?.item ?? items[0],key),"section-link");
        b.value=key;
        b.prepend(icon(path));
        return b;
      }));
      pending=null;
      restore();
    } catch {
      if (epoch===revision) {
        pending=null;
        items=[];
        fail("合成比赛目录无法核实。",start);
      }
    }
  }

  $("match").addEventListener("change",()=>visit(items.find(i=>String(i.match_id)===$("match").value),
    state?.section ?? "transition"));
  $("go-step").addEventListener("click",()=>focus($("guide")));
  $("go-map").addEventListener("click",()=>focus($("map-card")));
  $("show-history").addEventListener("click",()=>CenterPanels.showHistory(
    $("show-history").getAttribute("aria-pressed")!=="true"));
  for (const id of ["sections","moments","progress"]) $(id).addEventListener("keydown",event=>{
    if (id==="moments" && continuous) return;
    const buttons=[...$(id).querySelectorAll("button:enabled")];
    const i=buttons.indexOf(event.target);
    if (i<0 || event.altKey || event.ctrlKey || event.metaKey) return;
    const move={ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:buttons.length-1};
    if (Object.hasOwn(move,event.key)) {
      event.preventDefault();
      const next=buttons[(move[event.key]+buttons.length)%buttons.length];
      next.focus();
      centerActive(next);
    }
  });
  $("reset").addEventListener("click",()=>visit(state.item,"transition",false));
  $("next").addEventListener("click",()=>{
    if (!state || pending) return;
    if (state.step===1 && !state.action) {
      if (state.choice) loadStage("action");
    } else if (state.step===2 && !state.outcome) loadStage("outcome");
    else if (state.step===5) {
      const list=group(state.item);
      visit(list[(list.indexOf(state.item)+1)%list.length]);
    } else showStep(state.step+1);
  });
  $("skip").addEventListener("click",()=>{
    if (!state || pending || state.step!==1 || state.action) return;
    state.choice=null;
    state.reason="";
    state.clearing=state.returning=null;
    $("reason").value="";
    loadStage("action");
  });
  document.querySelector(".jump").addEventListener("click",e=>{e.preventDefault();focus($("practice"));});
  window.addEventListener("popstate",restore);
  window.addEventListener("pagehide",clear);
  window.addEventListener("pageshow",e=>{if(e.persisted)location.reload();});
  history.scrollRestoration="manual";
  start();
})();
