"use strict";

// Static coaching vocabulary. This module has no access to the retrospective reader.
const MatchGuide = (() => {
  const {route,clock:{rate,origin}} = MatchContract;
  const nextIndex = index => route.find(n=>n>index) ?? route[0];
  const groups = [
    ["兵线处理",["last_hit","hold","push"]],
    ["发育转移",["enter","clear","return","rotate"]],
    ["生存撤退",["retreat","base"]],
    ["对抗支援",["trade","cover","assist"]],
    ["地图目标",["objective"]]
  ];
  const topics = {
    opening:{
      title:"开局接线", question:"第一波兵，你想在哪里接？",
      intro:"走到兵线前沿，留在塔侧，还是先等队友？先选站位，再估双方碰头的时刻。",
      next:"对手第一次露头时，如果辅助已经换路，我能从哪边退回塔侧？",
      times:["meeting","contact"], contrast:"队友是否在身边",
      options:{last_hit:"前沿接兵",hold:"塔侧等线",cover:"与辅助并排",retreat:"退回塔后",rotate:"跟随换路"},
      goals:{sighting:"首次看见对手",meeting:"首波交汇",contact:"本人接触首波",departure:"辅助转离"},
    },
    hit:{
      title:"对线一刀", question:"这只残血兵，先补还是先掩护？",
      intro:"盯住同一只兵。比较直接补、上前换血和原地施法后接兵，再考虑队友是否来得及脱离。",
      next:"从现在的位置出手，弹道到达前兵会不会先死？先掩护还能留下这一刀吗？",
      times:["arrival","credit"], contrast:"普攻射程",
      options:{last_hit:"补目标兵",trade:"前压换血",cover:"施法再接兵"},
      goals:{launch:"对目标出手",arrival:"同一发到达",credit:"同兵致死并收款",increase:"正补曾增加",
        cover_first:"掩护先于出手",escape:"队友脱离",alive:"本人存活"},
    },
    wave:{
      title:"整波管理", question:"留下控线，还是推完这波再走？",
      intro:"比较留下、推完取莲花、配合拉野或先撤。要分开看整波去了哪里、你能不能接到和谁收到钱。",
      next:"辅助离开后，下一波会在哪里交汇？我是能走到那里，还是只能看见兵？",
      times:["pull","reach"], contrast:"上次看到营地的时间",
      options:{hold:"控住本波",push:"推完取莲花",enter:"配合拉野",last_hit:"独收剩余兵"},
      goals:{pull:"两名原兵被带入营地",fight:"原兵与野怪交战",shift:"交汇向己方移 ≥300",reach:"本人接到下一波",credit:"下一波本人实收"}
    },
    exit:{
      title:"离开安全路", question:"再接一波，还是现在转近野？",
      intro:"把去程、清理和回程分开估。也可以换路或回泉。返线后接没接到兵，要看同一趟的证据。",
      next:"离开安全路前，如果清理多花两秒或回程侧翼失去视野，我还要赶下一波吗？",
      times:["enter","clear","return","next_wave"], contrast:"己方一塔是否还在",
      options:{last_hit:"再接一波",enter:"转近野",clear:"清营后返线",return:"赶回原站",base:"回泉补给",rotate:"去另一条路"},
      goals:{leave:"本人离开原站",enter:"进入目标营",clear:"这一趟清营",return:"回到原站",next_wave:"下波到原站",
        catch:"清后返线并接到",fountain:"死后在泉水重现",resupply:"连续回泉并恢复",rotate:"转到别路兵群"},
    },
    support:{
      title:"发育与支援", question:"先收线，还是立刻去支援？",
      intro:"把步行和传送的时间与队友能等多久放在一起。还要看能否换区发育、跟队打塔或转向肉山。",
      next:"传送完成前队友若已撤，落点还能让我接线或离开吗？",
      times:["arrive","participate"], contrast:"现在能否传送",
      options:{last_hit:"收线再刷",rotate:"换区发育",assist:"立即支援",push:"跟队打塔",objective:"争夺肉山"},
      goals:{channel:"开始传送",arrive:"实际到场",participate:"窗口内参与",credit:"本人收到款项",
        ally_left:"队友撤离",objective_end:"目标窗口结束"},
    },
    siege:{
      title:"推进与回守", question:"关键阵亡后，上高、回守还是撤？",
      intro:"先查兵线能否跟上、复活倒计时和退路。对方买活只有后续出现可见记录时才能核实。",
      next:"如果对手现在买活，我还有哪条退路、哪项技能和哪一路兵能掩护撤离？",
      times:["contact","escape"], contrast:"自己的买活条件",
      options:{push:"跟兵上高",assist:"回守己方高地",hold:"继续带线",retreat:"退到坡下",objective:"接触高地目标"},
      goals:{contact:"接触高地目标",defend:"实际回防",spend:"消耗关键技能",escape:"撤到脱离点",alive:"本人存活",buyback:"对手出现买活记录"},
    }
  };
  const sites = {lane:"原站",front:"兵线前沿",tower:"一塔侧",retreat:"后撤点",camp:"近野营地",lotus:"莲花池",
    other:"另一条路",base:"泉水",support:"支援落点",objective:"争夺点",river:"河道",high:"敌方高地",home:"己方高地",flank:"侧翼"};
  const kinds = {
    move:"移动指令",attack:"攻击指令",cast:"施法掩护",teleport:"传送指令",withdraw:"后撤指令",hold:"留线指令",
    walk:"步行转点",push:"推进指令",guard:"回防指令",spot:"对手露头",join:"己方兵到达",opposing:"敌方兵到达",
    station:"本人站位",ally_left:"队友撤离",launch:"攻击出手",impact:"弹道命中",lethal:"致死记录",payment:"本人入账",
    hits:"正补计数",escape:"脱离位置",damage:"造成伤害",taken:"本人承伤",pulling:"原兵位置",neutral:"野怪现身",engaged:"兵与野怪交战",
    next:"兵群位置",position:"本人位置",clear:"营地清空",death:"本人阵亡",spawn:"重新出现",resupply:"补给观察",
    channel:"开始传送",cancel:"传送取消",arrive:"抵达支援点",objective_end:"目标结束",
    fight_end:"交战散去",contact:"建筑受击",defend:"回防接触",spend:"技能消耗",buyback:"敌方买活",
    gap:"观察中断",close:"该时点的日志闭合"
  };
  const unknownText={
    dead:"预排时刻已经阵亡，不能向后借用复活后的行动。",
    missing:"当前本人观察缺失。",
    gap:"观察中断，不能跨断点补成连续行动。",
    unsealed_credit:"已见收款。还要核对同秒是否有另一笔款，以及这一发到收款之间是否中断。",
    incomplete:"到本窗口截止时仍缺完整依据。",
    buyback:"对手买活没有可确认记录，不能据此判定没有买活。",
    arrival:"同一兵的发次和到达证据不齐，只能回看出手。",
    credit:"目标、归属或可确认回执尚未对齐。只看总金额不能证明这一笔。",
    arrive:"缺少可核的通道或步行与落点记录，不能只按指令算到场。",
    participate:"到场、有效伤害和此前交战是否已经结束，尚有一项没有核实。",
    cover_first:"需要掩护与出手两个时刻，同一采样点不能判断先后。",
    shift:"同一路的下一批双方兵没有唯一对上。",alive:"窗尾缺少完整生死记录。",
    escape:"没有足够的撤离记录，不能靠撤退指令证明脱离。",
    increase:"缺少能确认变化的计数。",reach:"兵批混杂或交汇时没有本人坐标。",
    pull:"原兵成员没有连续对上。",fight:"缺相同成员与野怪的交战依据。",
    catch:"同一趟的进营、回程或收款链条尚未闭合。"
  };
  const statuses = {yes:"已证实",no:"未达到",unknown:"未知",conflict:"冲突"};
  const predict = {yes:"预计能",no:"预计不能",unknown:"暂不判断"};
  const seconds = n => n===null ? "未知" : n+" 秒";
  const time = t => [Math.floor(t/60), t%60].map(x=>String(x).padStart(2,"0")).join(":");
  const stamp = t => time(t[0])+(t[1]%rate===origin ? "" : " ＋"+(t[1]-rate*t[0]-origin)+" 步");
  const yes = (v,y="有",n="无")=>v===null ? "未知" : v ? y : n;
  const value = (v,suffix="")=>v===null ? "未知" : v+suffix;
  const where = xy=>xy ? "("+xy.join("，")+")" : "坐标未知";
  const meters = (a,b)=>a&&b ? Math.hypot(a[0]-b[0],a[1]-b[1]) : null;
  const age = a=>a.camp_seen===null ? "未知" : a.clock[0]===a.camp_seen ? "当前可见" : (a.clock[0]-a.camp_seen)+" 秒前可见";
  // Only shorten a lower bound for display. Compare deadlines in full precision.
  const travel = (a,to,from=a.xy)=>from && to && a.speed ? meters(from,to)/a.speed : null;
  const walk = t=>t===null ? "步行下界未知" :
    "步行至少 "+(t<1?(Math.floor(t*100)/100).toFixed(2):(Math.floor(t*10)/10).toFixed(1))+" 秒";
  const eta = (a,to)=>walk(travel(a,a.sites[to]));
  const same = (a,b)=>!!a && !!b && a[0]===b[0] && a[1]===b[1];
  const ally = p=>p.state.units.find(u=>u.kind==="hero" && u.team===p.item.team);
  const opponent = p=>p.state.units.find(u=>u.kind==="hero" && u.team!==p.item.team);
  const target = p=>p.state.units.find(u=>same(u.entity,p.state.target) && u.team===5-p.item.team &&
    (p.item.topic!=="hit" || u.kind==="lane" && u.batch!==null && u.batch===p.state.batch) &&
    (p.item.topic!=="siege" || u.kind==="building" && same(u.xy,p.state.sites.high)));
  const location = (a,xy)=>sites[Object.keys(a.sites).find(k=>same(xy,a.sites[k]))] || where(xy);
  const members = p=>p.state.units.filter(u=>u.kind==="lane" && u.batch!==null && u.batch===p.state.batch);
  const wave = p=>{
    const units=members(p);
    const own=units.filter(u=>u.team===p.item.team).length;
    return units.length ? "本方 "+own+" 只，对方 "+(units.length-own)+" 只" : "当前无可确认的兵群";
  };
  const teammate = p=>{
    const u=ally(p),a=p.state;
    return u ? "队友在"+location(a,u.xy) : "接应位置未知";
  };
  const threat = p=>{
    const last=p.state.seen.reduce((recent,u)=>!recent || u.at[1]>recent.at[1]?u:recent,null);
    if (!last) return "没有可用的过去露头记录";
    return (p.item.second-last.at[0])+" 秒前在"+location(p.state,last.xy)+"看见对手 "+
      last.entity.join("/")+"，现在位置未知";
  };
  const escape = p=>p.state.route===null ? "撤路情况未知" : yes(p.state.route,"当前撤路未封","当前撤路被封");
  function factors(p) {
    const a=p.state, t=target(p), enemy=opponent(p);
    if (a.status!=="alive") return [
      ["当前观察",a.status==="dead" ? "已阵亡。保留这个预排时刻，不能给出活着时的行动判断。" : "这一秒没有本人观察。可以跳过选择，继续检查哪些证据缺失。",true],
      ["判断边界","保留本题，不用之后的资源、位置或队友状态填补此刻。"]
    ];
    switch(p.item.topic) {
      case "opening":return [
        ["兵线与接应",wave(p)+"。"+teammate(p)+"。"],
        ["前沿和撤离","到前沿"+eta(a,"front")+"。"+escape(p)+"。"],
        ["还没看见什么",threat(p)+"。看不见敌人不能证明无人绕后。",true]
      ];
      case "hit":return [
        ["残血目标",t ? "兵 "+t.entity.join("/")+" 剩 "+t.hp+" 生命，距离 "+Math.round(meters(a.xy,t.xy))+" 单位，射程 "+value(a.attack_range," 单位")+"。" : "目标身份或生命未知。"],
        ["出手与技能","普攻"+yes(a.ready,"就绪","未就绪")+"，掩护技"+yes(a.skill,"可用","不可用")+"。"+teammate(p)+"。"],
        ["压上去的风险",threat(p)+"。检查掩护后再出手的余量。",true]
      ];
      case "wave":return [
        ["当前一波","第 "+value(a.batch)+" 批，"+wave(p)+"。"+teammate(p)+"。"],
        ["拉野与接线","营地"+age(a)+"。预计下波还要 "+seconds(a.wave_eta)+"。",a.camp_seen!==a.clock[0]],
        ["防止误判","兵群靠近不等于本人到场。"+escape(p)+"。",true]
      ];
      case "exit":return [
        ["能否多接一波","一塔"+yes(a.tower,"仍在","已掉")+"。"+wave(p)+"，下波预计 "+seconds(a.wave_eta)+"。"],
        ["近野与接应","营地"+age(a)+"。到营地中心"+eta(a,"camp")+"。"+teammate(p)+"。"],
        ["侧翼与退路",threat(p)+"。"+escape(p)+"。",true]
      ];
      case "support":return [
        ["最早到场","到支援落点"+eta(a,"support")+"。传送"+yes(a.tp,"可用","暂不可用")+"，落点"+yes(a.landing,"成立","不成立")+"。"+
          (a.tp && a.landing && a.tp_min!==null ? "若立刻开始，至少 "+seconds(a.tp_min)+"。" : "暂不能按传送计时。"),
          !a.tp || !a.landing || a.tp_min===null],
        ["队友与目标",teammate(p)+"，预计能坚持 "+seconds(a.ally_eta)+"。"+
          (enemy?"可见对手 "+enemy.entity.join("/")+" 在"+location(a,enemy.xy)+"。":"")+
          "目标窗口 "+seconds(a.objective_eta)+"。"],
        ["留线机会",wave(p)+"。"+escape(p)+"。"+threat(p)+"。到场不代表还能参战。",true]
      ];
      case "siege":return [
        ["复活窗口","存活人数为己方 "+value(a.allies)+" 人、对方 "+value(a.enemies)+" 人。关键对手预计 "+seconds(a.respawn)+" 后复活。"],
        ["兵线与技能",wave(p)+"。关键技"+yes(a.skill,"可用","不可用")+"，高地目标"+(t?"当前可见":"状态未知")+"。"],
        ["买活和退路","本人买活"+yes(a.buyback,"可用","不可用")+"，敌方买活未知。"+escape(p)+"。"+threat(p)+"。",true]
      ];
    }
  }
  const destinations = {
    last_hit:"front",hold:"lane",push:"front",enter:"camp",clear:"camp",return:"lane",rotate:"other",base:"base",
    trade:"front",cover:"lane",retreat:"retreat",assist:"support",objective:"objective"
  };
  function destination(topic,code) {
    return ({
      opening:{hold:"tower"},wave:{push:"lotus",last_hit:"lane"},support:{push:"objective",last_hit:"lane"},
      exit:{last_hit:"lane"},siege:{push:"high",assist:"home",objective:"high"}
    })[topic]?.[code] ?? destinations[code];
  }

  function approach(p,code,to) {
    const a=p.state, topic=p.item.topic;
    if (a.status!=="alive") return {to:sites[to],walk:"步行下界未知"};
    if (topic==="opening" && code==="cover") {
      const u=ally(p);
      return {to:u?"队友当前位置 · "+location(a,u.xy):"队友位置未知",walk:walk(travel(a,u?.xy))};
    }
    if (topic==="hit" && code==="last_hit") {
      const u=target(p);
      const distance=u && a.attack_range!==null ? meters(a.xy,u.xy)-a.attack_range : null;
      return {to:"能攻击目标兵的位置",walk:distance===null?"步行下界未知":
        distance<=0?"目标已在射程内，无需前移":
        "若目标不动，需靠近约 "+Math.round(distance)+" 单位，"+walk(a.speed?distance/a.speed:null)};
    }
    if (topic==="exit" && code==="return")
      return {to:sites.lane,walk:"假设从营地中心回到原站，"+walk(travel(a,a.sites.lane,a.sites.camp))};
    if (to==="camp") return {to:sites.camp+"中心",walk:eta(a,to)};
    if (same(a.xy,a.sites[to])) return {to:sites[to],walk:"已在这里，其余操作耗时未知"};
    return {to:sites[to],walk:eta(a,to)};
  }

  function deadline(check,mode,duration,limit,end) {
    if (duration===null || end===null) {
      check(duration===null?mode+"未知，无法比较"+limit:limit+"未知，无法与"+mode+"比较",null);
      return;
    }
    const within=duration<=end;
    check(mode+(within?"未超过":"超过")+limit+" "+seconds(end),within);
  }

  function support(a,code,to,check) {
    const foot=travel(a,a.sites[to]);
    deadline(check,"步行下界",foot,"目标窗口",a.objective_eta);
    if (code!=="assist") {
      check("暂按争夺点估时，"+(code==="push"?"塔":"肉山")+"的实际位置和状态未知",null);
      if (code==="push") check("争夺点附近能否有己方兵跟上",null);
      return;
    }
    deadline(check,"步行下界",foot,"队友预计能等的时间",a.ally_eta);
    check("传送"+yes(a.tp,"可用","不可用"),a.tp);
    check("支援落点"+yes(a.landing,"成立","不成立"),a.landing);
    if (!a.tp || !a.landing) return;
    if (a.tp_min===null) {
      check("传送耗时下界未知",null);
      return;
    }
    const mode="传送下界 "+seconds(a.tp_min);
    deadline(check,mode,a.tp_min,"队友预计能等的时间",a.ally_eta);
    deadline(check,mode,a.tp_min,"目标窗口",a.objective_eta);
  }

  function trip(a,check) {
    const out=travel(a,a.sites.camp), back=travel(a,a.sites.lane,a.sites.camp);
    const duration=out===null || back===null ? null : out+back;
    deadline(check,"到营地中心再折返的步行下界",duration,"下波预计到达时间",a.wave_eta);
    check("清营、收款及回程绕路要另留多久",null);
  }

  function conditions(p,option) {
    const a=p.state, code=option.code, topic=p.item.topic, to=destination(topic,code);
    const result=[], t=target(p), friend=ally(p);
    function check(text,flag){result.push({text,flag});}
    if (a.status!=="alive") {
      if (a.status==="dead") check("本人已阵亡，暂时无法执行",false);
      else check("本人位置和行动状态不可用",null);
    } else {
      const pull=topic==="wave" && code==="enter";
      if (["last_hit","hold"].includes(code) || pull || code==="push" && topic!=="support") {
        const team=pull || code==="push" && topic==="siege"?p.item.team:5-p.item.team;
        check(wave(p),members(p).some(u=>u.team===team) || null);
      }
      if (["last_hit","trade","push","clear"].includes(code) || topic==="hit" && code==="cover")
        check("普攻"+yes(a.ready,"就绪","未就绪"),a.ready);
      if (topic==="hit" && ["last_hit","cover"].includes(code)) {
        const inside=t && a.attack_range!==null ? meters(t.xy,a.xy)<=a.attack_range : null;
        check(inside===null?"目标兵位置或射程未知":yes(inside,"目标在射程内","必须先靠近目标兵"),inside);
      }
      if (code==="trade") {
        const enemy=opponent(p);
        check(enemy?"换血目标在"+location(a,enemy.xy):"换血目标当前位置未知",enemy?true:null);
      }
      if (["enter","clear"].includes(code)) {
        // Only the departure bridge registers a camp radius. In sparse
        // chapters the source identifies the camp by its fixed point.
        const radius=topic==="exit"?180:0;
        const stocked=a.camp_seen===a.clock[0] && a.units.some(u=>
          u.kind==="neutral" && meters(u.xy,a.sites.camp)<=radius);
        check(stocked?"近野营地当前可见野怪":"近野营地"+age(a)+"，库存未知",stocked||null);
      }
      if (["cover","assist","trade","objective"].includes(code) || pull || code==="rotate" && topic==="opening") {
        const here=friend && same(friend.xy,a.sites[to]);
        check(teammate(p)+(here?"":"，能否及时配合待核实"),here||null);
      }
      if (code==="retreat" || code==="cover" && topic!=="opening" || topic==="siege" && to==="high")
        check("关键技"+yes(a.skill,"可用","不可用"),a.skill);
      if (topic==="wave" && code==="push") check("推完兵线要多久，莲花是否还在",null);
      if (topic==="exit") {
        if (["clear","return"].includes(code)) trip(a,check);
        if (["last_hit","clear","return"].includes(code)) check("己方一塔"+yes(a.tower,"仍在","已掉"),a.tower);
        if (code==="last_hit") check(a.wave_eta===null?"下波到达时间未知":
          "下波预计 "+seconds(a.wave_eta)+"后到，到时能否接到",null);
      }
      if (code==="rotate") check("别路资源能否留到到场",null);
      if (code==="base") check("补给后重返资源区的时间",null);
      if (topic==="support" && ["assist","push","objective"].includes(code)) support(a,code,to,check);
      if (topic==="siege") {
        check("本人买活"+yes(a.buyback,"可用","不可用"),a.buyback);
        check("对手是否买活",null);
        if (to==="high") {
          check(t?"高地目标当前可见":"高地目标状态未知",t?true:null);
          deadline(check,"步行下界",travel(a,a.sites.high),"关键对手预计复活时间",a.respawn);
        }
      }
      if (a.seen.length)check(threat(p),null);
      check(escape(p),a.route);
    }
    return {...approach(p,code,to),result};
  }
  function event(e) {
    const suffix = e.value===null ? "" :
      e.kind==="gap" ? ["缺少原始 tick","本方观察未知","记录提前结束"][e.value] ?? "断点" :
      ["launch","impact","lethal"].includes(e.kind) ? "第 "+e.value+" 发" :
      e.kind==="payment" ? "+"+e.value+" 金" :
      e.kind==="hits" ? e.value+" 刀" :
      ["spend","cast","resupply"].includes(e.kind) ? e.value+" 魔法" :
      ["damage","taken","engaged","defend","contact"].includes(e.kind) ? e.value+" 点伤害" :
      ["next","spot","neutral","position"].includes(e.kind) ? e.value+" 生命" : String(e.value);
    return [kinds[e.kind] ?? e.kind,sites[e.site],suffix].filter(Boolean).join(" · ");
  }
  return {topics,groups,route,nextIndex,kinds,statuses,unknownText,predict,sites,factors,conditions,event,time,stamp,seconds,value,where,yes,same,age,threat};
})();
