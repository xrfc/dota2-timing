"use strict";

// Local answers are deliberately absent from requests, history and storage.
const MatchCoachView=(()=>{
  const g=MatchGuide;
  const answers={yes:"能",no:"不能",unknown:"看不准"};
  const question={opening:"接到第一波兵",hit:"击杀目标兵并拿到钱",wave:"接到下一波兵",
    exit:"清完营地再回线收到下一波兵的钱",support:"赶到战场并参与交战",siege:"撤到脱离点"};
  const original={
    opening:["敌兵可见","看得到队友","撤路未封"],
    hit:["目标生命不超过 90","普攻就绪","当前已在射程内"],
    wave:["敌兵可见","看得到队友","营地消息在 5 秒内"],
    exit:["一塔还在","可见野怪","有下波预计时间"],
    support:["传送可用","落点成立","传送来得及接应队友","传送赶得上目标窗口"],
    siege:["可以买活","关键技能可用","撤路未封"]
  };
  const routes={front:"到兵线前沿",approach:"走进射程",camp:"进营再回原站",
    walk:"步行",teleport:"传送",retreat:"到撤退点"};
  const tests={visible_wave:"当批敌兵可见",in_window:"预计下波在窗口内",low:"目标生命不高于 90",
    ready:"普攻就绪",visible_camp:"近野营内能看到野怪",available:"传送可用",landing:"落点成立",route:"撤路未封"};
  const caution={
    opening:"走到前沿时，兵线可能已经移动。再查双方交汇和本人站位。",
    hit:"只算贴近所需的时间。前摇、弹道和其他人的出手仍能改变结果。",
    wave:"按当前前沿估时。交汇位置会变，看到下一波也可能赶不到。",
    exit:"只算往返。清营、绕行和等待都要从剩余时间里扣。",
    support:"按队友、目标和题目中最短的窗口看。即使到场，也可能赶不上交战。",
    siege:"只算走到撤退点。途中受控或对方买活仍可能让撤离失败。"
  };
  const followUp={
    opening:"核对两军交汇时，自己站在哪里。",
    hit:"沿出手、命中、致死和入账，逐一核对目标兵。",
    wave:"对照下波兵实际交汇的位置和本人到达的时刻。",
    exit:"核对清营和返线先后，再查看两笔钱分别来自哪里。",
    support:"先查到场，再看交战时刻和目标何时结束。",
    siege:"分开看撤退指令、实际脱离和之后的存活记录。"
  };
  const seconds=n=>n===null?"未知":Number((n/10).toFixed(1))+" 秒";
  const verdict=(v,actual)=>{
    if(!v)return "未填写";
    if(v==="unknown")return "未下判断";
    if(actual==="unknown"||actual==="conflict")return "无法核对";
    return v===actual?"与实况一致":"与实况不同";
  };
  function prompt(s,refresh) {
    const {el,button}=MatchView, {span}=s.timed;
    const box=el("div",undefined,"guess-box");
    const label=el("p",span+" 秒内能"+question[s.item.topic]+"吗？");
    label.id="guess-title";
    const controls=el("div",undefined,"coach-switch");
    controls.setAttribute("role","group");
    controls.setAttribute("aria-labelledby",label.id);
    function select(value) {
      if(s.a)return;
      s.guess=s.guess===value?null:value;
      for(const b of controls.children)b.setAttribute("aria-pressed",String(s.guess===b.dataset.guess));
      refresh();
    }
    for(const [v,text] of Object.entries(answers)) {
      const b=button(text,()=>select(v));
      b.dataset.guess=v;
      b.setAttribute("aria-pressed",String(s.guess===v));
      b.disabled=!!s.a;
      controls.append(b);
    }
    box.append(el("small",s.a?"已锁定预判":"先猜结果 · 可选"),label,controls);
    return box;
  }

  function timeRow(p,delay,budget) {
    const {el}=MatchView;
    const box=el("div",undefined,"route-time");
    const label=el("div",undefined,"row"), flags=Object.entries(p.checks);
    const disabled=flags.some(([,flag])=>flag===false);
    const duration=p.legs.length>1?p.legs.map(seconds).join(" + "):seconds(p.duration);
    const details=flags.map(([name,flag])=>tests[name]+(flag===null?"（未知）":flag?" ✓":" ×"));
    const caption=disabled?"条件不满足":p.status==="unknown"?"待核实":
      p.margin<0?"来不及，差 "+seconds(-p.margin):p.margin===0?"刚好赶上":"余 "+seconds(p.margin);
    label.append(el("b",routes[p.via]),el("b",caption,p.status==="yes"?"good":"warm"));
    box.append(label);
    if(!disabled && p.duration!==null && budget!==null && budget>0) {
      const bar=el("progress");
      bar.max=budget;bar.value=Math.min(budget,p.duration+10*delay);
      bar.setAttribute("aria-hidden","true");
      bar.className=p.status;
      box.append(bar);
    }
    if(!disabled)details.unshift("估时 "+duration);
    if(details.length)box.append(el("small",details.join(" · ")));
    return box;
  }

  function timer(s) {
    const {el,button}=MatchView;
    const box=el("details",undefined,"try-delay");
    box.append(el("summary","多等几秒，还赶得上吗？"));
    const top=el("div",undefined,"row");
    const label=el("label","出发前等待"), value=el("output");
    const slider=el("input");
    slider.type="range";slider.id="extra-wait";slider.min=0;slider.max=s.timed.span;
    slider.step=1;slider.value=0;slider.autocomplete="off";label.htmlFor=slider.id;
    value.htmlFor.add(slider.id);
    top.append(label,value);
    const paths=el("div"), note=el("p",undefined,"time-result");
    note.setAttribute("role","status");
    function recalc() {
      const wait=Number(slider.value), trial=MatchCoach.timing(s.p,wait);
      slider.setAttribute("aria-valuetext",wait+" 秒");
      value.textContent=wait+" 秒";
      paths.replaceChildren(...trial.paths.map(p=>timeRow(p,wait,trial.budget)));
      note.textContent="等 "+wait+" 秒后，"+g.predict[trial.prediction]+"。仅改变估时，原有记录保持不变。";
    }
    slider.oninput=recalc;
    const reset=button("恢复 0 秒",()=>{slider.value=0;recalc();},"text");
    const limit=s.timed.budget===null?"缺少截止时间":"可用时间 "+seconds(s.timed.budget);
    const a=s.p.state;
    const span=v=>v===null?"未知":v+" 秒";
    const from=s.item.topic==="support"?"队友 "+span(a.ally_eta)+"，目标 "+span(a.objective_eta)+"。":
      ["wave","exit"].includes(s.item.topic)?"预计下波 "+span(a.wave_eta)+"。":"";
    const flags=MatchChecks.premises(s.item,a);
    const assumptions=original[s.item.topic].map((name,i)=>name+(flags[i]===null?"（未知）":flags[i]?" ✓":" ×"));
    box.append(el("p","原条件　"+assumptions.join(" · "),"note"),
      el("p",from+limit+"。按当前移速走直线，估时把每段下界向上取到 0.1 秒。","note"),
      top,slider,paths,note,el("p",caution[s.item.topic],"note"),reset);
    recalc();
    return box;
  }

  function comparison(s,answer,jump,unresolved) {
    const {el,button}=MatchView;
    const {goal,span,prediction}=s.timed;
    const actual=answer.status;
    const box=el("section",undefined,"guess-review");
    box.setAttribute("aria-label","预判与实况");
    const head=el("div",undefined,"guess-head");
    head.append(el("b",s.timed.span+" 秒内 · "+question[s.item.topic]),
      el("span",g.statuses[actual],"answer "+actual));
    const table=el("div",undefined,"guess-grid");
    for(const [name,v] of [["我的预判",s.guess],["原条件",s.p.forecast.prediction],["按时间估计",s.timed.prediction]]) {
      const col=el("div");
      col.append(el("small",name),el("b",answers[v]||"—"),el("small",verdict(v,actual)));
      table.append(col);
    }
    const advice=unresolved ||
      (prediction==="yes" && actual==="no"?"估计时间够，实际没做到。":
        prediction==="no" && actual==="yes"?"估计赶不上，实况却做到了。":"") + followUp[s.item.topic];
    // Keep the proof pinned to the question even if another window is selected below.
    const evidence=button("核对 "+span+" 秒内的实况 ↗",
      ()=>jump(answer.refs.at(-1),goal,span),"text guess-proof");
    box.append(head,table,el("p",advice,"note"),evidence);
    if(s.timed.paths.length)box.append(timer(s));
    else box.append(el("p",s.p.state.status==="dead"?"已阵亡，本题保留空白估计。":"缺少本人观察，无法估时。","note"));
    return box;
  }
  function pickReason(c) {
    const rule={first:"原首条",risk:"风险优先",positive:"补一条正面",spread:"分散复习"};
    const gap=c.gap===null?"":" · "+(c.fresh?"新题型":"已有题型")+" · 最近相隔 "+c.gap+" 秒";
    return MatchView.el("p",rule[c.rule]+" · 原第 "+c.prior+" 条"+gap,"pick-reason");
  }

  // Only an explicit, fully verified game summary carries the candidate evidence.
  function orders(data,draw,revisit) {
    const {el,button}=MatchView;
    const pool=MatchReview.retained(data.evidence);
    const study=MatchCoach.arrange(pool);
    const box=el("section",undefined,"coach-orders"), top=el("div",undefined,"row");
    const controls=el("div",undefined,"coach-switch"), stats=el("p",undefined,"order-stats");
    controls.setAttribute("role","group");
    controls.setAttribute("aria-label","本场选例方式");
    stats.setAttribute("role","status");
    const caption=el("p",undefined,"note");
    const remaining=el("section",undefined,"other-risks");
    remaining.setAttribute("aria-label","本次未选的风险");
    const prior=new Set(data.clips.map(c=>c.selection_id));
    const added=study.selected.filter(c=>!prior.has(c.selection_id)).length;
    function show(spread) {
      const choices=spread?study.selected:data.clips;
      const risks=choices.filter(c=>c.role==="risk").length;
      const topics=new Set(choices.map(c=>c.topic)).size;
      for(const b of controls.children)b.setAttribute("aria-pressed",String(spread===(b.dataset.order==="spread")));
      stats.textContent=topics+" 种题型　"+risks+" 条风险　"+(choices.length-risks)+" 条正面";
      caption.textContent=spread?
        "先看原首条，第二条优先风险，前三条尽量保留正面。优先不同题型，再拉开时间。"+
        (added?"与原顺序相比换入 "+added+" 条。":"两种方法选中了同一组片段。"):
        "原顺序先看风险，同类按时间排。可切换到分题复习，比较其他阶段做得好的地方。";
      const chosen=new Set(choices.map(c=>c.selection_id));
      const missed=pool.filter(c=>c.role==="risk"&&!chosen.has(c.selection_id));
      remaining.hidden=!missed.length;
      remaining.replaceChildren();
      if(missed.length) {
        const label=el("b","还有 "+missed.length+" 条风险没进这次复习");
        remaining.append(label,el("p","以下来自同一批去重候选。可单独复习，不占前五名额。","note"));
        for(const c of missed) {
          const topic=g.topics[c.topic];
          const fact=c.kind===MatchContract.primary[c.topic][0]?
            topic.goals[c.kind]+" · 未达到":g.kinds[c.kind];
          const earlier=pool.indexOf(c)+1;
          const origin=earlier<=data.clips.length?"原第 "+earlier+" 条":"原前五以外";
          const sameTopic=choices.find(item=>item.topic===c.topic);
          const alt=study.selected.find(item=>item.selection_id===c.selection_id);
          const placement=spread?origin:(alt?"分题第 "+alt.rank+" 条":"分题也未选");
          const context=placement+(sameTopic?" · 同题已选 "+g.time(sameTopic.second):"");
          const link=button("",()=>revisit(c.selection_id),"risk-link");
          link.append(el("strong",g.time(c.second)+"　"+topic.title),
            el("span",fact),el("small",context),el("span","复习 →"));
          remaining.append(link);
        }
      }
      stats.textContent+="　另有 "+missed.length+" 条风险未选";
      draw(choices);
    }
    for(const [key,text] of [["original","原顺序"],["spread","分题复习"]]) {
      const b=button(text,()=>show(key==="spread"));
      b.dataset.order=key;
      controls.append(b);
    }
    top.append(controls,stats);
    box.append(top,caption,remaining);
    if(pool.length>data.clips.length) {
      const details=el("details"), entries=el("ol");
      details.append(el("summary","比较 "+pool.length+" 个候选的去向"));
      for(const [i,c] of pool.entries()) {
        const alt=study.selected.find(r=>r.selection_id===c.selection_id);
        const label=el("li");
        const jump=button(g.time(c.second)+" · "+g.topics[c.topic].title,
          ()=>revisit(c.selection_id),"text review-candidate");
        label.append(jump,
          el("span",i<data.clips.length?"原第 "+(i+1):"原未选"),
          el("span",alt?"分题第 "+alt.rank:"分题未选"));
        entries.append(label);
      }
      details.append(entries);box.append(details);
    }
    show(false);
    return box;
  }
  const labels=Object.freeze({answers,question,original,routes,tests,caution});
  return {prompt,comparison,orders,pickReason,labels};
})();
