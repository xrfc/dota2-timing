"use strict";

(() => {
  const colors = {
    self: "#ffe291", ally: "#68dcd6", enemy: "#ff9877",
    allied_creep: "#8ae1dc", enemy_creep: "#ffb79d",
  };
  const heroes = new Set(["self", "ally", "enemy"]);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function symbol(kind) {
    const icon = el("span", "dm-symbol " + kind);
    icon.setAttribute("aria-hidden", "true");
    return icon;
  }

  function nameOf(point) {
    return point.hero_label || point.hero.replace(/^npc_dota_hero_/, "").replaceAll("_", " ");
  }

  function clock(second) {
    return Math.floor(second / 60) + ":" + String(second % 60).padStart(2, "0");
  }

  async function loadTerrain() {
    const response = await fetch("/terrain.json", {cache: "no-store"});
    if (!response.ok) throw new Error("地图标定读取失败，请重新读取本例。");
    const terrain = await response.json();
    const b = terrain.bounds;
    if (!terrain.north_up || !b || ![b.min_x, b.max_x, b.min_y, b.max_y].every(Number.isFinite)
        || b.min_x >= b.max_x || b.min_y >= b.max_y) {
      throw new Error("地图坐标范围无效，请核对试读包。");
    }
    const image = new Image();
    image.src = "/terrain.png";
    try {
      await image.decode();
    } catch {
      throw new Error("地图底图读取失败，请重新读取本例。");
    }
    return {terrain, image};
  }

  function validPoint(point, b) {
    return Object.hasOwn(colors, point.kind)
      && [point.x, point.y].every(Number.isFinite)
      && point.x >= b.min_x && point.x <= b.max_x
      && point.y >= b.min_y && point.y <= b.max_y
      && (!heroes.has(point.kind) || typeof point.hero === "string" && point.hero.length > 0);
  }

  function drawMarker(ctx, point, x, y) {
    const hero = heroes.has(point.kind);
    const radius = point.kind === "self" ? 6 : hero ? 5 : 2.5;
    ctx.beginPath();
    if (point.kind === "enemy" || point.kind === "enemy_creep") {
      ctx.moveTo(x, y - radius - 1);
      ctx.lineTo(x + radius + 1, y);
      ctx.lineTo(x, y + radius + 1);
      ctx.lineTo(x - radius - 1, y);
      ctx.closePath();
    } else if (hero) {
      ctx.arc(x, y, radius, 0, 2 * Math.PI);
    } else {
      ctx.rect(x - radius, y - radius, radius * 2, radius * 2);
    }
    ctx.fillStyle = colors[point.kind];
    ctx.strokeStyle = "#101713";
    ctx.lineWidth = hero ? 2 : 1;
    ctx.fill();
    ctx.stroke();
    if (point.kind === "self") {
      ctx.beginPath();
      ctx.arc(x, y, radius + 3, 0, 2 * Math.PI);
      ctx.strokeStyle = colors.self;
      ctx.lineWidth = 1.8;
      ctx.stroke();
    }
  }

  function drawLabel(ctx, text, x, y, width, height) {
    ctx.font = '600 12px "Microsoft YaHei", system-ui, sans-serif';
    const w = ctx.measureText(text).width + 12;
    const left = Math.max(2, Math.min(x - w / 2, width - w - 2));
    const top = y < 34 ? Math.min(y + 11, height - 22) : y - 33;
    ctx.fillStyle = "rgba(13, 24, 22, 0.94)";
    ctx.fillRect(left, top, w, 21);
    ctx.fillStyle = "#fff8e8";
    ctx.fillText(text, left + 6, top + 15);
  }

  window.renderDecisionMap = async function renderDecisionMap(clip, layers) {
    const frame = clip.decision_map;
    if (!frame || frame.t !== clip.decision_key.t || !Array.isArray(frame.points)
        || !["radiant", "dire"].includes(frame.observer_team)) {
      throw new Error("地图与当前决策秒不匹配，请核对试读包。");
    }
    const {terrain, image} = await loadTerrain();
    const b = terrain.bounds;
    const self = frame.points.find(p => p.kind === "self");
    if (!self || frame.points.filter(p => p.kind === "self").length !== 1
        || self.hero !== clip.decision_key.hero || !frame.points.every(p => validPoint(p, b))) {
      throw new Error("地图位置与当前一号位记录不一致，请核对试读包。");
    }

    const section = el("section", "detail decision-map");
    section.id = "decision-map";
    section.setAttribute("aria-labelledby", "decision-map-title");
    const head = el("header", "dm-head");
    const title = el("h2", "", "战术地图");
    title.id = "decision-map-title";
    const team = frame.observer_team === "radiant" ? "天辉" : "夜魇";
    head.append(title, el("p", "dm-moment", team + "可知视角 · " + clock(frame.t)));
    const body = el("div", "dm-body");
    const figure = el("figure", "dm-figure");
    const plot = el("div", "dm-plot");
    const canvas = el("canvas", "dm-canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", team + "在" + clock(frame.t) + "可定位的英雄与兵线单位");
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("浏览器无法绘制战术地图。");
    const controls = el("div", "dm-controls");
    const overview = el("button", "", "全图");
    const nearby = el("button", "", "一号位附近");
    for (const button of [overview, nearby]) button.type = "button";
    controls.append(overview, nearby);
    const side = el("aside", "dm-side");
    let selected = self;
    let magnified = false;
    const focusButtons = new Map();

    function draw() {
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (!width || !height) return;
      const ratio = Math.min(window.devicePixelRatio || 1, 3);
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
      const sx = p => (p.x - b.min_x) / (b.max_x - b.min_x);
      const sy = p => (b.max_y - p.y) / (b.max_y - b.min_y);
      const scale = magnified ? 3 : 1;
      const size = 1 / scale;
      const edge = v => Math.min(1 - size, Math.max(0, v - size / 2));
      const left = edge(sx(selected)), top = edge(sy(selected));
      ctx.drawImage(image, left * image.width, top * image.height,
        size * image.width, size * image.height, 0, 0, width, height);
      const x = p => (sx(p) - left) * width * scale;
      const y = p => (sy(p) - top) * height * scale;
      if (layers?.drawOverlay) {
        ctx.save();
        layers.drawOverlay(ctx, {x, y, width, height}, clip);
        ctx.restore();
      }
      // Creep positions stay visible where heroes do not overlap them.
      for (const p of frame.points.filter(p => !heroes.has(p.kind))) drawMarker(ctx, p, x(p), y(p));
      for (const p of frame.points.filter(p => heroes.has(p.kind) && p !== selected)) {
        drawMarker(ctx, p, x(p), y(p));
      }
      drawMarker(ctx, selected, x(selected), y(selected));
      const label = nameOf(selected) + (selected.kind === "self" ? " · 一号位" : "");
      drawLabel(ctx, label, x(selected), y(selected), width, height);
    }

    function setFocus(point, zoom) {
      selected = point;
      magnified = zoom;
      overview.setAttribute("aria-pressed", String(!zoom));
      nearby.setAttribute("aria-pressed", String(zoom && point === self));
      for (const [p, button] of focusButtons) {
        button.setAttribute("aria-pressed", String(p === point && zoom));
      }
      draw();
    }

    overview.addEventListener("click", () => setFocus(self, false));
    nearby.addEventListener("click", () => setFocus(self, true));

    function roster(heading, points, empty) {
      const group = el("section");
      group.append(el("h3", "", heading));
      const list = el("div", "dm-roster");
      for (const point of points) {
        const label = nameOf(point) + (point.kind === "self" ? " · 一号位" : "");
        const button = el("button");
        button.type = "button";
        button.setAttribute("aria-label", "定位" + label);
        button.append(symbol(point.kind), document.createTextNode(label));
        button.addEventListener("click", () => setFocus(point, true));
        focusButtons.set(point, button);
        list.append(button);
      }
      group.append(points.length ? list : el("p", "", empty));
      side.append(group);
    }

    roster("己方英雄", [self, ...frame.points.filter(p => p.kind === "ally")]);
    roster("当秒可见的敌方英雄", frame.points.filter(p => p.kind === "enemy"),
      "该秒没有可绘制的敌方英雄位置。");

    const legend = el("div", "dm-legend");
    for (const [kind, label] of [
      ["allied_creep", "己方兵线单位"], ["enemy_creep", "可见敌方兵线单位"],
    ]) {
      const key = el("span", "dm-key");
      key.append(symbol(kind), document.createTextNode(label));
      legend.append(key);
    }
    const units = el("section");
    units.append(el("h3", "", "兵线标记"), legend);
    side.append(units);
    plot.append(canvas);
    figure.append(plot, controls);
    const caption = el("figcaption", "dm-caption", terrain.caption);
    if (terrain.caption) figure.append(caption);
    body.append(figure, side);
    section.append(head, body);
    document.querySelector("#case .intro").after(section);
    layers?.attach?.({section, controls, side, draw, setFocus});
    setFocus(self, false);
    new ResizeObserver(draw).observe(canvas);
  };
})();
