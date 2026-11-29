// R268 actual Chromium render/screenshot, no third-party framework or remote fixtures.
import {spawn} from "node:child_process";
import {createServer} from "node:http";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir,mkdtemp,rm} from "node:fs/promises";
import {existsSync} from "node:fs";
import {resolve,extname,join} from "node:path";
import {tmpdir} from "node:os";
import assert from "node:assert/strict";
const root=resolve("site"),out=resolve(process.argv[2]||"r268-coverage-output");
const mime={".html":"text/html",".mjs":"text/javascript",".js":"text/javascript",".css":"text/css",".json":"application/json"};
const srv=createServer(async(req,res)=>{try{let rel=new URL(req.url,"http://127.0.0.1").pathname.slice(1);let target=resolve(root,rel);if(!target.startsWith(root+"/"))throw Error("path");const data=await readFile(target);res.writeHead(200,{"content-type":mime[extname(target)]||"application/octet-stream"});res.end(data)}catch{res.writeHead(404);res.end()}});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const profile=await mkdtemp(join(tmpdir(),"oneirifact-r268-"));
let browser,ws,browserStderr="",browserClosed=null;
try{
  await mkdir(out,{recursive:true});
  await new Promise(r=>srv.listen(0,"127.0.0.1",r));
  const bin=[process.env.ONEIRIFACT_CHROMIUM,"/usr/bin/google-chrome","/usr/bin/chromium"].filter(Boolean).find(existsSync);
  assert(bin,"real Chromium required");
  browser=spawn(bin,["--headless","--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--no-first-run","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{stdio:["ignore","ignore","pipe"]});
  browser.stderr.on("data",data=>{browserStderr=(browserStderr+String(data)).slice(-16000)});
  browser.on("error",error=>{browserStderr=(browserStderr+" CHILD_ERROR "+error.message).slice(-16000);browserClosed={error:error.code||"SPAWN_ERROR"}});
  browser.once("close",(code,signal)=>{browserClosed={code,signal}});
  let port;
  for(let i=0;i<150;i++){try{port=(await readFile(join(profile,"DevToolsActivePort"),"utf8")).split("\n")[0];if(port)break}catch{}if(browserClosed)break;await wait(100)}
  assert(port,"Chromium DevTools port required; "+JSON.stringify({binary:bin,child:browserClosed,stderr:browserStderr}));
  const pages=await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
  ws=new WebSocket(pages.find(p=>p.type==="page").webSocketDebuggerUrl);
  await new Promise((yes,no)=>{ws.addEventListener("open",yes,{once:true});ws.addEventListener("error",no,{once:true})});
  let seq=0;const pending=new Map();
  ws.addEventListener("message",ev=>{let d=JSON.parse(ev.data);if(pending.has(d.id)){let [yes,no]=pending.get(d.id);pending.delete(d.id);d.error?no(Error(d.error.message)):yes(d.result)}});
  const call=(method,params={})=>new Promise((yes,no)=>{let id=++seq;pending.set(id,[yes,no]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))no(Error("CDP timeout "+method))},20000).unref()});
  const val=async expression=>{let r=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error("JS evaluation failed");return r.result.value};
  await call("Page.enable");
  const receipts=[];
  for(const [name,width,height,dpr] of [["desktop",1920,1080,1.5],["mobile",390,844,2]]){
    await call("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:dpr,mobile:name==="mobile"});
    await call("Page.navigate",{url:"http://127.0.0.1:"+srv.address().port+"/anatomy/coverage.html"});
    let state;
    for(let i=0;i<160;i++){state=await val("({loaded:document.getElementById('status')?.dataset.loaded,rows:document.querySelectorAll('#coverage-rows tr').length,stageRows:document.querySelectorAll('#stage-rows tr').length,scrollWidth:document.documentElement.scrollWidth,viewport:innerWidth})");if(state?.loaded)break;await wait(125)}
    assert.equal(state?.loaded,"true",JSON.stringify(state));
    assert.equal(state.rows,15);
    assert.equal(state.stageRows,8,"All eight source life-stage rows must be present");
    assert(state.scrollWidth <= width+3,"horizontal document overflow "+JSON.stringify(state));
    const control=await val("(()=>{const input=document.getElementById('search').getBoundingClientRect();const panel=document.querySelector('.tools').closest('.panel').getBoundingClientRect();return {left:input.left,right:input.right,panelRight:panel.right}})()");
    assert(control.right <= Math.min(width,control.panelRight-4),"search input escapes panel: "+JSON.stringify(control));
    if(name==="mobile"){const mobile=await val("({stageTop:document.querySelector('#stage-details').getBoundingClientRect().top,headerH:document.querySelector('header').getBoundingClientRect().height})");assert(mobile.stageTop<height,"No life-stage inspection control visible in first mobile viewport "+JSON.stringify(mobile));assert(mobile.headerH<105,"Long mobile header "+JSON.stringify(mobile));}
    let shot=await call("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
    const buffer=Buffer.from(shot.data,"base64"),sha256=createHash("sha256").update(buffer).digest("hex");
    await writeFile(join(out,"anatomy-coverage-"+name+".png"),buffer);
    receipts.push({viewport:name,width,height,dpr,systems:state.rows,sha256,bytes:buffer.length});
    if(name==="desktop"){
      await val("(()=>{const d=document.getElementById('stage-details');d.open=true;d.scrollIntoView({block:'start'});return d.querySelectorAll('tbody tr').length})()");
      assert.equal(await val("document.querySelectorAll('#stage-rows tr').length"),8);
      const stage=await call("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
      const raw=Buffer.from(stage.data,"base64");await writeFile(join(out,"anatomy-life-stages-expanded-desktop.png"),raw);
      receipts.push({viewport:"desktop-expanded-stage-matrix",width,height,dpr,systems:8,sha256:createHash("sha256").update(raw).digest("hex"),bytes:raw.length});
    }
  }
  await writeFile(join(out,"receipt.json"),JSON.stringify({source:"public-oneirifact-main-or-pr",browser:"real Chromium CDP",state:"PASS_SCREENSHOT_INVENTORY_ONLY",screenshots:receipts},null,2)+"\n");
  console.log("R268_ACTUAL_COVERAGE_SCREENSHOTS_PASS",JSON.stringify(receipts));
}finally{
  try{ws?.close()}catch{}
  if(browser){
    const closed=new Promise(resolve=>{
      if(browser.exitCode!==null||browser.signalCode!==null)resolve();
      else browser.once("close",resolve);
    });
    browser.kill();
    await Promise.race([closed,wait(2000)]);
    if(browser.exitCode===null&&browser.signalCode===null)browser.kill("SIGKILL");
  }
  await new Promise(resolve=>srv.close(resolve));
  await rm(profile,{recursive:true,force:true,maxRetries:6,retryDelay:250});
}
