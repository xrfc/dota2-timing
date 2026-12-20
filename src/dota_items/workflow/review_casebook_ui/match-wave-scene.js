// Render measured positions only. A dotted interval between two timestamps
// gives bounds on departure, never a track across the map.
"use strict";
const WaveScene=(()=>{
  const el=(tag,text,cls)=>{
    const node=document.createElement(tag);
    if (text!==undefined) node.textContent=text;
    if (cls) node.className=cls;
    return node;
  };
  const pad=n=>String(n).padStart(2,"0");
  const time=t=>pad(Math.floor(t/60))+":"+pad(t%60);
  const stamp=a=>{
    const step=a[1]-a[0]*30-1;
    return time(a[0])+(step?" +"+step+" 步":"");
  };
  const xy=pos=>pos?"("+pos.join(", ")+")":"未记录";
  const unit=e=>e.target.join("/");
  const gap=n=>{
    const d=Math.sqrt(n);
    if (Number.isInteger(d)) return String(d);
    if (d>500 && d.toFixed(2)==="500.00") return d.toFixed(4);
    return d.toFixed(2);
  };
  const gold=n=>n===null?"未知":n+" 金";
  const reasons={
    duplicate:"同一目标重复付款，暂不计入", site:"地点与本路不符", batch:"兵批不符",
    unbound:"未锁定交汇对象", generation:"编号相同，代次不同", target:"未参加首次交汇",
    early:"发生早于交汇", matched:"同路同批，目标吻合"
  };
  const kinds={move:"移动指令",hold:"守线指令",withdraw:"撤离指令",pulling:"跟踪己方兵",neutral:"野怪",
    engaged:"交战",join:"己方兵",opposing:"敌方兵",position:"本人位置",payment:"付款",close:"记录收齐",
    gap:"记录缺口",death:"阵亡",spawn:"重新出现",hits:"正补读数",spot:"视野",taken:"受到伤害",damage:"打出伤害"};
  const sites={lane:"线上",camp:"野区",other:"另一路",retreat:"后撤点",front:"前沿",flank:"侧面"};
  function svg(name,attrs,text) {
    const n=document.createElementNS("http://www.w3.org/2000/svg",name);
    for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
    if (text!==undefined) n.textContent=text;
    return n;
  }
  function plot(points,here,front,title) {
    const root=el("figure",undefined,"wv-plot");
    const chart=svg("svg",{viewBox:"0 0 500 204",role:"img","aria-label":title});
    chart.append(svg("title",{},title));
    const all=points.map(p=>p.xy);
    if (here) all.push(here);
    if (front) all.push(front);
    const xs=all.map(p=>p[0]), ys=all.map(p=>p[1]);
    const x0=Math.min(...xs), x1=Math.max(...xs), y0=Math.min(...ys), y1=Math.max(...ys);
    const scale=Math.min(418/Math.max(x1-x0,1),124/Math.max(y1-y0,1),0.34);
    const x=p=>250+(p[0]-(x0+x1)/2)*scale;
    const y=p=>103-(p[1]-(y0+y1)/2)*scale;
    for (let i=10;i<500;i+=30) chart.append(svg("path",{d:"M"+i+" 0v204",class:"wv-grid"}));
    for (let i=13;i<204;i+=30) chart.append(svg("path",{d:"M0 "+i+"h500",class:"wv-grid"}));
    if (front) {
      chart.append(svg("path",{d:"M"+x(front)+" 32v142",class:"wv-front"}),
        svg("text",{x:Math.max(68,Math.min(432,x(front))),y:22,"text-anchor":"middle"},"固定前沿"));
    }
    const links=points.filter(p=>p.role==="enemy" && p.distance!==undefined);
    if (here && links.length) {
      chart.append(svg("circle",{cx:x(here),cy:y(here),r:500*scale,class:"wv-ring"}));
      for (const p of links) {
        chart.append(svg("line",{x1:x(here),y1:y(here),x2:x(p.xy),y2:y(p.xy),
          class:"wv-measure "+(p.distance<=500**2?"wv-in":"wv-out")}));
      }
    }
    const legend=el("figcaption",undefined,"wv-key");
    const marks=new Set();
    function mark(point,label,role) {
      const g=svg("g",{transform:"translate("+x(point)+" "+y(point)+")",class:"wv-"+role});
      g.append(svg("title",{},label+" "+xy(point)));
      if (role==="enemy") g.append(svg("path",{d:"M0-9 9 0 0 9-9 0Z"}));
      else if (role==="hero") g.append(svg("circle",{r:10}),svg("circle",{r:4,class:"wv-center"}));
      else g.append(svg("rect",{x:-6,y:-6,width:12,height:12,rx:2}));
      chart.append(g);
      if (marks.has(role)) return;
      marks.add(role);
      legend.append(el("span",({hero:"◉ 本人",enemy:"◆ 敌兵",ally:"■ 己方兵"})[role],"wv-"+role));
    }
    for (const p of points) mark(p.xy,p.name,p.role);
    if (here) mark(here,"本人","hero");
    const enemies=front?[]:points.filter(p=>p.role==="enemy").sort((a,b)=>x(a.xy)-x(b.xy));
    for (const [i,p] of enemies.entries()) {
      // Keep the label attached to the measured point. Neighbors take
      // different rows so the matching and the unmatched enemy stay legible.
      const cx=x(p.xy), cy=y(p.xy), row=i%2?174:29;
      const label=Math.max(44,Math.min(456,cx));
      const tag=svg("g",{class:"wv-unit"+(p.paid?" wv-paid":"")});
      const dy=Math.sign(row-cy);
      tag.append(svg("line",{x1:cx,y1:cy+dy*10,x2:label,y2:row-dy*13}),
        svg("rect",{x:label-38,y:row-13,width:76,height:26,rx:6}),
        svg("text",{x:label,y:row+5,"text-anchor":"middle"},p.name));
      chart.append(tag);
    }
    if (links.length) legend.append(el("span","虚圈半径 500"));
    if (enemies.some(r=>r.paid)) legend.append(el("span","金框为收款目标","wv-paid"));
    const bar=scale*250;
    chart.append(svg("path",{d:"M18 181v6m0-3h"+bar+"m0-3v6",class:"wv-scale"}),
      svg("text",{x:24+bar,y:189},"250"),svg("text",{x:479,y:189,"text-anchor":"end"},"X →"));
    root.append(chart,legend);
    return root;
  }

  // A row is one entity and generation. Never draw a line through a batch
  // change, a gap, an unresolved match, or a receipt for a different target.
  function byUnit(view,w) {
    const root=el("div",undefined,"wv-trails");
    const events=new Map(view.events.map(e=>[e.id,e])), get=id=>events.get(id);
    const barrier=(a,b)=>w.barriers.some(id=>{
      const t=get(id).occurred[1];
      return a.occurred[1]<=t && t<=b.occurred[1];
    });
    function row(unitName,cells) {
      const item=el("div",undefined,"wv-trail");
      item.append(el("b",unitName));
      for (const [label,value,link] of cells) {
        const cell=el("div",undefined,link?"wv-joined":"");
        cell.append(el("small",label),el("span",value));item.append(cell);
      }
      root.append(item);
    }
    const batch=view.state.batch;
    if (batch===null || view.state.status!=="alive") {
      root.append(el("p","起点缺失，没有可以连续追踪的兵。","wv-note"));
      return root;
    }
    root.append(el("h4","第 "+batch+" 批 · 己方兵"));
    const tracked=new Set();
    for (const [before,after] of w.pull.routes) {
      const a=get(before), b=get(after), name=unit(a);
      tracked.add(name);
      const hit=w.fight.pairs.map(p=>get(p[1])).find(r=>unit(r)===name);
      const engaged=hit && !barrier(b,hit);
      row(name,[["最后在线",stamp(a.occurred)],["首次进营",stamp(b.occurred),true],
        ["同兵交战",engaged?stamp(hit.occurred):hit?"中间有缺口":"未核到",engaged]]);
    }
    const other=w.pull.refs.map(get).filter(r=>!tracked.has(unit(r)));
    if (other.length) {
      const sightings=other.map(e=>stamp(e.occurred)+" "+(sites[e.site]||e.site)+" "+unit(e));
      root.append(el("p","无法接成进营记录的观察 · "+sightings.join("，"),"wv-note"));
    } else if (!tracked.size) root.append(el("p","当前没有可配对的线上和进营记录。","wv-note"));
    root.append(el("h4","第 "+(batch+1)+" 批 · 首次交汇的敌兵"));
    const receipts=Object.keys(w.credit.reasons).map(get);
    const members=new Set(w.crossing.pairs.map(p=>p[1]));
    if (!members.size) root.append(el("p","尚无可归属的交汇对象。","wv-note"));
    for (const id of members) {
      const e=get(id), d=w.position.squared[id];
      const pay=receipts.find(r=>unit(r)===unit(e) && w.credit.reasons[r.id]==="matched");
      const late=pay && pay.occurred[1]>e.occurred[1], linked=w.chain.paid.includes(pay?.id);
      const label=linked?"整段收款":pay?"仅核回执":"可归属收款";
      const duplicate=receipts.some(r=>unit(r)===unit(e) && w.credit.reasons[r.id]==="duplicate");
      const absent=duplicate?"重复":w.seal?"无":"未知";
      row(unit(e),[["交汇",stamp(e.occurred)],["同一步距本人",d===undefined?"未知":gap(d),d!==undefined],
        ["付款发生",pay?stamp(pay.occurred):"—",linked && late],
        [label,pay?gold(pay.value)+" · "+stamp(pay.known):absent,Boolean(pay)]]);
    }
    for (const r of receipts) {
      if (w.credit.reasons[r.id]!=="matched") root.append(el("p",
        unit(r)+" · "+gold(r.value)+" · "+reasons[w.credit.reasons[r.id]],"wv-note"));
    }
    if (w.barriers.length) root.append(el("p","记录中断 · "+w.barriers.map(id=>
      stamp(get(id).occurred)+" "+kinds[get(id).kind]).join("，"),"wv-note"));
    root.append(el("p","收款标确认时刻。编号和代次相同才在一行，跨批次分开核对。","wv-note"));
    return root;
  }

  function scene(view,w) {
    const {state,item}=view;
    const byId=new Map(view.events.map(e=>[e.id,e]));
    const get=id=>byId.get(id), read=ids=>ids.map(get);
    const lanes=state.units.filter(u=>u.kind==="lane" && u.batch===state.batch);
    const ours=lanes.filter(u=>u.team===item.team), foes=lanes.filter(u=>u.team!==item.team);
    const routes=w.pull.routes.map(read), fights=w.fight.pairs.map(read), pairs=w.crossing.pairs.map(read);
    const enemies=read([...new Set(pairs.map(([,z])=>z.id))]);
    const here=get(w.position.here), crossing=enemies[0];
    const payments=read(Object.keys(w.credit.reasons));
    const missing=state.status!=="alive" || state.batch===null;
    const eta=state.wave_eta, at=item.second, q=w.chain;
    const sealevidence=w.seal?"记录已收齐":"尚未收齐";
    const noPull=()=>{
      if (w.pull.status==="no") return "已收齐，没见到拉野记录";
      if (ours.length<2) return "起点可见的己方兵不足两只";
      if (!w.pull.refs.length) return "还没跟到线上和进营记录";
      if (routes.length===1) return "仅一只兵有完整记录";
      const seen=read(w.pull.refs);
      if (w.barriers.length) return "跟踪中有记录缺口";
      if (seen.some(r=>r.site==="camp")) return "进营的兵与线上记录对不上";
      return "只看到线上记录，仍需等进营";
    };
    const signals=read(w.crossing.refs);
    const mixed=signals.some(a=>signals.some(b=>a.site==="lane" && b.site==="lane" &&
      a.batch!==b.batch && a.occurred[1]===b.occurred[1]));
    const noMeeting=w.crossing.status==="conflict"?"交汇单位的代次冲突":
      w.crossing.status==="no"?"本窗内未见有效交汇":mixed?"同一步有多批兵，无法锁定":"还没确认交汇";
    const least=here?Math.min(...Object.values(w.position.squared)):null;
    const firstPaid=payments.find(r=>q.paid.includes(r.id))||payments.find(r=>w.credit.reasons[r.id]==="matched");
    function receiptHint() {
      if (w.crossing.status==="conflict") return "交汇代次冲突，无法归属";
      if (w.credit.status==="conflict") return "同一目标重复付款";
      if (w.credit.amount===null) return payments.length?"有回执，归属待核对":"还没有可确认的收款";
      if (w.credit.amount===0) return "没有对应交汇敌兵的收款";
      return gold(w.credit.amount)+" · "+payments.filter(r=>w.credit.reasons[r.id]==="matched").length+" 笔";
    }
    const brief={
      start:missing?"起点观察缺失":"可见己方 "+ours.length+" 只 · 敌方 "+foes.length+" 只",
      pull:w.pull.status==="yes"?routes.length+" 只兵先在线上，后进营":noPull(),
      fight:fights.length?unit(fights[0][1])+" 与野怪交战":w.fight.status==="no"?"本窗内未见交战":"缺同一步的交战依据",
      crossing:crossing?"第 "+crossing.batch+" 批 · "+(crossing.occurred[0]-at)+" 秒后交汇":noMeeting,
      position:here?"最近 "+gap(least)+(least<=500**2?" · 在范围内":" · 超出 500"):crossing?"缺同一步的本人位置":"未锁定交汇时刻",
      credit:receiptHint()
    };
    if (missing) for (const k of Object.keys(brief)) if (k!=="start") brief[k]="缺起点，无法核对";
    const times={
      start:time(at),pull:routes.length?stamp(routes.at(-1)[1].occurred):null,
      fight:fights.length?stamp(fights[0][1].occurred):null,crossing:crossing&&stamp(crossing.occurred),
      position:here&&stamp(here.occurred),credit:firstPaid&&stamp(firstPaid.known)
    };
    const headline={
      start:"起点缺少观察",pull:w.pull.status==="no"?"没有拉野记录":"两只兵的去向还没对上",
      fight:w.fight.status==="no"?"已进营，未见交战":"进营后有没有交战？",
      crossing:w.crossing.status==="no"?"本窗未见下一批交汇":"尚未锁定下一批交汇",
      position:here?"交汇时本人在 500 以外":"缺交汇时的本人站位",
      credit:w.credit.status==="no"?"到位了，未见对应收款":"到位了，收款待确认",
      order:"进营、交战和交汇的顺序对不上",other_enemy:"靠近和收款对应两只兵",
      simultaneous:"交汇与付款在同一步",interrupted:"记录无法连续追到收款",
      linked:q.paid.length===1?"整段有据 · 目标 "+unit(get(q.paid[0])):"整段有据 · "+q.paid.length+" 笔收款"
    };
    const message={
      ...brief,linked:"本批两只兵进营，至少一只与野怪交战。下一批交汇时，回执对应的敌兵就在本人 500 范围内。",
      order:"交汇前还缺进营或交战依据，不能倒接。",
      other_enemy:"当时靠近 "+enemies.filter(e=>w.position.squared[e.id]<=500**2).map(unit).join("、")+
        "，回执对应 "+payments.filter(r=>w.credit.reasons[r.id]==="matched").map(unit).join("、")+"。",
      duplicate:"附近敌兵的付款重复，不能把另一只的收款接过来。",
      simultaneous:"付款与交汇在同一步，无法排出先后。",
      interrupted:"付款前出现记录缺口或生命段改变。局部事实仍保留。"
    };

    function detail(k) {
      const body=el("div",undefined,"wv-reading");
      const line=(a,b)=>{const row=el("p",undefined,"wv-line");row.append(el("b",a),el("span",b));body.append(row);};
      const note=text=>body.append(el("p",text,"wv-note"));
      const order=r=>stamp(r.occurred)+" "+kinds[r.kind]+" · "+(sites[r.site]||r.site);
      const commands=read(w.commands);
      if (missing) {
        note("没有可用的起点视角。保留缺失，不猜兵的位置或金币数。");
        return body;
      }
      if (k==="start") {
        const points=lanes.map(u=>({xy:u.xy,role:u.team===item.team?"ally":"enemy",name:u.entity.join("/")}));
        body.append(plot(points,state.xy,state.sites.front,"起点可见兵和本人位置"));
        line("当时可见","本人 "+xy(state.xy)+" · 前沿 "+xy(state.sites.front));
        for (const [title,units] of [["己方兵",ours],["敌方兵",foes]])
          line(title,units.map(u=>u.entity.join("/")+" "+xy(u.xy)).join("、")||"未看到");
        line("预计交汇",eta===null?"无估时":time(at+eta)+" · "+eta+" 秒后");
        note("前沿是估时用的固定点。斜线前后分别是实体编号和代次。");
      } else if (k==="pull" || k==="fight") {
        if (commands.length) line("本人指令",commands.map(order).join("，"));
        for (const [a,b] of routes) {
          const row=el("div",undefined,"wv-route");
          row.append(el("b",unit(a)),el("time",stamp(a.occurred)+" 线上"),el("i","离线区间"),el("time",stamp(b.occurred)+" 进营"));
          body.append(row);
        }
        if (w.pull.status!=="yes") {
          line("缺少依据",noPull());
          for (const [site,name] of [["lane","线上"],["camp","营内"]]) {
            const units=read(w.pull.refs).filter(e=>e.site===site);
            if (units.length) line(name,units.map(r=>unit(r)+" · "+stamp(r.occurred)).join("，"));
          }
        }
        for (const [n,r] of fights) line(stamp(r.occurred),unit(r)+" 与 "+unit(n)+" 同步出现 · 交战值 "+r.value);
        if (!fights.length) line("野怪交战",brief.fight);
        note("只能把离线时刻限定在最后一次在线之后、首次进营时或之前。指令不能证明是谁拉的野。");
      } else {
        if (crossing) {
          const units=read([...new Set(w.crossing.pairs.flat())]).map(r=>({
            name:unit(r),role:r.kind==="join"?"ally":"enemy",xy:r.xy,distance:w.position.squared[r.id],
            paid:payments.some(p=>unit(p)===unit(r) && w.credit.reasons[p.id]==="matched")}));
          body.append(plot(units,here?.xy,null,"交汇同一步的实测位置"+(here?"和本人到敌兵的距离":"，缺少本人位置")));
          if (k==="crossing") {
            const elapsed=crossing.occurred[1]-state.clock[1], delta=elapsed-30*eta;
            const diff=delta===0?"与预计一致":(delta<0?"比预计早 ":"比预计晚 ")+
              (delta%30?Math.abs(delta)+" 步":Math.abs(delta)/30+" 秒");
            line("实际交汇",stamp(crossing.occurred)+" · "+(eta===null?"起点缺少预计时刻":diff));
            for (const [a,b] of pairs) line(unit(a)+" 与 "+unit(b),"相距 "+gap(squared(a,b))+" · 交汇上限 250");
            const front=state.sites.front[0];
            for (const enemy of enemies) {
              const delta=(enemy.xy[0]-front)*(item.team===2?1:-1);
              line("敌兵 "+unit(enemy),"X = "+enemy.xy[0]+" · "+(delta===0?"与固定前沿同列":
                "较前沿向"+(delta<0?"己方":"对方")+"偏 "+Math.abs(delta)));
            }
            note("固定前沿 X = "+front+"。只比较横坐标，不推算中间走过的路。");
            note("只取最早一次有效交汇的全部配对。上一批进营与下一批交汇的先后，不能说明因果。");
          }
          if (k==="position") line("本人",here?stamp(here.occurred)+" · "+xy(here.xy):brief.position);
          for (const r of enemies) {
            const d=w.position.squared[r.id], paid=payments.some(p=>unit(p)===unit(r) && w.credit.reasons[p.id]==="matched");
            const dist=d===undefined?"距离未知":"距本人 "+gap(d)+(d<=500**2?" · 500 以内":" · 超出 500");
            line("敌兵 "+unit(r),[k==="position"?xy(r.xy):null,dist,paid?"有回执":null].filter(Boolean).join(" · "));
            if (k==="position" && d!==undefined) {
              const margin=Math.abs(Math.sqrt(d)-500);
              line("距边界",d===500**2?"正好 500":(d>500**2?"还差 ":"尚余 ")+
                (Number.isInteger(margin)?margin:margin.toFixed(margin<0.01?4:2))+" 单位");
            }
          }
          if (k==="position") note("按同一步的二维坐标核对，先比较距离平方，再显示近似值。不会拿前后一步的位置补齐。");
        } else {
          line("交汇",noMeeting);
          for (const e of read(w.crossing.refs)) line(unit(e),stamp(e.occurred)+" · "+kinds[e.kind]+" · 第 "+e.batch+" 批 · "+(sites[e.site]||e.site));
          note("只有下一批、同路、同一步的双方兵相距不超过 250 才能配对。");
        }
        if (k==="credit") {
          for (const r of payments) {
            line(gold(r.value)+" · "+unit(r),reasons[w.credit.reasons[r.id]]);
            const clocks=el("div",undefined,"wv-clocks");
            for (const [name,t] of [["发生",r.occurred],["接收",r.received],["能确认",r.known]]) {
              const cell=el("div");cell.append(el("small",name),el("b",stamp(t)));clocks.append(cell);
            }
            body.append(clocks);
          }
          if (!payments.length) note(w.seal?"这个窗口已经收齐，没看到付款。":"截至这里还没确认付款，也没有收齐记录，保留未知。");
          const ledger=el("dl",undefined,"wv-money");
          const unlinked={conflict:"记录冲突",unknown:"依据不足",no:"条件未满足"};
          const whole=q.amount===null?unlinked[q.status]:gold(q.amount);
          for (const [name,value] of [["回执原始合计",gold(w.credit.raw)],["交汇敌兵收款",gold(w.credit.amount)],
            ["整段收款",whole]]) ledger.append(el("dt",name),el("dd",value));
          ledger.dataset.status=q.status;
          body.append(ledger);
          if (payments.length) note("先按目标查重，再核对地点、批次和先后。要计入整段，还需有进营和交战依据，且本人在下一批交汇时靠近后来付款的敌兵。回执不能证明尾刀或拉野收益。");
        }
      }
      if (w.barriers.length) for (const b of read(w.barriers)) line(stamp(b.occurred),kinds[b.kind]+" · 保留已观察到的事实");
      return body;
    }
    return {brief,times,detail,heading:headline[q.reason],description:message[q.reason],sealevidence};
  }
  function squared(a,b) {return (a.xy[0]-b.xy[0])**2+(a.xy[1]-b.xy[1])**2;}
  return {el,time,stamp,xy,unit,gold,kinds,sites,reasons,byUnit,scene};
})();
