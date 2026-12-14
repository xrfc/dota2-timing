"use strict";

const el = id => document.getElementById(id);
const verdicts = {supported:"判断吻合",contradicted:"与实况相反",unknown:"证据不足"};
let catalog, terrain, backdrop, entries = [], index = 0, generation = 0;
let before, after, frames = [], step = 0, fullMap = false, outcomeIndex, filtered = false;
let summaryData, browseGeneration = 0;
// A user can explicitly return to the original second or view while a reveal is pending.
let seekRevision = 0, cameraRevision = 0;

function make(tag, content, cls) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  if (cls) element.className = cls;
  return element;
}
function option(value, text) {
  const node = make("option", text);
  node.value = value;
  return node;
}
function clock(t) {
  if (!Number.isFinite(t)) return "时间未知";
  return Math.floor(t / 60) + ":" + String(Math.floor(t) % 60).padStart(2,"0");
}
function nameOf(id) { return catalog.hero_names?.[id] || id || "身份未知"; }
function teamOf(value) { return Number(value) === 2 ? "天辉" : Number(value) === 3 ? "夜魇" : "阵营未知"; }
function point(p) { return p && Number.isFinite(p.x) && Number.isFinite(p.y); }
function valueOf(v) {
  if (v == null) return "未知";
  if (typeof v === "boolean") return v ? "能" : "不能";
  return String(v);
}
function pos(p) { return point(p) ? "（" + Math.round(p.x) + "，" + Math.round(p.y) + "）" : "坐标未知"; }
function notice(text) { el("notice").textContent = text || ""; el("notice").hidden = !text; }
async function read(path) {
  const response = await fetch(window.carryMaps?.asset(path) ?? path, {cache:"no-store", credentials:"same-origin"});
  if (!response.ok) throw Error("未能读取本机复盘资料（" + response.status + "）。");
  return response.json();
}
function rows(element, data, annotate) {
  element.replaceChildren();
  for (const entry of data || []) {
    const row = make("div", undefined, "row");
    row.append(make("strong", entry.label));
    const badge = annotate?.(entry);
    if (badge) row.append(make("span", badge, "tag " + (entry.verdict || "")));
    if (Object.hasOwn(entry,"expected") && Object.hasOwn(entry,"observed")) {
      row.append(make("p","事前：" + valueOf(entry.expected) + "　实况：" + valueOf(entry.observed)));
    }
    if (entry.text) row.append(make("p",entry.text));
    element.append(row);
  }
}
// Only reword the two blind panels. Preserve the frozen predictions, even at ±1.
function waveBalancePanels(packet) {
  const {own,enemy}=packet.balance || {};
  const count=side=>Number.isSafeInteger(side?.n) && side.n>=0 ? side.n+" 只" : "未知";
  function thousandths(value) {
    if (!Number.isFinite(value) || value<0) return null;
    const n=Math.round(value*1000);
    return Number.isSafeInteger(n) && n/1000===value ? n : null;
  }
  const a=thousandths(own?.hp_units), b=thousandths(enemy?.hp_units);
  const gap=a===null || b===null ? null : a-b;
  const show=n=>n===null ? "未知" : (n/1000).toFixed(3);
  const values="满血兵当量（只）为己方 "+show(a)+"，敌方 "+show(b)+
    "，差值（己方减敌方）"+(gap>0 ? "+" : "")+show(gap)+"。";
  const direction=packet.claims?.find(c=>c.key==="meeting")?.expected;
  const boundary=Math.abs(gap)===1000 && direction==="原地附近"
    ? "显示差值恰在边界，浮点计算可能有微小偏差。" : "";
  const push="决策时原前沿 1000 单位内可见的安全路线兵，己方 "+count(own)+"，敌方 "+count(enemy)+
    "。每只兵按剩余生命比例折算。"+values+
    (gap===null ? "当量不全，无法核对兵力差。" :
      "冻结规则中，己方多至少 1 只预计前推，敌方多至少 1 只预计回收，其余预计在原地附近。")+
    boundary+"本例冻结预期为"+valueOf(direction)+"。";
  const meeting=values+boundary+"沿进攻方向，交汇点相对原前沿前后 425 单位以内算在附近。";
  return {
    options:packet.options?.map(o=>o.key==="push" ? {...o,text:push} : o),
    claims:packet.claims?.map(c=>c.key==="meeting" ? {...c,text:meeting} : c)
  };
}
// The published text rounds to whole units. The frozen comparison did not.
function accessClaim(claim) {
  if (claim.key!=="access") return claim;
  if (claim.expected==null) {
    return {...claim,text:"交汇方位缺少依据，无法按参照点预计本人能否接线。"};
  }
  const registered=/本人距该参照点(\d+)。/.exec(claim.text);
  const relation={"接到兵线":"不超过","未接到兵线":"超过"}[claim.expected];
  if (!registered || !relation) return claim;
  return {...claim,text:"预计前推或回收时，参照点沿进攻方向前移或后移 650 单位。预计保持时用原前沿。"+
    "本人距参照点约 "+registered[1]+" 单位，取整前"+relation+" 950。实况另看本人是否靠近这批可见敌兵至 650 单位以内。"};
}

// Display the stored shift. Only the original comparison determines the direction.
function meetingRow(row, result) {
  const {meeting, action}=result;
  if (!Number.isFinite(meeting?.shift) || !["push","hold","retreat"].includes(action?.key) ||
      ![action.key,"meeting"].includes(row.key) || typeof row.text!=="string") return row;
  const relation={push:"超过 +425",retreat:"低于 −425",hold:"在 −425 到 +425 之间，含两端"}[action.key];
  const signed=(meeting.shift>0 ? "+" : "")+meeting.shift.toFixed(1);
  return {...row,text:row.text.replace(/沿进攻方向移动[+-]\d+单位。/,
    "沿进攻方向的位移约为 "+signed+" 单位。原判定按投影差比较，取整前"+relation+"。")};
}

// A cumulative counter describes an interval. Entry into range may be later,
// and neither the counter nor a positive damage event identifies a last hit.
function farmIntervals(result) {
  const {access,meeting,checks,evidence,start,end}=result;
  const delta=value=>Number.isInteger(value) ? "本人补刀增加 "+value : "本人补刀增量未知";
  const finish=meeting?.t ?? end;
  const first=evidence.map(row=>{
    if (row.key!=="balance") return meetingRow(row,result);
    const damage=Number.isInteger(result.hero_creep_hits)
      ? "核到对可见同名敌兵的正伤害 "+result.hero_creep_hits+" 条"
      : "打兵伤害记录未知";
    return {...row,label:(meeting ? "决策至交汇" : "决策至整波观察末")+" · "+clock(start)+" 至 "+clock(finish),
      text:delta(result.farm)+"。"+damage+"。伤害条数和补刀数无法一一对应，也无法指认具体哪只兵。"};
  });
  let text="交汇时刻未知，无法划出交汇后的接线窗口。";
  if (Number.isInteger(meeting?.t)) {
    const {start:from,end:to,t:entry}=access;
    if (from!==meeting.t || !Number.isInteger(to) || to!==Math.min(end,from+12) || to<from) {
      text="接线窗口起止时间缺证，补刀增量未知。";
    } else {
      const short=to-from<12;
      let detail;
      if (Number.isInteger(entry) && from<=entry && entry<=to) {
        const distance=/秒距该批可见敌兵(\d+)单位/.exec(access.text)?.[1];
        detail=clock(entry)+" 首次核到接线"+
          (distance ? "，距该批可见敌兵约 "+distance+" 单位，取整前不超过 650" : "")+"。";
      } else if (short) {
        detail="窗内未核到接线，接线仍未知。";
      } else if (checks.some(c=>c.key==="access" && c.observed==="未接到兵线")) {
        detail="完整 12 秒内始终距当时可见的该批敌兵超过 650 单位。";
      } else {
        detail="本人或该批敌兵的可见位置不连续，接线未知。";
      }
      text=detail+"从交汇计数 "+clock(from)+" 至 "+clock(to)+"，"+delta(access.last_hits)+"。"+
        (short ? "整波观察到此结束，未满 12 秒。" : "")+
        (entry>from ? "包含接线前的时间。" : "")+"补刀数无法指认某只兵。";
    }
  }
  return {text,evidence:first,checks:checks.map(c=>c.key==="access" ? {...c,text} : meetingRow(c,result))};
}

function frameList() {
  const result = new Map(before.frames.map(frame => [frame.t, frame]));
  if (after) {
    for (const frame of after.frames) if (frame.t > before.t) result.set(frame.t,frame);
  }
  return [...result.values()].sort((a,b) => a.t - b.t);
}
function nearest(t) {
  let chosen = 0;
  frames.forEach((frame,i) => {
    if (Math.abs(frame.t-t) < Math.abs(frames[chosen].t-t)) chosen = i;
  });
  return chosen;
}
function pullUnits(frame, pull) {
  const find = (units,id) => id == null ? null : units.find(u => u.id === id && point(u));
  return [find(frame.creeps,pull.creep_id),find(frame.neutrals,pull.neutral_id)];
}
function missingPullUnits(frame, pull) {
  const [creep,neutral] = pullUnits(frame,pull);
  const missing = [!creep && "该线兵",!neutral && "该野怪"].filter(Boolean);
  return missing.length ? "此帧缺少"+missing.join("和")+"的位置" : "";
}
function pullFocus(frame) {
  return after?.pull?.t === frame.t ? pullUnits(frame,after.pull).filter(Boolean) : [];
}
// Reuse the recorded first approach. A later or nearer unit is not a substitute.
function accessTarget(frame) {
  const access=after?.access;
  if (!Number.isInteger(access?.t) || access.t!==frame.t || access.enemy_id==null ||
      !Number.isInteger(after.meeting?.t) || access.start!==after.meeting.t ||
      !Number.isInteger(access.end) || frame.t<access.start || frame.t>access.end ||
      !Object.hasOwn(after.cohorts?.enemy ?? {},access.enemy_id)) return null;
  const self=frame.heroes.find(u=>u.id===before.actor && u.team===before.team && point(u));
  const target=frame.creeps.find(u=>u.id===access.enemy_id && u.team===5-before.team && point(u));
  return self && target ? target : null;
}
function clipBounds(frame, focus = [...pullFocus(frame),accessTarget(frame)].filter(Boolean)) {
  const bounds = terrain.bounds;
  if (fullMap) return [bounds.min_x,bounds.max_x,bounds.min_y,bounds.max_y];
  const center = before.front;
  const selected = [center, after?.meeting, frame.heroes.find(u => u.id === before.actor), ...focus];
  for (const u of [...frame.creeps,...frame.neutrals]) {
    if (!point(center) || Math.hypot(u.x-center.x,u.y-center.y) <= 2100 ||
        (point(after?.meeting) && Math.hypot(u.x-after.meeting.x,u.y-after.meeting.y) <= 1000)) selected.push(u);
  }
  const points = selected.filter(point);
  if (!points.length) return [bounds.min_x,bounds.max_x,bounds.min_y,bounds.max_y];
  const xs = points.map(p=>p.x), ys = points.map(p=>p.y);
  const x = (Math.min(...xs)+Math.max(...xs))/2, y = (Math.min(...ys)+Math.max(...ys))/2;
  const halfWidth = (Math.max(...xs)-Math.min(...xs))/2;
  const halfHeight = (Math.max(...ys)-Math.min(...ys))/2;
  let w = Math.max(800,halfWidth+260), h = Math.max(630,halfHeight+200);
  if (focus.length) {
    // World-space padding can shrink below the marker radius on a narrow screen.
    // Leave 12 CSS pixels at each edge, even when the hero is far from the front.
    const {clientWidth,clientHeight} = el("map");
    if (clientWidth>24) w = Math.max(w,halfWidth*clientWidth/(clientWidth-24));
    if (clientHeight>24) h = Math.max(h,halfHeight*clientHeight/(clientHeight-24));
  }
  return [x-w,x+w,y-h,y+h];
}
function draw() {
  if (!before || !frames.length || !terrain || el("clip").hidden) return;
  const frame = frames[step], canvas = el("map");
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const dpr = Math.min(window.devicePixelRatio || 1,2);
  canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr,0,0,dpr,0,0);
  const focus = pullFocus(frame), access = accessTarget(frame);
  const [x0,x1,y0,y1] = clipBounds(frame,access ? [...focus,access] : focus), b = terrain.bounds;
  const scale = Math.min(w/(x1-x0), h/(y1-y0));
  const px = x => w/2+(x-(x0+x1)/2)*scale, py = y => h/2+((y0+y1)/2-y)*scale;
  ctx.fillStyle = "#213327"; ctx.fillRect(0,0,w,h);
  ctx.drawImage(backdrop,px(b.min_x),py(b.max_y),(b.max_x-b.min_x)*scale,(b.max_y-b.min_y)*scale);
  // Only connect adjacent sampled observations with the same native entity.
  for (let i=Math.max(1,step-3); i<=step; i++) {
    const prior = new Map(frames[i-1].creeps.map(u=>[u.id,u]));
    for (const u of frames[i].creeps) {
      const p = prior.get(u.id);
      if (!point(p) || !point(u)) continue;
      ctx.strokeStyle = u.team===before.team ? "#83d5a784" : "#f29b9284"; ctx.lineWidth=1.4;
      ctx.beginPath(); ctx.moveTo(px(p.x),py(p.y)); ctx.lineTo(px(u.x),py(u.y)); ctx.stroke();
    }
  }
  const teamColor = u => u.team===before.team ? "#88dda9" : "#f9a097";
  const meetingIds = new Set();
  if (after?.meeting && frame.t === after.meeting.t) {
    meetingIds.add(after.meeting.own_id);
    meetingIds.add(after.meeting.enemy_id);
  }
  for (const u of focus) meetingIds.delete(u.id);
  for (const u of frame.creeps.filter(point)) {
    ctx.fillStyle=teamColor(u);
    ctx.fillRect(px(u.x)-2.3,py(u.y)-2.3,4.6,4.6);
    if (meetingIds.has(u.id)) {
      ctx.strokeStyle="#fff";
      ctx.strokeRect(px(u.x)-4,py(u.y)-4,8,8);
    }
  }
  for (const u of frame.neutrals.filter(point)) {
    const x=px(u.x),y=py(u.y);
    ctx.fillStyle="#c7acf9"; ctx.beginPath(); ctx.moveTo(x,y-4); ctx.lineTo(x+4,y);
    ctx.lineTo(x,y+4); ctx.lineTo(x-4,y); ctx.closePath(); ctx.fill();
  }
  // Reserve the outlines before positioning labels. Draw them last, above any heroes.
  const labels=focus.map(u=>[px(u.x)-10,py(u.y)-10,20,20]);
  if (access) labels.push([px(access.x)-12,py(access.y)-12,24,24]);
  function label(text, x, y, color) {
    ctx.font='600 12px "Microsoft YaHei",sans-serif';
    const width=ctx.measureText(text).width+6;
    if (x<0 || x>w || y<0 || y>h) return;
    const left=Math.max(0,Math.min(w-width,x-width/2));
    const top=[y-24,y+8,y-42,y+24].map(v=>Math.max(0,Math.min(h-17,v)))
      .find(v=>labels.every(r=>left+width<r[0] || left>r[0]+r[2] || v+17<r[1] || v>r[1]+r[3]));
    if (top===undefined) return;
    ctx.fillStyle="#142019"; ctx.fillRect(left,top,width,17); ctx.fillStyle=color; ctx.fillText(text,left+3,top+13);
    labels.push([left,top,width,17]);
  }
  if (point(before.front)) {
    const x=px(before.front.x),y=py(before.front.y);
    ctx.strokeStyle="#f0cc84";ctx.lineWidth=2;ctx.setLineDash([3,3]);ctx.beginPath();ctx.arc(x,y,10,0,2*Math.PI);ctx.stroke();ctx.setLineDash([]);
  }
  if (point(after?.meeting) && frame.t>=after.meeting.t) {
    const x=px(after.meeting.x),y=py(after.meeting.y);
    ctx.strokeStyle="#fff";ctx.lineWidth=2.5;ctx.beginPath();ctx.moveTo(x,y-12);ctx.lineTo(x+12,y);ctx.lineTo(x,y+12);ctx.lineTo(x-12,y);ctx.closePath();ctx.stroke();
    label("下波交汇",x,y,"#fff");
  }
  const lastSeen = fullMap ? (frame.enemies || []).filter(enemy =>
    enemy.status !== "visible" && point(enemy.last) && enemy.last.t < frame.t) : [];
  el("last-key").hidden = !lastSeen.length;
  for (const enemy of lastSeen) {
    const x = px(enemy.last.x), y = py(enemy.last.y);
    ctx.strokeStyle = "#f9a097";
    ctx.setLineDash([2, 2]);
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.setLineDash([]);
    label(nameOf(enemy.id) + " · " + clock(enemy.last.t), x, y, "#f9a097");
  }
  const heroes=frame.heroes.filter(point);
  for (const hero of heroes) {
    const x=px(hero.x),y=py(hero.y);
    ctx.fillStyle=hero.id===before.actor ? "#f0cc84" : teamColor(hero);
    ctx.strokeStyle="#122018";ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(x,y,hero.id===before.actor?6:4,0,Math.PI*2);ctx.fill();ctx.stroke();
  }
  const self=heroes.find(u=>u.id===before.actor);
  if (self) label("本人 · "+nameOf(self.id),px(self.x),py(self.y),"#f0cc84");
  if (!fullMap) for (const hero of heroes.filter(u=>u.id!==before.actor)) label(nameOf(hero.id),px(hero.x),py(hero.y),teamColor(hero));
  for (const u of focus) {
    const x=px(u.x),y=py(u.y);
    ctx.strokeStyle="#fff"; ctx.lineWidth=1.5;
    if (u.id===after.pull.creep_id) ctx.strokeRect(x-4,y-4,8,8);
    else { ctx.beginPath(); ctx.arc(x,y,8,0,2*Math.PI); ctx.stroke(); }
  }
  if (access) {
    ctx.strokeStyle="#7af7dc"; ctx.lineWidth=2;
    ctx.beginPath(); ctx.arc(px(access.x),py(access.y),10,0,2*Math.PI); ctx.stroke();
  }
}
function localUnitCounts(frame, anchor, team) {
  if (!point(anchor) || ![2, 3].includes(team)) return null;
  const counts = {own:0, enemy:0, neutral:0, tracked:0};
  // The stored follow-up also retains distant members of both reinforcement
  // cohorts for drawing. Those units are not part of this local headcount.
  for (const [units, lane] of [[frame.creeps, true], [frame.neutrals, false]]) {
    for (const u of units) {
      if (!point(u) || (lane && ![2, 3].includes(u.team))) return null;
      const dx = u.x - anchor.x, dy = u.y - anchor.y;
      if (dx * dx + dy * dy > 2700 * 2700) {
        if (lane) ++counts.tracked;
        continue;
      }
      if (!lane) ++counts.neutral;
      else if (u.team === team) ++counts.own;
      else ++counts.enemy;
    }
  }
  return counts;
}

function setStep(i) {
  step=i;
  const f=frames[step], counts=localUnitCounts(f, before.front, before.team);
  el("time").max=frames.length-1; el("time").value=step; el("time-label").textContent=clock(f.t);
  el("time").setAttribute("aria-valuetext",clock(f.t));
  el("map-state").textContent=(f.t===before.t?"决策秒":f.t<before.t?"决策前":"录像后续")+" · "+clock(f.t);
  el("units").textContent = counts
    ? "原前沿 2700 单位内可见：己方线兵 " + counts.own + "，敌方线兵 " + counts.enemy +
      "，野怪 " + counts.neutral + "。" +
      (counts.tracked ? "另有 " + counts.tracked + " 只范围外的追踪线兵，未计入。" : "")
    : "缺少原前沿或单位位置与阵营记录，无法核对 2700 单位内的数量。";
  const access=accessTarget(f);
  if (access) {
    const enemy=after.meeting.enemy_id;
    const comparison=enemy==null ? "与交汇敌兵的关系未知" :
      access.id===enemy ? "与交汇敌兵是同一只" : "与交汇敌兵不同";
    el("units").textContent+=" 青色圈标出接线兵，"+comparison+"。只能确认本人靠近了它，无法确定攻击或补刀对象。";
  }
  const pull=after?.pull;
  if (pull && [pull.route_t,pull.contact_t,pull.camp_hit_t,pull.t].includes(f.t)) {
    if (pull.t===f.t) {
      const [creep,neutral]=pullUnits(f,pull);
      if (creep) el("units").textContent+=" 白方框标出线兵。";
      if (neutral) el("units").textContent+=" 白圆圈标出野怪。";
    }
    const missing=missingPullUnits(f,pull);
    if (missing) el("units").textContent+=" "+missing+"。";
  }
  const vis=el("visibility"), names=f.heroes.filter(point);
  vis.replaceChildren(make("p","图中英雄："+(names.map(h=>nameOf(h.id)).join("、") || "无位置记录")+"。"));
  if (f.enemies?.length) {
    const contacts = make("ul");
    for (const enemy of f.enemies) {
      const status = {visible:"可见",hidden:"视野外",unknown:"可见性未知"}[enemy.status] || "可见性未知";
      const last = enemy.last && enemy.last.t <= f.t
        ? "，最近露头 "+clock(enemy.last.t)+" "+pos(enemy.last) : "，缺少已见位置";
      contacts.append(make("li",nameOf(enemy.id)+" · "+status+last));
    }
    vis.append(contacts);
  }
  vis.append(make("p","空白区域没有可展示的单位位置。细线连接相邻快照中同一只可见线兵的采样位置。"));
  el("meeting-key").hidden=!(point(after?.meeting) && f.t>=after.meeting.t);
  window.carryMaps?.wave(before.id, f.t, Boolean(after), fullMap, filtered ? el("category").value : null);
  draw();
}
function selectLists() {
  const row=entries[index];
  const matches=[...new Set(entries.map(entry=>entry.match))];
  el("match").replaceChildren(...matches.map(mid=>option(mid,"比赛 "+mid)));
  el("match").value=String(row.match);
  el("moment").replaceChildren(...entries.filter(e=>e.match===row.match)
    .map(e=>option(e.id,clock(e.t)+" · "+teamOf(e.team))));
  el("moment").value=row.id;
  el("page").textContent=(index+1)+" / "+entries.length;
  el("prev").disabled=index===0; el("next").disabled=index===entries.length-1;
}
function goodFrames(list,start,end) {
  return Array.isArray(list) && list.every((frame,i)=>Number.isInteger(frame.t) &&
    frame.t>=start && frame.t<=end && (!i || frame.t>list[i-1].t) &&
    ["creeps","heroes","neutrals"].every(k=>Array.isArray(frame[k])));
}
function clearResults() {
  el("results").hidden=true;
  for (const key of ["window","wave-change","meeting","access","after-action","evidence",
                     "pull-steps","after-text","checks"]) el(key).replaceChildren();
}
async function openCase(i, restore=null) {
  if (i<0 || i>=entries.length) return;
  const own=++generation;
  window.carryMaps?.cancelSelection?.();
  if (!filtered && el("filter-button").disabled) {
    ++browseGeneration;
    el("filter-button").disabled=false;
  }
  index=i; before=null; after=null; frames=[]; fullMap=false;
  selectLists(); el("clip").hidden=true; clearResults();
  el("map-info").open=false;
  for (const id of ["at-meeting","at-pull","at-access"]) el(id).hidden=true;
  el("world").setAttribute("aria-pressed","false"); el("local").setAttribute("aria-pressed","true");
  el("reveal").disabled=false; el("reveal").textContent="查看下一波实况与核验"; el("reveal-status").textContent="";
  const entry=entries[i]; notice("正在读取当时的局面…");
  try {
    const address=(window.carryMaps ? location.pathname : "/")+"?case="+encodeURIComponent(entry.id);
    // A manual selection, including a return to blind browsing, supersedes the old bookmark now.
    if (!restore) history.replaceState(null,"",address);
    const packet=await read("/before/"+encodeURIComponent(entry.id)+".json");
    if (own!==generation) return;
    if (packet.id!==entry.id || packet.t!==entry.t || packet.team!==entry.team ||
      packet.match!==entry.match || !packet.fingerprint || !goodFrames(packet.frames,0,packet.t) ||
      packet.frames.at(-1)?.t!==packet.t) throw Error("当秒资料与所选波次不符。");
    before=packet; frames=frameList();
    el("heading").textContent=clock(before.t)+" · "+nameOf(before.actor);
    el("side").textContent=teamOf(before.team)+" · "+({top:"上路",bot:"下路",bottom:"下路",mid:"中路"}[before.lane] || before.lane);
    el("before-text").textContent=before.text || "";
    el("before-action").replaceChildren(make("h4","本例优先核验 · "+before.action.label));
    const panels=waveBalancePanels(before);
    rows(el("options"),panels.options);
    rows(el("claims"),panels.claims?.map(accessClaim),c=>valueOf(c.expected));
    el("clip").hidden=false;
    setStep(nearest(before.t)); notice("");
    if (restore) {
      history.replaceState(null,"",address);
      await reveal(restore);
    }
  } catch (err) { if (own===generation) notice(err.message); }
}
function pullEvidence(row, pull) {
  if (row.key !== "pull_candidate" || pull?.key !== row.key ||
      ![pull.route_t,pull.contact_t,pull.camp_hit_t,pull.t].every(Number.isInteger)) return row;
  return {...row, text:
    clock(pull.route_t)+" 线兵靠近前波采样点。"+clock(pull.contact_t)+" 起，线兵与野怪持续近接。"+
    "到 "+clock(pull.t)+" 时，线兵距前波各采样点至少 400 单位，野怪有移动，至少一方掉血。"+
    "另在 "+clock(pull.camp_hit_t)+" 这一帧记入己方英雄对同名野怪的伤害。"};
}
function pullTimeline(pull) {
  const container = el("pull-steps");
  container.replaceChildren();
  el("pull-trace").hidden = !pull;
  if (!pull) return;
  const markers = [
    ["route_t", "线兵靠近前波采样点"],
    ["camp_hit_t", "己方英雄伤害野怪的记录帧（仅核同名）"],
    ["contact_t", "兵野开始持续近接"],
    ["t", pull.key === "pull" ? "兵野伤害记录" : "疑似拉野证据齐备"]
  ].filter(([field]) => Number.isInteger(pull[field])).sort(([a], [b]) => pull[a] - pull[b]);
  for (const [field, label] of markers) {
    const second = pull[field];
    const i = frames.findIndex(frame => frame.t === second);
    const text = clock(second) + " · " + label;
    if (i < 0) {
      container.append(make("span", text + "（无对应地图快照）"));
    } else {
      const missing=missingPullUnits(frames[i],pull);
      const button = make("button", text + (missing ? "（"+missing+"）" : ""));
      button.type = "button";
      button.addEventListener("click", () => {
        setStep(i);
        el("map").scrollIntoView({block: "center"});
      });
      container.append(button);
    }
  }
}
async function reveal(restore=null) {
  if (!before || after || el("reveal").disabled) return;
  const own=generation,id=before.id, seek=seekRevision, camera=cameraRevision;
  el("reveal").disabled=true; el("reveal-status").textContent="正在核对这一波的后续录像…";
  try {
    const result=await read("/after/"+encodeURIComponent(id)+".json");
    if (own!==generation) return;
    if (result.id!==id || result.start!==before.t || result.before_sha256!==before.fingerprint ||
       !Number.isInteger(result.end) || result.end<result.start || result.end>599 ||
       !goodFrames(result.frames,result.start,result.end)) throw Error("录像窗口与当秒判断不符。");
    if (restore && !before.frames.some(f=>f.t===restore.second) &&
        !result.frames.some(f=>f.t===restore.second)) {
      throw Error("原兵线时刻在此复盘中缺失。可点击核验按钮，重新查看这一波。");
    }
    const chosen = seekRevision !== seek ? frames[step].t : restore?.second;
    after=result; frames=frameList();
    el("window").textContent=clock(after.start)+" — "+clock(after.end);
    el("meeting").textContent=point(after.meeting) ? clock(after.meeting.t)+" · "+pos(after.meeting)+"。 "+(after.meeting.text || "") : "下一波交汇位置缺证。";
    const panels=farmIntervals(after);
    el("access").textContent=panels.text;
    const quantities=b=>b ? b.own.n+" / "+b.enemy.n : "未知";
    el("wave-change").textContent="原前沿 1000 单位内的安全路线兵（己方 / 敌方）　"+
      clock(before.t)+" 时 "+quantities(before.balance)+"　→　"+
      clock(after.meeting?.t ?? after.end)+" 时 "+quantities(after.balance)+"。";
    el("after-action").replaceChildren(make("h4","录像中的形态 · "+after.action.label));
    rows(el("evidence"),panels.evidence.map(row=>pullEvidence(row,after.pull)));
    pullTimeline(after.pull);
    el("after-text").textContent=after.text || "";
    if (after.pull?.key==="pull_candidate") {
      el("after-text").textContent+=" 偏离按到前波采样点的距离判断，沿原方向继续走也可能满足。"+
        "伤害记在事件后的首帧，只能对上同名野怪。兵野近接无法证明双方交战或玩家主动拉野。";
    }
    rows(el("checks"),panels.checks,c=>verdicts[c.verdict] || "证据不足");
    el("results").hidden=false; el("at-meeting").hidden=!point(after.meeting);
    el("at-pull").textContent="定位兵野证据帧";
    el("at-pull").hidden=!frames.some(frame=>frame.t===after.pull?.t);
    el("at-access").hidden=!Number.isInteger(after.access?.t);
    const meeting=after.meeting;
    if (restore && cameraRevision===camera) {
      fullMap=restore.world;
      el("world").setAttribute("aria-pressed",String(fullMap));
      el("local").setAttribute("aria-pressed",String(!fullMap));
    }
    const target=chosen != null ? frames.findIndex(f=>f.t===chosen) :
      meeting && frames.findIndex(f=>f.t>=meeting.t);
    setStep(Number.isInteger(target)&&target>=0 ? target : frames.length-1);
    el("reveal-status").textContent="已加载后续实况，可拖动时间轴对照。"; el("reveal").textContent="已展开录像核验";
    if (restore) el("map").scrollIntoView({block:"center"});
    else el("results").scrollIntoView({block:"nearest"});
  } catch (err) {
    if (own===generation) { after=null; el("reveal").disabled=false; el("reveal-status").textContent=err.message; }
  }
}
const categories = {
  hold:"交汇保持 · 控线形态",push:"交汇推远",retreat:"交汇回收",
  pull:"兵野交战实证",pull_candidate:"疑似拉野",unknown:"交汇未知"
};
function matching(data,key) {
  const ids=new Set(data.cases.filter(c=>!key || c.keys.includes(key)).map(c=>c.id));
  return catalog.cases.filter(c=>ids.has(c.id));
}
function showFilters(data,key) {
  if (data.cases.length!==catalog.cases.length || matching(data,"").length!==catalog.cases.length)
    throw Error("实况目录与波次不一致。");
  const counts=new Map();
  for (const entry of data.cases) for (const value of new Set(entry.keys))
    counts.set(value,(counts.get(value)||0)+1);
  el("category").replaceChildren(option("","全部实况"),...Object.entries(categories).map(([value,label])=>
    option(value,label+"（"+(counts.get(value)||0)+"）")));
  el("category").value=key;
  outcomeIndex=data;filtered=true;
  el("filters").hidden=false;el("filter-button").hidden=true;el("filter-button").setAttribute("aria-expanded","true");
}
function filterCases() {
  const current=entries[index]?.id;
  entries=matching(outcomeIndex,el("category").value);
  const keep=entries.findIndex(c=>c.id===current);
  if (keep>=0) {
    // A change of browsing scope must not discard the current map or its reveal.
    index=keep;selectLists();
    if (before) setStep(step);
    return;
  }
  if (entries.length) return openCase(0);
  ++generation;before=null;after=null;frames=[];
  el("clip").hidden=true;clearResults();el("match").replaceChildren();el("moment").replaceChildren();
  el("prev").disabled=true;el("next").disabled=true;el("page").textContent="0 / 0";
  history.replaceState(null,"",window.carryMaps ? location.pathname : "/");notice("该类实况在本批没有记录。");
}
function openBlind(i) {
  ++browseGeneration;filtered=false;
  entries=catalog.cases;el("filters").hidden=true;el("filter-button").hidden=false;
  el("filter-button").disabled=false;el("filter-button").setAttribute("aria-expanded","false");
  return openCase(i);
}
function returnBlind() {
  const current=entries[index]?.id;
  return openBlind(Math.max(0,catalog.cases.findIndex(c=>c.id===current)));
}
function followCase() {
  // Hash-only scrolling keeps the current wave. A different history entry
  // selects from the full catalog without carrying over a reveal or filter.
  const query=new URL(location.href).searchParams, id=query.get("case");
  const i=id===null?0:catalog.cases.findIndex(c=>c.id===id);
  if (i<0 || query.getAll("case").length>1) {
    ++generation; ++browseGeneration;
    before=after=null; frames=[]; index=-1;
    window.carryMaps?.cancelSelection?.();
    el("moment").value="";
    el("clip").hidden=el("summary").hidden=true;
    clearResults();
    el("filter-button").disabled=false;
    notice("链接中的波次重复或没有登记到当前复盘册。");
    return;
  }
  if (id!==entries[index]?.id) return openBlind(i);
}
async function beginFilter() {
  const token=++browseGeneration, own=generation;
  el("filter-button").disabled=true;
  try {
    const data=outcomeIndex || await read("/outcome-index.json");
    if (token!==browseGeneration || own!==generation) return;
    showFilters(data,"");
    await filterCases();
  } catch (err) { if (token===browseGeneration && own===generation) notice(err.message); }
  finally { if (token===browseGeneration) el("filter-button").disabled=false; }
}
async function restoreWave(id, own) {
  const saved=window.carryMaps?.restored(id);
  const keys=["revealed","waveSecond","world","waveFilter"];
  if (!saved || !keys.some(key=>saved.has(key))) return null;
  const second=saved.get("waveSecond"), category=saved.get("waveFilter");
  if (keys.some(key=>saved.getAll(key).length>1) || saved.get("revealed")!=="1" ||
      !/^(0|[1-9]\d{0,2})$/.test(second) || Number(second)>599 ||
      ![null,"0","1"].includes(saved.get("world")) ||
      (category!==null && category!=="all" && !Object.hasOwn(categories,category))) {
    throw Error("返回链接的时刻或筛选条件不符。");
  }
  if (category!==null) {
    // Only an explicit return from a revealed, filtered wave authorizes this index read.
    const data=await read("/outcome-index.json"), key=category==="all"?"":category;
    if (own!==generation) return null;
    const selected=matching(data,key);
    if (!selected.some(row=>row.id===id)) throw Error("当前波次不属于链接中的实况类别。");
    showFilters(data,key);
    entries=selected;
  }
  return {second:Number(second),world:saved.get("world")==="1"};
}
function table(box,titles,data) {
  const scroll=make("div",undefined,"table-scroll"), tab=make("table"), head=make("tr");
  titles.forEach(title=>head.append(make("th",title)));tab.append(head);
  for (const row of data) {
    const line=make("tr");row.forEach(v=>line.append(make("td",valueOf(v))));tab.append(line);
  }
  scroll.append(tab);box.append(scroll);
}
function renderSummary(data) {
  const box=el("summary");
  box.replaceChildren(make("h3","原开发录像的整波核验"));
  box.append(make("p","处理 "+data.processed_matches+" 场，"+data.matches+" 场有入选片段，共 "+data.cases+" 段。"));
  table(box,["事前预期","可评","吻合","相反","未知","固定猜法","猜法吻合"],data.metrics.map(r=>
    [r.label,r.scored,r.supported,r.contradicted,r.unknown,r.baseline,r.baseline_correct]));
  if (data.outcomes) {
    box.append(make("h4","录像中的兵线形态"));
    table(box,["实况","波次"],Object.entries(data.outcomes)
      .map(([key,count])=>[data.references?.[key] || categories[key],count]));
    box.append(make("p","交汇方向与兵野接触分别统计，同一波可同时有两类实况。"));
  }
}
async function toggleSummary() {
  const btn=el("summary-button"),box=el("summary");
  if (box.hidden && !summaryData) {
    btn.disabled=true;
    try { summaryData=await read("/summary.json");renderSummary(summaryData); }
    catch (err) { summaryData=null;notice(err.message);return; }
    finally { btn.disabled=false; }
  }
  box.hidden=!box.hidden;btn.setAttribute("aria-expanded",String(!box.hidden));
  btn.textContent=box.hidden?"查看全体波次的核验":"收起全体波次的核验";
}
async function start() {
  try {
    if (window.carryMaps) {
      document.querySelector(".intro > p").textContent +=
        " 跨图首页固定打开事后选出的主宰示例，适合复盘。";
    }
    backdrop=new Image();backdrop.src=window.carryMaps?.asset("/terrain.png") ?? "/terrain.png";
    [catalog,terrain]=await Promise.all([read("/catalog.json"),read("/terrain.json"),backdrop.decode()]);
    if (!catalog.cases?.length || !terrain.north_up || !terrain.bounds) throw Error("本机缺少可显示的整波地图。");
    entries=catalog.cases;el("terrain-note").textContent=terrain.caption;
    window.addEventListener("popstate",followCase);
    window.addEventListener("hashchange",followCase);
    el("workspace").hidden=false;
    const query=new URL(location.href).searchParams, id=query.get("case");
    if (query.getAll("case").length>1 || (id!==null && !entries.some(row=>row.id===id)))
      return followCase();
    const own=generation;
    let restore=null,warning="";
    if (id!==null) {
      index=entries.findIndex(row=>row.id===id);
      try { restore=await restoreWave(id,own); }
      catch (err) { warning=err.message+" 已保留当前波次，可重新选择筛选条件或手动核验。"; }
    }
    if (own!==generation) return;
    const i=id===null?0:entries.findIndex(row=>row.id===id);
    if (i<0) throw Error("这个波次没有登记到当前复盘册。");
    await openCase(i,restore);
    if (warning && before?.id===id) notice(warning);
  } catch (err) { notice(err.message); }
}
el("match").addEventListener("change",()=>openCase(entries.findIndex(e=>String(e.match)===el("match").value)));
el("moment").addEventListener("change",()=>openCase(entries.findIndex(e=>e.id===el("moment").value)));
el("prev").addEventListener("click",()=>openCase(index-1));
el("next").addEventListener("click",()=>openCase(index+1));
el("time").addEventListener("input",()=>{++seekRevision; setStep(Number(el("time").value));});
el("at-decision").addEventListener("click",()=>{++seekRevision; setStep(nearest(before.t));});
el("back-to-map").addEventListener("click",()=>el("map").scrollIntoView({block:"center"}));
el("at-pull").addEventListener("click",()=>{
  const i=frames.findIndex(frame=>frame.t===after?.pull?.t);
  if (i>=0) setStep(i);
});
el("at-access").addEventListener("click",()=>setStep(nearest(after.access.t)));
el("at-meeting").addEventListener("click",()=>{const i=frames.findIndex(f=>f.t>=after.meeting.t); if (i>=0) setStep(i);});
for (const mode of ["world","local"]) el(mode).addEventListener("click",()=>{
  ++cameraRevision;
  fullMap=mode==="world"; el("world").setAttribute("aria-pressed",String(fullMap));el("local").setAttribute("aria-pressed",String(!fullMap));setStep(step);
});
el("reveal").addEventListener("click",()=>reveal());
el("summary-button").addEventListener("click",toggleSummary);
el("filter-button").addEventListener("click",beginFilter);
el("category").addEventListener("change",()=>{if(filtered)filterCases();});
el("blind").addEventListener("click",returnBlind);
window.addEventListener("resize",draw);
start();
