"use strict";
// Drive only newly created tabs on a dedicated loopback Chromium debug port.
const assert = require("node:assert/strict");
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
function origin(port) {
  assert(/^\d+$/.test(port) && Number(port)>0 && Number(port)<65536);
  return "http://127.0.0.1:"+Number(port);
}
const host = origin(process.argv[2]), debug = origin(process.argv[3]);
const options = () => ({redirect:"error", signal:AbortSignal.timeout(5000)});

async function connect(tab,posts) {
  const url = new URL(tab.webSocketDebuggerUrl);
  assert.equal(url.protocol,"ws:");
  assert.equal(url.host,new URL(debug).host);
  assert.equal(url.pathname,"/devtools/page/"+tab.id);
  const socket = new WebSocket(url), pending = new Map(), paths = [], failures = [];
  let serial = 0;
  await new Promise((resolve,reject) => {
    socket.onopen = resolve;
    socket.onerror = () => reject(Error("Cannot open Chromium test tab"));
  });
  socket.onmessage = e => {
    const {id,method,params,result,error} = JSON.parse(e.data);
    const job = pending.get(id);
    if (job) {
      pending.delete(id);
      clearTimeout(job.timer);
      if (error) job.reject(Error(error.message));
      else job.resolve(result);
    } else if (method==="Runtime.exceptionThrown") {
      const info=params.exceptionDetails;
      failures.push(info.exception?.description || info.text);
    } else if (method==="Network.requestWillBeSent") {
      const url = new URL(params.request.url);
      const expected = posts.includes(url.pathname) ? "POST" : "GET";
      if (url.origin!==host || params.request.method!==expected) failures.push("unexpected request");
      paths.push(url.pathname);
    } else if (method==="Network.responseReceived" && params.response.status>=400) {
      const path = new URL(params.response.url).pathname;
      if (path!=="/favicon.ico") failures.push(path);
    }
  };
  function send(method,params={}) {
    return new Promise((resolve,reject) => {
      const id = ++serial, timer = setTimeout(() => reject(Error("Timeout: "+method)),5000);
      pending.set(id,{resolve,reject,timer});
      socket.send(JSON.stringify({id,method,params}));
    });
  }
  async function run(fn,arg) {
    const expression = "("+fn+")("+JSON.stringify(arg)+")";
    const result = await send("Runtime.evaluate",{expression,returnByValue:true});
    assert(!result.exceptionDetails,result.exceptionDetails?.exception?.description || "Error in browser check");
    return result.result.value;
  }
  async function until(fn,arg) {
    for(let n=0;n<120;n++) {
      assert.deepEqual(failures,[]);
      if(await run(fn,arg)) return;
      await sleep(40);
    }
    throw Error("Timed out on "+JSON.stringify(arg)+" after "+paths.at(-1));
  }
  return {send,run,until,paths,failures,close:()=>socket.close()};
}

// An immediate capture after scrolling can miss a visible layer even when
// layout and hit-testing are correct. Give Chromium a paint between frames.
async function captureFrame(send) {
  const {result,exceptionDetails}=await send("Runtime.evaluate",{
    expression:"document.fonts.ready.then(()=>new Promise(resolve=>"+
      "requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))))",
    awaitPromise:true,returnByValue:true});
  assert(!exceptionDetails && result?.value===true,"Could not confirm paint before screenshot");
  return send("Page.captureScreenshot");
}

async function scenario(journey,width,height,posts=[]) {
  const fresh=await fetch(debug+"/json/new?about:blank",{...options(),method:"PUT"});
  assert(fresh.ok);
  const tab=await fresh.json();
  assert(/^[a-z0-9-]+$/i.test(tab.id));
  let session;
  try {
    session=await connect(tab,posts);
    await journey(session,width,height);
  } finally {
    session?.close();
    await fetch(debug+"/json/close/"+tab.id,options());
  }
}

module.exports={host,scenario,sleep,captureFrame};
