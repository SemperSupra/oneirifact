// Actual offline Chromium with explicit viewport emulation; no injected replacement product.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const out=resolve(process.argv[2]),head=process.argv[3],page=join(out,'index.html');
const json=async p=>JSON.parse(await readFile(p,'utf8'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const receipt=await json(join(out,'receipt.json'));
assert.equal(receipt.source_commit,head);
assert.equal(sha(await readFile(page)),receipt.html_sha256);
const graph=await json(join(out,'graph.json')),queries={};
for(const m of ['all','checked']){const file=join(out,m,'queries.json');assert.equal(sha(await readFile(file)),receipt.results[m]);queries[m]=await json(file)}
const checked=['contains_verified_catalog','inventory_sha256_verified','source_lock_sha256_verified','scene_projection_verified','plan_families_projection_verified','glb_extras_source_pin_verified'].sort();
const expected={graph,queries,checked};
const chrome=['/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].find(existsSync);
assert(chrome,'Actual Chromium required');
const profile=await mkdtemp(join(tmpdir(),'xwave8-browser-'));
const pause=ms=>new Promise(r=>setTimeout(r,ms));let browser,ws,stderr='',sequence=0;
const report={status:'RUNNING',source_commit:head,views:{},scope:'Actual Chromium desktop and emulated phone viewport; not a physical phone'};
try{
 browser=spawn(chrome,['--headless','--disable-gpu','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
 browser.stderr.on('data',b=>stderr=(stderr+b).slice(-12000));
 let port;for(let i=0;i<160;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break}catch{}await pause(100)}
 assert(port,stderr);const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((r,j)=>{ws.addEventListener('open',r,{once:true});ws.addEventListener('error',j,{once:true})});
 const pending=new Map(),errors=[];
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result)}if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails)});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++sequence;pending.set(id,[r,j]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))j(Error('CDP timeout: '+method))},30000).unref()});
 async function value(expression){const x=await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.exceptionDetails)throw Error(JSON.stringify(x.exceptionDetails));return x.result.value}
 await cdp('Page.enable');await cdp('Runtime.enable');
 for(const [name,width,height] of [['desktop',1440,1000],['phone',390,844]]){
  await cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
  await cdp('Page.navigate',{url:pathToFileURL(page).href});
  let ready=false;for(let i=0;i<100;i++){try{if(await value("document.readyState==='complete' && document.querySelectorAll('#node option').length===36")){ready=true;break}}catch{}await pause(100)}assert(ready,'Page not ready');
  const result=await value('(()=>{const E='+JSON.stringify(expected)+'; const data=JSON.parse(document.getElementById("data").textContent); const n=document.getElementById("node"),m=document.getElementById("mode"),d=document.getElementById("direction"); const rows=id=>Array.from(document.querySelectorAll("#"+id+" tr")).map(r=>Array.from(r.cells).map(c=>c.textContent)); const eq=(a,b)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw Error(JSON.stringify({actual:a,expected:b}))}; eq(data.nodes,E.graph.nodes);eq(data.edges,E.graph.edges);eq(data.queries,E.queries);eq([...data.checked].sort(),E.checked);let count=0,maxScroll=0;for(const mode of ["all","checked"]){for(const r of E.queries[mode]){n.value=r[0];m.value=mode;d.value=String(r[1]);d.dispatchEvent(new Event("change"));eq(rows("rows").map(x=>x[0]),r[2]);eq(rows("edges"),E.graph.edges.filter(x=>(x[0]===r[0]||x[1]===r[0])&&(mode==="all"||E.checked.includes(x[2]))));maxScroll=Math.max(maxScroll,document.documentElement.scrollWidth);count++}}n.value="pack:brick_bridge.glb";m.value="all";d.value="false";n.dispatchEvent(new Event("change"));return {cases:count,maxScroll,innerWidth,selected:n.value,labels:[...document.querySelectorAll("label")].map(x=>x.htmlFor),userAgent:navigator.userAgent}})()');
  assert.equal(result.cases,144);assert.equal(result.innerWidth,width);assert(result.maxScroll<=width+1,JSON.stringify(result));assert.deepEqual(result.labels,['node','mode','direction']);assert.equal(result.selected,'pack:brick_bridge.glb');
  const image=await cdp('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});const bytes=Buffer.from(image.data,'base64');assert(bytes.length>1000);await writeFile(join(out,'inspector-'+name+'.png'),bytes);
  report.views[name]={...result,width,height,screenshot_sha256:sha(bytes)};
 }
 assert.equal(errors.length,0,JSON.stringify(errors));report.status='PASS_ACTUAL_CHROMIUM';console.log('XWAVE8_BROWSER_PASS',JSON.stringify(report.views));
}catch(e){report.status='FAIL';report.error=String(e);report.stderr=stderr;throw e}finally{
 await writeFile(join(out,'browser-receipt.json'),JSON.stringify(report,null,2)+'\n');
 if(ws)ws.close();if(browser)browser.kill();await pause(250);await rm(profile,{recursive:true,force:true,maxRetries:3});
}
