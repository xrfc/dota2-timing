"use strict";

// Navigation sees just the fixed schedule. The trace is mounted only after
// a reveal and deliberately rebuilt when returning to an earlier step.
const CenterTimeline=(()=>{
  const {el,time,eventName}=DecisionPanels;
  const $=id=>document.getElementById(id);
  function press(label,fn,style="trace-control") {
    return CenterPanels.button(label,fn,style);
  }
  function range(min,max,value,label) {
    const slider=el("input");
    slider.type="range";
    slider.min=min;
    slider.max=max;
    slider.value=value;
    slider.setAttribute("aria-label",label);
    return slider;
  }
  function navigate(item,options,go) {
    const menu=$("moments");
    menu.classList.add("scrub");
    const first=options[0].second, last=options.at(-1).second;
    const select=t=>go(options[t-first]);
    const prev=press("‹",()=>select(item.second-1)), next=press("›",()=>select(item.second+1));
    prev.disabled=item.second===first;
    next.disabled=item.second===last;
    prev.setAttribute("aria-label","前一秒");
    next.setAttribute("aria-label","后一秒");
    const rail=range(first,last,item.second,"预选决策时刻");
    const clock=el("output",time(item.second));
    const commit=press("定位",()=>select(rail.valueAsNumber),"seek");
    commit.disabled=true;
    const update=()=>{
      clock.textContent=time(rail.valueAsNumber);
      rail.setAttribute("aria-valuetext",clock.textContent);
      commit.disabled=rail.valueAsNumber===item.second;
    };
    rail.oninput=update;
    rail.onkeydown=e=>{ if (e.key==="Enter" && !commit.disabled) commit.click(); };
    const bar=el("div",undefined,"seek-bar");
    const minutes=el("div",undefined,"seek-minutes");
    for (let t=first;t<=last;t+=60) minutes.append(press(time(t),()=>select(t)));
    minutes.append(press(time(last),()=>select(last)));
    bar.append(rail,minutes);
    menu.replaceChildren(prev,clock,next,bar,commit);
    update();
  }

  function svg(name,attrs) {
    const n=document.createElementNS("http://www.w3.org/2000/svg",name);
    for (const [key,val] of Object.entries(attrs)) n.setAttribute(key,val);
    return n;
  }

  function plot(point,rows,index,units) {
    const row=rows[index], lane=point.practice.timeline?.lane;
    const chart=svg("svg",{viewBox:"0 0 600 246",role:"img",class:"journey-map",
      "aria-label":time(row.second)+(row.position?" 本人坐标 "+row.position.join("，"):" 本人位置未知")});
    chart.append(svg("rect",{width:600,height:246,fill:"#163432"}));
    for (let k=0;k<600;k+=26) {
      chart.append(svg("path",{d:"M"+k+" 0v246M0 "+k+"h600",stroke:"#29544e","stroke-width":.6,opacity:.55}));
    }
    const camps=[point.camp,...(point.practice.timeline?.camps??[])].filter(Boolean);
    const tower=point.practice.situation.tower;
    const focus=row.position??rows.slice(0,index).findLast(r=>r.position)?.position??
      rows.find(r=>r.position)?.position??lane;
    const near=p=>p && focus && Math.hypot(p[0]-focus[0],p[1]-focus[1])<2900;
    const bounds=rows.filter(r=>near(r.position)).map(r=>r.position);
    for (const p of [...camps.map(c=>c.center),lane,tower]) if (near(p)) bounds.push(p);
    if (!bounds.length) return chart;
    const axis=d=>bounds.map(p=>p[d]);
    const lo=d=>Math.min(...axis(d)), hi=d=>Math.max(...axis(d));
    const scale=Math.max(.153,Math.min(478/(hi(0)-lo(0)+360),140/(hi(1)-lo(1)+330),.27));
    // On the long walk from the fountain, pan before the selected hero can leave
    // the view. A distant landmark must not leave a floating label at the edge.
    const center=(d,margin)=>{
      const raw=(lo(d)+hi(d))/2;
      return Math.min(focus[d]+margin/scale,Math.max(focus[d]-margin/scale,raw));
    };
    const cx=center(0,258),cy=center(1,82);
    const map=([x,y])=>[300+(x-cx)*scale,126-(y-cy)*scale];
    const onScreen=p=>{
      if (!near(p)) return false;
      const [x,y]=map(p);
      return x>=15 && x<=585 && y>=14 && y<=226;
    };
    const circle=(xy,r,cls)=>{
      const [cx,cy]=map(xy);
      chart.append(svg("circle",{cx,cy,r,class:cls}));
    };
    const tag=(xy,label,offset,cls)=>{
      const [x,y]=map(xy);
      const text=svg("text",{x:Math.min(548,Math.max(52,x)),y:Math.min(233,Math.max(24,y+offset)),class:cls});
      text.textContent=label;
      chart.append(text);
    };
    if (onScreen(lane)) {
      circle(lane,500*scale,"lane-circle");
      tag(lane,"线区",500*scale+23,"lane-label");
    }
    if (onScreen(tower)) {
      const [x,y]=map(tower);
      chart.append(svg("path",{d:"M-11-13h5v5h4v-5h4v5h4v-5h5v11L6 3l2 9H-8L-6 3l-5-5Z",
        transform:"translate("+x+" "+y+")",class:"tower-symbol"}));
      tag(tower,"敌塔",36,"tower-label");
    }
    for (const c of camps) {
      if (!onScreen(c.center)) continue;
      circle(c.center,c.radius*scale,"camp-ring");
      tag(c.center,"营地 "+c.site,-c.radius*scale-9,"site-label");
    }
    rows.forEach((r,i)=>{
      if (i && r.connection==="continuous") {
        const [x1,y1]=map(rows[i-1].position), [x2,y2]=map(r.position);
        chart.append(svg("line",{x1,y1,x2,y2,class:i<=index?"past-route":"later-route"}));
      }
      if (r.position) circle(r.position,r.connection==="continuous"?2.5:5,"track-point");
    });
    for (const u of units??[]) {
      const team=u.target.team;
      const cls=u.target.kind==="hero"?(team===point.actor.player.observer_team?"friend":"opponent"):
        u.target.kind==="neutral"?"stock":"creep";
      circle(u.position,u.target.kind==="hero"?8:5,"map-unit "+cls);
    }
    if (row.position) {
      circle(row.position,17,"hero-ring");
      circle(row.position,8,"hero-dot");
    }
    return chart;
  }

  const hiddenKinds=new Set(["enemy_approaching","ally_approaching","health_decreased","approach_camp",
    "enemy_visibility_lost","move_away_from_wave","approach_wave"]);
  const short={attack_neutral:"攻击野怪",neutral_damage:"本人伤害",competing_damage:"其他玩家伤害",
    damage_received:"受到英雄伤害",camp_clear:"清营发生",camp_empty:"确认空营",lane_gold:"线兵收入",
    neutral_gold:"野怪收入",stationary:"原地停留",enemy_visible:"敌人露头",death:"死亡记录",
    position_lost:"位置中断",position_available:"重新定位",entity_changed:"实体更换",neutral_observed:"观察到野怪",
    respawn_observed:"复活后重新定位",dead_observed:"观察到死亡状态",displacement_jump:"位移不连续"};
  const label=e=>(short[e.kind]??eventName(e))+(e.amount==null?"":" · "+
    e.amount+(e.kind.endsWith("_gold")?" 金":" 点"));
  const tag=e=>["death","damage_received","displacement_jump","entity_changed","position_lost",
    "enemy_visible","competing_damage","dead_observed"].includes(e.kind)?"alert":
    ["lane_gold","neutral_gold","camp_clear","confirmed"].includes(e.kind)?"earned":"";
  // These are references to the action samples. They have no event-log receipt.
  function motionSamples(s,motion) {
    const label=motion.family==="advance"?"前压":"后撤";
    return [motion.first,motion.last].map((t,i)=>{
      const row=s.action.positions[t-s.point.actor.second];
      return {t,at:row.tick,name:label+(i?"终点":"起点"),motion,
        key:[s.point.case_id,"position",motion.family,row.second,row.tick].join("/")};
    });
  }
  function motionLinks(s,motion) {
    const links=el("div",undefined,"timing-links");
    for (const item of motionSamples(s,motion)) {
      const b=el("button",item.name+" "+time(item.t),"motion-link quiet");
      b.type="button";
      b.dataset.witness=item.key;
      b.dataset.witnessKind=motion.family;
      links.append(b);
    }
    return links;
  }
  function steps(s,after,rows) {
    const start=s.point.actor.second;
    const items=[{t:start,name:"决策时刻",key:s.point.case_id}];
    const witnesses=new Map(), all=[...s.action.events,...(after?.events??[])];
    const facts=after?.practice.facts;
    const changes=new Set(facts?.contest_pairs.map(p=>p.boundary));
    for (const e of after?.events??[]) {
      if (!e.kind.endsWith("_gold")) continue;
      const frame=CenterTrips.paymentIssue(e,after,facts)?.frame;
      const changed=CenterTrips.changedUnit(s.action,e.target,frame);
      if (changed) changes.add(changed.event_id);
    }
    for (const [i,trip] of (facts?.trips??[]).entries()) {
      const n=i+1;
      for (const ref of [trip.depart,trip.stop,...trip.contact,...trip.catch,...trip.overlap])
        if (ref) witnesses.set(ref,{n});
      for (const [j,v] of trip.visits.entries())
        for (const ref of [v.enter,v.exit,...v.approach,...v.events]) if (ref)
          witnesses.set(ref,{n,visit:j+1,site:v.site});
    }
    for (const e of all) {
      if (e.kind==="neutral_observed" && !changes.has(e.event_id)) continue;
      if (hiddenKinds.has(e.kind) ||
          e.end.second===start && e.source!=="event_log" && e.kind!=="camp_at_start" &&
          !changes.has(e.event_id)) continue;
      const bound=witnesses.get(e.event_id);
      const item={e,t:e.end.second,at:e.end.tick,name:label(e),key:e.event_id,...bound};
      items.push(item);
      if (e.kind==="camp_clear" && e.known.tick!==e.end.tick) items.push({
        ...item,t:e.known.second,at:e.known.tick,name:"清营可确认",confirmation:true});
      if (e.kind.endsWith("_gold") && e.received && e.received.tick!==e.end.tick) items.push({
        ...item,t:e.received.second,at:e.received.tick,name:"收到收款记录",confirmation:true});
    }
    if (after) for (const run of CenterRecords.towerMotions(s.point,s.action,after))
      items.push(...motionSamples(s,run));
    if (facts?.next_wave) {
      const wave=facts.next_wave;
      const n=facts.trips.findIndex(t=>t.catch.length || t.overlap.length)+1;
      items.push({t:wave.first,name:"下一波首次可见",n,units:wave.targets});
    }
    for (const r of after?.attack_income?.records??[]) {
      items.push({t:r.at.second,at:r.at.tick,key:"记录 "+r.id,raw:r,
        name:({damage:"伤害记录",death:"野怪死亡记录",credit:"归属记录",payment:"实际收款"})[r.kind]+
          (r.amount ? " · "+r.amount+(r.kind==="payment"?" 金":" 点"):"")});
    }
    return items.filter(r=>r.t<=rows.at(-1).second).sort((a,b)=>a.t-b.t || (a.at??0)-(b.at??0));
  }

  function proof(current,row,point) {
    const box=el("div",undefined,"witness");
    const e=current?.e,r=current?.raw;
    const title=current?.name??"逐秒位置";
    box.append(el("strong",time(row.second)+"　"+title));
    const position=row.position?"本秒起点（"+row.position.join("，")+"）":"本人位置未知";
    const who=e?.target??r?.target;
    const opponent=e?.contributor??r?.hero;
    const contributor=opponent?" · 来源或收款方 "+opponent.entity.join("/")+
      (opponent.team===point.actor.player.observer_team?"（本方）":"（敌方）"):"";
    const ref=who?" · 目标 "+who.entity.join("/"):"";
    box.append(el("p",position+(e?.site!=null?" · 营地 "+e.site:"")+ref+contributor,"note"));
    if (e || r) {
      const times=el("dl",undefined,"clocks");
      const stamp=(name,t)=>{
        const cell=el("div");
        cell.append(el("dt",name),el("dd",t?time(t.second):"未知"),el("small",t?.tick!=null?"tick "+t.tick:"缺时钟"));
        times.append(cell);
      };
      stamp("发生",e?.end);
      stamp("接收",e?.received??r?.at);
      stamp("最早可确认",e?.known);
      box.append(times);
      if (e?.end.tick===null) box.append(el("p","只能定位到采样秒，秒内时刻和先后未知。","note"));
      if (r) box.append(el("p","此处只标出记录时钟，不能据此倒推出实际发生时刻。","note"));
    }
    if (current?.motion) {
      const run=current.motion, d=row.second===run.first?run.start:run.end;
      box.append(el("p","本人 "+row.entity.join("/")+" · 距敌塔约 "+Number(d.toFixed(1))+
        " 单位 · 采样 tick "+row.tick+" · 网络 tick "+row.net_tick,"note"));
      box.append(el("p","这段位移到 "+time(run.last)+" 的位置采样才能核全。秒内路线未知。","note"));
    }
    if (current?.units) box.append(el("p","兵群实体 "+current.units.map(t=>t.join("/")).join("、"),"note"));
    if (current?.key) {
      const detail=el("details");
      detail.append(el("summary",current.motion?"查看位置采样标识":"查看原始证据标识"),el("code",current.key));
      if (r?.parent!=null) detail.append(el("p","上游编号 "+r.parent));
      if (e) detail.append(el("p","来源 "+e.source+" · 本人 "+(e.entity?.join("/")??"未知")+
        " · 记录序号 "+(e.ordinal??"未知")+" · 采样网络 tick "+(row.net_tick??"未知")));
      box.append(detail);
    }
    return box;
  }

  function link(label,e,confirmation=false) {
    if (!e) return el("span",label+" 未知","visit-unknown");
    const stamp=confirmation ? e.known : (e.end??e.at);
    const button=el("button",label+" "+time(stamp.second),"visit-link");
    button.type="button";
    button.dataset.witness=e.event_id??"记录 "+e.id;
    button.dataset.witnessKind=e.kind;
    if (confirmation) button.dataset.confirm="true";
    button.title="在时间线上核对"+label+"的依据";
    return button;
  }

  function visitSummary(s) {
    const facts=s.outcome.practice.facts,box=el("section",undefined,"visit-overview");
    const events=new Map([...s.action.events,...s.outcome.events].map(e=>[e.event_id,e]));
    if (!s.point.practice.timeline || !facts.trips.some(t=>t.visits.length)) return null;
    for (const [i,t] of facts.trips.entries()) {
      if (!t.visits.length) continue;
      const left=events.get(t.depart),stop=events.get(t.stop);
      const back=stop?.kind==="return_to_wave" && left;
      const row=el("div",undefined,"visit-title");
      row.append(el("strong","第 "+(i+1)+" 趟"),left?link("离线",left):el("span","起点已在途中"));
      if (back) row.append(link("回线",stop),el("span","用时 "+(stop.end.second-left.end.second)+" 秒"));
      else if (stop && ["death","dead_observed","position_lost","entity_changed","displacement_jump"].includes(stop.kind))
        row.append(link("中断",stop));
      else row.append(el("span","回线未核实"));
      box.append(row);
      for (const [j,v] of t.visits.entries()) {
        const enter=events.get(v.enter);
        const records=[...v.approach,...v.events].map(id=>events.get(id));
        const first=k=>records.find(e=>e.kind===k);
        const clear=first("camp_clear"),empty=first("camp_empty");
        const site=el("div",undefined,"visit-witnesses");
        const title="营 "+v.site+(t.visits.length>1?" · 第 "+(j+1)+" 站":"");
        site.append(el("strong",title),link(enter.kind==="camp_at_start"?"已在营内":"入营",enter));
        if (empty) site.append(link("看到空营",empty));
        if (!empty || first("attack_neutral") || first("neutral_damage") || first("neutral_gold")) {
          site.append(link("首攻",first("attack_neutral")),link("首次伤害",first("neutral_damage")),
            link("首笔实收",first("neutral_gold")));
        }
        if (!empty || clear) site.append(link("清营",clear));
        if (clear && clear.known.tick!==clear.end.tick) site.append(link("可确认",clear,true));
        if (t.catch.length && t.catch[1]===v.enter) site.append(link("接线实收",events.get(t.catch.at(-1))));
        box.append(site);
      }
    }
    box.append(el("p","点击时刻核对证据。未知表示这次访问缺少对应记录。","note"));
    return box;
  }
  function show(s,n) {
    const root=$("journey"),original=$("decision-map");
    root.replaceChildren();
    const after=n>=3?s.outcome:null;
    root.hidden=n<2 || (n===2 && !s.point.practice.timeline) || !(s.action?.source_present || after?.source_present);
    original.hidden=!root.hidden;
    if (root.hidden) return;
    const rows=after?.samples.length>=s.action.positions.length?after.samples:s.action.positions;
    const items=steps(s,after,rows);
    const first=rows[0].second,last=rows.at(-1).second;
    const top=el("div",undefined,"journey-top"),jump=el("div",undefined,"trace-bar");
    const title=el("h2",after?"行为与结果":"实际操作");
    const sub=el("p","决策 "+time(first)+" · 记录至 "+time(last),"kicker");
    const left=el("div");
    left.append(sub,title);
    const toggle=press("看原局面",()=>{
      original.hidden=!original.hidden;
      body.hidden=!original.hidden;
      toggle.textContent=original.hidden?"看原局面":"回到轨迹";
    });
    top.append(left,toggle);
    const body=el("div"), frame=el("div"), key=el("div"), clock=el("output");
    const timeline=el("ol",undefined,"trace-list");
    timeline.setAttribute("aria-label","按发生时间查看行为证据");
    const rail=range(first,last,first,"逐秒查看已揭晓的轨迹");
    const prev=press("‹",()=>choose(rail.valueAsNumber-1)),next=press("›",()=>choose(rail.valueAsNumber+1));
    prev.setAttribute("aria-label","前一秒轨迹");
    next.setAttribute("aria-label","后一秒轨迹");
    rail.oninput=()=>choose(rail.valueAsNumber);
    jump.append(prev,clock,rail,next);
    const buttons=new Map();
    const facts=after?.practice.facts;
    let selected=0;
    function choose(t,current=null) {
      if (t<first || t>last) return;
      rail.value=t;
      rail.setAttribute("aria-valuetext",time(t));
      prev.disabled=t===first;
      next.disabled=t===last;
      clock.textContent=time(t);
      const row=rows[t-first];
      const units=facts?.observations?.[t-first]?.units;
      frame.replaceChildren(plot(s.point,rows,t-first,units));
      current??=items.find(item=>item.t===t && (!selected || selected===item.n));
      key.replaceChildren(proof(current,row,s.point));
      for (const [item,b] of buttons) {
        if (item===current) b.setAttribute("aria-current","true");
        else b.removeAttribute("aria-current");
      }
    }
    const filters=el("div",undefined,"trip-filter");
    const links=new Map();
    function selectTrip(index) {
      selected=index;
      for (const [k,b] of links) b.setAttribute("aria-pressed",String(k===index));
      for (const [item,b] of buttons) b.parentElement.hidden=!!index && index!==item.n;
      const beginning=items.find(r=>!index || r.n===index);
      choose(beginning?.t??first,beginning);
      timeline.scrollTop=0;
    }
    if (facts?.trips.length) {
      for (const [i,trip] of [null,...facts.trips].entries()) {
        const b=press(!i?"全部":"第 "+i+" 趟"+(!trip.depart?" · 途中":""),
          ()=>selectTrip(i));
        links.set(i,b);
        filters.append(b);
      }
    }
    for (const item of items) {
      const li=el("li"),b=press("",()=>choose(item.t,item),"event-jump "+(item.e?tag(item.e):""));
      if (item.e) b.dataset.kind=item.e.kind;
      if (item.motion) b.dataset.kind=item.motion.family;
      const site=item.site??item.e?.site;
      const suffix=[item.n?"第 "+item.n+" 趟":"",site!=null?"营 "+site:"",item.visit>1?"第 "+item.visit+" 站":""].filter(Boolean);
      b.append(el("time",time(item.t)),el("span",item.name),el("small",suffix.join(" · ")));
      buttons.set(item,b);
      li.append(b);
      timeline.append(li);
    }
    const note=el("p","绿圈是本秒起点。实线为已走轨迹，虚线为后续位置，中断处不连线。"+
      (facts?.observations?"红色敌人、蓝色队友、金色野怪、浅色线兵。":"仅标出已揭晓的位置及地标。"),"trace-note");
    const go=press("回到"+(n===2?"操作":n===3?"结果":"练习")+" ↓",()=>$("go-step").click(),"compact-link trace-return");
    body.append(frame,jump,note,filters,timeline,key,go);
    root.append(top,body);
    for (const b of document.querySelectorAll(".visit-link,.motion-link")) {
      const target=items.find(item=>item.key===b.dataset.witness &&
        Boolean(item.confirmation)===(b.dataset.confirm==="true"));
      if (!target) {
        b.disabled=true;
        continue;
      }
      b.onclick=()=>{
        body.hidden=false;
        original.hidden=true;
        toggle.textContent="看原局面";
        selectTrip(target.n??0);
        choose(target.t,target);
        const control=buttons.get(target);
        control.focus({preventScroll:true});
        const bottom=control.getBoundingClientRect().bottom-timeline.getBoundingClientRect().top;
        timeline.scrollTop+=bottom-timeline.clientHeight/2-control.offsetHeight/2;
        root.scrollIntoView({block:"start",behavior:"instant"});
      };
    }
    selectTrip(0);
  }
  return {navigate,show,visitSummary,link,motionLinks};
})();
