"use strict";

// Pure exercise calculations. No access to the DOM, play history or teaching labels.
const MatchCoach=(()=>{
  const {primary}=typeof module!=="undefined"?require("./match-contract-v1.json"):MatchContract;
  const d2=(a,b)=>(a[0]-b[0])**2+(a[1]-b[1])**2;

  function travel(a,b,speed,reach=0) {
    if(!a || !b || reach===null)return null;
    // Find the first tenth whose covered distance includes the target.
    // For validated coordinates all squared quantities at this boundary are safe integers.
    const squared=d2(a,b)*100;
    if(squared<=(10*reach)**2)return 0;
    if(!speed)return null;
    let low=0,high=Math.ceil(Math.sqrt(squared)/speed)+1;
    while(low+1<high) {
      const mid=Math.floor((low+high)/2);
      if((speed*mid+10*reach)**2>=squared)high=mid;
      else low=mid;
    }
    return high;
  }

  function timing({item,state:s},wait=0) {
    const topic=item.topic,[goal,span]=primary[topic];
    if(!Number.isInteger(wait)||wait<0||wait>span)throw Error("Invalid delay");
    const paths=[];
    if(s.status!=="alive")return {goal,span,wait,budget:null,paths,prediction:"unknown"};
    const {xy,speed,sites}=s, ends=[span];
    if(["wave","exit"].includes(topic))ends.push(s.wave_eta);
    if(topic==="support")ends.push(s.ally_eta,s.objective_eta);
    const budget=ends.includes(null)?null:10*Math.min(...ends);
    function path(via,legs,checks={}) {
      const flags=Object.values(checks);
      const duration=legs.includes(null)?null:legs.reduce((a,b)=>a+b,0);
      const margin=budget===null||duration===null?null:budget-duration-10*wait;
      const late=margin!==null && margin<0;
      const status=flags.includes(false)||late?"no":flags.includes(null)||margin===null?"unknown":"yes";
      paths.push({via,legs,checks,duration,margin,status});
    }
    const lanes=s.units.filter(u=>u.kind==="lane" && u.team===5-item.team &&
      u.batch!==null && u.batch===s.batch);
    const inWindow=s.wave_eta===null?null:s.wave_eta<=span;
    switch(topic) {
      case "opening":
      case "wave": {
        const checks={visible_wave:lanes.length?true:null};
        if(topic==="wave")checks.in_window=inWindow;
        path("front",[travel(xy,sites.front,speed)],checks);
        break;
      }
      case "hit": {
        const unit=lanes.find(u=>s.target && u.entity.every((v,i)=>v===s.target[i]));
        path("approach",[travel(xy,unit?.xy,speed,s.attack_range)],
          {low:unit?unit.hp<=90:null,ready:s.ready});
        break;
      }
      case "exit": {
        const visible=s.units.some(u=>u.kind==="neutral" && d2(u.xy,sites.camp)<=180**2);
        path("camp",[travel(xy,sites.camp,speed),travel(sites.camp,sites.lane,speed)],
          {visible_camp:visible?true:null,in_window:inWindow});
        break;
      }
      case "support":
        path("walk",[travel(xy,sites.support,speed)]);
        path("teleport",[s.tp_min===null?null:10*s.tp_min],{available:s.tp,landing:s.landing});
        break;
      case "siege":
        path("retreat",[travel(xy,sites.retreat,speed)],{route:s.route});
        break;
      default:throw Error("Invalid exercise topic");
    }
    const prediction=paths.some(p=>p.status==="yes")?"yes":
      paths.some(p=>p.status==="unknown")?"unknown":"no";
    return {goal,span,wait,budget,paths,prediction};
  }

  // Input is the complete, already deduplicated list rebuilt by MatchReview.
  function arrange(candidates) {
    const pending=candidates.map((row,i)=>({...row,prior:i+1}));
    const selected=[],topics=new Set();
    while(selected.length<5 && pending.length) {
      const rank=selected.length+1;
      const prefer=rank===2?"risk":rank===3 && !selected.some(r=>r.role==="positive")?"positive":null;
      const required=pending.some(r=>r.role===prefer)?prefer:null;
      let winner=null;
      for(const entry of pending) {
        if(required && entry.role!==required)continue;
        const gap=rank===1?null:Math.min(...selected.map(r=>Math.abs(entry.second-r.second)));
        const fresh=!topics.has(entry.topic);
        if(!winner || (fresh && !winner.fresh) || (fresh===winner.fresh && gap>winner.gap))
          winner={...entry,rank,rule:rank===1?"first":required||"spread",fresh,gap};
      }
      selected.push(winner);
      topics.add(winner.topic);
      pending.splice(pending.findIndex(c=>c.prior===winner.prior),1);
    }
    return {selected,omitted:pending.map(c=>({...c,rank:null,rule:"limit"}))};
  }
  return {timing,arrange};
})();
if(typeof module!=="undefined")module.exports=MatchCoach;
