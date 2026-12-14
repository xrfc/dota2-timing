"use strict";

(() => {
  const laneNames = {top: "上路", mid: "中路", bot: "下路"};
  const nearTowerDistance = 800;
  const units = new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 0});
  const byId = id => document.getElementById(id);
  const element = (tag, value) => {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    return node;
  };

  function clock(t) {
    const n = Math.abs(t);
    return (t < 0 ? "−" : "") + Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
  }

  function positionFrom(point, carry) {
    const dx = point.x - carry.x, dy = point.y - carry.y;
    const distance = Math.hypot(dx, dy);
    if (distance < 1) return "与一号位当前位置重合";
    const index = (Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) + 8) % 8;
    return ["东", "东北", "北", "西北", "西", "西南", "南", "东南"][index] + "约 " + units.format(distance);
  }

  function towerState(tower) {
    if (tower.state === "destroyed") return Number.isFinite(tower.state_observed_at)
      ? clock(tower.state_observed_at) + " 已摧毁" : "确认已毁，倒塔时刻未知";
    if (tower.state === "standing") return "仍在";
    return "存毁未知";
  }

  function towerName(tower) {
    return laneNames[tower.lane] + "一塔";
  }

  function towerReference(tower) {
    return towerName(tower) + (tower.state === "standing" ? "" : "原址") +
      "（" + towerState(tower) + "）";
  }

  function showTowers(context) {
    const heroTower = context.towers.find(tower => tower.lane === context.nearest_lane);
    const waveTower = context.towers.find(tower => tower.lane === context.wave_lane);
    const hero = "本人距最近的敌方" + towerReference(heroTower) + "约 " +
      units.format(heroTower.hero_distance) + "。";
    let wave = "当秒没有符合附近兵线口径的敌兵，兵到塔的距离未知。";
    if (waveTower) {
      const place = heroTower === waveTower ? "同一塔位" : "敌方" + towerReference(waveTower);
      wave = "附近敌兵中离敌方一塔最近的一只，距" + place + "约 " +
        units.format(waveTower.wave_distance) + "。";
    }
    byId("tower-distance").textContent = hero + wave + "距离均为游戏内直线距离。";
    for (const tower of context.towers) {
      const waveText = tower.wave_distance === null ? "附近兵线距离未知"
        : "最近的附近敌兵相距约 " + units.format(tower.wave_distance);
      const events = [];
      if (Number.isFinite(tower.last_contact_at)) events.push(clock(tower.last_contact_at) + " 己方看到塔受到伤害");
      if (Number.isFinite(tower.last_hit_hero_at)) events.push(clock(tower.last_hit_hero_at) + " 己方看到塔打中本人");
      const detail = [towerReference(tower), "本人相距约 " + units.format(tower.hero_distance), waveText, ...events];
      byId("tower-list").append(element("li", detail.join(" · ")));
    }
  }

  function describePressure(contacts, context) {
    const enemies = contacts.enemies;
    const hidden = enemies.filter(e => e.visibility === "hidden").length;
    const unknown = enemies.filter(e => e.visibility === "unknown").length;
    const dead = enemies.filter(e => e.life === "dead").length;
    const located = enemies.filter(e => e.visibility === "visible" && e.life === "alive" &&
      e.last_seen?.age_seconds === 0).length;
    const headline = [];
    if (hidden === 5) headline.push("敌方五人都在己方视野外");
    else {
      headline.push("己方当秒能定位 " + located + " 名存活敌人");
      if (hidden) headline.push(hidden + " 人未露头");
      if (dead) headline.push(dead + " 人已确认阵亡");
      if (unknown) headline.push(unknown + " 人的视野状态未知");
    }
    const distance = t => Math.min(t.hero_distance, t.wave_distance ?? Infinity);
    const nearby = context.towers.filter(t => distance(t) <= nearTowerDistance)
      .sort((a, b) => distance(a) - distance(b));
    const active = nearby.find(t => t.state === "standing") || nearby.find(t => t.state === "unknown");
    const heroTower = context.towers.find(t => t.lane === context.nearest_lane);
    const contested = hidden > 0 || unknown > 0;
    let risk;
    if (active) {
      const heroNear = active.hero_distance <= nearTowerDistance;
      const waveNear = active.wave_distance !== null && active.wave_distance <= nearTowerDistance;
      const who = heroNear && waveNear ? "本人和附近敌兵" : heroNear ? "本人" : "附近敌兵";
      const hazard = contested ? "要防塔前补兵时有人从视野外包过来。" : "补刀时还要留意塔的攻击目标。";
      risk = who + "已靠近敌方" + towerName(active) + (active.state === "unknown"
        ? "原址。若塔仍在，" : "。") + hazard;
      if (contested) risk += "往前走前先核对侧翼视野和退路。";
    } else {
      if (nearby.length) risk = "近处的敌方" + towerName(nearby[0]) + "已经被推掉。";
      else if (heroTower.state === "destroyed") risk = "距本人最近的敌方" + towerName(heroTower) +
        "已经被推掉。其余一塔原址也离本人" + (context.wave_lane ? "和附近敌兵" : "") + "超过 800。";
      else risk = "本人" + (context.wave_lane ? "和附近敌兵距三个敌方一塔原址" : "距三个敌方一塔原址") + "都超过 800。";
      if (contested) risk += "收线时仍要防敌人从视野外接近，退路是否有视野值得先看。";
      else if (located) risk += "补兵前可先看已露头敌人的位置和自己的退路。";
    }
    byId("pressure-read").parentElement.dataset.pressure =
      active && hidden === 5 && active.state === "standing" ? "exposed" : "normal";
    return headline.join("，") + "。" + risk;
  }

  function contactState(enemy) {
    if (enemy.visibility === "hidden") return "未露头";
    if (enemy.visibility === "unknown") return "视野未知";
    if (enemy.life === "dead") return "可见，已死亡";
    if (enemy.life === "unknown") return "可见，生死未知";
    return enemy.last_seen?.age_seconds === 0 ? "当秒可定位" : "可见，位置未知";
  }

  function showContacts(contacts, carry, locate) {
    const list = byId("enemy-contacts");
    contacts.enemies.forEach((enemy, index) => {
      const row = element("li"), name = element("span");
      name.className = "contact-name";
      row.dataset.hero = enemy.hero;
      row.dataset.visibility = enemy.visibility;
      const seen = enemy.last_seen, history = seen && seen.age_seconds > 0;
      if (history) {
        const button = element("button", (index + 1) + " · " + enemy.hero_label);
        button.type = "button";
        button.setAttribute("aria-label", "在地图定位" + enemy.hero_label + "最后露头处");
        button.addEventListener("click", () => locate(enemy));
        name.append(button);
      } else {
        name.textContent = enemy.hero_label;
      }
      const state = element("span");
      state.className = "contact-state";
      let record;
      if (!seen) record = "本段观察窗内无可定位的露头记录";
      else if (history) record = clock(seen.t) + "（" + seen.age_seconds + " 秒前） · " + positionFrom(seen, carry);
      else record = positionFrom(seen, carry);
      state.textContent = contactState(enemy) + " · " + record;
      row.append(name, state);
      list.append(row);
    });
    byId("contact-window").textContent = "己方视野记录 " + clock(contacts.window_start) + "–" +
      clock(contacts.t) + "。方位和直线距离均相对当前一号位。地图上的虚线圈标出最后露头处，敌人现在的位置仍未知。";
  }

  function layerToggle(controls, id, text, change) {
    const label = element("label");
    label.className = "context-layer";
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.checked = true;
    checkbox.id = id;
    checkbox.addEventListener("change", change);
    label.append(checkbox, document.createTextNode(text));
    controls.append(label);
    return checkbox;
  }

  function historicalMark(ctx, px, py, number, active) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(px, py, active ? 12 : 8, 0, 2 * Math.PI);
    ctx.fillStyle = "rgba(35, 27, 35, .8)";
    ctx.fill();
    ctx.strokeStyle = active ? "#fff5dd" : "#f6c9ab";
    ctx.lineWidth = active ? 2.5 : 1.7;
    ctx.setLineDash([3, 2]);
    ctx.stroke();
    ctx.fillStyle = "#ffe4c7";
    ctx.font = "bold 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(number, px, py);
    ctx.restore();
  }

  function towerMark(ctx, px, py, tower) {
    ctx.save();
    ctx.lineWidth = 2;
    ctx.fillStyle = "#272234";
    ctx.fillRect(px - 5, py - 5, 10, 10);
    ctx.strokeStyle = "#d9b4ee";
    if (tower.state === "unknown") ctx.setLineDash([2, 2]);
    ctx.strokeRect(px - 5, py - 5, 10, 10);
    if (tower.state === "destroyed") {
      ctx.beginPath(); ctx.moveTo(px - 4, py - 4); ctx.lineTo(px + 4, py + 4);
      ctx.moveTo(px + 4, py - 4); ctx.lineTo(px - 4, py + 4); ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.font = 'bold 11px "Microsoft YaHei", system-ui, sans-serif';
    ctx.fillStyle = "#f0d9fc";
    ctx.strokeStyle = "#28202b";
    ctx.lineWidth = 3;
    const label = laneNames[tower.lane][0] + "一";
    ctx.strokeText(label, px + 8, py + 4);
    ctx.fillText(label, px + 8, py + 4);
    ctx.restore();
  }

  window.casebookLaneContext = function casebookLaneContext(clip) {
    const contacts = clip.enemy_contacts, towers = clip.tower_context;
    if (!contacts || !towers || contacts.t !== clip.decision_key.t ||
        contacts.observer_team !== clip.decision_map.observer_team || contacts.enemies.length !== 5 ||
        towers.towers.length !== 3) throw new Error("敌方视野或一塔记录与本段决策不符。");
    const carry = clip.decision_map.points.find(p => p.kind === "self");
    let focus = null, highlight = null, historyToggle, towersToggle;
    byId("pressure-read").textContent = describePressure(contacts, towers);
    showContacts(contacts, carry, enemy => {
      if (!focus) return;
      highlight = enemy;
      historyToggle.checked = true;
      focus(carry, false);
      byId("decision-map-title").scrollIntoView({block: "start"});
    });
    showTowers(towers);
    return {
      attach({controls, draw, setFocus}) {
        focus = setFocus;
        historyToggle = layerToggle(controls, "history-toggle", "最后露头处", draw);
        towersToggle = layerToggle(controls, "towers-toggle", "敌方一塔", draw);
        const note = element("p", "虚线圈的编号对应上方敌方英雄。紫色方框标出一塔原址，叉号表示已毁，虚线方框表示存毁未知。");
        note.className = "context-caption";
        controls.after(note);
      },
      drawOverlay(ctx, {x, y}) {
        if (towersToggle?.checked !== false) {
          for (const tower of towers.towers) towerMark(ctx, x(tower), y(tower), tower);
        }
        if (historyToggle?.checked !== false) {
          contacts.enemies.forEach((enemy, index) => {
            const point = enemy.last_seen;
            if (point?.age_seconds > 0) historicalMark(ctx, x(point), y(point), index + 1, enemy === highlight);
          });
        }
      },
    };
  };
})();
