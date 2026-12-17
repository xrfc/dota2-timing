"use strict";
(()=>{
  const $=id=>document.getElementById(id);
  const {el,time}=WaveScene;
  const {cards,examples,schedule,totals}=WaveReport;
  const item=c=>c.starts[0].item;
  const result=c=>c.starts[0].windows.at(-1);
  const base=c=>item(c).match_id+"-"+item(c).second;
  const label=c=>item(c).match_id+" · "+time(item(c).second);
  const groups=[
    ["all","全部原题",()=>true],
    ["linked","全程有据",c=>result(c).chain.status==="yes"],
    ["partial","有收款，前段缺证",c=>result(c).credit.status==="yes" && result(c).chain.status!=="yes"],
    ["near","到位但没收款",c=>result(c).position.status==="yes" && result(c).credit.status==="no"],
    ["far","交汇时离得远",c=>result(c).position.here && result(c).position.status==="no"],
    ["lost","缺本人位置",c=>result(c).crossing.status==="yes" && !result(c).position.here],
    ["unclear","交汇未锁定",c=>result(c).crossing.status!=="yes"],
    ["match","401 至 410 场",c=>c.catalog==="match"],
    ["transfer","501 至 524 场",c=>c.catalog==="transfer"]
  ];
  const cues={
    "401-46":"先看 20 秒，再点右箭头。等到哪一刻，才能把这笔钱算进来？",
    "408-46":"点“拉野”，把线上两只兵的编号和营里的逐个对照。",
    "410-2140":"点“起点”，再看“拉野”。这批己方兵一开始就在视野里吗？",
    "502-46":"交汇时间与预计相同。点“站位”，检查距离还差多少。",
    "510-2140":"先看起点估时，再点“交汇”。这次兵线比预计早到了几秒？",
    "516-46":"有交汇，缺同一步本人位置。能仅凭交汇判断自己就在附近吗？",
    "517-2140":"切换到后一秒，看看 30 秒窗口的右边界多了什么。"
  };
  // The CSP binds the exported bytes. This second check compares the JS
  // reconstruction against every registered window, including altered examples.
  function equal(a,b) {
    if (a===b) return true;
    if (!a || !b || typeof a!=="object" || typeof b!=="object" || Array.isArray(a)!==Array.isArray(b)) return false;
    const keys=Object.keys(a);
    return keys.length===Object.keys(b).length && keys.every(k=>Object.hasOwn(b,k) && equal(a[k],b[k]));
  }
  function validate() {
    if (WaveReport.scope!=="synthetic-only" || cards.length!==schedule.chapters || examples.length!==schedule.examples) return false;
    for (const c of [...cards,...examples]) {
      if (c.starts.length!==2) return false;
      for (const v of c.starts) {
        if (!equal(v.windows.map(w=>w.step),[180,240,600,900])) return false;
        if (!v.windows.every(w=>equal(w,MatchWave.analyze(v,w.step)))) return false;
      }
    }
    return true;
  }
  if (!validate()) {
    $("failure").textContent="浏览器核对与离线记录不一致。已停止展示，请重新校验独立包。";
    return;
  }
  for (const [key,name,accept] of groups) {
    const count=cards.filter(accept).length;
    $("filter").add(new Option(name+" · "+count,key));
  }
  const t=totals.first["30"], counts=t.stages;
  for (const [name,n] of [["原题",t.n],["两只进营",counts.pull.yes],["下一批交汇",counts.crossing.yes],
    ["本人到位",counts.position.yes],["交汇兵付款",counts.credit.yes],["全程有据",counts.chain.yes]]) {
    const box=el("div");
    box.append(el("b",n),el("small",name));
    $("totals").append(box);
  }
  let bank=cards, offset=0, compare=false;
  const current=()=>bank[$("case").selectedIndex];
  const mark=(id,on)=>$(id).setAttribute("aria-pressed",String(on));
  function show(cut) {
    const c=current(), drill=bank===examples;
    const shown=compare?cards.find(r=>r.key===base(c)):c;
    const view=shown.starts[offset];
    $("prev").disabled=c===bank[0];$("next").disabled=c===bank.at(-1);
    $("first").textContent=time(item(c).second);
    $("neighbor").textContent=time(item(c).second+1);
    mark("original",!drill);mark("examples",drill);mark("first",!offset);mark("neighbor",offset);
    $("compare").hidden=!drill;
    $("compare").textContent=compare?"回到改题":"对照原题";
    $("cue").textContent=drill?(compare?"正在看原题 "+label(c)+"。保持相同的起点和时限，可切回改题对比。":
      "改自 "+label(c)+"。"+c.note):(cues[c.key]||"点选起点、进营、交汇和付款，核对每一步各自的依据。");
    const inspect=$("inspect");
    inspect.dataset.key=shown.key;
    inspect.dataset.offset=offset;
    const step=cut??(["example-exact","example-one-step"].includes(c.key)?600:c.key==="example-duplicate"?630:900);
    const phase=step===900 && !compare && result(c).credit.status==="yes" && result(c).chain.reason==="pull"?"pull":null;
    inspect.replaceChildren(MatchWaveView.create(view,step,phase));
  }
  function pick() {
    offset=0;compare=false;
    show();
  }
  function list(drill,key=null) {
    const match=groups.find(g=>g[0]===$("filter").value)[2];
    bank=drill?examples:cards.filter(match);
    $("group").hidden=drill;
    $("case").replaceChildren(...bank.map((c,i)=>new Option(
      drill?String(i+1).padStart(2,"0")+" · "+c.title:label(c)+" · "+(item(c).team===2?"天辉":"夜魇"),c.key)));
    if (key && bank.some(c=>c.key===key)) $("case").value=key;
    pick();
  }
  const step=()=>Number($("inspect").firstChild.dataset.step);
  $("original").textContent="原题 "+cards.length;
  $("examples").textContent="改题 "+examples.length;
  $("original").onclick=()=>list(false);
  $("examples").onclick=()=>list(true);
  $("compare").onclick=()=>{compare=!compare;show(step());};
  $("filter").onchange=()=>list(false);
  $("case").onchange=pick;
  $("prev").onclick=()=>{$("case").selectedIndex--;pick();};
  $("next").onclick=()=>{$("case").selectedIndex++;pick();};
  $("first").onclick=()=>{offset=0;show(step());};
  $("neighbor").onclick=()=>{offset=1;show(step());};
  function load() {
    const key=location.hash.slice(1);
    $("filter").value="all";
    list(examples.some(c=>c.key===key),key);
  }
  load();
  window.addEventListener("hashchange",load);
  $("desk").hidden=false;$("failure").hidden=true;
})();
