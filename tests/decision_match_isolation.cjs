"use strict";
// Each run uses one fresh tab and the same source, slot, life, and schedule.
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const {host,scenario}=require("./loopback_browser.cjs");
const variant=process.argv[4];
const cases={hidden:0,money:1,death:7,buyback:7,order:5};
const posts=["observation","action","outcome"].map(k=>"/match/"+k);
const stamps={};
const hash=value=>createHash("sha256").update(JSON.stringify(value)).digest("hex");
function monitor(){
  const send=window.fetch;
  window.receipts=[];
  window.fetch=async(path,opts)=>{
    const response=await send(path,opts);
    const data=await response.clone().json();
    window.receipts.push({path,data,cache:response.headers.get("Cache-Control")});
    return response;
  };
}
async function runPairs({send,run,until,paths,failures}) {
  for(const api of ["Page","Runtime","Network","Accessibility"])await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1280,height:900,deviceScaleFactor:1,mobile:false});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+monitor+")()"});
  await send("Page.navigate",{url:host+"/match/"});
  const step=async n=>until(v=>document.querySelector("#steps [aria-current] b")?.textContent===String(v),n);
  await step(1);
  const catalog=await run(()=>window.receipts.filter(r=>r.path.endsWith(".json")).sort((a,b)=>a.path.localeCompare(b.path)));
  assert.equal(catalog.length,2);
  assert.equal(catalog[0].data.items.length,160);
  assert(!paths.includes(posts[1])&&!paths.includes(posts[2]));
  const visible=()=>[document.title,document.body.innerText,
    [...document.querySelectorAll("[aria-label],[title],svg title,svg desc,option")].map(n=>
      [n.nodeName,n.getAttribute("title"),n.getAttribute("aria-label"),n.textContent])];
  async function names() {
    const ax=await send("Accessibility.getFullAXTree");
    const labels=ax.nodes.filter(n=>!n.ignored).map(n=>
       [n.role?.value,n.name?.value,n.description?.value,n.value?.value]);
    assert(labels.some(([role,name])=>role==="heading"&&name));
    assert(labels.length>30);
    return labels;
  }
  for(const [label,index] of Object.entries(cases)) {
    if(label!==variant) continue;
    await run(n=>{
      window.receipts.length=0;
      document.querySelector('[data-index="'+n+'"]').click();
    },index);
    await step(1);
    assert.equal(await run(()=>window.receipts.length),1);
    const network=await run(()=>window.receipts[0]);
    assert.equal(network.data.item.index,index);
    assert.equal(network.path,posts[0]);
    assert.equal(network.cache,"no-store");
    assert(!network.data.windows&&!network.data.events&&!network.data.evidence);
    const before=await run(visible), map=await run(()=>document.getElementById("map").innerHTML);
    assert(map.includes("svg"));
    const ax1=await names();
    await run(()=>document.querySelector("#next").click());
    await step(2);
    const decision=await run(visible), ax2=await names();
    const order=await run(()=>[...document.querySelectorAll("[data-option]")].map(n=>[n.dataset.option,n.title,n.textContent]));
    assert.equal(order.length,13);
    assert.equal(await run(()=>window.receipts.length),1);
    await run(()=>document.getElementById("skip").click());
    await step(3);
    const action=await run(()=>window.receipts[1]);
    assert.equal(action.path,posts[1]);
    assert.equal(await run(()=>window.receipts.length),2);
    await run(()=>document.querySelector("#next").click());
    await step(4);
    const result=await run(()=>window.receipts[2]);
    assert.equal(result.path,posts[2]);
    assert(action.data.events.concat(result.data.events).every(e=>e.index===index));
    stamps[label]={catalog:hash(catalog),before:hash(before),map:hash(map),ax:hash([ax1,ax2]),
      network:hash(network),decision:hash(decision),order:hash(order),action:hash(action),result:hash(result)};
  }
  assert(!paths.includes("/match/highlights"));
  assert.deepEqual(failures,[]);
}
scenario(runPairs,1280,900,posts).then(()=>console.log(JSON.stringify(stamps)))
  .catch(error=>{console.error(error);process.exitCode=1;});
