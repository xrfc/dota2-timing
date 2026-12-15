"use strict";

const CenterPanels = (() => {
  const {el,time,showPoint,motion,action,outcome}=DecisionPanels;
  const $=id=>document.getElementById(id);
  const labels={risk:"风险提示",positive:"正面案例",result:"已见结果",question:"值得复查"};
  const lessons={
    survival:["生存压力","先看掉血发生在哪几秒。伤害记录和生命变化可能重合，不能相加。",
      "下一次走上前补刀时，假如技能还在冷却，哪一步要停下来等队友？"],
    costly_hit:["补刀与承伤","同一短窗里既有这只兵的收入，又有承伤。不能断定伤害全部由这刀引起。",
      "下一只残血兵出现时，能否等它再走近一点，少在对手面前停留？"],
    clear_and_catch:["清野后接上下一波","同一趟有对同目标的出手和实收，另有独立清营记录。返线后接到下一批兵，无法据此断定由本人清掉整营。",
      "下次进营前，先倒推最晚回程时间。清完还剩几秒可以接下一波？"],
    withdraw:["拉开距离后未见承伤","与敌塔的距离增加，前 8 秒记录完整，未见承伤或死亡。无法比较继续站在原地的后果。",
      "下一次前压前，先找出能撤到的第一个位置。到那里需要多久？"],
    contest:["野怪被争夺","本人出手的目标也有其他玩家的伤害或击杀归属记录。分开看本人伤害、致死来源、击杀者和收款人。",
      "下一发出手前，谁还能抢先打到这个目标？切换目标后，上一发是否已经结算？"],
    late_wave:["清野和接线撞在一起","清营时另一批兵已在原接线点出现，观察期间本人一直离得较远，20 秒内未见线兵收入。",
      "看到下一波快到时，营地还要打几秒？少打一只会改变接线时间吗？"],
    tower:["多人未露头时前压","决策时有多名敌人去向不明，随后向敌方一塔靠近。途中若有人露头，要重新判断。",
      "过河或走到塔前时，最近两名消失的敌人可能从哪条路接近？"],
    support:["辅助离开后继续前压","已记录辅助离开，随后仍向塔前移动。其他队友能否接应未知。",
      "辅助离线后，下一只兵还值得走到原来的位置补吗？"],
    no_replacement:["离线与收入空档","从决策时刻算起的 20 秒内，玩家曾离开线区，线兵和野怪收入都为零。其他收益及留线后果未知。",
      "离线前，下一处有资源的证据有多新？如果空营，你的第二个去处是什么？"],
    low_creep:["残血兵与正补","当时看见低血量兵。8 秒内正补和线兵金币都没有增加，能否打到还要看攻击和距离。",
      "普攻转好时，这只兵还在攻击范围内吗？对方来得及反补吗？"],
    changed:["条件发生变化","留线和营地都能看到资源，随后出现新的敌方位置。起初不能预知敌人会出现。",
      "敌人重新露头的第一秒，哪条原本可走的路线需要重查？"],
    movement:["位置与操作","位置变化可以核对。兵群移动、靠近营地和主动攻击需要不同证据。",
      "看到人与兵群拉开距离时，是谁在动？之后有没有实际攻击和收入？"]
  };
  const remarks={
    unconfirmed_attack:"进营后没有确认攻击",unlinked_shot:"有实收无法追到发次",
    no_neutral_damage:"出手后缺少逐只伤害记录",
    no_activity:"缺操作记录",no_outcome:"缺结果记录",outside_transition:"超出过渡期",truncated:"结果提前结束",
    missing_frame:"采样中断",unknown_life:"生存状态不明",missing_position:"位置不连续",entity_changed:"英雄实体换代",
    jump:"跳变原因未知",missing_hits:"正补变化未知",uncorroborated:"死亡缺少印证",conflict:"生死记录有冲突",
    incomplete_log:"死亡日志不全",partial_amounts:"部分收入或伤害不完整"
  };
  function button(text,fn,cls="quiet") {
    const b=el("button",text,cls);
    b.type="button";
    b.addEventListener("click",fn);
    return b;
  }
  function line(name,content,cls="") {
    const node=el("div",undefined,"fact-line "+cls);
    node.append(el("span",name),el("div",content));
    return node;
  }
  function block(title,body,cls="") {
    const n=el("section",undefined,"insight "+cls);
    n.append(el("h3",title),el("p",body));
    return n;
  }
  function landmark(xy,origin,kind,name) {
    if (!xy || !origin) return;
    const x=340+(xy[0]-origin[0])*.24, y=180-(xy[1]-origin[1])*.24;
    if (x<20 || x>660 || y<25 || y>333) return;
    const node=document.createElementNS("http://www.w3.org/2000/svg","g");
    node.setAttribute("transform","translate("+x+" "+y+")");
    node.setAttribute("class","landmark "+kind);
    const symbol=document.createElementNS(node.namespaceURI,"path");
    symbol.setAttribute("d",kind==="tower" ? "M-11-14h5v5h4v-5h4v5h4v-5h5v10L7 0l2 12H-9l2-12-4-4Z" :
      kind==="escape" ? "M-10 10V-6h18M1-13l7 7-7 7" : "M-6-5l6-6 6 6v9L0 11l-6-7Z");
    if (kind==="escape" && x<340) symbol.setAttribute("transform","rotate(180)");
    const t=document.createElementNS(node.namespaceURI,"text");
    t.textContent=name;
    t.setAttribute("y",kind==="tower" ? 35 : -22);
    node.append(symbol,t);
    $("markers").append(node);
  }
  function showHistory(visible) {
    $("show-history").setAttribute("aria-pressed",String(visible));
    $("show-history").textContent=visible ? "收起上次露头" : "在图上看上次露头";
    $("sighting").hidden=!visible;
    $("history").setAttribute("visibility",visible ? "visible" : "hidden");
    $("markers").setAttribute("opacity",visible ? ".5" : "1");
  }
  function sightings(o) {
    const a=o.actor;
    if (!a.position || !o.last_seen.length) return;
    const entries=[];
    for (const u of o.last_seen) {
      const x=340+(u.position[0]-a.position[0])*.24, y=180-(u.position[1]-a.position[1])*.24;
      if (x<24 || x>656 || y<18 || y>342) continue;
      const ns=$("map").namespaceURI;
      const g=document.createElementNS(ns,"g"), dot=document.createElementNS(ns,"circle");
      const label=document.createElementNS(ns,"text");
      g.setAttribute("transform","translate("+x+" "+y+")");
      dot.setAttribute("r",12);
      label.setAttribute("y",y>312 ? -20 : 34);
      label.textContent=(a.second-u.second)+"s";
      g.append(dot,label);
      $("history").append(g);
      entries.push(time(u.second)+" 曾在（"+u.position.join("，")+"）");
    }
    $("show-history").hidden=!entries.length;
    $("sighting").textContent="虚线为敌方上次露头，标出距今秒数。"+entries.join("、")+"。当前位置未知。";
  }
  function observation(o) {
    const a=o.actor, s=o.practice.situation;
    const role={assigned_carry:"合成赛前指定一号位",no_assignment:"经济角色未知，缺赛前分工",
      disputed_assignment:"经济角色未知，分工记录冲突"}[s.role];
    showPoint(o,role);
    $("view").textContent=(a.player.observer_team===2 ? "天辉" : "夜魇")+" · 槽位 "+a.player.player_slot+" · "+role;
    $("terrain").setAttribute("transform",a.player.observer_team===2 ? "rotate(0)" : "rotate(180 340 180)");
    document.querySelector(".scale").setAttribute("transform",a.player.observer_team===2 ?
      "translate(0 0)" : "translate(-488 0)");
    landmark(s.tower,a.position,"tower","敌方一塔");
    landmark(s.retreat,a.position,"escape","撤退参考");
    sightings(o);
    $("map-description").textContent+=" 塔与撤退参考点按局面标注，不能据此证明可通行。";
    $("gear").textContent=s.items ? "装备 · "+s.items.map(([,name])=>CenterRecords.gear[name]).join("、")+
      "　主动效果可用性未知" : "缺装备和可用效果的证据";
    const allies=o.units.filter(u=>u.target.kind==="hero" && u.target.team===a.player.observer_team);
    const near=allies.length && a.position ? Math.round(Math.min(...allies.map(u=>
      Math.hypot(u.position[0]-a.position[0],u.position[1]-a.position[1])))) : null;
    const support=s.support_departed!==null ? time(s.support_departed)+" 辅助离开，能否回来未知" :
      near!==null ? "最近可见队友约 "+near+" 单位，能否接应未知" : "没有可定位的队友，接应未知";
    const stock=s.camp_seen===null ? "只有营地位置，库存未知" : s.camp_seen===a.second ?
      "本方看到 "+o.candidate_actions[1].resource_entities.length+" 只，抵达时库存未知" :
      "上次见到野怪在 "+time(s.camp_seen)+"，当前库存未知";
    const eta=v=>v===null ? "未知" : "约 "+v+" 秒";
    $("context").replaceChildren(line("接应",support),line(o.camp?"营地 "+o.camp.site:"营地",stock),line("下波估计",eta(s.next_wave_eta)+
      "　·　刷新估计 "+eta(s.refresh_eta)));
    if (o.practice.timeline?.lane) {
      const here=a.position && [o.camp,...o.practice.timeline.camps].find(c=>
        Math.hypot(a.position[0]-c.center[0],a.position[1]-c.center[1])<=c.radius);
      $("context").append(line("位置参照",(here?"起点已在营地 "+here.site+" 内。":"")+
        "估时指营地 "+o.camp.site+"。离开或返回按固定线区半径 500 单位计。"));
      for (const c of o.practice.timeline.camps) {
        const count=o.units.filter(u=>u.target.kind==="neutral" &&
          Math.hypot(u.position[0]-c.center[0],u.position[1]-c.center[1])<=c.radius).length;
        $("trace").append(el("dt","营地 "+c.site),el("dd","中心（"+c.center.join("，")+"），半径 "+c.radius));
        if (count) $("context").append(line("营地 "+c.site,"可见 "+count+" 只，清理和抵达时间待核"));
      }
    }
    if (s.objective_eta!==null) $("context").append(line("目标窗口","演练预估还有 "+s.objective_eta+" 秒"));
    const note=s.flank ? "可能的侧翼入口在（"+s.flank.join("，")+"），敌人是否经过未知。" :
      "侧翼来路未确认。";
    const d=el("details"),list=el("div",undefined,"observed");
    d.append(el("summary","再看敌情、退路与时间依据"),list);
    list.append(el("p","只统计有位置记录的敌人。未覆盖完整敌方名单，其他人的状态未知。"));
    list.append(...o.last_seen.map(u=>el("p","敌方 "+u.target.entity.join("/")+" · "+time(u.second)+" 最后可定位，"+
      (a.second-u.second)+" 秒前在（"+u.position.join("，")+"）。")));
    const walk=a.position && s.retreat && s.speed ? "朝参考点直走约 "+
      o.practice.options.find(x=>x.code==="retreat").walk_seconds+" 秒，通路和安全性待核。" : "退路与耗时均未知。";
    list.append(el("p",note),el("p",a.position && s.tower ? "已登记一塔位置，距本人约 "+
      Math.round(Math.hypot(s.tower[0]-a.position[0],s.tower[1]-a.position[1]))+
      " 单位。射程、仇恨和存毁需另核。" : "一塔状态未知。"),
      el("p",walk),el("p",s.escape_slot===null ? "没有可核对的防身技能。" :
        "练习指定技能槽 "+s.escape_slot+" 为防身手段。资源就绪不保证一定能用或能脱身。"),
      el("p","下波与刷新来自合成时间估计，无法保证届时一定有资源。"));
    $("context").append(d);
    $("uncertain").textContent=s.support_departed!==null && a.second-s.support_departed<=12 ?
      "辅助刚离开。再向前走一步时，身后还有谁能赶到？" :
      o.last_seen.length>=2 ? "先找可能的侧翼来路，再比较清野时间与下一波兵。" : $("uncertain").textContent;
  }

  function optionCard(o) {
    const card=el("section",undefined,"tradeoffs");
    card.append(el("h3",o.label+"需要什么？"));
    const chips=el("div",undefined,"chips");
    const status={met:"已满足",unmet:"未满足",unknown:"未知"};
    for (const condition of o.needs) chips.append(el("span",
      CenterRecords.names[condition.code]+" · "+status[condition.status],condition.status));
    card.append(chips,line("时间",o.timing+(o.walk_seconds===null ? "，确切秒数未知" :
      "。按当前速度直线约 "+o.walk_seconds+" 秒，不含绕行、战斗和停顿")),
      line("可能收益",o.benefit),line("风险",o.risk),line("机会成本",o.cost),line("改判条件",o.reconsider));
    return card;
  }

  // A player's own planning exercise. No route probability, actual result or
  // value for a different action is used in this calculation.
  function balance(eta,walk,clearing,returning) {
    const remaining=eta-walk-clearing-returning;
    if (!Number.isFinite(remaining)) return "输入的时长超出计算范围。";
    return Math.abs(remaining)<.05 ? "按假设时间刚好用完，没有余量。" :
      (remaining>0 ? "按假设还剩约 " : "按假设会超出约 ")+Math.abs(remaining).toFixed(1)+" 秒。";
  }
  function timingPractice(state,option) {
    const eta=state.point.practice.situation.next_wave_eta,walk=option.walk_seconds;
    if (eta===null || walk===null)
      return el("p","缺少下波时间或行程依据，暂时算不出回线余量。","note");
    const card=el("section",undefined,"budget"), fields=el("div");
    const feedback=el("output");
    feedback.id="budget-result";
    const update=()=>{
      const values=[state.clearing,state.returning];
      if (values.some(n=>n===null)) {
        feedback.textContent="填完两项，再看还剩多少时间。";
        return;
      }
      feedback.textContent=balance(eta,walk,...values);
    };
    for (const [key,name] of [["clearing","清野要几秒"],["returning","回程要几秒"]]) {
      const b=el("input"), label=el("label",name);
      b.id=key;
      b.type="number";
      b.inputMode="decimal";
      b.min="0";
      b.step="any";
      b.placeholder="待估";
      b.autocomplete="off";
      b.value=state[key] ?? "";
      b.addEventListener("input",()=>{
        state[key]=b.validity.valid && Number.isFinite(b.valueAsNumber) ? b.valueAsNumber : null;
        update();
      });
      label.append(b);
      fields.append(label);
    }
    card.append(el("h3","赶得上下波吗？（选填）"),
      el("p","目标营地 "+state.point.camp.site+"。下波估计 "+eta+" 秒，先扣直走进营的 "+walk+" 秒。","note"),
      fields,feedback,el("p","只做时间估算。绕路、交战和下一批兵能否补到都要另查。","note"));
    update();
    return card;
  }

  function choose(panel,state) {
    panel.append(el("h2","此刻你会怎么做？"));
    const options=el("div",undefined,"action-grid"), detail=el("div");
    const setChoice=option=>{
      state.choice=option;
      for (const b of options.querySelectorAll("button")) b.setAttribute("aria-pressed",String(b.value===option?.code));
      detail.replaceChildren(...(option ? [optionCard(option)] : []));
      if (["enter","clear"].includes(option?.code)) detail.append(timingPractice(state,option));
      $("next").disabled=!option;
    };
    for (const [label,codes] of [
      ["兵线处理",["last_hit","hold","push"]],
      ["发育转移",["enter","clear","return","rotate"]],
      ["生存撤退",["retreat","base"]],
      ["对抗支援",["trade","cover","assist"]],
      ["地图目标",["objective"]]
    ]) {
      const group=el("div",undefined,"choice-set");
      group.setAttribute("role","group");
      group.setAttribute("aria-label",label);
      const buttons=el("div");
      group.append(el("span",label),buttons);
      for (const code of codes) {
        const option=state.point.practice.options.find(o=>o.code===code);
        const b=button(option.label,()=>setChoice(option),"action-option");
        b.value=option.code;
        buttons.append(b);
      }
      options.append(group);
    }
    const box=el("textarea"),label=el("label","你的理由（选填）");
    box.id="reason";
    box.rows=2;
    box.maxLength=240;
    box.autocomplete="off";
    box.spellcheck=false;
    box.placeholder="我会先确认……如果……就改判";
    box.value=state.reason;
    box.addEventListener("input",()=>{state.reason=box.value;});
    label.htmlFor=box.id;
    panel.append(options,detail,label,box);
    setChoice(state.choice);
  }

  function answer(state) {
    return block(state.choice ? "你的选择 · "+state.choice.label : "已跳过判断",
      state.reason || "没有记录理由。实际操作只能说明发生了什么，不能确定当时的意图。","answer");
  }

  function compareAction(state) {
    const {choice,action}=state;
    if (!choice || !action.source_present) return;
    const first=(...kinds)=>action.events.find(e=>kinds.includes(e.kind));
    const lane=first("attack_lane_creep","leave_wave_area","wave_moved_out");
    const clash=first("attack_hero","cast");
    if (["enter","clear"].includes(choice.code) && state.point.camp) {
      const target=CenterTrips.targetVisit(state.point,action);
      const entry=action.events.find(e=>e.event_id===target.entry);
      const label="营地 "+target.site+" · ";
      if (!entry) return label+(target.status==="interrupted" ?
        "观察中断，无法确定首次访问。" : "在这段操作中未确认进入，其他营地另看。");
      const trip=DecisionTrips.replay([...action.events].sort(DecisionTrips.byTime))[target.trip-1];
      const visit=trip.visits[target.visit-1];
      const shot=action.events.find(e=>e.kind==="attack_neutral" && visit.events.includes(e.event_id));
      return label+(target.status==="inside"?"起点已在营内，入营时间未知":time(entry.end.second)+" 进入范围")+
        (shot?"。"+time(shot.end.second)+" 在该站出手，伤害和实收待核。":"。这次访问尚未核到在营内出手。");
    }
    const marked={
      last_hit:lane,hold:lane,push:lane,trade:clash,assist:clash,cover:clash,
      return:first("return_to_wave"),
      retreat:first("leave_wave_area"),rotate:first("leave_wave_area"),base:first("leave_wave_area")
    }[choice.code];
    const evidence={
      attack_lane_creep:"攻击线兵，补到与否要看收入和目标记录",
      leave_wave_area:"离开"+(marked?.source==="lane"?"固定线区":"原兵群附近")+"，目的地和意图还要核对",
      wave_moved_out:"兵群主动远离，不能据此推断玩家放弃兵线",
      attack_hero:"攻击敌方英雄，换血和掩护都可能出现这种操作",
      cast:"有施法记录，技能目标与用途未知",
      enter_camp_area:"进入营地范围，不能据此证明清野",
      attack_neutral:"有野怪攻击记录，伤害和入账仍需独立核对",
      return_to_wave:"回到"+(marked?.source==="lane"?"固定线区":"原兵群附近")+"，还需核对后来出现的兵"
    };
    return marked ? time(marked.end.second)+" "+evidence[marked.kind]+"。" :
      "这段操作里没有足够证据核对「"+choice.label+"」，不能由此断定玩家没有尝试。";
  }

  function actual(panel,state) {
    const a=state.action,node=action(a,state.point);
    panel.append(el("h2","这名玩家做了什么？"),answer(state));
    if (a.source_present) {
      panel.append(node.querySelector(".phases"),...node.querySelectorAll(".action-limit"));
      const comparison=compareAction(state);
      if (comparison) panel.append(el("p",comparison,"comparison"));
      if (!comparison && a.events.some(e=>e.kind==="wave_moved_out"))
        panel.append(el("p","兵群主动远离，不能把距离增大算成玩家决定离线。","note"));
      if (a.events.some(e=>e.kind==="cast"))
        panel.append(el("p","看到了施法记录，具体技能尚未确认。","note"));
      if (a.events.some(e=>e.kind==="ally_approaching"))
        panel.append(el("p","队友与本人距离缩短，支援意图和能否赶到未知。","note"));
      const inside=a.events.find(e=>e.kind==="camp_at_start");
      if (inside)
        panel.append(el("p","起点已在营地 "+inside.site+" 内，无法回推出发或首次进营时刻。","note"));
      else if (a.events.some(e=>e.kind==="approach_camp") && !a.events.some(e=>e.kind==="enter_camp_area"))
        panel.append(el("p","只观察到和营地的距离缩短。没有进营证据，打野意图未知。","note"));
      if (!state.point.practice.timeline) panel.append(motion(a.positions));
    } else panel.append(el("p","操作来源缺失，不能从结果反推操作。","uncertain"));
    node.querySelector("h2").textContent="操作时间线与来源";
    $("revealed").append(node);
  }

  function money(v) {
    return v.value===null ? "未知" : (v.complete ? "" : "至少 ")+v.value+" 金";
  }
  function timingWitnesses(state) {
    const f=state.outcome.practice.facts;
    const events=new Map([...state.action.events,...state.outcome.events].map(r=>[r.event_id,r]));
    const target=f.camp_timing;
    const entry=events.get(target.entry),clear=events.get(target.clear),back=events.get(target.back);
    const location=target.entry?"第 "+target.trip+" 趟 · 第 "+target.visit+" 站":
      target.status==="interrupted"?"观察中断，首次访问未知":"未核到访问";
    return {
      label:target.site==null?"没有可核对的目标营地":"目标营地 "+target.site+" · "+location,
      entry,clear,back,
      entered:target.status==="entered"?entry.end.second:null,
      confirmed:clear?.known.second,
      returned:back?.end.second,
      multiple:f.trips.reduce((n,t)=>n+t.visits.length,0)>1
    };
  }
  function shotLabel(shot) {
    return (shot.site==null?"":"营地 "+shot.site+" · ")+"野怪 "+shot.target.entity.join("/");
  }
  function contestLabel(action,result) {
    const id=result.practice.facts.contest_shots[0];
    const shot=action.events.find(e=>e.event_id===id);
    return shotLabel(shot)+" · "+time(shot.end.second)+" 本人出手";
  }
  const approx=d=>Number(d.toFixed(1));
  function motionText(run) {
    const forward=run.family==="advance";
    return time(run.first)+" – "+time(run.last)+(forward?" 连续前压":" 连续后撤")+
      " · 距敌塔约 "+approx(run.start)+" → "+approx(run.end)+" 单位，"+
      (forward?"缩短":"增加")+"约 "+approx(run.change)+" 单位。";
  }
  function showMotions(panel,state) {
    for (const run of CenterRecords.towerMotions(state.point,state.action,state.outcome)) {
      const box=el("section",undefined,"motion-proof");
      box.append(el("p",motionText(run)),CenterTimeline.motionLinks(state,run),
        el("p",run.family==="advance"?
          "同一段内至少靠近 150 单位，终点距塔不超过 850。":
          "这段从距塔 850 单位以内开始，连续拉开至少 500 单位。","note"));
      panel.append(box);
    }
  }
  function result(panel,state) {
    const o=state.outcome, f=o.practice.facts;
    const timing=timingWitnesses(state);
    const node=outcome(o,state.point,state.action,state.choice?.label,false);
    const visit=CenterTimeline.visitSummary(state),sequence=node.querySelector(".joined-sequence");
    panel.append(el("h2","随后发生了什么？"));
    if (visit) {
      panel.append(visit);
      const full=el("details");
      full.append(el("summary","展开完整的阶段顺序"),sequence);
      panel.append(full);
    } else panel.append(sequence);
    node.querySelector("h2").textContent="逐窗核对结果与实收";
    if (o.source_present) {
      const end=o.windows.findLast(w=>w.end===w.last_sample) || o.windows[0];
      const a=end.amounts;
      panel.append(line(end.span+" 秒窗",time(end.start)+" – "+time(end.end)+
        (end.observation_complete ? "" : " · 采样不全")),
        line("补兵收入","线兵 "+money(a.lane_gold)+" · 野怪 "+money(a.neutral_gold)),
        line("正补变化",end.last_hit_delta===null ? "未知" : "+"+end.last_hit_delta),
        line("承受伤害",a.damage_received.value===null ? "未知" :
          (a.damage_received.complete ? "" : "至少 ")+a.damage_received.value+" 点 · 来自敌方英雄"));
      const limits=o.practice.thresholds;
      const hurt=limits.received_300;
      if (!hurt.complete && hurt.value!==null && o.windows[0].continuous_positions) {
        panel.append(line("前 6 秒承伤","至少 "+hurt.value+" 点。"+
          (hurt.status==="yes"?"已达到 300 点，完整数额未知。":
          limits.received_200.status==="yes"?"已达到 200 点，能否达到 300 点未知。":"记录不全，无法排除更多承伤。")));
      }
      if (limits.zero_hits.value===null && o.windows[1].continuous_positions) {
        panel.append(line("前 8 秒正补",limits.zero_hits.status==="no"?
          "中途已经增加，首尾读数不全，总变化未知。":"首尾读数不全，正补变化未知。"));
      } else if (limits.zero_hits.status==="yes" && !limits.zero_hits.complete) {
        panel.append(line("前 8 秒正补","同一英雄首尾计数相同。按本练习的累计计数约定，正补未增加，中间有读数缺失。"));
      }
      if (o.attack_income) {
        const paid=o.attack_income.windows.find(w=>w.span===end.span);
        panel.append(line("逐只核对",paid.confirmed_gold===null ? "缺少独立实收证据" :
          "已核 "+paid.confirmed_gold+" 金，"+(paid.linked_gold===null ? "发次待核" : paid.linked_gold+" 金可追到发次")));
        if (o.practice.unknown.includes("unlinked_shot"))
          panel.append(el("p","有实收未能归到具体出手。下方可逐只核对野怪的伤害、击杀者和收款。","note"));
      }
      if (f.neutral_damage!==null) panel.append(line("本人伤害","逐只记录至少 "+f.neutral_damage+" 点野怪伤害"));
      for (const e of o.events.filter(e=>e.kind.endsWith("_gold"))) {
        const issue=CenterTrips.paymentIssue(e,o,f);
        if (!issue || issue.rows[0]!==e) continue;
        const neutral=e.kind==="neutral_gold";
        const label=(neutral?"野怪 ":"线兵 ")+e.target.entity.join("/");
        const note=issue.frame ? time(issue.frame.second)+" 观察到同索引另一代" :
          "同一目标出现 "+issue.rows.length+" 笔收款";
        const box=el("section",undefined,"payment-proof insight");
        const links=el("div",undefined,"timing-links");
        const changed=CenterTrips.changedUnit(state.action,e.target,issue.frame);
        if (changed) links.append(CenterTimeline.link("目标换代",changed));
        for (const r of issue.rows) links.append(CenterTimeline.link(r.amount+" 金",r));
        const ref=f.trips.find(t=>t.catch.length)?.catch[neutral?3:6];
        const verified=o.events.find(r=>r.event_id===ref);
        if (verified) links.append(CenterTimeline.link("另一个可核目标",verified));
        box.append(el("strong",label),el("p",note+"。保留分类金额，不能据此核实该目标的实收。","note"),links);
        panel.append(box);
      }
      if (f.contest_pairs.length) panel.append(el("p",
        "按两条记录的整秒标签配对，最多相差 6 格。不能据此断定实际经过时间不超过 6 秒。","note"));
      for (const pair of f.contest_pairs) {
        const shot=state.action.events.find(e=>e.event_id===pair.shot);
        const rival=o.events.find(e=>e.event_id===pair.rival)??o.attack_income?.records.find(r=>r.id===pair.rival);
        const box=el("section",undefined,"contest-proof");
        const tie=rival.end?.tick===shot.end.tick;
        const boundary=pair.boundary && [...state.action.events,...o.events].find(e=>e.event_id===pair.boundary);
        const reason=({position_lost:"位置中断",entity_changed:"实体换代",neutral_observed:"目标换代",leave_camp_area:"离营",
          enter_wave_area:"进入线区",return_to_wave:"回线"})[boundary?.kind]??"观察中断";
        const note=pair.joined?"可核为同一次争夺。":reason+"，不能确认同一次争夺。";
        const links=el("div",undefined,"timing-links");
        links.append(CenterTimeline.link("本人出手",shot));
        if (boundary) links.append(CenterTimeline.link(reason,boundary));
        links.append(CenterTimeline.link("他人"+(rival.kind==="credit"?"归属":"伤害")+(rival.at?"记录":""),rival));
        box.append(el("strong",shotLabel(shot)),links,el("p",note+
          (tie?"两件事同刻，先后未知。":rival.at?"对方只有记录时钟，实际发生先后未知。":""),"note"));
        panel.append(box);
      }
      if (f.camp_entered!==null || f.attack_observed!==null || timing.entry) {
        if (f.neutral_damage===null && f.attack_observed!==null)
          panel.append(line("命中证据","有出手记录，缺少逐只伤害证据"));
        panel.append(line("撤离条件",timing.label+"。"+(timing.confirmed==null ?
          "目标营清空未确认" : time(timing.confirmed)+" 确认清营")+"，能否安全撤出未知。"));
      }
      if (f.next_wave) panel.append(line("后续兵群",time(f.next_wave.first)+" 可见，"+
        (f.next_wave.credited ? "有这批兵的实收" : f.next_wave.close===false ?
          "观察期间本人未靠近" : "能否补到未核实")));
      if (f.next_wave && !timing.multiple && timing.confirmed!=null && f.next_wave.close!==null) {
        const delta=f.next_wave.first-timing.confirmed;
        panel.append(line("对照时刻",delta ? "清营记录比后续兵群首次可见"+
          (delta>0 ? "早 " : "晚 ")+Math.abs(delta)+" 秒" : "清营记录和后续兵群同秒出现"));
      }
      if (f.wave_contacts.length) {
        const details=el("details");
        details.append(el("summary","逐秒核对后续兵群与玩家距离"));
        for (const r of f.wave_contacts) {
          const a=o.samples[r.second-state.point.actor.second];
          const distances=r.units.map(u=>u.target.entity.join("/")+" · "+
            (a.position ? "约 "+Math.round(Math.hypot(u.position[0]-a.position[0],u.position[1]-a.position[1]))+" 单位" :
              "本人位置未知"));
          details.append(line(time(r.second),distances.join("，")));
        }
        details.append(el("p","按兵的实体索引和序列号区分。练习用 500 单位标记“附近”，不能据此判定能补到。","note"));
        node.append(details);
      }
      if (f.fountain_after_death!==null) panel.append(line("重新出现",
        time(f.fountain_after_death)+" 在本方泉水区域重新定位，死亡期间不连线"));
      if (f.other_area!==null) panel.append(line("换区",time(f.other_area)+" 连续移动至另一处可见兵群，发育意图未知"));
      if (f.next_wave && f.next_wave.close===null) panel.append(line("接线距离","证据不连续，全程距离未知"));
      if (end.first_confirmed_death) panel.append(line("死亡事件",time(end.first_confirmed_death.second)+" 状态与日志相互印证"));
      if (o.windows.some(w=>w.missing.includes("jump"))) panel.append(line("坐标跳变","原因未知，不能判定为传送"));
      panel.append(el("p","下方可逐窗核对 6、8、20、30 秒的证据。重叠窗口不能相加。","note"));
    } else panel.append(el("p","结果记录缺失，金币、正补与生死均未知。","uncertain"));
    if (f.tower) panel.append(line("距敌塔概览","起点约 "+approx(f.tower.start)+" → 最近约 "+
      approx(f.tower.closest)+" → 末点约 "+approx(f.tower.end)+" 单位（最多 4 秒，可含停顿和折返）"));
    showMotions(panel,state);
    $("revealed").append(node);
  }

  function compareTiming(state) {
    const {point,choice,clearing,returning}=state;
    const f=state.outcome.practice.facts, eta=point.practice.situation.next_wave_eta;
    const timing=timingWitnesses(state);
    const walk=choice.walk_seconds, clear=walk+clearing;
    const note=block("你当时的估时","清野 "+clearing+" 秒，回程 "+returning+" 秒。"+
      balance(eta,walk,clearing,returning),"timing-evidence");
    // Separate offsets from the same origin. Never subtract records across
    // episodes or impute a return from a later sighting or receipt.
    if (!timing.entry && !f.next_wave) {
      note.append(el("p",timing.label+"，没有相应的时刻可供比较。","note"));
      return note;
    }
    const table=el("table",undefined,"timing-check");
    table.createCaption().textContent=timing.label+" · 从 "+time(point.actor.second)+" 起经过的秒数";
    const head=table.createTHead().insertRow();
    for (const title of ["观察点","当时估计","事后记录"]) head.append(el("th",title));
    const body=table.createTBody();
    for (const [name,estimate,at] of [
      ["进入营地",walk,timing.entered],
      ["确认清营",clear,timing.confirmed],
      ["清后回线",clear+returning,timing.returned],
      ["后续兵群",eta,f.next_wave?.first]
    ]) {
      const row=body.insertRow(), header=el("th",name);
      header.scope="row";
      row.append(header,el("td",Number.isFinite(estimate) ? estimate.toFixed(1) : "超出范围"),
        el("td",at==null ? "未确认" : String(at-point.actor.second),at==null?"unknown":""));
    }
    note.append(table);
    const stamp=t=>time(t.second)+"（tick "+t.tick+"）";
    const clocks=[];
    if (timing.entry) clocks.push(timing.entered==null ? "起点已在营内，入营时间未知" :
      "入营按位置采样 "+stamp(timing.entry.end));
    if (timing.clear) clocks.push("清营发生 "+stamp(timing.clear.end)+"，表中用确认时刻 "+stamp(timing.clear.known));
    if (timing.back) clocks.push("返线按位置采样 "+stamp(timing.back.end));
    if (clocks.length) {
      const links=el("div",undefined,"timing-links");
      links.append(CenterTimeline.link(timing.entered==null?"已在营内":"入营",timing.entry));
      if (timing.clear) links.append(CenterTimeline.link("确认清营",timing.clear,
        timing.clear.known.tick!==timing.clear.end.tick));
      if (timing.back) links.append(CenterTimeline.link("回线",timing.back));
      note.append(links,el("p",clocks.join("。")+"。","note"));
    }
    note.append(el("p","只对照起点后可连续核实的首次目标营访问。"+
      "回线按同一趟、最后一站清营确认后返回"+(point.practice.timeline?.lane?"登记线区":"原兵群附近")+
      "记。后续兵群另按首次看见记，采样和回执都可能晚于实际发生。","note"));
    return note;
  }
  function revision(panel,state) {
    const p=state.outcome.practice;
    panel.append(el("h2","哪些信息会让你改判？"),answer(state));
    for (const kind of p.cues) {
      const [name,explain]=lessons[kind],category=CenterRecords.kinds[kind];
      // The exercise may ask about a different camp than this retrospective cue.
      let detail=explain;
      if (kind==="contest")
        detail=contestLabel(state.action,state.outcome)+"。另有他人伤害或归属记录，须分开查伤害、击杀与实收。";
      const id=CenterTrips.cueClear(p.facts.trips,kind);
      if (id) {
        const clear=state.outcome.events.find(e=>e.event_id===id);
        detail="营地 "+clear.site+" · "+time(clear.known.second)+" 确认清营。"+explain;
      }
      panel.append(block(labels[category]+" · "+name,detail,category));
    }
    showMotions(panel,state);
    if (!p.cues.length) panel.append(block(p.unknown.length?"部分证据缺失":"没有触发重点",
      "这段记录没有触发可核对的重点。仅凭片段不能把选择判为对或错。"));
    if (state.choice) {
      const outstanding=state.choice.needs.filter(n=>n.status!=="met").map(n=>CenterRecords.names[n.code]);
      panel.append(block("回到当时 · "+state.choice.label,state.choice.reconsider+"。"+
        (outstanding.length ? "还要核对"+outstanding.join("、")+"。" : "这些条件不足以证明行动一定有效。")));
      if (["enter","clear"].includes(state.choice.code) && state.clearing!==null && state.returning!==null) {
        panel.append(compareTiming(state));
      }
    }
    const alternatives=el("details",undefined,"choice-review");
    const other=el("select"), compare=el("div");
    other.setAttribute("aria-label","对照行动");
    for (const opt of state.point.practice.options) if (opt!==state.choice) {
      const item=el("option",opt.label);
      item.value=opt.code;
      other.append(item);
    }
    const change=()=>compare.replaceChildren(optionCard(state.point.practice.options.find(o=>o.code===other.value)));
    other.addEventListener("change",change);
    change();
    alternatives.append(el("summary","用同一局面再比较一种行动"),other,compare);
    panel.append(alternatives);
    if (p.unknown.length) panel.append(line("缺证",p.unknown.map(k=>{
      if (k!=="unconfirmed_attack") return remarks[k];
      const visits=CenterTrips.unconfirmedVisits(p.facts.trips,state.action.events);
      return visits.map(v=>"第 "+v.trip+" 趟第 "+v.visit+" 站（营地 "+v.site+"）"+remarks[k]).join("、");
    }).join("、")));
    panel.append(el("p","当时只能合理推断可能的风险。这些对局没有模型预测，也无法观察另一种选择的后果。","uncertain"));
  }

  function question(panel,state) {
    const cues=state.outcome.practice.cues;
    const k=cues.find(c=>["clear_and_catch","late_wave","costly_hit","contest","support","changed","withdraw"].includes(c)) ?? cues[0];
    const ask=k ? lessons[k][2] : "你还缺哪一条信息，才能确认下一处资源和退路？";
    panel.append(el("h2","下一局，试着问自己"),el("p",ask,"practice-question"));
    const prior=state.point.practice.situation;
    if (prior.next_wave_eta!==null) panel.append(block("离线前",
      "先报出下一波的大致时间，再估走路、清野和回程各要多久。这里的下波估计为 "+prior.next_wave_eta+" 秒。"));
    panel.append(block("局势变化时","重新数可见敌人，找最近能接应的队友和可退方向。缺视野时保留未知。"),
      block("回看时","分开查有没有动身、实际出手和真正取得的资源。即使结果好，也要复查当时的依据。"));
    panel.append(el("p","这些是可尝试的观察问题，效果还需玩家练习验证。","note"));
  }

  function summaryLines(clip) {
    const f=clip.figures;
    const box=el("div",undefined,"clip-results");
    const hurt=f.damage_6, recorded=[];
    box.append(el("p","从 "+time(f.start)+" 起 · 6 秒至 "+time(f.start+6)+" · 20 秒至 "+time(f.start+20),"note"));
    if (hurt.value!==null) recorded.push("6 秒承伤 "+(hurt.complete ? "" : "至少 ")+hurt.value+" 点");
    if (f.death!==null) recorded.push(time(f.death)+" 死亡");
    if (recorded.length) box.append(el("p",recorded.join(" · ")));
    for (const run of CenterRecords.towerMotions(...clip.evidence)) box.append(el("p",motionText(run)));
    if (f.cleared!==null && f.wave!==null) box.append(el("p","营地 "+f.clear_site+" · "+time(f.cleared)+" 确认清营 · "+
      time(f.wave)+" 看到后续兵群"));
    if (clip.kind==="contest" || clip.also.includes("contest")) {
      const [,action,result]=clip.evidence;
      box.append(el("p",contestLabel(action,result)+"，另有他人参与"));
    }
    box.append(el("p","20 秒实收 · 线兵 "+money(f.lane_20)+" · 野怪 "+money(f.neutral_20)));
    const outcome=clip.evidence[2],facts=outcome.practice.facts;
    const disputed=new Set(outcome.events.filter(e=>e.kind.endsWith("_gold") &&
      CenterTrips.paymentIssue(e,outcome,facts)).map(e=>e.target.entity.join("/")));
    if (disputed.size) {
      box.append(el("p","仅计分类账，实收归属存疑的目标 "+[...disputed].join("、")+"。","note"));
      const caught=facts.trips.find(t=>t.catch.length);
      if (caught) for (const i of [3,6]) {
        const e=outcome.events.find(row=>row.event_id===caught.catch[i]);
        box.append(el("p",time(e.end.second)+" 可核收款 · "+e.target.entity.join("/")+" · "+e.amount+" 金"));
      }
    }
    if (f.verified_20!==null) box.append(el("p","其中逐只已核 "+f.verified_20+" 金，不能填作总额。"));
    return box;
  }
  function highlights(panel,data,summary,select) {
    const status=el("div",undefined,"sift-count");
    status.append(el("strong",data.clips.length+" 个重点"),el("span","预排 "+data.scheduled+" 个时刻 · "+
      (data.merged+data.eligible)+" 条提示 · 去重和核证后 "+data.eligible+" 个候选片段"));
    panel.append(status,el("p","按赛后证据筛选，仅用于回看。"+
      (summary ? "以下会提到实际结果。" : "此处只列时刻，打开后仍然从当时局面开始。"),"note"));
    if (!data.clips.length) panel.append(el("p",data.merged?
      "有提示，但没有能独立成题的候选。可回到时间线逐段查看。":
      "本场没有触发重点。可以照常选秒练习，未触发不代表每次判断都正确。","uncertain"));
    if (data.clips.length>0 && data.clips.length<3) panel.append(el("p","可核实的片段不足 3 个，保留现有证据。","uncertain"));
    const list=el("div",undefined,"playlist");
    data.clips.forEach((clip,i)=>{
      const card=el("article",undefined,"clip");
      const heading=el("div",undefined,"clip-top");
      heading.append(el("span",String(i+1).padStart(2,"0")),el("time",time(clip.second)),
        button("打开片段 →",()=>select(clip.selection_id)));
      card.append(heading);
      if (summary) {
        const [title,why,ask]=lessons[clip.kind];
        const detail=clip.also.find(k=>["costly_hit","support","changed"].includes(k));
        card.append(summaryLines(clip));
        card.append(block(labels[clip.category]+" · "+title,why,clip.category));
        if (detail) card.append(el("p",lessons[detail][1]));
        if (clip.also.length) card.append(el("p","一起核对 · "+clip.also.map(k=>lessons[k][0]).join("、"),"note"));
        card.append(el("p",detail ? lessons[detail][2] : ask));
      }
      list.append(card);
    });
    panel.append(list);
    if (summary && data.clips.length) {
      const positive=data.clips.find(c=>c.kind==="clear_and_catch"),late=data.clips.find(c=>c.kind==="late_wave");
      if (positive && late) panel.append(block("对照 "+time(positive.second)+" 和 "+time(late.second),
        "两次都有清营记录。回到动身前，分别算一下离下一波还剩几秒，扣掉走路和回程后，留给清野的时间够吗？"));
      panel.append(block("下局要练的一个问题",
        lessons[(data.clips.find(c=>c.category==="positive") ?? data.clips[0]).kind][2],"positive"));
    }
  }

  function archives(panel,status) {
    const root=el("section",undefined,"archives");
    root.append(el("h2","本机档案"),el("p","真实开发复盘与本页练习分开打开。旧案例只供赛后核对，不是独立评测。","note"));
    for (const [title,group,links] of [
      ["对线期四图","maps",[["八秒决策","/single/"],["整波兵线","/wave/"],["残血兵","/window/"],["攻击到达","/arrival/"]]],
      ["原开发复盘册","viewer",[["中期资源与走法","/viewer.html"]]]
    ]) {
      const row=el("div",undefined,"archive-row");
      row.append(el("h3",title));
      if (status[group]==="ready") {
        for (const [label,url] of links) {
          const a=el("a",label+" ↗");
          a.href=url; a.target="_blank"; a.rel="noopener noreferrer";
          row.append(a);
        }
      } else row.append(el("p",status[group]==="unavailable" ?
        "本机档案缺失或校验未通过，未开放。合成练习仍可使用。" : "本次只开启合成练习，未读取本机档案。"));
      root.append(row);
    }
    panel.append(root);
  }

  return {observation,choose,actual,result,revision,question,highlights,archives,button,block,showHistory};
})();
