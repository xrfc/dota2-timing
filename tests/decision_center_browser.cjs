"use strict";

// Only the synthetic loopback service and a dedicated, temporary Chrome profile.
const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const posts=["/observation","/action","/outcome","/highlights"];
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const privateText="仅本页的理由 <b>永不上传</b>";

// Intercept one reply in the test tab. No production test hooks or external network.
// "hold" models a delayed response that arrives even after AbortController fired.
function inject() {
  const original=window.fetch.bind(window);
  window.sent=[];
  window.fetch=async (path,options)=>{
    if (options.body) window.sent.push([path,JSON.parse(options.body)]);
    const mode=window.faultMode?.path===path ? window.faultMode.mode : "";
    if(!mode) return original(path,options);
    window.faultMode=null;
    if(mode==="offline") throw new TypeError("synthetic disconnect");
    if(mode==="expired") return new Response(null,{status:409});
    const response=await original(path,{...options,signal:undefined});
    const headers=new Headers(response.headers);
    const data=await response.json();
    if(mode==="hold") await new Promise(done=>{window.release=()=>{window.release=null;done();};});
    if(mode==="ticket") headers.delete("X-Review-Ticket");
    if(mode==="other") data.selection_id="e".repeat(64);
    if(mode==="future") data.practice.cues=["contest"];
    if(mode==="money") data.windows[0].amounts.lane_gold.value=789;
    const body=JSON.stringify(data);
    const checksum=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(body));
    const hex=Array.from(new Uint8Array(checksum),n=>n.toString(16).padStart(2,"0")).join("");
    headers.set("X-Review-SHA256",mode==="checksum" ? "0".repeat(64) : hex);
    return new Response(body,{headers});
  };
}

async function journey({send,run,until,paths,failures},width,height) {
  const mobile=width<=768;
  for(const d of ["Page","Network","Runtime"]) await send(d+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  if(mobile) await send("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:1});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+inject+")()"});
  const click=selector=>run(s=>document.querySelector(s).click(),selector);
  const body=selector=>run(s=>document.querySelector(s).textContent,selector);
  const active=()=>run(()=>document.querySelector("#time").textContent);
  const waitTime=t=>until(time=>!document.querySelector("#scene")?.hidden &&
    document.querySelector("#time")?.textContent===time && document.querySelector("#progress [aria-current] b")?.textContent==="1",t);
  const chooseMatch=id=>run(id=>{
    const node=document.querySelector("#match");
    node.value=id;
    node.dispatchEvent(new Event("change"));
  },id);
  async function key(name,code) {
    for(const type of ["keyDown","keyUp"]) await send("Input.dispatchKeyEvent",{
      type,key:name,code:name,windowsVirtualKeyCode:code,nativeVirtualKeyCode:code,
      text:type==="keyDown" && name==="Enter" ? "\r" : ""});
  }
  async function activate(selector) {
    if(!mobile) {
      await run(s=>document.querySelector(s).focus(),selector);
      await key("Enter",13);
      return;
    }
    const pt=await run(s=>{
      const b=document.querySelector(s);
      b.scrollIntoView({behavior:"instant",block:"center",inline:"center"});
      const r=b.getBoundingClientRect();
      const x=r.left+r.width/2,y=r.top+r.height/2;
      return b.contains(document.elementFromPoint(x,y)) ? {x,y} : null;
    },selector);
    assert(pt,"obstructed touch target "+selector);
    await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});
    await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  }
  async function snap(name) {
    if (!folder) return;
    await run(()=>document.body.offsetHeight);
    const {data}=await captureFrame(send);
    writeFileSync(folder+"/"+name+"-"+width+".png",Buffer.from(data,"base64"));
  }
  async function step(number) {
    await until(n=>document.querySelector("#scene")?.hidden===false &&
        document.querySelector("#progress [aria-current] b")?.textContent === String(n),number);
    assert(await run(()=>document.documentElement.scrollWidth<=innerWidth+1),"page horizontal overflow");
    assert(await run(()=>["sections","progress"].every(key=>{
      const node=document.getElementById(key);
      return node.scrollWidth<=node.clientWidth+1;
    })),"navigation clipped at "+width);
    if (number===1) assert(await run(()=>!document.querySelector(
      ".phases,.windows,.answer,.insight,.motion,textarea,.action-option,.clip,.joined-sequence")));
  }
  const postLog=()=>paths.filter(p=>posts.includes(p));
  const privacy=async()=>{
    const requests=await run(()=>window.sent);
    assert(!JSON.stringify(requests).includes("永不上传"));
    for(const [path,data] of requests) {
      const base=["number","revision","selection_id","tab"];
      const keys=path==="/highlights" ? ["purpose","selection_id"] :
        path==="/observation" ? base : [...base,"case_id","ticket"];
      assert.deepEqual(Object.keys(data).sort(),keys.sort());
    }
    assert(await run(()=>!localStorage.length && !sessionStorage.length && !document.cookie &&
      history.state===null && !decodeURIComponent(location.href).includes("永不上传")));
  };
  await send("Page.navigate",{url:host+"/"});
  await step(1);
  assert.equal(await active(),"10:10");
  assert.deepEqual(postLog(),["/observation"]);
  await snap("observation");
  await activate("#show-history");
  await until(()=>document.querySelector("#history").getAttribute("visibility")==="visible");
  assert.equal(await run(()=>document.querySelectorAll("#history circle").length),2);
  assert.match(await body("#sighting"),/当前位置未知/);
  if(mobile) await run(()=>document.querySelector("#map-card").scrollIntoView());
  await snap("sightings");
  await click("#show-history");
  if(mobile) {
    await activate("#go-step");
    await until(()=>document.activeElement.id==="guide");
  }
  await activate("#next");
  await step(2);
  assert.deepEqual(postLog(),["/observation"]);
  assert.equal(await run(()=>document.querySelectorAll(".action-option").length),13);
  assert(await run(()=>document.querySelector("#next").disabled));
  await activate('[value="enter"]');
  await until(()=>document.querySelector(".tradeoffs"));
  await snap("options");
  const budget=async (clear,back)=>{
    await run(values=>["clearing","returning"].forEach((name,i)=>{
      const input=document.getElementById(name);
      input.value=values[i];
      input.dispatchEvent(new Event("input"));
    }),[clear,back]);
    return body("#budget-result");
  };
  assert.match(await budget(-2,4),/填完两项/);
  assert.match(await budget(0,0),/还剩约/);
  assert.match(await budget(4,3),/还剩约/);
  await run(()=>document.querySelector("#reason").focus());
  await send("Input.insertText",{text:privateText});
  await activate("#next");
  await step(3);
  assert.deepEqual(postLog(),["/observation","/action"]);
  assert((await body(".answer")).includes(privateText));
  assert(await run(()=>!document.querySelector(".answer b,.windows,.joined-sequence")));
  await snap("action");
  await click(".motion-nav button:last-child");
  assert.match(await body(".motion-stamp"),/10:11/);
  await activate("#next");
  await step(4);
  assert.deepEqual(postLog(),["/observation","/action","/outcome"]);
  assert.match(await body("#step-content"),/42 金[\s\S]*338 点/);
  assert.equal(await run(()=>document.querySelectorAll(".window").length),4);
  await snap("outcome");
  await click("#progress button");
  await step(1);
  assert.match(await body("#hint"),/已揭晓/);
  await click("#progress button:nth-child(2)");
  assert(await run(()=>document.querySelector("#reason").disabled));
  await click("#progress button:nth-child(4)");
  await step(4);
  await click("#next");
  await step(5);
  assert.match(await body("#step-content"),/补刀与承伤/);
  assert.match(await body("#step-content"),/清野 4 秒，回程 3 秒/);
  assert.match(await body("#step-content"),/没有相应的时刻/);
  await click(".choice-review summary");
  await run(()=>{
    const input=document.querySelector(".choice-review select");
    input.value="clear";
    input.dispatchEvent(new Event("change"));
  });
  assert.match(await body(".choice-review"),/清理营地需要什么/);
  await click("#next");
  await step(6);
  await snap("next");
  await privacy();
  await activate('[value="highlights"]');
  await until(()=>document.querySelector("#sift"));
  assert.deepEqual(postLog(),["/observation","/action","/outcome"]);
  assert(!(await body("body")).includes(privateText));
  await activate("#sift");
  await until(()=>document.querySelectorAll(".clip").length===5);
  assert.deepEqual(postLog(),["/observation","/action","/outcome","/highlights"]);
  assert(!await run(()=>!!document.querySelector(".clip .insight,.clip-results")));
  await snap("highlights");
  await click(".clip:nth-child(3) button");
  await waitTime("11:55");
  await step(1);
  await click('[value="summary"]');
  assert.equal(postLog().at(-1),"/observation");
  await click("#sift");
  await until(()=>document.querySelectorAll(".clip .insight").length===5);
  assert.match(await body("#overview"),/对照 11:55 和 13:05/);
  assert.match(await body(".clip:nth-child(1) .clip-results"),/6 秒承伤 338 点[\s\S]*线兵 42 金/);
  assert.match(await body(".clip:nth-child(2) .clip-results"),/14:20 死亡/);
  assert.match(await body(".clip:nth-child(3) .clip-results"),/12:02 确认清营 · 12:07 看到后续兵群/);
  assert.match(await body(".clip:nth-child(4) .clip-results"),/野怪 未知[\s\S]*逐只已核 18 金/);
  assert.match(await body(".clip:nth-child(5) .clip-results"),/13:14 确认清营 · 13:11 看到后续兵群/);
  await snap("summary");
  await chooseMatch("202");
  assert(!await run(()=>!!document.querySelector(".clip")));
  const count=postLog().length;
  assert.equal(await body("#sift"),"展开赛后总结");
  await click("#sift");
  await until(()=>document.querySelectorAll(".clip").length===2);
  assert.equal(postLog().length,count+1);
  assert.match(await body("#overview"),/不足 3 个/);
  assert(!(await body("#overview")).includes("11:55"));
  await click(".clip button");
  await waitTime("10:15");
  assert.match(await body("#view"),/夜魇.*经济角色未知/);
  await snap("dire");
  await topics();
  await allCases();
  await historyAndRecovery();
  await privacy();
  assert.deepEqual(failures,[]);
  console.log(width+"×"+height+" center walkthrough and "+postLog().length+" isolated POSTs passed");

  async function topics() {
    for(const [section,stamp] of Object.entries({opening:"10:15",wave:"10:15",support:"11:27",objective:"13:51"})) {
      const count=postLog().length;
      await click('#sections [value="'+section+'"]');
      assert.match(await body(".archives"),/未读取本机档案/);
      assert.equal(postLog().length,count);
      await click("#overview>.primary");
      await waitTime(stamp);
      assert.equal(postLog().length,count+1);
    }
  }

  async function allCases() {
    const matchA=[
      ["10:10",/攻击线兵/,/338 点/,/补刀与承伤/],
      ["10:45",/兵群主动远离/,/正补变化\+0/,/残血兵与正补/],
      ["11:20",/未确认对野怪出手/,/野怪 0 金/,/没有确认攻击/],
      ["11:55",/回到兵群/,/清野后回线[\s\S]*线兵 41 金 · 野怪 32 金[\s\S]*有这批兵的实收/,/清野后接上/],
      ["12:30",/攻击野怪/,/已核 18 金，发次待核[\s\S]*89 点野怪伤害/,/野怪被争夺/],
      ["13:05",/攻击野怪/,/观察期间本人未靠近/,/清野和接线/],
      ["13:40",/操作观察仅延伸/,/操作采样至 13:46 · 结果采样至 14:10[\s\S]*完整野怪收入记录为 0 金/,/条件发生变化/],
      ["14:15",/观察中断/,/14:41 在本方泉水区域[\s\S]*14:20 状态与日志相互印证/,/生存压力/],
      ["14:50",/重新定位到本人/,/不能判定为传送/,/英雄实体换代/]
    ];
    const matchB=[
      ["10:15",/离开兵群/,/承受伤害0 点/,/拉开距离/],
      ["11:27",/队友与本人距离缩短/,/操作采样至 11:39 · 结果采样至 11:35/,/结果提前结束/],
      ["12:39",/操作来源缺失/,/结果记录缺失/,/缺操作记录、缺结果记录/],
      ["13:51",/离开兵群/,/连续移动至另一处可见兵群/,/位置与操作/]
    ];
    for(const [match,points] of [["201",matchA],["202",matchB]]) {
      await chooseMatch(match);
      await waitTime(points[0][0]);
      for (const [i,[id,motion,result,rule]] of points.entries()) {
        const offset=postLog().length;
        await click("#moments button:nth-child("+(i+1)+")");
        await waitTime(id);
        await step(1);
        const overlaps=await run(()=>{
          const labels=[...document.querySelectorAll("#markers text")];
          const conflicts=[];
          labels.forEach((label,j)=>{
            const a=label.getBoundingClientRect();
            for(const peer of labels.slice(j+1)) {
              const b=peer.getBoundingClientRect();
              if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 &&
                 Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)
                conflicts.push([label.textContent,peer.textContent]);
            }
          });
          return conflicts;
        });
        assert.deepEqual(overlaps,[],"overlapping "+id+" "+JSON.stringify(overlaps));
        assert(await run(()=>{
          const m=document.querySelector("#moments [aria-current]").getBoundingClientRect();
          const list=document.querySelector("#moments").getBoundingClientRect();
          return m.left>=list.left-1 && m.right<=list.right+1;
        }),"time button clipped "+id);
        assert(!await run(()=>document.querySelector("#evidence").open || document.querySelector("#conditions").open));
        assert(!(await body("body")).includes(privateText));
        if(id==="11:55" || id==="12:30" ||id==="14:15") {
          if (mobile) await run(()=>document.querySelector("#map-card").scrollIntoView());
          await snap("map-"+id.replace(":",""));
        }
        await click("#next");
        await step(2);
        if (id==="11:55" || id==="13:05") {
          await click('[value="clear"]');
          assert.equal(await run(()=>document.getElementById("clearing").value),"");
          assert.match(await budget(4,3),id==="11:55" ? /还剩约 2.7 秒/ : /超出约 3.3 秒/);
          await run(()=>document.querySelector(".budget").scrollIntoView({block:"center"}));
          await snap("budget-"+id.replace(":",""));
          assert.deepEqual(postLog().slice(offset),["/observation"]);
          await click("#next");
        } else {
          if (id==="14:50") {
            await click('[value="clear"]');
            assert.match(await body("#step-content"),/暂时算不出回线余量/);
          }
          await click("#skip");
        }
        await step(3);
        assert.match(await body("#step-content"),motion,id);
        assert.match(await body(".answer"),["11:55","13:05"].includes(id) ? /清理营地/ : /已跳过判断/);
        await click("#next");
        await step(4);
        assert.match(await body("#step-content"),result,id);
        if (id==="11:55") assert.match(await body("#step-content"),/首次可见早 5 秒/);
        if (id==="13:05") assert.match(await body("#step-content"),/首次可见晚 3 秒/);
        if (id==="12:30") {
          const target=await body(".victims");
          assert.match(target,/野怪 A[\s\S]*击杀归属敌方 · 敌方技能致死[\s\S]*第 1 发造成 48 点伤害[\s\S]*来自技能/);
          assert.match(target,/野怪 B[\s\S]*实收 18 金 · 具体出手待核[\s\S]*认不出是哪一发/);
          assert.match(await body("#step-content"),/能否安全撤出未知/);
          await run(()=>document.querySelector(".attribution").scrollIntoView({block:"center"}));
          await snap("contest");
        }
        if (id==="11:55" || id==="13:05" || id==="14:50") await snap("result-"+id.replace(":",""));
        await click("#next");
        await step(5);
        assert.match(await body("#step-content"),rule,id);
        if (id==="11:55" || id==="13:05") {
          const onTime=id==="11:55";
          const rows=await run(()=>[...document.querySelectorAll(".timing-check tbody tr")]
            .map(r=>[...r.cells].map(c=>c.textContent)));
          assert.deepEqual(rows,[
            ["进入营地","2.3","3"],["确认清营","6.3",onTime ? "7" : "9"],
            ["清后回线","9.3",onTime ? "10" : "未确认"],["后续兵群",onTime ? "12.0" : "6.0",onTime ? "12" : "6"]
          ]);
          await run(()=>document.querySelector(".timing-check").scrollIntoView({block:"center"}));
          assert(!await run(()=>!!document.querySelector(".timing-links :disabled")));
          await snap("timing-"+id.replace(":",""));
          const link=".timing-links [data-witness-kind=camp_clear]";
          const claimed=await run(s=>document.querySelector(s).dataset.witness,link);
          await activate(link);
          assert.equal(await body(".witness code"),claimed);
          assert.match(await body(".witness"),onTime?/12:02/:/13:14/);
        } else assert.equal(await run(()=>document.querySelectorAll(".timing-check").length),0);
        await click("#next");
        await step(6);
        assert((await body(".practice-question")).endsWith("？"));
        assert.deepEqual(postLog().slice(offset),["/observation","/action","/outcome"]);
      }
    }
  }

  async function historyAndRecovery() {
    await chooseMatch("201");
    await waitTime("10:10");
    await run(()=>document.querySelector("#moments button").focus());
    await key("ArrowRight",39);
    assert.equal(await run(()=>document.activeElement.textContent),"10:45");
    await key("Enter",13);
    await waitTime("10:45");
    const saved=await run(()=>location.href);
    await click("#next");
    await click("#skip");
    await step(3);
    await click("#next");
    await step(4);
    assert.equal(await run(()=>location.href),saved);
    await run(()=>history.back());
    await waitTime("10:10");
    await step(1);
    await run(()=>history.forward());
    await waitTime("10:45");
    await step(1);
    await click("#next");
    await click("#skip");
    await step(3);
    await run(()=>{window.oldPage=true;});
    await send("Page.reload");
    await until(()=>!window.oldPage && document.querySelector("#scene")?.hidden===false);
    await waitTime("10:45");
    await step(1);
    assert.deepEqual(await run(()=>window.sent.map(r=>r[0])),["/observation"]);
    await send("Page.navigate",{url:host+"/?case="+"0".repeat(64)});
    const failed=async()=>until(()=>document.querySelector("#fault")?.hidden===false);
    const injectOnce=(path,mode)=>run(spec=>{window.faultMode=spec;},{path,mode});
    await failed();
    assert.match(await body("#fault"),/书签/);
    assert.deepEqual(await run(()=>window.sent),[]);
    await click("#retry");
    await waitTime("10:10");
    await injectOnce("/observation","hold");
    await click("#moments button:nth-child(2)");
    await until(()=>!!window.release);
    await click("#moments button:first-child");
    await waitTime("10:10");
    await run(()=>window.release());
    await step(1);
    for(const mode of ["offline","future","other","checksum","ticket"]) {
      await injectOnce("/observation",mode);
      await click("#reset");
      await failed();
      assert(await run(()=>document.querySelector("#scene").hidden));
      await click("#retry");
      await waitTime("10:10");
    }
    await click("#next");
    await click('[value="hold"]');
    await run(()=>document.querySelector("#reason").focus());
    await send("Input.insertText",{text:privateText});
    await injectOnce("/action","offline");
    await click("#next");
    await failed();
    assert.equal(await run(()=>document.querySelector("#reason").value),privateText);
    await click("#retry");
    await step(3);
    await injectOnce("/outcome","money");
    await click("#next");
    await failed();
    assert(await run(()=>!document.querySelector(".answer,.windows,textarea,.motion")));
    await click("#retry");
    await step(1);
    await click("#next");
    await injectOnce("/action","expired");
    await click("#skip");
    await failed();
    await click("#retry");
    await waitTime("10:10");
    // A returned outcome must not win over a new selection even if aborted late.
    await click("#next");
    await click("#skip");
    await step(3);
    await injectOnce("/outcome","hold");
    await click("#next");
    await until(()=>!!window.release);
    await click("#moments button:nth-child(3)");
    await waitTime("11:20");
    await run(()=>window.release());
    await step(1);
    await click('[value="summary"]');
    await injectOnce("/highlights","other");
    await click("#sift");
    await failed();
    assert(!await run(()=>!!document.querySelector(".clip")));
    await injectOnce("/highlights","hold");
    await click("#retry");
    await until(()=>!!window.release);
    await chooseMatch("202");
    await run(()=>window.release());
    await click("#sift");
    await until(()=>document.querySelectorAll(".clip").length===2);
    assert(!(await body("body")).includes("11:55"));
    await click('[value="transition"]');
    await waitTime("10:15");
    await step(1);
  }
}

(async()=>{
  for(const [w,h] of [[1440,960],[1280,900],[768,1024],[390,844],[320,740],[816,920]]) await scenario(journey,w,h,posts);
})().catch(e=>{console.error(e);process.exitCode=1;});
