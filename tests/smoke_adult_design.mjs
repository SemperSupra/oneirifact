// Actual Chromium CDP browser witness. No extra test framework or remote URLs.
import {spawn} from "node:child_process";
import {createServer} from "node:http";
import {readFile,mkdtemp,rm,writeFile} from "node:fs/promises";
import {existsSync} from "node:fs";
import {join,resolve,extname} from "node:path";
import {tmpdir} from "node:os";
import assert from "node:assert/strict";
const root=resolve(process.argv[2]||"site");
const mime={".html":"text/html",".js":"text/javascript",".mjs":"text/javascript",".css":"text/css",".json":"application/json",".png":"image/png",".glb":"model/gltf-binary",".txt":"text/plain",".svg":"image/svg+xml"};
const server=createServer(async(req,res)=>{
  try{
    let path=new URL(req.url,"http://127.0.0.1").pathname;
    if(!path.startsWith("/oneirifact/"))throw Error("path");
    let rel=path.slice("/oneirifact/".length)||"index.html";if(rel.endsWith("/"))rel+="index.html";
    const target=resolve(root,rel);if(!target.startsWith(root+"/"))throw Error("path");
    let data=await readFile(target);res.writeHead(200,{"Content-Type":mime[extname(target)]||"application/octet-stream"});res.end(data);
  }catch(e){res.writeHead(404);res.end();}
});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const profile=await mkdtemp(join(tmpdir(),"oneirifact-viewer-"));
let child,ws,stderr="";try{
  await new Promise(r=>server.listen(0,"127.0.0.1",r));
  const base="http://127.0.0.1:"+server.address().port+"/oneirifact/";
  const browser=[process.env.ONEIRIFACT_CHROMIUM,"/usr/bin/google-chrome","/usr/bin/chromium","/usr/bin/chromium-browser"].filter(Boolean).find(existsSync);assert(browser,"Chromium required");
  child=spawn(browser,["--headless","--disable-dev-shm-usage","--disable-background-networking","--no-first-run","--no-sandbox","--enable-unsafe-swiftshader","--use-gl=angle","--use-angle=swiftshader","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{stdio:["ignore","ignore","pipe"]});
  child.stderr.on("data",b=>{stderr=(stderr+b.toString()).slice(-12000)});
  let port;for(let i=0;i<300;i++){try{port=(await readFile(join(profile,"DevToolsActivePort"),"utf8")).split("\n")[0];if(port)break}catch{}if(child.exitCode!==null)break;await wait(150)}assert(port,"CDP port; exit="+child.exitCode+" stderr="+stderr);
  const targets=await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();ws=new WebSocket(targets.find(t=>t.type==="page").webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
  let id=0;const pending=new Map();
  ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result)}});
  function call(method,params={}){return new Promise((r,j)=>{const n=++id;pending.set(n,[r,j]);ws.send(JSON.stringify({id:n,method,params}));setTimeout(()=>{if(pending.delete(n))j(Error("CDP timeout "+method))},20000).unref()})}
  async function val(expression){const r=await call("Runtime.evaluate",{expression,returnByValue:true});if(r.exceptionDetails)throw Error("evaluation failed");return r.result.value}
  async function until(expression){for(let i=0;i<160;i++){try{if(await val(expression))return}catch{}await wait(250)}throw Error("witness timeout: "+expression)}
  await call("Page.enable");await call("Runtime.enable");
  for(const size of [[1280,900],[390,844]]){
    await call("Emulation.setDeviceMetricsOverride",{width:size[0],height:size[1],deviceScaleFactor:1,mobile:false});
    await call("Page.navigate",{url:base+"morph/"});
    await until("document.getElementById('status')?.dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    await until("document.documentElement.dataset.humanShell==='ready'");
    assert(await val("document.querySelectorAll('.human-nav a').length===4 && document.querySelector('.human-nav a[aria-current=page]').dataset.humanPage==='morph'"),'shared human demo navigation');
    await val("(()=>{const t=document.getElementById('human-theme');t.value='light';t.dispatchEvent(new Event('change'));return true})()");
    assert(await val("document.documentElement.dataset.theme==='light' && localStorage.getItem('oneirifact-theme')==='light'"),'shared theme preference');
    assert(await val("document.getElementById('blend').hidden && document.getElementById('gender').options.length===2"));
    const old=await val("document.querySelector('model-viewer').src");
    await val("document.getElementById('male').click()");await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    assert.notEqual(await val("document.querySelector('model-viewer').src"),old);
    await val("(()=>{let x=document.getElementById('mode');x.value='advanced';x.dispatchEvent(new Event('change'));let m=document.getElementById('mix');m.value='.4';m.dispatchEvent(new Event('input'));x.value='binary';x.dispatchEvent(new Event('change'));return true})()");
    assert(await val("document.getElementById('mode').value==='advanced' && document.getElementById('status').dataset.state==='held' && document.getElementById('anatomy').value==='male_reference'"));
    await val("(()=>{let x=document.getElementById('presentation');x.value='feminine';x.dispatchEvent(new Event('change'));let m=document.getElementById('mode');m.value='binary';m.dispatchEvent(new Event('change'));let s=document.getElementById('shoulder');s.value='.8';s.dispatchEvent(new Event('input'));document.getElementById('apply').click();return true})()");
    await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    assert(await val("document.getElementById('mode').value==='binary' && document.getElementById('anatomy').value==='male_reference' && document.documentElement.scrollWidth<=innerWidth+1"));
    await val("document.getElementById('view').scrollIntoView({block:'start'})");await wait(300);const shot=await call("Page.captureScreenshot",{format:"png"});if(process.env.RUNNER_TEMP)await writeFile(join(process.env.RUNNER_TEMP,"morph-browser-"+size[0]+".png"),Buffer.from(shot.data,"base64"));console.log("R236_BROWSER_MODE_PASS",size.join("x"));
    await until("document.getElementById('use-design-motion')");
    await val("document.getElementById('use-design-motion').click()");
    await until("location.pathname.endsWith('/motion/') && window.motionStudio && !document.getElementById('morph-fields').hidden && Number(document.getElementById('shape-shoulder').value)===.8 && document.getElementById('morph-anatomy').value==='male_reference' && document.getElementById('morph-presentation').value==='feminine'");
    assert(await val("(()=>{const d=JSON.parse(localStorage.getItem('oneirifact-human-design-v1'));return d.schema==='oneirifact.shared-human-design/v1' && d.shape.regional.shoulder===.8 && d.shape.anatomical_configuration==='male_reference' && d.presentation==='feminine'})()"),'exact explicit design transferred across demos');
  }
}catch(e){console.error("CHROMIUM_DIAGNOSTIC",stderr);throw e;}finally{if(ws)ws.close();if(child)child.kill();server.close();await wait(300);await rm(profile,{recursive:true,force:true,maxRetries:2});}
