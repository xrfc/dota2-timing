"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const {check,digest,validate,catalog} = DecisionRecords;
  const {el,time,showPoint,motion,action,outcome} = DecisionPanels;
  const tab = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,"0")).join("");
  const stages = ["observation","action","outcome"];
  const choices = ["继续在线","向野区移动","提前后撤","支援","暂时观察","其他","无法判断"];
  let items = [], revision = 0, current = null, pending = null;

  function controls() {
    const index = stages.indexOf(current.stage);
    document.querySelectorAll(".steps li").forEach((li,i) => {
      li.classList.toggle("done",i < index);
      if (i === index) li.setAttribute("aria-current","step");
      else li.removeAttribute("aria-current");
    });
    $("choice").hidden = index !== 0;
    $("choice").disabled = false;
    $("skip").hidden = index !== 0 || !current.choice;
    $("skip").disabled = false;
    $("answer").hidden = index === 0;
    if (index === 0) {
      for (const btn of $("options").children)
        btn.setAttribute("aria-pressed",String(btn.textContent === current.choice));
    } else {
      $("options").replaceChildren();
      if (index === 1) {
        $("answer").replaceChildren(el("strong",current.choice ? "你的选择 · "+current.choice : "已跳过选择"),
          motion(current.action.positions));
      }
    }
    $("advance-text").textContent = [
      current.choice ? "确认选择，看实际操作" : "跳过判断，看实际操作",
      "揭晓后续结果",current.item.number === items.length ? "回到第一个片段" : "查看下个片段"
    ][index];
    $("hint").textContent = [
      "选择只在本页保留。哪些信息会让你改变主意？",
      "先想想可能的代价，再核对各时间窗。",
      "回看时，先分清当时的依据和后来的结果。"
    ][index];
    $("advance").disabled = false;
    $(index ? "after-controls" : "before-controls").append($("controls"));
  }

  function clearScene() {
    pending?.abort();
    pending = current = null;
    revision++;
    $("scene").hidden = true;
    for (const id of ["evidence","conditions"]) $(id).open = false;
    for (const id of ["revealed","options","answer","trace","markers","map-description","question",
      "facts","uncertain","view","time","hero","hp","mana","hits","hint","advance-text","readiness",
      "premises","fault-text"]) $(id).replaceChildren();
    $("before-controls").append($("controls"));
    $("reset").disabled = $("advance").disabled = $("choice").disabled = true;
    $("neutral-label").hidden = $("skip").hidden = $("answer").hidden = $("fault").hidden = true;
    $("retry").onclick = null;
    $("loading").hidden = false;
    $("retry").textContent = "重试";
    for (const li of document.querySelectorAll(".steps li")) {
      li.removeAttribute("aria-current");
      li.removeAttribute("class");
    }
    for (const btn of $("clips").children) btn.removeAttribute("aria-current");
  }

  function fail(text,callback,label = "重试") {
    $("loading").hidden = true;
    $("fault-text").textContent = text;
    $("fault").hidden = false;
    $("retry").textContent = label;
    $("retry").onclick = callback;
    $("retry").focus({preventScroll:true});
    $("fault").scrollIntoView({block:"nearest"});
  }

  function select(item,mode) {
    clearScene();
    const url = "/?case="+item.selection_id;
    if (mode === "push" && location.search !== url.slice(1)) history.pushState(null,"",url);
    else history.replaceState(null,"",url);
    $("clips").children[item.number-1].setAttribute("aria-current","true");
    $("clips").scrollIntoView({block:"nearest"});
    loadStage("observation",item);
  }

  function fromURL() {
    if (!items.length) return;
    const selected = location.search ? items.find(s => location.search === "?case="+s.selection_id) : items[0];
    if (!selected || location.hash) {
      clearScene();
      fail("书签与当前目录不符。",() => select(items[0],"replace"),"回到首个片段");
    } else select(selected,"replace");
  }

  function reveal(data,item,answer) {
    if (data.stage === "observation") {
      showPoint(data);
      current = {item,point:data,choice:null};
      $("options").replaceChildren(...choices.map(label => {
        const button = el("button",label);
        button.type = "button";
        button.addEventListener("click",() => {
          if (pending || current?.point !== data || current.stage !== "observation") return;
          current.choice = label;
          controls();
        });
        return button;
      }));
      return;
    }
    const node = data.stage === "action" ? action(data,current.point) :
      outcome(data,current.point,current.action,current.choice);
    node.tabIndex = -1;
    node.setAttribute("aria-label",node.querySelector("h2").textContent);
    if (data.stage === "action") {
      current.action = data;
      current.choice = answer;
    }
    $("revealed").append(node);
  }

  async function loadStage(stage,item,answer = null) {
    const start = stage === "observation";
    if (pending || !start && (!current || current.item !== item ||
        stages.indexOf(stage) !== stages.indexOf(current.stage)+1)) return;
    const epoch = revision, controller = new AbortController();
    pending = controller;
    $("advance").disabled = $("choice").disabled = $("skip").disabled = true;
    $("fault").hidden = true;
    $("retry").onclick = null;
    const payload = {tab,revision:epoch,number:item.number,selection_id:item.selection_id};
    if (!start) Object.assign(payload,{case_id:current.point.case_id,ticket:current.ticket});
    let restart = false;
    try {
      const res = await fetch("/"+stage,{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),
        cache:"no-store",redirect:"error",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(10000)])
      });
      if (epoch !== revision) return;
      restart = !start && (res.ok || res.status === 409);
      check(res.ok);
      const data = await res.json();
      if (epoch !== revision) return;
      const ticket = res.headers.get("X-Review-Ticket");
      check(stage === "outcome" ? ticket === null : digest(ticket));
      validate(data,stage,item,current?.point,current?.action);
      reveal(data,item,answer);
      current.ticket = ticket;
      current.stage = stage;
      controls();
      $("scene").hidden = false;
      if (!start) {
        const node = stage === "action" ? $("answer") : $("revealed").lastElementChild;
        node.focus({preventScroll:true});
        node.scrollIntoView({block:"start"});
      }
    } catch {
      if (epoch !== revision) return;
      const text = start ? "无法核对这个片段的观察。" : "当前记录无法核对，已保留此前内容。";
      // A successful but malformed response may already have consumed the single-use ticket.
      if (start || restart) fail(text,() => select(item,"replace"),start ? "重试" : "重新盲看");
      else fail(text,() => loadStage(stage,item,answer));
    } finally {
      if (epoch === revision) {
        pending = null;
        $("loading").hidden = true;
        $("reset").disabled = false;
      }
    }
  }

  async function start() {
    clearScene();
    const epoch = revision;
    try {
      const res = await fetch("/catalog.json",{cache:"no-store",redirect:"error",signal:AbortSignal.timeout(10000)});
      check(res.ok);
      const data = await res.json();
      if (epoch !== revision) return;
      items = catalog(data);
      $("clips").replaceChildren(...items.map(item => {
        const button = el("button",time(item.second));
        button.type = "button";
        button.value = String(item.number);
        button.setAttribute("aria-label","合成对局 "+item.match_id+" · "+time(item.second));
        button.addEventListener("click",() => select(item,"push"));
        return button;
      }));
      fromURL();
    } catch {
      if (epoch === revision) fail("无法读取合成片段目录。",start);
    }
  }

  $("advance").addEventListener("click",() => {
    if (!current || pending) return;
    if (current.stage === "outcome") select(items[current.item.number%items.length],"push");
    else loadStage(current.stage === "action" ? "outcome" : "action",current.item,current.choice);
  });
  $("skip").addEventListener("click",() => {
    if (current?.stage === "observation") loadStage("action",current.item);
  });
  $("reset").addEventListener("click",fromURL);
  history.scrollRestoration = "manual";
  window.addEventListener("popstate",fromURL);
  window.addEventListener("pagehide",clearScene);
  window.addEventListener("pageshow",e => { if (e.persisted) location.reload(); });
  start();
})();
