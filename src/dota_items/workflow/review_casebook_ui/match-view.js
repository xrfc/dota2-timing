"use strict";

// Present evidence only at the step it belongs to. A choice never enters a request.
const MatchView=(()=>{
  const g=MatchGuide, $=id=>document.getElementById(id);
  const {actionSeconds,spans,clock:{rate}}=MatchContract;
  const fullSpan=spans.at(-1);
  const steps=["看局面","做判断","看操作","核结果","找依据","下一局"];
  const commands=["做出判断 →","确认选择，看操作 →","揭晓实际结果 →","逐条找依据 →","带到下一局 →","下一题 →"];
  const hints=[
    "只展示当时己方能看见的内容。操作与结果仍封存。",
    "可以只猜结果、只选走法，或两项都选。切题会清除本页作答。",
    "指令只说明做过什么，下一步再核对是否抵达或取得收益。",
    "时间窗互相重叠，请勿累加。预估和选择都没有对错分数。",
    "点记录回看发生与确认时刻。没有观察的秒不补位置。",
    "合成故事只供练习。你没有选择的路线，后果仍未知。"
  ];
  function el(tag,text,cls) {
    const node=document.createElement(tag);
    if (text!==undefined) node.textContent=text;
    if (cls) node.className=cls;
    return node;
  }
  function button(label,fn,cls="") {
    const b=el("button",label,cls); b.type="button"; b.onclick=fn; return b;
  }
  function fact(label,text,warn=false) {
    const box=el("div",undefined,"fact"+(warn?" caution":""));
    box.append(el("b",label),el("p",text));
    return box;
  }
  function details(label,cls="") {
    const item=el("details",undefined,cls);
    item.append(el("summary",label));
    return item;
  }
  function focus(node,top=node) {
    node.focus({preventScroll:true});
    top.scrollIntoView({block:"start",behavior:"instant"});
  }
  const phone=()=>matchMedia("(max-width:819px)").matches;
  const offset=(p,t)=>"+"+(t[0]-p.item.second)+" 秒 · "+g.stamp(t);
  const latest=(events,field)=>events.reduce((a,b)=>a[field][1]>=b[field][1]?a:b)[field];
  const timeline=s=>[...s.a.events,...s.o.events].sort((x,y)=>x.occurred[1]-y.occurred[1]||x.id.localeCompare(y.id));
  const unchosen="没走的路线缺少实际后果，只能比较条件和机会成本。";
  const panel=()=>$("panel");
  const orderEvents=s=>s.a.events.filter(e=>e.index===s.item.index && e.life===s.p.state.life);
  const chosen=s=>s.labels.filter(o=>s.choices.includes(o.code)).map(o=>title(s,o)).join("、") ||
    (s.guess?"只预判结果":"跳过作答");
  const title=(s,o)=>s.topic.options[o.code]||o.label;
  const pts=p=>p.item.team===2?"天辉":"夜魇";
  function startingPositions(s) {
    const a=s.p.state, start=a.starting_pair;
    if(!start || s.step!==0)return;
    const partner=a.units.find(u=>u.kind==="hero" && u.team===s.item.team && g.same(u.entity,start.ally));
    const swap=partner && !g.same(start.actor_xy,start.ally_xy) && g.same(start.actor_xy,partner.xy) &&
      g.same(start.ally_xy,a.xy) && [start.actor_xy,start.ally_xy].every(xy=>
        g.same(xy,a.sites.lane)||g.same(xy,a.sites.other));
    const text=swap?"两人在两条路上的站位已互换。途中走法未知。":
      partner?"两次站位只能核对端点，途中走法未知。":"此前看见队友，现在位置未知。";
    const box=el("div",undefined,"starting-pair");
    const toggle=button("",()=>{
      const initial=!s.cursor?.initial;
      s.cursor=initial?{initial:true,at:start.clock[0]}:null;
      MatchMap.render(s.p,null,s.cursor?.at,initial);
      label(initial);
    },"text");
    toggle.id="opening-map";
    toggle.setAttribute("aria-controls","map");
    const label=initial=>{
      toggle.textContent=initial?"返回 "+g.time(s.item.second)+" 的局面":"看 "+g.time(start.clock[0])+" 的双人站位";
      toggle.setAttribute("aria-pressed",String(initial));
    };
    label(false);
    box.append(toggle,el("p",text,"note"));
    $("source").prepend(box);
  }
  function observation(s) {
    const p=s.p,a=p.state;
    $("side").textContent=pts(p)+" · 卓尔游侠";
    $("hero").textContent="一号位练习 · "+(a.status==="alive"?"存活":a.status==="dead"?"阵亡":"视角未知");
    $("stats").replaceChildren(el("small",g.time(s.item.second)+" 决策时的数值","stats-at"),
      ...[["生命",a.health],["魔法",a.mana],["正补",a.hits],["金钱",a.gold]].map(([k,v])=>{
      const box=el("div");
      box.append(el("small",k),el("b",g.value(v)));
      return box;
    }));
    const d=details("当时的单位、位置与时钟","evidence");
    const kind={hero:"英雄",lane:"线兵",neutral:"野怪",building:"建筑"};
    const uText=u=>u.entity.join("/")+" · "+(u.team===4?"中立":u.team===p.item.team?"己方":"对方")+kind[u.kind]+
      " · "+u.hp+" 生命 · "+g.where(u.xy)+(u.batch!==null?" · 兵批 "+u.batch:"");
    d.append(el("p","本场 "+p.item.match_id+" · "+pts(p)+" · 匿名槽 "+p.item.player_slot+
      " · 本人实体 "+(a.actor?.join("/")??"未知")+" · 生命段 "+a.life+" · "+g.where(a.xy)));
    d.append(el("p","决策 "+g.time(a.clock[0])+" · 模拟 tick "+a.clock[1]+" · 网络 tick "+a.clock[2]));
    if(a.starting_pair) {
      const b=a.starting_pair;
      d.append(el("p",g.time(b.clock[0])+" 起始采样，模拟 tick "+b.clock[1]+" · 网络 tick "+b.clock[2]+
        "。本人 "+b.actor.join("/")+" "+g.where(b.actor_xy)+"，队友 "+b.ally.join("/")+" "+g.where(b.ally_xy)+"。"));
    }
    d.append(el("p","移动速度 "+g.value(a.speed," 单位/秒")+" · 射程 "+g.value(a.attack_range," 单位")+" · 营地"+g.age(a)));
    for (const u of a.units) d.append(el("p",uText(u)));
    for (const seen of a.seen)
      d.append(el("p",g.time(seen.at[0])+" 最后看见 "+seen.entity.join("/")+" · "+g.where(seen.xy)+"，当前行踪未知。"));
    d.append(el("p","演练来源 "+p.schema+" · "+a.source,"break"));
    d.append(el("p","已预排的相邻秒来自同一视角。没有逐帧观察的时间只可跳转。"));
    $("source").replaceChildren(d);
    startingPositions(s);
    $("seek").replaceChildren();
    $("back").hidden=!phone() && s.step!==4;
    MatchMap.render(s.p);
  }
  function start(s) {
    panel().append(el("p",s.topic.intro,"intro"));
    const facts=el("div",undefined,"facts");
    for (const row of g.factors(s.p)) facts.append(fact(...row));
    panel().append(facts);
    const note=details("这次先检验什么？");
    const f=s.p.forecast;
    note.append(el("p","已锁定的问题是「"+s.topic.goals[f.goal]+"」，窗口 "+f.span+" 秒。揭晓后会对照简化条件的初判。","note"));
    note.append(el("p","不为行动排序，也没有模型胜率。地图距离是直线下界，未知通路仍可能被封。","note"));
    panel().append(note);
  }
  function balance(s,option) {
    const info=g.conditions(s.p,option), box=el("article",undefined,"balance");
    box.append(el("h3",title(s,option)+" · "+info.to));
    box.append(el("p",info.walk+"。按当前移速直线计算，实际耗时上界未知。"));
    for (const [flag,name] of [[true,"支持"],[false,"阻碍"],[null,"未知"]]) {
      const items=info.result.filter(i=>i.flag===flag).map(i=>i.text);
      const row=el("p");
      row.append(el("strong",name+"　"),items.join("，")||(
        flag===false?"暂未观察到直接阻碍":flag===true?"当前支持证据不足":"实际路径、敌方反应与后果"));
      box.append(row);
    }
    box.append(el("p","可能收益为"+option.benefit+"。代价是"+option.cost+"，还要留意"+option.risk+"。"));
    box.append(el("p","改判条件　"+option.reconsider+"。"));
    return box;
  }
  function decide(s) {
    const locked=!!s.a;
    const lead=el("p",locked?"你的选择　"+chosen(s):"也可以选走法。可多选，再点取消。","note");
    const groups=el("div",undefined,"groups"), explanation=el("div"), all=[];
    const inputs=el("div");
    const estimates=el("div",undefined,"estimates");
    function refresh() {
      const active=all.filter(([o])=>s.choices.includes(o.code));
      for(const [o,b] of all) b.setAttribute("aria-pressed",String(s.choices.includes(o.code)));
      explanation.replaceChildren(...active.map(([o])=>balance(s,o)));
      inputs.hidden=!active.length;
      $("next").disabled=!locked && !active.length && !s.guess;
    }
    for (const [label,codes] of g.groups) {
      const group=el("div",undefined,"group");
      group.setAttribute("role","group"); group.setAttribute("aria-label",label);
      group.append(el("span",label));
      for(const code of codes) {
        const o=s.labels.find(x=>x.code===code);
        const b=button(title(s,o),()=>{
          s.choices=s.choices.includes(code)?s.choices.filter(x=>x!==code):[...s.choices,code];
          refresh();
        });
        b.dataset.option=code;
        b.title=o.label+" · "+o.timing;
        b.disabled=locked;
        all.push([o,b]); group.append(b);
      }
      groups.append(group);
    }
    for (const key of s.topic.times) {
      const label=el("label",s.topic.goals[key]+"（秒）");
      const input=el("input");
      input.type="number"; input.min=0; input.max=360; input.step=1; input.inputMode="numeric";
      input.placeholder="可跳过"; input.autocomplete="off"; input.disabled=locked;
      input.dataset.estimate=key; input.value=s.times[key]??"";
      input.oninput=()=>{s.times[key]=input.value;};
      label.append(input); estimates.append(label);
    }
    const why=el("label","我会因为什么改变选择？（可选）","practice-input");
    const reason=el("textarea"); reason.maxLength=360; reason.autocomplete="off"; reason.spellcheck=false;
    reason.id="reason"; reason.disabled=locked; reason.value=s.reason; reason.oninput=()=>{s.reason=reason.value;};
    why.append(reason);
    inputs.append(el("p","都从决策时刻算起，填 0 至 360 的整秒数。","practice-input"),estimates,why);
    panel().append(MatchCoachView.prompt(s,refresh),lead,groups,explanation,inputs); refresh();
  }
  function choice(s) {
    const what=el("div",undefined,"facts");
    what.append(fact("你的判断",chosen(s)+(s.reason?"。"+s.reason:"")));
    return what;
  }
  function action(s) {
    panel().append(choice(s));
    const list=el("ol",undefined,"commands");
    const {locate}=locator(s,orderEvents(s),actionSeconds);
    locate(0);
    for (const e of orderEvents(s)) {
      const row=el("li");
      const follow=button("定位指令 ↗",()=>locate(e.occurred[0]-s.item.second,e.id,true),"text");
      follow.dataset.command=e.id;
      row.append(el("time",g.stamp(e.occurred)),g.event(e),follow);
      if (e.target) row.append(el("p","目标实体 "+e.target.join("/"),"note"));
      row.append(el("p","最早确认 "+g.stamp(e.known)+" · "+e.id,"note"));
      list.append(row);
    }
    panel().append(list.children.length?list:fact("动作未知","本题前 "+actionSeconds+" 秒没有可确认的本人指令。",true));
    panel().append(el("p","这里只核对本人前 "+actionSeconds+" 秒内可确认的本题操作。指令本身不能证明执行成功。","note"));
  }
  const color=status=>({yes:"good",no:"warm",conflict:"bad",unknown:"silent"})[status];
  const unknownReason=(s,key,v)=>{
    if(v.status==="conflict")return "证据互相冲突，需先检查实体代次、来源或重复支付。";
    if(v.status!=="unknown")return "";
    const reason=MatchOutcomes.unresolved(s.p,key,v,timeline(s));
    return g.unknownText[reason];
  };
  function proof(s,goal,v,jump) {
    const section=el("div"), row=el("div",undefined,"result-row");
    const text=s.topic.goals[goal],status=g.statuses[v.status];
    row.append(el("span",text),el("strong",status,color(v.status)));
    const b=button("依据 ↗",()=>jump(v.refs.at(-1),goal),"text");
    b.setAttribute("aria-label",text+" · "+s.span+" 秒内 · "+status+" · 找依据");
    b.dataset.proof=goal;
    row.append(b);section.append(row);
    const note=unknownReason(s,goal,v);
    if(note)section.append(el("p",note,"note"));
    if(goal==="credit" && s.item.topic==="hit" && v.status==="yes")
      section.append(el("p","核到这笔钱后，还要等这一秒的记录收齐，才能排除同一只兵的重复收款。","note"));
    return section;
  }
  function compare(s,jump) {
    const box=el("section",undefined,"card compare"), list=timeline(s);
    const w=s.o.windows.at(-1), scope=w.span+" 秒全窗";
    const deadline=s.p.state.clock[1]+rate*s.span;
    box.append(el("h2","你的估时与可确认时刻 · "+scope),
      el("p","上方按 "+s.span+" 秒核对。这里从起点看满 "+w.span+" 秒，每秒 "+rate+" 个模拟步。点检查点查看全窗依据。","note"));
    function row(values,cls="") {
      const r=el("div",undefined,"comparison "+cls);
      for(const v of values)r.append(typeof v==="string"?el("span",v):v);
      box.append(r);
    }
    row(["检查点","我估计","实际发生","最早确认"],"labels");
    for(const k of s.topic.times) {
      const v=w.goals[k];
      const refs=list.filter(e=>v.refs.includes(e.id));
      const observed=v.status==="yes" && refs.length;
      const occurrence=observed && latest(refs.filter(e=>e.kind!=="close"),"occurred");
      const known=observed && latest(refs,"known");
      const confirmation=el("span",observed?offset(s.p,known):"—");
      const late=observed && known[1]>deadline?"晚于 "+s.span+" 秒窗":"";
      if (late) confirmation.append(el("small",late,"late"));
      const b=button(s.topic.goals[k]+" ↗",()=>jump(v.refs.at(-1),k,w.span),"text");
      b.dataset.estimateProof=k;
      b.setAttribute("aria-label",[s.topic.goals[k],scope,g.statuses[v.status],late,"找依据"].filter(Boolean).join(" · "));
      row([b,s.times[k]?s.times[k]+" 秒":"未估时",
        observed?offset(s.p,occurrence):g.statuses[v.status],confirmation]);
    }
    return box;
  }
  function outcome(s,jump,attacks) {
    const f=s.p.forecast, verdict=s.o.windows.find(w=>w.span===f.span).goals[f.goal];
    const {locate}=locator(s,timeline(s),fullSpan);
    locate(0);
    panel().append(MatchCoachView.comparison(s,verdict,jump,unknownReason(s,f.goal,verdict)));
    const pills=el("div",undefined,"pills"), body=el("div");
    pills.setAttribute("role","group");pills.setAttribute("aria-label","选择核对窗口");
    function choose(w) {
      s.span=w.span;
      for(const btn of pills.children)btn.setAttribute("aria-pressed",String(Number(btn.dataset.span)===w.span));
      body.replaceChildren();
      for (const key of Object.keys(s.topic.goals)) body.append(proof(s,key,w.goals[key],jump));
      const amount=w.cash===null?"未知":(w.complete?"":"至少 ")+w.cash+" 金";
      body.append(el("p","本题回执合计 "+amount+" · 正补首尾变化 "+(w.hit_delta===null?"未知":"+"+w.hit_delta)+
        (w.complete?"。":"。部分记录可能晚到或缺失。"),"practice-input"));
      body.append(el("p",unchosen,"note"));
      $("expanded").replaceChildren(compare(s,jump));
      if (s.item.topic==="wave") {
        const wave=MatchWaveView.create({item:s.item,state:s.p.state,events:timeline(s)},w.span*rate);
        const inspect=button("核对整波经过 ↓",()=>focus(wave),"text");
        inspect.dataset.wave="open";
        const extra=el("div"), note=el("p","","note");
        note.setAttribute("role","status");
        note.dataset.attack="status";
        async function open(event) {
          if(extra.firstChild)return focus(extra.firstChild);
          event.currentTarget.after(note);
          more.disabled=below.disabled=true;
          note.textContent="正在核对本题的出刀依据…";
          try {
            const panel=await attacks(s);
            if(!extra.isConnected)return;
            extra.replaceChildren(panel);
            note.textContent="";
            focus(panel);
          } catch {
            if(extra.isConnected)note.textContent="本题的补充记录未能核实。可重试，或重新进入本题。";
          } finally {
            more.disabled=below.disabled=false;
          }
        }
        const more=button("核对交汇后的出刀 ↓",open,"text");
        more.dataset.attack="open";
        const below=button("继续核对出刀与收款 ↓",open,"text");
        body.append(inspect,more);
        $("expanded").prepend(wave,below,extra);
      }
    }
    for (const w of s.o.windows) {
      const b=button(w.span+" 秒",()=>choose(w));
      b.dataset.span=w.span;pills.append(b);
    }
    panel().append(pills,body); choose(s.o.windows.find(w=>w.span===(s.span||f.span)));
  }
  function raw(s,v,key,span) {
    const box=el("div");
    const caption=el("h3",s.topic.goals[key]+" · "+span+" 秒内 · "+g.statuses[v.status]);
    caption.id="proof-caption";
    $("witness").setAttribute("aria-describedby",caption.id);
    box.append(caption,el("p",unknownReason(s,key,v)||"以下记录共同支持这一项，点击后核对位置和时钟。","note"));
    return box;
  }
  function locator(s,all,limit) {
    const seek=$("seek"), ticker=el("div",undefined,"ticker");
    const inspect=el("div"); inspect.id="witness"; inspect.tabIndex=-1;
    const slider=el("input");slider.type="range";slider.min=0;slider.max=limit;slider.step=1;
    slider.setAttribute("aria-label","从本题起点逐秒定位");
    const time=el("output"), minus=button("−",()=>locate(+slider.value-1)), plus=button("+",()=>locate(+slider.value+1));
    minus.setAttribute("aria-label","前一秒");plus.setAttribute("aria-label","后一秒");
    slider.oninput=()=>locate(Number(slider.value));
    ticker.append(minus,slider,plus,time);
    seek.replaceChildren(ticker,inspect);
    const points=[];
    function locate(t,id=null,move=false) {
      t=Math.max(0,Math.min(limit,t));
      const at=s.item.second+t;
      const target=id ? all.find(e=>e.id===id) : !t ? null : all.find(e=>e.occurred[0]===at && e.index===s.item.index && e.kind!=="close");
      slider.value=t;time.textContent=g.time(at);slider.setAttribute("aria-valuetext",time.textContent);
      minus.disabled=!t;plus.disabled=t===limit;
      s.cursor={event:target,at};
      MatchMap.render(s.p,target,at);
      inspect.replaceChildren();
      for (const [btn,k] of points) {
        if (target && target.id===k)btn.setAttribute("aria-current","true");
        else btn.removeAttribute("aria-current");
      }
      if (target) {
        inspect.dataset.eid=target.id;
        const data=el("dl",undefined,"moments");
        for (const [caption,k] of [["发生","occurred"],["接收","received"],["能确认","known"]]) {
          const stamp=target[k], cell=el("div"), v=el("dd",g.time(stamp[0]));
          v.append(el("small","刻 "+stamp[1]),el("small","包 "+stamp[2]));
          cell.append(el("dt",caption),v);data.append(cell);
        }
        const obj=target.target?" · 对象 "+target.target.join("/"):"";
        inspect.append(el("h3",g.event(target)),data,el("p","来源 "+target.id+" · 本人 "+target.actor.join("/")+
          " · 生命段 "+target.life+obj+" · "+g.where(target.xy),"evidence"));
        if(target.batch!==null)inspect.append(el("p","兵批或地点批次 "+target.batch+" · "+g.time(s.item.second)+" 起题","evidence"));
        if(target.kind==="close")inspect.append(el("p","截至这个采样点，题内结果记录已经闭合。它能补足缺席证据，不等于用户做过操作。","note"));
        if(target.kind==="gap")inspect.append(el("p","这里只标缺口的预排时间和发现时间，不能把它当作缺失帧本身的时钟。","note"));
      } else {
        delete inspect.dataset.eid;
        inspect.append(el("p",t===0?"决策原站。展开下方当时单位，可核玩家和生命段。":"这一秒没有本层可定位的记录，不补位置。","note"));
      }
      if (move) focus(inspect,phone()?$("map"):$("field"));
    }
    return {locate,points};
  }
  function evidence(s,via,back) {
    const all=timeline(s);
    const key=via?.goal;
    const span=via?.span??s.span??fullSpan;
    const v=key ? s.o.windows.find(w=>w.span===span).goals[key] : null;
    const refs=all.filter(e=>v?.refs.includes(e.id));
    const list=el("div"); list.id="records";
    const {locate,points}=locator(s,all,fullSpan);
    function entry(e,host) {
      const b=button("",()=>locate(e.occurred[0]-s.item.second,e.id,true),"trace-btn");
      b.dataset.event=e.id;
      b.append(el("time",g.stamp(e.occurred),"numeric"),g.event(e));
      points.push([b,e.id]);host.append(b);
    }
    if (key) {
      const intro=raw(s,v,key,span);
      refs.forEach(e=>entry(e,intro));
      const resume=button("返回 "+s.span+" 秒结果",back,"outline");
      resume.id="return-window";
      panel().append(intro,resume);
    }
    panel().append(button("定位决策原站",()=>locate(0,null,true),"text"));
    const full=details("本题共 "+all.length+" 条原始记录","evidence");
    all.forEach(e=>entry(e,list));full.append(list);full.open=!key;
    panel().append(full,el("p","跨题时间线在本场总结中，会揭晓后题。","note"));
    if (!all.some(e=>!["gap","close"].includes(e.kind)))panel().append(fact("观察空缺","没有可核实的指令或结果。可逐秒查看缺口，也可换相邻起点。",true));
    const first=via?.id?all.find(e=>e.id===via.id):refs[0];
    locate(first?first.occurred[0]-s.item.second:0,first?.id);
  }
  function lesson(s,go) {
    const {locate}=locator(s,timeline(s),fullSpan);
    locate(0);
    panel().append(choice(s),fact("下局只盯这一件事",s.topic.next),
      el("p",unchosen,"practice-input"));
    const row=el("div",undefined,"next-options");
    const m=s.item.match_id, games=MatchContract.matches;
    if(games[0]===501) {
      const next=games[(games.indexOf(m)+1)%games.length];
      row.append(button("换到 "+next+" 场同一问题",()=>go(s.item.index,next),"outline"));
    } else {
      const control=[401,402].includes(m)?"对照 · "+s.topic.contrast:"回到 401 场同一问题";
      row.append(button(control,()=>go(s.item.index,m===401?402:401),"outline"));
    }
    if (s.item.topic==="wave" || s.item.topic==="support")
      row.append(button("换个阶段再判断",()=>go(({2:6,6:2,3:5,5:3})[s.item.index]),"outline"));
    panel().append(row);
  }
  function draw(s,n,api,via=null,move=true) {
    s.step=n;s.furthest=Math.max(s.furthest,n);
    s.cursor=null;
    $("fault").hidden=true;
    panel().replaceChildren();$("expanded").replaceChildren();
    $("step").textContent=steps[n]+"　"+(n+1)+" / 6";
    $("steps").replaceChildren(...steps.map((label,i)=>{
      const b=button(label,()=>api.show(i));
      b.prepend(el("b",i+1));b.disabled=i>s.furthest;
      if(i===n)b.setAttribute("aria-current","step");
      return b;
    }));
    $("skip").hidden=n!==1||!!s.a;
    $("next").disabled=false;
    $("next").textContent=n===5?api.nextLabel():commands[n];
    $("hint").textContent=(n<2&&s.a)?"本题已揭晓，可回看已解锁步骤。重开会清除作答。":hints[n];
    observation(s);
    const jump=(id,goal,span=s.span)=>api.show(4,{id,goal,span});
    if(n===0)start(s);
    if(n===1)decide(s);
    if(n===2)action(s);
    if(n===3)outcome(s,jump,api.attacks);
    if(n===4)evidence(s,via,()=>api.show(3));
    if(n===5)lesson(s,api.go);
    if(!move)return;
    if(n===4 && via?.id)focus($("witness"),phone()?$("map"):$("field"));
    else if(!n)focus($("question"));
    else focus($("coach"),phone()?$("coach"):$("steps"));
  }
  function sharedTimeline(evidence) {
    const box=details("核对跨题时间线 · 含相邻题操作与后果","card evidence");
    box.id="shared-timeline";
    const select=el("select"), rows=el("ol");
    select.setAttribute("aria-label","跨题时间线起点");
    for (const [p] of evidence) select.add(new Option(g.time(p.item.second)+" · "+g.topics[p.item.topic].title));
    function drawRows() {
      const [p,a,o]=evidence[select.selectedIndex];
      const events=timeline({a,o});
      rows.replaceChildren(...events.map(e=>{
        const source=e.index===p.item.index?"本题":"相邻题";
        return el("li",source+" · "+g.event(e)+" · 发生 "+g.stamp(e.occurred)+
          "，接收 "+g.stamp(e.received)+"，确认 "+g.stamp(e.known)+" · "+e.id);
      }));
      if(!events.length)rows.append(el("li","这段时间没有可确认的记录。"));
    }
    box.append(el("p","按发生时钟排列。多个起点可能包含同一事件，核对来源编号后再计数。"),select,rows);
    select.onchange=drawRows;
    box.ontoggle=()=>{if(box.open)drawRows();};
    return box;
  }
  function retrospective(data,summary,items,open) {
    const root=$("review"), title=el("h1",summary?"本场总结":"赛后重点");
    title.id="review-title";title.tabIndex=-1;
    root.replaceChildren(el("p","合成对局 "+data.match_id+" · 已查看赛后选例","kicker"),title,
      el("p",data.scheduled+" 个预排起点 · "+data.clips.length+" 条可回看重点。最多五条，跳转后清空选择并回到首看。","intro"));
    const cards=el("div",undefined,"grid");
    if(!data.clips.length)cards.append(fact("本场没有足够证据","可以继续自由盲看，逐秒检查观察缺口。没有重点也会保留本场。"));
    function card(clip) {
      const item=items.find(row=>row.selection_id===clip.selection_id);
      const topic=g.topics[item.topic];
      const box=el("article",undefined,"card clip");
      box.append(el("span",g.time(item.second)+"　"+topic.title,"numeric"),el("h2",topic.question));
      if(summary) {
        if(clip.rule)box.append(MatchCoachView.pickReason(clip));
        const [p,a,o]=data.evidence.find(([p])=>p.selection_id===clip.selection_id);
        const direct=o.events.find(e=>e.id===clip.direct);
        const orders=a.events.filter(e=>e.index===item.index && e.life===p.state.life)
          .sort((x,y)=>x.occurred[1]-y.occurred[1]||x.id.localeCompare(y.id));
        const goal=topic.goals[clip.kind]||g.kinds[clip.kind]||clip.kind;
        const tag=el("span",clip.role==="risk"?"风险":"正面","chip "+clip.role);
        const label=el("p");label.append(tag,goal);
        const initial=g.factors(p)[0];
        const answer=o.windows.find(w=>w.span===p.forecast.span).goals[clip.kind];
        const linked=answer && answer.refs.includes(direct.id)
          ? [...a.events,...o.events].filter(e=>answer.refs.includes(e.id)):[direct];
        const witnesses=[...new Set([...orders,...linked])].sort((x,y)=>x.occurred[1]-y.occurred[1]||x.id.localeCompare(y.id));
        const detail=details("查看 "+witnesses.length+" 条关联依据","evidence");
        for(const e of witnesses) {
          const object=e.target?" · 对象 "+e.target.join("/"):"";
          const group=e.id===clip.command?" · 本次行为起点":"";
          detail.append(el("p",e.id+group+" · "+g.event(e)+object+"，发生 "+g.stamp(e.occurred)+
            "，接收 "+g.stamp(e.received)+"，确认 "+g.stamp(e.known)));
        }
        const result=answer && answer.refs.includes(direct.id)
          ? p.forecast.span+" 秒内"+g.statuses[answer.status]+" · "+goal : g.event(direct);
        const commands=orders.map(e=>g.stamp(e.occurred)+" · "+g.event(e)).join(" → ");
        box.append(label,fact("当时可见",initial[1]),fact("实际操作",commands),
          fact("可核后果",result+"，"+g.stamp(latest(linked,"known"))+" 可确认。"),
          detail,el("p",unchosen,"practice-input"),fact("下次检查",topic.next));
      }
      box.append(button("从这里复习 →",()=>open(item),"outline"));
      return box;
    }
    if(summary && data.clips.length)
      root.append(MatchCoachView.orders(data,choices=>cards.replaceChildren(...choices.map(card)),
        key=>open(items.find(i=>i.selection_id===key))));
    else cards.append(...data.clips.map(card));
    root.append(cards);
    if(summary)root.append(sharedTimeline(data.evidence));
    root.hidden=false;focus(title);
  }
  return {draw,retrospective,button,el,focus,phone};
})();
