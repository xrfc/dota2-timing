"use strict";
// Drive the staged consumer on an isolated controlled variant.
const assert=require("node:assert/strict");
const {host,scenario}=require("./loopback_browser.cjs");
const name=process.argv[4];
const expected={
  bound:"至少 338 点。已达到 300 点，完整数额未知。",
  insufficient:"至少 100 点。记录不全，无法排除更多承伤。",
  cumulative:"正补未增加，中间有读数缺失。",
  endpoint:"正补变化未知"
};
scenario(async ({send,run,until,failures})=>{
  for (const domain of ["Runtime","Network","Page"]) await send(domain+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width:390,height:844,mobile:true,deviceScaleFactor:1});
  await send("Page.navigate",{url:host+"/"});
  const current=step=>until(n=>!document.querySelector("#scene")?.hidden &&
    document.querySelector("#progress [aria-current] b")?.textContent===String(n),step);
  for (const [n,key] of [[1,"next"],[2,"skip"],[3,"next"]]) {
    await current(n);
    assert(!await run(t=>document.body.innerText.includes(t),expected[name]));
    await run(id=>document.getElementById(id).click(),key);
  }
  await current(4);
  const body=await run(()=>document.querySelector("#step-content").textContent);
  assert(body.includes(expected[name]),name+" "+body.slice(0,600));
  assert.deepEqual(failures,[]);
  console.log("Threshold review",name);
},390,844,["/observation","/action","/outcome"]).catch(e=>{console.error(e);process.exitCode=1;});
