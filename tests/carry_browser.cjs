"use strict";
// Invoked from test_carry_browser.py against a synthetic server and a dedicated CDP port.
const assert = require("node:assert/strict");
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
function origin(port) {
  assert(/^\d+$/.test(port) && Number(port)>0 && Number(port)<65536);
  return "http://127.0.0.1:"+Number(port);
}
const host = origin(process.argv[2]), debug = origin(process.argv[3]);
const options = () => ({redirect:"error", signal:AbortSignal.timeout(5000)});

async function connect(tab) {
  const url = new URL(tab.webSocketDebuggerUrl);
  assert.equal(url.protocol,"ws:");
  assert.equal(url.host,new URL(debug).host);
  assert.equal(url.pathname,"/devtools/page/"+tab.id);
  const socket = new WebSocket(url), pending = new Map(), paths = [], failures = [];
  let serial = 0;
  await new Promise((resolve,reject) => {
    socket.onopen = resolve;
    socket.onerror = () => reject(Error("Cannot open Chromium test tab"));
  });
  socket.onmessage = e => {
    const {id,method,params,result,error} = JSON.parse(e.data);
    const job = pending.get(id);
    if (job) {
      pending.delete(id);
      clearTimeout(job.timer);
      if (error) job.reject(Error(error.message));
      else job.resolve(result);
    } else if (method==="Runtime.exceptionThrown") failures.push(params.exceptionDetails.text);
    else if (method==="Network.requestWillBeSent") {
      const url = new URL(params.request.url);
      if (url.origin!==host || params.request.method!=="GET") failures.push("unexpected request");
      paths.push(url.pathname);
    } else if (method==="Network.responseReceived" && params.response.status>=400) {
      const path = new URL(params.response.url).pathname;
      if (path!=="/favicon.ico") failures.push(path);
    }
  };
  function send(method,params={}) {
    return new Promise((resolve,reject) => {
      const id = ++serial, timer = setTimeout(() => reject(Error("Timeout: "+method)),5000);
      pending.set(id,{resolve,reject,timer});
      socket.send(JSON.stringify({id,method,params}));
    });
  }
  async function run(fn,arg) {
    const expression = "("+fn+")("+JSON.stringify(arg)+")";
    const result = await send("Runtime.evaluate",{expression,returnByValue:true});
    assert(!result.exceptionDetails,"Error in browser check");
    return result.result.value;
  }
  async function until(fn,arg) {
    for(let n=0;n<120;n++) {
      assert.deepEqual(failures,[]);
      if(await run(fn,arg)) return;
      await sleep(40);
    }
    throw Error("Timed out on "+JSON.stringify(arg)+" after "+paths.at(-1));
  }
  return {send,run,until,paths,failures,close:()=>socket.close()};
}

async function journey({send,run,until,paths,failures},width,height) {
  const mobile = width<600, single="9001-2-60", parent="9001-2-30";
  const link = layer => '#chronology-links a[href*="/'+layer+'/"]';
  const arrival = '#map-links a[href*="/arrival/"]';
  const evidence = start => paths.slice(start).filter(p=>/\/(before|after|links|chronology(-context)?)\/|\/(summary|outcome-index)\.json/.test(p));
  async function click(selector) {
    await until(s=>!!document.querySelector(s)?.offsetHeight && !document.querySelector(s).disabled,selector);
    assert(await run(s=>{
      const el=document.querySelector(s);
      el.scrollIntoView({block:"center",behavior:"instant"});
      const box=el.getBoundingClientRect();
      if(!el.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2))) return false;
      el.click();
      return true;
    },selector),selector);
  }
  async function ready(layer,id,start,unit) {
    await until(({layer,id,unit})=>{
      const get=k=>document.getElementById(k);
      return location.pathname==="/"+layer+"/" && new URL(location).searchParams.get("case")===id &&
        get("moment")?.value===id && get(layer==="single"?"case":"clip")?.offsetHeight &&
        get("notice").hidden && get("map").width>0 && (!unit || (layer==="window" ?
          get("target").value===unit : get("anchor").value===(id.endsWith("-30")?"60/":"90/")+unit));
    },{layer,id,unit});
    assert(await run(w=>innerWidth===w && document.documentElement.scrollWidth<=w+1,width),layer+" layout");
    if(layer!=="arrival"){
      assert(await run(id=>document.getElementById(id).hidden,layer==="window"?"result":"results"));
      assert.deepEqual(evidence(start),["/"+layer+"/before/"+id+".json"]);
    }
  }
  for(const group of ["Page","Network","Runtime"]) await send(group+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await send("Page.navigate",{url:host+"/single/?case="+single});
  await ready("single",single,0);
  await click("#reveal");
  await until(s=>!!document.querySelector(s)?.offsetHeight,link("wave"));
  assert.deepEqual(evidence(0).slice(1),["/single/after/"+single+".json","/single/chronology/"+single]);
  let start=paths.length;
  await click(link("wave"));
  await ready("wave",single,start);
  await click("#reveal");
  await until(s=>!!document.querySelector(s)?.offsetHeight,link("single"));
  assert(paths.includes("/wave/after/"+single+".json"));
  start=paths.length;
  await click(link("single"));
  await ready("single",single,start);
  await click("#reveal");
  await click("#chronology-context");
  await until(s=>!!document.querySelector(s)?.offsetHeight,link("window"));
  assert.deepEqual(evidence(start).slice(1),["/single/after/"+single+".json","/single/chronology/"+single,
    "/single/chronology-context/"+single]);
  start=paths.length;
  await click(link("window"));
  await ready("window",parent,start,"18-1");
  await click("#reveal");
  await until(s=>!!document.querySelector(s)?.offsetHeight,arrival);
  assert.equal(evidence(start)[1],"/window/after/"+parent+".json");
  assert(paths.includes("/window/chronology/"+parent+"/60/18-1"));
  start=paths.length;
  await click(arrival);
  await ready("arrival",parent,start,"18-1");
  await until(s=>!!document.querySelector(s)?.offsetHeight,link("single"));
  assert(paths.includes("/arrival/chronology/"+parent+"/60/18-1"));
  await click('#steps button[aria-label="在地图上查看生命记录"]');
  assert(await run(()=>{
    const text=id=>document.getElementById(id).innerText;
    return text("verdict").includes("晚于生命记录终点") && text("event-count")==="2 / 3" &&
      text("map-event").includes("零血、濒死或死亡") && text("event-detail").includes("无法区分") &&
      !/首次确认死亡|死亡区间|已核实这只兵死亡|赶不上录像中的死亡/.test(text("clip")) &&
      document.documentElement.scrollWidth<=innerWidth+1;
  }));
  start=paths.length;
  await click(link("single"));
  await ready("single",single,start);
  // A hash navigation adds a history entry. Selecting another case replaces it.
  // Back must reset the revealed window and load the first case exactly once.
  start=paths.length;
  await send("Page.navigate",{url:host+"/window/?case="+parent+"#second=60&target=18-1"});
  await ready("window",parent,start,"18-1");
  await run(()=>{location.hash="second=60&target=19-1";});
  await until(()=>document.getElementById("target").value==="19-1");
  start=paths.length;
  await click("#next");
  await ready("window",single,start);
  await click("#reveal");
  await until(()=>!!document.getElementById("result").offsetHeight);
  start=paths.length;
  await run(()=>history.back());
  await ready("window",parent,start,"18-1");
  assert(await run(id=>new URL(document.getElementById("wave").href).searchParams.get("case")===id,parent));
  start=paths.length;
  await run(()=>history.forward());
  await ready("window",single,start);
  for (const [layer,a,b] of [["single",single,"9001-2-90"],["wave",parent,single]]) {
    start=paths.length;
    const initial=host+"/"+layer+"/?case="+a;
    await send("Page.navigate",{url:initial});
    await ready(layer,a,start);
    await click("#reveal");
    await until(()=>!!document.getElementById("results")?.offsetHeight);
    await run(()=>{location.hash="map";});
    await until(()=>location.hash==="#map");
    assert(await run(()=>!document.getElementById("results").hidden));
    start=paths.length;
    await click("#next");
    await ready(layer,b,start);
    await click("#reveal");
    await until(()=>!!document.getElementById("results")?.offsetHeight);
    for(const [method,id] of [["back",a],["forward",b]]) {
      start=paths.length;
      await run(which=>history[which](),method);
      await until(id=>new URL(location.href).searchParams.get("case")===id,id);
      await sleep(200);
      assert.equal(await run(()=>document.getElementById("results").hidden),true,
        layer+" "+method+" must reset the reveal");
      await ready(layer,id,start);
    }
  }
  assert.deepEqual(failures,[]);
  for (const layer of ["window","arrival","single","wave"]) {
    const [a,b] = layer==="single" ? [single,"9001-2-90"] : [parent,single];
    start=paths.length;
    await send("Page.navigate",{url:host+"/"+layer+"/?case="+a});
    await ready(layer,a,start);
    await run(()=>{
      const original=window.fetch;
      window.fetch=async (path,...args)=>{
        if (String(path).includes("before/")) throw new Error("模拟读取中断");
        return original(path,...args);
      };
    });
    await click("#next");
    await until(({layer,b})=>{
      const get=id=>document.getElementById(id);
      return new URL(location).searchParams.get("case")===b && !location.hash &&
        get("moment")?.value===b && get(layer==="single"?"case":"clip")?.hidden &&
        !get("notice").hidden && get("notice").textContent.includes("中断");
    },{layer,b});
    if(layer==="arrival"){
      assert(await run(()=>["steps","events","death-label","death-time","reason","facts"].every(
        id=>!document.getElementById(id).textContent)));
    }
    start=paths.length;
    await send("Page.reload",{ignoreCache:true});
    await ready(layer,b,start);
    if(layer==="single"){
      assert(await run(()=>document.getElementById("abilities").textContent.includes("仍在冷却")));
      await click("#reveal");
      await until(()=>!document.getElementById("results").hidden);
      const text=await run(()=>document.getElementById("results").textContent);
      assert.match(text,/未存活.*濒死与死亡/s);
      assert.match(text,/至少增加 1.*总增量未知/s);
      assert.doesNotMatch(text,/状态为死亡|本人已死亡/);
    }
  }
  assert.deepEqual(failures,[]);
  console.log(width+"x"+height+" synthetic four-map round trip, history, failed selections and life evidence passed");
}

async function scenario(width,height) {
  const fresh=await fetch(debug+"/json/new?about:blank",{...options(),method:"PUT"});
  assert(fresh.ok);
  const tab=await fresh.json();
  assert(/^[a-z0-9-]+$/i.test(tab.id));
  let session;
  try {
    session=await connect(tab);
    await journey(session,width,height);
  } finally {
    session?.close();
    await fetch(debug+"/json/close/"+tab.id,options());
  }
}
(async()=>{await scenario(1440,900);await scenario(390,844);})()
  .catch(error=>{console.error(error);process.exitCode=1;});
