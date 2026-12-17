"use strict";
// Drive the self-contained report without a network, then the two blind routes.
const assert=require("node:assert/strict");
const {readFileSync,writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const html=readFileSync(0,"utf8");
const posts=["match","transfer"].flatMap(r=>["observation","action","outcome"].map(k=>"/"+r+"/"+k));

async function walk({send,run,until,paths,failures},width,height) {
  const touch=width<=768;
  for (const domain of ["Page","Runtime","Network"]) await send(domain+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
  if (touch) await send("Emulation.setTouchEmulationEnabled",{enabled:true});
  async function activate(selector) {
    const point=await run(k=>{
      const node=document.querySelector(k);
      if (!node?.offsetWidth || node.disabled) return;
      node.scrollIntoView({block:"center",behavior:"instant"});
      const r=node.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
      if (!node.contains(document.elementFromPoint(x,y))) return;
      node.focus({preventScroll:true});
      return {x,y};
    },selector);
    assert(point,selector+" at "+width);
    if (touch) {
      await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for (const type of ["keyDown","keyUp"]) await send("Input.dispatchKeyEvent",
        {type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":""});
    }
  }
  async function shot(name,selector=".wv") {
    const overflow=await run(s=>{
      const errors=[];
      for (const e of document.querySelectorAll(".wv,.wv button,.wv-clocks,.wv-line,.wv-route,.wv-raw,.wv-body,.chooser,.prompt,.wv-stages,.wv-head")) {
        if (e.offsetWidth && (e.scrollWidth>e.clientWidth+2 || e.getBoundingClientRect().right>innerWidth+1))
          errors.push([e.className,e.scrollWidth,e.clientWidth]);
      }
      if (document.documentElement.scrollWidth>innerWidth) errors.push("document");
      if (/undefined|NaN|\[object Object\]/.test(document.querySelector(".wv").innerText)) errors.push("invalid text");
      document.querySelector(s).scrollIntoView({block:"start",behavior:"instant"});
      return errors;
    },selector);
    assert.deepEqual(overflow,[],name+" at "+width);
    if (folder) {
      const {data}=await captureFrame(send);
      writeFileSync(folder+"/wave-"+name+"-"+width+".png",Buffer.from(data,"base64"));
    }
  }
  const change=(id,value)=>run(([id,value])=>{
    const node=document.getElementById(id);
    node.value=value;
    if (node.value!==String(value)) throw Error("Invalid choice "+value);
    node.dispatchEvent(new Event("change"));
  },[id,value]);
  const check=async (reason,amount)=>assert.deepEqual(await run(()=>[
    document.querySelector(".wv")?.dataset.reason,document.querySelector(".wv-payout b")?.textContent]),
    [reason,amount],"Reason or amount at "+width);
  const ledger=async (...amounts)=>assert.deepEqual(await run(()=>
    Array.from(document.querySelectorAll(".wv-money dd"),e=>e.innerText)),amounts,"Payment totals at "+width);
  const tree=await send("Page.getFrameTree");
  await send("Page.setDocumentContent",{frameId:tree.frameTree.frame.id,html});
  await until(()=>!!document.querySelector('.wv[data-reason="linked"]'));
  await check("linked","38 金");
  await ledger("38 金","38 金","38 金");
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".wv-trail b")].map(e=>e.textContent)),["345/1","346/1","352/2"]);
  await shot("by-unit",".wv-by-unit");
  await shot("first","header");
  await activate('[data-phase="pull"]');
  assert.equal(await run(()=>document.querySelectorAll(".wv-route").length),2);
  assert(await run(()=>document.querySelector(".wv-reading").innerText.includes("00:49")));
  await shot("pull",".wv-body");
  await activate('[data-cut="20"]');
  await check("credit","未知");
  assert(!await run(()=>document.querySelector(".wv").textContent.includes("38 金")));
  await activate(".wv-ticks button:last-child");
  await check("linked","38 金");
  assert(await run(()=>document.querySelector(".wv").dataset.step==="630"));
  await activate(".wv-raw summary");
  await until(()=>document.querySelector('[data-record="401.0.2.1.0109"]')?.innerText.includes("01:07"));
  await shot("evidence",".wv-raw");
  await activate(".wv-micro button:first-child");
  await check("credit","未知");
  assert(!await run(()=>document.querySelector('[data-record="401.0.2.1.0109"]')));
  await activate('[data-cut="20"]');
  await activate("#neighbor");
  await check("linked","38 金");
  assert(!await run(()=>document.querySelector(".wv-raw").open));
  await change("filter","partial");
  assert.equal(await run(()=>document.querySelector("#case").options.length),3);
  await check("pull","38 金");
  await activate("#next");await activate("#prev");
  await activate("#examples");
  await check("linked","38 金");
  await change("case","example-one-step");
  await check("credit","未知");
  await activate(".wv-micro button:last-child");
  await check("linked","38 金");
  await activate("#compare");
  await check("credit","未知");
  assert(await run(()=>document.querySelector(".wv").dataset.step==="601"));
  await activate("#compare");
  await check("linked","38 金");
  await change("case","example-different-enemy");
  await check("other_enemy","38 金");
  await ledger("38 金","38 金","条件未满足");
  assert(await run(()=>[...document.querySelectorAll(".wv-trail")].some(e=>
    e.innerText.includes("352/2")&&e.innerText.includes("仅核回执")&&e.innerText.includes("520"))));
  assert.deepEqual(await run(()=>Array.from(document.querySelectorAll(".wv-unit text"),e=>e.textContent).sort()),["352/2","354/2"]);
  assert.equal(await run(()=>document.querySelector("g.wv-paid text")?.textContent),"352/2");
  await shot("targets",".wv-body");
  await change("case","example-two-payments");
  await ledger("79 金","79 金","79 金");
  await change("case","example-duplicate");
  await check("linked","38 金");
  await activate('[data-cut="30"]');
  await check("credit","未知");
  assert(await run(()=>document.querySelector(".wv-detail").innerText.includes("重复付款")));
  await ledger("76 金","未知","记录冲突");
  await shot("duplicate",".wv-body");
  await change("case","example-conflict");
  await check("crossing","未知");
  await ledger("38 金","未知","记录冲突");
  for (const cut of [20,30]) {
    await activate('[data-cut="'+cut+'"]');
    await activate('[data-phase="credit"]');
    assert(await run(()=>document.querySelector('[data-phase="credit"]').getAttribute("aria-label").includes("交汇代次冲突")
      && !document.querySelector(".wv").textContent.includes("重复付款")));
  }
  await shot("conflict",".wv-body");
  await change("case","example-other-lane");
  await ledger("38 金","0 金","条件未满足");
  await change("case","example-next-start");
  await check("credit","未知");
  await activate("#neighbor");
  await check("linked","38 金");
  await change("case","example-gap");
  await check("interrupted","38 金");
  await ledger("38 金","38 金","依据不足");
  await activate("#original");
  await change("filter","all");
  await change("case","524-46");
  await check("start","未知");
  assert(!await run(()=>document.querySelector(".wv svg")));
  await shot("missing");

  if (width===320 || width===1440) {
    for (const library of ["original","examples"]) {
      await activate("#"+library);
      const count=library==="original"?68:25;
      for (let offset=0;offset<count;offset+=5) {
        const seen=await run(offset=>{
          const $=id=>document.getElementById(id);
          const picker=$("case");
          let n=0;
          for (let i=offset;i<Math.min(picker.length,offset+5);i++) {
            picker.selectedIndex=i;picker.dispatchEvent(new Event("change"));
            const card=[...WaveReport.cards,...WaveReport.examples].find(c=>c.key===picker.value);
            for (const start of ["first","neighbor"]) {
              $(start).click();
              const wave=document.querySelector(".wv");
              const view=card.starts[start==="first"?0:1];
              const gold=n=>n===null?"未知":n+" 金";
              for (const w of view.windows) {
                wave.querySelector('[data-cut="'+w.step/30+'"]').click();
                wave.querySelector('[data-phase="credit"]').click();
                const missing={conflict:"记录冲突",unknown:"依据不足",no:"条件未满足"};
                const expected=w.chain.reason==="start"?[]:[gold(w.credit.raw),gold(w.credit.amount),
                  w.chain.status==="yes"?gold(w.chain.amount):missing[w.chain.status]];
                const actual=Array.from(wave.querySelectorAll(".wv-money dd"),n=>n.textContent);
                if (Number(wave.dataset.step)!==w.step || wave.dataset.reason!==w.chain.reason ||
                    JSON.stringify(expected)!==JSON.stringify(actual))
                  throw Error("Incorrect credit ledger "+[picker.value,start,w.step,expected,actual].join(" "));
              }
              if (wave.dataset.step!=="900" || wave.querySelector(".wv-raw").open) throw Error("Leaked stage");
              for (const b of wave.querySelectorAll("[data-phase]")) {
                b.click();
                if (b.getAttribute("aria-pressed")!=="true" || !wave.querySelector(".wv-reading").textContent)
                  throw Error("Missing stage "+picker.value);
                if (/undefined|NaN|\[object Object\]/.test(wave.textContent) ||
                    document.documentElement.scrollWidth>innerWidth) throw Error("Bad view "+picker.value);
                n++;
              }
            }
          }
          return n;
        },offset);
        assert.equal(seen,Math.min(5,count-offset)*12);
      }
    }
  }
  assert.deepEqual(paths,[]);
  assert.deepEqual(failures,[]);

  const step=n=>until(i=>document.querySelector("#steps [aria-current] b")?.textContent===String(i)
    && !document.getElementById("practice").hidden,n);
  for (const [mode,m] of [["match",401],["transfer",502]]) {
    const route="/"+mode+"/";
    await send("Page.navigate",{url:host+route});
    await until(r=>location.pathname===r && document.getElementById("game")?.options.length,route);
    await step(1);
    if (mode==="transfer") {
      await change("game",m);
      await until(()=>document.getElementById("heading").innerText.includes("502"));
    }
    await change("moment",2);
    await until(()=>document.getElementById("heading").innerText.includes("00:46"));
    await step(1);
    const clean=async()=>assert(await run(()=>!document.querySelector(".wv,[data-wave],.wv-raw") &&
      !document.getElementById("expanded").innerText && document.getElementById("fault").hidden));
    await clean();
    await activate("#next");await step(2);await clean();
    await activate("#skip");await step(3);await clean();
    assert(!paths.includes(route+"outcome"));
    await activate("#next");await step(4);
    await activate('[data-wave="open"]');
    assert(await run(()=>document.activeElement.classList.contains("wv")));
    const count=paths.length;
    if (mode==="match") {
      await check("linked","38 金");
      await activate('[data-span="20"]');
      await check("credit","未知");
      await activate(".wv-ticks button:last-child");
      await check("linked","38 金");
    } else {
      await check("position","0 金");
      assert(await run(()=>document.querySelector(".wv-reading").innerText.includes("610") &&
        document.querySelector(".wv-reading").innerText.includes("还差 110")));
      await activate('[data-phase="crossing"]');
      assert(await run(()=>document.querySelector(".wv-reading").innerText.includes("向己方偏 870")));
      await activate('[data-phase="position"]');
    }
    await shot(mode);
    await activate(".wv-raw summary");
    await until(()=>!!document.querySelector("[data-record]"));
    assert.equal(paths.length,count);
    await activate("#times button:last-child");
    await until(()=>document.getElementById("heading").innerText.includes("00:47"));
    await step(1);await clean();
    await activate("#reset");await step(1);await clean();
    assert(await run(()=>!localStorage.length && !sessionStorage.length));
  }
  assert(!paths.some(p=>/audit|report|WAVES|register|examples|\.zip/.test(p)));
  assert.deepEqual(failures,[]);
  console.log("CDP_VIEW",JSON.stringify(["wave",...await run(()=>[innerWidth,innerHeight])]));
}
(async()=>{
  for (const pair of [[1440,960],[320,740],[390,844],[768,1024],[1280,900]])
    await scenario(walk,...pair,posts);
})().catch(error=>{console.error(error);process.exitCode=1;});
