"use strict";
const assert=require("node:assert/strict");
const {writeFileSync}=require("node:fs");
const {host,scenario,sleep,captureFrame}=require("./loopback_browser.cjs");
const root="/match/";
const posts=["observation","action","outcome","highlights"].map(s=>root+s);
const folder=process.env.DECISION_TEST_SCREENSHOTS;
function intercept() {
  const network=window.fetch.bind(window);
  window.log=[];
  window.dbOpens=0;
  const database=IDBFactory.prototype.open;
  IDBFactory.prototype.open=function(...args){window.dbOpens++;return database.apply(this,args);};
  window.fetch=async(path,options)=>{
    if (options.body) window.log.push([path,JSON.parse(options.body)]);
    if (window.drop===path) {window.drop=null;throw new TypeError("Lost response");}
    const r=await network(path,options);
    if(window.slow===path) {
      window.slow=null;
      await new Promise(resolve=>{window.release=resolve;});
    }
    if(window.damage!==path)return r;
    window.damage=null;
    const body=await r.json();
    if(window.change==="identity")body.state.source="0".repeat(64);
    if(window.change==="command")body.events[0].value=41;
    if(window.change==="omit")body.clips.pop();
    if(window.change==="schema")body.schema="carry-journey/99";
    if(window.change==="window")body.windows.at(-1).cash=5000;
    if(window.change==="post")body.evidence[0][2].windows[0].cash=5000;
    const data=JSON.stringify(body),headers=new Headers(r.headers);
    if(window.change!=="digest") {
      const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(data));
      headers.set("X-Review-SHA256",Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,"0")).join(""));
    }
    return new Response(data,{headers});
  };
}
async function walk({send,run,until,failures,paths},width,height) {
  const touch=width<=768;
  for(const api of ["Page","Network","Runtime"])await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
  if(touch)await send("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:1});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+intercept+")()"});
  const click=async sel=>{
    const pt=await run(s=>{
      const n=document.querySelector(s);
      if(!n||!n.offsetWidth||n.disabled)return null;
      n.scrollIntoView({block:"center",behavior:"instant"});
      const r=n.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      if(!n.contains(document.elementFromPoint(x,y)))return null;
      n.focus({preventScroll:true});
      return {x,y};
    },sel);
    assert(pt,"target "+sel+" at "+width);
    if (touch) {
      await send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});
      await send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for(const type of ["keyDown","keyUp"])
        await send("Input.dispatchKeyEvent",{type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":""});
    }
  };
  async function step(n) {
    await until(n=>document.querySelector("#steps [aria-current] b")?.textContent===String(n)
       && !document.querySelector("#practice").hidden,n);
    assert(await run(()=>document.querySelector("#fault").hidden));
  }
  async function layout(label) {
    const report=await run(()=>{
      const bad=[...document.querySelectorAll(".card,.clip,.comparison,.trace-btn,#witness,.moments dd,.group button,#steps button,.fact,#legend,.commands li,#coach,.controls,.coach-switch,.coach-switch button,.guess-grid,.guess-review,.route-time,.coach-orders,.coach-orders li")]
        .filter(n=>n.offsetWidth && (n.clientWidth<n.scrollWidth-2||n.getBoundingClientRect().left< -1||
          n.getBoundingClientRect().right>innerWidth+1))
        .map(n=>[n.id,n.className,n.clientWidth,n.scrollWidth]);
      const svg=document.querySelector("#map svg");
      if(svg) {
        const keys=[...new Set([...svg.querySelectorAll("[data-marker]")].map(e=>e.dataset.marker))];
        if(keys.length!==document.querySelectorAll("#legend span").length)bad.push("legend");
        const shapes=[...svg.querySelectorAll("[data-marker],text")].map(n=>({
          tag:n.dataset.marker||n.textContent,icon:!!n.dataset.marker,r:n.getBoundingClientRect()
        }));
        const edge=svg.getBoundingClientRect();
        for(const [i,{tag,icon,r}] of shapes.entries()) {
          if(r.left<edge.left-1||r.top<edge.top-1||r.right>edge.right+1||r.bottom>edge.bottom+1)
            bad.push(["clipped",tag]);
          for(const {tag:other,icon:also,r:q} of shapes.slice(i+1)) {
            if(icon && also) {
              if(Math.hypot(r.x+r.width/2-q.x-q.width/2,r.y+r.height/2-q.y-q.height/2)
                <(Math.min(r.width,r.height)+Math.min(q.width,q.height))/2)
                bad.push(["marker overlap",tag,other]);
            } else if(Math.min(r.right,q.right)-Math.max(r.left,q.left)>1 &&
              Math.min(r.bottom,q.bottom)-Math.max(r.top,q.top)>1)bad.push(["label overlap",tag,other]);
          }
        }
      }
      return {bad,wide:document.documentElement.scrollWidth-document.documentElement.clientWidth};
    });
    assert.deepEqual(report,{bad:[],wide:0},label+" "+width+JSON.stringify(report));
  }
  async function shot(name,sel) {
    await layout(name);
    if(!folder)return;
    await run(s=>{
      if(s)document.querySelector(s).scrollIntoView({block:"start",behavior:"instant"});
      else scrollTo(0,0);
    },sel);
    const {data}=await captureFrame(send);
    writeFileSync(folder+"/journey-"+name+"-"+width+".png",Buffer.from(data,"base64"));
  }
  async function choose(id,value) {
    await run(([k,v])=>{const n=document.getElementById(k);n.value=v;n.dispatchEvent(new Event("change"));},[id,value]);
    await step(1);
  }
  async function backToFirst() {
    await click("#reset");await step(1);
  }
  async function first(at) {
    await step(1);
    assert.equal(await run(()=>document.querySelector("#times [aria-pressed=true]").textContent),at);
    assert(await run(()=>!document.querySelector("textarea,.commands,.result-row,.clip,.trace-btn,.comparison,[data-guess],.guess-review,.coach-orders")
      && document.querySelector("#map title").textContent.includes("决策视角")));
  }
  async function witness(id) {
    await until(id=>document.querySelector("#witness")?.dataset.eid===id,id);
    assert(await run(id=>document.activeElement.id==="witness" &&
      document.querySelector("#witness .evidence").innerText.includes(id) &&
      document.querySelectorAll(".moments dd").length===3 &&
      document.querySelector("#map title").textContent.startsWith(document.querySelector(".ticker output").textContent),id));
  }
  const next=async n=>{
    await click("#next");
    try { await step(n); }
    catch(error) {
      console.log("step failed",width,n,await run(()=>[document.activeElement.id,document.querySelector("#step")?.innerText,
        document.querySelector("#steps [aria-current] b")?.textContent,document.querySelector("#fault")?.innerText,
        document.querySelector("#panel").childElementCount,document.querySelector("#next").disabled]));
      throw error;
    }
  };
  await send("Page.navigate",{url:host+"/"});
  await until(()=>document.readyState==="complete" && !!document.querySelector(".practice-mode .match-link") && !document.getElementById("match").disabled && document.getElementById("notice").hidden);
  await click(".match-link");
  await first("00:18");
  assert(!paths.includes("/match/outcome")&&!paths.includes("/match/action"));
  const stages=[
    ["00:18","hold","contact",0,"0103"],["00:41","cover","credit",1,"0103"],
    ["00:46","push","reach",2,"0108"],["11:55","clear","catch",4,"0104"],
    ["19:00","assist","participate",5,"0102"],["38:10","push","escape",7,"0102"]
  ];
  let visits=0;
  for(const [i,[at,option,goal,index,last]] of stages.entries()) {
    await first(at);
    assert(await run(()=>document.querySelector("#origin").hidden &&
      document.querySelector("#blind").textContent==="自由盲看"));
    assert(await run(()=>document.querySelector("#legend").children.length>=3));
    await shot("before-"+i);
    await next(2);
    assert.equal(await run(()=>document.activeElement.id),"coach");
    assert.equal(await run(()=>document.querySelectorAll("[data-option]").length),13);
    assert.equal(await run(()=>document.querySelectorAll(".group").length),5);
    assert(await run(()=>document.querySelectorAll("[data-guess]").length===3 &&
      !document.querySelector('[data-guess][aria-pressed=true],.guess-review,#extra-wait')));
    await click('[data-guess="no"]');
    assert(await run(()=>!document.getElementById("next").disabled));
    await click('[data-guess="no"]');
    assert(await run(()=>document.getElementById("next").disabled));
    await click('[data-guess="yes"]');
    await click('[data-option="'+option+'"]');
    await until(()=>!document.getElementById("next").disabled);
    if(i===4) {
      await click('[data-option="rotate"]');
      assert.equal(await run(()=>document.querySelectorAll(".balance").length),2);
    }
    await run(()=>document.querySelectorAll("[data-estimate]").forEach((n,i)=>{
      n.value=String(6+i);n.dispatchEvent(new Event("input"));
    }));
    await shot("choose-"+i,"#coach");
    await next(3);
    assert(await run(()=>document.querySelector(".commands")&&!document.querySelector(".result-row,.guess-review,#extra-wait")));
    const commands=await run(()=>Array.from(document.querySelectorAll("[data-command]"),n=>n.dataset.command));
    const prefix="401.0."+index+".1.";
    assert.equal(commands.length,[1,2,2,2,1,2][i]);
    for(const id of commands) {
      assert(id.startsWith(prefix));
      await click('[data-command="'+id+'"]');
      await witness(id);visits++;
    }
    await layout("orders");
    await next(4);
    assert(await run(()=>document.querySelector(".guess-grid b").innerText==="能"));
    if(i===4) {
      const calls=await run(()=>window.log.length);
      const state=()=>[document.querySelector(".guess-head").innerText,
        document.querySelector(".guess-grid").innerText,document.querySelector(".comparison").innerText];
      const before=await run(state);
      await click(".try-delay summary");
      await until(()=>!!document.getElementById("extra-wait")?.offsetWidth);
      assert(await run(()=>document.querySelectorAll(".route-time").length===2 &&
        document.querySelector(".route-time").innerText.includes("差 5.5 秒") &&
        document.querySelectorAll(".route-time")[1].innerText.includes("余 7 秒")));
      await shot("coaching","#coach");
      await layout("coaching");
      await run(()=>document.getElementById("extra-wait").focus());
      for(let key=1;key<=8;key++) {
        for(const type of ["keyDown","keyUp"])
          await send("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
        if(key===7)assert(await run(()=>document.querySelector(".try-delay").innerText.includes("刚好赶上")));
      }
      await until(()=>document.querySelector(".time-result").innerText.includes("预计不能"));
      assert.deepEqual(await run(state),before);
      await click(".try-delay button");
      assert(await run(()=>document.getElementById("extra-wait").value==="0" &&
        document.querySelector(".time-result").innerText.includes("预计能")));
      assert.equal(await run(()=>window.log.length),calls);
      await click(".try-delay summary");
    }
    assert(await run(()=>document.querySelector(".comparison:not(.labels)").innerText.includes("6 秒")));
    if ([0,1,4].includes(i)) {
      const checkpoint='[data-estimate-proof="'+goal+'"]';
      const initial=await run(()=>document.querySelector('[data-span][aria-pressed=true]').dataset.span);
      const requests=await run(()=>window.log.length);
      for (const span of [30,20,8,6]) {
        await click('[data-span="'+span+'"]');
        await until(n=>document.querySelector('[data-span][aria-pressed=true]').dataset.span===String(n),span);
        const late=span<(i===4?20:7);
        const expected=late?"晚于 "+span+" 秒窗":"";
        const shown=await run(q=>{
          const button=document.querySelector(q);
          return [
            document.querySelector(".compare h2").textContent,
            button?.getAttribute("aria-label"),button?.parentElement.querySelector(".late")?.textContent||""
          ];
        },checkpoint);
        assert(shown[0].includes("30 秒全窗"),shown);
        assert(shown[1]?.includes("30 秒全窗") && shown[1].includes(expected),shown);
        assert.equal(shown[2],expected);
        await layout("estimate "+span);
      }
      await shot("compare-six-"+i,".compare");
      // The upper question keeps its own deadline even as the lower view switches.
      await click(".guess-proof");await step(5);
      assert(await run(t=>document.querySelector("#proof-caption").innerText.includes(t+" 秒内 · 已证实"),initial));
      await click("#return-window");await step(4);
      assert.equal(await run(()=>document.querySelector('[data-span][aria-pressed=true]').dataset.span),"6");
      for(const full of [false,true]) {
        const target=full?checkpoint:'[data-proof="'+goal+'"]';
        const status=full?"已证实":i===1?"未知":"未达到";
        const title=(full?30:6)+" 秒内";
        assert(await run(([q,status])=>document.querySelector(q).getAttribute("aria-label").includes(status),[target,status]));
        await click(target);await step(5);
        const caption=await run(()=>document.querySelector("#panel h3").textContent);
        assert(caption.includes(title) && caption.includes(status),caption);
        assert(await run(()=>document.querySelector("#witness").getAttribute("aria-describedby")==="proof-caption"));
        if (full) await shot("compare-proof-"+i,"#coach");
        await click(full?"#return-window":"#steps button:nth-child(4)");await step(4);
        assert.equal(await run(()=>document.querySelector('[data-span][aria-pressed=true]').dataset.span),"6");
      }
      assert.equal(await run(()=>window.log.length),requests);
      await click('[data-span="'+initial+'"]');
      await until(n=>document.querySelector('[data-span][aria-pressed=true]').dataset.span===n,initial);
    }
    if(i===1) {
      const value=await run(()=>[...document.querySelectorAll(".comparison:not(.labels)")]
        .find(n=>n.innerText.includes("同兵致死并收款")).innerText);
      assert(value.includes("00:45") && value.includes("＋6 步") && value.includes("00:48"),value);
    }
    if(i===4) {
      const value=await run(()=>[...document.querySelectorAll(".comparison:not(.labels)")]
        .find(n=>n.innerText.includes("窗口内参与")).innerText);
      assert(value.includes("19:08") && value.includes("＋4 步") && value.includes("19:20"),value);
    }
    await shot("outcome-"+i,"#coach");
    await click('[data-proof="'+goal+'"]');
    await step(5);
    await witness(prefix+last);
    if(i===1 || i===4) {
      const stamps=await run(()=>[...document.querySelectorAll(".moments dd")].map(e=>e.firstChild.textContent));
      assert.deepEqual(stamps,i===1?["00:45","00:46","00:47"]:["19:08","19:09","19:10"]);
    }
    await shot("event-"+i,"#map");
    const ids=await run(()=>Array.from(document.querySelectorAll("#panel > div .trace-btn"),n=>n.dataset.event));
    assert(ids.length>=2);
    for(const id of ids) {
      assert(id.startsWith(prefix));
      await click('#panel > div [data-event="'+id+'"]');
      await witness(id);visits++;
      await layout("witness "+id);
      assert(await run(id=>document.querySelector("#panel > div [aria-current=true]")?.dataset.event===id,id));
    }
    await click(".ticker button:last-of-type");
    await click("#steps button:nth-child(1)"); await step(1);
    await click("#steps button:nth-child(5)"); await step(5);
    assert(await run(prefix=>document.querySelector("#records").children.length &&
      [...document.querySelectorAll("#records [data-event]")].every(n=>n.dataset.event.startsWith(prefix)) &&
      !document.querySelector("#shared-timeline"),prefix));
    await next(6);
    assert(await run(()=>document.querySelector(".next-options")&&document.querySelector("#panel").innerText.includes("下局")));
    await layout("next");
    if(i<5)await next(1);
  }
  await click("#picks");
  await until(()=>document.querySelectorAll(".clip").length===5);
  assert(await run(()=>!document.querySelector(".clip .fact,#shared-timeline,[data-order]")));
  await shot("highlights");
  await click("#summary");
  await until(()=>!!document.querySelector(".clip .fact"));
  assert(await run(()=>document.querySelectorAll(".clip")[1].innerText.includes("攻击指令")));
  await shot("summary");
  const initialList=()=>[...document.querySelectorAll(".clip .numeric")].map(n=>n.innerText);
  const oldList=await run(initialList), requests=await run(()=>window.log.length);
  await click('[data-order="spread"]');
  await until(()=>document.querySelectorAll(".pick-reason").length===5);
  const studyList=await run(initialList);
  assert.notDeepEqual(studyList,oldList);
  assert.equal(new Set(studyList).size,5);
  assert.equal(studyList[0],oldList[0]);
  await click(".coach-orders summary");
  assert(await run(()=>document.querySelectorAll(".coach-orders li").length===8));
  await layout("spread");
  await shot("spread","#review");
  await click('[data-order="original"]');
  assert.deepEqual(await run(initialList),oldList);
  assert.equal(await run(()=>window.log.length),requests);
  await click("#shared-timeline summary");
  await until(()=>document.querySelector("#shared-timeline ol").innerText.includes("相邻题 · 本人入账"));
  assert(await run(()=>document.querySelector("#shared-timeline select").options.length===16));
  await shot("timeline","#shared-timeline");
  await click(".clip button");await first("00:18");
  assert(await run(()=>!document.querySelector("#origin").hidden));
  await click("#times button:last-child");await first("00:19");
  assert(await run(()=>!document.querySelector("#origin").hidden &&
    document.querySelector("#blind").textContent==="自由复习"));
  await choose("game",403);await first("00:18");
  assert(await run(()=>document.querySelector("#origin").hidden));
  await click("#picks");await until(()=>!document.querySelector("#review").hidden);
  assert(await run(()=>!document.querySelector(".clip")&&document.querySelector("#review").innerText.includes("没有足够证据")));
  await shot("empty");
  await click("#blind");await first("00:18");
  await next(2);await click('[data-guess="unknown"]');await click("#skip");await step(3);
  await next(4);await layout("no result");
  assert(await run(()=>!document.querySelector("#extra-wait") &&
    document.querySelector(".guess-grid").innerText.includes("未填写")));
  await next(5);
  assert(await run(()=>document.querySelector("#panel").innerText.includes("观察空缺")));
  await click("#times button:last-child");await first("00:19");
  assert(await run(()=>!document.querySelector("#origin").hidden &&
    document.querySelector("#origin").innerText.includes("相邻秒")));
  await choose("game",408);await first("00:18");
  await click("#picks");await until(()=>document.querySelectorAll(".clip").length===3);
  await click("#blind");await first("00:18");
  await choose("game",406);await first("00:18");
  const positions=()=>["self","ally"].map(k=>document.querySelector('#map [data-marker="'+k+'"]').dataset.position);
  const initial=await run(positions);
  assert(await run(()=>document.getElementById("source").innerText.includes("两条路上的站位已互换")));
  await click("#opening-map");
  await until(()=>document.querySelector("#map title").textContent.includes("00:00"));
  assert.deepEqual(await run(positions),[...initial].reverse());
  assert(await run(()=>document.querySelector("#stats .stats-at").innerText.includes("00:18")));
  await shot("swap","#map");
  await click("#opening-map");await first("00:18");
  assert.deepEqual(await run(positions),initial);
  await next(2);await click('[data-guess="no"]');await next(3);
  assert(await run(()=>document.querySelector("#panel").innerText.includes("只预判结果")));
  await click("#steps button:nth-child(2)");await step(2);
  assert(await run(()=>document.querySelector('[data-guess="no"][aria-pressed=true]').disabled &&
    !document.querySelector("[data-guess]:enabled,[data-option]:enabled")));
  await next(3);await next(4);
  assert(await run(()=>document.querySelector(".guess-grid b").innerText==="不能"));
  for(const [m,goal,id] of [[405,"alive","0104"],[409,"escape","0102"],[410,"defend","0100"]]) {
    await choose("game",m);
    await choose("moment",7);await first("38:10");
    await next(2);await click("#skip");await step(3);await next(4);
    if(m===405) {
      assert(await run(()=>document.querySelector(".guess-review").innerText.includes("估计时间够，实际没做到")));
      await shot("mismatch","#coach");
    }
    await click('[data-proof="'+goal+'"]');await step(5);
    await witness(m+".0.7.1."+id);visits++;
    await shot("extra-"+m,"#map");
  }
  await choose("game",401);await choose("moment",5);await first("19:00");
  await click("#times button:last-child");await first("19:01");
  await next(2);await click("#skip");await step(3);
  await next(4);await next(5);await next(6);
  await click(".next-options button");await first("19:01");
  assert.equal(await run(()=>+document.getElementById("game").value),402);
  await choose("moment",0);
  await choose("game",404);await first("00:18");
  assert(await run(()=>document.querySelector("#side").innerText.includes("夜魇")));
  await choose("moment",3);await first("03:08");
  await choose("moment",6);await first("35:40");
  await run(()=>{window.drop="/match/action";});
  await next(2);await click("#skip");
  await until(()=>!document.querySelector("#fault").hidden);
  await click("#retry");await first("35:40");
  await backToFirst();
  await sleep(20);
  assert.deepEqual(failures,[]);
  console.log("journey",width,height,touch?"touch":"keyboard","6 stages, 2 returns, empty, summary & recovery",visits,"witnesses");
  console.log("CDP_VIEW",JSON.stringify(["match",...await run(()=>[innerWidth,innerHeight])]));
}
async function challenge({send,run,until,failures,paths},width,height) {
  for(const api of ["Page","Network","Runtime"])await send(api+".enable");
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+intercept+")()"});
  const click=s=>run(sel=>document.querySelector(sel).click(),s);
  const choose=(key,value)=>run(([k,v])=>{
    const n=document.getElementById(k);n.value=v;n.dispatchEvent(new Event("change"));
  },[key,value]);
  async function step(n) {
    await until(n=>document.querySelector("#steps [aria-current] b")?.textContent===String(n) &&
      !document.getElementById("practice").hidden,n);
  }
  const hasFault=()=>!document.querySelector("#fault").hidden;
  async function first(game=401,t="00:18") {
    await step(1);
    assert(await run(([m,at])=>+document.querySelector("#game").value===m &&
      document.querySelector("#times [aria-pressed=true]").textContent===at &&
      !document.querySelector("textarea,.commands,.comparison,.clip,.trace-btn,#witness,.result-row") &&
      !document.body.innerText.includes(window.marker),[game,t]));
  }
  async function retry(game=401,t="00:18"){
    await until(hasFault);
    assert(await run(()=>!document.querySelector("#witness,.clip,.commands,textarea,.result-row")));
    await click("#retry");await first(game,t);
  }
  async function inject(path,change) {
    await run(([p,k])=>{window.damage="/match/"+p;window.change=k;},[path,change]);
  }
  async function answer() {
    await click("#next");await step(2);
    assert(await run(()=>!document.querySelector('[data-guess][aria-pressed=true]')));
    await click('[data-guess="unknown"]');
    await click('[data-option="hold"]');
    await run(()=>{
      window.marker=crypto.randomUUID();
      const n=document.querySelector("#reason");
      n.value=window.marker;n.dispatchEvent(new Event("input"));
      const field=document.querySelector("[data-estimate]");
      field.value="343";field.dispatchEvent(new Event("input"));
    });
    await click("#next");await step(3);
  }
  await send("Page.navigate",{url:host+"/match/"});await first();
  await inject("highlights","omit");await click("#picks");await retry();
  await answer();
  assert(await run(()=>document.getElementById("panel").innerText.includes(window.marker)));
  await click("#next");await step(4);
  await choose("moment",1);await first(401,"00:41");
  await run(()=>history.back());await first();
  await run(()=>history.forward());await first(401,"00:41");
  await answer();
  assert(await run(()=>window.log.every(([path,body])=>{
    const allowed=path==="/match/highlights" ? ["purpose","selection_id"] :
      path==="/match/observation" ? ["tab","revision","number","selection_id"] :
      ["tab","revision","number","selection_id","ticket","case_id"];
    return Object.keys(body).sort().join()===allowed.sort().join();
  }) && ![location.href,JSON.stringify(window.log),JSON.stringify(history.state),document.cookie]
      .some(v=>v.includes(window.marker)) && !document.cookie && !localStorage.length && !sessionStorage.length));
  const stores=await send("CacheStorage.requestCacheNames",{securityOrigin:host});
  assert.deepEqual(stores.caches,[]);
  const db=await send("Runtime.evaluate",{
    expression:"indexedDB.databases().then(rows=>rows.length).catch(()=>-1)",awaitPromise:true,returnByValue:true});
  // A locked profile can reject even an empty enumeration. Independently
  // instrument every attempted open, including attempts that do not succeed.
  assert([0,-1].includes(db.result.value));
  assert.equal(await run(()=>window.dbOpens),0);
  console.log("IndexedDB enumeration",db.result.value===0?"empty":"unavailable","zero attempted opens");
  const stamp=await run(()=>performance.timeOrigin);
  await send("Page.reload",{ignoreCache:true});
  await until(start=>performance.timeOrigin!==start && !!document.querySelector("#practice"),stamp);
  await first(401,"00:41");
  await click("#next");await step(2);
  assert(await run(()=>!document.querySelector("#reason").value &&
    !document.querySelector('[data-guess][aria-pressed="true"]') &&
    !document.querySelector('[data-option][aria-pressed="true"]') &&
    [...document.querySelectorAll("[data-estimate]")].every(n=>n.value==="")));
  await choose("moment",0);await first();
  // A deliberately late resolution must lose to a new episode, even when a
  // response body is already present and abort cannot cancel its delivery.
  for(const layer of ["observation","action","outcome","highlights"]) {
    if(layer==="action"||layer==="outcome"){await click("#next");await step(2);}
    if(layer==="outcome"){await click("#skip");await step(3);}
    await run(k=>{window.release=null;window.slow="/match/"+k;},layer);
    await click(({observation:"#reset",action:"#skip",outcome:"#next",highlights:"#summary"})[layer]);
    await until(()=>typeof window.release==="function");
    await choose("game",404);await first(404);
    await run(()=>window.release());await sleep(60);
    await first(404);
    assert(await run(()=>!document.querySelector("#panel").inert));
    await choose("game",401);await first();
  }
  for(const change of ["schema","digest","identity"]) {
    await inject("observation",change);await click("#reset");await retry();
  }
  await inject("action","command");await click("#next");await step(2);await click("#skip");await retry();
  await inject("outcome","window");await answer();await click("#next");await retry();
  await inject("highlights","post");await click("#summary");await retry();
  await click("#summary");await until(()=>!!document.querySelector(".clip .fact"));
  await inject("highlights","omit");await click("#picks");await retry();
  await click("#picks");await until(()=>!!document.querySelector(".clip button"));
  await click(".clip button");await first();
  assert(await run(()=>!document.getElementById("origin").hidden));
  const after=await run(()=>performance.timeOrigin);
  await send("Page.reload",{ignoreCache:true});
  await until(start=>performance.timeOrigin!==start&&!!document.querySelector("#practice"),after);
  await first();
  assert(await run(()=>!document.getElementById("origin").hidden));
  assert(paths.filter(p=>p.endsWith("/highlights")).length>=5);
  assert.deepEqual(failures,[]);
  console.log("CDP history, answer isolation, 4 stale layers and 8 malformed or inconsistent responses passed");
  console.log("CDP_VIEW",JSON.stringify(["challenge",...await run(()=>[innerWidth,innerHeight])]));
}

(async()=>{
  if(process.argv[4]==="challenge")return scenario(challenge,1280,900,posts);
  for(const [w,h] of [[1440,960],[390,844],[1280,900],[768,1024],[320,740]])
    await scenario(walk,w,h,[...posts,"/observation"]);
})().catch(e=>{console.error(e);process.exitCode=1;});
