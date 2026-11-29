// Browser witness of clothing/body separation, native age controls, saved design
// round-trips and absolute camera retention. Serve the actual overlaid site.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile,mkdtemp,rm,writeFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {join,resolve,extname} from 'node:path';
import {tmpdir} from 'node:os';

const root=resolve(process.argv[2]||'site'),profile=await mkdtemp(join(tmpdir(),'oneirifact-body-studio-'));
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.glb':'model/gltf-binary','.svg':'image/svg+xml'};
const server=createServer(async(req,res)=>{
  try{const url=new URL(req.url,'http://127.0.0.1');if(!url.pathname.startsWith('/oneirifact/'))throw Error('path');let rel=url.pathname.slice('/oneirifact/'.length)||'index.html';if(rel.endsWith('/'))rel+='index.html';const file=resolve(root,rel);if(!file.startsWith(root+'/'))throw Error('path');const bytes=await readFile(file);res.writeHead(200,{'Content-Type':mime[extname(file)]||'application/octet-stream'});res.end(bytes);}
  catch{res.writeHead(404);res.end();}
});
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const report={schema:'oneirifact.body-shape-studio-browser/v1',checks:[],cameras:[],shapes:[]};
let child,ws,stderr='';
try{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const browser=[process.env.ONEIRIFACT_CHROMIUM,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);assert(browser,'Chromium required');
  child=spawn(browser,['--headless','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
  child.stderr.on('data',bytes=>stderr=(stderr+bytes).slice(-10000));
  let port;for(let attempt=0;attempt<200;attempt++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break;}catch{}if(child.exitCode!==null)break;await delay(100);}assert(port,'Chromium launch: '+stderr);
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();ws=new WebSocket(targets.find(target=>target.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ws.addEventListener('open',resolve,{once:true});ws.addEventListener('error',reject,{once:true});});
  let id=0;const pending=new Map();ws.addEventListener('message',event=>{const message=JSON.parse(event.data);if(pending.has(message.id)){const [resolve,reject]=pending.get(message.id);pending.delete(message.id);message.error?reject(Error(message.error.message)):resolve(message.result);}});
  function call(method,params={}){return new Promise((resolve,reject)=>{const n=++id;pending.set(n,[resolve,reject]);ws.send(JSON.stringify({id:n,method,params}));setTimeout(()=>{if(pending.delete(n))reject(Error('CDP timeout '+method));},20000).unref();});}
  async function value(expression){const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(result.exceptionDetails)throw Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);return result.result.value;}
  async function until(expression){for(let attempt=0;attempt<180;attempt++){if(await value(expression))return;await delay(200);}throw Error('Witness timeout: '+expression+'; '+await value("document.getElementById('status')?.textContent"));}
  async function change(id,newValue,event='change'){await value(`(()=>{const element=document.getElementById(${JSON.stringify(id)});element.value=${JSON.stringify(String(newValue))};element.dispatchEvent(new Event(${JSON.stringify(event)},{bubbles:true}));})()`);}
  const loaded="document.getElementById('status')?.dataset.state==='loaded'&&document.getElementById('view').loaded";
  const cameraExpression="(()=>{const view=document.getElementById('view'),orbit=view.getCameraOrbit(),target=view.getCameraTarget();return {orbit:[orbit.theta,orbit.phi,orbit.radius],target:[target.x,target.y,target.z],fov:view.getFieldOfView()};})()";
  const cameraClose=(before,after,context)=>{for(const key of ['orbit','target'])assert(before[key].every((v,i)=>Math.abs(v-after[key][i])<1e-6),context+' '+key+' '+JSON.stringify({before,after}));assert(Math.abs(before.fov-after.fov)<1e-6,context+' field of view');report.cameras.push({context,before,after});};
  await call('Page.enable');await call('Runtime.enable');await call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:profile});
  await call('Emulation.setDeviceMetricsOverride',{width:1280,height:980,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/oneirifact/morph/'});
  await until(loaded);await until("window.bodyShapeStudio?.getSourceStatus().lifeStages===true");
  await value(`window.bodyWitnessInspect=async function(bytes){
    const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),jsonLength=view.getUint32(12,true),doc=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+jsonLength))),primitive=doc.meshes[0].primitives[0],accessor=doc.accessors[primitive.attributes.POSITION],buffer=doc.bufferViews[accessor.bufferView],offset=28+jsonLength+(buffer.byteOffset||0)+(accessor.byteOffset||0),body=bytes.subarray(offset,offset+accessor.count*12),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',body)),v=>v.toString(16).padStart(2,'0')).join('');
    return {hash,vertices:accessor.count,primitives:doc.meshes[0].primitives.length,skins:doc.skins.length,wardrobe:doc.extras.oneirifact_wardrobe,bodyBounds:{min:accessor.min,max:accessor.max}};
  }`);
  const actual=()=>value("(async()=>bodyWitnessInspect(new Uint8Array(await(await fetch(document.getElementById('view').src)).arrayBuffer())))()");
  const original=await actual();assert.equal(original.vertices,13380);assert(original.primitives>1);assert.equal(original.skins,0);assert.equal(await value("bodyShapeStudio.getDesign().schema"),'oneirifact.shared-human-design/v1');report.shapes.push({case:'adult',...original});
  await value("(async()=>{const v=document.getElementById('view'),o=v.getCameraOrbit();v.cameraOrbit='0.7rad 1.25rad '+(o.radius*.82)+'m';await v.updateComplete;v.jumpCameraToGoal();})()");
  await until("Math.abs(document.getElementById('view').getCameraOrbit().theta-.7)<1e-8");
  const before=await value(cameraExpression),source=await value("document.getElementById('view').src");
  await value("(()=>{const c=document.getElementById('body-clothing-visible');c.checked=false;c.dispatchEvent(new Event('change'));})()");
  assert.equal(await value("document.getElementById('view').src"),source);cameraClose(before,await value(cameraExpression),'hide clothes');
  assert(await value("(()=>{const m=document.getElementById('view').model.materials;return m[0].pbrMetallicRoughness.baseColorFactor[3]===1&&m.slice(1).every(x=>x.pbrMetallicRoughness.baseColorFactor[3]===0);})()"));
  assert.equal(await value("localStorage.getItem('oneirifact-clothing-visible')"),'false');
  const bare=await value('bodyWitnessInspect(bodyShapeStudio.exportModel())');assert.equal(bare.hash,original.hash);assert.equal(bare.vertices,13380);assert.equal(bare.primitives,1);assert.equal(bare.wardrobe.visible,false);
  await value('bodyShapeStudio.setClothingVisible(true)');assert(await value("document.getElementById('view').model.materials.every(m=>m.pbrMetallicRoughness.baseColorFactor[3]===1)"));cameraClose(before,await value(cameraExpression),'restore clothes');report.checks.push('clothing changes only garment materials; export retains exact complete body');
  await change('body-wardrobe-style','swim');await until(loaded);const swimming=await actual();assert.equal(swimming.hash,original.hash);assert.equal(swimming.primitives,2);cameraClose(before,await value(cameraExpression),'change garment style');
  await change('mode','advanced');await change('mix','.4','input');await change('mode','binary');assert.equal(await value("document.getElementById('status').dataset.state"),'held');assert.equal(await value("document.getElementById('mode').value"),'advanced');
  await change('presentation','feminine');await change('mode','binary');assert.equal(await value("document.getElementById('anatomy').value"),'female_reference');report.checks.push('legacy binary/advanced mode holds and independent anatomy choice preserved');
  await change('body-life-stage','toddlerhood');const toddlerDraft=await value('bodyShapeStudio.getDesign()');assert.equal(toddlerDraft.shape.schema,'oneirifact.shared-human-morphology/v2');assert.equal(toddlerDraft.shape.common.age_years,1);assert(toddlerDraft.shape.common.height_m<.8);assert.equal(toddlerDraft.life_profile.chronological_age_years,null);
  await value("document.getElementById('apply').click()");await until(loaded);const toddler=await actual();assert.notEqual(toddler.hash,original.hash);assert.equal(toddler.vertices,13380);cameraClose(before,await value(cameraExpression),'adult to one-year source body');report.shapes.push({case:'one-year source body',...toddler});
  await change('body-chronological-age','77');await change('body-functional-capability','assisted_mobility');await value("document.getElementById('apply').click()");await until(loaded);assert.equal((await actual()).hash,toddler.hash);assert.equal(await value('bodyShapeStudio.getDesign().shape.common.age_years'),1);report.checks.push('chronological age and functional annotation do not change the body');
  const saved=await value('bodyShapeStudio.getDesign()');await value("document.getElementById('save').click()");let savedFile;for(let attempt=0;attempt<100;attempt++){try{savedFile=JSON.parse(await readFile(join(profile,'shared-human-design.json'),'utf8'));break;}catch{}await delay(100);}assert.deepEqual(savedFile,saved);
  await change('body-life-stage','early_adulthood');await value(`(()=>{const transfer=new DataTransfer();transfer.items.add(new File([${JSON.stringify(JSON.stringify(savedFile))}],'saved-native-design.json',{type:'application/json'}));const input=document.getElementById('load');input.files=transfer.files;input.dispatchEvent(new Event('change'));})()`);
  await until("bodyShapeStudio.getDesign().shape.common.age_years===1");assert.deepEqual(await value('bodyShapeStudio.getDesign()'),saved);report.checks.push('native v2 JSON saved and reopened with exact independent life profile');
  const held=await value(`(()=>{const d=bodyShapeStudio.getDesign();d.shape.common.age_years=0;try{bodyShapeStudio.setDesign(d);return false;}catch{return bodyShapeStudio.getDesign().shape.common.age_years===1;}})()`);assert(held);assert(await value("document.querySelector('#body-life-stage option[value=infancy]').disabled"));report.checks.push('unsupported below-one-year geometry rejected');
  await change('body-life-stage','late_adulthood');await value("document.getElementById('apply').click()");await until(loaded);assert.equal(await value('bodyShapeStudio.getDesign().shape.common.age_years'),75);assert.equal((await actual()).vertices,13380);cameraClose(before,await value(cameraExpression),'one-year to older-adult source body');
  await value('bodyShapeStudio.setClothingVisible(false)');await call('Page.reload');await until(loaded);assert.equal(await value('bodyShapeStudio.getClothingVisible()'),false);assert(await value("document.getElementById('view').model.materials.slice(1).every(m=>m.pbrMetallicRoughness.baseColorFactor[3]===0)"));report.checks.push('shared clothing preference survives page reload');
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await delay(100);assert(await value('document.documentElement.scrollWidth<=innerWidth+1'));report.checks.push('390 px controls fit viewport');
  if(process.env.RUNNER_TEMP){await writeFile(join(process.env.RUNNER_TEMP,'body-shape-studio-browser.json'),JSON.stringify(report,null,2)+'\n');const screenshot=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(process.env.RUNNER_TEMP,'body-shape-studio-browser.png'),Buffer.from(screenshot.data,'base64'));}
  console.log('BODY_SHAPE_STUDIO_BROWSER_PASS',JSON.stringify(report));
}catch(error){console.error('BODY_STUDIO_CHROMIUM_DIAGNOSTIC',stderr);throw error;}
finally{if(ws)ws.close();if(child)child.kill();server.close();await delay(200);await rm(profile,{recursive:true,force:true,maxRetries:2});}
