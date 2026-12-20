"use strict";
// One self-contained post-game book, then two authenticated, single-start supplements.
const assert=require("node:assert/strict");
const {readFileSync,writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const html=readFileSync(0,"utf8");
const posts=["match","transfer"].flatMap(r=>["observation","action","outcome","attacks"].map(k=>"/"+r+"/"+k));

async function walk({send,run,until,paths,failures},width,height) {
  const touch=width<=768;
  for (const domain of ["Page","Runtime","Network"]) await send(domain+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
  if(touch)await send("Emulation.setTouchEmulationEnabled",{enabled:true});
  async function activate(selector) {
    const point=await run(k=>{
      const node=document.querySelector(k);
      if(!node?.offsetWidth||node.disabled)return;
      node.scrollIntoView({block:"center",behavior:"instant"});
      const r=node.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
      if(!node.contains(document.elementFromPoint(x,y)))return;
      node.focus({preventScroll:true});
      return {x,y};
    },selector);
    assert(point,selector+" at "+width);
    if(touch) {
      await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for(const type of ["keyDown","keyUp"])await send("Input.dispatchKeyEvent",{
        type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":""
      });
    }
  }
  const click=cmd=>activate('[data-cmd="'+cmd+'"]');
  async function shot(name,selector=".ak-desk") {
    const failures=await run(s=>{
      const errors=[];
      const current=document.querySelector(".ak-desk");
      if(!current||/undefined|NaN|null|\[object Object\]/.test(current.innerText))errors.push("invalid view");
      if(document.documentElement.scrollWidth>innerWidth)errors.push("document");
      const pick=current.querySelector("[data-cmd=case]");
      if(pick&&(!pick.offsetWidth||pick.offsetWidth<145||
        pick.offsetTop!==current.querySelector(".ak-prev").offsetTop))errors.push("unreadable picker");
      for(const n of current.querySelectorAll("button,.ak-tr,.ak-line,.ak-source,.ak-steps,.ak-grid,.ak-record")) {
        if(n.offsetWidth&&(n.scrollWidth>n.clientWidth+2||n.getBoundingClientRect().right>innerWidth+1))
          errors.push([n.className,n.scrollWidth,n.clientWidth]);
      }
      document.querySelector(s).scrollIntoView({block:"start",behavior:"instant"});
      return errors;
    },selector);
    assert.deepEqual(failures,[],name+" at "+width+" "+JSON.stringify(failures));
    if(folder) {
      const frame=await captureFrame(send);
      writeFileSync(folder+"/attack-"+name+"-"+width+".png",Buffer.from(frame.data,"base64"));
    }
  }
  const change=(selector,value)=>run(([key,v])=>{
    const picker=document.querySelector(key);
    picker.value=String(v);
    if(picker.value!==String(v))throw Error("Bad navigation "+[key,v]);
    picker.dispatchEvent(new Event("change"));
  },[selector,value]);
  const choose=title=>run(t=>{
    const n=document.querySelector('[data-cmd="case"]');
    n.selectedIndex=[...n.options].findIndex(o=>o.textContent.endsWith("　"+t));
    if(n.selectedIndex<0)throw Error("Missing exercise "+t);
    n.dispatchEvent(new Event("change"));
  },title);
  const money=async(...amounts)=>assert.deepEqual(await run(()=>
    Array.from(document.querySelectorAll(".ak-money .ak-line strong"),e=>e.textContent)),amounts);
  const key=async k=>assert.equal(await run(()=>document.querySelector(".ak-desk").dataset.key),k);
  const cut=async k=>assert.equal(await run(()=>+document.querySelector(".ak-slider").value),k);
  const tree=await send("Page.getFrameTree");
  await send("Page.setDocumentContent",{frameId:tree.frameTree.frame.id,html});
  await until(()=>!!document.querySelector(".ak-desk"));
  await key("finish");await cut(90);
  await money("38 金","38 金","38 金");
  await shot("first","header");
  await activate('[data-phase="release"]');
  assert(await run(()=>document.querySelector(".ak-spotlight").innerText.includes("弹道 81")));
  await click("hide");
  await click("clocks");
  assert(await run(()=>document.querySelector(".ak-spotlight").innerText.includes("+60")));
  await shot("clocks",".ak-spotlight");
  await click("hide");
  if(!touch)assert(await run(()=>document.activeElement.classList.contains("ak-clocks")));
  await click("back");await cut(89);
  assert(!await run(()=>document.querySelector(".ak-clocks,.ak-spotlight .ak-tr")));
  await money("未知","未知","未知");
  await click("test");
  assert(!await run(()=>document.querySelector(".ak-money,.ak-verdict")));
  await activate('.ak-answer[data-value="unknown"]');
  assert(await run(()=>!!document.querySelector('.ak-feedback[data-ok="true"]')));
  await click("ahead");await cut(90);
  assert(!await run(()=>document.querySelector(".ak-feedback,.ak-money")));
  await activate('.ak-answer[data-value="no"]');
  assert(await run(()=>!!document.querySelector('.ak-feedback[data-ok="false"]')));
  await activate('.ak-answer[data-value="yes"]');
  await money("38 金","38 金","38 金");
  await click("begin");await cut(0);
  assert(!await run(()=>document.querySelector(".ak-shot,.ak-health,.ak-reference,.ak-clocks,.ak-tr")));
  await click("later");await cut(2);
  assert.equal(await run(()=>document.querySelectorAll(".ak-stage").length),1);
  await click("end");await click("test");
  await click("compare");await key("401-46");
  await money("38 金","38 金","38 金","未知");
  await shot("original",".ak-original");
  await click("compare");await key("finish");
  await click("next");await key("command");
  await click("prev");await key("finish");
  await change('[data-cmd="filter"]',"归属");
  await choose("同刻两只兵");
  await money("79 金","79 金","79 金");
  await choose("三张回执");
  await money("117 金","41 金","41 金");
  assert(await run(()=>document.querySelector(".ak-verdict").textContent.includes("冲突")));
  await activate('[data-target="354/2"]');
  assert(await run(()=>document.querySelector(".ak-verdict").textContent.includes("可以归到")));
  await activate(".ak-records summary");
  assert(await run(()=>{
    const track=document.querySelector(".ak-records .ak-trail .ak-pre-events").innerText;
    return track.includes("354/2")&&!track.includes("352/2")&&track.includes("交战");
  }));
  assert.equal(await run(()=>document.querySelectorAll(".ak-records details[open] .ak-tr").length),11);
  await shot("two",".ak-grid");
  await click("compare");await key("401-46");
  await click("compare");await key("one-disputed");
  await change('[data-cmd="filter"]',"时限");
  await choose("差一个模拟步");await cut(30);
  await money("未知","未知","未知");
  await click("neighbor");await cut(30);
  await click("ahead");await cut(31);await money("38 金","38 金","38 金");
  await click("first");await cut(30);await money("未知","未知","未知");
  await click("originals");
  await change('[data-cmd="filter"]',"有回执");
  assert.equal(await run(()=>document.querySelector('[data-cmd="case"]').options.length),12);

  if(width===320||width===1440) {
    for(const mode of ["examples","originals"]) {
      await click(mode);
      const count=mode==="examples"?42:68;
      for(let n=0;n<count;n+=6) {
        const done=await run(([mode,n])=>{
          let total=0;
          for(const [j,c] of AttackReport[mode].slice(n,n+6).entries()) {
            const picker=document.querySelector('[data-cmd="case"]');
            picker.value=String(j+n);picker.onchange();
            for(const [i,v] of c.starts.entries()) {
              document.querySelector(i?".ak-neighbor":".ak-first").click();
              const root=document.querySelector(".ak-desk");
              if(c.key!==root.dataset.key)throw Error("Wrong example");
              if(mode==="examples") {
                const input=root.querySelector(".ak-slider");
                input.value=input.max;input.oninput();
                const final=v.frames.at(-1);
                for(const t of final.targets) {
                  if(final.targets.length>1)root.querySelector('[data-target="'+t.target.join("/")+'"]').click();
                  const actual=Array.from(root.querySelectorAll(".ak-money strong"),a=>a.innerText);
                  const expected=[final.raw,final.linked,final.whole].map(x=>x===null?"未知":x+" 金");
                  if(actual.join("/")!==expected.join("/")||root.querySelector(".ak-result").dataset.tone!==t.payment.status)
                    throw Error("Wrong target or total "+c.key);
                }
              }
              for(const d of root.querySelectorAll("details"))d.open=true;
              if(/undefined|NaN|null|\[object Object\]/.test(root.innerText)||document.documentElement.scrollWidth>innerWidth)
                throw Error("Broken layout "+c.key);
              total++;
            }
          }
          return total;
        },[mode,n]);
        assert.equal(done,Math.min(6,count-n)*2);
      }
    }
  }
  assert.deepEqual(paths,[]);
  assert.deepEqual(failures,[]);

  const step=n=>until(i=>document.querySelector("#steps [aria-current] b")?.textContent===String(i)
    && !document.getElementById("practice").hidden,n);
  for(const [mode,m] of [["match",401],["transfer",510]]) {
    const route="/"+mode+"/";
    await send("Page.navigate",{url:host+route});
    await until(r=>location.pathname===r && document.getElementById("game")?.options.length,route);
    await step(1);
    if(mode==="transfer") {
      await change("#game",m);
      await until(()=>document.getElementById("heading").innerText.includes("510"));
    }
    await change("#moment",m===401?2:6);
    await until(at=>document.getElementById("heading").innerText.includes(at),m===401?"00:46":"35:40");
    await step(1);
    const clean=async()=>assert(await run(()=>!document.querySelector(".ak-desk,[data-attack]")&&
      !document.getElementById("expanded").innerText&&document.getElementById("fault").hidden));
    await clean();await activate("#next");await step(2);await clean();
    await activate("#skip");await step(3);await clean();
    await activate("#next");await step(4);
    assert(!paths.includes(route+"attacks"));
    const recovery=m===401&&width===1280;
    if(recovery) {
      // The response length and transport hash can both be consistent with
      // a wrong total. Only a fresh client calculation can catch that error.
      await run(()=>{
        const original=window.fetch;
        window.fetch=async(...args)=>{
          window.fetch=original;
          const response=await original(...args);
          const data=await response.json();
          data.examples[0].starts[0].frames.at(-1).linked+=1;
          const raw=new TextEncoder().encode(JSON.stringify(data));
          const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",raw));
          const headers=new Headers(response.headers);
          headers.set("Content-Length",raw.length);
          headers.set("X-Review-SHA256",Array.from(hash,n=>n.toString(16).padStart(2,"0")).join(""));
          return new Response(raw,{headers});
        };
      });
      await activate('[data-attack="open"]');
      await until(()=>document.querySelector('[data-attack="status"]')?.innerText.includes("未能核实"));
      assert(await run(()=>!document.querySelector(".ak-desk")&&!!document.querySelector(".wv")));
      await step(4);
    }
    await activate('[data-attack="open"]');
    await until(()=>!!document.querySelector(".ak-desk"));
    assert(await run(()=>document.activeElement.classList.contains("ak-desk")&&!document.querySelector(".ak-neighbor")));
    await key(m===401?"401-46":"510-2140");
    await click("compare");
    const count=paths.length;
    if(m===401) {
      await key("finish");
      await money("38 金","38 金","38 金");
      await click("test");
      await activate('.ak-answer[data-value="yes"]');
    } else {
      await choose("差一个模拟步");
      await cut(30);await money("未知","未知","未知");
      assert(await run(()=>!document.querySelector(".ak-note").textContent.includes("31 步")));
    }
    await shot(mode);
    assert.equal(count,paths.length);
    await activate("#times button:last-child");
    await step(1);await clean();
    assert(await run(()=>!localStorage.length&&!sessionStorage.length));
    assert.equal(paths.filter(p=>p===route+"attacks").length,recovery?2:1);
  }
  assert(!paths.some(p=>/audit|report|ATTACKS|\.zip/.test(p)));
  assert.deepEqual(failures,[]);
  console.log("CDP_VIEW",JSON.stringify(["attack",...await run(()=>[innerWidth,innerHeight])]));
}
(async()=>{
  for(const pair of [[1440,960],[320,740],[390,844],[768,1024],[1280,900]])
    await scenario(walk,...pair,posts);
})().catch(error=>{console.error(error);process.exitCode=1;});
