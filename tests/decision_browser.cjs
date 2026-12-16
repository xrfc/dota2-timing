"use strict";
// A separate loopback browser profile and fresh tabs. Only the synthetic book is served.
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {host,scenario,sleep,captureFrame} = require("./loopback_browser.cjs");
const posts = ["/observation","/action","/outcome"];
const {feedback,income} = JSON.parse(readFileSync(0,"utf8"));

// Render extra, separately validated server projections only after the normal journey.
async function checkFeedback(run) {
  const results = await run(projections => Object.fromEntries(
    Object.entries(projections).map(([name,[point,action,result]]) => {
      DecisionPanels.showPoint(point);
      const learned = DecisionPanels.outcome(result,point,action,"向野区移动").querySelector(".learning");
      const text = key => document.getElementById(key).textContent;
      return [name,{question:text("question"),facts:text("facts"),limits:text("premises"),
        uncertain:text("uncertain"),feedback:learned.textContent}];
    })
  ),feedback);
  const {position,no_wave,near,unknown,feed,unlearned,down,late_enemy,short_result} = results;
  assert.doesNotMatch(position.question+down.question,/没看到兵线/);
  assert.match(position.facts,/能定位 1 个敌兵/);
  assert.doesNotMatch(position.facts,/看不到敌方英雄/);
  assert.doesNotMatch(position.uncertain,/已标出/);
  assert.match(position.feedback,/操作与结果来源均缺失/);
  assert.match(no_wave.limits,/没有登记可追踪的兵群/);
  assert.match(no_wave.limits,/缺少营地范围/);
  assert.match(feed.limits,/缺少兵线和野怪观察记录/);
  assert.match(near.limits,/魔法不足.*110.*125/);
  assert.match(near.limits,/队友.*直线不足 1 个世界单位/);
  assert.doesNotMatch(near.facts+near.limits,/直线约 0 /);
  assert.match(unknown.limits,/当前魔法未知/);
  assert.match(unlearned.limits,/未学习/);
  assert.match(down.limits,/濒死/);
  assert.match(late_enemy.feedback,/10:26/);
  assert.match(late_enemy.feedback,/10:28/);
  assert.doesNotMatch(late_enemy.feedback,/后续死亡|才在/);
  assert.match(short_result.feedback,/10:24.*10:21/);
  assert.doesNotMatch(short_result.feedback,/10:21 离开|进入营地后.*没有/);
  assert.match(results.no_clock.feedback,/结果窗口没有可核对的采样/);
  assert.match(results.inside.feedback,/开始时本人已在营地范围内/);
  assert.match(results.inside.facts,/位置重合/);
  assert.match(results.inside.limits,/支援与资源竞争未知/);
  assert.match(results.inside.limits,/接近路线与威胁未知/);
  assert.match(results.crossings.feedback,/10:21 进入营地范围/);
  assert.doesNotMatch(JSON.stringify(results),/undefined|NaN|Infinity/);
}

async function checkAttribution(run) {
  const rows = await run(cases=>cases.map(([point,action,result])=>{
    const panel = DecisionPanels.outcome(result,point,action,"向野区移动");
    return {
      cards:[...panel.querySelectorAll(".victims li")].map(x=>x.textContent),
      windows:[...panel.querySelectorAll(".window")].map(x=>x.textContent),
      verdict:panel.querySelector(".learning").textContent
    };
  }),income);
  const card = reason=>rows.find((_,i)=>income[i][2].attack_income?.targets[0]?.balance===reason)?.cards[0];
  assert.match(card("missing_credit"),/击杀归属待核 · 第 2 发.*致死伤害.*缺少这只野怪的击杀归属/);
  assert.match(card("other_player"),/击杀归属队友 · 第 2 发.*致死伤害.*伤害来源与击杀归属不同/);
  assert(rows.some(r=>/击杀归属敌方.*敌方造成最后 32 点伤害.*槽位 128/.test(r.cards[0]) &&
    /实收 18 金/.test(r.cards[1])));
  assert(rows.some(r=>/未找到直接引用/.test(r.cards[0]) && /实收 18 金/.test(r.cards[1])));
  assert(rows.some(r=>/未找到直接引用/.test(r.cards[0]) && /同刻分类记录不符/.test(r.cards[1])));
  assert.match(card("missing_payment"),/本人实收待核 · 第 2 发.*未找到直接引用/);
  assert.match(card("missing_counter"),/本人实收待核 · 第 2 发.*缺少累计/);
  assert.match(card("counter_mismatch"),/本人实收待核 · 第 2 发.*累计增量不同/);
  assert(rows.some(r=>/实收 26 金 · 本人技能致死.*来自技能/.test(r.cards[0])));
  assert.match(rows.at(-1).windows[0],/已核野怪金币26其中可追到出手26/);
  assert.match(rows.at(-1).windows[1],/已核野怪金币44其中可追到出手26/);
  assert.doesNotMatch(JSON.stringify(rows),/undefined|NaN|Infinity/);
}

// Simulate late, failed and malformed responses. No changes to the production fetch path.
function instrument() {
  const real = window.fetch.bind(window);
  window.calls = [];
  window.fetch = async (route,options) => {
    window.calls.push({route,fields:Object.keys(JSON.parse(options.body || "{}")).sort()});
    const mode = window.inject;
    if (!mode || route !== mode.route) return real(route,options);
    window.inject = null;
    if (mode.fail) throw new Error("Synthetic network error");
    const response = await real(route,{...options,signal:undefined});
    if (mode.slow) {
      await new Promise(resolve => {window.releaseLate=resolve;});
      window.delivered = true;
    }
    if (mode.corrupt || mode.falseConflict || mode.clockMismatch || mode.wrongContact ||
        mode.wrongLedger || mode.partialLedger || mode.fakeShot) {
      const data = await response.json();
      if (mode.fakeShot) {
        data.attack_income.targets[1].lethal_sequence = 3;
        data.attack_income.targets[1].credited_sequence = 3;
      } else if (mode.partialLedger) {
        const [unchanged,missing,split]=data.neutral_evidence.intervals;
        unchanged.gold_before=unchanged.gold_after;
        unchanged.receipts=[];
        missing.receipts=[];
        split.receipts[0].gold=3;
      } else if (mode.wrongLedger) {
        data.neutral_evidence.intervals[1].entity[1]++;
      } else if (mode.wrongContact) {
        data.events.find(e=>e.kind==="enemy_visible").target.entity[1]++;
      } else if (mode.falseConflict) {
        const w = data.windows[0];
        w.death_event_observed = null;
        w.death_evidence = "conflict";
        w.missing.push("conflict");
      } else if (mode.clockMismatch) {
        // Individually plausible in this second, yet contradicts the earlier order.
        const link = data.links.find(l => !l.exact_tick);
        link.tick = data.samples[0].tick + 6;
        link.net_tick = data.samples[0].net_tick + 8;
      } else data.future_value = "unexpected-future-content";
      return new Response(JSON.stringify(data),{headers:response.headers});
    }
    return response;
  };
}

async function journey({send,run,until,paths,failures},width,height) {
  for (const name of ["Page","Network","Runtime"]) await send(name+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:width<600});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+instrument+")()"});
  const ready = async (number,n=0) => {
    await until(([number,n])=>document.getElementById("scene")?.hidden === false &&
      document.querySelector("#clips [aria-current=true]")?.value === String(number) &&
      document.getElementById("advance")?.disabled === false &&
      document.querySelectorAll("#revealed article").length === n,[number,n]);
    assert.equal(await run(()=>document.documentElement.scrollWidth <= innerWidth),true);
    assert.equal(await run(()=>document.querySelector(".steps [aria-current=step] b").textContent),String(n+1));
    assert.equal(await run(()=>document.getElementById("fault").hidden),true);
  };
  const click = selector => run(s=>document.querySelector(s).click(),selector);
  const clip = n => click("#clips button:nth-child("+n+")");
  const advance = () => click("#advance");
  const blind = async number => {
    await ready(number);
    assert(await run(()=>document.getElementById("answer").textContent==="" &&
      document.querySelector("#options [aria-pressed=true]")===null &&
      document.getElementById("revealed").childNodes.length===0 &&
      document.querySelectorAll("#choice button").length===7 &&
      !document.querySelector(".motion, .timeline, .window, .learning, .neutral-check, .attribution") &&
      !document.body.textContent.includes("已跳过选择") &&
      !document.body.textContent.includes("独立事件记录") &&
      !document.body.textContent.includes("unexpected-future-content") &&
      !document.querySelector("#evidence[open],#conditions[open]") &&
      /^\?case=[a-f0-9]{64}$/.test(location.search)));
  };
  const error = async () => until(()=>document.getElementById("fault").hidden===false);
  const actionOnly = async number => {
    await ready(number,1);
    assert(await run(()=>!document.querySelector(".window,.learning,.neutral-check,.attribution") &&
      !document.getElementById("revealed").textContent.match(/死亡事件|死亡状态|濒死|金币|窗末|复活|伤害|正补/)));
  };
  const business = () => paths.filter(p=>posts.includes(p));
  const body = () => run(()=>document.body.innerText);
  const key = async key => {
    for (const type of ["keyDown","keyUp"])
      await send("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode:key==="Enter"?13:39,
        text:type==="keyDown"&&key==="Enter"?"\r":""});
  };
  await send("Page.navigate",{url:host+"/"});
  await blind(1);
  const initial = await run(()=>document.getElementById("scene").innerHTML);
  const first = await run(()=>location.href);
  await click("#evidence summary");
  await click("#conditions summary");
  assert(await run(()=>document.documentElement.scrollWidth <= innerWidth &&
    document.querySelectorAll("#premises .premise").length===18));
  await run(()=>document.querySelector("#options button").focus());
  assert.equal(await run(()=>document.activeElement.textContent),"继续在线");
  await key("Enter");
  assert.equal(await run(()=>document.querySelector('#options [aria-pressed=true]')?.textContent),"继续在线");
  assert.deepEqual(business(),["/observation"]);
  await run(()=>{const btn=document.getElementById("advance");btn.click();btn.click()});
  await actionOnly(1);
  assert.match(await body(),/你的选择 · 继续在线/);
  assert.deepEqual(business(),["/observation","/action"]);
  await run(()=>document.querySelector(".motion input").focus());
  await key("ArrowRight");
  assert.equal(await run(()=>document.querySelector(".motion-stamp span").textContent),"10:21");
  await advance();
  await ready(1,2);
  assert.deepEqual(business(),posts);
  assert.match(await body(),/42 金币/);
  assert.match(await body(),/接收时间未知 · 10:22 最早可确认/);
  assert.doesNotMatch(await body(),/10:22 收到记录/);
  assert.equal(await run(()=>location.href),first);
  assert.deepEqual(await run(()=>window.calls),[
    {route:"/catalog.json",fields:[]},
    {route:"/observation",fields:["number","revision","selection_id","tab"]},
    ...posts.slice(1).map(route=>({route,fields:["case_id","number","revision","selection_id","tab","ticket"]}))
  ]);
  assert(await run(()=>localStorage.length===0 && sessionStorage.length===0 && document.cookie===""));
  await run(()=>document.querySelectorAll("#revealed details").forEach(d=>{d.open=true;}));
  assert(await run(()=>document.documentElement.scrollWidth <= innerWidth &&
    [...document.querySelectorAll("#revealed tr")].filter(r=>r.innerText.includes("整波兵线")).length===2));
  assert.match(await body(),/同秒不同 tick/);
  await click("#reset");
  await blind(1);
  assert.equal(await run(()=>document.getElementById("scene").innerHTML),initial);

  await clip(2);
  await blind(2);
  await click("#options button:nth-child(3)");
  await click("#skip");
  await actionOnly(2);
  assert.match(await body(),/已跳过选择/);
  await run(()=>{const el=document.querySelector(".motion input");el.value="3";el.dispatchEvent(new Event("input"));});
  assert.match(await body(),/位置未知 · 不补轨迹/);
  assert.equal(await run(()=>document.querySelectorAll(".active-position,.motion line,.motion polyline").length),0);
  await advance();
  await ready(2,2);
  assert.match(await body(),/缺少独立结果来源/);
  assert.equal(await run(()=>document.querySelectorAll(".window").length),4);
  await advance();
  await blind(3);
  assert.match(await body(),/冷却不足 0.1 秒/);
  assert.match(await body(),/距今 4 秒/);
  assert.doesNotMatch(await run(()=>document.getElementById("markers").textContent),/敌方英雄/);
  await click("#options button:nth-child(2)");
  await advance();
  await actionOnly(3);
  assert.match(await body(),/进入营地范围/);
  await advance();
  await ready(3,2);
  assert.match(await body(),/尚无攻击野怪或野怪收入的确认记录/);
  assert.match(await body(),/操作采样截至 12:48。结果采样截至 13:06/);
  const bookmark = await run(()=>location.href);
  await clip(4);
  await blind(4);
  await advance();
  await actionOnly(4);
  await advance();
  await ready(4,2);
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".window")].map(
    node=>[...node.querySelectorAll("dd")].slice(0,2).map(x=>x.textContent))),[
    ["濒死","未知"],["死亡","发生于 12:48"],["存活","发生于 12:48"],["存活","发生于 12:48"]
  ]);
  assert.equal(await run(()=>document.querySelectorAll(".window")[1].querySelectorAll("dd")[2].textContent),"12:49");
  if (width < 570) {
    const visible = () => run(()=>[...document.querySelectorAll(".window")].filter(x=>x.offsetHeight>0)
      .map(x=>x.querySelector("h3").textContent));
    assert.deepEqual(await visible(),["后 6 秒"]);
    await click(".window-picker button:nth-child(3)");
    assert.deepEqual(await visible(),["后 20 秒"]);
    await click(".window-picker button:last-child");
    assert.deepEqual(await visible(),["后 6 秒","后 8 秒","后 20 秒","后 30 秒"]);
  }
  await run(()=>history.back());
  await blind(3);
  assert.equal(await run(()=>location.href),bookmark);
  await run(()=>history.forward());
  await blind(4);
  await clip(5);
  await blind(5);
  await advance();
  await actionOnly(5);
  assert.match(await body(),/尚不能归纳出明确行为/);
  await advance();
  await ready(5,2);
  await advance();
  await blind(6);
  const visit = await run(()=>location.href);
  const beforeReceipt = await run(()=>document.getElementById("facts").textContent);
  assert.equal(await run(()=>document.getElementById("time").textContent),"14:20");
  await advance();
  await actionOnly(6);
  assert.match(await body(),/本人进入营地范围/);
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".timeline strong")]
    .map(x=>x.textContent).filter(v=>v.includes("本方看到中立单位"))),["本方看到中立单位 · 2 只"]);
  assert.deepEqual(await run(()=>[...document.querySelectorAll("#revealed tbody tr")]
    .filter(row=>row.cells[0].textContent==="本方看到中立单位")
    .map(row=>row.cells[2].textContent)),["401 / 3","402 / 3"]);
  assert.doesNotMatch(await body(),/攻击野怪|核实到账/);
  assert.match(await body(),/操作窗内未确认对野怪出手/);
  await run(()=>{window.inject={route:"/outcome",wrongLedger:true};});
  await advance();
  await error();
  assert.equal(await run(()=>document.querySelectorAll(".neutral-check,.window").length),0);
  assert.doesNotMatch(await body(),/26 金|74 点/);
  await click("#retry");
  await blind(6);
  assert.equal(await run(()=>document.getElementById("facts").textContent),beforeReceipt);
  await advance();
  await actionOnly(6);
  await advance();
  await ready(6,2);
  const intervals = await run(()=>[...document.querySelectorAll(".neutral-seconds li")].map(x=>x.textContent));
  assert.equal(intervals.length,3);
  assert.match(intervals[0],/14:27–14:28.*入账未核实.*74 点伤害.*缺少起点计数/);
  assert.match(intervals[1],/14:28–14:29.*核实到账 26 金.*未核到本人的野怪伤害/);
  assert.match(intervals[2],/14:29–14:30.*相差 3 金.*82 点伤害.*增加 21 金.*18 金/);
  assert.match(await body(),/14:25 本人进入营地范围。14:27 本方看到野怪/);
  assert.doesNotMatch(await body(),/尚无攻击野怪或野怪收入的确认记录/);
  assert(await run(()=>[...document.querySelectorAll(".window")].every(w=>w.textContent.includes("逐只野怪金币未知"))));
  await click(".neutral-check summary");
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".neutral-check tbody tr")]
    .map(row=>[...row.cells].slice(1,4).map(cell=>cell.textContent))),[
      ["缺 → 330","74","未核到"],["330 → 356","未核到","26"],
      ["356 → 377","82","未核到"],["356 → 377","未核到","18"]
    ]);
  assert(await run(()=>{
    const grid=document.querySelector(".neutral-check .scroll-table");
    grid.scrollLeft=grid.scrollWidth;
    const clock=grid.querySelector("tbody td:last-child").getBoundingClientRect();
    return grid.tabIndex===0 && document.documentElement.scrollWidth<=innerWidth &&
      clock.left>=grid.querySelector("tbody td").getBoundingClientRect().right-1 &&
      clock.right<=grid.getBoundingClientRect().right+1;
  }));
  assert.equal(await run(()=>location.href),visit);
  await click("#reset");
  await blind(6);
  assert.equal(await run(()=>document.getElementById("facts").textContent),beforeReceipt);
  assert.doesNotMatch(await body(),/26 金|74 点|核对原始计数/);
  await advance();
  await actionOnly(6);
  await run(()=>{window.inject={route:"/outcome",partialLedger:true};});
  await advance();
  await ready(6,2);
  assert.equal(await run(()=>document.querySelector(".neutral-check details").open),false);
  const revised = await run(()=>[...document.querySelectorAll(".neutral-seconds li")].map(x=>x.textContent));
  assert.match(revised[0],/入账未核实.*累计数未变，未见入账记录/);
  assert.match(revised[1],/入账未核实.*累计增加 26 金，未见入账记录/);
  assert.match(revised[2],/核实到账 21 金.*82 点伤害.*累计增加 21 金，金币记录为 21 金/);
  assert.doesNotMatch(revised.join(" "),/核实到账 0 金|相差 26 金|相差 3 金|74 点/);
  await advance();
  await blind(7);
  const blindShot = await run(()=>document.getElementById("facts").textContent);
  assert.equal(await run(()=>document.getElementById("time").textContent),"14:24");
  assert.equal(await run(()=>document.getElementById("hero").textContent),"卓尔游侠");
  assert.match(blindShot,/野怪 A 还剩 80 点生命.*野怪 B 还剩 41 点生命/);
  assert.doesNotMatch(await body(),/第 2 发|实收|击杀归属|26 金|18 金/);
  await advance();
  await actionOnly(7);
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".timeline strong")]
    .map(x=>x.textContent).filter(s=>s.includes("→ 野怪"))),
    ["第 1 发 → 野怪 A","第 2 发 → 野怪 A","第 3 发 → 野怪 B"]);
  await run(()=>{window.inject={route:"/outcome",fakeShot:true};});
  await advance();
  await error();
  assert.equal(await run(()=>document.querySelectorAll(".attribution,.window").length),0);
  assert.doesNotMatch(await body(),/实收 18|实收 26/);
  await click("#retry");
  await blind(7);
  await advance();
  await actionOnly(7);
  await advance();
  await ready(7,2);
  const victims = await run(()=>[...document.querySelectorAll(".victims li")].map(row=>row.textContent));
  assert.equal(victims.length,2);
  assert.match(victims[0],/野怪 A.*实收 26 金 · 第 2 发.*第 1 发造成 48 点.*第 2 发造成 32 点伤害，完成击杀/);
  assert.match(victims[1],/野怪 B.*实收 18 金 · 具体出手待核.*41 点伤害无法对应到具体普攻/);
  assert(await run(()=>[...document.querySelectorAll(".window")].every(
    c=>/已核野怪金币44其中可追到出手26全窗野怪金币未知/.test(c.textContent))));
  assert.match(await body(),/有 1 笔能追到具体出手/);
  assert.match(await body(),/分类收入与逐只实收可能包含同一笔钱，不能相加/);
  assert.match(await body(),/本秒分类账未列伤害，逐只记录另看/);
  if (process.env.DECISION_TEST_SCREENSHOTS) {
    await run(()=>document.querySelector(".attribution").scrollIntoView({block:"start",behavior:"instant"}));
    const {data} = await captureFrame(send);
    require("node:fs").writeFileSync(process.env.DECISION_TEST_SCREENSHOTS+"/credit-"+width+".png",
      Buffer.from(data,"base64"));
  }
  assert.equal(await run(()=>document.querySelector(".attribution details").open),false);
  await click(".attribution summary");
  assert.deepEqual(await run(()=>[...document.querySelectorAll(".attribution table")].map(t=>t.tBodies[0].rows.length)),[3,9,2]);
  assert(await run(()=>[...document.querySelectorAll(".attribution .scroll-table")].every(grid=>{
    grid.scrollLeft=grid.scrollWidth;
    const last=grid.querySelector("tbody td:last-child").getBoundingClientRect();
    return grid.tabIndex===0 && last.right<=grid.getBoundingClientRect().right+1 &&
      last.left>=grid.querySelector("tbody td").getBoundingClientRect().right-1;
  })));
  await click("#reset");
  await blind(7);
  assert.equal(await run(()=>document.getElementById("facts").textContent),blindShot);
  await clip(6);
  await blind(6);
  assert.equal(await run(()=>document.getElementById("hero").textContent),"主宰");
  assert.doesNotMatch(await body(),/第 2 发|实收|击杀归属|野怪 A/);
  await clip(1);
  await blind(1);
  await send("Page.navigate",{url:bookmark});
  await blind(3);
  await advance();
  await actionOnly(3);
  await advance();
  await ready(3,2);
  await send("Page.reload");
  await blind(3);
  assert.deepEqual(await run(()=>window.calls.map(x=>x.route)),["/catalog.json","/observation"]);

  // Ignore abort in the test double. Even a successful obsolete payload must be discarded.
  for (const [n,route] of posts.entries()) {
    await clip(1);
    await blind(1);
    for (let i=1;i<n;i++) { await advance(); await ready(1,i); }
    await run(route=>{
      window.delivered=false;
      window.releaseLate=null;
      window.inject={route,slow:true};
    },route);
    if (n===0) await clip(2);
    else await advance();
    await until(()=>!!window.releaseLate);
    await run(()=>{for (const n of [2,4,2,5]) document.querySelectorAll("#clips button")[n-1].click();});
    await blind(5);
    await run(()=>window.releaseLate());
    await until(()=>window.delivered);
    await sleep(80);
    await blind(5);
    assert.equal(await run(()=>document.getElementById("time").textContent),"14:10");
  }
  await advance();
  await actionOnly(5);
  await advance();
  await ready(5,2);
  await run(()=>{window.inject={route:"/observation",fail:true};});
  await clip(1);
  await error();
  assert(await run(()=>document.getElementById("scene").hidden && !document.querySelector("#revealed article") &&
    !document.querySelector("#markers circle") && document.getElementById("answer").textContent===""));
  await click("#retry");
  await blind(1);
  const observed = await run(()=>document.getElementById("facts").textContent);
  const beforeAction = business().length;
  await run(()=>{window.inject={route:"/action",wrongContact:true};});
  await advance();
  await error();
  assert.deepEqual(business().slice(beforeAction),["/action"]);
  assert.equal(await run(()=>document.getElementById("facts").textContent),observed);
  assert.equal(await run(()=>document.querySelectorAll(".motion,#revealed article").length),0);
  await click("#retry");
  await blind(1);
  await run(()=>{window.inject={route:"/action",fail:true};});
  await advance();
  await error();
  assert.equal(await run(()=>document.querySelectorAll("#revealed article").length),0);
  await click("#retry");
  await actionOnly(1);
  await run(()=>{window.inject={route:"/outcome",corrupt:true};});
  await advance();
  await error();
  assert.equal(await run(()=>document.querySelectorAll("#revealed article").length),1);
  assert.doesNotMatch(await body(),/unexpected-future|42 金币/);
  await click("#retry");
  await blind(1);
  await advance();
  await actionOnly(1);
  for (const mode of ["falseConflict","clockMismatch"]) {
    const prior = await run(()=>document.getElementById("revealed").innerHTML);
    await run(mode=>{window.inject={route:"/outcome",[mode]:true};},mode);
    await advance();
    await error();
    assert.equal(await run(()=>document.getElementById("revealed").innerHTML),prior);
    assert.equal(await run(()=>document.querySelectorAll(".window,.learning").length),0);
    assert.doesNotMatch(await body(),/记录冲突|42 金币/);
    await click("#retry");
    await blind(1);
    await advance();
    await actionOnly(1);
  }
  await advance();
  await ready(1,2);
  assert.match(await body(),/42 金币/);
  await run(()=>{window.inject={route:"/observation",corrupt:true};});
  await clip(3);
  await error();
  assert(await run(()=>document.getElementById("scene").hidden &&
    !document.body.textContent.includes("unexpected-future-content")));
  await click("#retry");
  await blind(3);
  await run(()=>{history.pushState(null,"",location.search+"&stage=outcome");dispatchEvent(new PopStateEvent("popstate"))});
  await error();
  assert(await run(()=>document.getElementById("scene").hidden));
  await click("#retry");
  await blind(1);
  await advance();
  await actionOnly(1);
  await run(()=>dispatchEvent(new PageTransitionEvent("pagehide",{persisted:true})));
  assert(await run(()=>document.getElementById("scene").hidden &&
    !document.querySelector("#revealed article,#options button,.motion")));
  await checkFeedback(run);
  await checkAttribution(run);
  assert.deepEqual(failures,[]);
  console.log(width+"x"+height+" synthetic decision journeys passed");
}

(async()=>{
  for (const [width,height] of [[1440,900],[390,844],[320,720]]) await scenario(journey,width,height,posts);
})().catch(error=>{console.error(error);process.exitCode=1;});
