// Shared by the explicit offline export and the fourth step of a live practice.
"use strict";
const MatchWaveView=(()=>{
  const {el,time,stamp,xy,unit,gold,kinds,sites,reasons,scene}=WaveScene;
  const stages={start:"起点",pull:"拉野",fight:"交战",crossing:"交汇",position:"站位",credit:"收款"};
  const states={yes:"已核实",no:"否",unknown:"未知",conflict:"冲突"};
  const btn=(label,run,cls)=>{
    const b=el("button",label,cls);
    b.type="button";b.onclick=run;
    return b;
  };
  function mark(b,value) {b.setAttribute("aria-pressed",String(Boolean(value)));}
  function evidence(view,w,stage,all) {
    const {item,state,events}=view;
    const selected=new Set([w.seal,...w.barriers]);
    if (stage==="pull"||stage==="fight") {
      for (const id of [...w.pull.refs,...w.fight.refs,...w.commands]) selected.add(id);
    } else if (stage!=="start") {
      for (const id of [...w.crossing.refs,...w.position.refs,...Object.keys(w.credit.reasons)]) selected.add(id);
    }
    const root=el("div",undefined,"wv-evidence");
    root.append(el("p","第 "+item.match_id+" 场 · 槽位 "+item.player_slot+" · 题位 "+item.index+
      " · 生命段 "+state.life+" · 本人 "+(state.actor?.join("/")||"未知")+" · 起点 "+time(item.second),"wv-note"));
    const known=events.filter(r=>r.index===item.index && r.known[1]<=state.clock[1]+w.step &&
      (r.life===state.life || w.barriers.includes(r.id)) && (all || selected.has(r.id)))
      .sort((a,b)=>a.occurred[1]-b.occurred[1]||a.id.localeCompare(b.id));
    if (stage==="start" || all) {
      root.append(el("p","起点步 "+state.clock[1]+" · 本人 "+xy(state.xy)+" · 固定前沿 "+(state.xy?xy(state.sites.front):"未知"),"wv-note"));
      for (const u of state.units.filter(u=>u.kind==="lane")) {
        const text=(u.team===item.team?"己方":"敌方")+" · 第 "+u.batch+" 批 · "+u.entity.join("/")+" · "+xy(u.xy);
        root.append(el("p",text,"wv-note"));
      }
    }
    for (const r of known) {
      const row=el("article");row.dataset.record=r.id;
      const parts=[kinds[r.kind]||r.kind,r.target&&unit(r),r.site&&(sites[r.site]||r.site),
        r.batch!==null?"第 "+r.batch+" 批":null,r.xy&&xy(r.xy),r.kind==="payment"?gold(r.value):
          r.value!==null?"读数 "+r.value:null];
      const title=el("b",parts.filter(Boolean).join(" · "));
      const note=el("small",r.id+" · 生命段 "+r.life);
      if (w.chain.refs.includes(r.id)) note.append(" · 用于本次串联");
      const moments=el("div",undefined,"wv-clocks");
      for (const [label,t] of [["发生",r.occurred],["接收",r.received],["确认",r.known]]) {
        const cell=el("div");
        cell.append(el("small",label),el("b",stamp(t)),el("small","步 "+t[1]+" · 包 "+t[2]));
        moments.append(cell);
      }
      row.append(title,note,moments);
      if (w.credit.reasons[r.id]) row.append(el("p",reasons[w.credit.reasons[r.id]],"wv-note"));
      root.append(row);
    }
    if (!known.length && stage!=="start") root.append(el("p","此刻还没有相关的已确认记录。","wv-note"));
    return root;
  }

  function create(view,initial=900,stage=null) {
    const root=el("section",undefined,"wv");
    root.setAttribute("aria-label","核对一整波");root.tabIndex=-1;
    const {item,state,events}=view;
    const head=el("div",undefined,"wv-head"), intro=el("div"), payout=el("div",undefined,"wv-payout");
    const lead=el("h2"), message=el("p",undefined,"wv-note"), amount=el("b");
    const banner=el("div","整波复盘　/　"+time(item.second)+"　·　"+(item.team===2?"天辉":"夜魇"),"wv-eyebrow");
    intro.append(banner,lead,message);
    payout.append(el("small","交汇敌兵收款"),amount);
    head.append(intro,payout);

    const stop=el("output"), notice=el("span",undefined,"wv-note");
    const range=el("input");
    range.type="range";range.min=0;range.max=900;range.step=1;range.setAttribute("aria-label","整波确认截止步");
    range.oninput=()=>seek(Number(range.value));
    const controls=el("div",undefined,"wv-controls"), ticks=el("div",undefined,"wv-ticks");
    const preset=el("div",undefined,"wv-presets");
    const clock=el("div",undefined,"wv-clock");clock.append(stop,notice);
    const steps=[...new Set([0,900,...events.filter(r=>r.index===item.index && r.kind!=="close" && r.life===state.life)
      .map(r=>r.known[1]-state.clock[1])])].sort((a,b)=>a-b);
    let current=initial, selected=stage, w, content, showAll=false;
    const prev=btn("‹",()=>seek(steps.filter(t=>t<current).at(-1)??0));
    const next=btn("›",()=>seek(steps.find(t=>t>current)??900));
    prev.title="上一条确认";next.title="下一条确认";
    prev.setAttribute("aria-label",prev.title);next.setAttribute("aria-label",next.title);
    ticks.append(prev,range,next);
    for (const t of [0,6,8,20,30]) {
      const b=btn(t?t+" 秒":"起点",()=>seek(t*30));
      b.dataset.cut=t;preset.append(b);
    }
    const micro=el("div",undefined,"wv-micro");
    const minus=btn("−1 步",()=>seek(current-1)), plus=btn("+1 步",()=>seek(current+1));
    micro.append(minus,plus);
    controls.append(clock,ticks,preset,micro);

    const body=el("div",undefined,"wv-body"), menu=el("div",undefined,"wv-stages");
    menu.setAttribute("role","group");menu.setAttribute("aria-label","按经过查证");
    const buttons=new Map(), panel=el("div",undefined,"wv-detail"), detail=el("div");
    const title=el("h3"), badge=el("span",undefined,"wv-badge");
    const heading=el("div",undefined,"wv-row");heading.append(title,badge);
    const raw=el("details",undefined,"wv-raw"), summary=el("summary","逐条查证");
    const ledgerByUnit=el("details",undefined,"wv-by-unit"), trails=el("div");
    ledgerByUnit.append(el("summary","按兵核对 · 从离线到下一批收款"),trails);
    ledgerByUnit.open=true;
    const toggle=btn("查看本题全部已确认记录",()=>{
      showAll=!showAll;
      toggle.textContent=showAll?"只看这一步的依据":"查看本题全部已确认记录";
      refreshEvidence();
    },"wv-toggle");
    const ledger=el("div");
    function refreshEvidence() {
      ledger.replaceChildren();
      if (raw.open) ledger.append(evidence(view,w,selected,showAll));
    }
    raw.ontoggle=refreshEvidence;
    raw.append(summary,toggle,ledger);
    panel.append(heading,detail);
    body.append(menu,panel);
    const batch=state.batch;
    for (const [k,label] of Object.entries(stages)) {
      if (k==="start" || k==="crossing") {
        menu.append(el("p",(k==="start"?"本批":"下一批")+(batch===null?"":" · "+(k==="start"?batch:batch+1)),"wv-group"));
      }
      const b=btn(undefined,()=>select(k),"wv-stage");
      b.dataset.phase=k;
      const name=el("b",label), when=el("time"), hint=el("span");
      b.append(name,hint,when);buttons.set(k,{b,when,hint});menu.append(b);
    }

    function status(k) {
      return k==="start"?(state.status==="alive"?"yes":"unknown"):w[k].status;
    }
    function select(k) {
      selected=k;
      for(const [name,{b}] of buttons) mark(b,k===name);
      title.textContent=({start:"起点能看到什么",pull:"哪些兵离开了线上",fight:"进营后打起来了吗",
        crossing:"下一批何时交汇",position:"本人离哪只兵近",credit:"钱来自哪只兵"})[k];
      badge.dataset.status=status(k);
      badge.textContent=states[status(k)];
      detail.replaceChildren(content.detail(k));
      summary.textContent="查"+stages[k]+"依据 · 发生、接收与确认";
      refreshEvidence();
    }
    function activeStage() {
      if (!current || w.chain.reason==="start") return "start";
      if (Object.keys(w.credit.reasons).length) return "credit";
      if (w.chain.reason==="credit" && w.position.here) return "credit";
      if (w.crossing.pairs.length) return "position";
      if (w.crossing.refs.length || current===900) return "crossing";
      if (w.fight.refs.length) return "fight";
      return "pull";
    }
    function seek(t,phase=null) {
      current=Math.max(0,Math.min(900,t));range.value=current;
      const secs=Math.floor(current/30), extra=current%30;
      w=MatchWave.analyze(view,current);
      content=scene(view,w);
      trails.replaceChildren(WaveScene.byUnit(view,w));
      const q=w.chain;
      root.dataset.step=current;root.dataset.reason=q.reason;
      stop.textContent="截止 "+time(item.second+secs)+(extra?" +"+extra+" 步":"");
      notice.textContent="+"+secs+" 秒"+(extra?" "+extra+" 步":"")+" · "+content.sealevidence;
      range.setAttribute("aria-valuetext",stop.textContent+"，"+notice.textContent);
      minus.disabled=prev.disabled=current===0;
      plus.disabled=next.disabled=current===900;
      for (const b of preset.children) mark(b,current===Number(b.dataset.cut)*30);
      lead.textContent=q.status==="conflict"?"记录有冲突 · "+stages[q.stage]:content.heading;
      message.textContent=content.description;
      if (!current && state.status==="alive") {
        lead.textContent="先看本批兵在哪里";
        message.textContent="确认起点能看见哪些兵，再向后查看已确认的记录。";
      }
      amount.textContent=gold(w.credit.amount);
      amount.dataset.status=w.credit.status;
      for (const [k,{b,when,hint}] of buttons) {
        hint.textContent=content.brief[k];
        b.dataset.status=status(k);
        when.textContent=content.times[k]||states[status(k)];
        b.setAttribute("aria-label",[stages[k],content.brief[k],when.textContent,
          k==="credit"?"按确认时间":"按发生时间"].join(" · "));
      }
      select(phase||activeStage());
    }
    const foot=el("p","点选各步查证。收款一栏标确认时刻，其余标发生时刻。每秒 30 步，箭头跳到前后一次确认。","wv-footer");
    root.append(head,controls,body,ledgerByUnit,raw,foot);
    seek(initial,stage);
    return root;
  }
  return {create};
})();
