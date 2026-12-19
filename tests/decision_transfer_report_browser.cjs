"use strict";
const assert=require("node:assert/strict");
const {readFileSync,writeFileSync}=require("node:fs");
const {scenario,captureFrame}=require("./loopback_browser.cjs");
const folder=process.env.DECISION_TEST_SCREENSHOTS;
const html=readFileSync(0,"utf8");

async function walk({send,run,until,paths,failures},width,height) {
  for(const domain of ["Page","Runtime","Network"])await send(domain+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:width<=768});
  const tree=await send("Page.getFrameTree");
  await send("Page.setDocumentContent",{frameId:tree.frameTree.frame.id,html});
  await until(()=>document.querySelector("#summary strong")?.textContent==="+6.90");
  async function click(key) {
    const point=await run(k=>{
      const n=document.querySelector(k);
      if(!n||!n.offsetWidth||n.disabled)return;
      n.scrollIntoView({block:"center",behavior:"instant"});
      const r=n.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
      if(!n.contains(document.elementFromPoint(x,y)))return;
      return {x,y};
    },key);
    assert(point,key+" at "+width);
    for(const type of ["mousePressed","mouseReleased"])await send("Input.dispatchMouseEvent",
      {type,...point,button:"left",clickCount:1});
  }
  async function shot(name,selector="header") {
    const bad=await run(key=>{
      const errors=[];
      for(const n of document.querySelectorAll("button,.panel,article,.table,select,#pair,.pickers")) {
        if(n.offsetWidth&&(n.scrollWidth-n.clientWidth>3||n.getBoundingClientRect().right>innerWidth+1))
          errors.push([n.className,n.id]);
      }
      if(document.documentElement.scrollWidth>innerWidth)errors.push("scroll");
      document.querySelector(key).scrollIntoView({block:"start",behavior:"instant"});
      return errors;
    },selector);
    assert.deepEqual(bad,[],name+" at "+width);
    if(folder) {
      const {data}=await captureFrame(send);
      writeFileSync(folder+"/report-"+name+"-"+width+".png",Buffer.from(data,"base64"));
    }
  }
  await shot("all");
  await click('[data-group="premise"]');
  assert(await run(()=>document.getElementById("summary").textContent.includes("−1.69")&&
    document.getElementById("base").textContent.includes("17 / 18")));
  const scopes=await run(()=>{
    const n=document.getElementById("scope"), checked=[];
    for(const option of n.options) {
      n.value=option.value;n.dispatchEvent(new Event("change"));
      const title=document.getElementById("summary").innerText;
      if(title.includes("NaN")||title.includes("undefined"))return [];
      checked.push(title);
    }
    return checked;
  });
  assert.equal(scopes.length,33);
  await click("#wave-example");
  assert.equal(await run(()=>document.querySelectorAll("#errors button").length),20);
  await shot("wave","#topics");
  await click("#errors button");
  assert(await run(()=>document.getElementById("case-tag").innerText.includes("整波")));
  await click("#return");
  assert(await run(()=>!document.querySelector("#forecast").hidden));
  await click('[data-page="review"]');
  await shot("review");
  assert.equal(await run(()=>document.querySelectorAll("#support-links button").length),2);
  await click('[data-size="top3"]');
  assert(await run(()=>document.getElementById("review-counts").textContent.includes("46/69")));
  await click('[data-size="top5"]');
  await click("#support-links button");
  assert(await run(()=>document.querySelector("#explain").innerText.includes("19:07")));
  await click("#return");
  await click("#support-links button:nth-child(2)");
  assert(await run(()=>document.querySelector("#explain").innerText.includes("传送取消")));
  await click("#return");
  await click("#filters button:nth-child(3)");
  assert.equal(await run(()=>document.querySelectorAll("#comparison tbody tr").length),47);
  await click("#comparison button");
  await click("#return");
  assert(await run(()=>document.activeElement===document.querySelector("#comparison button")));
  await click('[data-page="forecast"]');
  await click("#late-example");
  await shot("late","#cases-title");
  assert(await run(()=>document.querySelector("#evidence .late").textContent.includes("超窗确认")));
  await click("#pair button:last-child");
  assert(await run(()=>!document.querySelector("#evidence .late")&&
    document.getElementById("explain").textContent.includes("已确认收款")));
  await shot("receipt","#evidence");

  // Walk every adjacent start in the widest and narrowest view. Recompute
  // the two path endpoints without allowing the preview to alter the record.
  if(width===1440||width===320) {
    let seen=0;
    for(let offset=0;offset<24;offset+=4) {
      const rows=await run(from=>{
        const $=k=>document.getElementById(k);
        const change=(k,v)=>{$(k).value=v;$(k).dispatchEvent(new Event("change"));};
        let count=0;
        for(const game of TransferReport.games.slice(from,from+4)) {
          change("match",game.match_id);
          for(const q of game.starts) {
            change("chapter",q.index);
            $("pair").children[q.offset].click();
            const expected=MatchGuide.statuses[q.outcome];
            if(!$("pair").querySelector('[aria-pressed="true"]').textContent.includes(expected)||
              !$("identity").textContent.includes(q.case_id))throw Error("Wrong clock or identity");
            if(document.documentElement.scrollWidth>innerWidth)throw Error("Overflow at "+q.number);
            const before=$("evidence").textContent;
            if(q.observer==="alive") {
              const bar=$("wait");
              if(!bar||bar.value!=="0")throw Error("Reused waiting time");
              bar.value=bar.max;bar.dispatchEvent(new Event("input"));
              if($("evidence").textContent!==before)throw Error("Changed observed result");
            } else if($("wait"))throw Error("Wait despite missing observation");
            if(/undefined|NaN|\[object Object\]/.test($("cases").textContent))throw Error("Unrendered value");
            count++;
          }
        }
        return count;
      },offset);
      seen+=rows;
    }
    assert.equal(seen,384);
  }
  assert.deepEqual(paths,[]);
  assert.deepEqual(failures,[]);
  console.log("CDP_VIEW",JSON.stringify(["report",...await run(()=>[innerWidth,innerHeight])]));
}
(async()=>{
  for(const pair of [[1440,960],[320,740],[390,844],[768,1024],[1280,900]])
    await scenario(walk,...pair);
})().catch(error=>{console.error(error);process.exitCode=1;});
