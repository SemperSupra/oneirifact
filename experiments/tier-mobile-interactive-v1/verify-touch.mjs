// Derived only from the public original TD03 verifier; separate mobile emulation harness.
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createServer} from 'node:http';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const dir=await mkdtemp(join(tmpdir(),'fixture-'));const out=process.env.EVIDENCE||'.';
const files={'/':'index.html','/wasm_exec.js':'wasm_exec.js','/editor.wasm':'editor.wasm'};
const server=createServer(async(req,res)=>{if(!files[req.url]){res.writeHead(404).end();return}res.setHeader('Content-Type',req.url.endsWith('.wasm')?'application/wasm':req.url.endsWith('.js')?'text/javascript':'text/html');res.end(await readFile(files[req.url]));});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const url=`http://127.0.0.1:${server.address().port}/`;
const chrome=spawn(process.env.CHROME||'chromium',['--headless','--no-sandbox','--disable-dev-shm-usage','--remote-debugging-port=0',`--user-data-dir=${dir}`,'--window-size=1024,768','about:blank'],{stdio:'ignore'});
let ws;const sleep=ms=>new Promise(r=>setTimeout(r,ms));const rows=[];const pass=(name,value)=>{rows.push({name,value});console.log('PASS',name,JSON.stringify(value))};
try{
 let port;for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(dir,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await sleep(100)}}assert(port,'Chrome debug port');
 const targets=await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject});
 let id=0;const waiting=new Map();ws.onmessage=event=>{const m=JSON.parse(event.data);if(waiting.has(m.id)){const [ok,no]=waiting.get(m.id);waiting.delete(m.id);m.error?no(m.error):ok(m.result)}};
 const cdp=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;waiting.set(n,[resolve,reject]);ws.send(JSON.stringify({id:n,method,params}));setTimeout(()=>{if(waiting.delete(n))reject(Error(method+' timeout'))},10000).unref()});
 const ev=async expression=>{const r=await cdp('Runtime.evaluate',{expression,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
 await cdp('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true,screenWidth:390,screenHeight:844});
 await cdp('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:2});
 const center=async selector=>ev('(()=>{const e=document.querySelector('+JSON.stringify(selector)+');e.scrollIntoView({block:"center",inline:"center",behavior:"instant"});const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()');
 const click=async selector=>{const p=await center(selector);await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...p,id:1}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(150)};
 const trace=()=>ev("window.td04Trace");
 const installTrace=()=>ev("window.td04Trace=[]; for(const t of ['touchstart','touchend','touchcancel','pointerdown','pointerup','click']) document.addEventListener(t,e=>td04Trace.push({type:e.type,trusted:e.isTrusted,pointer:e.pointerType||null,target:e.target.id}),true); true");
 const text=sel=>ev(`document.querySelector('${sel}').textContent`);const setX=async x=>{await click('#x');await cdp('Input.dispatchKeyEvent',{type:'keyDown',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await cdp('Input.dispatchKeyEvent',{type:'keyUp',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await cdp('Input.insertText',{text:String(x)})};
 const nav=await cdp('Page.navigate',{url});assert(!nav.errorText,nav.errorText);for(let i=0;i<100;i++){if(await ev(`document.querySelector('#status')?.textContent`).catch(()=>null)==='Ready')break;await sleep(100)}assert.equal(await text('#status'),'Ready');const raw=await text('#source');assert.equal(raw,'{"revision":0,"x":20}');pass('actual WASM ready',raw);await installTrace();const metrics=await ev('({width:innerWidth,height:innerHeight,touch:navigator.maxTouchPoints,screenWidth:screen.width})');assert(metrics.touch>=2);assert.equal(metrics.screenWidth,390);pass('mobile portrait emulation',metrics);
 await click('#object');assert.equal(await text('#status'),'Selected');pass('trusted touch selects rendered object',true);
 await setX(90);await click('#preview');assert.equal(await text('#status'),'Preview only');assert.equal(await ev(`document.querySelector('#object').getAttribute('x')`),'90');assert.equal(await text('#source'),raw);pass('preview changes viewport not source',90);
 await click('#cancel');assert.equal(await ev(`document.querySelector('#object').getAttribute('x')`),'20');assert.equal(await text('#source'),raw);pass('cancel restores source view',true);
 const p=await center('#select');await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...p,id:1}]});await cdp('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});await sleep(150);assert.equal(await text('#source'),raw);assert.equal(await text('#status'),'Cancelled');assert((await trace()).some(e=>e.type==='touchcancel'&&e.trusted));pass('cancelled touch does not mutate or activate',true);
 await click('#select');assert.equal(await text('#status'),'Selected');const events=await trace();assert(events.some(e=>e.type==='touchstart'&&e.trusted&&e.target==='object'));assert(events.some(e=>e.type==='pointerdown'&&e.trusted&&e.pointer==='touch'));assert(events.some(e=>e.type==='touchend'&&e.trusted));pass('trusted mobile touch and pointer trace',events);await writeFile(join(out,'touch.json'),JSON.stringify(events,null,2)+'\n');
 await setX(120);await click('#preview');await click('#commit');const committed=await text('#source');assert.equal(committed,'{"revision":1,"x":120}');pass('committed typed revision',committed);
 const stale=await ev(`JSON.parse(fixtureEdit(JSON.stringify({op:'commit',expected:0,x:1})))`);assert.equal(stale.error,'stale revision');assert.equal(stale.raw,committed);pass('stale CAS denied',stale.error);
 const invalid=await ev(`JSON.parse(fixtureEdit(JSON.stringify({op:'open',raw:'{"revision":1,"x":120,"x":1}'})))`);assert.equal(invalid.error,'invalid snapshot');assert.equal(invalid.raw,committed);pass('duplicate snapshot key denied',invalid.error);
 await click('#save');await cdp('Page.setWebLifecycleState',{state:'frozen'});await sleep(150);await cdp('Page.setWebLifecycleState',{state:'active'});assert.equal(await text('#source'),committed);pass('browser freeze/resume source retained',true);await cdp('Page.reload');for(let i=0;i<100;i++){if(await ev(`document.querySelector('#status')?.textContent`).catch(()=>null)==='Ready')break;await sleep(100)}assert.equal(await text('#source'),raw);await click('#reopen');assert.equal(await text('#source'),committed);const read=await ev(`JSON.parse(fixtureEdit(JSON.stringify({op:'read'})))`);assert.equal(read.digest,createHash('sha256').update(committed).digest('hex'));pass('reload/reopen exact digest',read.digest);
 const shot=await cdp('Page.captureScreenshot',{format:'png'});await writeFile(join(out,'browser.png'),Buffer.from(shot.data,'base64'));await writeFile(join(out,'browser.json'),JSON.stringify(rows,null,2)+'\n');
}finally{ws?.close();chrome.kill();server.close();await sleep(250);await rm(dir,{recursive:true,force:true}).catch(()=>{})}
