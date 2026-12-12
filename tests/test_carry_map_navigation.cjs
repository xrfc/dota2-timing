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
