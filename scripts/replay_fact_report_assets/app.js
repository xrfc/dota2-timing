(function () {
  "use strict";
  const LIMIT = 200;
  const KIND = {level_changes: "等级", life_state_changes: "生命状态", item_changes: "装备槽位"};
  const LABEL = {
    hp: "生命值 HP", max_hp: "HP 上限", mana: "魔法值 Mana", max_mana: "Mana 上限",
    level: "等级", life_state: "生命状态", cash_balance: "现金余额", pos: "位置",
    reliable_gold: "可靠金余额", unreliable_gold: "不可靠金余额", items: "物品槽位",
    "item.name": "物品名", creeps: "兵线小兵", watchers: "监视者（灯笼）", outposts: "前哨", scan: "扫描"
  };
  const finite = value => typeof value === "number" && Number.isFinite(value);
  const number = value => finite(value) ? String(value) : "未知";
  const time = value => finite(value)
    ? `${Math.floor(value / 60).toString().padStart(2, "0")}:${Math.floor(value % 60).toString().padStart(2, "0")}`
    : "未知";
  const life = value => ({0: "存活", 1: "死亡过渡", 2: "死亡"})[value] || "未知";
  const within = (rows, start, end) => (rows || []).filter(row => finite(row.t) && row.t >= start && row.t <= end);

  function segments(points, field, interval) {
    const result = [];
    let active = [];
    for (const point of points) {
      if (!finite(point.t) || !finite(point[field])) {
        active = [];
        continue;
      }
      if (!active.length || point.t - active[active.length - 1].t > interval) {
        active = [];
        result.push(active);
      }
      active.push({t: point.t, value: point[field]});
    }
    return result;
  }

  function changes(hero, kind, start, end) {
    if (!hero) return [];
    return Object.keys(KIND).filter(key => kind === "all" || key === kind)
      .flatMap(key => within(hero[key], start, end).map(event => ({...event, kind: key})))
      .sort((a, b) => a.t - b.t || Object.keys(KIND).indexOf(a.kind) - Object.keys(KIND).indexOf(b.kind));
  }

  function slots(items) {
    if (items === null || items === undefined) return "未知";
    const entries = Object.entries(items).sort((a, b) => Number(a[0]) - Number(b[0]));
    return entries.length ? entries.map(([slot, name]) => `槽位 ${slot}：${name === null ? "物品名未知" : name}`).join("；") : "未记录物品槽位";
  }

  function slotChanges(before, after) {
    if (before === null || before === undefined || after === null || after === undefined) {
      return `${slots(before)} → ${slots(after)}`;
    }
    return [...new Set([...Object.keys(before), ...Object.keys(after)])]
      .sort((a, b) => Number(a) - Number(b))
      .filter(slot => before[slot] !== after[slot])
      .map(slot => {
        const name = values => Object.hasOwn(values, slot) ? (values[slot] === null ? "物品名未知" : values[slot]) : "未记录";
        return `槽位 ${slot}：${name(before)} → ${name(after)}`;
      }).join("；") || "未观察到槽位名称差异";
  }

  function counts(values) {
    const active = Object.entries(values || {}).filter(([, value]) => finite(value) && value > 0);
    return active.length ? active.map(([key, value]) => `${LABEL[key] || key} ${value}`).join("；") : "所列字段为 0";
  }

  function mount(document, data) {
    const byId = id => document.getElementById(id);
    const el = (tag, text, className) => {
      const node = document.createElement(tag);
      if (text !== undefined) node.textContent = text;
      if (className) node.className = className;
      return node;
    };
    const text = (id, value) => { byId(id).textContent = value; };
    const detail = (title, value) => {
      const node = el("details");
      node.append(el("summary", title), el("pre", value));
      return node;
    };
    const referenceText = refs => refs.filter(Boolean).map(ref =>
      `${ref.role} · 数据行 ${number(ref.data_row_index)} · ${time(ref.t)} · ${ref.pointer}`
    ).join("\n") || "未提供来源索引";
    const sourceNode = refs => detail("来源", referenceText(refs));
    const heroes = data.heroes || [];
    const duration = finite(data.duration) ? data.duration : 0;
    const interval = finite(data.checkpoint_seconds) && data.checkpoint_seconds > 0 ? data.checkpoint_seconds : 60;
    let start = 0, end = duration, validRange = true;
    const selectedHero = () => heroes.find(hero => String(hero.player_id) === byId("hero-select").value);

    text("identity", `录像 ${number(data.match_id)} · 补丁 ${data.patch || "未知"} · build ${number(data.game_build)} · 时长 ${time(data.duration)}（${number(data.duration)} 秒）`);
    const coverage = data.coverage || {};
    text("coverage", `逐秒 state ${number(coverage.state_rows)} / ${number(coverage.expected_rows)} 行；extras ${number(coverage.extras_rows)} / ${number(coverage.expected_rows)} 行；英雄观察 ${number(coverage.hero_observations)} 条。检查点：0 秒、每 ${interval} 秒与末秒。`);
    const diagnostics = data.diagnostics || {};
    const quality = diagnostics.quality_summary || {};
    const qualityLabel = {passed: "通过", review_required: "需复核", unknown: "未知"}[quality.status] || "未知";
    const provenance = data.provenance;
    text("quality", `完整性与质量核验：${provenance?.integrity_and_quality_verified === true ? "已由发布器核验" : "未提供已核验凭据"}。上游质量状态：${qualityLabel}；适配器诊断 ${number(quality.adapter_issue_count)} 条。覆盖数量不认证地图、视野或机制语义。`);
    const provenanceNode = byId("provenance");
    if (provenance) {
      provenanceNode.append(el("p", `来源类型：${provenance.source_kind || "未知"}`));
      const list = el("ul", undefined, "source-list");
      for (const source of [{role: "manifest", ...(provenance.manifest || {})}, ...(provenance.sources || [])]) {
        const item = el("li");
        item.append(el("strong", `${source.role}：`), el("code", source.path || "未提供路径"),
          el("p", `SHA256：${source.sha256 || "未提供"}`, "muted"));
        list.append(item);
      }
      provenanceNode.append(list, detail("生产者标识", JSON.stringify(provenance.producer || {}, null, 2)));
    } else {
      provenanceNode.append(el("p", "未提供来源清单；本页不能自行确认输入已核验。"));
    }
    byId("diagnostics").append(
      el("p", `全场缺失字段计数：${counts(diagnostics.missing_fields)}。`),
      el("p", `全场负值观察计数：${counts(diagnostics.negative_fields)}。负值按原观察保留。`),
      el("p", `extras 缺失字段计数：${counts(coverage.extras_missing_fields)}。`),
      el("p", `排除的 state 行 ${number(quality.state_excluded_rows)}；extras 行 ${number(quality.extras_excluded_rows)}；质量错误 ${number(quality.error_count)} 条。`)
    );
    for (const hero of heroes) {
      const team = hero.team === 2 ? "天辉" : hero.team === 3 ? "夜魇" : "未知阵营";
      const option = el("option", `${hero.hero || "未知英雄"} · ${team} · 观察编号 ${number(hero.player_id)}`);
      option.value = String(hero.player_id);
      byId("hero-select").append(option);
    }
    if (heroes.length) byId("hero-select").value = String(heroes[0].player_id);
    else byId("hero-select").append(el("option", "没有可显示的英雄"));
    byId("hero-select").disabled = heroes.length === 0;
    byId("time-end").value = String(duration);
    byId("time-start").max = String(duration);
    byId("time-end").max = String(duration);
    if (!byId("metric-select").value) byId("metric-select").value = "hp";
    if (!byId("event-select").value) byId("event-select").value = "all";

    function drawTrend(points) {
      const svg = byId("trend");
      svg.replaceChildren();
      const width = Math.max(280, svg.clientWidth || 900);
      const left = 72, right = width - 18;
      svg.setAttribute("viewBox", `0 0 ${width} 240`);
      const field = byId("metric-select").value;
      const groups = segments(points, field, interval);
      const known = groups.flat();
      const unknown = points.length - known.length;
      text("trend-status", `${LABEL[field] || field}：${known.length} 个有效检查点，${unknown} 个未知检查点。`);
      const svgNode = (tag, attributes, content) => {
        const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
        if (content !== undefined) node.textContent = content;
        svg.append(node);
        return node;
      };
      const title = `${LABEL[field] || field}检查点趋势，${time(start)} 至 ${time(end)}，${known.length} 个有效点，${unknown} 个未知点`;
      svg.setAttribute("aria-label", title);
      svgNode("title", {}, title);
      if (!known.length) {
        svgNode("text", {x: width / 2, y: 115, "text-anchor": "middle"}, "当前区间没有有效检查点");
        return;
      }
      const values = known.map(point => point.value);
      const low = Math.min(...values), high = Math.max(...values);
      const x = t => left + (t - start) / Math.max(1, end - start) * (right - left);
      const y = value => high === low ? 113 : 195 - (value - low) / (high - low) * 165;
      svgNode("line", {x1: left, y1: 195, x2: right, y2: 195, class: "axis"});
      svgNode("line", {x1: left, y1: 30, x2: left, y2: 195, class: "axis"});
      svgNode("text", {x: 63, y: high === low ? 117 : 35, "text-anchor": "end"}, number(high));
      if (high !== low) svgNode("text", {x: 63, y: 199, "text-anchor": "end"}, number(low));
      svgNode("text", {x: left, y: 222}, time(start));
      svgNode("text", {x: right, y: 222, "text-anchor": "end"}, time(end));
      for (const group of groups) {
        if (group.length > 1) svgNode("polyline", {class: "series", points: group.map(point => `${x(point.t)},${y(point.value)}`).join(" ")});
        for (const point of group) {
          const dot = svgNode("circle", {cx: x(point.t), cy: y(point.value), r: 3, class: "point"});
          const tooltip = document.createElementNS("http://www.w3.org/2000/svg", "title");
          tooltip.textContent = `${time(point.t)} · ${number(point.value)}`;
          dot.append(tooltip);
        }
      }
    }

    function render() {
      const hero = selectedHero();
      const points = hero && validRange ? within(hero.checkpoints, start, end) : [];
      const events = validRange ? changes(hero, byId("event-select").value, start, end) : [];
      text("hero-diagnostics", hero ? `该英雄全场缺失字段计数：${counts(hero.missing_fields)}。负值观察：${counts(hero.negative_fields)}。` : "没有可显示的英雄数据。");
      drawTrend(points);
      const checkpointBody = byId("checkpoints");
      checkpointBody.replaceChildren();
      text("checkpoint-count", `当前区间 ${points.length} 个检查点，显示前 ${Math.min(LIMIT, points.length)} 个${points.length > LIMIT ? "；请缩小时间区间查看其余记录" : ""}。未知与未记录槽位不补为空槽。`);
      for (const point of points.slice(0, LIMIT)) {
        const row = el("tr");
        for (const value of [time(point.t), `${number(point.hp)} / ${number(point.max_hp)}`, `${number(point.mana)} / ${number(point.max_mana)}`, number(point.level), life(point.life_state)]) row.append(el("td", value));
        const cash = el("td", number(point.cash_balance));
        cash.append(detail("余额构成", `可靠金：${number(point.reliable_gold)}\n不可靠金：${number(point.unreliable_gold)}\n两项均已知才显示合计；合计不是收入。`));
        const items = el("td");
        items.append(detail("查看槽位", slots(point.items)));
        const source = el("td");
        source.append(sourceNode([point.source_ref]));
        row.append(cash, items, source);
        checkpointBody.append(row);
      }
      if (!points.length) {
        const row = el("tr"), cell = el("td", "当前区间没有检查点。", "empty");
        cell.setAttribute("colspan", "8"); row.append(cell); checkpointBody.append(row);
      }
      const list = byId("events");
      list.replaceChildren();
      text("event-count", `当前筛选 ${events.length} 条变化，显示前 ${Math.min(LIMIT, events.length)} 条${events.length > LIMIT ? "；请缩小时间区间或选择变化类型查看其余记录" : ""}。`);
      for (const event of events.slice(0, LIMIT)) {
        const item = el("li"), line = el("div", undefined, "event-line");
        const convert = event.kind === "life_state_changes" ? life : number;
        const value = event.kind === "item_changes" ? slotChanges(event.from, event.to) : `${convert(event.from)} → ${convert(event.to)}`;
        line.append(el("span", `${time(event.previous_t)} → ${time(event.t)}`, "event-time"), el("span", KIND[event.kind], "event-kind"), el("span", value, "event-value"));
        item.append(line, sourceNode(event.source_refs || []));
        list.append(item);
      }
      if (!events.length) list.append(el("li", "当前筛选没有已知的相邻采样变化；这不证明区间内没有发生其他事件。", "empty"));
    }

    function applyRange() {
      const left = byId("time-start").value.trim(), right = byId("time-end").value.trim();
      const nextStart = Number(left), nextEnd = Number(right);
      validRange = left !== "" && right !== "" && Number.isInteger(nextStart) && Number.isInteger(nextEnd)
        && nextStart >= 0 && nextStart <= nextEnd && nextEnd <= duration;
      byId("range-status").className = validRange ? "" : "error";
      if (validRange) {
        start = nextStart; end = nextEnd;
        text("range-status", `当前区间：${time(start)} 至 ${time(end)}（含边界）。`);
      } else {
        text("range-status", `区间无效：请输入 0 至 ${duration} 的整数秒，起始不晚于结束；结果已清空。`);
      }
      render();
    }
    byId("apply-range").addEventListener("click", applyRange);
    byId("reset-range").addEventListener("click", () => {
      byId("time-start").value = "0"; byId("time-end").value = String(duration); applyRange();
    });
    byId("hero-select").addEventListener("change", applyRange);
    byId("metric-select").addEventListener("change", render);
    byId("event-select").addEventListener("change", render);
    for (const id of ["time-start", "time-end"]) {
      byId(id).addEventListener("keydown", event => { if (event.key === "Enter") applyRange(); });
    }
    document.defaultView?.addEventListener("resize", () => {
      const hero = selectedHero();
      drawTrend(hero && validRange ? within(hero.checkpoints, start, end) : []);
    });
    applyRange();
    return {render, applyRange};
  }

  if (typeof module !== "undefined" && module.exports) module.exports = {mount, segments, changes, slotChanges};
  if (typeof document !== "undefined") {
    try {
      mount(document, JSON.parse(document.getElementById("replay-facts-data").textContent));
    } catch (_) {
      document.getElementById("identity").textContent = "无法读取本页事实数据；请重新生成并核验报告。";
    }
  }
})();
