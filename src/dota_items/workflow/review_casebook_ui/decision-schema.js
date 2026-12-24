"use strict";

// Check the exact public projection before creating any DOM, including hidden details.
// The server owns context digests. The browser binds every reply to its selection and stage.
const DecisionRecords = (() => {
  const trips=typeof module!=="undefined" ? require("./decision-trips.js") : DecisionTrips;
  const schema = "transition-decision/2";
  const digest = x => typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
  const pair = a => Array.isArray(a) && a.length === 2 && a.every(Number.isFinite);
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const scalar = n => Number.isFinite(n) && n >= 0;
  const flag = x => typeof x === "boolean";
  const entity = a => pair(a) && a.every(count) && a[0] < 16384 && a[1] < 262144;
  const eq = (a,b) => a === b || pair(a) && pair(b) && a[0] === b[0] && a[1] === b[1];
  const same = (a,b) => !!a && !!b && eq(a.entity,b.entity) && a.team === b.team && a.kind === b.kind;
  const exact = (o,names) => {
    const keys = names.split(" ");
    return o !== null && typeof o === "object" && !Array.isArray(o) &&
      Object.keys(o).length === keys.length && keys.every(key => Object.hasOwn(o,key));
  };
  const target = t => exact(t,"entity team kind") && entity(t.entity) &&
    (t.kind === "neutral" ? t.team === 4 : [2,3].includes(t.team) && ["hero","lane","siege"].includes(t.kind));
  const list = (a,test) => Array.isArray(a) && a.every(test);
  const sorted = a => a.every((x,i) => !i || x > a[i-1]);
  const sameStamp = (a,b) => a.second === b.second && a.tick === b.tick && a.net_tick === b.net_tick;
  const ordered = (a,b) => a.second <= b.second && count(a.tick) && count(b.tick) &&
    a.tick < b.tick && a.net_tick <= b.net_tick;
  const clock = a => count(a.second) && (a.tick === null ? a.net_tick === null : count(a.tick) && count(a.net_tick));
  const base = "schema number selection_id stage case_id ";
  const identity = "match_id player_slot hero_id npc_name observer_team patch build source_identity protocol_version";
  const fields = "second tick net_tick entity position";
  const values = " status health mana last_hits";
  const amounts = ["lane_gold","neutral_gold","damage_dealt","damage_received"];
  const missing = ["outside_transition","truncated","missing_frame","unknown_life","missing_position",
    "entity_changed","jump","missing_hits","uncorroborated","conflict","incomplete_log","partial_amounts"];
  const lifeLabels = {
    missing_frame:"缺少采样帧",missing_entity_manager:"单位记录中断",missing_player:"找不到本人",
    hidden:"当时不可见",visibility_unknown:"可见性不明",entity_unknown:"实体未确认",life_unknown:"生存状态未知",
    dying:"濒死",dead:"死亡",health_unconfirmed:"生命值未确认",position_unknown:"存活，位置未知",located:"存活"
  };

  function check(ok) {
    if (!ok) throw new Error("Invalid decision record");
  }

  const income = (typeof module !== "undefined" ? require("./decision-income.js") : decisionIncomeChecks)(
    {check,exact,count,entity,eq,target,same,ordered,fits}
  );

  // Compare only the layers already revealed. A single receive tick cannot
  // belong to two different network ticks, even inside one sampled second.
  function sharedClock(point,activity,result) {
    const stamps = [point.actor,...point.last_seen];
    const first = new Set([point.actor.tick]);
    if (activity?.order) stamps.push(activity.order);
    for (const layer of [activity,result]) {
      if (!layer) continue;
      for (const row of layer.positions ?? layer.samples) {
        stamps.push(row);
        first.add(row.tick);
      }
      for (const e of layer.events) {
        stamps.push(e.start,e.end,e.known);
        if (e.received) stamps.push(e.received);
      }
    }
    if (result) for (const link of result.links) stamps.push(link);
    if (result?.attack_income) for (const row of result.attack_income.records) stamps.push(row.at);
    if (result?.neutral_evidence) for (const row of result.neutral_evidence.intervals) {
      for (const packet of row.receipts) stamps.push(packet.received);
    }
    const sequence = stamps.filter(s => s.tick !== null).sort((a,b) => a.tick-b.tick);
    check(sequence.every((s,i) => !i || sameStamp(sequence[i-1],s) ||
      ordered(sequence[i-1],s) && (sequence[i-1].second !== s.second || !first.has(s.tick))));
  }

  function catalog(data) {
    check(exact(data,"schema items") && data.schema === schema && list(data.items,(s,i) =>
      exact(s,"number selection_id match_id player_slot second team hero_id") && s.number === i+1 &&
      digest(s.selection_id) && count(s.match_id) && s.match_id > 0 && count(s.hero_id) && s.hero_id > 0 &&
      [2,3].includes(s.team) && count(s.player_slot) && s.player_slot%128 < 5 &&
      Math.floor(s.player_slot/128) === s.team-2 && count(s.second) && s.second >= 600 && s.second < 900 &&
      (!i || data.items[i-1].second <= s.second)));
    check(data.items.length && new Set(data.items.map(s => s.selection_id)).size === data.items.length);
    return data.items;
  }

  function sample(a) {
    const unbound = ["missing_frame","missing_entity_manager","missing_player","hidden","visibility_unknown","entity_unknown"];
    const alive = ["located","position_unknown"].includes(a.status);
    check(typeof a.status === "string" && Object.hasOwn(lifeLabels,a.status) && clock(a) &&
      (a.tick === null) === (a.status === "missing_frame") &&
      (unbound.includes(a.status) ? a.entity === null : entity(a.entity)) &&
      (a.status === "located" ? pair(a.position) : a.position === null) &&
      (alive ? scalar(a.health) && a.health > 0 && (a.mana === null || scalar(a.mana)) &&
        (a.last_hits === null || count(a.last_hits)) : a.health === null && a.mana === null && a.last_hits === null));
  }

  const routes = {
    stay_lane:["lane_resource_present","lane_accessible","lane_clearance_feasible","lane_exit_feasible"],
    move_to_jungle:["camp_resource_present","jungle_route_reachable","camp_clearance_feasible","jungle_exit_feasible"]
  };
  const extra = ["skill_resources","attack_ready","uncontested","safe","continuation"];
  // This synthetic protocol has no pathfinding, verified clear time or safety certificate.
  const reasons = {
    visible_resource:["units","met"], no_visible_stock:["units","unknown"], not_alive_now:["actor","unmet"],
    already_in_area:["geometry","met"], no_route:["geometry","unknown"], no_location:["geometry","unknown"],
    no_clear_time:["actor","unknown"], no_exit_route:["geometry","unknown"],
    slot_only:["readiness"], attack_state_only:["readiness"], ally_visible:["units","unknown"],
    competition_unknown:["units","unknown"], enemy_visible:["units","unknown"], threat_unknown:["units","unknown"],
    future_stock_unknown:["geometry","unknown"]
  };

  function candidates(o) {
    const {actor:a,candidate_actions:rows,camp,readiness:rdy} = o;
    const inside = a.position && camp &&
      Math.hypot(a.position[0]-camp.center[0],a.position[1]-camp.center[1]) <= camp.radius;
    const down = ["dying","dead"].includes(a.status);
    const hero = team => o.units.some(u => u.target.kind === "hero" && u.target.team === team);
    const attack = rdy?.attack_ready == null ? "unknown" : rdy.attack_ready ? "met" : "unmet";
    const cost = rdy?.mana_cost != null && a.mana != null;
    const skill = rdy?.learned === false || rdy?.cooldown_s > 0 || cost && a.mana < rdy.mana_cost ? "unmet" :
      rdy?.learned && rdy.cooldown_s === 0 && cost ? "met" : "unknown";
    check(Array.isArray(rows) && rows.length === 2);
    rows.forEach((r,i) => {
      check(exact(r,"action_type feasibility_status conditions resource_entities nearest_resource_distance") &&
        r.action_type === Object.keys(routes)[i]);
      const expected = [...routes[r.action_type],...extra];
      check(list(r.conditions,(c,j) => {
        if (!exact(c,"name status reason source second tick") || c.name !== expected[j] ||
            c.second !== a.second || c.tick !== a.tick || typeof c.reason !== "string" ||
            !Object.hasOwn(reasons,c.reason)) return false;
        const [source,status] = reasons[c.reason];
        return source === c.source && (status ? c.status === status : [4,5].includes(j)) &&
          ["met","unmet","unknown"].includes(c.status);
      }) && r.conditions.length === expected.length);
      const resources = o.units.filter(u => i === 0 ? o.wave.some(t => same(t,u.target)) :
        u.target.kind === "neutral" && camp &&
        Math.hypot(u.position[0]-camp.center[0],u.position[1]-camp.center[1]) <= camp.radius);
      check(list(r.resource_entities,(e,k) => entity(e) && eq(e,resources[k]?.target.entity)) &&
        resources.length === r.resource_entities.length &&
        r.conditions[0].status === (resources.length ? "met" : "unknown"));
      const nearest = r.nearest_resource_distance;
      if (resources.length && a.position) {
        const d = Math.min(...resources.map(u => Math.hypot(a.position[0]-u.position[0],a.position[1]-u.position[1])));
        check(scalar(nearest) && Math.abs(d-nearest) <= 1e-9);
      } else check(nearest === null);
      const why = [
        resources.length ? "visible_resource" : "no_visible_stock",
        down ? "not_alive_now" : i && inside ? "already_in_area" : a.position ? "no_route" : "no_location",
        down ? "not_alive_now" : "no_clear_time", "no_exit_route","slot_only","attack_state_only",
        hero(a.player.observer_team) ? "ally_visible" : "competition_unknown",
        hero(5-a.player.observer_team) ? "enemy_visible" : "threat_unknown", "future_stock_unknown"
      ];
      check(r.conditions.every((c,k) => c.reason === why[k]) &&
        r.conditions[4].status === skill && r.conditions[5].status === attack);
      const needed = r.conditions.filter((_,k) => k !== 4 && k !== 5);
      check(r.feasibility_status === (needed.some(c => c.status === "unmet") ? "unmet" : "unknown") &&
        r.conditions[3].status === "unknown" && r.conditions.slice(6).every(c => c.status === "unknown"));
    });
  }

  function observation(o,s) {
    check(exact(o,base+"actor units focus wave camp readiness last_seen unit_feed decision_type role candidate_actions observation_window") &&
      o.decision_type === "transition_snapshot" && o.role === "unknown" && flag(o.unit_feed) &&
      eq(o.observation_window,[s.second,s.second]) && exact(o.actor,"player "+fields+values));
    const {actor:a,units,focus,wave,camp,readiness:r} = o, p = a.player;
    check(exact(p,identity) && p.protocol_version === "transition-player/1" &&
      p.patch === "7.42a" && p.build === 6999 && digest(p.source_identity) &&
      typeof p.npc_name === "string" && /^npc_dota_hero_[a-z0-9_]+$/.test(p.npc_name) &&
      p.match_id === s.match_id && p.player_slot === s.player_slot && a.second === s.second &&
      p.observer_team === s.team && p.hero_id === s.hero_id);
    sample(a);
    check(list(units,u => exact(u,"target position health") && target(u.target) && pair(u.position) &&
      scalar(u.health) && u.health > 0 && (o.unit_feed || u.target.kind === "hero") &&
      u.target.entity[0] !== a.entity?.[0]) && sorted(units.map(u => u.target.entity[0])) &&
      (!["missing_frame","missing_entity_manager"].includes(a.status) || !units.length && !o.unit_feed));
    const lane = t => target(t) && ["lane","siege"].includes(t.kind) && t.team !== s.team &&
      units.some(u => same(t,u.target));
    check((focus === null || a.position && lane(focus)) && list(wave,lane) && sorted(wave.map(t => t.entity[0])));
    check(list(o.last_seen,x => exact(x,"target position second tick net_tick") && target(x.target) &&
      x.target.kind === "hero" && x.target.team !== s.team && pair(x.position) && clock(x) &&
      x.second < a.second && ordered(x,a) && x.target.entity[0] !== a.entity?.[0] &&
      !units.some(u => u.target.entity[0] === x.target.entity[0])) && sorted(o.last_seen.map(x => x.target.entity[0])));
    check(camp === null || exact(camp,"site center radius") && count(camp.site) && pair(camp.center) &&
      scalar(camp.radius) && camp.radius > 0);
    if (r !== null) {
      check(a.health !== null && exact(r,"equipped_slots skill_slot learned cooldown_s mana_cost attack_ready") &&
        (r.equipped_slots === null || list(r.equipped_slots,count) && sorted(r.equipped_slots)) &&
        (r.skill_slot === null ? [r.learned,r.cooldown_s,r.mana_cost].every(x => x === null) : count(r.skill_slot)) &&
        [r.attack_ready,r.learned].every(x => x === null || flag(x)) &&
        [r.cooldown_s,r.mana_cost].every(x => x === null || scalar(x)));
    }
    candidates(o);
  }

  function track(rows,a,prior,span=12) {
    const result = !!prior;
    const keys = fields+" connection displacement"+(result ? values : "");
    check(Array.isArray(rows) && rows.length && rows.length <= (result ? 31 : span+1));
    let prevClock = null, counter = null;
    rows.forEach((r,i) => {
      check(exact(r,keys) && r.second === a.second+i && r.second < 900 && clock(r) &&
        (r.entity === null || entity(r.entity) && r.tick !== null) &&
        (r.position === null || r.entity && pair(r.position)));
      if (r.tick !== null) {
        check(!prevClock || ordered(prevClock,r));
        prevClock = r;
      }
      if (result) {
        sample(r);
        if (r.last_hits !== null) {
          check(counter === null || r.last_hits >= counter);
          counter = r.last_hits;
        }
        if (!i) check(values.trim().split(" ").every(k => a[k] === r[k]));
      }
      const other = i ? prior?.positions[i] : a;
      if (other) check(sameStamp(other,r) && eq(other.position,r.position) && eq(other.entity,r.entity));
      const left = rows[i-1], changed = left?.entity && r.entity && !eq(left.entity,r.entity);
      const delta = left?.position && r.position && r.position.map((v,k) => v-left.position[k]);
      const kind = !i ? "initial" : changed ? "entity_changed" : !delta ? "gap" :
        Math.hypot(...delta) > 700 ? "jump" : "continuous";
      check(r.connection === kind && eq(r.displacement,kind === "continuous" ? delta : null));
    });
  }

  const actionSources = {
    actor:["position_available","position_lost","entity_changed","displacement_jump","stationary"],
    wave:["approach_wave","move_away_from_wave","leave_wave_area","enter_wave_area","return_to_wave",
      "wave_moved_out","wave_moved_in","wave_no_longer_observable"],
    lane:["approach_wave","move_away_from_wave","leave_wave_area","enter_wave_area","return_to_wave"],
    camp:["approach_camp","enter_camp_area","leave_camp_area","camp_at_start"],
    units:["enemy_visible","enemy_visibility_lost","enemy_approaching","ally_approaching","neutral_observed"],
    event_log:["attack_lane_creep","attack_hero","attack_neutral","attack_cancelled","cast"]
  };
  const resultSources = {
    life:["dying_observed","dead_observed","health_decreased","respawn_observed"],
    event_log:[...amounts,"death","camp_clear","camp_empty","neutral_damage","competing_damage"]
  };
  const phases = {
    lane_attack:"attack_lane_creep", left_wave:"leave_wave_area", toward_camp:"approach_camp",
    inside_camp:"enter_camp_area", neutral_attack:"attack_neutral", stationary:"stationary",
    combat_contact:"attack_hero damage_dealt damage_received", neutral_credit:"neutral_gold",
    lane_credit:"lane_gold", back_to_wave:"return_to_wave", interrupted:"entity_changed position_lost displacement_jump",
    return_after_clear:"return_to_wave"
  };
  const phasedKinds = new Set(Object.values(phases).flatMap(names => names.split(" ")));

  // Later creep positions are not in this response. Check only membership,
  // timing, actor continuity and the direction of the reported displacement.
  function waveMovement(e,rows,i) {
    const span = e.end.second-e.start.second, d = e.change;
    if (e.kind === "wave_no_longer_observable") return check(span === 1 && d === null);
    const trend = ["approach_wave","move_away_from_wave"].includes(e.kind);
    check(d && span === (trend ? 2 : 1) && rows[i].connection === "continuous" &&
      (!trend || rows[i-1].connection === "continuous"));
    const away = ["move_away_from_wave","leave_wave_area","wave_moved_out"].includes(e.kind);
    const direction = away ? 1 : -1;
    check(direction*(d.player+d.reference) > 0 &&
      direction*(e.kind.startsWith("wave_moved_") ? d.reference : d.player) > 0);
  }

  function fixedLane(events,rows,lane) {
    const actual=events.filter(e=>e.source==="lane");
    if (!lane) return check(!actual.length);
    const radius=r=>Math.hypot(r.position[0]-lane[0],r.position[1]-lane[1]);
    let away=false,streak=0,sign=0;
    function requireStep(k,a,b) {
      const index=actual.findIndex(e=>e.kind===k && sameStamp(e.start,a) && sameStamp(e.end,b));
      check(index>=0);
      const e=actual.splice(index,1)[0];
      check(e.change?.reference===0 && Math.abs(e.change.player-(radius(b)-radius(a)))<1e-7);
    }
    for (let i=1;i<rows.length;i++) {
      const a=rows[i-1],b=rows[i];
      if (b.connection!=="continuous") {away=false;streak=sign=0;continue;}
      const before=radius(a),now=radius(b),direction=Math.sign(now-before);
      streak=sign===direction ? streak+1 : 1;
      sign=direction;
      if (streak===2 && sign) requireStep(sign>0 ? "move_away_from_wave" : "approach_wave",rows[i-2],b);
      if (before<=500 && now>500) {requireStep("leave_wave_area",a,b);away=true;}
      if (before>500 && now<=500) {requireStep(away?"return_to_wave":"enter_wave_area",a,b);away=false;}
    }
    check(!actual.length);
  }

  // Recheck facts derivable from the already revealed point and actor samples.
  // No result records or later unit positions are required for these checks.
  function sampledActivity(o,point) {
    const {positions:rows,events} = o, {camp,actor} = point;
    fixedLane(events,rows,point.practice?.timeline?.lane);
    const contacts = new Map(point.units.filter(u => u.target.kind === "neutral" ||
      u.target.kind === "hero" && u.target.team !== actor.player.observer_team)
      .map(u => [u.target.entity[0],u.target]));
    const motion = new Set(), seen = new Map(), neutrals = new Map();
    for (const e of events) {
      if (e.source === "event_log") continue;
      check(sameStamp(e.known,e.end) && sameStamp(e.start,rows[e.start.second-actor.second]) &&
        sameStamp(e.end,rows[e.end.second-actor.second]) && (e.status === "unknown" || e.end.tick !== null));
      if (e.source === "actor" || e.source === "camp") {
        const key = [e.kind,e.start.second,e.end.second,e.site].join("/");
        check(!motion.has(key));
        motion.add(key);
      } else if (e.source === "wave") {
        check(point.wave.length && !point.practice?.timeline?.lane);
        waveMovement(e,rows,e.end.second-actor.second);
      } else if (e.source==="lane") {
        check(point.practice?.timeline?.lane);
      } else {
        const index = e.target.entity[0], previous = seen.get(index);
        const span = e.end.second-e.start.second;
        if (e.end.second === actor.second) {
          check(["enemy_visible","neutral_observed"].includes(e.kind) && same(e.target,contacts.get(index)));
          contacts.delete(index);
        }
        if (e.kind === "enemy_visible") {
          check(!previous && span === 0);
          seen.set(index,e);
        } else if (e.kind === "neutral_observed") {
          // A single sample cannot contain two copies or serials of one entity index.
          check(span === 0 && neutrals.get(index) !== e.known.tick);
          neutrals.set(index,e.known.tick);
        } else {
          check(span === 1 && (e.kind === "ally_approaching" ||
            same(previous?.target,e.target) && previous.end.second <= e.start.second));
          if (e.kind === "enemy_visibility_lost") seen.delete(index);
          else check(rows[e.end.second-actor.second].connection === "continuous");
        }
      }
    }
    check(!contacts.size);
    const expect = (kind,start,end=start,site) => check(motion.delete([kind,start.second,end.second,site].join("/")));
    if (actor.position) expect("position_available",actor);
    let bound = actor.entity ? actor : null, stationary = 0;
    const camps = [camp,...(point.practice?.timeline?.camps??[])].filter(Boolean);
    if (actor.position) for (const c of camps)
      if (Math.hypot(actor.position[0]-c.center[0],actor.position[1]-c.center[1])<=c.radius)
        expect("camp_at_start",actor,actor,c.site);
    const approaching = new Map();
    for (let i=1;i<rows.length;i++) {
      const a = rows[i-1], b = rows[i];
      if (b.entity) {
        if (bound && !eq(bound.entity,b.entity)) expect("entity_changed",bound,b);
        bound = b;
      }
      if (b.connection !== "continuous") {
        stationary = 0;
        approaching.clear();
        if (b.connection === "jump") expect("displacement_jump",a,b);
        if (a.position && !b.position) expect("position_lost",a,b);
        if (!a.position && b.position) expect("position_available",b);
        continue;
      }
      stationary = eq(a.position,b.position) ? stationary+1 : 0;
      if (stationary === 2) expect("stationary",rows[i-2],b);
      for (const c of camps) {
        const distance = r => Math.hypot(r.position[0]-c.center[0],r.position[1]-c.center[1]);
        const from=distance(a), to=distance(b);
        const streak=to<from ? (approaching.get(c.site)??0)+1 : 0;
        approaching.set(c.site,streak);
        if (streak===2) expect("approach_camp",rows[i-2],b,c.site);
        if (from>c.radius && to<=c.radius) expect("enter_camp_area",a,b,c.site);
        if (from<=c.radius && to>c.radius) expect("leave_camp_area",a,b,c.site);
      }
    }
    check(!motion.size);
  }

  function fits(t,rows) {
    if (!clock(t)) return false;
    const i = t.second-rows[0].second, left = rows[i];
    if (!left) return false;
    if (sameStamp(t,left)) return true;
    const next = rows.slice(i+1).find(x => x.tick !== null);
    return next && ordered(left,t) && ordered(t,next);
  }

  function checkEventTarget(e,team) {
    const t = e.target;
    switch (e.kind) {
      case "attack_lane_creep": case "lane_gold":
        return t && ["lane","siege"].includes(t.kind) && t.team === 5-team;
      case "attack_cancelled": return t && t.team!==team;
      case "neutral_damage": case "competing_damage":
      case "neutral_observed": case "attack_neutral": case "neutral_gold":
        return t?.kind === "neutral";
      case "enemy_visible": case "enemy_visibility_lost": case "enemy_approaching":
      case "damage_dealt": case "damage_received": case "attack_hero":
        return t?.kind === "hero" && t.team === 5-team;
      case "ally_approaching":
        return t?.kind === "hero" && t.team === team;
      default:
        return t === null;
    }
  }

  function lifeEvents(records,rows) {
    // These entries are derived directly from samples, independently of damage and death logs.
    const entries = records.filter(e => e.source === "life");
    let index = 0;
    function expect(kind,start,end,value = null) {
      const e = entries[index++];
      check(e?.kind === kind && sameStamp(e.start,start) && sameStamp(e.end,end) &&
        sameStamp(e.known,end) && e.amount === value);
    }
    rows.slice(1).forEach((r,i) => {
      const left = rows[i], sameEntity = left.entity && eq(left.entity,r.entity);
      const state = life(r);
      if (["dying","dead"].includes(state) && (!sameEntity || state !== life(left)))
        expect(state+"_observed",r,r);
      if (sameEntity && r.health !== null && left.health > r.health)
        expect("health_decreased",left,r,left.health-r.health);
      if (sameEntity && life(left) === "dead" && state === "alive")
        expect("respawn_observed",left,r);
    });
    check(index === entries.length);
  }

  function events(o,rows,prior,point) {
    const sources = prior ? resultSources : actionSources;
    const lookup = new Map(prior?.events.map(e => [e.event_id,e]));
    const failures = {
      displacement_jump:"cause_unknown", position_lost:"unlocated",
      wave_no_longer_observable:"members_unobserved", enemy_visibility_lost:"no_current_contact"
    };
    check(Array.isArray(o.events) && Array.isArray(o.episodes) && o.episodes.length);
    const before = (a,b) => sameStamp(a,b) || ordered(a,b) ||
      (a.tick === null || b.tick === null) && a.second < b.second;
    const stamp = t => exact(t,"second tick net_tick") && fits(t,rows);
    // Ordinals belong to one event log and occurrence tick. Two independent
    // layers can legitimately use the same number, even in the same packet.
    const loggedKeys = new Set();
    let previousLog;
    o.events.forEach((e,i) => {
      const hasAttack = Object.hasOwn(e,"attack");
      const received=Object.hasOwn(e,"received"), site=Object.hasOwn(e,"site");
      const rival=e.kind==="competing_damage", logged=e.source==="event_log";
      const required=e.source==="camp" || ["camp_empty","camp_clear"].includes(e.kind);
      check((!hasAttack || !prior) &&
        exact(e,"event_id kind source entity target start end known status missing_reason amount change ordinal"+
          (hasAttack ? " attack" : "")+(received ? " received" : "")+
          (site ? " site" : "")+(rival ? " contributor" : "")) &&
        digest(e.event_id) && !lookup.has(e.event_id) && typeof e.source === "string" &&
        Object.hasOwn(sources,e.source) && sources[e.source].includes(e.kind) &&
        (e.target === null || target(e.target)) && checkEventTarget(e,point.actor.player.observer_team) &&
        stamp(e.start) && stamp(e.end) && stamp(e.known) &&
        before(e.start,e.end) && before(e.end,e.known) && (!i || before(o.events[i-1].known,e.known)) &&
        eq(e.entity,rows[e.end.second-rows[0].second].entity));
      check((!required || site) && (!site || (required || logged && e.target?.kind==="neutral") &&
        [point.camp,...(point.practice?.timeline?.camps??[])].some(c=>c && c.site===e.site)) &&
        (!received || logged && stamp(e.received) && count(e.received.tick) &&
          before(e.end,e.received) && before(e.received,e.known)) &&
        (!rival || target(e.contributor) && e.contributor.kind==="hero" &&
          ![e.entity[0],e.target.entity[0]].includes(e.contributor.entity[0])));
      const failure = failures[e.kind] || null;
      if (logged && e.target && e.end.second === point.actor.second)
        check(point.units.some(u => same(e.target,u.target)));
      check(e.status === (failure ? "unknown" : "observed") && e.missing_reason === failure &&
        (logged ? entity(e.entity) && count(e.ordinal) && ordered(rows[0],e.end) &&
          sameStamp(e.start,e.end) && count(e.known.tick) : e.ordinal === null) &&
        (amounts.includes(e.kind) || ["health_decreased","neutral_damage","competing_damage"].includes(e.kind)
          ? scalar(e.amount) && e.amount > 0 && (!e.kind.endsWith("_gold") || count(e.amount)) : e.amount === null) &&
        (e.change === null || ["lane","wave"].includes(e.source) && exact(e.change,"player reference") &&
          Number.isFinite(e.change.player) && Number.isFinite(e.change.reference)));
      if (logged) {
        const key=e.end.tick+"/"+e.ordinal;
        check(!loggedKeys.has(key));
        loggedKeys.add(key);
        if (previousLog && e.known.tick===previousLog.known.tick)
          check(e.end.tick>previousLog.end.tick ||
            e.end.tick===previousLog.end.tick && e.ordinal>previousLog.ordinal);
        previousLog=e;
      }
      lookup.set(e.event_id,e);
    });
    if (prior) lifeEvents(o.events,rows);
    // The result may add facts, but cannot silently drop or shuffle the earlier actions.
    const all = [...lookup.values()].sort((a,b) =>
      a.known.second-b.known.second || (a.known.tick ?? 0)-(b.known.tick ?? 0));
    const sequence = all.filter(e => phasedKinds.has(e.kind));
    const returns = trips.confirmedReturns(lookup,eq);
    check(o.episodes.length === (sequence.length || 1));
    for (const [i,p] of o.episodes.entries()) {
      check(exact(p,"phase known evidence") && list(p.evidence,k => lookup.has(k)));
      if (p.phase === "unknown") {
        check(!sequence.length && !p.evidence.length && p.known === null);
        continue;
      }
      const last = lookup.get(p.evidence.at(-1));
      check(last && last === sequence[i] && typeof p.phase === "string" && Object.hasOwn(phases,p.phase) &&
        p.evidence.length === (p.phase === "return_after_clear" ? 2 : 1) &&
        phases[p.phase].split(" ").includes(last.kind) && exact(p.known,"second tick net_tick") &&
        sameStamp(p.known,last.known));
      check((p.phase === "return_after_clear") === returns.has(last));
      if (returns.has(last)) check(prior && returns.get(last) === p.evidence[0]);
    }
  }

  function action(o,point) {
    const a = point.actor, r = o.order;
    check(exact(o,base+"source_present order_status order start_second order_stop_exclusive span detector positions events episodes") &&
      o.span === (point.practice?.timeline?.span??12) && [12,30].includes(o.span) &&
      o.start_second === a.second && o.order_stop_exclusive === a.second+3);
    track(o.positions,a,null,o.span);
    check(o.source_present || o.positions.length === 1 && r === null);
    if (r === null) check(o.order_status === "missing");
    else check(o.order_status === "recorded" && exact(r,"entity second tick net_tick kind target destination") &&
      entity(r.entity) && eq(a.entity,r.entity) && ordered(a,r) && fits(r,o.positions) &&
      r.second < o.order_stop_exclusive && eq(o.positions[r.second-a.second].entity,r.entity) &&
      (r.kind === "attack" && r.destination === null && target(r.target) &&
        point.units.some(u => same(u.target,r.target)) ||
       r.kind === "move" && r.target === null && pair(r.destination)));
    events(o,o.positions,null,point);
    sampledActivity(o,point);
    income.releases(point,o);
  }

  function links(rows,point) {
    const a = point.actor, f = point.focus, end = a.second+8, ids = new Set();
    check(Array.isArray(rows));
    for (const l of rows) {
      check(exact(l,"reference module player actor_entity second tick net_tick start end target members "+
        "same_second exact_tick same_target in_wave same_window overlap_samples covers") &&
        digest(l.reference) && !ids.has(l.reference) && ["whole_wave","assessment","last_hit","arrival"].includes(l.module) &&
        exact(l.player,identity) && Object.keys(a.player).every(k => l.player[k] === a.player[k]) &&
        entity(l.actor_entity) && eq(l.actor_entity,a.entity) && clock(l) && count(l.tick) && count(a.tick) &&
        (ordered(a,l) || ordered(l,a) || sameStamp(l,a)) && count(l.start) && count(l.end) &&
        l.start <= l.second && l.second <= l.end && (l.target === null || target(l.target)) &&
        list(l.members,t => target(t) && ["lane","siege"].includes(t.kind)) && sorted(l.members.map(t => t.entity[0])) &&
        l.same_second === (l.second === a.second) && l.exact_tick === sameStamp(l,a) &&
        l.same_target === (f && l.target ? same(l.target,f) : null) &&
        l.in_wave === (f && l.members.length ? l.members.some(t => same(f,t)) : null) &&
        l.same_window === (l.start === a.second && l.end === end) &&
        l.covers === (l.start <= a.second && l.end >= end) &&
        l.overlap_samples === Math.max(0,Math.min(end,l.end)-Math.max(a.second,l.start)+1));
      ids.add(l.reference);
    }
  }

  const life = r => r?.health > 0 ? "alive" : ["dying","dead"].includes(r?.status) ? r.status : "unknown";
  function deathFacts(rows,seen,complete) {
    // A missing entry contradicts a complete log only on a continuous life episode.
    let conflict = false, living = null;
    for (const r of rows) {
      const state = life(r);
      if (state === "alive") living = r;
      else if (state === "unknown" || !eq(living?.entity,r.entity)) living = null;
      if (state === "dead") {
        if (complete && living && !seen.some(e => eq(e.entity,r.entity) &&
            living.tick <= e.end.tick && e.end.tick <= r.tick)) conflict = true;
        living = null;
      }
    }
    const corroborated = seen.filter(e => {
      const i = e.end.second-rows[0].second, prev = rows[i-1], now = rows[i];
      // A body already observed dead cannot confirm a later event.
      if (life(now) === "dead" && (now.tick < e.end.tick ||
          life(prev) === "dead" && eq(prev.entity,e.entity))) return false;
      const pair = rows.slice(i,i+2);
      if (pair.length === 2 && pair.every(s => eq(s.entity,e.entity) && life(s) === "alive"))
        conflict = true;
      return pair.some(s => eq(s.entity,e.entity) && ["dying","dead"].includes(life(s)));
    });
    const status = conflict ? "conflict" : corroborated.length !== seen.length ? "uncorroborated" :
      seen.length ? "confirmed" : complete ? "none_recorded" : "incomplete_log";
    return {status,earliest:corroborated.sort((x,y) => x.end.tick-y.end.tick)[0]};
  }

  // Each window has its own evidence cutoff. Never use the 30s result to fill a 6s gap.
  function windowRecord(w,h,body) {
    const rows = body.samples.slice(0,h+1), a = rows[0], last = rows.at(-1), end = rows[h];
    const located = rows.filter(x => x.position).length;
    const frames = rows.filter(x => x.tick !== null).length;
    const valid = body.events.filter(e => e.known.second < last.second ||
      last.tick !== null && e.known.tick !== null && e.known.tick <= last.tick);
    const health = rows.flatMap(s => s.health === null ? [] : [s.health]);
    const hits = end && a.last_hits !== null && end.last_hits !== null && rows.every(s => eq(s.entity,a.entity)) ?
      end.last_hits-a.last_hits : null;
    let lower = 0;
    rows.slice(1).forEach((s,i) => {
      if (eq(s.entity,rows[i].entity) && s.last_hits !== null && rows[i].last_hits !== null)
        lower += s.last_hits-rows[i].last_hits;
    });
    check(exact(w,"span start end last_sample sample_count observed_frames observation_complete death_log_complete "+
      "located continuous_positions life_start life_end minimum_observed_hp last_hit_delta last_hit_lower_bound "+
      "amounts death_event_observed first_confirmed_death first_confirmed_at death_evidence missing") &&
      w.span === h && w.start === a.second && w.end === a.second+h && w.sample_count === rows.length &&
      w.last_sample === last.second && w.observed_frames === frames && w.located === located &&
      w.observation_complete === (frames === h+1) &&
      w.continuous_positions === (frames === h+1 && rows.slice(1).every(r => r.connection === "continuous")) &&
      w.life_start === life(a) && w.life_end === life(end) &&
      w.minimum_observed_hp === (health.length ? Math.min(...health) : null) &&
      w.last_hit_delta === hits && w.last_hit_lower_bound === (lower || null) &&
      list(w.missing,m => missing.includes(m)) && new Set(w.missing).size === w.missing.length);
    check(exact(w.amounts,amounts.join(" ")));
    const covered = end && end.tick !== null && a.tick !== null;
    for (const kind of amounts) {
      const record = w.amounts[kind], sum = valid.filter(e => e.kind === kind).reduce((n,e) => n+e.amount,0);
      check(Number.isFinite(sum) && exact(record,"value complete") && flag(record.complete) && (!record.complete || covered) &&
        (sum || record.complete ? scalar(record.value) && Math.abs(record.value-sum) <= 1e-10*Math.max(1,sum) :
          record.value === null));
    }
    check(!body.events.some(e => e.source === "event_log" && e.end.tick <= end?.tick &&
      end.tick < e.known.tick && (e.kind === "death" ? w.death_log_complete : w.amounts[e.kind]?.complete)));
    const seen = valid.filter(e => e.kind === "death");
    const first = w.first_confirmed_death;
    check(flag(w.death_log_complete) && (!w.death_log_complete || covered));
    const {status,earliest} = deathFacts(rows,seen,w.death_log_complete);
    check(w.death_evidence === status && w.death_event_observed === (seen.length ? true :
        w.death_log_complete && status !== "conflict" ? false : null));
    check(earliest ? exact(first,"second tick net_tick") && sameStamp(first,earliest.end) : first === null);
    if (earliest) {
      const observed = rows.find(s => [earliest.end.second,earliest.end.second+1].includes(s.second) &&
        eq(s.entity,earliest.entity) && ["dying","dead"].includes(life(s)));
      const at = earliest.known.tick >= observed.tick ? earliest.known : observed;
      check(exact(w.first_confirmed_at,"second tick net_tick") && sameStamp(w.first_confirmed_at,at));
    } else check(w.first_confirmed_at === null);
    // Keep unknown, partial and conflicting channels independent.
    const changed = new Set(rows.flatMap(r => r.entity ? [r.entity.join("-")] : [])).size > 1;
    const flags = [!end && w.end >= 900,!end && w.end < 900,frames < rows.length,rows.some(r => life(r) === "unknown"),
      located < rows.length,changed,rows.some(r => r.connection === "jump"),hits === null,
      ...["uncorroborated","conflict","incomplete_log"].map(r => r === w.death_evidence),
      amounts.some(k => !w.amounts[k].complete)];
    check(missing.every((reason,i) => w.missing.includes(reason) === flags[i]));
  }

  // The optional class ledger has reception ticks and adjacent counters. It
  // cannot contain an attack, target, camp or pre-calculated interpretation.
  function neutralEvidence(body,actor) {
    const evidence = body.neutral_evidence;
    check(body.source_present && exact(evidence,"schema intervals") &&
      evidence.schema === "synthetic-neutral/1" && Array.isArray(evidence.intervals) &&
      evidence.intervals.length && evidence.intervals.length < body.samples.length &&
      !body.events.some(e => e.kind === "neutral_gold") &&
      !body.windows.some(w => w.amounts.neutral_gold.complete));
    const stamp = t => exact(t,"second tick net_tick") && clock(t) && count(t.tick);
    let previous = null, latest = null;
    for (const r of evidence.intervals) {
      check(exact(r,"player entity start end gold_before gold_after receipts") &&
        exact(r.player,identity) && Object.keys(actor.player).every(k => r.player[k] === actor.player[k]) &&
        entity(r.entity) && stamp(r.start) && stamp(r.end) && r.end.second === r.start.second+1 &&
        Array.isArray(r.receipts));
      for (const s of [r.start,r.end]) {
        const sample = body.samples[s.second-actor.second];
        check(sample && sameStamp(s,sample) && eq(sample.entity,r.entity));
      }
      if (previous) check(previous.end.second < r.start.second ||
        sameStamp(previous.end,r.start) && previous.gold_after === r.gold_before);
      previous = r;
      for (const value of [r.gold_before,r.gold_after]) if (value !== null) {
        check(count(value) && (latest === null || value >= latest));
        latest = value;
      }
      let last = null, damage = 0, gold = 0;
      for (const p of r.receipts) {
        check(exact(p,"received damage gold") && stamp(p.received) &&
          p.received.second === r.start.second && fits(p.received,body.samples) &&
          (!last || ordered(last,p.received)) &&
          [p.damage,p.gold].every(v => v === null || count(v) && v > 0) &&
          (p.damage !== null || p.gold !== null));
        damage += p.damage ?? 0;
        gold += p.gold ?? 0;
        last = p.received;
      }
      check(count(damage) && count(gold));
    }
  }

  function validate(body,stage,item,point,prior) {
    check(body.schema === schema && body.stage === stage && body.number === item.number &&
      body.selection_id === item.selection_id && digest(body.case_id));
    if (stage === "observation") {
      observation(body,item);
      return sharedClock(body);
    }
    check(body.case_id === point.case_id && body.detector === "synthetic-contact/1" &&
      flag(body.source_present) && item.selection_id === point.selection_id);
    if (stage === "action") {
      action(body,point);
      return sharedClock(point,body);
    }
    const separate = Object.hasOwn(body,"neutral_evidence");
    const attributed = Object.hasOwn(body,"attack_income");
    check(stage === "outcome" && prior.stage === "action" && prior.case_id === body.case_id &&
      exact(body,base+"source_present detector unchosen_outcome windows samples events episodes links"+
        (separate ? " neutral_evidence" : "")+(attributed ? " attack_income" : "")) &&
      body.unchosen_outcome === "unknown" && Array.isArray(body.windows) && body.windows.length === 4);
    track(body.samples,point.actor,prior);
    check(body.source_present || body.samples.length === 1 && !body.events.length && !body.links.length);
    events(body,body.samples,prior,point);
    [6,8,20,30].forEach((h,i) => windowRecord(body.windows[i],h,body));
    links(body.links,point);
    if (separate) neutralEvidence(body,point.actor);
    if (attributed) {
      income.result(point,prior,body);
      check(!body.attack_income.records.length ||
        !body.events.some(e=>["neutral_damage","competing_damage"].includes(e.kind)));
    }
    sharedClock(point,prior,body);
  }
  return {catalog,validate,check,same,digest,lifeLabels,exact,pair,count,entity,target,eq,list,missing};
})();
if (typeof module !== "undefined") module.exports = DecisionRecords;
