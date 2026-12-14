"use strict";

// Synthetic UI responses only. No archive, browser, image or server dependency.
const id = t => "9001-2-"+t;
const wave = t => ({id:id(t), match:9001, team:2, actor:"carry", t});
const uid = t => (t===90 ? 28 : t===60 ? 18 : 8)+"-1";
const hero_names = {carry:"合成一号位", friend:"合成队友", foe:"合成对手"};
const position = {x:0,y:-4000};
const actor = {...position,id:"carry",team:2,hp:540,max_hp:640,mana:220,max_mana:310,range:150};
const ally = {...actor,id:"friend",x:-140,y:-3830};
const foe = {...actor,id:"foe",team:3,x:320,y:-3870};
const terrain = {north_up:true,caption:"合成底图",bounds:{min_x:-8192,max_x:8192,min_y:-8192,max_y:8192}};

function scene(t) {
  const target = {id:uid(t),team:3,kind:"melee",x:100,y:-4000,hp:30,max_hp:500,range:150,
    distance:100,step:0,status:"in_range",hp_band:"within_low",damage:{low:50,high:65},
    risk:{unseen:4,enemies:[]}};
  const other = {...target,id:(Number.parseInt(uid(t),10)+1)+"-1",kind:"ranged",x:0,y:-4100,hp:40};
  const enemies = [{...foe,status:"visible",last:{...foe,t}},
    ...[1,2,3,4].map(n=>({id:"hidden"+n,status:"hidden",last:null}))];
  return {t,observed:true,actor,ally,heroes:[actor,ally,foe],enemies,neutrals:[],
    creeps:[{id:"2-1",team:2,x:50,y:-3950,kind:"melee",hp:300,max_hp:500},target,other],
    targets:[other,target]}; // Deliberately put the linked unit second.
}

function singlePair(t) {
  const key=id(t), fingerprint="single-"+key, label="本人补刀数增加";
  const at=scene(t), state=h=>({hero:h.id,hp:h.hp,alive:true});
  const context={id:key,t,tick:t*30,actor_state:state(actor),partner_state:state(ally),opponent_state:state(foe)};
  const clip={...wave(t),lane:"bot",partner:ally.id,opponent:foe.id,target:uid(t),frames:[at]};
  const focus={key:"farm",label:"能否保住补刀机会",text:"合成当秒距离。"};
  const claim={key:"farm",label,expected:true,text:"合成补刀预期。"};
  const assessment={id:key,fingerprint,focus,claims:[claim],plans:[{...claim,status:"available"}]};
  const text="合成八秒内补刀计数不变。", action={key:"farm",label,status:"not_observed",text};
  const review={id:key,start:t,end:t+8,fingerprint,
    focus:{...focus,text,status:"missed",action_status:action.status,action_text:text},
    checks:[{...claim,text,observed:false,verdict:"contradicted"}],
    actions:[action],goals:[{...action,status:"missed"}]};
  const observations={...context,start:t,end:t+8,start_tick:t*30,end_tick:(t+8)*30,
    last_hits:0,last_hit_increases:[],casts:[],damage:[],target_state:{t:t+8,status:"visible_alive",hp:30}};
  if (t===90) {
    context.actor_state.abilities=[{name:"learned",level:1,hidden:false,cd:.04,mana_cost:50}];
    observations.actor_state={hero:actor.id,hp:0,alive:false};
    observations.last_hits=null;
    observations.last_hit_increases=[{from_t:t+1,to_t:t+2,from_tick:(t+1)*30,to_tick:(t+2)*30,increase:1}];
    Object.assign(review.checks[0],{observed:true,verdict:"supported"});
    Object.assign(review.focus,{status:"met",action_status:"observed"});
    review.goals[0].status="met";
    action.status="observed";
    review.checks.push({key:"self_alive",label:"窗末本人存活",expected:true,observed:false,
      verdict:"contradicted",text:"窗末可见生命状态为死亡。"});
  }
  return [{id:key,case:clip,context,assessment},{id:key,review,observations}];
}

function wavePair(row) {
  const t=row.t, entry=t+30, fingerprint="wave-"+row.id;
  const action={label:"合成波次"},balance={own:{n:1,hp_units:0.6},enemy:{n:2,hp_units:0.14}};
  const claim={key:"meeting",label:"下波交汇",expected:"原地附近",text:"合成判断。"};
  const before={...row,lane:"bot",fingerprint,front:position,frames:[scene(t-2),scene(t)],
    action,balance,options:[{key:"push",label:"兵力",text:"合成当秒记录。"}],claims:[claim]};
  const after={...row,start:t,end:entry+1,before_sha256:fingerprint,action,balance,
    frames:[scene(entry-1),scene(entry),scene(entry+1)],meeting:{t:entry-1,x:80,y:-4000},
    access:{t:entry,enemy_id:uid(entry),text:"合成接线证据。"},evidence:[],
    checks:[{...claim,observed:claim.expected,verdict:"supported"}]};
  return [before,after];
}

function windowPair(row, frame) {
  const t=frame.t, fingerprint="window-"+row.id;
  const seconds=[t-1,t,t+1].map(s=>s===t ? frame : {...frame,t:s,targets:[],
    enemies:frame.enemies.map(e=>e.last?{...e,last:{...e.last,t:s}}:e),
    creeps:frame.creeps.map(c=>({...c,hp:300}))});
  const common={...row,start:t-1,entry:t,end:t+1};
  return [{...common,fingerprint,seconds},{...common,before_sha256:fingerprint,
    last_hits:0,damage_events:0,cohort_ids:[uid(t)],
    seconds:seconds.map(s=>({t:s.t,observed:true,lh:12,delta:0,creeps:s.creeps,damage:[]}))}];
}

function arrivalPair(row, frame) {
  const fingerprint="arrival-"+row.id;
  const opportunities=frame.targets.map(target=>{
    const anchor={kind:"anchor",status:"observed",lo:0,hi:0,label:"决策这一刻",point:position};
    const arrival={kind:"arrival",status:"conditional",lo:0.12,hi:0.18,label:"条件试算",
      detail:"合成到达区间。",point:{x:target.x,y:target.y}};
    const seen=target.id==="18-1";
    const death=seen ? {kind:"death",status:"observed",lo:0.04,hi:0.1,
      label:"这只兵的死亡区间",detail:"已核实这只兵死亡。",point:arrival.point,tick:610} :
      {kind:"death",status:"unknown",lo:0.18,hi:null,label:"死亡时刻未知"};
    return {case_id:row.id,t:frame.t,target:target.id,verdict:seen?"conditional_late":"unknown",
      headline:seen?"赶不上录像中的死亡":"暂时无法判定",detail:death.detail,
      components:{arrival,death},timeline:seen?[anchor,death,arrival]:[anchor,arrival,death]};
  });
  return [{...row,seconds:[frame],fingerprint},{...row,before_sha256:fingerprint,opportunities}];
}

function fixtures() {
  const routes={};
  for (const layer of ["single","wave","window","arrival"]) {
    routes["/"+layer+"/catalog.json"]={cases:[],hero_names};
    routes["/"+layer+"/terrain.json"]=terrain;
    routes["/"+layer+"/summary.json"]={cases:2,matches:1,processed_matches:1,metrics:[],goals:[],actions:[]};
  }
  const put=(layer,row,[before,after])=>{
    const root="/"+layer+"/";
    routes[root+"catalog.json"].cases.push(row);
    routes[root+"before/"+row.id+".json"]=before;
    routes[root+"after/"+row.id+".json"]=after;
  };
  routes["/arrival/catalog.json"].opening={id:id(30),second:60,target:uid(60)};
  routes["/window/summary.json"].screening={anchors:2,arrived:2,counted:2,zero:2,positive:0};
  Object.assign(routes["/arrival/summary.json"],{opportunities:4,verdict_counts:{conditional_late:1,unknown:3}});
  routes["/wave/outcome-index.json"]={cases:[{id:id(30),keys:["hold"]},{id:id(60),keys:["hold","pull"]}]};
  routes["/single/example"]={case:id(60)};
  const same={case:id(60),second:60,relation:"same_anchor"};
  for (const t of [60,90]) {
    const parent=wave(t-30), frame=scene(t), target=uid(t), second=t;
    const targets=frame.targets.map(u=>[t,u.id]);
    put("single",{id:id(t),match:9001,t,side:2,hero:"carry"},singlePair(t));
    put("wave",parent,wavePair(parent));
    put("window",{...parent,entry:t},windowPair(parent,frame));
    put("arrival",{...parent,targets},arrivalPair(parent,frame));
    const preferred=t===60 ? [t,target] : targets[0];
    for (const layer of ["wave","window"]) routes["/"+layer+"/links/"+parent.id]={entry:t,targets,preferred};
    const base={layer:"single",id:id(t),rows:t===60?[same]:[]};
    routes["/single/chronology/"+id(t)]=base;
    const access={case:parent.id,second:parent.t,relation:"in_access_window",window_second:t,window_target:target};
    routes["/single/chronology-context/"+id(t)]={...base,rows:[access,...base.rows]};
    routes["/wave/chronology/"+parent.id]={layer:"wave",id:parent.id,rows:[
      ...(parent.t===60?[same]:[]),{case:id(t),second,relation:"in_access_window",window_target:target}]};
    for (const layer of ["window","arrival"]) for (const [s,unit] of targets) {
      const rows=unit===target?[{case:id(t),second,relation:"same_target",tick_verified:true}]:[];
      routes["/"+layer+"/chronology/"+parent.id+"/"+s+"/"+unit]={layer,id:parent.id,second:s,target:unit,rows};
    }
  }
  // No object aliases between requests, including separate invocations in a test process.
  return JSON.parse(JSON.stringify(routes));
}

module.exports={fixtures};
if (require.main===module) process.stdout.write(JSON.stringify(fixtures())+"\n");
