// The inline post-game panel and the offline book share every control.
"use strict";
const MatchAttackView=(()=>{
  const {own,same,analyze}=MatchAttack;
  const names={
    order:"指令",windup:"前摇",release:"发射",flight:"在途",impact:"命中",miss:"飞失",cancel:"取消",
    damage:"伤害",hp:"生命",kill:"死亡",award:"正补",payment:"付款",close:"收齐",gap:"断帧",
    fall:"本人死亡",respawn:"本人重生",replace:"编号换代",move:"移动",hold:"守线",withdraw:"撤离",
    pulling:"本批兵",neutral:"野怪",engaged:"交战",join:"己方兵",opposing:"敌兵",position:"本人"
  };
  const reason={
    hit:"已命中",own:"本人",ally:"队友",no_attack:"没有出刀记录",no_payment:"未见付款",
    missing_windup:"缺前摇",missing_release:"缺本发的发射",missing_order:"缺攻击指令",
    missing_impact:"未确认命中",cancel:"前摇已取消",miss:"弹道飞失",no_damage:"未见伤害",
    no_kill:"未见死亡",missing_kill:"零血后缺死亡记录",duplicate_kill:"死亡记录重复",
    no_lethal_ref:"死亡未指明可查的伤害",later_damage:"致死后还有伤害",no_direct_ref:"伤害未连到命中",
    repeated_damage:"一次命中对应多条伤害",collision:"发次或弹道编号冲突",tie:"同一步不能排先后",
    reversed:"发生顺序相反",missing_hp:"缺扣血前后读数",orphan_hp:"生命记录缺对应伤害",
    duplicate_hp:"生命读数重复",hp_time:"生命变化与伤害不同步",simultaneous_damage:"同一步多处伤害",
    bad_hp:"扣血算不平",broken_hp:"两次读数不连续",nonlethal:"死亡与零血不符",
    zero:"扣到零",alive:"仍有剩余",dead_target:"目标死亡后仍有攻击记录",
    duplicate_award:"正补归属冲突",no_award:"未见正补归属",
    no_kill_ref:"正补缺对应死亡",no_award_ref:"回执缺对应正补",beneficiary:"收款人不符",
    amount:"正补和实收金额不同",site:"地点不符",batch:"兵批不符",killer:"归属与致死来源不同",
    duplicate_payment:"同一只兵有多张回执",fall:"跨过本人死亡",respawn:"跨过本人重生",
    gap:"中间有断帧",replace:"目标已经换代",life:"生命段不同",pending:"回执已见，尚未收齐",
    linked:"已核实",position:"缺本人当步位置",pull:"前段进营缺证",fight:"缺交战依据",
    order:"进营与交汇先后不明",far:"交汇时距目标超过 500",ready:"前段齐备"
  };
  const answers={yes:"能确认",no:"可以排除",unknown:"依据不足",conflict:"记录冲突"};
  const status={yes:"已确认",no:"本窗没有",unknown:"尚不明",conflict:"冲突"};
  const pad=x=>String(x).padStart(2,"0");
  const time=s=>pad(Math.floor(s/60))+":"+pad(s%60);
  const stamp=t=>time(t[0])+" · "+(t[1]-30*t[0]-1)+" 步";
  const unit=v=>v.join("/");
  const gold=v=>v===null?"未知":v+" 金";
  const who=r=>own(r)?"本人":"队友";
  const at=(v,t)=>"+"+(t[1]-v.at[1]);
  function el(tag,cls="",text) {
    const n=document.createElement(tag);
    if(cls)n.className="ak-"+cls;
    if(text!==undefined)n.textContent=text;
    return n;
  }
  const box=(cls,...nodes)=>{const n=el("div",cls);n.append(...nodes);return n;};
  const small=text=>el("span","muted",text);
  const bold=text=>el("strong","",text);
  function button(label,fn,cmd) {
    const b=el("button",cmd,label); b.type="button"; b.onclick=fn;
    if(cmd)b.dataset.cmd=cmd;
    return b;
  }
  function pressed(b,value){b.setAttribute("aria-pressed",String(value));return b;}
  function select(label,fn) {
    const n=el("select");
    n.setAttribute("aria-label",label);n.onchange=()=>fn(n.value);
    return n;
  }
  function fold(label,body) {
    const n=el("details","fold");
    n.append(el("summary","",label),body);return n;
  }
  function line(label,value,cls="") {
    const b=box("line",small(label),bold(value));
    if(cls)b.dataset.tone=cls;
    return b;
  }
  function keyText(r) {
    const actor=r.actor?who(r)+" · ":"";
    let label=actor+names[r.kind];
    if(r.seq)label+=" #"+r.seq;
    if(r.projectile)label+=" · 弹道 "+r.projectile;
    if(r.kind==="damage")label+=" "+r.value;
    if(r.kind==="hp")label+=" "+r.before+" → "+r.value;
    if(r.kind==="payment")label+=" · 第 "+r.batch+" 批 · "+(r.site==="lane"?"线上":"别处");
    if(r.kind==="payment"||r.kind==="award")label+=" · "+gold(r.value);
    if(r.target)label+=" · "+unit(r.target);
    return label;
  }
  function evidence(v,rows,selected=null) {
    const list=el("div","source");
    list.append(box("thead",small("编号和引用"),small("记录"),...["发生","收到","确认"].map(small)));
    for(const r of rows) {
      const needsRef=["damage","hp","kill","award","payment"].includes(r.kind);
      const tag="#"+r.id+(r.ref?" → #"+r.ref:needsRef?" · 缺引用":"");
      const text=box("record",bold(keyText(r)));
      if(r.actor)text.append(small(unit(r.actor)+" · 第 "+r.life+" 条命"+(r.slot!==undefined?" · 槽位 "+r.slot:"")));
      const cells=["occurred","received","known"].map((field,i)=>{
        const t=r[field],a=box("stamp",bold(at(v,t)),small(stamp(t)),small("刻 "+t[1]+" · 包 "+t[2]));
        a.prepend(el("span","mobile",["发生","收到","确认"][i]));return a;
      });
      const item=box("tr",el("span","index",tag),text,...cells);
      if(r.id===selected)item.classList.add("ak-selected");
      list.append(item);
    }
    if(!rows.length)list.append(small("这一步还没有可列的记录。"));
    return list;
  }
  function earlierEvents(view,refs) {
    const list=el("div","pre-events");
    const events=view.events.filter(e=>refs?refs.includes(e.id):!["close","payment"].includes(e.kind))
      .sort((a,b)=>a.occurred[1]-b.occurred[1]);
    for(const e of events) {
      const target=e.target?" · "+unit(e.target):"";
      const site=({camp:"营地",lane:"线上",other:"别处"})[e.site]||"";
      const point=e.xy?" ("+e.xy.join(", ")+")":"";
      const val=e.value?" · "+e.value:"";
      list.append(box("pre-event",bold(stamp(e.occurred)),el("span","",names[e.kind]+target+val),
        small(site+point),small(e.id)));
    }
    if(!events.length)list.append(small("没有可核对的前段记录。"));
    return list;
  }
  function precursor(view,w) {
    const where=view.events.find(e=>e.id===w.position.here);
    const pair=w.crossing.pairs[0], enemy=pair&&view.events.find(e=>e.id===pair[1]);
    const targets=Object.entries(w.position.squared).map(([key,d])=>{
      const r=view.events.find(e=>e.id===key);
      return unit(r.target)+" 距 "+Math.sqrt(d).toFixed(1);
    });
    const brief=box("preflight",
      line("进营",w.pull.status==="yes"?w.pull.routes.length+" 只":status[w.pull.status]),
      line("交战",w.fight.status==="yes"?w.fight.pairs.length+" 条":status[w.fight.status]),
      line("交汇",enemy?time(enemy.occurred[0])+" · 第 "+enemy.batch+" 批":status[w.crossing.status]),
      line("本人到敌兵",where?targets.join("，"):status[w.position.status]));
    return box("backdrop",brief,fold("核对前段位置与记录",earlierEvents(view)));
  }
  function original(view,drill) {
    const w=view.windows.at(-1);
    const receipts=view.receipts;
    const message=receipts.length?
      "回执能指向目标。原题没有交汇后的攻击指令、弹道和逐击生命变化，无法判定具体哪一发致死。":
      "本窗没有可列的本人回执。原题未记录交汇后的出刀经过，不能据此判断是否空挥。";
    const note=box("raw-note",bold(receipts.length?"收到了钱，能确认是哪一发吗？":"这道原题能查到哪里？"),
      el("p","",message));
    const rows=box("money",line("本人原始回执",gold(w.credit.raw)),
      line("可归到交汇目标",gold(w.credit.amount)),line("还可接回拉野",gold(w.chain.amount)),
      line("可归到具体一发","未知"));
    const record=box("original",precursor(view,w),box("grid",note,rows));
    for(const r of receipts) {
      const e=view.events.find(e=>e.id===r.id);
      record.append(box("receipt",bold(unit(e.target)+" · "+gold(e.value)),small(e.id),
        small("发生 "+stamp(e.occurred)),small("收到 "+stamp(e.received)),small("确认 "+stamp(e.known))));
    }
    if(drill)record.append(button("从这次交汇练习出刀 →",drill,"practice"));
    else record.append(small("当前交汇没有另编的出刀练习。"));
    return record;
  }

  function meter(portions,label) {
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 300 8");svg.setAttribute("preserveAspectRatio","none");
    svg.setAttribute("aria-label",label);svg.setAttribute("role","img");
    const total=portions.reduce((s,[n])=>s+n,0);
    let start=0;
    for(const [n,cls] of portions) {
      if(!n)continue;
      const r=document.createElementNS(svg.namespaceURI,"rect");
      r.setAttribute("x",300*start/total);r.setAttribute("width",300*n/total);
      r.setAttribute("height",8);r.setAttribute("class","ak-"+cls);
      svg.append(r);start+=n;
    }
    return svg;
  }
  function journey(view,attack,rows,inspect) {
    const stages=rows.filter(r=>attack.refs.includes(r.id));
    const shell=el("div","shot");
    const title=who(attack)+"第 "+attack.seq+" 发";
    const bullet=stages.find(r=>r.projectile);
    const label=title+(bullet?" · 弹道 "+bullet.projectile:"");
    const header=box("row",bold(label),el("span","badge",reason[attack.phase]));
    shell.append(header);
    const steps=el("div","steps");
    for(const r of stages) {
      const b=button("",()=>inspect(r),"stage");
      b.append(bold(names[r.kind]),small(at(view,r.occurred)));
      b.dataset.phase=r.kind;
      b.setAttribute("aria-label","核对"+names[r.kind]+"记录 "+r.id);
      steps.append(b);
    }
    shell.append(steps);
    if(attack.windup!==null&&attack.flight!==null) {
      const a="前摇 "+attack.windup+" 步", b="飞行 "+attack.flight+" 步";
      shell.append(meter([[attack.windup,"windup"],[attack.flight,"flying"]],a+"，"+b),
        box("intervals",small(a),small(b)));
    }
    return shell;
  }
  function health(change,rows,inspect) {
    const r=rows.find(e=>e.id===change.damage);
    const h=change.readings.length===1&&rows.find(e=>e.id===change.readings[0]);
    const caption=who(r)+"伤害 "+r.value;
    const read=h?h.before+" → "+h.value+" 生命":reason[change.status];
    const buttonRow=button("",()=>inspect(h||r),"vital");
    buttonRow.append(bold(read),small(caption));
    const bar=box("health",buttonRow);
    if(h) {
      const loss=Math.max(0,h.before-h.value);
      bar.append(meter([[h.value,"remaining"],[loss,"lost"]],read));
      const note=change.overkill?" · 溢出 "+change.overkill:"";
      bar.append(box("row",small("应余 "+change.expected+note),bold(reason[change.status])));
    }
    return bar;
  }
  function describe(proof) {
    const why=reason[proof.reason];
    if(proof.seq!==undefined)return why+"第 "+proof.seq+" 发";
    if(proof.amount!==undefined)return gold(proof.amount);
    return why;
  }
  function verdict(target,frame) {
    const facts=box("facts",
      line("致死",describe(target.lethal),target.lethal.status),
      line("正补归属",describe(target.award),target.award.status),
      line("对应出刀的付款",describe(target.payment),target.payment.status),
      line("还能接回拉野",describe(target.whole),target.whole.status));
    const ledger=box("money",el("h4","","全部目标 · 本人收款"),
      line("原始回执合计",gold(frame.raw)),line("可归到具体出刀",gold(frame.linked),"cash"),
      line("其中整波连得上",gold(frame.whole)));
    if(frame.targets.some(t=>t.payment.status==="conflict"))
      ledger.append(small("冲突目标的原始回执照列，归属金额单独排除。"));
    if(frame.targets.length>1)ledger.append(small("上面逐只核对，这里按不同目标合计。"));
    return [facts,ledger];
  }
  function proofPanel(target,frame,test,choice,pick) {
    const paid=target.payment;
    const root=el("div","result");
    if(test) {
      root.append(el("h4","",unit(target.target)+" 的钱能归到本人某一发吗？"));
      const group=el("div","choices");
      for(const [value,label] of Object.entries(answers)) {
        const b=pressed(button(label,()=>pick(value),"answer"),value===choice);
        b.dataset.value=value;
        group.append(b);
      }
      root.append(group);
      if(!choice) {
        root.append(small("按当前步已确认的事实判断。结论只针对这只兵，换目标或调整时间会清空选择。"));
        return root;
      }
      const ok=choice===paid.status;
      const result=box("feedback",bold((ok?"判断一致":"再查一遍")+" · "+answers[paid.status]),
        small(describe(paid)));
      result.setAttribute("role","status");result.dataset.ok=String(ok);
      root.append(result);
    } else {
      const label=paid.status==="yes"?"可以归到本人出刀":answers[paid.status];
      root.append(box("row",bold(unit(target.target)+" 的付款"),el("span","verdict",label)));
      root.dataset.tone=paid.status;
    }
    root.append(...verdict(target,frame));
    return root;
  }

  function attack(host,card,view,test,initial,remember) {
    const max=view.end;
    let step=Math.min(initial??max,max),selected=0,choice=null;
    const header=box("prompt",el("h3","",card.question),small("交汇后另编 · + 号表示经过的步数 · 每秒 30 步"));
    const nav=el("div","targets"), body=el("div","changes"), verdict=el("div","verdict-box");
    const clock=el("output","clock");
    const slider=el("input","slider");
    slider.type="range";slider.min=0;slider.max=max;slider.step=1;
    slider.setAttribute("aria-label","交汇后的确认截止步");
    const cue=el("span","cue");
    const left=button("−1 步",()=>seek(step-1),"back");
    const right=button("+1 步",()=>seek(step+1),"ahead");
    const first=button("交汇",()=>seek(0),"begin");
    const end=button("末步",()=>seek(max),"end");
    const stops=[...new Set([...view.frames.map(f=>f.step),max])];
    const back=button("上一刻",()=>seek(stops.filter(n=>n<step).at(-1)??0),"earlier");
    const next=button("下一刻",()=>seek(stops.find(n=>n>step)??max),"later");
    for(const [b,label] of [[back,"前一个确认时刻"],[next,"后一个确认时刻"]]) {
      b.title=label;b.setAttribute("aria-label",label);
    }
    const buttons=box("tools",first,back,left,right,next,end);
    const dial=box("dial",box("readout",clock,cue),buttons,slider);
    const explanation=el("p","note");
    const records=el("div","records"), detail=el("div","spotlight");
    const proof=box("grid",box("visual",nav,body,detail),verdict);
    const earlier=precursor(view.wave,view.wave.window);
    host.append(header,dial,proof,explanation,records,earlier);
    slider.oninput=()=>seek(Number(slider.value));
    function seek(value) {
      step=Math.max(0,Math.min(max,value));choice=null;remember(step);
      slider.value=String(step);
      const n=view.at[1]+step-1, now=time(Math.floor(n/30))+" · "+(n%30)+" 步";
      clock.textContent=now+"　+"+step;
      slider.setAttribute("aria-valuetext","交汇后第 "+step+" 步，当前 "+now);
      first.disabled=back.disabled=left.disabled=!step;
      right.disabled=next.disabled=end.disabled=step===max;
      render();
    }
    function render() {
      const frame=analyze(view,step), visible=view.events.filter(r=>frame.visible.includes(r.id));
      const target=frame.targets[selected], key=unit(target.target);
      const rows=visible.filter(r=>r.target&&same(r.target,target.target));
      const attempts=frame.attacks.filter(a=>rows.some(r=>a.refs.includes(r.id)));
      const barriers=visible.filter(r=>["fall","respawn","gap"].includes(r.kind)||
        r.kind==="replace"&&r.target[0]===target.target[0]);
      const close=frame.seal?"已收齐":"未收齐";
      cue.textContent="可查 "+visible.length+" 条 · "+close;
      nav.replaceChildren();
      const cross=view.wave.window;
      frame.targets.forEach((t,i)=>{
        const e=view.wave.events.find(r=>r.kind==="opposing"&&same(r.target,t.target)&&same(r.occurred,view.at));
        const squared=cross.position.squared[e.id];
        const distance=squared===undefined?"位置未知":"相距 "+Math.sqrt(squared).toFixed(1);
        const label="敌兵 "+unit(t.target)+" · "+distance;
        if(frame.targets.length===1)nav.append(bold(label));
        else {
          const b=pressed(button(label,()=>{
            selected=i;choice=null;render();nav.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
          },"enemy"),i===selected);
          b.dataset.target=unit(t.target);
          nav.append(b);
        }
      });
      body.replaceChildren();detail.replaceChildren();
      function inspect(r) {
        const trigger=document.activeElement;
        const close=button("收起",()=>{
          detail.replaceChildren();
          if(trigger?.isConnected)trigger.focus();
        },"hide");
        const related=visible.filter(e=>e.id===r.id||r.ref===e.id||e.ref===r.id);
        detail.replaceChildren(box("row",bold("记录 #"+r.id+" 和直接引用"),close),evidence(view,related,r.id));
        detail.tabIndex=-1;detail.focus({preventScroll:true});detail.scrollIntoView({block:"nearest"});
      }
      if(!attempts.length)body.append(el("p","empty","还没有能确认的出刀记录。"));
      for(const a of attempts)body.append(journey(view,a,rows,inspect));
      if(target.health.some(h=>h.status==="simultaneous_damage"))
        body.append(small("同一步伤害并列展示，无法据此判定先后。"));
      for(const h of target.health)body.append(health(h,rows,inspect));
      if(barriers.length)body.append(box("barrier",...barriers.map(r=>bold(names[r.kind]+
        (r.target?" "+unit(r.target):"")+"　"+at(view,r.occurred)))));
      const recordsOfDeath=rows.filter(r=>r.kind==="kill"||r.kind==="award");
      if(recordsOfDeath.length) {
        const strip=box("witness");
        for(const r of recordsOfDeath) {
          const label=r.kind==="kill"?"目标死亡":who(r)+"正补";
          const b=button("",()=>inspect(r),"reference");
          b.append(bold(label+" "+at(view,r.occurred)),small("#"+r.id+(r.ref?" → #"+r.ref:" · 缺引用")));
          strip.append(b);
        }
        body.append(strip);
      }
      const money=rows.filter(r=>r.kind==="payment");
      for(const r of money) {
        const b=button("",()=>inspect(r),"clocks");
        b.append(bold(who(r)+" "+gold(r.value)));
        ["发生","收到","确认"].forEach((label,i)=>{
          const t=r[["occurred","received","known"][i]];
          b.append(box("moment",small(label),bold(at(view,t))));
        });
        body.append(b);
      }
      if(!money.length)body.append(small(close+" · 还未看到这只兵的付款回执。"));
      const revealed=!test||choice;
      verdict.replaceChildren(proofPanel(target,frame,test,choice,value=>{
        choice=value;render();
        verdict.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
      }));
      records.replaceChildren(fold("全部已确认记录 · "+visible.length+" 条",evidence(view,visible)));
      explanation.hidden=!revealed;
      const proofIds=target.payment.refs;
      if(proofIds&&revealed) {
        const list=proofIds.map(k=>visible.find(r=>r.id===k));
        const prior=view.wave.witnesses[selected];
        const trail=box("trail");
        if(prior.length)trail.append(bold("进营、交战与交汇站位 · "+prior.length+" 条"),
          earlierEvents(view.wave,prior));
        else trail.append(small("前段没有连通。"+reason[target.upstream]+"。"));
        trail.append(bold("从本人出刀到收齐 · "+list.length+" 条"),evidence(view,list));
        records.prepend(fold("沿 "+key+" 的 "+gold(target.payment.amount)+" 回查依据",trail));
      }
      if(revealed) {
        const text=step===max?card.note:"仅用当前已经确认的记录。点“下一刻”看下一次变化。";
        explanation.replaceChildren(bold(step===max?"核对要点":"当前截止步"),el("span","",text));
      } else explanation.replaceChildren();
    }
    seek(step);
  }

  function create(book,session=null) {
    MatchAttack.verify(book,session);
    const local=!!session, root=el("section","desk");
    root.setAttribute("aria-label","交汇后的出刀与付款");root.tabIndex=-1;
    let mode=local?"originals":"examples";
    let index=0, offset=0, test=false, filter="", savedStep=null, compare=null;
    const host=el("div","content");
    const modes=box("buttons"), title=el("h2","","交汇后的这一刀");
    const cap=box("title",title,modes);
    const menu=el("div","menu");
    const help=el("div","intro");
    root.append(cap,menu,help,host);
    const status=el("span","sr");
    status.setAttribute("role","status");root.append(status);
    const matches=c=>{
      if(!filter)return true;
      if(mode==="examples")return c.topic===filter;
      const v=c.starts[offset], w=v.windows.at(-1);
      return filter===(v.receipts.length?"有回执":w.crossing.status==="yes"?"只见交汇":"交汇未确认");
    };
    const list=()=>book[mode].filter(matches);
    function draw(restore="") {
      const drills=mode==="examples",cards=list(),card=cards[index],view=card.starts[offset];
      const basis=drills?view.wave:view;
      const item=basis.item;
      const label=item.match_id+" 场 · "+time(item.second);
      root.dataset.key=card.key;root.dataset.mode=mode;
      modes.replaceChildren();
      for(const [key,name] of [["originals","原题"],["examples","出刀练习"]]) {
        if(!book[key].length)continue;
        const b=pressed(button(name+(local?"":" "+book[key].length),()=>{
          mode=key;index=0;filter="";compare=null;savedStep=null;draw(key);
        },key),key===mode);
        modes.append(b);
      }
      menu.replaceChildren();
      const go=(j,cmd)=>{index=j;compare=null;savedStep=null;draw(cmd);};
      if(!local||book[mode].length>1) {
        const topics=select("筛选题目",v=>{filter=v;go(0,"filter");});
        topics.dataset.cmd="filter";
        const kinds=drills?[...new Set(book.examples.map(c=>c.topic))]:["有回执","只见交汇","交汇未确认"];
        for(const k of ["",...kinds])topics.add(new Option(k||"全部主题",k));
        topics.value=filter;
        const picker=select("选择题目",value=>go(Number(value),"case"));
        picker.dataset.cmd="case";
        cards.forEach((c,i)=>{
          const t=c.starts[0],p=drills?t.wave.item:t.item;
          const text=drills?c.title:p.match_id+" 场 · "+time(p.second);
          picker.add(new Option(pad(i+1)+" / "+cards.length+"　"+text,i));
        });
        picker.selectedIndex=index;
        const prev=button("‹",()=>go((index+cards.length-1)%cards.length,"prev"),"prev");
        const next=button("›",()=>go((index+1)%cards.length,"next"),"next");
        prev.setAttribute("aria-label","上一题");next.setAttribute("aria-label","下一题");
        prev.disabled=next.disabled=cards.length===1;
        menu.append(topics,box("picker",prev,picker,next));
      }
      if(!local) {
        const group=box("buttons");group.setAttribute("role","group");group.setAttribute("aria-label","选择起点");
        card.starts.forEach((s,j)=>{
          const command=j?"neighbor":"first";
          const p=drills?s.wave.item:s.item;
          group.append(pressed(button(time(p.second),()=>{
            offset=j;
            if(!matches(card))filter="";
            index=list().indexOf(card);
            draw(command);
          },command),offset===j));
        });
        menu.append(group);
      }
      if(drills)menu.append(pressed(button(test?"查看结论":"本步自测",()=>{
        test=!test;draw("test");
      },"test"),test));
      const direct=()=>{
        if(drills) {
          compare={index,filter,step:savedStep};
          mode="originals";filter="";index=list().findIndex(c=>c.key===card.original);
        } else {
          mode="examples";filter=compare?.filter||"";
          index=compare?.index??list().findIndex(c=>c.original===card.key);
          savedStep=compare?.step??null;compare=null;
        }
        draw("compare");
      };
      const hasPair=drills||book.examples.some(c=>c.original===card.key);
      const context=label+" · "+(item.team===2?"天辉":"夜魇")+" · 第 "+basis.state.life+" 条命";
      const kind=drills?(card.base===card.original?"独立副本":"基于整波改题的独立副本"):"原题 · 30 秒窗";
      help.replaceChildren(box("source-title",bold(context),small(kind)));
      if(hasPair)help.append(button(drills?"对照原题":compare?"返回这道练习":"查看对应练习",direct,"compare"));
      host.replaceChildren();
      if(drills)attack(host,card,view,test,savedStep,n=>{savedStep=n;});
      else host.append(original(view,hasPair?direct:null));
      status.textContent=label+" · "+(drills?card.title:"原题");
      if(restore) {
        const b=root.querySelector('[data-cmd="'+restore+'"]')||root;
        b.focus({preventScroll:true});
        if(b.getBoundingClientRect().top<0)root.scrollIntoView({block:"start"});
      }
    }
    draw();
    return root;
  }
  return {create};
})();
