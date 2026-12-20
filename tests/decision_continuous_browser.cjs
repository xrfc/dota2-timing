"use strict";
// The CDP profile belongs exclusively to this test. No remote resources or replays.
const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const root="/continuous/";
const posts=["observation","action","outcome","highlights"].map(p=>root+p);

function intercept() {
  const read=window.fetch.bind(window);
  window.posted=[];
  window.fetch=async (path,options)=>{
    if (options.body) window.posted.push([path,JSON.parse(options.body)]);
    if (window.lose===path) {
      window.lose=null;
      throw new TypeError("Dropped synthetic request");
    }
    const response=await read(path,options);
    if (window.forge!==path) return response;
    window.forge=null;
    const data=await response.json();
    // A coherent observation in isolation, inconsistent with the summary.
    data.practice.situation.objective_eta+=1;
    const body=JSON.stringify(data);
    const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(body));
    const headers=new Headers(response.headers);
    headers.set("X-Review-SHA256",Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join(""));
    return new Response(body,{headers});
  };
}

async function review({send,run,until,failures},width,height) {
  const touch=width<=768;
  for (const api of ["Page","Runtime","Network"]) await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
  if (touch) await send("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:1});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+intercept+")()"});
  async function key(name,code) {
    for (const type of ["keyDown","keyUp"]) await send("Input.dispatchKeyEvent",{
      type,key:name,code:name,windowsVirtualKeyCode:code,nativeVirtualKeyCode:code,
      text:type==="keyDown" && name==="Enter"?"\r":""});
  }
  const text=sel=>run(s=>document.querySelector(s).textContent,sel);
  const waitStep=k=>until(step=>!document.querySelector("#scene")?.hidden &&
    document.querySelector("#progress [aria-current] b")?.textContent===String(step),k);
  async function activate(sel) {
    if (!touch) {
      await run(s=>document.querySelector(s).focus(),sel);
      await key("Enter",13);
      return;
    }
    const pt=await run(s=>{
      const b=document.querySelector(s);
      b.scrollIntoView({behavior:"instant",block:"center",inline:"center"});
      const r=b.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      return !b.disabled && b.contains(document.elementFromPoint(x,y)) ? {x,y} : null;
    },sel);
    assert(pt,"hidden touch target "+sel);
    await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});
    await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  }
  async function layout(label) {
    const box=await run(()=>({
      page:document.documentElement.scrollWidth,view:innerWidth,
      bad:[...document.querySelectorAll(".choice-set button,.trace-control,.seek,.clip,.trace-list,.witness,.event-jump,.journey-top,.trip-filter,.trace-bar,.visit-link,.visit-overview,.timing-evidence,.timing-check,.timing-links,.comparison")]
        .filter(n=>n.offsetWidth>0 && (n.scrollWidth>n.clientWidth+2 ||
          n.getBoundingClientRect().right>innerWidth+1 || n.getBoundingClientRect().left< -1))
        .map(n=>n.className)}));
    assert(box.page<=box.view+1,label+" "+JSON.stringify(box));
    assert.deepEqual(box.bad,[],label);
  }
  async function screenshot(name,target) {
    await layout(name);
    if (!folder && target!=="#progress") return;
    await run(s=>{
      if (!s) scrollTo(0,0);
      else document.querySelector(s).scrollIntoView({block:"start",behavior:"instant"});
      return document.body.offsetHeight;
    },target);
    if (target==="#progress") {
      const strip=await run(()=>[...document.querySelectorAll("#progress button")].map(b=>{
        const r=b.getBoundingClientRect();
        return {n:b.querySelector("b").textContent,current:b.getAttribute("aria-current")==="step",
          visible:b.contains(document.elementFromPoint(r.left+10,r.top+r.height/2))};
      }));
      assert.deepEqual(strip.map(b=>b.n),["1","2","3","4","5","6"]);
      assert(strip.every(b=>b.visible),name+" progress strip is obscured");
      assert.equal(strip.filter(b=>b.current).length,1);
      if (name.startsWith("target-event-")) assert(strip[4].current);
    }
    if (!folder) return;
    const {data}=await captureFrame(send);
    writeFileSync(folder+"/"+name+"-"+width+".png",Buffer.from(data,"base64"));
  }
  async function at(t) {
    await until(t=>document.querySelector("#time")?.textContent===t && !document.querySelector("#scene").hidden,t);
    await waitStep(1);
    assert(await run(()=>!document.querySelector(".windows,.journey-map,.witness,textarea,.answer,.clip,.insight")));
    await layout("before");
  }
  async function seek(t) {
    await run(t=>{
      const b=document.querySelector("#moments input");
      b.value=t;
      b.dispatchEvent(new Event("input"));
    },t);
    await activate("#moments .seek");
    await at(Math.floor(t/60)+":"+String(t%60).padStart(2,"0"));
  }
  const choose=id=>run(id=>{
    const menu=document.querySelector("#match");
    menu.value=id;
    menu.dispatchEvent(new Event("change"));
  },id);
  async function reveal() {
    await activate("#next");await waitStep(2);
    await activate("#skip");await waitStep(3);
    await activate("#next");await waitStep(4);
  }
  await send("Page.navigate",{url:host+root});
  await at("10:00");
  await activate('[aria-label="后一秒"]');
  await at("10:01");
  await run(()=>document.querySelector("#moments input").focus());
  await key("ArrowRight",39);
  await key("Enter",13);
  await at("10:02");
  await seek(613);
  await screenshot("situation");
  await activate("#next");
  await waitStep(2);
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".choice-set")].map(g=>g.querySelectorAll("button").length)),[3,4,2,3,1]);
  await activate('.action-option[value="clear"]');
  await until(()=>!!document.querySelector("#clearing"));
  await run(()=>{
    for(const [k,v] of [["clearing",6],["returning",4]]) {
      const input=document.getElementById(k);
      input.value=v;
      input.dispatchEvent(new Event("input"));
    }
    const reason=document.querySelector("#reason");
    reason.value="观察敌人的动向，清不完就先回线。";
    reason.dispatchEvent(new Event("input"));
  });
  assert.match(await text("#budget-result"),/还剩约/);
  await screenshot("choices",touch?"#guide":"#progress");
  assert(await run(()=>window.posted.every(([p])=>p.endsWith("observation"))));
  {
    await run(()=>{window.lose="/continuous/action";});
    await activate("#next");
    await until(()=>!document.querySelector("#fault").hidden);
    assert.equal(await run(()=>document.querySelector("#returning").value),"4");
    await screenshot("retry-action","#fault");
    await activate("#retry");
  }
  await waitStep(3);
  assert(!await run(()=>!!document.querySelector(".windows,[data-kind=camp_clear],[data-kind=neutral_damage],.joined-sequence")));
  await activate('[data-kind="attack_neutral"]');
  assert.match(await text(".witness"),/10:18.*攻击野怪/);
  assert.match(await text(".witness"),/410\/1/);
  await screenshot("attack",touch?"#map-card":"#progress");
  await activate("#next");await waitStep(4);
  assert.match(await text(".visit-overview"),/离线 10:16.*回线 10:26.*入营 10:17.*首攻 10:18.*首次伤害 10:18.*首笔实收 10:21.*清营 10:22.*可确认 10:24.*接线实收 10:33/);
  assert(!await run(()=>!!document.querySelector(".visit-link:disabled")));
  await activate(".visit-link[data-confirm]");
  assert.match(await text(".witness"),/10:24.*清营可确认/);
  await activate(".trip-filter button:first-child");
  await activate('[data-kind="camp_clear"]');
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".clocks dd")].map(n=>n.textContent)),["10:22","10:23","10:24"]);
  assert.match(await text("#step-content"),/32 金/);
  await screenshot("journey",touch?"#map-card":"#progress");
  await activate(".witness summary");
  assert.match(await text(".witness code"),/^[a-f0-9]{64}$/);
  await activate("#next");await waitStep(5);
  assert.match(await text("#step-content"),/清野后接上下一波/);
  assert.match(await text(".insight.positive"),/营地 9 · 10:24 确认清营/);
  await screenshot("timing",touch?".timing-evidence":"#progress");
  assert.match(await text(".timing-evidence"),/清营发生 10:22.*表中用确认时刻 10:24/);
  assert(!await run(()=>!!document.querySelector(".timing-links :disabled")));
  await activate(".timing-links [data-confirm]");
  assert.match(await text(".witness"),/10:24.*清营可确认.*营地 9/);
  await activate(".timing-links [data-witness-kind=return_to_wave]");
  assert.match(await text(".witness"),/10:26/);
  await activate("#next");await waitStep(6);
  await activate("#next");await at("10:14");
  assert(!await run(()=>document.body.textContent.includes("清不完就先回线")));
  await run(()=>history.back());
  await at("10:13");
  assert(await run(()=>!document.querySelector(".witness,.windows")));

  for (const code of ["clear","enter"]) {
    if (code==="clear") await seek(746);
    else {await activate("#reset");await at("12:26");}
    assert.match(await text("#context"),/起点已在营地 10 内。估时指营地 9/);
    await activate("#next");await waitStep(2);
    await activate('.action-option[value="'+code+'"]');
    await run(()=>{
      for (const [k,v] of [["clearing",6],["returning",4]]) {
        const input=document.getElementById(k);
        input.value=v;
        input.dispatchEvent(new Event("input"));
      }
    });
    assert.match(await text(".budget"),/目标营地 9.*1.1 秒/);
    await screenshot("plan-"+code,touch?".budget":"#progress");
    await activate("#next");await waitStep(3);
    assert.match(await text(".comparison"),/营地 9.*12:31.*尚未核到在营内出手/);
    assert.doesNotMatch(await text(".comparison"),/12:27/);
    assert.match(await text("#step-content"),/起点已在营地 10 内/);
    assert(!await run(()=>!!document.querySelector(".timing-check,[data-kind=camp_clear]")));
    await screenshot("action-"+code,touch?"#guide":"#progress");
    await activate("#next");await waitStep(4);
    assert.match(await text(".visit-overview"),/营 10.*清营 12:29.*营 9.*入营 12:31/);
    assert.match(await text(".contest-proof"),/营地 10 · 野怪 414\/1.*本人出手 12:27.*他人伤害 12:28/);
    await screenshot("visits-"+code,".visit-overview");
    await activate(".contest-proof [data-witness-kind=competing_damage]");
    assert.match(await text(".witness"),/12:28.*其他玩家伤害.*营地 10.*414\/1/);
    await activate(".contest-proof [data-witness-kind=attack_neutral]");
    assert.match(await text(".witness"),/12:27.*攻击野怪.*营地 10.*414\/1/);
    const clear=".visit-witnesses [data-witness-kind=camp_clear]";
    const entry=".visit-witnesses [data-witness-kind=enter_camp_area]";
    const witness=async sel=>run(s=>document.querySelector(s).dataset.witness,sel);
    const clearId=await witness(clear),entryId=await witness(entry);
    assert.notEqual(clearId,entryId);
    await activate(clear);
    assert.match(await text(".witness"),/12:29.*清营发生.*营地 10/);
    assert.equal(await text(".witness code"),clearId);
    assert.deepEqual(await run(()=>[...document.querySelectorAll(".clocks dd")].map(n=>n.textContent)),["12:29","12:29","12:29"]);
    await screenshot("other-camp-"+code,touch?"#journey":"#progress");
    await activate(entry);
    assert.match(await text(".witness"),/12:31.*营地 9/);
    assert.equal(await text(".witness code"),entryId);
    assert.match(await text(".clocks"),/tick 22531/);
    await activate("#next");await waitStep(5);
    await screenshot("target-"+code,".timing-evidence");
    assert.match(await text(".insight.result"),/野怪被争夺.*营地 10 · 野怪 414\/1 · 12:27 本人出手/);
    assert.match(await text(".timing-evidence"),/入营按位置采样 12:31.*22531/);
    assert.doesNotMatch(await text(".timing-evidence"),/12:29|营地 10/);
    assert.equal(await run(()=>document.querySelectorAll(".timing-links button").length),1);
    if (folder && touch) assert(await run(()=>document.querySelector(".timing-check caption").getBoundingClientRect().top>=document.querySelector("#progress").getBoundingClientRect().bottom));
    assert.equal(await witness(".timing-links button"),entryId);
    await activate(".timing-links button");
    assert.equal(await text(".witness code"),entryId);
    assert.match(await text(".witness"),/12:31.*营地 9/);
    assert.match(await text(".event-jump[aria-current=true]"),/第 1 趟.*营 9.*第 2 站/);
    await screenshot("target-event-"+code,touch?"#journey":"#progress");
    const rows=await run(()=>[...document.querySelectorAll(".timing-check tbody tr")]
      .map(r=>[...r.cells].map(c=>c.textContent)));
    assert.deepEqual(rows.slice(0,3),[
      ["进入营地","1.1","5"],["确认清营","7.1","未确认"],["清后回线","11.1","未确认"]]);
    assert.match(await text(".timing-check caption"),/营地 9.*第 1 趟.*第 2 站/);
    assert.match(await text("#step-content"),/第 1 趟第 2 站（营地 9）进营后没有确认攻击/);
    await activate("#next");await waitStep(6);
    assert((await text(".practice-question")).endsWith("？"));
    if (code==="clear") await screenshot("next-match",touch?"#guide":"#progress");
  }
  for (const origin of [745,747,748,749]) {
    await seek(origin);
    await activate("#next");await waitStep(2);
    await activate('.action-option[value="clear"]');
    for (const [selector,value] of [["#clearing","6"],["#returning","4"]]) {
      await run(s=>document.querySelector(s).focus(),selector);
      await send("Input.insertText",{text:value});
    }
    await activate("#next");await waitStep(3);
    await activate("#next");await waitStep(4);
    assert.match(await text(".visit-overview"),/营 10.*清营 12:29.*营 9.*入营 12:31/);
    await activate("#next");await waitStep(5);
    assert.deepEqual(await run(()=>[...document.querySelectorAll(".timing-check td:last-child")]
      .slice(0,3).map(c=>c.textContent)),[String(751-origin),"未确认","未确认"]);
    await activate("#next");await waitStep(6);
  }
  {
    await seek(790);
    await reveal();
    assert(!await run(()=>!!document.querySelector(".visit-link:disabled")));
    assert.equal(await run(()=>document.querySelectorAll(".trip-filter button").length),3);
    await activate(".trip-filter button:nth-child(3)");
    assert(!await run(()=>[...document.querySelectorAll("[data-kind=neutral_gold]")].some(b=>b.offsetHeight>0)));
    assert(await run(()=>!!document.querySelector("[data-kind=camp_clear]").offsetHeight));
    await activate("[data-kind=camp_clear]");
    await screenshot("return",touch?"#map-card":"#progress");
    await activate(".trip-filter button:nth-child(2)");
    await activate("[data-kind=neutral_gold]");
    assert.deepEqual(await run(()=>[...document.querySelectorAll(".clocks dd")].map(n=>n.textContent)),["13:15","13:20","13:22"]);
    await seek(734);
    await reveal();
    assert.equal(await run(()=>document.querySelectorAll(".visit-witnesses").length),3);
    assert(!await run(()=>!!document.querySelector(".visit-link:disabled")));
    await screenshot("three-visits",touch?".visit-overview":"#progress");
    await seek(856);
    await reveal();
    await activate("[data-kind=position_lost]");
    assert.match(await text(".witness"),/位置未知/);
    assert(await run(()=>!document.querySelector(".hero-dot")));
    await screenshot("gap",touch?"#map-card":"#progress");
    await seek(861);
    assert.match(await text("#map-card"),/未知|不明|缺/);
    await reveal();
    await waitStep(4);
    await seek(899);
    await reveal();
    assert.match(await text("#step-content"),/不全/);
    await activate('[value="highlights"]');
    await activate("#sift");
    await until(()=>document.querySelectorAll(".clip").length===5);
    assert(!await run(()=>!!document.querySelector(".clip .insight,.clip-results")));
    await activate(".clip button");
    await at("10:46");
    assert.match(await text("#selection-origin"),/本场重点.*赛后/);
  }
  await activate('[value="summary"]');
  await activate("#sift");
  await until(()=>document.querySelectorAll(".clip .insight").length===5);
  assert.match(await text(".clip:nth-child(2) .clip-results"),/营地 9.*10:24 确认清营.*10:30/);
  assert.match(await text(".clip:nth-child(5) .clip-results"),/12:26.*营地 10 · 野怪 414\/1 · 12:27/);
  assert.doesNotMatch(await text(".clip:nth-child(5) .clip-results"),/确认清营/);
  await screenshot("continuous-summary","#practice");
  {
    await run(()=>{window.forge="/continuous/observation";});
    await activate(".clip:nth-child(2) button");
    await until(()=>!document.querySelector("#fault").hidden);
    assert(await run(()=>document.querySelector("#scene").hidden));
    await activate("#retry");
  }
  await at("10:13");
  assert.match(await text("#selection-origin"),/本场总结.*赛后/);
  assert.equal(await run(()=>location.hash),"#post-summary");
  await screenshot("from-summary","#practice");
  await reveal();
  assert.match(await text("#step-content"),/32 金/);
  await activate("#reset");
  await at("10:13");
  assert.match(await text("#selection-origin"),/赛后/);
  {
    await choose("302");await at("10:00");
    await seek(707);await reveal();
    await activate('[data-kind="death"]');
    assert.deepEqual(await run(()=>[...document.querySelectorAll(".clocks dd")].map(n=>n.textContent)),["11:50","11:52","11:54"]);
    assert.match(await text(".visit-overview"),/已在营内 11:47.*清营 11:49/);
    assert(!(await text("#step-content")).includes("是否清空未知"));
    await screenshot("death",touch?"#map-card":"#progress");
    await seek(733);
    await reveal();
    const positions=await run(()=>{
      const slider=document.querySelector(".trace-bar input"),points=[];
      for (let i=734;i<=763;i++) {
        slider.value=i;
        slider.dispatchEvent(new Event("input"));
        const dot=document.querySelector(".hero-dot");
        points.push([dot?.cx.baseVal.value,dot?.cy.baseVal.value]);
      }
      slider.value=750;
      slider.dispatchEvent(new Event("input"));
      return points;
    });
    assert(positions.every(([x,y])=>x>=19 && x<=581 && y>=19 && y<=227));
    await screenshot("walk",touch?"#map-card":"#progress");
    await choose("303");await at("10:00");
    await activate('[value="highlights"]');
    await activate("#sift");
    await until(()=>!!document.querySelector(".sift-count"));
    assert.match(await text("#overview"),/0 个重点.*0 条提示.*0 个候选片段/);
    assert.match(await text("#overview"),/没有触发重点/);
    assert(!await run(()=>!!document.querySelector(".clip")));
    await screenshot("quiet","#practice");
  }
  const logs=await run(()=>window.posted);
  for (const [path,payload] of logs) {
    const allowed=path.endsWith("/highlights")?["purpose","selection_id"]:["number","revision","selection_id","tab"];
    if (path.endsWith("/action") || path.endsWith("/outcome")) allowed.push("case_id","ticket");
    assert.deepEqual(Object.keys(payload).sort(),allowed.sort());
  }
  assert(!JSON.stringify(logs).includes("清不完就先回线"));
  assert(await run(()=>!localStorage.length && !sessionStorage.length && !document.cookie &&
    !decodeURIComponent(location.href).includes("清不完就先回线")));
  assert.deepEqual(failures,[]);
  console.log(width+"×"+height,"continuous practice",touch?"touch":"keyboard",logs.length,"isolated requests");
  console.log("CDP_VIEW",JSON.stringify(["continuous",...await run(()=>[innerWidth,innerHeight])]));
}

// A one-exercise test book exposes controlled failures without changing 301–303.
async function counterexample({send,run,until,failures},name) {
  for (const api of ["Page","Runtime","Network"]) await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await send("Page.navigate",{url:host+"/"});
  const text=s=>run(s=>document.querySelector(s).textContent,s);
  const choose=s=>run(s=>document.querySelector(s).click(),s);
  const step=n=>until(n=>document.querySelector("#progress [aria-current] b")?.textContent===String(n),n);
  const lane=name.startsWith("lane-"),joined=lane?name.startsWith("lane-500-"):["continuous","tie"].includes(name);
  await step(1);
  assert(!await run(()=>!!document.querySelector(".contest-proof,.windows,.insight")));
  await choose("#next");await step(2);
  await choose("#skip");await step(3);
  assert(!await run(()=>!!document.querySelector(".contest-proof,[data-kind=competing_damage],.windows")));
  await choose("#next");await step(4);
  if (lane) {
    assert.match(await text("#step-content"),/41 金/);
    await choose("[data-kind=camp_clear]");
    assert.match(await text(".witness"),/清营/);
    await choose("[data-kind=lane_gold]");
    assert.match(await text(".witness"),/12:15.*41 金/);
  } else {
    const proof=await text(".contest-proof");
    assert.match(proof,/412\/1.*他人伤害 12:19/);
    assert.match(proof,joined?/可核为同一次争夺/:/不能确认同一次争夺/);
    if (name==="tie") assert.match(proof,/同刻，先后未知/);
    await choose(".contest-proof [data-witness-kind=attack_neutral]");
    assert.match(await text(".witness"),/攻击野怪.*412\/1/);
    await choose(".contest-proof [data-witness-kind=competing_damage]");
    assert.match(await text(".witness"),/其他玩家伤害.*86 点.*412\/1/);
    if (!joined) {
      assert.match(proof,/位置中断 12:18/);
      await choose(".contest-proof [data-witness-kind=position_lost]");
      assert.match(await text(".witness"),/12:18.*位置未知/);
      assert(!await run(()=>!!document.querySelector(".hero-dot")));
      if (name==="missing_frame") {
        assert.match(await text(".clocks"),/缺时钟/);
        assert.match(await text(".witness"),/秒内时刻和先后未知/);
      }
    }
  }
  assert(await run(()=>!document.querySelector(".visit-link:disabled") &&
    document.documentElement.scrollWidth<=innerWidth+1));
  if (folder) {
    for (const target of lane?["#journey"]:["#journey",".contest-proof"]) {
      await run(s=>document.querySelector(s).scrollIntoView({block:"start",behavior:"instant"}),target);
      const {data}=await captureFrame(send);
      const prefix=target==="#journey"?"probe-":"probe-proof-";
      writeFileSync(folder+"/"+prefix+name+"-390.png",Buffer.from(data,"base64"));
    }
  }
  await choose("#next");await step(5);
  const lesson=lane?"清野后接上下一波":"野怪被争夺";
  assert.equal((await text("#step-content")).includes(lesson),joined);
  for (const purpose of ["highlights","summary"]) {
    await choose('[value="'+purpose+'"]');
    await choose("#sift");
    await until(()=>!!document.querySelector(".sift-count"));
    assert.equal(await run(()=>document.querySelectorAll(".clip").length),Number(joined));
    assert.equal((await text("#overview")).includes(lesson),joined && purpose==="summary");
  }
  assert.deepEqual(failures,[]);
  console.log("Isolated evidence and retrospective checks passed:",name);
}

(async()=>{
  if (process.argv[4]) {
    const name=process.argv[4];
    assert(/^(continuous|tie|visibility_unknown|missing_frame|lane-(500|575)-1[012])$/.test(name));
    await scenario(session=>counterexample(session,name),390,844,posts.map(p=>p.replace(root,"/")));
    return;
  }
  for (const [w,h] of [[1440,960],[1280,900],[768,1024],[390,844],[320,740]])
    await scenario(review,w,h,posts);
})().catch(e=>{console.error(e);process.exitCode=1;});
