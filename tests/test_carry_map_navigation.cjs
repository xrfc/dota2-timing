const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const src = fs.readFileSync(path.join(__dirname, "../src/dota_items/workflow/carry_map_ui/navigation.js"), "utf8");
function view(address) {
  const panel = {links: [], replaceChildren() { this.links = []; }, append(link) { this.links.push(link); }};
  const elements = {"map-links": panel, wave: {}, parent: {}};
  const window = {location: new URL(address)};
  const calls = [];
  vm.runInNewContext(src, {
    URL, URLSearchParams, window,
    document: {getElementById: id => elements[id], createElement: () => ({})},
    fetch: async route => { calls.push(route); return {ok: true, json: async () => ({
      targets:[[37,"18-1"]], preferred:[37,"18-1"], entry:31})}; }
  });
  return {api:window.carryMaps, panel, elements, calls};
}
test("wave/window/arrival round trip retains origin, second and native entity, with no blind fetch", async () => {
  const id = "42-2-30", wave = view("http://localhost/wave/?case=" + id);
  await wave.api.wave(id, 90, false, true);
  assert.deepEqual(wave.calls, []);
  await wave.api.wave(id, 90, true, true);
  const win = view(wave.panel.links[0].href);
  // The URL's revealed=1 belongs to the parent wave only.
  await win.api.lastHit(id, 37, "18-1", false);
  await win.api.lastHit(id, 37, "18-1");
  assert.deepEqual(win.calls, []);
  assert.equal(win.panel.hidden, true);
  await win.api.lastHit(id, 37, "18-2", true);
  assert.equal(win.panel.links.length, 0);
  await win.api.lastHit(id, 37, "18-1", true);
  const arrivalAddress = new URL(win.panel.links[0].href);
  assert.equal(arrivalAddress.pathname, "/arrival/");
  assert.equal(arrivalAddress.hash, "#second=37&target=18-1");
  const arrival = view(arrivalAddress);
  arrival.api.arrival(id, 37, "18-1");
  const returnWin = view(arrival.elements.parent.href);
  await returnWin.api.lastHit(id, 37, "18-1", false);
  assert.deepEqual(returnWin.calls, []);
  const back = new URL(returnWin.elements.wave.href);
  assert.equal(back.pathname, "/wave/");
  assert.deepEqual(Object.fromEntries(back.searchParams), {case:id, waveSecond:"90", revealed:"1", world:"1"});
  await returnWin.api.lastHit("43-2-30",37,"18-1",false);
  assert.deepEqual(returnWin.calls, []);
  assert.equal(new URL(returnWin.elements.wave.href).searchParams.has("revealed"), false);
});

test("post-review category follows only the originating wave and clears on return to blind browsing",async()=>{
  const id="42-2-30";
  const wave=view("http://localhost/wave/?case="+id);
  await wave.api.wave(id,90,false,true,"pull");
  assert.equal(wave.calls.length,0);
  await wave.api.wave(id,90,true,true,"pull");
  const win=view(wave.panel.links[0].href);
  await win.api.lastHit(id,37,"18-1",false);
  assert.equal(win.calls.length,0);
  assert.equal(new URL(win.elements.wave.href).searchParams.get("waveFilter"),"pull");
  await win.api.lastHit(id,37,"18-1",true);
  const arrival=view(win.panel.links[0].href);
  arrival.api.arrival(id,37,"18-1");
  const fromTiming=view(arrival.elements.parent.href);
  await fromTiming.api.lastHit(id,37,"18-1",false);
  assert.equal(fromTiming.calls.length,0);
  const back=new URL(fromTiming.elements.wave.href);
  assert.deepEqual(Object.fromEntries(back.searchParams),
    {case:id,waveSecond:"90",revealed:"1",world:"1",waveFilter:"pull"});
  await fromTiming.api.lastHit("another",37,"18-1",false);
  assert.equal(new URL(fromTiming.elements.wave.href).searchParams.has("waveFilter"),false);
  const restored=view(back.href);
  await restored.api.wave(id,82,true,false);
  const next=new URL(restored.panel.links[0].href);
  assert.equal(next.searchParams.has("waveFilter"),false);
  assert.equal(next.searchParams.has("world"),false);
  assert.equal(next.searchParams.get("waveSecond"),"82");
});
