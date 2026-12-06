import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createServer} from 'node:http';
import assert from 'node:assert/strict';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const out=process.env.EVIDENCE||'.';
const html='<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><button id="hit" style="width:160px;height:80px;touch-action:manipulation">Touch</button><script>window.trace=[];for(const t of ["visibilitychange","freeze","resume","touchstart","touchend","pointerdown","click"])document.addEventListener(t,e=>trace.push({type:e.type,trusted:e.isTrusted,visibility:document.visibilityState,pointer:e.pointerType||null}),true);</script>';
const server=createServer((req,res)=>{res.setHeader('content-type','text/html');res.setHeader('cache-control','no-store');res.end(html)});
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
  const snapshot=async phase=>{const v=await ev('({url:location.href,ready:document.readyState,visibility:document.visibilityState,focus:document.hasFocus(),touch:navigator.maxTouchPoints,hit:document.elementFromPoint(60,40)?.id,trace:window.trace||[]})');row.phases.push({phase,...v});console.log(name,phase,JSON.stringify(v));return v};
  const ready=async()=>{for(let i=0;i<60;i++){if(await ev('document.readyState==="complete" && !!window.trace').catch(()=>false))return;await sleep(100)}throw Error('load timeout')};
  const touch=async phase=>{try{const offset=await ev('window.trace.length');await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:60,y:40,id:1}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(150);const v=await snapshot(phase);return {ack:true,trusted:v.trace.slice(offset).some(e=>e.type==='touchstart'&&e.trusted)&&v.trace.slice(offset).some(e=>e.type==='touchend'&&e.trusted)}}catch(e){row.phases.push({phase,error:String(e)});return {ack:false,trusted:false,error:String(e)}}};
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
  const before=await snapshot('pre-touch');row.beforeTouch=await touch('fresh-touch');
  assert.equal(before.visibility,'visible');assert.equal(before.hit,'hit');assert(row.beforeTouch.trusted,'baseline trusted touch missing');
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
  row.after=await snapshot('after-reload');row.afterTouch=await touch('fresh-post-reload-touch');
  row.outcome=row.after.visibility==='visible'&&row.after.hit==='hit'&&row.afterTouch.trusted?'VISIBLE_TRUSTED':'OBSERVED_RED';

 }catch(e){row.outcome='INFRA_OR_BASELINE_FAIL';row.error=String(e);console.error(name,row.error)}
 finally{ws?.close();chrome.kill();for(let i=0;i<25&&chrome.exitCode===null&&chrome.signalCode===null;i++)await sleep(200);if(chrome.exitCode===null&&chrome.signalCode===null)chrome.kill('SIGKILL');await writeFile(join(out,name+'.stdout'),stdout);await writeFile(join(out,name+'.stderr'),stderr);await rm(dir,{recursive:true,force:true}).catch(()=>{})}
}
try{
  for(let i=0;i<3;i++){for(const a of (i%2===0?[false,true]:[true,false]))await cell((a?'activated':'control')+'-'+i,a)}
  await writeFile(join(out,'cells.json'),JSON.stringify(results,null,2)+'\n');
  console.log('DIAGNOSTIC',JSON.stringify(results.map(r=>({name:r.name,outcome:r.outcome,touch:r.beforeTouch,postReload:r.afterTouch,background:r.background?.visibility,foreground:r.foreground?.visibility,newDocument:r.newDocument,error:r.error,pre:r.phases.find(p=>p.phase==='pre-touch'),acks:r.acks.filter(a=>!a.ok)}))));
  assert.equal(results.length,6);assert(results.every(r=>r.outcome==='VISIBLE_TRUSTED'),'tab lifecycle reliability RED');
}finally{server.close()}
