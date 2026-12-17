"use strict";

// A post-game report only. All exercise data is embedded and read locally.
(() => {
  const {forecast:f,review:r,games,inputs,seals}=TransferReport;
  const g=MatchGuide, labels=MatchCoachView.labels, $=id=>document.getElementById(id);
  const chapters=MatchContract.chapters;
  const first=games.flatMap(game=>game.starts.filter(row=>row.offset===0));
  const groupNames={premise:"单项前提",wave:"整波变化",pressure:"风险竞争",visibility:"观察边界"};
  const byId=m=>games.find(game=>game.match_id===Number(m));
  const pct=n=>n===null?"—":(n*100).toFixed(2)+"%";
  const signed=v=>v===null?"—":(v>0?"+":"")+(100*v).toFixed(2).replace("-","−");
  const ratio=v=>v.d===0?"—":v.n+"/"+v.d;
  const direction=v=>v>0?"positive":v<0?"negative":"";
  const assessment=(n)=>n===null?"未知":n===false?"缺少":"具备";
  function el(tag,text,cls) {
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    if(cls)node.className=cls;
    return node;
  }
  const p=(value,cls)=>el("p",value,cls);
  const mark=(button,active)=>button.setAttribute("aria-pressed",String(active));
  function button(label,action,cls) {
    const b=el("button",label,cls);
    b.type="button";
    b.onclick=action;
    return b;
  }
  function row(...content) {
    const n=el("div",undefined,"row");
    n.append(...content);
    return n;
  }
  function table(id,headers,rows,cls="") {
    const t=el("table",undefined,"table "+cls), head=t.createTHead().insertRow();
    for(const title of headers) {
      const th=el("th",title);
      th.scope="col";head.append(th);
    }
    const body=t.createTBody();
    for(const data of rows) {
      const tr=body.insertRow();
      for(const col of data)tr.insertCell().append(col);
    }
    $(id).replaceChildren(t);
  }

  let currentPage="forecast", back=null;
  function page(name,focus=true) {
    currentPage=name;
    for(const b of document.querySelectorAll("[data-page]")) {
      const selected=b.dataset.page===name;
      mark(b,selected);$(b.dataset.page).hidden=!selected;
    }
    if(focus) {
      $(name+"-title").focus({preventScroll:true});
      window.scrollTo(0,0);
    }
  }
  function open(m,second,source) {
    back={name:currentPage==="cases"?"forecast":currentPage,
      node:source,top:window.scrollY};
    $("return").textContent=back.name==="review"?"返回复习选例":"返回跨场预判";
    const a=byId(m).starts.find(q=>q.second===second);
    showCase(m,a.index,a.offset);
    page("cases");
  }
  const sample=(m,t,label,cls)=>button(label,e=>open(m,t,e.currentTarget),cls);

  // Keep the displayed percentage separate from the exact differences that
  // determine the checks. No claim about significance is made.
  function diverge(value) {
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 200 22");
    svg.setAttribute("preserveAspectRatio","none");
    svg.setAttribute("aria-hidden","true");
    function rect(x,width,fill,y,h) {
      const a=document.createElementNS(svg.namespaceURI,"rect");
      for(const [k,v] of Object.entries({x,width,y,height:h,fill,rx:1.5}))a.setAttribute(k,v);
      svg.append(a);
    }
    const w=Math.min(99,Math.abs(value)*800);
    rect(1,198,"#e1e9e5",10,2);
    rect(value<0?100-w:100,w,value<0?"#b45229":"#198469",6,10);
    rect(99,2,"#5b7270",2,18);
    return svg;
  }
  const scopes=new Map([["all",["全部对局",f.paired.overall]]]);
  function setScope(key) {
    const [,v]=scopes.get(key), a=v.margins.original.rate, b=v.margins.always_yes.rate;
    $("scope").value=key;
    for(const n of $("omissions").children)mark(n,n.dataset.group===key);
    const headline=el("div");
    headline.append(el("strong",signed(a),direction(a)),el("span","个百分点"));
    $("summary").replaceChildren(headline,p("时间估计相对原条件　·　比全猜能 "+signed(b)+" 个百分点"));
    $("rates").replaceChildren();
    for(const [field,name] of [["timing","时间估计"],["original","原条件"],["always_yes","全猜能"]]) {
      const line=el("div",undefined,"rate "+field), bar=el("progress");
      bar.max=1;bar.value=v.rates[field];bar.setAttribute("aria-label",name);
      line.append(el("span",name),bar,el("b",pct(v.rates[field])));
      $("rates").append(line);
    }
    const applicable=games.filter(game=>key==="all"||(!key.startsWith("only-")?
      key!==game.block&&key!==String(game.match_id):key.slice(5)===game.block));
    const count=applicable.reduce((n,game)=>n+game.common.evaluable.n,0);
    $("base").textContent="共同可评 "+count+" 题，"+v.games+" / "+applicable.length+
      " 场参与平均。"+(v.games<applicable.length?"没有共同题的场次单列。":"每场权重相同。");
  }

  function buildScopes() {
    for(const [k,title] of Object.entries(groupNames))scopes.set(k,["去掉"+title+"组",f.paired.without_block[k]]);
    for(const [key,[name,data]] of scopes) {
      const gap=data.margins.original.rate;
      const b=button("",()=>setScope(key));
      b.dataset.group=key;
      b.append(el("span",name),diverge(gap),el("b",signed(gap),direction(gap)));
      $("omissions").append(b);
    }
    for(const [k,title] of Object.entries(groupNames))scopes.set("only-"+k,["只看"+title+"组",f.paired.by_block[k]]);
    for(const {match_id:m} of games)scopes.set(String(m),["去掉 "+m+" 场",f.paired.without_game[m]]);
    for(const [k,[name]] of scopes)$("scope").add(new Option(name,k));
    $("scope").onchange=()=>setScope($("scope").value);
    setScope("all");
    const a=f.paired.without_block.premise.margins.original.rate;
    $("gate").textContent=(f.gate.passed?"通过":"未通过")+
      "跨场检查。去掉任意一场仍领先，去掉单项前提组后，相对原条件变为 "+signed(a)+" 个百分点。";
    $("gate").classList.toggle("warn",!f.gate.passed);
  }

  function questions() {
    let active=null;
    const errors=[];
    function pick(topic) {
      active=topic===active?null:topic;
      for(const b of errors)mark(b,b.dataset.topic===active);
      const area=$("errors");
      area.hidden=!active;
      if(!active)return;
      const wrong=first.filter(q=>q.topic===active&&["yes","no"].includes(q.outcome)
        &&q.timing.prediction!=="unknown"&&q.timing.prediction!==q.outcome);
      area.replaceChildren(el("h3",g.topics[active].title+" · 时间估计答错 "+wrong.length+" 题"));
      const buttons=el("div",undefined,"loose");
      for(const q of wrong)buttons.append(sample(q.match_id,q.second,q.match_id+" · "+g.time(q.second)+
        (q.outcome==="no"?" 错猜能":" 错猜不能")));
      area.append(buttons);
    }
    const rows=MatchContract.route.map(i=>{
      const key=chapters[i][0],v=f.by_topic[key];
      const b=button(g.topics[key].title,()=>pick(key),"link");
      b.dataset.topic=key;mark(b,false);errors.push(b);
      return [b,ratio(v.common.original),ratio(v.common.timing),v.timing.false_yes,v.timing.false_no];
    });
    table("topics",["题型","原条件","时间估计","错猜能","错猜不能"],rows);
    $("wave-example").onclick=()=>{
      if(active!=="wave")pick("wave");
      $("errors").scrollIntoView({block:"center"});
    };
    $("late-example").onclick=e=>open(508,41,e.currentTarget);
    $("empty-example").onclick=e=>open(524,18,e.currentTarget);
    const counts=([title,v])=>[title,ratio(v.common.evaluable),ratio(v.common.original),
      ratio(v.common.timing),ratio(v.common.always_yes)];
    table("neighbors",["起点","共同可评","原条件","时间估计","全猜能"],
      [["首秒",f.first],["后秒",f.second],["合计",f.both]].map(counts),"wide");
    const v=f.first, known=v.original.assessable.n, actual=v.original.outcomes;
    const w=f.paired.wins.original;
    $("coverage").append(
      row("缺少可判实况",el("b",actual.unknown+" 未知　"+actual.conflict+" 冲突")),
      row("实况可判，至少一方没答",el("b",known-v.common.evaluable.n+" 题")),
      row("各自可评分",el("b","原条件 "+v.original.evaluable.n+"　时间 "+v.timing.evaluable.n)),
      el("small","共同题按场比较，时间估计相对原条件 "+w.ahead+" 胜、"+w.tied+" 平、"+w.behind+" 负。")
    );
    table("games",["场次","原条件","时间估计","全猜能","去掉本场"],games.map(game=>{
      const m=game.match_id, v=game.common, d=f.paired.without_game[m].margins.original.rate;
      return [sample(m,18,String(m),"link"),ratio(v.original),ratio(v.timing),ratio(v.always_yes),
        el("span",signed(d),direction(d))];
    }));
    $("games").prepend(p("各场前三列是答对数 / 共同可评题数。末列为去掉本场后时间估计对原条件的场均差，单位为百分点。","sub"));
  }

  const orders=[["ranked","原顺序"],["uniform","时间均匀"],["spread","分题复习"]];
  let size="top5", filter="ranked_only";
  function review() {
    for(const n of document.querySelectorAll("[data-size]"))mark(n,n.dataset.size===size);
    const comparison=r.comparisons[size];
    const rows=orders.map(([k,label])=>{
      const q=r.pooled[k][size];
      return [label,ratio(q.precision),pct(comparison.recall.overall.rates[k]),ratio(q.risk_recall),ratio(q.positive_recall)];
    });
    table("review-counts",["顺序","命中/展示","场均覆盖","风险","正面"],rows,"wide");
    const verdict=$("review-gate");
    verdict.textContent=size==="top3"?
      "前三只作补充核对。时间均匀会按三个名额重新取样，可能与前五的前三项不同。":
      (r.gate.passed?"通过":"未通过")+"前五检查。分题换入 "+comparison.changes.spread_only.count+
      " 项参照，同时换掉 "+comparison.changes.ranked_only.count+" 项。复盘中心继续默认按原顺序展示。";
    verdict.classList.toggle("warn",size==="top5"&&!r.gate.passed);
    const support=comparison.support;
    $("lost").textContent="共 "+support.references+" 项手列参照，原顺序命中 "+
      support.hits.ranked+" 项，时间均匀 "+support.hits.uniform+" 项，分题复习 "+
      support.hits.spread+" 项。"+(support.dropped.length?
        "点开原顺序命中、分题未选中的例子。":"分题保留了原顺序命中的这些参照。");
    $("support-links").replaceChildren(...support.dropped.map(m=>{
      const q=byId(m).starts.find(a=>a.second===1140);
      const fact=q.witnesses.find(e=>["objective_end","cancel","ally_left"].includes(e.kind));
      return sample(m,1140,m+" 场 · "+(fact?g.kinds[fact.kind]:"支援未成")+" →");
    }));
    references();
  }

  function references() {
    const role=$("role").value, changes=r.comparisons[size].changes;
    const names={ranked_only:"仅原顺序",spread_only:"仅分题",both:"两者都选",neither:"两者都没选"};
    $("filters").replaceChildren();
    for(const [k,name] of Object.entries(names)) {
      const count=changes[k].examples.filter(ref=>role==="all"||ref[3]===role).length;
      const b=button(name+" "+count,()=>{
        filter=k;references();
        $("filters").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
      });
      mark(b,k===filter);$("filters").append(b);
    }
    const refs=changes[filter].examples.filter(ref=>role==="all"||ref[3]===role);
    $("matches").textContent=names[filter]+" · "+refs.length+
      " 项。点场次查依据。表中数字为展示次序，长横线表示未命中。";
    const rows=refs.map(([m,t,topic,direction])=>{
      const game=byId(m);
      const ranks=orders.map(([k])=>{
        const selected=game.methods[k][size].selected;
        const index=selected.findIndex(c=>c.reference&&c.reference[1]===t&&
          c.reference[2]===topic&&c.reference[3]===direction);
        return index<0?"—":index+1;
      });
      const clip=sample(m,t,m+" · "+g.time(t),"link");
      const desc=el("span",direction==="risk"?"风险":"正面",direction==="risk"?"negative":"positive");
      desc.append(el("small",g.topics[topic].title));
      return [clip,desc,...ranks];
    });
    if(rows.length)table("comparison",["场次与时刻","参照","原顺序","均匀","分题"],rows,"wide");
    else $("comparison").replaceChildren(p("当前筛选没有符合的参照。","note"));
  }

  function result(q,anchor) {
    const b=button("",()=>{
      showCase(q.match_id,q.index,q.offset);
      $("pair").children[q.offset].focus({preventScroll:true});
    });
    mark(b,q.offset===anchor);
    b.append(el("b",g.time(q.second)+" · "+(q.offset?"相邻后秒":"首秒")));
    for(const [label,value] of [["原条件",labels.answers[q.original]],["时间估计",labels.answers[q.timing.prediction]],
                                  ["实际结果",g.statuses[q.outcome]]])
      b.append(row(el("span",label),el("span",value)));
    return b;
  }

  function describe(q) {
    if(q.observer==="missing")return "本人观察缺失，两种方法都不作答，实况记未知。";
    if(q.observer==="dead")return "预排时刻已阵亡，保留起点，不借用以后复活时的记录。";
    if(q.late.length)return "这笔收款发生在窗口内，但到 "+g.stamp(q.late[0].known)+
      " 才确认。首秒不能算收到，点相邻后秒核对延后的截止点。";
    if(q.outcome==="conflict")return "当前记录相互矛盾。检查重复回执或取消后的抵达，不能据此判为失败。";
    if(q.outcome==="unknown")return "当前证据不足。保留未知，不从相邻题借用已知结果。";
    if(q.topic==="wave"||q.topic==="opening") {
      const opponent=q.witnesses.find(e=>e.kind==="opposing");
      const position=q.witnesses.find(e=>["position","station"].includes(e.kind));
      if(opponent&&position) {
        const distance=Math.hypot(...position.xy.map((v,i)=>v-opponent.xy[i]));
        return "在 "+g.stamp(position.occurred)+" 实际交汇时，本人与敌兵相距 "+
          distance.toFixed(0)+" 单位，"+(distance<=500?"在":"超出")+" 500 单位的接线范围。";
      }
    }
    if(q.topic==="support"&&q.outcome==="no") {
      const end=q.witnesses.find(e=>["ally_left","objective_end","cancel"].includes(e.kind));
      const arrival=q.witnesses.find(e=>e.kind==="arrive");
      if(end)return g.stamp(end.occurred)+" "+g.kinds[end.kind]+(arrival?
        "，"+g.stamp(arrival.occurred)+" 才到场。后续伤害不能证明及时参与。":"，在完整窗口内没有有效参战。");
    }
    if(q.topic==="hit"&&q.outcome==="yes") {
      const receipt=q.witnesses.find(e=>e.kind==="payment");
      if(receipt)return "同一目标的出手、命中、致死与入账可以连起来，"+
        g.stamp(receipt.known)+" 已确认收款。";
    }
    return "主窗内"+g.statuses[q.outcome]+"。"+labels.caution[q.topic];
  }

  function flags(names,values) {
    const box=el("div",undefined,"label-list");
    values.forEach((v,i)=>box.append(el("span",names[i]+" · "+assessment(v),
      v===null?"":v?"positive":"negative")));
    return box;
  }

  function timing(q) {
    const before=$("before"), delay=$("delay");
    before.replaceChildren();
    delay.replaceChildren();
    if(q.observer!=="alive") {
      before.append(p(q.observer==="dead"?"已阵亡，无法行动。":"当前位置和本人状态缺失。","sub"));
      delay.append(p("本题保留空白估计。","sub"));
      return;
    }
    const a=q.state;
    before.append(p((q.team===2?"天辉":"夜魇")+" · "+a.speed+" 移速 · "+a.attack_range+" 攻击距离","sub"),
      flags(labels.original[q.topic],MatchChecks.premises(q,a)),p("原条件据此判断"+labels.answers[q.original]+"。"));
    for(const [label,value] of g.factors({item:q,state:a}))before.append(p(label+"　"+value,"sub"));
    const label=el("label","等待时间"), output=el("output"), slider=el("input");
    slider.type="range";slider.min=0;slider.max=q.timing.span;slider.step=1;slider.value=0;
    slider.id="wait";label.htmlFor=slider.id;output.htmlFor.add(slider.id);label.append(output);
    const paths=el("div"), update=el("p",undefined,"sub");
    update.setAttribute("role","status");
    const seconds=n=>n===null?"未知":(n/10).toFixed(1)+" 秒";
    slider.oninput=()=>{
      const wait=Number(slider.value), trial=MatchCoach.timing({item:q,state:a},wait);
      output.textContent=wait+" 秒";slider.setAttribute("aria-valuetext",output.textContent);
      update.textContent="预算 "+seconds(trial.budget)+"。等 "+wait+" 秒后估计"+labels.answers[trial.prediction]+
        "。只改变估时，保留原成绩。";
      paths.replaceChildren();
      for(const path of trial.paths) {
        const unit=el("div",undefined,"path");
        const margin=path.margin===null?"差额未知":(path.margin<0?"晚 ":"余 ")+seconds(Math.abs(path.margin));
        unit.append(row(el("b",labels.routes[path.via]),el("span",seconds(path.duration)+" · "+margin)),
          p("估计"+labels.answers[path.status],"sub"));
        const names=Object.keys(path.checks).map(key=>labels.tests[key]);
        if(names.length)unit.append(flags(names,Object.values(path.checks)));
        paths.append(unit);
      }
    };
    delay.append(label,slider,update,paths,p(labels.caution[q.topic],"sub"));
    slider.oninput();
  }

  function evidence(q) {
    const list=$("evidence");
    list.replaceChildren();
    $("boundary").textContent="从 "+g.time(q.second)+" 到 "+g.time(q.second+q.timing.span)+
      "，"+(q.complete?"窗口完整。":"窗口未完全封闭。")+
      "依据按发生时刻排列。只列本题记录，迟到的确认单独标明。";
    const packets=new Map();
    for(const [key,rows] of [["command",q.commands],["context",q.context],["witness",q.witnesses],["late",q.late]])
      for(const event of rows)packets.set(event.id,{key,event});
    const sorted=[...packets.values()].sort((a,b)=>
      a.event.occurred[1]-b.event.occurred[1]||a.event.id.localeCompare(b.event.id));
    if(!sorted.length)list.append(el("li","无可核对记录。"));
    for(const {key,event:e} of sorted) {
      const tag={command:"实际操作",witness:"主问题依据",late:"超窗确认，未计入",context:"过程记录"}[key];
      const li=el("li",undefined,key), label=el("div",g.stamp(e.occurred),"event-clock"),
        body=el("div");
      label.append(el("small",tag,key==="late"?"negative":""));
      const extra=[e.target?"对象 "+e.target.join("/"):"",e.xy?"坐标 "+e.xy.join(", "):"",
        "确认于 "+g.stamp(e.known),e.id].filter(Boolean).join("　·　");
      body.append(el("b",g.event(e)),el("small",extra));
      li.append(label,body);list.append(li);
    }
    $("identity").textContent="题位 "+q.selection_id+"　观察 "+q.case_id;
    $("identity").parentElement.open=false;
  }

  function showCase(m,index,offset) {
    const game=byId(m), pair=game.starts.filter(q=>q.index===Number(index));
    const q=pair[offset];
    $("match").value=m;$("chapter").value=index;
    $("case-tag").textContent=m+" 场　·　"+groupNames[game.block]+"组　·　"+g.topics[q.topic].title;
    $("question").textContent=q.timing.span+" 秒内能否"+labels.question[q.topic]+"？";
    $("pair").replaceChildren(...pair.map(item=>result(item,offset)));
    $("explain").textContent=describe(q);
    timing(q);evidence(q);
  }

  function cases() {
    for(const game of games)$("match").add(new Option(game.match_id+" · "+
      (game.starts[0].team===2?"天辉":"夜魇"),game.match_id));
    chapters.forEach(([topic,t],i)=>$("chapter").add(new Option(g.time(t)+" · "+g.topics[topic].title,i)));
    $("match").onchange=$("chapter").onchange=()=>showCase($("match").value,$("chapter").value,0);
    $("next-game").onclick=()=>{
      const next=games[($("match").selectedIndex+1)%games.length];
      showCase(next.match_id,$("chapter").value,0);
    };
    $("next-question").onclick=()=>{
      showCase($("match").value,($("chapter").selectedIndex+1)%chapters.length,0);
      $("question").scrollIntoView({block:"center"});
    };
    $("return").onclick=()=>{
      const target=back||{name:"forecast",top:0};
      page(target.name,false);
      target.node?.focus({preventScroll:true});
      window.scrollTo(0,target.top);
    };
    for(const [m,i,label] of [[501,0,"少一项条件"],[502,2,"整波落空"],[508,1,"延迟收款"],
      [510,6,"交汇提前"],[511,5,"到场太晚"],[523,5,"传送取消"],[524,0,"整场缺证"]])
      $("shortcuts").append(button(m+" · "+label,()=>showCase(m,i,0)));
    showCase(508,1,0);
  }

  function boot() {
    for(const b of document.querySelectorAll("[data-page]"))b.onclick=()=>{
      back=null;
      $("return").textContent="回到跨场预判";
      page(b.dataset.page);
    };
    for(const b of document.querySelectorAll("[data-size]"))b.onclick=()=>{
      size=b.dataset.size;
      review();
    };
    $("role").onchange=references;
    buildScopes();questions();review();cases();
    for(const [title,digest] of [["预先登记的方案",inputs.plan],["当时观察",seals.observations],
      ["时间估计",seals.timing],["结果证据",seals.evidence],["三种展示",seals.displays]]) {
      const line=p(title+" · SHA-256");
      line.append(el("code",digest));$("proof").append(line);
    }
  }
  try {boot();} catch(error) {
    $("error").hidden=false;
    throw error;
  }
})();
