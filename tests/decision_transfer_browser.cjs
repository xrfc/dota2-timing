"use strict";

const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const posts=["/observation",...["observation","action","outcome","highlights"].map(k=>"/transfer/"+k)];

async function walk({send,run,until,paths,failures},width,height) {
  const touch=width<=768;
  for(const api of ["Page","Runtime","Network"]) await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
  if(touch)await send("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:1});
  async function click(selector) {
    const point=await run(key=>{
      const node=document.querySelector(key);
      if(!node||node.disabled||!node.offsetWidth)return;
      node.scrollIntoView({block:"center",behavior:"instant"});
      const rect=node.getBoundingClientRect();
      const x=rect.x+rect.width/2,y=rect.y+rect.height/2;
      if(!node.contains(document.elementFromPoint(x,y)))return;
      node.focus({preventScroll:true});
      return {x,y};
    },selector);
    assert(point,"Inaccessible "+selector+" at "+width);
    if(touch) {
      await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for(const type of ["keyDown","keyUp"])
        await send("Input.dispatchKeyEvent",{type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,
          nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":""});
    }
  }
  async function screen(key,selector) {
    const overflow=await run(sel=>{
      const bad=[];
      // The legacy center's horizontal time picker has a 6px focus gutter
      // beyond its main column. Check the new navigation and page bounds there.
      for(const node of document.querySelectorAll("main:not(#practice),.clip,.coach-orders,.coach-orders li,.risk-link,.other-risks,.guess-review,#panel,.practice-mode,.practice-mode a")) {
        if(node.offsetWidth&&node.scrollWidth-node.clientWidth>2)bad.push(node.className||node.id);
      }
      if(document.documentElement.scrollWidth>innerWidth)bad.push("document");
      document.querySelector(sel).scrollIntoView({block:"start",behavior:"instant"});
      return bad;
    },selector);
    assert.deepEqual(overflow,[],key+" at "+width);
    if(folder) {
      const {data}=await captureFrame(send);
      writeFileSync(folder+"/transfer-"+key+"-"+width+".png",Buffer.from(data,"base64"));
    }
  }
  const step=n=>until(i=>document.querySelector("#steps [aria-current] b")?.textContent===String(i)
    && !document.getElementById("practice").hidden,n);
  const first=async match=>{
    await step(1);
    await until(m=>document.getElementById("heading").textContent.includes(m),String(match));
    assert(await run(()=>!document.querySelector(".clip,.other-risks,.commands,.guess-review")
      &&document.getElementById("fault").hidden));
  };
  const choose=async match=>{
    await run(m=>{
      const sel=document.getElementById("game");
      sel.value=String(m);
      sel.dispatchEvent(new Event("change"));
    },match);
    await first(match);
  };
  const next=async n=>{await click("#next");await step(n);};
  await send("Page.navigate",{url:host+"/"});
  await until(()=>document.readyState==="complete" && !!document.querySelector(".transfer-link")
    && !document.getElementById("match").disabled);
  await screen("center",".practice-mode");
  await click(".transfer-link");
  await until(()=>location.pathname==="/transfer/"&&document.getElementById("game")?.options.length===24);
  await first(501);
  assert(!paths.includes("/transfer/highlights"));
  await screen("blind","#question");
  for(const match of [511,523]) {
    await choose(match);
    await click("#picks");
    await until(()=>document.querySelectorAll(".clip").length===5);
    assert(await run(()=>!document.querySelector(".coach-orders,.risk-link,.clip .fact")));
    await click("#summary");
    await until(()=>document.querySelector('[data-order="original"]')?.getAttribute("aria-pressed")==="true");
    assert(await run(()=>[...document.querySelectorAll(".clip .numeric")].some(n=>n.textContent.includes("19:00"))));
    const requests=paths.length;
    await click('[data-order="spread"]');
    await until(()=>[...document.querySelectorAll(".risk-link")].some(n=>n.innerText.includes("19:00")));
    const index=await run(match=>{
      const links=[...document.querySelectorAll(".risk-link")];
      const phrase=match===511?"窗口内参与 · 未达到":"传送取消";
      const target=links.find(e=>e.innerText.includes("19:00")&&e.innerText.includes(phrase));
      if(!target||!target.innerText.includes(match===511?"原第 5 条":"原第 2 条")||
          !target.innerText.includes("同题已选 03:08")||document.querySelectorAll(".clip").length!==5||
          [...document.querySelectorAll(".clip .numeric")].some(e=>e.innerText.includes("19:00")))return 0;
      return [...target.parentNode.children].indexOf(target)+1;
    },match);
    assert(index>0);
    await screen("other-"+match,".coach-orders");
    assert.equal(paths.length,requests);
    await click(".risk-link:nth-child("+index+")");
    await first(match);
    assert(await run(()=>document.getElementById("heading").textContent.includes("19:00")
      &&!document.getElementById("origin").hidden&&document.getElementById("blind").textContent==="自由复习"));
    await next(2);
    await click('[data-guess="yes"]');
    await next(3);
    await next(4);
    assert(await run(()=>!!document.querySelector(".guess-review .answer.no")));
    await screen("support-"+match,".guess-review");
    await next(5);
    await next(6);
    await click(".next-options button");
    await first(match+1);
    assert(await run(()=>document.getElementById("heading").textContent.includes("19:00")
      &&document.getElementById("origin").hidden));
  }
  await click("#summary");
  await until(()=>!document.getElementById("review").hidden);
  assert(await run(()=>!document.querySelector(".clip,.risk-link,.coach-orders")
    &&document.getElementById("review").innerText.includes("没有足够证据")));
  await screen("empty","#review");
  await choose(501);
  await click("#summary");
  await until(()=>!!document.querySelector(".coach-orders summary"));
  await click(".coach-orders summary");
  await click(".review-candidate");
  await first(501);
  assert(await run(()=>!document.getElementById("origin").hidden
    &&/^\?case=[0-9a-f]{64}$/.test(location.search)&&!localStorage.length&&!sessionStorage.length));
  assert(!paths.some(p=>/audit|reference|register|\.zip|\/match\//.test(p)));
  assert.deepEqual(failures,[]);
  console.log("CDP_VIEW",JSON.stringify(["transfer",...await run(()=>[innerWidth,innerHeight])]));
}
(async()=>{
  for(const [width,height] of [[1440,960],[390,844],[1280,900],[768,1024],[320,740]])
    await scenario(walk,width,height,posts);
})().catch(e=>{console.error(e);process.exitCode=1;});
