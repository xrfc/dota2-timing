// Real Chrome/Edge acceptance, using Node's built-in CDP WebSocket; no npm install.
// node scripts/acceptance/review_study_browser.cjs OUTPUT_DIR APP_URL CDP_URL
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [out, app, cdp] = process.argv.slice(2);
for (const value of [app, cdp]) {
  const url = new URL(value);
  if (url.protocol !== "http:" || !["127.0.0.1", "localhost"].includes(url.hostname)) {
    throw new Error("Acceptance only opens local report and browser endpoints");
  }
}
fs.mkdirSync(out, {recursive: true});
const checks = {}, requests = [], exceptions = [];
const check = (name, ok, detail) => { checks[name] = {ok: Boolean(ok), detail}; };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

(async () => {
  const target = await (await fetch(`${cdp}/json/new?about:blank`, {method: "PUT"})).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  const pending = new Map();
  let id = 0;
  ws.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id); clearTimeout(request.timer);
      message.error ? request.reject(Error(JSON.stringify(message.error))) : request.resolve(message.result);
    } else if (message.method === "Network.requestWillBeSent") {
      requests.push(new URL(message.params.request.url).pathname);
    } else if (message.method === "Runtime.exceptionThrown") {
      exceptions.push(message.params.exceptionDetails.text);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const serial = ++id;
    const timer = setTimeout(() => { pending.delete(serial); reject(Error(`CDP timeout: ${method}`)); }, 20000);
    pending.set(serial, {resolve, reject, timer});
    ws.send(JSON.stringify({id: serial, method, params}));
  });
  const evaluate = async expression => {
    const result = await send("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
    if (result.exceptionDetails) throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const until = async expression => {
    for (let attempt = 0; attempt < 80; attempt++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    return false;
  };
  const shot = async name => {
    const result = await send("Page.captureScreenshot", {format: "png", captureBeyondViewport: false});
    fs.writeFileSync(path.join(out, name), Buffer.from(result.data, "base64"));
  };
  try {
    await send("Runtime.enable"); await send("Page.enable"); await send("Network.enable");
    await send("Network.setCacheDisabled", {cacheDisabled: true});
    for (const [name, width, height] of [["desktop", 1440, 1000], ["narrow", 390, 844]]) {
      await send("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: width < 600});
      requests.length = 0;
      await send("Page.navigate", {url: app});
      const ready = await until("!!document.getElementById('app') && !document.getElementById('app').hidden");
      check(`${name}_ready`, ready, await evaluate("document.getElementById('status')?.textContent"));
      if (!ready) throw Error("Report did not become ready");
      const initial = [...requests];
      check(`${name}_no_initial_reveal`, initial.every(url => !/\/after-(action|outcome)\//.test(url)), initial);
      check(`${name}_headline`, Boolean(await evaluate("document.getElementById('headline').textContent.trim()")),
        await evaluate("document.getElementById('headline').textContent"));
      check(`${name}_no_horizontal_scroll`, await evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),
        await evaluate("[document.documentElement.scrollWidth, innerWidth]"));
      check(`${name}_outcome_hidden`, await evaluate("document.getElementById('reveal-outcome').hidden && document.getElementById('actual-outcome').hidden"));
      await shot(`${name}-before.png`);
      await evaluate("document.getElementById('reveal-action').click()");
      check(`${name}_action_revealed`, await until("!document.getElementById('actual-action').hidden"));
      check(`${name}_action_only`, requests.filter(url => /\/after-action\//.test(url)).length === 1 &&
        !requests.some(url => /\/after-outcome\//.test(url)), [...requests]);
      await evaluate("document.getElementById('reveal-outcome').click()");
      check(`${name}_outcome_revealed`, await until("!document.getElementById('actual-outcome').hidden"));
      check(`${name}_outcome_once`, requests.filter(url => /\/after-outcome\//.test(url)).length === 1);
      check(`${name}_unchosen_unknown`, await evaluate("document.getElementById('actual-outcome').textContent.includes('未选路线的结果未知')"));
      check(`${name}_exposure_recorded`, await evaluate("document.getElementById('exposure').textContent.includes('看后练习')"));
      await evaluate("document.querySelector('.reveal-panel').scrollIntoView({block:'end'})");
      await shot(`${name}-after.png`);
      if (await evaluate("document.querySelectorAll('#clips button').length > 1")) {
        const before = requests.length;
        await evaluate("document.querySelectorAll('#clips button')[1].click()");
        check(`${name}_switch_clears_reveal`, await evaluate("document.getElementById('actual-action').hidden && document.getElementById('actual-outcome').hidden"));
        check(`${name}_switch_does_not_fetch_future`, requests.length === before);
      }
    }
    check("no_browser_exceptions", exceptions.length === 0, exceptions);
    const result = {schema: "review-study-browser-acceptance/1", app,
      browser: (await (await fetch(`${cdp}/json/version`)).json()).Browser,
      checks, passed: Object.values(checks).every(value => value.ok)};
    fs.writeFileSync(path.join(out, "browser-checks.json"), JSON.stringify(result, null, 2));
    console.log(JSON.stringify({passed: result.passed,
      failed: Object.entries(checks).filter(([, value]) => !value.ok)}));
    if (!result.passed) process.exitCode = 1;
  } finally {
    await fetch(`${cdp}/json/close/${target.id}`);
    ws.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
