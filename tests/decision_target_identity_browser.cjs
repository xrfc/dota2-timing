"use strict";
// Fresh, one-question exercises supplied by test_decision_target_identity.py.
const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {host,scenario,captureFrame}=require("./loopback_browser.cjs");
const name=process.argv[4];
const expected={
  lane:[["361/715",41],["361/715",12]],
  changed:[["411/716",null],["411/715",32]],
  split:[["412/1",null],["412/2",null],["412/1",86]],
  separate:[["361/715",41],["361/715",12],["362/715",33]],
  another:[["411/715",32],["411/715",12],["412/715",23]]
};
assert(Object.hasOwn(expected,name));
async function inspect({send,run,until,failures},width,height) {
  for (const api of ["Page","Runtime","Network"]) await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:true});
  await send("Page.navigate",{url:host+"/"});
  const text=selector=>run(s=>document.querySelector(s).textContent,selector);
  const choose=selector=>run(s=>document.querySelector(s).click(),selector);
  const step=n=>until(n=>document.querySelector("#progress [aria-current] b")?.textContent===String(n),n);
  const proof=name==="split"?".contest-proof":".payment-proof";
  const positive=["separate","another"].includes(name);
  await step(1);
  assert(!await run(()=>!!document.querySelector(".payment-proof,.contest-proof,.windows,.insight")));
  await choose("#next");await step(2);
  await choose("#skip");await step(3);
  assert(!await run(()=>!!document.querySelector(".payment-proof,.contest-proof,[data-kind=lane_gold],.windows")));
  await choose("#next");await step(4);
  const explanation=await text(proof);
  if (name==="split") assert.match(explanation,/目标换代 12:18.*不能确认同一次争夺/);
  else if (name==="changed") assert.match(explanation,/12:00 观察到同索引另一代/);
  else assert.match(explanation,/同一目标出现 2 笔收款/);
  assert(await run(()=>!document.querySelector(".visit-link:disabled") &&
    document.documentElement.scrollWidth<=innerWidth+1));
  const folder=process.env.DECISION_TEST_SCREENSHOTS;
  if (folder) {
    await run(s=>document.querySelector(s).scrollIntoView({block:"center",behavior:"instant"}),proof);
    const {data}=await captureFrame(send);
    writeFileSync(folder+"/identity-"+name+"-"+width+".png",Buffer.from(data,"base64"));
  }
  const witnesses=await run(s=>[...document.querySelectorAll(s+" .visit-link")].map(b=>b.dataset.witness),proof);
  assert.equal(witnesses.length,expected[name].length);
  for (const [i,[target,amount]] of expected[name].entries()) {
    await choose(proof+' [data-witness="'+witnesses[i]+'"]');
    assert.equal(await text(".witness code"),witnesses[i]);
    assert((await text(".witness")).includes("目标 "+target));
    if (amount!==null) assert((await text(".witness")).includes(amount+(name==="split"?" 点":" 金")));
    assert(await run(()=>document.activeElement===document.querySelector(".event-jump[aria-current=true]")));
  }
  await choose("#next");await step(5);
  const lesson=name==="split"?"野怪被争夺":"清野后接上下一波";
  assert.equal((await text("#step-content")).includes(lesson),positive);
  for (const purpose of ["highlights","summary"]) {
    await choose('[value="'+purpose+'"]');
    await choose("#sift");
    await until(()=>!!document.querySelector(".sift-count"));
    assert.equal(await run(()=>document.querySelectorAll(".clip").length),Number(positive));
    const body=await text("#overview");
    assert.equal(body.includes(lesson),positive && purpose==="summary");
    if (positive && purpose==="summary") {
      assert(body.includes("仅计分类账"));
      const [target,amount]=expected[name].at(-1);
      assert(body.includes("可核收款 · "+target+" · "+amount+" 金"));
      await choose(".clip button");await step(1);
      assert(!await run(()=>!!document.querySelector(".payment-proof,.windows,.clip")));
    }
  }
  assert.deepEqual(failures,[]);
  console.log("Target evidence",name,witnesses.length,"links and two opt-in views");
}
scenario(inspect,390,844,["/observation","/action","/outcome","/highlights"])
  .catch(e=>{console.error(e);process.exitCode=1;});
