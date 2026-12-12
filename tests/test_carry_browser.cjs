"use strict";

// Offline smoke test for the JSON and the actual four frontends. Run directly in Node.
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const {fixtures}=require("./carry_fixtures.cjs");
const routes=fixtures(), root=path.resolve(__dirname,"../src/dota_items/workflow");
const folders={single:"lane_assessment_ui",wave:"whole_wave_ui",window:"last_hit_ui",arrival:"attack_arrival_ui"};
const flush=()=>new Promise(done=>setImmediate(done));
const catalog=layer=>routes["/"+layer+"/catalog.json"];
const local="http://fixture.invalid";
const missing=[];
const canvas=new Proxy({measureText:t=>({width:String(t).length*10})},{get:(obj,k)=>obj[k]??(()=>{})});

function validateLinks() {
  assert.deepEqual(routes,fixtures());
  const opening=catalog("arrival").opening;
  for (const layer of Object.keys(folders)) {
    assert.equal(catalog(layer).cases.length,2);
    for (const row of catalog(layer).cases) {
      assert.equal(row.id,[row.match,row.team??row.side,row.t].join("-"));
      if (layer!=="window") continue;
      const parent=catalog("wave").cases.find(c=>c.id===row.id);
      const child=catalog("arrival").cases.find(c=>c.id===row.id);
      assert.equal(parent.actor,row.actor);
      assert.equal(child.actor,row.actor);
      const preferred=row.id===opening.id?[opening.second,opening.target]:child.targets[0];
      for (const book of ["window","wave"]) {
        assert.deepEqual(routes["/"+book+"/links/"+row.id],{entry:row.entry,targets:child.targets,preferred});
      }
      for (const [second,target] of child.targets) for (const book of ["window","arrival"]) {
        const packet=routes["/"+book+"/before/"+row.id+".json"];
        assert(packet.seconds.some(s=>s.t===second && s.targets.some(u=>u.id===target)));
        const reply=routes["/"+book+"/chronology/"+row.id+"/"+second+"/"+target];
        assert.equal(reply.target,target);
        assert.equal(reply.second,second);
        assert.equal(reply.rows.length,Number(catalog("single").cases.some(c=>c.t===second &&
          routes["/single/before/"+c.id+".json"].case.target===target)));
      }
    }
  }
}

async function page(href) {
  const location=new URL(href,local), layer=location.pathname.split("/")[1];
  const dir=path.join(root,folders[layer]), dom={}, calls=[], listeners={};
  class Element {
    children=[]; attrs={}; clientWidth=390; clientHeight=340;
    set id(id){this.key=id;dom[id]=this;}
    get id(){return this.key;}
    append(...items){this.children.push(...items);}
    prepend(item){this.children.unshift(item);}
    after(){} before(){} scrollIntoView(){}
    replaceChildren(...items){this.children=items;this.value=items[0]?.value;}
    setAttribute(k,v){this.attrs[k]=v;}
    addEventListener(k,v){this["on"+k]=v;}
    getContext(){return canvas;}
  }
  const html=fs.readFileSync(path.join(dir,"index.html"),"utf8");
  for (const [tag,id] of html.matchAll(/<[^>]* id="([^"]+)"[^>]*>/g))
    Object.assign(new Element(),{id,hidden:/\bhidden\b/.test(tag),disabled:/\bdisabled\b/.test(tag)});
  const history={replaceState(_s,_t,url){location.href=new URL(url,location).href;}};
  Object.assign(globalThis,{location,history,Image:class{async decode(){}},
    document:{getElementById:k=>dom[k],createElement:()=>new Element(),querySelector:()=>new Element()},
    window:{location,history,addEventListener(k,v){listeners[k]=v;}},
    fetch:async route=>{
      const key=new URL(route,location).pathname;
      calls.push(key);
      if(!Object.hasOwn(routes,key)) missing.push(key);
      return {ok:Object.hasOwn(routes,key),json:()=>structuredClone(routes[key])};
    }});
  for (const file of ["carry_map_ui/chronology.js","carry_map_ui/navigation.js",folders[layer]+"/app.js"]) {
    const entry=require.resolve(path.join(root,file));
    delete require.cache[entry];
    require(entry);
  }
  await flush();
  assert.equal(dom[layer==="single"?"case":"clip"].hidden,false,dom.notice.textContent);
  if(layer!=="arrival") assert(!calls.some(s=>/\/(after|chronology|links)\//.test(s)));
  async function click(key){assert(!dom[key].disabled,key);await dom[key].onclick();await flush();}
  const links=(key="chronology-links")=>dom[key].children.filter(c=>c.href).map(c=>c.href.slice(local.length));
  return {click,links,dom,calls,location,listeners};
}

async function run() {
  validateLinks();
  for (const {id,t} of catalog("single").cases) {
    const from="/single/?case="+id;
    const single=await page(from);
    await single.click("reveal");
    const anchor=single.links();
    assert(!single.calls.some(p=>p.includes("chronology-context")));
    assert.deepEqual(anchor,t===60?["/wave/?case="+id]:[]);
    await single.click("chronology-context");
    const parent=catalog("window").cases.find(w=>w.entry===t);
    const target=routes["/single/before/"+id+".json"].case.target;
    const suffix="/?case="+parent.id+"#second="+t+"&target="+target;
    assert(single.links().includes("/window"+suffix));
    const win=await page("/window"+suffix);
    assert.equal(win.dom.target.value,target);
    assert.equal(win.dom.result.hidden,true);
    await win.click("reveal");
    assert.deepEqual(win.links(),[from]);
    assert.deepEqual(win.links("map-links"),["/arrival"+suffix]);
    const arrival=await page(win.links("map-links")[0]);
    assert.equal(arrival.dom.anchor.value,t+"/"+target);
    assert.equal(arrival.dom.parent.href,local+"/window"+suffix);
    assert.deepEqual(arrival.links(),[from]);
    const back=await page(arrival.links()[0]);
    assert.equal(back.dom.results.hidden,true);
    for (const link of single.links().filter(s=>s.startsWith("/wave/"))) {
      const wave=await page(link);
      await wave.click("reveal");
      assert(wave.links().includes(from));
      assert(wave.links("map-links")[0].includes("revealed=1"));
    }
  }
  assert.deepEqual(missing,[]);
  console.log(Object.keys(routes).length+" synthetic JSON routes, both four-map paths passed");
}
require("node:test")("follow both synthetic examples through all four map clients",run);
