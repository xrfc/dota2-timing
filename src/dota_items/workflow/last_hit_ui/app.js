"use strict";
const el = id => document.getElementById(id);
const finite = Number.isFinite;
const placed = p => p && finite(p.x) && finite(p.y);
const rounded = n => finite(n) ? String(Math.round(n)) : "未知";
const xy = p => placed(p) ? "（" + rounded(p.x) + "，" + rounded(p.y) + "）" : "坐标未知";
const clock = t => finite(t) ? Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0") : "未知";
const teamName = team => ({2:"天辉", 3:"夜魇"})[team] || "阵营未知";
const creepTypes = {melee:"近战兵", ranged:"远程兵", flagbearer:"旗兵", siege:"攻城车"};
// Tier-one building origins, in the same 7.42a workshop mapdata.json used for the terrain.
const tierOne = {
  2:[{lane:"下路",x:4860,y:-6379},{lane:"上路",x:-6336,y:1856},{lane:"中路",x:-1234,y:-1232}],
  3:[{lane:"上路",x:-5275,y:6036},{lane:"中路",x:832,y:848},{lane:"下路",x:6269,y:-2240}]
};
const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
function nearestTower(team, p) {
  if (!placed(p)) return null;
  return tierOne[5-team]?.reduce((best, tower) => distance(p,tower) < distance(p,best) ? tower : best);
}
function stepText(n) { return n > 0 && n < 1 ? "不足 1" : rounded(n); }
function damageText(n) { return finite(n) ? String(Math.round(n*10)/10) : "未知"; }
let catalog, terrain, background, before, after, overview;
let handledAddress, loadingId;
let active = 0, epoch = 0, secondIndex = 0, selectedId = "", world = false, revealing = false;
function unitName(id) { return catalog.hero_names?.[id] || id || "身份未知"; }
function creepName(u) {
  return creepTypes[u.kind] || Object.entries(creepTypes).find(([key]) => u.name?.includes(key))?.[1] || "线兵";
}
function node(tag, text) {
  const n = document.createElement(tag);
  n.textContent = text;
  return n;
}
function choice(value, text) {
  const o = node("option", text);
  o.value = String(value);
  return o;
}
function table(id, rows) {
  el(id).replaceChildren(...rows.flatMap(([key, value]) => [node("dt", key), node("dd", value)]));
}
function notice(text = "") {
  el("notice").textContent = text;
  el("notice").hidden = !text;
}
async function read(path) {
  const res = await fetch(window.carryMaps?.asset(path) ?? path);
  if (!res.ok) throw Error("读取失败（" + res.status + "）");
  return res.json();
}
function contact(enemy, t) {
  if (enemy.status === "visible" && placed(enemy)) return {p:enemy, live:true, age:0};
  if (placed(enemy.last) && finite(enemy.last.t) && enemy.last.t <= t)
    return {p:enemy.last, live:false, age:t - enemy.last.t};
  return null;
}
function contactText(enemy, seen) {
  if (seen?.live) return "当前可见 " + xy(seen.p);
  const status = enemy.status === "hidden" ? "当前视野外" :
    enemy.status === "unlocated" || enemy.status === "visible" ? "标记可见，缺少当前定位" : "可见性未知";
  const last = seen ? "最后 " + clock(seen.p.t) + " · " + seen.age + " 秒前 " + xy(seen.p) : "最后位置未知";
  return status + " · " + last;
}
function view() {
  const frame = before.seconds[secondIndex];
  return {frame, target:frame.targets.find(u => String(u.id) === selectedId)};
}
function bounds(frame, target) {
  const b = terrain.bounds;
  const home = placed(frame.actor) ? frame.actor : placed(target) ? target : frame.creeps.find(placed);
  if (world || !home) return [b.min_x, b.max_x, b.min_y, b.max_y];
  // Keep distant last sightings on the full map so the selected lane remains readable.
  const near = p => placed(p) && Math.hypot(p.x - home.x, p.y - home.y) <= 1200;
  const points = [home, target, ...frame.creeps.filter(near), ...[frame.ally].filter(near),
    ...frame.enemies.map(e => contact(e, frame.t)?.p).filter(near)].filter(placed);
  const xs = points.map(p => p.x), ys = points.map(p => p.y);
  if (placed(frame.actor) && finite(frame.actor.range)) {
    xs.push(home.x - frame.actor.range, home.x + frame.actor.range);
    ys.push(home.y - frame.actor.range, home.y + frame.actor.range);
  }
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const w = Math.max(450, (Math.max(...xs) - Math.min(...xs)) / 2 + 100);
  const h = Math.max(370, (Math.max(...ys) - Math.min(...ys)) / 2 + 100);
  return [cx - w, cx + w, cy - h, cy + h];
}
function draw() {
  if (!before || el("clip").hidden) return;
  const {frame, target} = view(), canvas = el("map"), ctx = canvas.getContext("2d");
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!ctx || !w || !h) return;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const [x0,x1,y0,y1] = bounds(frame, target), b = terrain.bounds;
  const s = Math.min(w / (x1 - x0), h / (y1 - y0));
  const px = x => w / 2 + (x - (x0 + x1) / 2) * s;
  const py = y => h / 2 - (y - (y0 + y1) / 2) * s;
  ctx.fillStyle = "#18271f"; ctx.fillRect(0,0,w,h);
  ctx.drawImage(background, px(b.min_x), py(b.max_y), (b.max_x - b.min_x) * s, (b.max_y - b.min_y) * s);
  ctx.fillStyle = "rgba(12,19,16,.16)"; ctx.fillRect(0,0,w,h);
  const gold="#ffdf9c", mint="#95e2ac", blue="#85e5ed", red="#ffad9d";
  function ring(p, r, color, fill, dashed = false) {
    ctx.strokeStyle = color; ctx.lineWidth = 1.7; ctx.setLineDash(dashed ? [4,3] : []);
    ctx.beginPath(); ctx.arc(px(p.x),py(p.y),r,0,Math.PI * 2);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    ctx.stroke(); ctx.setLineDash([]);
  }
  function mark(p, verts, color) {
    ctx.beginPath(); verts.forEach(([dx,dy], i) => i ? ctx.lineTo(px(p.x)+dx,py(p.y)+dy) : ctx.moveTo(px(p.x)+dx,py(p.y)+dy));
    ctx.closePath(); ctx.fillStyle = color; ctx.fill(); ctx.strokeStyle = "#132017"; ctx.lineWidth = 1.5; ctx.stroke();
  }
  const labels = [];
  function label(p, text, color) {
    if (!placed(p)) return;
    const x = px(p.x), y = py(p.y);
    if (x < 0 || x > w || y < 0 || y > h) return;
    ctx.font = '600 12px "Microsoft YaHei", sans-serif';
    const tw = ctx.measureText(text).width + 8;
    const left = Math.min(Math.max(x - tw/2, 1), w - tw - 1);
    for (const dy of [-25,10,-43,28,-61]) {
      const top = y + dy;
      if (top < 0 || top + 17 > h || labels.some(r => left < r[0]+r[2] && left+tw > r[0] && top < r[1]+17 && top+17 > r[1])) continue;
      ctx.fillStyle = "#132019ee"; ctx.fillRect(left,top,tw,17);
      ctx.fillStyle = color; ctx.fillText(text,left+4,top+13); labels.push([left,top,tw]); return;
    }
  }
  if (placed(frame.actor) && finite(frame.actor.range) && frame.actor.range > 0)
    ring(frame.actor, frame.actor.range * s, gold, "#ffe19b12", true);
  const low = new Set(frame.targets.map(u => u.id));
  for (const u of frame.creeps.filter(placed)) {
    const x = px(u.x), y = py(u.y), isEnemy = u.team !== before.team;
    ctx.fillStyle = isEnemy ? red : mint; ctx.fillRect(x-3,y-3,6,6);
    if (low.has(u.id)) ring(u,5,red);
  }
  if (placed(target) && placed(target.point) && placed(frame.actor) && finite(target.step) && target.step > 0) {
    const p = target.point;
    ctx.strokeStyle = gold; ctx.lineWidth = 2; ctx.setLineDash([4,3]); ctx.beginPath();
    ctx.moveTo(px(frame.actor.x), py(frame.actor.y)); ctx.lineTo(px(p.x),py(p.y)); ctx.stroke(); ctx.setLineDash([]);
    ctx.beginPath(); ctx.moveTo(px(p.x)-4,py(p.y)-4); ctx.lineTo(px(p.x)+4,py(p.y)+4);
    ctx.moveTo(px(p.x)-4,py(p.y)+4); ctx.lineTo(px(p.x)+4,py(p.y)-4); ctx.stroke();
  }
  const tower = nearestTower(before.team, placed(target?.point) ? target.point : frame.actor);
  if (tower) {
    const x = px(tower.x), y = py(tower.y);
    ctx.strokeStyle = "#f6b8a2"; ctx.lineWidth = 2; ctx.strokeRect(x-5,y-5,10,10);
  }
  const others = (frame.allies || []).filter(u => placed(u) && u.id !== frame.ally?.id);
  for (const u of others) mark(u,[[0,-4],[4,0],[0,4],[-4,0]],mint);
  const sightings = frame.enemies.map(enemy => ({enemy, seen:contact(enemy, frame.t)})).filter(row => row.seen);
  for (const {enemy, seen} of sightings) {
    if (placed(enemy.previous) && enemy.previous.t + 1 === enemy.last?.t && enemy.last.t <= frame.t) {
      ctx.strokeStyle = red; ctx.lineWidth = 1.5; ctx.beginPath();
      ctx.moveTo(px(enemy.previous.x),py(enemy.previous.y)); ctx.lineTo(px(seen.p.x),py(seen.p.y)); ctx.stroke();
    }
    if (seen.live) mark(seen.p, [[0,-7],[7,5],[-7,5]], red);
    else ring(seen.p, 6, red, null, true);
  }
  if (placed(frame.ally)) mark(frame.ally, [[0,-7],[7,0],[0,7],[-7,0]], blue);
  if (placed(frame.actor)) ring(frame.actor,5.5,"#322c1f",gold);
  if (placed(target)) {
    ring(target,8,gold);
    label(target, creepName(target) + " · " + rounded(target.hp) + " 血",gold);
  }
  label(frame.actor,unitName(before.actor),gold);
  if (frame.ally) label(frame.ally,unitName(frame.ally.id),blue);
  for (const {enemy, seen} of sightings)
    label(seen.p,unitName(enemy.id) + (seen.live ? "" : " · " + seen.age + " 秒前"),red);
  label(tower,"敌方" + (tower?.lane || "") + "一塔原址",red);
  if (!frame.ally) for (const u of others) label(u,unitName(u.id),mint);
}
function hpBand(band) {
  return ({within_low:"目标血量不高于参考下界", within_roll:"目标血量在参考上下界之间", above_high:"目标血量高于参考上界"})[band] || "缺少可比较的伤害参照";
}
function renderRisk(frame, target) {
  const risk = target?.risk, ally = frame.ally;
  const supp = ally ? unitName(ally.id) + " " + xy(ally) : "当秒缺少可唯一识别的同路代理";
  const rows = [["辅助站位", supp]];
  function comparison(r) { return rounded(r.origin) + " → " + rounded(r.at_point) + " 单位"; }
  const refTower = nearestTower(before.team, placed(target?.point) ? target.point : frame.actor);
  if (refTower && placed(frame.actor)) {
    const start = rounded(distance(frame.actor,refTower));
    const end = placed(target?.point) ? rounded(distance(target.point,refTower)) : "未知";
    rows.push(["敌方" + refTower.lane + "一塔原址", start + " → " + end + " 单位"]);
  }
  if (risk?.ally) rows.push(["到辅助的距离", comparison(risk.ally)]);
  for (const e of risk?.enemies || []) {
    const ref = e.kind === "visible" ? "当前可见" : rounded(e.age) + " 秒前的位置";
    rows.push([unitName(e.id), ref + " · " + comparison(e)]);
  }
  if (risk) rows.push(["当秒无法定位的敌人", rounded(risk.unseen) + " 名"]);
  if (!risk) rows.push(["试算站位", "缺少目标兵或位置参照"]);
  table("risk", rows);
}
function verdict(frame, target) {
  if (!frame.observed) return "这一秒缺少录像中的可见观察";
  if (!placed(frame.actor)) return "缺少一号位的当秒位置，无法核对周边低血兵";
  if (!target) return "当秒没有观察到符合低血筛选的周边可见敌兵";
  const geometry = target.status === "in_range" ? "原地够得着" :
    target.status === "step" ? "需先前移 " + stepText(target.step) + " 单位进入参考射程" : "出刀距离缺证";
  if (target.hp_band === "within_low" && target.status === "in_range")
    return "原地有一刀可试，当前血量不高于参考伤害下界";
  if (target.hp_band === "within_low") return "当前血量不高于参考伤害下界，" + geometry;
  if (target.hp_band === "within_roll") return geometry + "，血量介于参考上下界之间，还要看伤害浮动";
  if (target.hp_band === "above_high") return geometry + "，但这一拍的血量还高于参考伤害上界";
  return geometry + "，伤害证据不足";
}
function renderWindow(t) {
  const showEntry = after || t >= before.entry;
  el("heading").textContent = unitName(before.actor) + (showEntry ? "接线" : " · 出刀观察窗");
  el("window").textContent = (showEntry ? "接线 " + clock(before.entry) + "　·　" : "") +
    "采样 " + clock(before.start) + "–" + clock(before.end);
}
function render() {
  const {frame, target} = view();
  renderWindow(frame.t);
  el("clock").textContent = clock(frame.t);
  el("time").value = secondIndex;
  el("time").setAttribute("aria-valuetext", clock(frame.t));
  el("back").disabled = secondIndex === 0;
  el("forward").disabled = secondIndex === before.seconds.length - 1;
  el("target-id").textContent = target ? "兵 " + target.id : "";
  el("verdict").textContent = verdict(frame, target);
  const damage = target?.damage || frame.actor?.damage;
  const rows = [["基础攻击距离", rounded(frame.actor?.range) + " 单位"]];
  if (target) rows.push(["目标血量", rounded(target.hp) + " / " + rounded(target.max_hp)],
    ["当前兵距", rounded(target.distance) + " 单位"],["还需前移", stepText(target.step) + " 单位"],
    ["对该兵的伤害参照", finite(damage?.low) && finite(damage?.high) ? damageText(damage.low) + "–" + damageText(damage.high) : "未知"],
    ["血量对照", hpBand(target.hp_band)]);
  if (target && damage?.basis === "armor_reference")
    rows.push(["伤害依据", "白字 " + rounded(damage.white_min) + "–" + rounded(damage.white_max) +
      "，额外 " + rounded(damage.bonus) + "，打兵加成 " + rounded(damage.quell) + "，兵护甲 " + damage.armor]);
  if (target && damage?.observed)
    rows.push(["近 30 秒同兵种实收", rounded(damage.observed.low) + "–" + rounded(damage.observed.high) +
      "（" + rounded(damage.observed.n) + " 条）"]);
  table("swing", rows);
  el("basis").textContent = "射程按中心距计算。血量贴近区间端点约 1 点时，要留出取整余量。低血兵指周边可见敌方线兵中，血量不超过上限 25% 或不高于已知参考伤害上界的兵。";
  renderRisk(frame, target);
  el("vision-t").textContent = "己方视野 · " + clock(frame.t);
  el("enemies").replaceChildren(...frame.enemies.map(e => {
    const item = node("li", ""), seen = contact(e,frame.t);
    item.className = seen?.live ? "live" : "";
    item.append(node("b",unitName(e.id)),node("span",contactText(e,seen)));
    return item;
  }));
  if (frame.enemies.length < 5) {
    el("enemies").append(node("li","另有 " + (5 - frame.enemies.length) + " 名敌人缺少当秒视野记录"));
  }
  if (after) renderActual();
  draw();
}
function updateLink() {
  const {frame,target} = view(), dest = new URL(window.location.href);
  window.carryMaps?.clearForeignOrigin(dest, before.id);
  dest.searchParams.set("case",before.id);
  const mark = new URLSearchParams({second:String(frame.t)});
  if (target) mark.set("target",String(target.id));
  dest.hash = mark.toString();
  window.history.replaceState(null,"",dest);
  handledAddress = window.location.href;
  window.carryMaps?.lastHit(before.id, frame.t, target?.id, Boolean(after));
}
function setSecond(index) {
  secondIndex = Math.max(0, Math.min(before.seconds.length-1,index));
  const targets = before.seconds[secondIndex].targets;
  if (!targets.some(u => String(u.id) === selectedId)) selectedId = targets.length ? String(targets[0].id) : "";
  const choices = targets.map(u => choice(u.id,creepName(u) + " · " + rounded(u.hp) + "/" + rounded(u.max_hp) + " 血 · " + u.id));
  el("target").replaceChildren(...(choices.length ? choices : [choice("", "当秒无可选低血兵")]));
  el("target").disabled = !choices.length;
  el("target").value = selectedId;
  updateLink(); render();
}
function renderActual() {
  // reveal() has already paired the ordered samples with the decision window.
  const {frame, target} = view(), observed = after.seconds[secondIndex], previous = after.seconds[secondIndex-1];
  el("actual-heading").textContent = "实况 · " + clock(frame.t);
  const rows = [["整窗补刀增量",rounded(after.last_hits)], ["整窗打兵伤害日志", rounded(after.damage_events) + " 条"],
    ["采样时补刀计数", rounded(observed.lh)]];
  if (target) {
    const hp = observed?.creeps?.find(u => u.id === target.id)?.hp;
    rows.push(["选中兵录像血量",rounded(hp)],["原波身份", after.cohort_ids?.includes(target.id) ? "原波已核对的敌兵" : "未在原波已核对清单中"]);
  }
  if (!previous) {
    rows.push(["窗口起点","首帧是比较基准，此前收到的伤害日志不计入本窗。"]);
  } else {
    const complete = previous.observed && observed.observed;
    const advanced = complete ? observed.attack_clock_advanced : null;
    const hits = (observed.damage || []).map(d => creepName({name:d.target}) + " · " + rounded(d.value) +
      " 伤害 · " + (d.inflictor ? "来源 " + d.inflictor : "未注明来源"));
    rows.push(["比较区间",clock(previous.t) + " 采样后至 " + clock(frame.t) + " 采样前"],
      ["两帧补刀增量",complete ? rounded(observed.delta) : "未知"],
      ["最近攻击时间",advanced === true ? "有推进" : advanced === false ? "未推进" : "未知"],
      ["期间收到的打兵日志",hits.join("；") || (complete ? "未见对应记录" : "采样缺失，无法核对")]);
  }
  table("actual", rows);
  el("actual-note").textContent = "攻击时间推进不指明目标。伤害日志只指向兵种，未注明来源也不能认定是普攻。整窗补刀增量为零不能说明没有出刀机会。";
}
function seekBookmark(data, requested) {
  const seconds = requested?.getAll("second") ?? [], targets = requested?.getAll("target") ?? [];
  const bookmarked = seconds.length === 1 ? data.seconds.findIndex(s => String(s.t) === seconds[0]) : -1;
  if ((seconds.length || targets.length) && (bookmarked < 0 || targets.length > 1 ||
      (targets.length && (!targets[0] || !data.seconds[bookmarked].targets.some(
        u => String(u.id) === targets[0]))))) {
    window.carryMaps?.lastHit(data.id, null, null, false);
    el("clip").hidden = true; el("wave").hidden = true;
    notice("请核对链接。采样秒或目标兵缺失、重复或不在本窗口内。");
    return;
  }
  el("clip").hidden = false;
  el("wave").hidden = false;
  notice();
  selectedId = bookmarked >= 0 ? requested.get("target") || "" : "";
  setSecond(bookmarked >= 0 ? bookmarked : Math.max(0,data.seconds.findIndex(s => s.t === data.entry)));
}
function chooseCase(id) {
  const idx = catalog.cases.findIndex(c => c.id === id);
  if (idx >= 0) return openCase(idx);
}
function resetReveal() {
  ++epoch; after = null; revealing = false;
  el("result").hidden = true; el("summary").hidden = true;
  for (const id of ["actual-heading","actual","actual-note"]) el(id).replaceChildren();
  el("reveal").disabled = false; el("reveal").textContent = "查看这段录像的实况";
  el("totals").disabled = Boolean(window.carryMaps);
  el("totals").textContent = window.carryMaps ? "查看样本汇总（需先查看本例实况）" : "查看样本汇总";
}
async function openCase(index, requested) {
  if (index < 0 || index >= catalog.cases.length) return;
  resetReveal();
  const ticket = epoch, item = catalog.cases[index];
  active = index; before = null; selectedId = ""; world = false;
  loadingId = item.id;
  window.carryMaps?.cancelSelection?.();
  el("clip").hidden = true;
  el("target").replaceChildren();
  el("wave").removeAttribute?.("href");
  el("local").setAttribute("aria-pressed","true"); el("world").setAttribute("aria-pressed","false");
  el("wave").hidden = true;
  el("page").textContent = (index + 1) + " / " + catalog.cases.length;
  el("prev").disabled = index === 0;
  el("next").disabled = index === catalog.cases.length - 1;
  el("match").value = String(item.match);
  el("moment").replaceChildren(...catalog.cases.filter(c => c.match === item.match).map(c =>
    choice(c.id,clock(c.t) + " 波 · " + teamName(c.team) + " " + unitName(c.actor))));
  el("moment").value = item.id;
  notice("正在读取该段录像的当秒证据…");
  try {
    if (!requested) {
      if (window.carryMaps) window.carryMaps.selectCase(item.id);
      else window.history.replaceState(null,"",new URL("?case="+encodeURIComponent(item.id), window.location.href));
      handledAddress = window.location.href;
    }
    const data = await read("/before/" + encodeURIComponent(item.id) + ".json");
    if (epoch !== ticket) return;
    if (data.id !== item.id || data.match !== item.match || data.actor !== item.actor || data.team !== item.team || data.t !== item.t ||
        !data.fingerprint || !data.seconds?.length) throw Error("案例与目录不匹配");
    before = data;
    el("case-meta").textContent = teamName(data.team) + " · 一号位 · 比赛 " + data.match;
    el("wave").href = "http://127.0.0.1:18776/?case=" + encodeURIComponent(data.id);
    el("time").max = data.seconds.length - 1;
    // A same-document jump can arrive while the initial snapshot is pending.
    seekBookmark(data, new URLSearchParams(new URL(window.location.href).hash.slice(1)));
  } catch (error) {
    if (epoch === ticket) { before = null; el("clip").hidden = true; notice("无法显示该例 · " + error.message); }
  } finally {
    if (epoch === ticket) loadingId = null;
  }
}
async function reveal() {
  if (!before || revealing) return;
  if (after) {
    el("result").hidden = !el("result").hidden;
    el("reveal").textContent = el("result").hidden ? "展开已读取的实况" : "收起实况";
    return;
  }
  const ticket = epoch, item = before;
  revealing = true; el("reveal").disabled = true;
  try {
    const data = await read("/after/" + encodeURIComponent(item.id) + ".json");
    if (ticket !== epoch) return;
    if (data.id !== item.id || data.before_sha256 !== item.fingerprint ||
        ["match","team","start","entry","end"].some(key => data[key] !== item[key]) ||
        !Array.isArray(data.seconds) || data.seconds.length !== item.seconds.length ||
        data.seconds.some((s,i) => s.t !== item.seconds[i].t)) throw Error("实况与当秒记录不匹配");
    after = data; renderActual();
    el("result").hidden = false; el("reveal").textContent = "收起实况"; notice();
    if (window.carryMaps) updateLink();
    el("totals").disabled = false;
    el("totals").textContent = "查看样本汇总";
    renderWindow(view().frame.t);
  } catch (error) {
    if (ticket === epoch) {
      after = null;
      el("result").hidden = true;
      notice("实况未能展开 · " + error.message);
    }
  } finally {
    if (ticket === epoch) { revealing = false; el("reveal").disabled = false; }
  }
}
async function toggleSummary() {
  if (window.carryMaps && !after) return;
  if (!el("summary").hidden) { el("summary").hidden = true; return; }
  const ticket = epoch;
  el("totals").disabled = true;
  try {
    overview ??= await read("/summary.json");
    if (ticket !== epoch) return;
    const f = overview.screening;
    const rows = [["处理比赛",rounded(overview.processed_matches)],["原波窗口",rounded(f.anchors)],
      ["接到线",rounded(f.arrived)],["有补刀计数",rounded(f.counted)],
      ["交汇至窗末补刀增量为 0",rounded(f.zero)],["交汇至窗末补刀增量为正",rounded(f.positive)],
      ["本页窗口 / 涉及比赛",rounded(overview.cases) + " / " + rounded(overview.matches)]];
    if (overview.case_counts) {
      const n = overview.case_counts, ofCases = v => rounded(v) + " / " + rounded(overview.cases) + " 段";
      rows.push(["首次接线秒起见到低血兵",ofCases(n.low_hp)],["同时在基础射程及伤害参照内",ofCases(n.in_range_within_reference)],
        ["走向试算点会靠近可见敌人",ofCases(n.step_nearer_visible_enemy)],["首次接线采样后录到打兵伤害",ofCases(n.observed_damage)],
        ["出现低血兵的采样秒",rounded(overview.low_hp_seconds) + " / " + rounded(overview.seconds) + " 秒"]);
    }
    table("summary-data", rows);
    el("summary").hidden = false; notice();
  } catch (error) { if (ticket === epoch) notice("汇总未能展开 · " + error.message); }
  finally { if (ticket === epoch) el("totals").disabled = false; }
}
async function start() {
  try {
    background = new Image(); background.src = window.carryMaps?.asset("/terrain.png") ?? "/terrain.png";
    [catalog,terrain] = await Promise.all([read("/catalog.json"),read("/terrain.json"),background.decode()]);
    if (!catalog.cases?.length || !terrain.north_up || !terrain.bounds) throw Error("缺少案例目录或北向底图");
    el("terrain-note").textContent = terrain.caption;
    el("match").replaceChildren(...[...new Set(catalog.cases.map(c => c.match))].map(id => choice(id,id)));
    el("match").onchange = () => openCase(catalog.cases.findIndex(c => String(c.match) === el("match").value));
    el("moment").onchange = () => chooseCase(el("moment").value);
    el("prev").onclick = () => openCase(active-1);
    el("next").onclick = () => openCase(active+1);
    el("time").oninput = () => setSecond(Number(el("time").value));
    el("back").onclick = () => setSecond(secondIndex-1);
    el("forward").onclick = () => setSecond(secondIndex+1);
    el("target").onchange = () => { selectedId = el("target").value; updateLink(); render(); };
    for (const id of ["world","local"]) el(id).onclick = () => {
      world = id === "world";
      el("world").setAttribute("aria-pressed",String(world));
      el("local").setAttribute("aria-pressed",String(!world)); draw();
    };
    el("reveal").onclick = reveal;
    el("totals").onclick = toggleSummary;
    window.addEventListener("resize",draw);
    function followBookmark() {
      if (handledAddress === window.location.href) return;
      handledAddress = window.location.href;
      const loc = new URL(window.location.href), wanted = loc.searchParams.get("case");
      const requested = new URLSearchParams(loc.hash.slice(1));
      const index = wanted === null ? 0 : catalog.cases.findIndex(c => c.id === wanted);
      if (index < 0 || loc.searchParams.getAll("case").length > 1) {
        resetReveal();
        loadingId = before = null;
        window.carryMaps?.cancelSelection?.();
        el("moment").value = "";
        el("target").replaceChildren();
        el("clip").hidden = el("wave").hidden = true;
        notice("链接中的案例重复或不在本机目录中");
        return;
      }
      // A new target in this same pending case is read from the URL on completion.
      if (loadingId === catalog.cases[index].id) return;
      if (before?.id !== catalog.cases[index].id) return openCase(index, requested);
      resetReveal();
      seekBookmark(before, requested);
    }
    window.addEventListener("popstate", followBookmark);
    window.addEventListener("hashchange", followBookmark);
    await followBookmark();
  } catch (error) { notice("无法载入复盘地图 · " + error.message); }
}
start();
