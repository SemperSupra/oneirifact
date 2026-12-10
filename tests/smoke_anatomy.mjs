// Actual Chromium CDP browser witness. No extra test framework or remote URLs.
import {spawn} from "node:child_process";
import {createServer} from "node:http";
import {readFile,mkdtemp,rm,writeFile} from "node:fs/promises";
import {existsSync} from "node:fs";
import {join,resolve,extname} from "node:path";
import {tmpdir} from "node:os";
import assert from "node:assert/strict";
const root=resolve("site");
const mime={".html":"text/html",".js":"text/javascript",".css":"text/css",".json":"application/json",".png":"image/png",".glb":"model/gltf-binary",".txt":"text/plain",".svg":"image/svg+xml"};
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
  async function val(expression){const r=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error("evaluation failed");return r.result.value}
  async function until(expression){for(let i=0;i<160;i++){try{if(await val(expression))return}catch{}await wait(250)}throw Error("witness timeout: "+expression)}
  const lock=JSON.parse(await readFile(resolve('gallery/anatomy-release-lock.json'),'utf8'));
  const extended=lock.datasets>=6;
  assert([4,6,7].includes(lock.datasets),'supported pinned catalog count');
  await call("Page.enable");await call("Runtime.enable");
  for(const size of [[1280,900],[768,1024],[390,844],[844,390]]){
    await call("Emulation.setDeviceMetricsOverride",{width:size[0],height:size[1],deviceScaleFactor:1,mobile:false});
    await call("Page.navigate",{url:base+"anatomy/"});
    await until("document.title.includes('Anatomy Explorer') && document.getElementById('status').dataset.state==='image' && document.getElementById('preview').naturalWidth>0");
    await until("document.documentElement.dataset.humanShell==='ready'");
    assert(await val("document.querySelectorAll('.human-nav a').length===4 && document.querySelector('.human-nav a[aria-current=page]').dataset.humanPage==='anatomy'"),"shared navigation and active route");
    assert(await val("document.getElementById('dataset').options.length==="+lock.datasets+" && !document.querySelector('model-viewer').hasAttribute('src')"));
    const sex=size[0]===390||size[0]===768?'female':'male';
    await val("(()=>{const s=document.getElementById('dataset');s.value='"+sex+"';s.dispatchEvent(new Event('change'));const l=document.getElementById('layer');l.value='"+sex+"-skeletal';l.dispatchEvent(new Event('change'));document.getElementById('start').click();return true})()");
    await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    assert(await val("document.querySelector('model-viewer').getCameraOrbit().radius>0"));
    await val("document.getElementById('side').click()");
    await until("Math.abs(document.querySelector('model-viewer').getCameraOrbit().theta - Math.PI/2)<0.04");
    await until("document.getElementById('inventory').children.length>0");
    assert(await val("document.documentElement.scrollWidth<=innerWidth+1"));
    await val("(()=>{const s=document.getElementById('search');s.value='femur';s.dispatchEvent(new Event('input'));return true})()");
    assert(await val("document.getElementById('inventory').children.length>0"));
    // A small organ must retain the same body-relative frame, including the
    // user's orbit and zoom, after model-viewer's own auto-fit has completed.
    if(size[0]===1280||size[0]===390){
      const readCamera="(()=>{const v=document.getElementById('viewer'),o=v.getCameraOrbit(),t=v.getCameraTarget();return {orbit:[o.theta,o.phi,o.radius],target:[t.x,t.y,t.z],fov:v.getFieldOfView(),frame:v.dataset.frameId,dimensions:JSON.stringify(v.getDimensions())}})()";
      await val("(async()=>{const v=document.getElementById('viewer'),o=v.getCameraOrbit();v.cameraOrbit='0.7rad 1.3rad '+(o.radius*.8)+'m';await v.updateComplete;v.jumpCameraToGoal();return true})()");
      await until("Math.abs(document.getElementById('viewer').getCameraOrbit().theta-.7)<.0001");
      const before=await val(readCamera);
      const organ=sex==='male'?'male-endocrine':'female-cardiac';
      await val("(()=>{const l=document.getElementById('layer');l.value='"+organ+"';l.dispatchEvent(new Event('change'));return true})()");
      await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
      const after=await val(readCamera);
      assert.equal(after.frame,sex);assert.notEqual(after.dimensions,before.dimensions,'actual different organ model loaded');
      for(const k of ['orbit','target'])for(let i=0;i<3;i++)assert(Math.abs(after[k][i]-before[k][i])<1e-5,'preserve camera '+k+' '+i);
      assert(Math.abs(after.fov-35)<1e-10);assert(Math.abs(before.fov-35)<1e-10);
      await val("(async()=>{const v=document.getElementById('viewer');v.maxCameraOrbit='auto auto auto';v.cameraTarget='auto auto auto';v.cameraOrbit='auto auto auto';await v.updateComplete;v.jumpCameraToGoal();return true})()");
      const autoFitCorruption=await val(readCamera);
      assert(autoFitCorruption.target.some((x,i)=>Math.abs(x-after.target[i])>.01)||Math.abs(autoFitCorruption.orbit[2]-after.orbit[2])>.01,'negative control detects per-organ auto framing');
      await val("document.getElementById('reset').click()");
      await until("Math.abs(document.getElementById('viewer').getCameraOrbit().theta)<.0001");
      const reset=await val(readCamera);assert(reset.orbit[2]>after.orbit[2],'reset restores full body distance');
      if(process.env.RUNNER_TEMP)await writeFile(join(process.env.RUNNER_TEMP,'anatomy-frame-'+sex+'.json'),JSON.stringify({before,after,autoFitCorruption,reset},null,2));
      console.log('ANATOMY_FIXED_DONOR_FRAME_PASS',sex,organ,JSON.stringify({before,after,autoFitCorruption,reset}));
      await val("(()=>{const l=document.getElementById('layer');l.value='"+sex+"-skeletal';l.dispatchEvent(new Event('change'));return true})()");
      await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    }
    if(size[1]<=550&&size[0]>740)assert(await val("(()=>{const r=document.querySelector('model-viewer').getBoundingClientRect();return Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>=160})()"),"landscape visible model area");
    await val("document.getElementById('display').scrollIntoView({block:'start',behavior:'instant'})");
    await wait(250);
    const shot=await call("Page.captureScreenshot",{format:"png"});if(process.env.RUNNER_TEMP)await writeFile(join(process.env.RUNNER_TEMP,"anatomy-"+size[0]+"x"+size[1]+".png"),Buffer.from(shot.data,"base64"));
    await val("document.getElementById('image').click()");
    await until("document.getElementById('status').dataset.state==='image' && document.getElementById('preview').naturalWidth>0");
    assert(await val("document.getElementById('image').textContent==='Whole-reference image' && document.getElementById('status').textContent.includes('Selected model: '+document.getElementById('layer').selectedOptions[0].textContent)"),'selected vs displayed scope');
    const selectedBeforeEvidence=await val("document.getElementById('layer').value");
    await val("document.getElementById('evidence-tab').click()");
    assert(await val("document.querySelector('[data-viewer-panels=anatomy]').getClientRects().length===0"),'explorer toolbar must not intercept evidence');
    await until("document.querySelectorAll('#evidence-content table').length===2 && document.querySelector('#evidence-content img').naturalWidth>0");
    assert(await val("document.getElementById('evidence-content').textContent.includes('119 of 143')"));
    await val("document.getElementById('explore-tab').click()");
    assert(await val("document.querySelector('[data-viewer-panels=anatomy]').getClientRects().length>0"),'explorer toolbar restored');
    assert.equal(await val("document.getElementById('layer').value"),selectedBeforeEvidence,'presentation switching preserves selected source');
    console.log("ANATOMY_VIEWER_PASS",size.join("x"),sex);
  }
  // Separate donor candidate and recovered organ must also render, not just list.
  await call("Page.navigate",{url:base+"anatomy/"});
  await until("document.getElementById('status').dataset.state==='image'");
  for(const id of lock.datasets===7?['ct','pineal','pelvis','digits','mammary']:extended?['ct','pineal','pelvis','digits']:['ct','pineal']){
    await val("(()=>{const d=document.getElementById('dataset');d.value='"+id+"';d.dispatchEvent(new Event('change'));document.getElementById('start').click();return true})()");
    await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
    if(extended&&['pelvis','digits'].includes(id)){
      assert(await val("!document.getElementById('dataset-receipt').hidden"));
      await until("document.getElementById('inventory').children.length>0");
      if(id==='digits'){
        for(const k of ['digit-hand-right','digit-foot-left','digit-foot-right']){
          await val("(()=>{const l=document.getElementById('layer');l.value='"+k+"';l.dispatchEvent(new Event('change'));return true})()");
          await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
        }
      }
      await val("document.getElementById('display').scrollIntoView({block:'start',behavior:'instant'})");
      await wait(250);
      assert(await val("(()=>{const r=document.querySelector('model-viewer').getBoundingClientRect();return Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>=160})()"));
      const shot=await call("Page.captureScreenshot",{format:"png"});if(process.env.RUNNER_TEMP)await writeFile(join(process.env.RUNNER_TEMP,"anatomy-"+id+".png"),Buffer.from(shot.data,"base64"));
    }
    if(id==='mammary'){
      assert(await val("document.getElementById('layer').options.length===16 && !document.getElementById('dataset-receipt').hidden"));
      const ids=await val("Array.from(document.getElementById('layer').options).map(x=>x.value)");
      for(const k of ids.slice(1)){
        await val("(()=>{const l=document.getElementById('layer');l.value="+JSON.stringify(k)+";l.dispatchEvent(new Event('change'));return true})()");
        await until("document.getElementById('status').dataset.state==='loaded' && document.querySelector('model-viewer').loaded");
      }
      await until("document.getElementById('inventory').children.length===1");
      console.log("MAMMARY_ALL_16_LOADED");
    }
    await val("document.getElementById('image').click()");
    console.log("ANATOMY_SEPARATE_REFERENCE_PASS",id);
  }
}catch(e){console.error("CHROMIUM_DIAGNOSTIC",stderr);throw e;}finally{if(ws)ws.close();if(child)child.kill();server.close();await wait(300);await rm(profile,{recursive:true,force:true,maxRetries:2});}
