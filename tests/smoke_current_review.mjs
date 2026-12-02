// Actual browser replay and layout witness for the current-only review.
// The same immutable GLBs are available as downloads. No product realism claim.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile,writeFile,mkdir,mkdtemp,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
const root=resolve(process.argv[2]||'site'),out=resolve(process.argv[3]||join(tmpdir(),'current-review-witnesses'));
await mkdir(out,{recursive:true});
const catalog=JSON.parse(await readFile(join(root,'review/catalog.json'),'utf8'));
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.glb':'model/gltf-binary','.png':'image/png','.svg':'image/svg+xml'};
const requests=[],missing=[],runtime=[],checks=[];let corruptNext=false,browser,ws,profile,stderr='';
const report={schema:'oneirifact.current-review-browser/v1',source_commit:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),status:'RUNNING',checks,scope:'Actual Chrome WebGL replay, not biomechanical acceptance.'};
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const server=createServer(async(req,res)=>{try{const url=new URL(req.url,'http://127.0.0.1');if(url.pathname==='/favicon.ico'){res.writeHead(204);res.end();return}assert(url.pathname.startsWith('/oneirifact/'));let rel=url.pathname.slice('/oneirifact/'.length);if(!rel||rel.endsWith('/'))rel+='index.html';const path=resolve(root,rel);assert(path.startsWith(root+'/'));requests.push(rel);let b=await readFile(path);if(corruptNext&&rel==='review/data/female25.glb'){b=Buffer.from(b);b[b.length-1]^=1;corruptNext=false}res.writeHead(200,{'Content-Type':mime[extname(path)]||'application/octet-stream','Cache-Control':'no-store','Content-Length':b.length});res.end(b)}catch(e){missing.push({url:req.url,error:e.message});res.writeHead(404);res.end()}});
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port+'/oneirifact/';
 const binary=[process.env.MOTION_BROWSER_BINARY,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);assert(binary,'Chromium required');
 profile=await mkdtemp(join(tmpdir(),'r295-current-chrome-'));
 browser=spawn(binary,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
 browser.stderr.on('data',b=>stderr=(stderr+b).slice(-10000));
 let port;for(let i=0;i<200;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break}catch{}if(browser.exitCode!==null)break;await delay(100)}assert(port,'Chrome startup '+stderr);
 const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((r,j)=>{ws.addEventListener('open',r,{once:true});ws.addEventListener('error',j,{once:true})});
 let serial=0;const pending=new Map();
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result)}if(m.method==='Runtime.exceptionThrown')runtime.push(m.params.exceptionDetails)});
 const call=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,[r,j]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))j(Error('CDP timeout '+method))},90000).unref()});
 const val=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
 const until=async expression=>{for(let i=0;i<220;i++){try{if(await val(expression))return}catch{}await delay(100)}throw Error('DOM readiness '+expression+' '+JSON.stringify(runtime.slice(-2)))};
 const shot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(out,name+'.png'),Buffer.from(r.data,'base64'))};
 const size=async(width,height,dpr=1)=>call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:false});
 const layout=async()=>val("({viewport:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,models:document.querySelectorAll('#models button').length,preview:document.getElementById('preview').naturalWidth})");
 await call('Page.enable');await call('Runtime.enable');await size(1920,1080);
 await call('Page.navigate',{url:base});await until("document.readyState==='complete'&&document.querySelector('h1')?.textContent==='Oneirifact'");
 assert(await val("document.body.innerText.includes('Review the newest human models')&&!document.querySelector('img[src^=\"gallery/\"]')"));
 await shot('r295-home-desktop');
 await call('Page.navigate',{url:base+'review/'});await until("document.readyState==='complete'&&document.querySelector('[data-qualified-count]')?.getAttribute('data-qualified-count')==='0'");
 assert(await val("document.querySelectorAll('[data-qualified-id],img,canvas,video').length===0&&!document.querySelector('a[href$=\".glb\"]')"),'Held model leaked into active review');
 checks.push({id:'qualified_only_no_stale_model',status:'PASS'});await shot('r335-qualified-review-desktop');
 await size(390,844,2);assert(await val('document.documentElement.scrollWidth<=document.documentElement.clientWidth+2'));await shot('r335-qualified-review-phone');await size(1920,1080);
 await call('Page.navigate',{url:base+'review/diagnostics.html'});await until("window.currentReview&&currentReview.getState().modelCount===4&&document.getElementById('preview').naturalWidth>0");
 const initial=await val('currentReview.getState()');assert.equal(initial.selected,'female75');assert.equal(initial.clip,'jogging');assert.equal(initial.loaded,false);
 assert(!requests.some(p=>p.endsWith('.glb')),'Heavy asset preloaded');
 let l=await layout();assert(l.scroll<=l.viewport+2&&l.models===4&&l.preview===480,JSON.stringify(l));checks.push({id:'current_only_lazy_default',...l});
 await shot('r295-review-desktop');
 for(const e of catalog.entries){
  await val('currentReview.select('+JSON.stringify(e.id)+')');await val('currentReview.load()');
  const got=await val('currentReview.getState()');assert(got.loaded,JSON.stringify(got));assert.equal(got.sha256,e.sha256);assert.equal(got.clip,e.default_clip);assert.equal(got.mode,'surface');assert.equal(got.visibleAnatomicalParts,0);
  await val('currentReview.seek(0.1)');const a=await val('currentReview.probe()');assert(a.vertices>10000&&a.max_error_m<.00002,JSON.stringify(a));
  await val("currentReview.setDisplay('organs')");const organ=await val('currentReview.getState()');assert(organ.visibleAnatomicalParts>20&&organ.mode==='organs');
  if(e.id==='female75'){await shot('r295-review-organs-desktop');await val("currentReview.setDisplay('surface')");await shot('r295-review-3d-desktop')}
  checks.push({id:e.id,sha256:got.sha256,clip:e.default_clip,probe:a,reference_parts:organ.visibleAnatomicalParts});
 }
 await size(390,844,2);await val("currentReview.select('female75')");await until("document.getElementById('preview').naturalWidth>0");l=await layout();assert(l.scroll<=l.viewport+2&&l.models===4,JSON.stringify(l));checks.push({id:'mobile_layout',...l});await shot('r295-review-phone');
 await val("currentReview.select('female25')");corruptNext=true;await val('currentReview.load()');const bad=await val('currentReview.getState()');assert(!bad.loaded&&bad.status.includes('GLB hash mismatch')&&bad.status.includes('No older model substituted'),JSON.stringify(bad));checks.push({id:'tampered_glb_rejected_no_fallback',status:'PASS'});
 await val("currentReview.select('female75')");await val('currentReview.load()');assert((await val('currentReview.getState()')).loaded,'Recovery failed');
 assert.equal(missing.length,0,JSON.stringify(missing));assert.equal(runtime.length,0,JSON.stringify(runtime.slice(-2)));
 report.status='PASS_CURRENT_REVIEW_ACTUAL_BROWSER';console.log('R295_CURRENT_BROWSER_PASS',JSON.stringify(checks));
}catch(e){report.status='FAIL';report.error=e.stack||String(e);report.runtime=runtime;report.missing=missing;report.stderr=stderr;throw e}
finally{
 await writeFile(join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');ws?.close();
 if(browser){const ended=new Promise(r=>{if(browser.exitCode!==null||browser.signalCode!==null)return r();browser.once('close',r)});browser.kill();await Promise.race([ended,delay(2000)]);if(browser.exitCode===null&&browser.signalCode===null)browser.kill('SIGKILL')}
 await new Promise(r=>server.close(r));if(profile)await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
