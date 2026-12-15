"use strict";

// Only the synthetic v2 publication from test_casebook_viewer.py is served.
const assert = require("node:assert/strict");
const {host, scenario} = require("./loopback_browser.cjs");

async function journey({send,run,until,paths,failures}, width, height) {
  for (const domain of ["Page","Network","Runtime"]) await send(domain + ".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:width<600});
  await send("Page.navigate",{url:host + "/"});
  await until(() => document.querySelector("#case")?.hidden === false);
  const click = id => run(s => document.getElementById(s).click(), id);
  const requests = () => paths.filter(p => /^\/(action|outcome)\//.test(p));
  assert.equal(requests().length,0);
  await click("action-button");
  await until(() => !document.getElementById("outcome-button").hidden);
  assert.equal(requests().length,1);
  // Keep the original authenticated bytes on disk. Corrupt just the next response.
  await run(() => {
    const original = window.fetch;
    window.fetch = async (...args) => {
      window.fetch = original;
      const response = await original(...args);
      const data = await response.json();
      data.observations.find(r => r.task === "income_neutral_20").value = 1;
      return Response.json(data);
    };
  });
  await click("outcome-button");
  await until(() => document.getElementById("reveal-error").textContent.includes("累计实收低于"));
  assert.equal(await run(() => document.querySelector("#outcome").childElementCount),0);
  await click("outcome-button");
  await until(() => document.querySelector("#outcome details") !== null);
  await run(() => {
    document.querySelector("#outcome summary").click();
    document.querySelector("#estimates").closest("details").open = true;
    document.getElementById("outcome").scrollIntoView({block:"center"});
  });
  assert.equal(await run(() => document.querySelectorAll("#outcome strong").length),6);
  assert.equal(await run(() => document.documentElement.scrollWidth <= innerWidth),true);
  assert.equal(requests().length,3);
  if (process.env.DECISION_TEST_SCREENSHOTS) {
    const {data} = await send("Page.captureScreenshot",{captureBeyondViewport:true});
    require("node:fs").writeFileSync(require("node:path").join(
      process.env.DECISION_TEST_SCREENSHOTS, "windows-" + width + ".png"
    ), Buffer.from(data,"base64"));
  }
  await click("next");
  await until(() => document.querySelector("#case")?.hidden === false &&
    document.querySelector("#moment").textContent.includes("synthetic-hero-1"));
  assert.equal(await run(() => document.querySelector("#outcome").childElementCount),0);
  assert.equal(requests().length,3);
  assert.deepEqual(failures,[]);
}

(async () => {
  for (const [width,height] of [[1440,900],[390,844]]) await scenario(journey,width,height);
})().catch(error => {console.error(error); process.exitCode=1;});
