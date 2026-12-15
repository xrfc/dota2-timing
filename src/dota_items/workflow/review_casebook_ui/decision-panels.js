"use strict";

const DecisionPanels = (() => {
  const {same,lifeLabels} = DecisionRecords;
  const get = id => document.getElementById(id);
  const time = s => [Math.floor(s/60),s%60].map(n => String(n).padStart(2,"0")).join(":");
  const coords = pair => pair ? "（"+pair.join("，")+"）" : "未知";
  const idText = pair => pair ? pair.join(" / ") : "未知";
  const cooldown = s => s == null ? "冷却未知" : s === 0 ? "冷却结束" :
    s < 0.1 ? "冷却不足 0.1 秒" : "冷却剩 "+s+" 秒";
  const distance = d => !Number.isFinite(d) ? "距离未知" : d === 0 ? "位置重合" :
    d < 1 ? "直线不足 1 个世界单位" : "直线约 "+Math.round(d)+" 个世界单位";
  const separation = (u,v) => Math.hypot(u.position[0]-v.position[0],u.position[1]-v.position[1]);
  const status = {met:"已满足",unmet:"未满足",unknown:"待确认"};
  const routes = {stay_lane:"继续留线",move_to_jungle:"转向野区"};
  const reasons = {
    already_in_area:"本人已经在范围内", no_route:"缺少实际通路与到达耗时",
    no_location:"缺本人位置", no_clear_time:"没有足够证据估算清理耗时", no_exit_route:"缺撤离路径和耗时",
    competition_unknown:"队友是否争用资源未知", threat_unknown:"缺少可核对的敌方位置，威胁仍未知",
    future_stock_unknown:"下一处资源与抵达时间未知"
  };
  const conditionNames = {
    lane_resource_present:"兵线",lane_accessible:"接线",lane_clearance_feasible:"清线",lane_exit_feasible:"撤离",
    camp_resource_present:"野怪",jungle_route_reachable:"抵达",camp_clearance_feasible:"清野",jungle_exit_feasible:"撤离",
    skill_resources:"技能",attack_ready:"普攻",uncontested:"竞争",safe:"安全",continuation:"后续"
  };
  const sources = {actor:"本人状态",geometry:"区域几何",units:"本方观察",readiness:"当前状态",
    life:"生命采样",event_log:"独立事件记录",camp:"营地范围",wave:"原兵群中心",lane:"登记线区"};

  function el(tag,text,cls) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function details(title,content) {
    const node = el("details");
    node.append(el("summary",title),content);
    return node;
  }
  function pairs(items) {
    return items.flatMap(([name,value]) => [el("dt",name),el("dd",value)]);
  }
  function table(headers,rows) {
    const wrap = el("div",undefined,"scroll-table"), grid = el("table");
    const head = grid.createTHead().insertRow(), body = grid.createTBody();
    for (const text of headers) {
      const th = el("th",text);
      th.scope = "col";
      head.append(th);
    }
    for (const cells of rows) {
      const row = body.insertRow();
      for (const value of cells) row.insertCell().textContent = value ?? "未知";
    }
    wrap.tabIndex = 0;
    wrap.append(grid);
    return wrap;
  }

  function draw(point) {
    const map = get("markers"), origin = point.actor.position;
    map.replaceChildren();
    function svg(kind,attrs,text) {
      const shape = document.createElementNS("http://www.w3.org/2000/svg",kind);
      for (const [k,v] of Object.entries(attrs)) shape.setAttribute(k,v);
      if (text) shape.textContent = text;
      map.append(shape);
    }
    if (!origin) {
      get("map-description").textContent = "本人位置无法确认";
      svg("text",{x:340,y:180},"本人位置无法确认");
      return;
    }
    get("map-description").textContent = "本人居中，北向上。只标当时能定位的单位与登记营地范围。";
    const project = p => [340+(p[0]-origin[0])*.24,180-(p[1]-origin[1])*.24];
    const area=point.practice?.timeline;
    if (area?.lane) {
      const [cx,cy]=project(area.lane);
      svg("circle",{cx,cy,r:120,fill:"#4686a9","fill-opacity":.09,stroke:"#82b8cc",
        "stroke-width":1.6,"stroke-dasharray":"7 7"});
      if (cx>=45 && cx<=635 && cy<250)
        svg("text",{x:cx,y:cy+100,class:"lane-name"},"线区");
    }
    for (const camp of [point.camp,...(area?.camps??[])].filter(Boolean)) {
      const [cx,cy] = project(camp.center);
      svg("circle",{cx,cy,r:camp.radius*.24,fill:"#dab982","fill-opacity":.08,stroke:"#dec08c",
        "stroke-width":2,"stroke-dasharray":"5 5"});
      if (!area || cx>=0 && cx<=680 && cy>0 && cy<360)
        svg("text",{x:Math.min(635,Math.max(45,cx)),y:cy>180 ? cy-camp.radius*.24-15 : cy+camp.radius*.24+24,
          class:"camp-name"},area?"营地 "+camp.site:"营地");
    }
    for (const u of point.units) {
      const [x,y] = project(u.position);
      if (x < 10 || x > 670 || y < 10 || y > 350) continue;
      const enemy = u.target.team !== point.actor.player.observer_team;
      const fill = u.target.kind === "neutral" ? "#e6ca9b" : enemy ? "#f18b7f" : "#77debf";
      if (u.target.kind === "hero") {
        svg("path",{d:"M"+x+" "+(y-13)+"l13 13 -13 13 -13 -13z",fill,stroke:"#14252b","stroke-width":3});
        svg("text",{x,y:y-23},enemy ? "敌方英雄" : "队友");
      } else {
        svg("circle",{cx:x,cy:y,r:9,fill,stroke:"#132c26","stroke-width":3});
        if (u.target.kind === "neutral" && point.units.filter(v=>v.target.kind==="neutral").length > 1) {
          svg("text",{x,y:y-17,class:"unit-focus"},targetName(point,u.target).slice(3));
        }
        if (same(point.focus,u.target)) {
          svg("circle",{cx:x,cy:y,r:17,fill:"none",stroke:"#f3c276","stroke-width":3});
          const side=x>340?1:-1,near=Math.hypot(x-340,y-180)<70;
          if (near) svg("path",{d:"M"+x+" "+y+"l"+(60*side)+" -37",stroke:"#efc877","stroke-width":1.5});
          const offset = near?-49:x>340 ? -36 : -60;
          svg("text",{x:x+side*(near?83:26),y:y+(y+offset>20 ? offset : 48),class:"unit-focus"},"标记小兵");
        }
      }
    }
    svg("circle",{cx:340,cy:180,r:23,fill:"#102c2c","fill-opacity":.48,stroke:"#85efcf","stroke-width":2});
    svg("path",{d:"M340 166l13 14 -13 14 -13 -14z",fill:"#8bedcb"});
    svg("text",{x:340,y:108},"本人");
  }

  function skillEvidence(o) {
    const r = o.readiness, mana = o.actor.mana;
    if (r?.skill_slot == null) return "缺少技能槽记录";
    const cost = [mana == null ? "当前魔法未知" : "当前魔法 "+mana,
      r.mana_cost == null ? "耗魔未知" : "需要 "+r.mana_cost];
    if (mana != null && r.mana_cost != null && mana < r.mana_cost) cost.unshift("魔法不足");
    return [r.learned == null ? "学习情况未知" : r.learned ? "已学习" : "未学习",
      cooldown(r.cooldown_s),...cost].join("，");
  }

  function contactEvidence(o,action,ally) {
    const who = ally ? "队友" : "敌方英雄";
    const limit = ally ? "支援与资源竞争未知" : "接近路线与威胁未知";
    if (!action.resource_entities.length) return "能定位"+who+"，缺少资源位置，"+limit;
    // Only the visible, qualified resource set for this action. A camp marker or
    // a previous enemy sighting cannot serve as an endpoint for this distance.
    const ids = new Set(action.resource_entities.map(e => e.join("/")));
    const resources = o.units.filter(u => ids.has(u.target.entity.join("/")));
    let nearest = Infinity;
    for (const u of o.units) {
      if (u.target.kind !== "hero" || (u.target.team === o.actor.player.observer_team) !== ally) continue;
      for (const v of resources) nearest = Math.min(nearest,separation(u,v));
    }
    return "可见"+who+"与"+(action.action_type === "stay_lane" ? "同批敌兵" : "营地内野怪")+
      "中，距离最近的一对"+distance(nearest)+"，"+limit;
  }

  function reasonText(o,action,reason) {
    const lane = action.action_type === "stay_lane";
    switch (reason) {
      case "visible_resource":
        return (lane ? "同批敌兵 " : "营地内野怪 ")+action.resource_entities.length+" 个，"+
          (o.actor.position ? "最近一个与本人"+distance(action.nearest_resource_distance) : "缺本人位置");
      case "no_visible_stock":
        if (!o.unit_feed) return "缺少兵线和野怪观察记录";
        if (lane) return "没有登记可追踪的兵群，兵量未知";
        return o.camp ? "营地内可核对的活野怪数量未知" : "缺少营地范围，库存未知";
      case "not_alive_now": return "本人当前"+lifeLabels[o.actor.status];
      case "slot_only": return skillEvidence(o);
      case "attack_state_only": return o.readiness?.attack_ready == null ? "缺少普攻准备记录" :
        o.readiness.attack_ready ? "普攻已就绪，命中条件待核对" : "普攻未就绪";
      case "ally_visible": case "enemy_visible": return contactEvidence(o,action,reason === "ally_visible");
      default: return reasons[reason];
    }
  }

  function conditions(o) {
    const r = o.readiness;
    const slots = r?.equipped_slots;
    const attack = r?.attack_ready == null ? "普攻状态未知" : r.attack_ready ? "普攻已就绪" : "普攻未就绪";
    const skill = r?.skill_slot == null ? "技能状态未知" :
      "技能槽 "+r.skill_slot+" · "+(r.learned == null ? "学习情况未知" : r.learned ? cooldown(r.cooldown_s) : "未学习")+
      " · 耗魔 "+(r.mana_cost ?? "未知");
    get("neutral-label").hidden = !o.units.some(u => u.target.kind === "neutral");
    get("readiness").textContent = [attack,skill,slots ? "已观察到 "+slots.length+" 个装备槽" : "装备未知"].join("  /  ");
    get("premises").replaceChildren(...o.candidate_actions.map(action => {
      const group = el("section");
      group.append(el("h3",routes[action.action_type]+" · "+status[action.feasibility_status]));
      for (const c of action.conditions) {
        const line = el("div",undefined,"premise");
        line.append(el("strong",conditionNames[c.name]),el("span",status[c.status],c.status),
          el("span",reasonText(o,action,c.reason)+"（"+sources[c.source]+"）"));
        group.append(line);
      }
      return group;
    }),el("p","全部条件按 "+time(o.actor.second)+" 的观察核对。直线距离无法证明通路，单个技能冷却也不足以否定整条路线。","note"));
  }

  function showPoint(o,role="经济角色未知") {
    const a = o.actor, p = a.player, focus = o.units.find(u => same(u.target,o.focus));
    const enemies = o.units.filter(u => u.target.kind === "hero" && u.target.team !== p.observer_team);
    const allies = o.units.filter(u => u.target.kind === "hero" && u.target.team === p.observer_team);
    const jungle = o.candidate_actions[1].resource_entities.length;
    get("view").textContent = (p.observer_team === 2 ? "天辉" : "夜魇")+"视角 · 指定玩家";
    get("hero").textContent = p.hero_id === 8 ? "主宰" : p.hero_id === 6 ? "卓尔游侠" : "英雄 "+p.hero_id;
    get("time").textContent = time(a.second);
    get("hp").textContent = a.health ?? "未知";
    get("mana").textContent = a.mana ?? "未知";
    get("hits").textContent = a.last_hits ?? "未知";
    draw(o);
    conditions(o);
    const creeps = o.units.filter(u => ["lane","siege"].includes(u.target.kind) && u.target.team !== p.observer_team);
    get("question").textContent = !a.position ? "现在能确认哪些资源？" :
      !creeps.length ? "如何确认下一波兵的位置？" :
      jungle ? "留在线上，还是去打野？" : "要为这些兵继续停留吗？";
    const lines = [];
    if (a.status !== "located") lines.push("本人状态 · "+lifeLabels[a.status]);
    if (focus) {
      lines.push("标记的敌兵还剩 "+focus.health+" 点生命，"+distance(separation(a,focus))+"。");
      if (!o.wave.some(t => same(t,o.focus))) lines.push("标记兵未登记在原兵群中，需单独核对。");
    } else if (creeps.length) {
      lines.push("本方能定位 "+creeps.length+" 个敌兵。"+(a.position ? "未指定目标。" : "缺少本人位置，无法核对距离。"));
    } else {
      lines.push(o.unit_feed ? "当前缺少能定位的敌兵，兵线去向未知。" : "缺少兵线和野怪观察记录。");
    }
    const visible = o.units.filter(u=>u.target.kind === "neutral");
    if (visible.length > 1) lines.push(visible.map(u=>targetName(o,u.target)+" 还剩 "+u.health+" 点生命").join("，")+"。");
    if (enemies.length) lines.push("本方能定位 "+enemies.length+" 名敌方英雄。还要留意视野外的威胁。");
    if (o.last_seen.length) {
      const seen = Math.max(...o.last_seen.map(s => s.second));
      lines.push((enemies.length ? "另有 " : "")+o.last_seen.length+" 名敌人去向未知。最近露头在 "+
        time(seen)+"，距今 "+(a.second-seen)+" 秒。");
    } else if (!enemies.length) lines.push("缺少可核对的敌方英雄位置，附近仍可能有人。");
    if (allies.length) lines.push("能看到 "+allies.length+" 名队友，能否及时支援仍未知。");
    get("facts").replaceChildren(...lines.map(t => el("p",t)));
    get("uncertain").textContent = jungle ?
      "营地内能确认 "+jungle+" 只野怪。抵达时还在吗？进出路线和清野耗时也要核对。" :
      o.camp ? "已知营地位置，野怪存量未知。离开前，哪些信息能帮你确认下一处资源？" :
      "缺少营地范围，无法核对库存。现有观察不足以比较接线和转野。";
    const proof = [
      ["合成对局",p.match_id+" · 槽位 "+p.player_slot+" · 英雄 "+p.hero_id+" · "+role],
      ["观察时刻",time(a.second)+(a.tick === null ? " · 缺采样帧" : " · 本秒首个采样点，实体更新前")],
      ["原生时钟","接收 tick "+(a.tick ?? "未知")+" · 网络 tick "+(a.net_tick ?? "未知")],
      ["本人实体","索引 / 序列 "+idText(a.entity)+" · 位置 "+coords(a.position)],
      ["装备槽位",o.readiness?.equipped_slots?.length === 0 ? "记录为 0 个" : o.readiness?.equipped_slots?.join("、") ?? "未知"],
      ["标记小兵",focus ? idText(focus.target.entity)+" · 事前选定的可见敌兵，能否补到仍未知" : "未选定"],
      ["原兵群",o.wave.length ? o.wave.length+" 个敌兵 · 仅追踪此时可见的同批实体" : "没有登记可追踪的兵群"],
      ["营地",o.camp ? "中心 "+coords(o.camp.center)+" · 半径 "+o.camp.radius+" 个世界单位" : "范围未知"],
      ...o.last_seen.map(x => ["上次露头",idText(x.target.entity)+" · "+time(x.second)+" · 当时位于 "+coords(x.position)]),
      ...o.units.map(u => [({hero:"英雄",lane:"小兵",siege:"攻城兵",neutral:targetName(o,u.target)})[u.target.kind],
        ["天辉","夜魇","中立"][u.target.team-2]+" · "+idText(u.target.entity)+" · "+coords(u.position)+" · 生命 "+u.health]),
      ["演示格式",p.patch+" · build "+p.build+" · "+o.schema],
      ["来源标识",p.source_identity],["案例标识",o.case_id]
    ];
    get("trace").replaceChildren(...pairs(proof));
  }

  const eventNames = {
    position_available:"能定位本人",position_lost:"本人位置中断，原因待核",entity_changed:"本人实体已更换，断开位置连线",
    displacement_jump:"坐标跳变，原因未知",stationary:"连续三个采样点没有位移",
    approach_wave:"连续接近原兵群",move_away_from_wave:"连续远离原兵群",leave_wave_area:"本人离开原兵群附近",
    enter_wave_area:"本人进入原兵群附近",return_to_wave:"本人回到原兵群附近",
    wave_moved_out:"距离增大，不能归为本人离线",wave_moved_in:"距离缩小，不能归为本人主动接线",
    wave_no_longer_observable:"原兵群有成员无法继续观察，停止比较距离",
    approach_camp:"连续靠近营地",enter_camp_area:"本人进入营地范围",leave_camp_area:"本人离开营地范围",
    camp_at_start:"起点已在营内，进营时间未知",
    enemy_visible:"本方能定位敌方英雄",enemy_visibility_lost:"敌方英雄位置记录中断，去向未知",
    enemy_approaching:"可见敌方英雄向本人靠近",ally_approaching:"可见队友向本人靠近",
    neutral_observed:"本方看到中立单位",attack_lane_creep:"攻击线兵",attack_hero:"攻击敌方英雄",
    attack_neutral:"攻击中立单位",cast:"有施法记录",dying_observed:"观察到濒死状态",dead_observed:"观察到死亡状态",
    respawn_observed:"同实体由死亡恢复存活",health_decreased:"观察到生命值下降",death:"记录到死亡事件",
    lane_gold:"线兵收入",neutral_gold:"野怪收入",damage_dealt:"对敌方英雄造成伤害",
    damage_received:"受到敌方英雄伤害",camp_clear:"独立记录确认清野",camp_empty:"看到营地为空",
    neutral_damage:"本人对野怪造成伤害",competing_damage:"其他英雄对野怪造成伤害",
    attack_cancelled:"出手被打断"
  };
  const phaseNames = {
    lane_attack:"攻击线兵", left_wave:"离开兵群", toward_camp:"靠近营地", inside_camp:"进入营地",
    neutral_attack:"攻击野怪", stationary:"原地停留",combat_contact:"发生交战",neutral_credit:"获得野怪收入",
    lane_credit:"获得线兵收入",back_to_wave:"回到兵群",interrupted:"观察中断",
    return_after_clear:"清野后回线",unknown:"尚不能归纳出明确行为"
  };
  const breaks = {initial:"起点",continuous:"相邻可比",gap:"位置缺口",jump:"坐标跳变",entity_changed:"实体更换"};
  const fixedLabels={approach_wave:"接近线区",move_away_from_wave:"远离线区",leave_wave_area:"离开线区",
    enter_wave_area:"进入线区",return_to_wave:"返回线区"};
  const eventName=e=>e.source==="lane" ? fixedLabels[e.kind] : eventNames[e.kind]+(e.site!=null?" · 营地 "+e.site:"");
  const phaseName=(e,rows)=>rows.some(r=>r.source==="lane") ?
    ({left_wave:"离开线区",back_to_wave:"回到线区"}[e.phase]??phaseNames[e.phase]) : phaseNames[e.phase];
  const interval = (a,b) => a === b ? time(a) : time(a)+" – "+time(b);
  function trace(rows,results) {
    const title = results ? "逐秒状态与位置" : "逐秒位置与位移";
    const headings = ["时间","接收 / 网络 tick","实体索引 / 序列","世界坐标","相邻位置","位移（X，Y）"];
    if (results) headings.push("生命状态","生命","魔法","正补");
    const entries = rows.map(r => {
      const cells = [time(r.second),r.tick == null ? "缺帧" : r.tick+" / "+r.net_tick,idText(r.entity),
        coords(r.position),breaks[r.connection],r.displacement ? coords(r.displacement) : "—"];
      if (results) cells.push(lifeLabels[r.status],r.health,r.mana,r.last_hits);
      return cells;
    });
    return details(title+" · "+rows.length+" 个采样点",table(headings,entries));
  }

  function timeline(events,point) {
    const list = el("ol",undefined,"timeline"), shots = attacks(events);
    for (let i=0;i<events.length;i++) {
      const e = events[i];
      // Only group consecutive sightings from this exact sample. eventProof keeps every target.
      let count = 1;
      if (e.kind === "neutral_observed") {
        // Both actor identities are already checked against the same sampled frame.
        while (events[i+1]?.kind === e.kind && events[i+1].known.tick === e.known.tick &&
            events[i+1].end.second === e.end.second) {
          count++;
          i++;
        }
      }
      const row = el("li"), info = el("div");
      const marked = same(e.target,point.focus) ? " · 标记小兵" : "";
      const amount = e.amount === null ? "" : " · "+e.amount+(e.kind.endsWith("_gold") ? " 金币" : " 点");
      const name = e.attack ? attackName(shots,e)+" → "+targetName(point,e.target) : eventName(e);
      info.append(el("strong",name+marked+amount+(count > 1 ? " · "+count+" 只" : "")));
      const delayed = e.end.tick !== e.known.tick;
      info.append(el("span",sources[e.source]+(e.received ? " · "+time(e.received.second)+" 接收" :
        e.source==="event_log" ? " · 接收时间未知" : "")+
        (delayed ? " · "+time(e.known.second)+" 最早可确认" :
        e.status === "unknown" ? " · 证据中断" : ""),"event-source"));
      if (e.change) {
        const delta = n => n === 0 ? "0" : (n > 0 ? "+" : "−")+
          (Math.abs(n)<0.1 ? "不足 0.1" : String(Number(Math.abs(n).toFixed(1))));
        info.append(el("p",e.source==="lane" ? "与固定线区中心距离变化 "+delta(e.change.player)+" 单位" :
          "与兵群中心的直线距离变化 · 本人移动 "+delta(e.change.player)+
          "，兵群移动 "+delta(e.change.reference)+"（世界单位）","note"));
      }
      row.append(el("span",interval(e.start.second,e.end.second),"event-time"),info);
      list.append(row);
    }
    return list;
  }
  function eventProof(events,detector) {
    return details("核对事件时钟与实体 · "+detector,table(
      ["事件","本人索引 / 序列","关联单位","起止 tick","接收 tick","可确认 tick","记录序号","事件标识"],
      events.map(e => [eventName(e),idText(e.entity),e.target ? idText(e.target.entity) : "—",
        (e.start.tick ?? "未知")+" – "+(e.end.tick ?? "未知"),e.received?.tick??"未知",e.known.tick,e.ordinal ?? "—",e.event_id])));
  }

  // Separate from the fixed observation map. Only sampled positions are drawn.
  function motion(rows) {
    const box = el("section",undefined,"motion");
    const active = el("span"), value = el("output");
    const nav = el("div",undefined,"motion-nav"), slider = el("input");
    const observed = rows.filter(s => s.position);
    const label = el("h3","实际位置 · 逐秒查看");
    box.append(label);
    if (!observed.length || rows.length === 1) {
      box.append(el("p","没有可对照的后续位置。","note"));
      return box;
    }
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 400 122");
    svg.setAttribute("aria-label","北向上。只标采样点，空白区域不能解释为移动路径。");
    svg.setAttribute("role","img");
    const axis = d => observed.map(r => r.position[d]);
    const xs = axis(0), ys = axis(1);
    const mid = v => (Math.min(...v)+Math.max(...v))/2;
    const span = v => Math.max(...v)-Math.min(...v);
    const unit = Math.max(1,span(xs)/352,span(ys)/78);
    const points = rows.map(row => {
      if (!row.position) return null;
      const marker = document.createElementNS(svg.namespaceURI,"circle");
      marker.setAttribute("cx",200+(row.position[0]-mid(xs))/unit);
      marker.setAttribute("cy",61-(row.position[1]-mid(ys))/unit);
      marker.setAttribute("r",4);
      svg.append(marker);
      return marker;
    });
    const step = (offset,text,tip) => {
      const button = el("button",text);
      button.type = "button";
      button.setAttribute("aria-label",tip);
      button.onclick = () => { slider.value = String(slider.valueAsNumber+offset); update(); };
      return button;
    };
    const previous = step(-1,"−1 秒","上一秒"), next = step(1,"+1 秒","下一秒");
    slider.type = "range";
    slider.min = slider.value = "0";
    slider.max = String(rows.length-1);
    slider.step = "1";
    slider.setAttribute("aria-label","查看实际位置的采样秒");
    slider.addEventListener("input",update);
    function update() {
      const i = slider.valueAsNumber, row = rows[i];
      for (const point of points) point?.removeAttribute("class");
      if (points[i]) {
        points[i].setAttribute("class","active-position");
        svg.append(points[i]);
      }
      previous.disabled = i === 0;
      next.disabled = i === rows.length-1;
      active.textContent = time(row.second);
      value.textContent = row.position ? coords(row.position)+" · "+breaks[row.connection] : "位置未知 · 不补轨迹";
      slider.setAttribute("aria-valuetext",active.textContent+" "+value.textContent);
    }
    const stamp = el("div",undefined,"motion-stamp");
    stamp.append(active,value);
    nav.append(previous,slider,next);
    box.append(svg,stamp,nav,el("p","北向上，按本段位置缩放。选中秒能定位时标金色，重复位置可能重合。","note"));
    update();
    return box;
  }

  function action(o,point) {
    const article = el("article"), {order,positions:rows} = o, a = point.actor;
    const duration = rows.at(-1).second-a.second;
    article.append(el("h2","实际操作"),el("p",o.episodes.map(e => phaseName(e,o.events)).filter((text,i,all)=>!i || all[i-1]!==text).join(" → "),"phases"));
    let text;
    if (!o.source_present) text = "缺少操作来源，只保留决策时的观察。";
    else if (!order) text = "前三秒内没有可核对的指令记录。玩家是否操作仍未知。";
    else {
      const what = order.kind === "move" ? "下达移动指令，目标为 "+coords(order.destination) :
        "下达攻击指令，目标为"+(order.target.kind === "neutral" ? targetName(point,order.target) :
          same(order.target,point.focus) ? "标记小兵" : "另一个可见单位");
      text = time(order.second)+" · "+what+"。指令本身无法证明已执行。";
    }
    article.append(el("p",text));
    if (o.events.some(e=>e.kind==="enter_camp_area") && !o.events.some(e=>e.kind==="attack_neutral"))
      article.append(el("p","进入了营地范围，操作窗内未确认对野怪出手。单凭到达不能证明打过或清过。","note action-limit"));
    const located = o.events.filter(e=>e.kind==="position_available" && e.end.second>a.second);
    for (const seen of located)
      article.append(el("p",time(seen.end.second)+" 重新定位到本人。中断期间的路线和移动方式未知。","note action-limit"));
    if (order) article.append(el("p","接收 tick "+order.tick+" · 网络 tick "+order.net_tick,"note"));
    if (o.events.some(e=>e.attack)) article.append(el("p","出手顺序只计算本段记录到的攻击。命中和收款要等结果记录核实。","note"));
    if (duration < o.span && o.source_present) {
      article.append(el("p","操作观察仅延伸到 "+time(rows.at(-1).second)+"，余下时段未知。","note action-limit"));
    }
    if (o.events.length) {
      article.append(timeline(o.events,point),el("p",
        "按可核对的先后排列。同一时刻的事实没有因果先后。演示用 500 个世界单位界定"+
          (point.practice?.timeline?.lane?"固定线区":"兵群附近")+"，连续趋势需三个采样点。","note"));
    }
    article.append(trace(rows,false));
    if (o.events.length) article.append(eventProof(o.events,o.detector));
    return article;
  }

  const reasonsMissing = {
    outside_transition:"超过 14:59",truncated:"结果记录提前结束",missing_frame:"中间缺帧",
    unknown_life:"部分生命状态未知",missing_position:"部分位置未知",entity_changed:"实体更换",jump:"坐标跳变",
    missing_hits:"正补差未知",uncorroborated:"未获生命状态印证",conflict:"生命与事件冲突",
    incomplete_log:"死亡日志不全",partial_amounts:"收入或伤害记录不全"
  };
  const life = {unknown:"未知",alive:"存活",dead:"死亡",dying:"濒死"};
  function windowCard(w,present,byTarget,paid) {
    const card = el("section",undefined,"window"), a = w.amounts;
    const amount = v => v.value === null ? "未知" : (v.complete ? "" : "至少 ")+v.value;
    const hits = w.last_hit_delta !== null ? "+"+w.last_hit_delta :
      w.last_hit_lower_bound ? "至少 +"+w.last_hit_lower_bound : "未知";
    const death = {
      incomplete_log:"未知",none_recorded:"未记录到",conflict:"记录冲突",uncorroborated:"有记录，待核对",
      confirmed:"发生于 "+(w.first_confirmed_death ? time(w.first_confirmed_death.second) : "未知")
    };
    const metrics = el("dl");
    metrics.append(...pairs([
      ["窗末生命状态",life[w.life_end]],["窗内死亡事件",death[w.death_evidence]],
      ...(w.death_evidence === "confirmed" ?
        [["最早可核实时刻",time(w.first_confirmed_at.second)]] : []),
      ["存活时最低生命",w.minimum_observed_hp ?? "未知"],["正补变化",hits],
      ["线兵金币",amount(a.lane_gold)],
      ...(paid ? [["已核野怪金币",paid.confirmed_gold ?? "未知"],["其中可追到出手",paid.linked_gold ?? "未知"]] : []),
      [paid ? "全窗野怪金币" : byTarget ? "逐只野怪金币" : "野怪金币",amount(a.neutral_gold)],
      ["对英雄伤害",amount(a.damage_dealt)],["受英雄伤害",amount(a.damage_received)],
      ["有帧 / 应有",w.observed_frames+" / "+(w.span+1)],
      ["位置可用",w.located+" / "+(w.span+1)+(w.continuous_positions ? " · 连续" : " · 不连续")]
    ]));
    card.append(el("h3","后 "+w.span+" 秒"),el("span",interval(w.start,w.end),"interval"),metrics);
    if (w.missing.length) card.append(el("p",!present ? "缺结果来源，仅有起点。" :
      w.missing.map(r => reasonsMissing[r]).join("、")+"。","limitations"));
    return card;
  }
  function targetName(point,t) {
    const index = point.units.filter(u=>u.target.kind === "neutral").findIndex(u=>same(u.target,t));
    return "野怪 "+(index < 0 ? idText(t.entity) : index < 26 ? String.fromCharCode(65+index) : index+1);
  }
  function attacks(events) {
    return events.filter(e=>e.attack).sort((a,b)=>a.end.tick-b.end.tick || a.ordinal-b.ordinal);
  }
  function attackName(ordered,e) {
    const ranged = e.attack.method === "ranged_release";
    const number = ordered.filter(s=>s.attack.method === e.attack.method).indexOf(e)+1;
    return "第 "+number+(ranged ? " 发" : " 次近战起手");
  }
  function attribution(o,point,prior) {
    const {records,targets} = o.attack_income, shots = attacks(prior.events);
    const lookup = new Map(records.map(r=>[r.id,r]));
    const eqHero = h=>same(h,{entity:point.actor.entity,team:point.actor.player.observer_team,kind:"hero"});
    const who = h=>eqHero(h) ? "本人" : h.team === point.actor.player.observer_team ? "队友" : "敌方";
    const section = el("section",undefined,"attribution"), list = el("ul",undefined,"victims");
    const reasons = {
      missing_credit:"缺少这只野怪的击杀归属记录。", other_player:"击杀归属其他玩家。",
      missing_payment:"未找到直接引用这次击杀归属的收款记录。",
      ambiguous_payment:"同一只野怪有多笔收款指向不同归属。保留伤害、击杀与分类账，无法确认逐只金额。",
      ambiguous_credit:"同一只野怪有互相矛盾的归属记录。保留伤害和致死记录，击杀归属与逐只金额待核。",
      missing_interval:"缺少收款时段的分类账。", packet_mismatch:"逐笔收款和同刻分类记录不符。",
      missing_counter:"缺少累计金币读数。", counter_mismatch:"分类金币合计和累计增量不同。"
    };
    section.append(el("h3","哪一发拿到了金币？"));
    if (!targets.length) section.append(el("p","没有可核对的野怪死亡记录，无法把金币归到某一发。"));
    for (const t of targets) {
      const death = lookup.get(t.death_id), hit = lookup.get(death.parent);
      const credit = lookup.get(t.credit_id);
      const shot = shots.find(e=>e.attack.sequence === t.lethal_sequence);
      const item = el("li",undefined,shot && t.gold !== null ? "confirmed" : "partial");
      const label = el("div",undefined,"victim-head");
      label.append(el("b",targetName(point,death.target)),el("span",time(death.at.second)+" 死亡"));
      const money = ["missing_credit","ambiguous_credit"].includes(t.balance) ? "击杀归属待核" :
        t.balance === "other_player" ? "击杀归属"+who(credit.hero) :
        t.gold === null ? "本人实收待核" : "实收 "+t.gold+" 金";
      const finalHit=shot ? attackName(shots,shot) : !hit ? "致死来源待核" :
        hit.cause==="spell" ? who(hit.hero)+"技能致死" : "具体出手待核";
      item.append(label,el("strong",money+" · "+finalHit));
      // An earlier nonlethal hit remains independently verifiable when the
      // lethal source is another hero, a spell or unresolved.
      const parts = records.filter(r=>r.kind === "damage" && same(r.target,death.target) &&
        eqHero(r.hero) && shots.some(e=>e.attack.sequence === r.parent))
        .map(r=>attackName(shots,shots.find(e=>e.attack.sequence === r.parent))+"造成 "+r.amount+" 点伤害"+
          (r.id !== hit?.id ? "" : t.credited_sequence === null ? "，是记录的致死伤害" : "，完成击杀"));
      if (parts.length) item.append(el("p",parts.join("。")+"。"));
      if (!shot && hit) {
        const source = hit.cause === "spell" ? "来自技能。" : hit.parent === null ?
          "无法对应到具体普攻。" : "与本人的出手或击杀归属无法对应。";
        item.append(el("p",who(hit.hero)+"造成最后 "+hit.amount+" 点伤害"+source));
      } else if (!hit) item.append(el("p","缺少死亡记录直接指向的伤害。"));
      if (credit) item.append(el("p","击杀记录指向"+who(credit.hero)+"（槽位 "+credit.slot+"）。"+
        (hit && !same(hit.hero,credit.hero) ? "致死伤害来源与击杀归属不同，分别保留。" : "")));
      const note = t.gold === null ? reasons[t.balance] : shot ?
        "击杀和收款都指向同一只野怪。这段时间的收款合计与累计增量一致。" :
        "这笔钱来自这只野怪。单凭出手时间接近，认不出是哪一发。";
      item.append(el("p",note,"note"));
      list.append(item);
    }
    if (list.children.length) section.append(list);
    for (const r of records) if (r.kind === "payment" && !r.target)
      section.append(el("p",time(r.at.second)+" 收款记录有 "+r.amount+" 金，目标未知，未计入逐只小计。","note"));
    section.append(el("p","这组记录无法确认野点是否清空，还要看营地里有没有其他野怪。","note"));
    const info = el("div");
    const names = {damage:"伤害",death:"死亡",credit:"击杀归属",payment:"收款"};
    const proof = records.map(r=>[
      "#"+r.id+" "+names[r.kind], r.target ? idText(r.target.entity) : "未指定",
      r.parent === null ? "无引用" : (r.kind === "damage" ? "出手 " : "")+"#"+r.parent,
      r.amount === null ? "—" : r.amount+(r.kind === "payment" ? " 金" : " 点"),
      r.hero ? idText(r.hero.entity)+(r.slot === null ? "" : " · 槽位 "+r.slot) : "—",
      r.at.tick,r.ordinal,r.elapsed,r.at.net_tick
    ]);
    info.append(el("p","出手编号只在同一攻击者内有效。其余编号只在本例有效。模拟刻从观察点开始计算。","note"));
    if (shots.length) info.append(table(["出手编号","记录","目标索引 / 序列","接收刻","同刻顺序","模拟刻","网络刻"],
      shots.map(e=>["#"+e.attack.sequence,attackName(shots,e),idText(e.target.entity),e.end.tick,e.ordinal,
        e.attack.elapsed,e.end.net_tick])));
    info.append(table(["记录","目标索引 / 序列","引用","数值","英雄索引 / 序列","接收刻","同刻顺序","模拟刻","网络刻"],proof));
    const ledger = o.neutral_evidence?.intervals;
    if (ledger) {
      info.append(el("p","按接收时刻核对累计金币，含起点、不含终点。同刻多笔先求和，金额相等不能代替引用。","note"),
        table(["接收区间","累计金币","接收刻","分类金币"],ledger.flatMap(r=>{
          const span = time(r.start.second)+"–"+time(r.end.second);
          const counter = (r.gold_before ?? "缺")+" → "+(r.gold_after ?? "缺");
          return r.receipts.length ? r.receipts.map(p=>[span,counter,p.received.tick,p.gold ?? "未知"]) :
            [[span,counter,"无记录","未知"]];
        })));
    }
    section.append(details("核对每次出手、击杀归属和收款",info));
    return section;
  }
  function neutralEvidence(intervals,hasTargets=false) {
    const section = el("section",undefined,"neutral-check");
    section.append(el("h3","野怪收入能对到哪一步？"),
      el("p","逐秒比较本人野怪金币的累计变化与收到的金币记录。伤害、入账和具体哪一只野怪分别核对。"));
    const list = el("ol",undefined,"neutral-seconds"), proof = [];
    for (const row of intervals) {
      const {start,end,receipts,gold_before:before,gold_after:after} = row;
      const total = key => receipts.reduce((n,r) => n+(r[key] ?? 0),0);
      const gold = total("gold"), damage = total("damage");
      const delta = before === null || after === null ? null : after-before;
      const matched = gold > 0 && gold === delta;
      const difference = gold > 0 && delta !== null && !matched;
      const title = matched ? "核实到账 "+gold+" 金" : difference ?
        "两份记录相差 "+Math.abs(delta-gold)+" 金" : "入账未核实";
      const item = el("li",undefined,matched ? "balanced" : difference ? "different" : "unverified");
      const span = time(start.second)+"–"+time(end.second);
      const change = delta === null ? "缺少"+(before === null && after === null ? "两端" :
        before === null ? "起点" : "终点")+"计数" : delta ? "累计增加 "+delta+" 金" : "累计数未变";
      item.append(el("span",span,"interval"),el("strong",title),
        el("p",damage ? "收到本人对野怪造成 "+damage+" 点伤害的记录" :
          hasTargets ? "本秒分类账未列伤害，逐只记录另看" : "未核到本人的野怪伤害"),
        el("p",change+"，"+(gold ? "金币记录为 "+gold+" 金" : "未见入账记录"),"note"));
      list.append(item);
      const counter = (before ?? "缺")+" → "+(after ?? "缺");
      if (!receipts.length) proof.push([span,counter,"无记录","—","—","—"]);
      for (const r of receipts) proof.push([span,counter,r.damage ?? "未核到",r.gold ?? "未核到",
        r.received.tick,r.received.net_tick]);
    }
    const info = el("div");
    info.append(el("p","按收到记录的时刻分组，含起点、不含终点。同一时刻的记录按类别合计。累计数只比较一次。","note"),
      table(["区间","累计金币","伤害","金币","接收时钟","网络时钟"],proof));
    section.append(list,el("p",hasTargets ?
      "分类收入与逐只实收可能包含同一笔钱，不能相加。核对其中一只时，要求该接收刻的逐笔记录完整，并且整秒分类账与累计增量一致。" :
      "只能核实这一类收入。缺少目标记录，不能把前一秒的伤害和后一秒的金币算成同一刀。","note"),
      details("核对原始计数与接收时刻",info));
    return section;
  }
  function linkTable(links) {
    const names = {assessment:"局面评估",last_hit:"出刀窗口",arrival:"攻击到达",whole_wave:"整波兵线"};
    const yn = v => v === null ? "未知" : v ? "是" : "否";
    return details("核对与原八秒窗口的关联 · "+links.length+" 条",table(
      ["证据","原生时刻","目标相同","标记兵在批内","采样重合","窗口关系","记录标识"],
      links.map(l => [names[l.module],l.exact_tick ? "完全对时" : l.same_second ? "同秒不同 tick" : "不同时刻",
        yn(l.same_target),yn(l.in_wave),l.overlap_samples+" / 9",
        l.same_window ? "同一窗口" : l.covers ? "完整覆盖" : l.overlap_samples ? "部分重合" : "无重合",l.reference])));
  }

  // Use observable facts to offer a question, without scoring an unobserved alternative.
  function compareChoice(answer,first,point) {
    if (!answer) return "你跳过了选择。可以重新盲看，试着先指出一个会改变判断的条件。";
    const prompt = {
      "继续在线":first("leave_wave_area") ? "记录中本人曾离开原兵群附近。当时还有哪些兵能接？" :
        first("attack_lane_creep") ? "记录中有攻击线兵。出手前还需要留意哪些敌人？" : "需要哪些兵线和位置证据才能核对？",
      "向野区移动":point.candidate_actions[1].conditions.some(c => c.reason === "already_in_area") ?
        "开始时本人已在营地范围内。是否有野怪可以接着打？" :
        first("enter_camp_area") ? "记录中有进入营地这一步。怎样区分路过和开始打野？" :
        first("approach_camp") ? "记录中曾靠近营地。你会在哪个位置再看一次库存？" : "动身前需要哪些通路和库存证据？",
      "提前后撤":"即使观察到距离拉开，也无法据此判断撤退意图。你能确认哪条退路？",
      "支援":"相距多远、队友是否交战、能否赶到，这三点你能确认哪些？",
      "暂时观察":"你在等待哪一项新信息？到什么时候还看不到就需要改判？",
      "其他":"把选择拆成可以观察到的第一步。实际记录能支持哪部分？",
      "无法判断":"从缺失条件中挑一项。哪项信息出现后你愿意再做判断？"
    };
    return "你选择了「"+answer+"」。"+prompt[answer];
  }

  function learning(o,point,prior,answer) {
    const step = el("section",undefined,"learning"), t = point.actor.second;
    const first = kind => prior.events.find(e => e.kind === kind);
    const entry = first("enter_camp_area"), visible = first("enemy_visible");
    const death = o.windows.find(w => w.death_evidence === "confirmed");
    const credit = o.events.find(e => e.kind === "lane_gold" && same(e.target,point.focus));
    let fact,ask;
    if (!o.source_present) {
      fact = prior.source_present ? "独立结果记录缺失。请单独核对操作，后续收益和风险未知。" :
        "操作与结果来源均缺失。只能核对决策时的观察。";
      ask = "回到 "+time(t)+"，你已看到哪些资源，哪些还只知道地点？";
    } else if (death) {
      fact = death.span+" 秒窗确认 "+time(death.first_confirmed_death.second)+" 发生死亡。"+
        (visible ? "操作观察在 "+time(visible.end.second)+" 记录到敌方英雄位置。" : "")+
        "这些记录不足以判断死因或当时的选择是否有误。";
      ask = "回到 "+time(t)+"，哪些方向的威胁仍未知？如果敌人靠近，哪些退路或队友支援还需要确认？";
    } else if (o.attack_income) {
      const paid = o.attack_income.targets.filter(t=>t.gold !== null);
      const verified = paid.filter(t=>t.credited_sequence !== null);
      fact = paid.length ? "核到 "+paid.length+" 只野怪的实收，其中有 "+verified.length+" 笔能追到具体出手。"+
        "补刀数和金币跳字本身无法告诉你是哪次攻击打死了目标。" :
        "目前没有核实到具体野怪的实收。缺少记录也可能造成这种结果。";
      ask = prior.events.some(e=>e.attack?.method === "ranged_release") ?
        "下次切换目标前，看看上一发是否仍在飞行。还有哪些单位可能先打到这只野怪？" :
        "下次出手前，先看目标剩余生命、其他伤害来源和自己的退路。";
    } else if (o.neutral_evidence) {
      const sight = first("neutral_observed");
      fact = (entry ? time(entry.end.second)+" 本人进入营地范围。" : "")+
        (sight ? time(sight.end.second)+" 本方看到野怪。" : "")+
        "按类别核对的伤害和金币无法证明哪次普攻完成了击杀，也不能说明营地已经清空。";
      ask = "下次离线时，先看营地里实际露出了什么。要把金币归到某一刀，还缺哪些目标和出手记录？";
    } else if (entry && !first("attack_neutral") && !o.events.some(e => e.kind === "neutral_gold")) {
      // Sampling bounds can differ. Neither endpoint proves the log is complete.
      const end = rows => rows.findLast(r => r.tick !== null)?.second;
      const last = end(o.samples), actionEnd = end(prior.positions);
      fact = time(entry.end.second)+" 进入营地范围。"+
        (actionEnd == null ? "操作采样时刻未知。" : "操作采样截至 "+time(actionEnd)+"。")+
        (last == null ? "结果窗口没有可核对的采样。" : "结果采样截至 "+time(last)+"。")+
        (last == null || last <= entry.end.second ? "无法核对进入后的收入。" :
          "尚无攻击野怪或野怪收入的确认记录，不能据此认定没有打野。");
      ask = "下次动身前，先确认营地里有没有野怪。若队友先到或敌人重新露头，你会在哪一步重新判断？";
    } else if (credit) {
      fact = "独立记录能把 "+credit.amount+" 金币关联到标记兵。仅凭正补计数的增加，无法确认是哪一刀。";
      ask = "下次接近小兵时，同时核对普攻是否就绪、敌方英雄的距离和补完后的退路。";
    } else {
      fact = "当前记录不足以判断行动目的。看见资源不等于玩家已经决定获取资源。";
      ask = "如果看到队友先接线，或视野中出现敌方英雄，哪些条件会让你重新考虑？";
    }
    step.append(el("h3","带到下一局"),el("p",fact),el("p",ask));
    step.append(el("p",compareChoice(answer,first,point)+" 未采取方案的结果仍然未知。","note"));
    return step;
  }

  function windowPicker(grid,windows) {
    // CSS shows all four cards on the desktop. Narrow screens can still compare all.
    const nav = el("div",undefined,"window-picker"), buttons = el("div");
    nav.append(el("p","按窗末生命状态切换详情","note"),buttons);
    const select = index => {
      grid.classList.toggle("single",index !== -1);
      [...grid.children].forEach((card,i) => card.classList.toggle("selected",i === index));
      [...buttons.children].forEach((btn,i) => btn.setAttribute("aria-pressed",String(i ===
        (index === -1 ? windows.length : index))));
    };
    for (const [index,w] of [...windows,null].entries()) {
      const btn = el("button");
      btn.type = "button";
      if (w) btn.append(el("strong",w.span+" 秒"),el("span",life[w.life_end]));
      else btn.textContent = "全部";
      btn.addEventListener("click",() => select(w ? index : -1));
      buttons.append(btn);
    }
    select(0);
    return nav;
  }

  function sequenceReview(o,prior) {
    const panel = el("section",undefined,"joined-sequence");
    const last = rows=>rows.findLast(r=>r.tick !== null)?.second;
    const cutoff = (src,rows)=>!src.source_present || last(rows) == null ? "缺少记录" : "采样至 "+time(last(rows));
    panel.append(el("p","操作"+cutoff(prior,prior.positions)+" · 结果"+cutoff(o,o.samples),"note"));
    if (!o.source_present) return panel;
    const sequence = o.episodes.map(e=>phaseName(e,prior.events)).filter((v,i,all)=>!i || all[i-1]!==v);
    if (o.episodes.some(p=>p.phase !== "unknown"))
      panel.append(el("p",sequence.join(" → "),"phases"));
    for (const p of o.episodes.filter(p=>p.phase==="return_after_clear")) {
      const clear = o.events.find(e=>e.event_id===p.evidence[0]);
      panel.append(el("p","营地 "+clear.site+" · "+time(clear.known.second)+" 有独立清营记录，"+time(p.known.second)+
        (prior.events.some(e=>e.source==="lane")?" 回到线区。":" 回到原兵群附近。")+"接线收益和沿途安全需分别核对。"));
    }
    const attack = prior.events.find(e=>e.kind==="attack_neutral");
    if (attack) {
      const full = o.windows.findLast(w=>w.amounts.neutral_gold.complete && w.end>attack.end.second);
      const lastSample = last(o.samples);
      if (full?.amounts.neutral_gold.value === 0)
        panel.append(el("p",time(attack.end.second)+" 有攻击记录。到 "+time(full.end)+
          " 的完整野怪收入记录为 0 金。不能由此推断攻击没有命中。"));
      else if (lastSample == null || lastSample <= attack.end.second)
        panel.append(el("p","结果采样未覆盖出手之后，无法据此判断这次攻击的收益。","note"));
      else if (!full && !o.attack_income)
        panel.append(el("p","有攻击记录，缺少出手后的完整收入记录。未知不能记成 0 金。","note"));
    }
    return panel;
  }

  function outcome(o,point,prior,answer,includeLesson=true) {
    const article = el("article"), grid = el("div",undefined,"windows");
    article.append(el("h2","后续结果"));
    article.append(sequenceReview(o,prior));
    if (!o.source_present) article.append(el("p","缺少独立结果来源。下方各窗只保留起点，未知不能当作零。","uncertain"));
    if (o.attack_income) article.append(attribution(o,point,prior));
    if (o.neutral_evidence) article.append(neutralEvidence(o.neutral_evidence.intervals,!!o.attack_income));
    if (o.attack_income) article.append(el("h3","核对同一局面的时间窗"),
      el("p","逐笔收入要等累计金币对上后才计入。没有覆盖整个时间窗时，总额仍然未知。","note"));
    else if (o.neutral_evidence) article.append(el("h3","按目标核对各时间窗"));
    article.append(el("p",o.attack_income ?
      "逐秒状态包括起点和终点。终点那一刻才收到的金币，留到下一个区间核对。" :
      "从同一时刻累计，各窗单独核对。起止秒均计入，有帧不保证事件日志齐全。","note"));
    grid.append(...o.windows.map((w,i) => windowCard(w,o.source_present,!!o.neutral_evidence,o.attack_income?.windows[i])));
    article.append(windowPicker(grid,o.windows),grid,el("p","最低生命只统计能核对数值的存活采样。收入只列可归属的线兵与野怪金币，不能把不同窗口相加。","note"));
    if (o.events.length) {
      article.append(timeline(o.events,point));
      if (o.events.some(e => e.kind === "health_decreased") && o.events.some(e => e.kind === "damage_received"))
        article.append(el("p","生命下降与伤害可能来自同一次交战，两项分开核对。","note"));
    }
    if (includeLesson) article.append(learning(o,point,prior,answer));
    article.append(trace(o.samples,true));
    if (o.events.length) article.append(eventProof(o.events,o.detector));
    if (o.links.length) article.append(linkTable(o.links));
    return article;
  }
  return {el,time,showPoint,motion,action,outcome,eventName};
})();
