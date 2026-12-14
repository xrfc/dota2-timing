"use strict";

// Optional on the local four-book server. Do not carry filters, world view or
// reveal state to a different decision, even when its case key happens to match.
window.carryChronology = (() => {
  const clock = t => Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
  const validCase = id => typeof id === "string" && /^\d+-[23]-\d+$/.test(id);
  const validTarget = id => typeof id === "string" && /^\d+-\d+$/.test(id);
  let generation = 0, active = null;

  function clear() {
    ++generation;
    active = null;
    const root = document.getElementById("chronology-links");
    if (root) {
      root.hidden = true;
      root.replaceChildren();
    }
  }

  function panel(layer) {
    let root = document.getElementById("chronology-links");
    if (!root) {
      root = document.createElement("nav");
      root.id = "chronology-links";
      root.tabIndex = -1;
      root.setAttribute("aria-label", "整波与八秒判断的对应关系");
      root.setAttribute("aria-live", "polite");
      if (layer === "arrival") document.querySelector("#clip .case-title").after(root);
      else if (layer === "window") document.getElementById("result").before(root);
      else document.getElementById("results").prepend(root);
    }
    root.hidden = false;
    return root;
  }

  function element(tag, content) {
    const item = document.createElement(tag);
    item.textContent = content;
    return item;
  }

  function link(layer, id, label, second, target) {
    const a = element("a", label);
    const url = new URL("../" + layer + "/", window.location.href);
    url.searchParams.set("case", id);
    if (layer === "window") url.hash = new URLSearchParams({second, target}).toString();
    a.href = url.href;
    return a;
  }

  function linksFor(source, context, rows) {
    const {id, layer, second} = source, links = [];
    for (const row of rows) {
      const t = row.second, label = clock(t);
      if (!validCase(row.case) || !Number.isInteger(t) || t < 0 || t >= 600 ||
          row.case !== id.slice(0, id.lastIndexOf("-") + 1) + t) throw Error();
      if (layer === "window" || layer === "arrival") {
        if (t !== second || row.relation !== "same_target" ||
            typeof row.tick_verified !== "boolean" || (layer === "arrival" && !row.tick_verified)) throw Error();
        const tick = row.tick_verified ? " · 决策时刻已核对" : "";
        links.push(link("single", row.case, label + " 同兵的八秒判断" + tick));
        continue;
      }
      const same = row.relation === "same_anchor";
      if (same ? row.case !== id || row.window_target != null :
          row.relation !== "in_access_window" || (layer === "single" && !context)) throw Error();
      if (layer === "single") {
        const title = same ? "同秒的整波判断" : "交汇前的整波判断（事后关联）";
        links.push(link("wave", row.case, label + " " + title));
      } else {
        const title = same ? "同秒的八秒判断" : "交汇观察窗内的八秒判断";
        links.push(link("single", row.case, label + " " + title));
      }
      if (row.window_target != null) {
        const sample = layer === "wave" ? t : row.window_second;
        if (!validTarget(row.window_target) || !Number.isInteger(sample) ||
            (layer === "single" && String(sample) !== id.split("-")[2])) throw Error();
        links.push(link("window", layer === "wave" ? id : row.case,
          clock(sample) + " 同秒同兵的出刀窗口", sample, row.window_target));
      }
    }
    return links;
  }

  async function load(source, context, trigger = null) {
    const {layer, id, second, target} = source;
    const root = panel(layer), ticket = ++generation;
    if (trigger && document.activeElement === trigger) root.focus({preventScroll:true});
    root.replaceChildren(element("p", "正在核对对应的判断…"));
    const sample = layer === "window" || layer === "arrival";
    const path = (context ? "chronology-context/" : "chronology/") + encodeURIComponent(id) +
      (sample ? "/" + second + "/" + encodeURIComponent(target) : "");
    try {
      const response = await fetch(path, {cache:"no-store", credentials:"same-origin"});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (ticket !== generation) return;
      if (data.layer !== layer || data.id !== id || !Array.isArray(data.rows) ||
          (sample && (data.second !== second || data.target !== target))) throw Error();
      const links = linksFor(source, context, data.rows);
      const empty = sample ? "未核对到同兵的八秒判断。" :
        layer === "single" && !context ? "未核对到同秒的整波判断。" : "未核对到对应案例。";
      if (!links.length) links.push(element("p", empty));
      if (layer === "single" && !context) {
        const button = element("button", "查看事后关联的交汇和出刀窗口");
        button.type = "button";
        button.id = "chronology-context";
        button.onclick = () => {
          if (ticket === generation) load(source, true, button);
        };
        links.push(button);
      }
      if (data.rows.some(r => r.window_target)) {
        links.unshift(element("p", "事后复盘 · 出刀窗口按正补计数筛选，未必覆盖后八秒。进入后需另看实况。"));
      } else if (context && data.rows.length) {
        links.push(element("p", data.rows.some(r => r.relation === "in_access_window")
          ? "只核对到整波，未找到同秒同兵的出刀窗口。"
          : "未核对到交汇观察窗内的对应案例。"));
      }
      root.replaceChildren(...links);
    } catch {
      if (ticket !== generation) return;
      const retry = element("button", "重试");
      retry.type = "button";
      retry.onclick = () => { if (ticket === generation) load(source, context, retry); };
      root.replaceChildren(element("p", "关联资料无法核对。"), retry);
    }
  }

  return {clear, show(layer, id, revealed, second = null, target = null) {
    const sample = layer === "window" || layer === "arrival";
    if (revealed !== true || !validCase(id) || !["single", "wave", "arrival", "window"].includes(layer) ||
        (sample && (!Number.isInteger(second) || second < 0 || second >= 600 || !validTarget(target)))) {
      clear();
      return;
    }
    const key = JSON.stringify([layer, id, second, target]);
    if (key === active) return;
    clear();
    active = key;
    return load({layer, id, second, target}, false);
  }};
})();
