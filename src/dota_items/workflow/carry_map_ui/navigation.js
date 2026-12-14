"use strict";

// Loaded only by the integrated map server. The original published maps remain independent.
window.carryMaps = (() => {
  const source = new URL(window.location.href);
  let request = 0;
  let originId = source.searchParams.get("case");
  const records = new Map();
  const contextKeys = ["waveSecond", "revealed", "world", "waveFilter"];
  function copyOrigin(url, id) {
    for (const key of contextKeys) {
      url.searchParams.delete(key);
      if (originId !== null && id === originId) {
        for (const value of source.searchParams.getAll(key)) url.searchParams.append(key, value);
      }
    }
  }
  const common = (layer, id) => {
    const url = new URL("../" + layer + "/", source);
    url.searchParams.set("case", id);
    copyOrigin(url, id);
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
    cancelSelection() {
      // Never leave an older link active during a new read, including a failed one.
      ++request;
      const panel = document.getElementById("map-links");
      if (panel) {
        panel.replaceChildren();
        panel.hidden = true;
      }
      window.carryChronology?.clear();
    },
    selectCase(id) {
      // An explicit switch commits the new case before any response. Only a
      // verified frame can supply its second and target.
      const url = new URL(window.location.href);
      this.clearForeignOrigin(url, id);
      url.searchParams.set("case", id);
      url.hash = "";
      window.history.replaceState(null, "", url);
    },
    // Older integrated scripts also call this API when following a bookmark.
    validBookmark(mark, requireTarget) {
      if (!mark || !(mark.has("second") || mark.has("target"))) return true;
      const seconds = mark.getAll("second"), targets = mark.getAll("target");
      return seconds.length === 1 && /^(0|[1-9]\d*)$/.test(seconds[0]) &&
        ((!requireTarget && !targets.length) || (targets.length === 1 && targets[0] !== ""));
    },
    clearForeignOrigin(url, id) {
      // Do not attach the previous wave's revealed state to a different case.
      if (id !== originId) originId = null;
      copyOrigin(url, id);
    },
    restored: id => originId !== null && id === originId ? source.searchParams : null,
    async wave(id, t, revealed, world, filter = null) {
      const panel = container(), ticket = ++request;
      window.carryChronology?.show("wave", id, revealed);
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
        if (filter !== null) url.searchParams.set("waveFilter", filter || "all");
        else url.searchParams.delete("waveFilter");
        link(panel, url, "查看本波 " + Math.floor(second/60) + ":" +
             String(second%60).padStart(2, "0") + " 的出刀窗口");
      } catch (error) { failure(panel, error, ticket); }
    },
    async lastHit(id, t, target, revealed = false) {
      const panel = container(), ticket = ++request;
      const back = document.getElementById("wave");
      back.href = common("wave", id).href;
      // The URL remembers the parent wave. Only this window can reveal its own targets.
      window.carryChronology?.show("window", id, revealed, t, target);
      if (revealed !== true || target == null) return;
      try {
        const row = await lookup(id);
        if (ticket !== request || !row?.targets.some(([s,c]) => s === t && c === target)) return;
        link(panel, exact("arrival", id, t, target), "核对这只兵的攻击到达时序");
      } catch (error) { failure(panel, error, ticket); }
    },
    arrival(id, t, target) {
      window.carryChronology?.show("arrival", id, true, t, target);
      document.getElementById("parent").href = exact("window", id, t, target).href;
    }
  };
})();
