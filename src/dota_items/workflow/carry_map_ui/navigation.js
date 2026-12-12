"use strict";

// Loaded only by the integrated map server. The original published maps remain independent.
window.carryMaps = (() => {
  const source = new URL(window.location.href);
  let request = 0;
  const records = new Map();
  const common = (layer, id) => {
    const url = new URL("../" + layer + "/", source);
    url.searchParams.set("case", id);
    if (source.searchParams.get("case") === id) {
      for (const key of ["waveSecond", "revealed", "world"]) {
        if (source.searchParams.has(key)) url.searchParams.set(key, source.searchParams.get(key));
      }
    }
    return url;
  };
  function exact(layer, id, t, target) {
    const url = common(layer, id);
    const mark = new URLSearchParams({second: String(t)});
    if (target != null) mark.set("target", String(target));
    url.hash = mark.toString();
    return url;
  }
  function container() {
    let panel = document.getElementById("map-links");
    if (!panel) {
      panel = document.createElement("nav");
      panel.id = "map-links";
      panel.setAttribute("aria-label", "同一片段的复盘地图");
      panel.setAttribute("aria-live", "polite");
      const waveResults = document.getElementById("results");
      if (waveResults) waveResults.prepend(panel);
      else document.getElementById("reveal").after(panel);
    }
    panel.replaceChildren();
    panel.hidden = true;
    return panel;
  }
  function link(panel, url, label) {
    const a = document.createElement("a");
    a.href = url.href;
    a.textContent = label;
    panel.append(a);
    panel.hidden = false;
  }
  async function lookup(id) {
    if (!records.has(id)) {
      records.set(id, fetch("links/" + encodeURIComponent(id)).then(async response => {
        if (!response.ok) throw Error("无法核对关联地图");
        return response.json();
      }).catch(error => { records.delete(id); throw error; }));
    }
    return records.get(id);
  }
  function failure(panel, error, ticket) {
    if (ticket === request) {
      panel.textContent = error.message;
      panel.hidden = false;
    }
  }
  return {
    asset: path => "." + path,
    validBookmark(mark, requireTarget) {
      if (!mark || !(mark.has("second") || mark.has("target"))) return true;
      const seconds = mark.getAll("second"), targets = mark.getAll("target");
      return seconds.length === 1 && /^(0|[1-9]\d*)$/.test(seconds[0]) &&
        ((!requireTarget && !targets.length) || (targets.length === 1 && targets[0] !== ""));
    },
    clearForeignOrigin(url, id) {
      if (source.searchParams.get("case") !== id) {
        for (const key of ["waveSecond", "revealed", "world"]) url.searchParams.delete(key);
      }
    },
    restored: id => source.searchParams.get("case") === id ? source.searchParams : null,
    async wave(id, t, revealed, world) {
      const panel = container(), ticket = ++request;
      if (!revealed) return;
      try {
        const row = await lookup(id);
        if (!row || ticket !== request) return;
        const [second, target] = row.preferred ?? [row.entry, null];
        const url = exact("window", id, second, target);
        url.searchParams.set("waveSecond", String(t));
        url.searchParams.set("revealed", "1");
        if (world) url.searchParams.set("world", "1");
        else url.searchParams.delete("world");
        link(panel, url, "查看本波 " + Math.floor(second/60) + ":" +
             String(second%60).padStart(2, "0") + " 的出刀窗口");
      } catch (error) { failure(panel, error, ticket); }
    },
    async lastHit(id, t, target, revealed = false) {
      const panel = container(), ticket = ++request;
      const back = document.getElementById("wave");
      back.href = common("wave", id).href;
      // The URL remembers the parent wave. Only this window can reveal its own targets.
      if (revealed !== true || target == null) return;
      try {
        const row = await lookup(id);
        if (ticket !== request || !row?.targets.some(([s,c]) => s === t && c === target)) return;
        link(panel, exact("arrival", id, t, target), "核对这只兵的攻击到达时序");
      } catch (error) { failure(panel, error, ticket); }
    },
    arrival(id, t, target) {
      document.getElementById("parent").href = exact("window", id, t, target).href;
    }
  };
})();
