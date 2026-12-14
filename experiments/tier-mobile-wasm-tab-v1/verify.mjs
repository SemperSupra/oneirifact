import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import assert from 'node:assert/strict';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const out=process.env.EVIDENCE||'.';
const files = {
  '/': ['index.html', 'text/html'],
  '/wasm_exec.js': ['wasm_exec.js', 'text/javascript'],
  '/editor.wasm': ['editor.wasm', 'application/wasm'],
};
const site = process.env.FIXTURE_SITE;
assert(site, 'FIXTURE_SITE is required');
const server = createServer(async (req, res) => {
  const file = files[new URL(req.url, 'http://127.0.0.1').pathname];
  if (!file) return res.writeHead(404).end();
  try {
    const body = await readFile(join(site, file[0]));
    res.writeHead(200, {'content-type': file[1], 'cache-control': 'no-store'}).end(body);
  } catch {
    res.writeHead(500).end();
  }
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const url='http://127.0.0.1:'+server.address().port+'/';
const results=[];
async function cell(name,activate){
 const dir=await mkdtemp(join(tmpdir(),'life-'));const chrome=spawn(process.env.CHROME||'google-chrome',['--no-sandbox','--disable-dev-shm-usage','--no-first-run','--no-default-browser-check','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+dir,'--window-size=1024,768','about:blank'],{stdio:['ignore','pipe','pipe']});let ws;let stdout='',stderr='';chrome.stdout.on('data',d=>stdout+=d);chrome.stderr.on('data',d=>stderr+=d);chrome.on('error',e=>stderr+=String(e));
 const row={name,activate,phases:[],acks:[]};results.push(row);
 try{
  let port;for(let i=0;i<300&&!port;i++){try{port=(await readFile(join(dir,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await sleep(100)}}assert(port,'debug port');
  const endpoint='http://127.0.0.1:'+port;let targets;for(let i=0;i<50;i++){try{targets=await (await fetch(endpoint+'/json/list',{signal:AbortSignal.timeout(1000)})).json();if(targets.some(t=>t.type==='page'))break}catch{}await sleep(200)}assert(targets?.some(t=>t.type==='page'),'page target');ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((ok,no)=>{ws.onopen=ok;ws.onerror=no});
  let id=0;const waiting=new Map();ws.onmessage=e=>{const m=JSON.parse(e.data);if(waiting.has(m.id)){const [ok,no]=waiting.get(m.id);waiting.delete(m.id);m.error?no(Error(JSON.stringify(m.error))):ok(m.result)}};
  const cdp=(method,params={})=>{const start=performance.now();return new Promise((ok,no)=>{const n=++id;waiting.set(n,[ok,no]);ws.send(JSON.stringify({id:n,method,params}));setTimeout(()=>{if(waiting.delete(n))no(Error(method+' timeout'))},4000).unref()}).then(v=>{row.acks.push({method,ms:Math.round(performance.now()-start),ok:true});return v},e=>{row.acks.push({method,ms:Math.round(performance.now()-start),ok:false,error:String(e)});throw e})};
  const ev=async expression=>{const r=await cdp('Runtime.evaluate',{expression,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
  const snapshot=async phase=>{const v=await ev('({url:location.href,ready:document.readyState,visibility:document.visibilityState,focus:document.hasFocus(),touch:navigator.maxTouchPoints,trace:window.trace||[]})');row.phases.push({phase,...v});console.log(name,phase,JSON.stringify(v));return v};
  const ready=async()=>{for(let i=0;i<60;i++){if(await ev('document.readyState==="complete" && document.querySelector("#status")?.textContent==="Ready"').catch(()=>false))return;await sleep(100)}throw Error('load timeout')};
  const status = () => ev('document.querySelector("#status").textContent');
  const source = () => ev('document.querySelector("#source").textContent');
  const touch = async (target, expectedStatus) => {
    const point = await ev(`(() => {
      const element = document.getElementById(${JSON.stringify(target)});
      element.scrollIntoView({block: 'center'});
      const bounds = element.getBoundingClientRect();
      const x = bounds.x + bounds.width / 2, y = bounds.y + bounds.height / 2;
      return {x, y, hit: document.elementFromPoint(x, y)?.id, offset: trace.length};
    })()`);
    assert.equal(point.hit, target, 'touch hit target');
    await cdp('Input.dispatchTouchEvent', {
      type: 'touchStart', touchPoints: [{x: point.x, y: point.y, id: 1}],
    });
    await cdp('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    for (let i = 0; i < 20 && await status() !== expectedStatus; i++) await sleep(50);
    assert.equal(await status(), expectedStatus);
    const events = await ev(`trace.slice(${point.offset})`);
    for (const type of ['touchstart', 'touchend', 'click']) {
      assert(events.some(e => e.type === type && e.trusted && e.target === target), `missing trusted ${type} for ${target}`);
    }
    (row.touches ??= []).push({target, expectedStatus, events});
  };
  const initial = '{"revision":0,"x":20}';
  const committed = '{"revision":1,"x":120}';
  const digest = createHash('sha256').update(committed).digest('hex');
  const rejectStale = async () => {
    const rejected = await ev(`JSON.parse(fixtureEdit('{"op":"commit","expected":0,"x":1}'))`);
    assert.equal(rejected.error, 'stale revision');
    assert.equal(rejected.raw, committed);
  };
  await cdp('Page.addScriptToEvaluateOnNewDocument', {source: `
    window.trace = [];
    for (const type of ['visibilitychange', 'touchstart', 'touchend', 'click']) {
      document.addEventListener(type, event => trace.push({
        type: event.type, trusted: event.isTrusted, visibility: document.visibilityState,
        target: event.target.id ?? null,
      }), true);
    }
  `});
  await cdp('Page.enable');await cdp('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await cdp('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:2});
  const nav=await cdp('Page.navigate',{url});assert(!nav.errorText,nav.errorText);await ready();await snapshot('initial');
  const readiness=async phase=>{
    if(!activate)return;
    await cdp('Page.bringToFront');
    const result=await cdp('Runtime.evaluate',{expression:'new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))',awaitPromise:true,returnByValue:true});
    assert.equal(result.result.value,true,'two animation frames');
    const shot=await cdp('Page.captureScreenshot',{format:'png'});assert(shot.data,'compositor capture');await writeFile(join(out,name+'-'+phase+'.png'),Buffer.from(shot.data,'base64'));
  };
  await readiness('initial');
  assert.equal(await source(), initial);
  await touch('select', 'Selected');
  // The witness supplies only the numeric input. Actual touch drives Preview and Commit.
  await ev('document.getElementById("x").value = "120"');
  await touch('preview', 'Preview only');
  assert.equal(await source(), initial);
  assert.equal(await ev('document.getElementById("object").getAttribute("x")'), '120');
  await touch('commit', 'Committed');
  assert.equal(await source(), committed);
  await rejectStale();
  await touch('save', 'Saved');
  assert.equal(await ev('localStorage.getItem("synthetic-fixture")'), committed);
  const original=await ev('performance.timeOrigin');
  const other=await cdp('Target.createTarget',{url:url+'?other=1',background:false});
  await cdp('Target.activateTarget',{targetId:other.targetId});await sleep(500);
  row.background=await snapshot('background-tab');
  await cdp('Page.bringToFront');await sleep(400);
  row.foreground=await snapshot('foreground-tab');
  await cdp('Target.closeTarget',{targetId:other.targetId});
  assert.equal(row.background.visibility,'hidden');assert.equal(row.foreground.visibility,'visible');
  assert(row.foreground.trace.some(e=>e.type==='visibilitychange'&&e.trusted&&e.visibility==='hidden'),'trusted hidden event');
  assert(row.foreground.trace.some(e=>e.type==='visibilitychange'&&e.trusted&&e.visibility==='visible'),'trusted visible event');
  await cdp('Page.reload');await sleep(350);await ready();
  row.newDocument=(await ev('performance.timeOrigin'))!==original;assert(row.newDocument,'reload must create new document');
  await readiness('reload');
  assert.equal(await source(), initial, 'a new document must start from fixture revision zero');
  await touch('reopen', 'Reopened');
  assert.equal(await source(), committed);
  await rejectStale();
  const read = await ev(`JSON.parse(fixtureEdit('{"op":"read"}'))`);
  assert.equal(read.raw, committed);
  assert.equal(read.digest, digest);
  row.reopened = read;
  row.outcome = 'VISIBLE_TRUSTED_WASM_ROUNDTRIP';

 }catch(e){row.outcome='INFRA_OR_BASELINE_FAIL';row.error=String(e);console.error(name,row.error)}
 finally{ws?.close();chrome.kill();for(let i=0;i<25&&chrome.exitCode===null&&chrome.signalCode===null;i++)await sleep(200);if(chrome.exitCode===null&&chrome.signalCode===null)chrome.kill('SIGKILL');await writeFile(join(out,name+'.stdout'),stdout);await writeFile(join(out,name+'.stderr'),stderr);await rm(dir,{recursive:true,force:true}).catch(()=>{})}
}
try{
  await cell('control', false);
  await cell('activated', true);
  await writeFile(join(out,'cells.json'),JSON.stringify(results,null,2)+'\n');
  console.log('DIAGNOSTIC',JSON.stringify(results.map(r=>({name:r.name,outcome:r.outcome,touches:r.touches?.length,reopened:r.reopened,background:r.background?.visibility,foreground:r.foreground?.visibility,newDocument:r.newDocument,error:r.error,pre:r.phases.find(p=>p.phase==='pre-touch'),acks:r.acks.filter(a=>!a.ok)}))));
  assert.equal(results.length, 2);
  assert(results.every(r => r.outcome === 'VISIBLE_TRUSTED_WASM_ROUNDTRIP'), 'headed WASM roundtrip RED');
}finally{server.close()}
