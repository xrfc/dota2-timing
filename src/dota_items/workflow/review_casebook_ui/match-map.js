"use strict";

// Use only the perspective, plus the single event the player asked to inspect.
// No straight line is drawn across a missing period.
const MatchMap = (() => {
  const svg=(tag,attrs={},txt)=>{
    const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    if (txt!==undefined) node.textContent=txt;
    return node;
  };
  const palette={
    self:["◆","本人","#84f4ca"],ally:["■","队友","#9bd6ff"],friend:["●","己方兵","#85d4b9"],
    enemy:["▲","敌方","#ff9a88"],past:["◌","过去露头","#f1ae9c"],target:["◎","关注目标","#ffd186"],
    camp:["⬡","营地","#cbadf5"],retreat:["↙","后撤点","#a8ddfa"],event:["✦","此刻证据","#fff1a9"]
  };
  function paper(root) {
    // A topographic backdrop is decorative; only labels and shapes encode evidence.
    const defs=svg("defs");
    const gradient=svg("radialGradient",{id:"terrain",cx:".52",cy:".58",r:".72"});
    gradient.append(svg("stop",{offset:"0%","stop-color":"#26534a"}),svg("stop",{offset:"100%","stop-color":"#102a31"}));
    const trees=svg("pattern",{id:"trees",width:50,height:38,patternUnits:"userSpaceOnUse"});
    trees.append(svg("path",{d:"M14 3 7 15h4L4 26h20l-7-11h4Zm24 13-6 10h4l-7 10h17l-6-10h4z",
      stroke:"#82c7ae",fill:"#0c2628","stroke-opacity":.23,"fill-opacity":.28,"stroke-linejoin":"round"}));
    const grid=svg("pattern",{id:"square",width:28,height:28,patternUnits:"userSpaceOnUse"});
    grid.append(svg("path",{d:"M28 0H0V28",stroke:"#abebdc","stroke-opacity":.09,fill:"none"}));
    defs.append(gradient,trees,grid);
    const rect=fill=>svg("rect",{width:600,height:346,fill});
    root.append(defs,rect("url(#terrain)"));
    const ground=svg("g",{"aria-hidden":"true"});
    for(let n=0;n<7;n++) {
      ground.append(svg("path",{d:"M-20 "+(112-n*19)+" Q100 "+(39-n*21)+" 204 "+(83-n*21)+
        " T424 "+(55-n*18)+" T630 "+(88-n*21),stroke:"#83cdb8","stroke-opacity":.12,fill:"none"}));
    }
    ground.append(
      svg("path",{d:"M0 0H302Q156 25 157 69T0 151ZM280 355Q340 265 435 277T620 200V355Z",fill:"url(#trees)"}),
      svg("path",{d:"M550 -25Q430 52 454 113T432 212Q396 247 407 295T348 370",stroke:"#194149","stroke-width":41,fill:"none"}),
      svg("path",{d:"M550 -25Q430 52 454 113T432 212Q396 247 407 295T348 370",stroke:"#4b918e","stroke-width":30,fill:"none","stroke-opacity":.2}),
      rect("url(#square)"));
    root.append(ground);
  }
  function icon(root,x,y,kind,grow) {
    const color=palette[kind][2];
    const group=svg("g",{transform:"translate("+x+" "+y+") scale("+grow+")",fill:color,stroke:"#0c2628","stroke-width":2});
    if (kind==="self") {
      group.append(svg("circle",{r:20,fill:"#102f2c",stroke:color,"stroke-width":2}),
        svg("path",{d:"M0 -13 10 2 0 12 -10 2Z",stroke:"none"}));
    } else if (kind==="enemy") group.append(svg("path",{d:"M0 -10 10 8 -10 8Z"}));
    else if (kind==="target") group.append(
      svg("circle",{r:14,fill:"none",stroke:color,"stroke-dasharray":"18 4"}),
      svg("circle",{r:7}));
    else if (kind==="ally") group.append(svg("rect",{x:-9,y:-9,width:18,height:18,rx:2}));
    else if (kind==="past") group.append(svg("circle",{r:11,fill:"none",stroke:color,"stroke-dasharray":"3 3"}));
    else if (kind==="camp") group.append(svg("path",{d:"m-12 -6 12-7 12 7v13L0 14 -12 7Z",fill:"#2c2942",stroke:color}));
    else if (kind==="retreat") group.append(svg("path",{d:"M10 -9 -8 9m0 -13v13H5",stroke:color,"stroke-width":4,fill:"none"}));
    else if (kind==="event") group.append(
      svg("circle",{r:22,fill:"#594831","fill-opacity":.55,stroke:color,"stroke-width":2}),
      svg("path",{d:"M0 -16 4-4 16 0 4 4 0 16 -4 4 -16 0 -4 -4Z",stroke:"none"}));
    else group.append(svg("circle",{r:7}));
    root.append(group);
  }
  function render(p,event=null,at=p.item.second,initial=false) {
    const g=MatchGuide, a=p.state,topic=p.item.topic, now=at===p.item.second && !event;
    const container=document.getElementById("map"), legend=document.getElementById("legend");
    const root=svg("svg",{viewBox:"0 0 600 346",role:"img","aria-labelledby":"local-title"});
    const title=svg("title",{id:"local-title"});
    root.append(title); paper(root);
    const sign=p.item.team===2?1:-1;
    const pins=[], marks=new Set();
    function pin(xy,kind,label="") {
      if (xy) pins.push({xy,kind,label});
    }
    const local=topic!=="support" && topic!=="siege";
    if (initial) {
      pin(a.starting_pair.actor_xy,"self","本人");
      pin(a.starting_pair.ally_xy,"ally","队友");
    } else if (now && a.status!=="missing") {
      if (local) pin(a.sites.camp,"camp","近野");
      pin(a.sites.retreat,"retreat","后撤点");
      for (const u of a.units) {
        if (u.kind==="neutral") continue;
        const own=u.team===p.item.team;
        const focus=g.same(u.entity,a.target);
        const kind=focus ? "target" : u.kind==="hero" && own ? "ally" : own ? "friend" : "enemy";
        const name=focus ? (u.kind==="lane" ? "目标兵" : u.kind==="building" ? "敌方高地" : "交战点") :
          u.kind==="hero" ? (own?"队友":"对手") : "";
        pin(u.xy,kind,name);
      }
      a.seen.forEach(u=>pin(u.xy,"past","上次露头"));
      pin(a.xy,"self","本人");
    } else if (!now) {
      if(!event?.xy || event.site!=="lane") pin(a.xy,"past","原站");
      if (local) pin(a.sites.camp,"camp","近野");
      if(event?.xy) pin(event.xy,"event",g.kinds[event.kind]||"本次记录");
    }
    const anchor=a.sites.lane;
    const coords=[anchor,...pins.map(pin=>pin.xy)];
    // Keep the same frame when comparing two observations. Neither gives
    // the path between them or a later position for a now missing partner.
    if(a.starting_pair && (now || initial))coords.push(a.starting_pair.actor_xy,
      a.starting_pair.ally_xy,a.xy||anchor,a.sites.camp,a.sites.retreat,...a.units.map(u=>u.xy));
    const domain=axis=>[Math.min(...coords.map(v=>v[axis])),Math.max(...coords.map(v=>v[axis]))];
    const [x1,x2]=domain(0), [y1,y2]=domain(1);
    const zoom=Math.min(474/Math.max(1730,x2-x1),215/Math.max(860,y2-y1));
    const transform=([x,y])=>[Math.round(300+(x-(x1+x2)/2)*zoom),Math.round(173-(y-(y1+y2)/2)*zoom)];
    const [,road]=transform(anchor);
    const d="M-30 "+(road+10*sign)+" Q170 "+(road-15*sign)+" 300 "+road+" T630 "+(road-13*sign);
    root.append(svg("path",{d,stroke:"#95c097","stroke-opacity":.17,"stroke-width":54,fill:"none"}),
      svg("path",{d,stroke:"#bdd9b9","stroke-opacity":.41,"stroke-dasharray":"7 8","stroke-width":2,fill:"none"}));
    const size=container.clientWidth<=400 ? 1.18 : 1;
    // Keep an exact, inspectable anchor for every unit. If adjacent symbols
    // would hide each other, a short leader points back to the anchor.
    const points=pins.map(pin=>({...pin,origin:transform(pin.xy)}));
    const order=["self","event","target","ally","past","retreat","camp","enemy","friend"];
    const placed=[],boxes=[];
    const tight=container.clientWidth<=400;
    for (const p of [...points].sort((a,b)=>order.indexOf(a.kind)-order.indexOf(b.kind))) {
      const [x,y]=p.origin;
      const radius=({self:22,event:19,target:16,friend:9,enemy:12}[p.kind]??14)*size;
      const free=(a,b)=>a>=radius+8 && a<=592-radius && b>=35+radius && b<=310-radius &&
        placed.every(q=>Math.hypot(q.coords[0]-a,q.coords[1]-b)>q.radius+radius+4);
      let choice=null;
      // Among short offsets prefer the direction away from the nearby marker.
      for(let reach=0;reach<=168&&!choice;reach+=7) {
        let best=-Infinity;
        for(let n=0;n<16;n++) {
          const a=Math.round(x+reach*Math.cos(n*Math.PI/8)), b=Math.round(y+reach*Math.sin(n*Math.PI/8));
          if(!free(a,b))continue;
          const separation=Math.min(180,...placed.map(q=>Math.hypot(a-q.coords[0],b-q.coords[1])));
          const score=separation+.06*((a-x)*(x-300)+(b-y)*(y-173))/Math.max(1,reach);
          if(score>best){choice=[a,b];best=score;}
        }
      }
      p.coords=choice||p.origin;p.radius=radius;placed.push(p);
      const [a,b]=p.coords;
      boxes.push([a-radius,b-radius,a+radius,b+radius]);
    }
    const shifted=placed.filter(p=>p.coords[0]!==p.origin[0]||p.coords[1]!==p.origin[1]);
    for(const p of shifted) {
      const [x,y]=p.origin,[a,b]=p.coords,stroke=palette[p.kind][2];
      root.append(svg("path",{d:"M"+x+" "+y+"L"+a+" "+b,stroke,"stroke-width":1.5,"stroke-opacity":.85}),
        svg("circle",{cx:x,cy:y,r:3,fill:stroke}));
    }
    for(const pin of points) {
      icon(root,...pin.coords,pin.kind,size);
      const marker=root.lastElementChild;
      marker.dataset.marker=pin.kind;
      marker.dataset.position=pin.xy.join(",");
      marker.append(svg("title",{},(pin.label||palette[pin.kind][1])+" "+g.where(pin.xy)));
      marks.add(pin.kind);
    }
    const intersects=b=>boxes.some(z=>z[0]<b[2] && b[0]<z[2] && z[1]<b[3] && b[1]<z[3]);
    for (const {coords:[x,y],kind,label} of placed) {
      if(!label)continue;
      const w=(tight?22:16)*label.length+12, h=tight?29:23;
      const offsets=[[0,-45],[0,45],[w/2+28,0],[-w/2-28,0],[0,-68],[0,68],[-32,47],[35,48],
        [w/2+28,-32],[-w/2-28,-32],[w/2+28,32],[-w/2-28,32]];
      for(const [dx,dy] of offsets) {
        const bx=x+dx,by=y+dy;
        const box=[bx-w/2,by-h/2,bx+w/2,by+h/2];
        if (box[0]<7||box[2]>593||box[1]<33||box[3]>311||intersects(box))continue;
        root.append(svg("text",{x:bx,y:by+5,"text-anchor":"middle",fill:palette[kind][2]},label));
        boxes.push(box);break;
      }
    }
    const unit=[100,200,500,1000,2000,5000].filter(n=>n*zoom<130).at(-1)||100;
    const w=Math.round(unit*zoom);
    const caption=initial ? "起始站位" : now ? "决策视角" : event?.xy ? "单点记录" : "此刻无坐标";
    root.append(svg("text",{x:17,y:23,class:"map-meta"},g.time(at)+"  ·  "+caption),
      svg("text",{x:581,y:23,"text-anchor":"end",class:"map-meta"},"北 ↑"),
      svg("path",{d:"M18 320v6h"+w+"v-6",stroke:"#a8c8c9",fill:"none","stroke-width":2}),
      svg("text",{x:w+30,y:331,class:"map-meta"},unit+" 单位"),
      svg("text",{x:581,y:331,"text-anchor":"end",class:"map-meta"},"局部示意 · 不代表通路"));
    if (now && a.status==="missing")
      root.append(svg("text",{x:300,y:171,fill:"#ffe0ab","text-anchor":"middle"},"本秒视角缺失"));
    title.textContent=[g.time(at),caption,...points.filter(pin=>pin.label).map(pin=>pin.label+" "+g.where(pin.xy))].join("，");
    const keys=[];
    for (const [kind,[shape,label,color]] of Object.entries(palette)) {
      if(!marks.has(kind))continue;
      const span=document.createElement("span");
      const marker=svg("svg",{width:16,height:16,viewBox:"-15 -15 30 30","aria-hidden":"true"});
      icon(marker,0,0,kind,kind==="self"||kind==="event"?.66:1);
      span.append(marker,!now && kind==="past"?"原站":label);
      keys.push(span);
    }
    if (shifted.length) {
      const note=document.createElement("small");
      note.textContent="相邻图标已错开，短线圆点标实际位置。";
      keys.push(note);
    }
    legend.replaceChildren(...keys);
    container.replaceChildren(root);
  }
  return {render};
})();
