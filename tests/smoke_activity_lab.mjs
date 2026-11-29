// Actual Chromium/WebGL2 regressions for the activity/wardrobe/contact UI.
// Usage: MOTION_BROWSER_BINARY=/path/to/chrome node tests/smoke_activity_lab.mjs [site] [evidence-directory]
// Serves only local project assets. No browser account or external service is used.
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile,writeFile,mkdtemp,mkdir,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';

const root=resolve(process.argv[2]||'site');
const out=resolve(process.argv[3]||process.env.RUNNER_TEMP||join(tmpdir(),'oneirifact-activity-lab'));
await mkdir(out,{recursive:true});
const delay=ms=>new Promise(r=>setTimeout(r,ms)),errors=[],requests=[];
const report={schema:'oneirifact.activity-lab-browser-regression/v1',status:'RUNNING',node_version:process.version,source_files:{},checks:[],limits:[
  'This checks local Chromium/WebGL2 behavior and evaluated geometry immutability, not physical mobile hardware.',
  'Crossing diagnostics and clothing shells are inspection tools; passing UI tests does not establish realistic motion, contact forces, cloth dynamics or biological accuracy.'
]};
try{report.source_commit=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim()}catch{}
for(const name of ['human/wardrobe.js','human/activity-motion.js','human/contact-audit.js','motion/motion-activity-ui.js','motion/motion-renderer.js','motion/motion.js','motion/index.html']){
  report.source_files[name]=createHash('sha256').update(await readFile(join(root,name))).digest('hex');
}
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.css':'text/css','.png':'image/png','.svg':'image/svg+xml','.glb':'model/gltf-binary','.mp4':'video/mp4','.bin':'application/octet-stream'};
const server=createServer(async(req,res)=>{
  try{
    const path=new URL(req.url,'http://127.0.0.1').pathname;requests.push(path);
    if(path==='/favicon.ico'){res.writeHead(204);res.end();return}
    assert(path.startsWith('/oneirifact/'));
    let rel=path.slice('/oneirifact/'.length)||'index.html';if(rel.endsWith('/'))rel+='index.html';
    const file=resolve(root,rel);assert(file.startsWith(root+'/'));
    const data=await readFile(file);res.writeHead(200,{'Content-Type':mime[extname(file)]||'application/octet-stream','Cache-Control':'no-store'});res.end(data);
  }catch(e){res.writeHead(404);res.end();errors.push({url:req.url,message:e.message})}
});
let browser,ws,stderr='';const profile=await mkdtemp(join(tmpdir(),'activity-lab-chromium-'));
try{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const base='http://127.0.0.1:'+server.address().port+'/oneirifact/';
  const binary=[process.env.MOTION_BROWSER_BINARY,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);
  assert(binary,'Set MOTION_BROWSER_BINARY to a working Chromium executable.');
  browser=spawn(binary,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
  browser.stderr.on('data',d=>stderr=(stderr+d).slice(-12000));let port;
  for(let i=0;i<200;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break}catch{}if(browser.exitCode!==null)break;await delay(100)}
  assert(port,'Chromium startup: '+stderr);
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.addEventListener('open',r,{once:true});ws.addEventListener('error',j,{once:true})});
  let serial=0;const pending=new Map();
  ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result)}if(m.method==='Runtime.exceptionThrown')errors.push({runtime:m.params.exceptionDetails})});
  const call=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,[r,j]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))j(Error('CDP timeout '+method))},90000).unref()});
  const value=async expression=>{const v=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});if(v.exceptionDetails)throw Error(JSON.stringify(v.exceptionDetails));return v.result.value};
  const until=async expression=>{for(let i=0;i<200;i++){try{if(await value(expression))return}catch{}await delay(100)}throw Error('Timed out '+expression)};
  const screenshot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(out,name+'.png'),Buffer.from(r.data,'base64'))};
  const navigate=async query=>{await call('Page.navigate',{url:base+'motion/?'+query});await until('Boolean(window.motionStudio?.state?.packages?.length)')};
  const check=async(name,expression,validate)=>{const result=await value(expression);report.checks.push({name,...result});validate(result);console.log('ACTIVITY_LAB_CHECK',name)};
  await call('Page.enable');await call('Runtime.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});

  // Initial unloaded operations used to confuse the load3d token increment with
  // an intervening user selection, silently cancelling legitimate work.
  await navigate('package=r245-male185flat&clip=walking');
  assert(await value('!motionStudio.state.renderer'));
  await value("(()=>{const c=document.getElementById('wardrobe-visible');c.checked=false;c.dispatchEvent(new Event('change'));})()");
  await until("Boolean(motionStudio.state.renderer)&&motionStudio.state.mode==='3d'&&motionStudio.state.renderer.wardrobeVisible===false");
  await check('initial_unloaded_clothing_toggle',"(()=>{const r=motionStudio.state.renderer;return {mode:motionStudio.state.mode,visible:r.wardrobeVisible,body_vertices:r.model.meshes.find(m=>m.skin===0).count};})()",r=>{assert.equal(r.mode,'3d');assert.equal(r.visible,false);assert.equal(r.body_vertices,13380)});
  await value("(()=>{const c=document.getElementById('wardrobe-visible');c.checked=true;c.dispatchEvent(new Event('change'));})()");
  await navigate('package=r245-male185flat&clip=walking');
  await check('initial_unloaded_build',`(async()=>{const unloaded=!motionStudio.state.renderer;const r=await motionStudio.buildActivity('pushup-palms');return {unloaded,built:!!r,active:motionStudio.state.activeActivity?.id,clip:motionStudio.state.clip?.animation_name,has_renderer:!!motionStudio.state.renderer};})()`,r=>{assert(r.unloaded&&r.built&&r.has_renderer);assert.equal(r.active,'pushup-palms');assert.equal(r.clip,'r260:pushup-palms')});
  await navigate('package=r245-male185flat&clip=walking');
  await check('initial_unloaded_pose_check',`(async()=>{const unloaded=!motionStudio.state.renderer;const r=await motionStudio.checkContacts();return {unloaded,returned_report:!!r,kind:motionStudio.state.contactReport?.kind,time:r?.frame?.time_s};})()`,r=>{assert(r.unloaded&&r.returned_report);assert.equal(r.kind,'CURRENT_FRAME');assert.equal(r.time,0)});
  await navigate('package=r245-male185flat&clip=walking');
  await check('initial_unloaded_scan',`(async()=>{const unloaded=!motionStudio.state.renderer;const r=await motionStudio.scanContacts();return {unloaded,kind:r?.kind,samples:r?.reports?.length,final_model_time:motionStudio.state.renderer.model.time,final_state_time:motionStudio.state.time};})()`,r=>{assert(r.unloaded);assert.equal(r.kind,'THIRTEEN_PHASE_SAMPLES');assert.equal(r.samples,13);assert.equal(r.final_model_time,r.final_state_time)});

  await value(`(()=>{const s=motionStudio.state,r=s.renderer;s.time=1.1;r.pose(s.clip.animation_name,s.time);r.frame();const box=document.getElementById('wardrobe-visible');if(!box.checked)box.click();window.__toggleBefore={time:s.time,bytes:new Uint8Array(r.model.buffer).slice(),body:r.gpuVertices(0),source:r.model.meshes[0].position.slice(),worlds:r.model.worlds.map(x=>Array.from(x)),target:[...r.target],distance:r.distance,azimuth:r.azimuth,elevation:r.elevation};document.getElementById('studio').scrollIntoView({block:'start'});})()`);
  await screenshot('clothing-visible');
  await check('clothing_toggle_immutability',`(()=>{document.getElementById('wardrobe-visible').click();const s=motionStudio.state,r=s.renderer,b=__toggleBefore,body=r.gpuVertices(0);let error=0;for(let i=0;i<body.length;i++)error=Math.max(error,Math.abs(body[i]-b.body[i]));return {visible:r.wardrobeVisible,body_gpu_maximum_change_m:error,source_geometry_equal:r.model.meshes[0].position.every((v,i)=>v===b.source[i]),source_bytes_equal:new Uint8Array(r.model.buffer).every((v,i)=>v===b.bytes[i]),worlds_equal:JSON.stringify(r.model.worlds.map(x=>Array.from(x)))===JSON.stringify(b.worlds),camera_equal:JSON.stringify({target:r.target,distance:r.distance,azimuth:r.azimuth,elevation:r.elevation})===JSON.stringify({target:b.target,distance:b.distance,azimuth:b.azimuth,elevation:b.elevation}),playback_time_equal:s.time===b.time};})()`,r=>{assert.equal(r.visible,false);assert.equal(r.body_gpu_maximum_change_m,0);for(const k of ['source_geometry_equal','source_bytes_equal','worlds_equal','camera_equal','playback_time_equal'])assert(r[k],k)});
  await screenshot('clothing-hidden');
  await check('unclothed_export_and_stale_downloads',`(()=>{const e=motionStudio.exportActivity(),v=new DataView(e.bytes.buffer),n=v.getUint32(12,true),d=JSON.parse(new TextDecoder().decode(e.bytes.subarray(20,20+n))),linksBefore=document.querySelectorAll('#activity-downloads a').length;document.getElementById('wardrobe-visible').click();return {visible:e.receipt.wardrobe.visible,apparel_primitives:d.meshes.flatMap(m=>m.primitives).filter(p=>p.extras?.schema==='oneirifact.fitted-apparel/v1').length,skins:d.skins.length,animations:d.animations.length,links_before:linksBefore,links_after:document.querySelectorAll('#activity-downloads a').length};})()`,r=>{assert.equal(r.visible,false);assert.equal(r.apparel_primitives,0);assert.equal(r.skins,1);assert(r.animations>=12);assert.equal(r.links_before,2);assert.equal(r.links_after,0)});
  await check('chronological_age_zero_priority',`(()=>{const s=motionStudio.state,old=s.humanDesigns,rows=[];for(const design of [{presentation:'masculine',shape:{common:{age_years:0}}},{presentation:'masculine',life_profile:{chronological_age_years:0},shape:{common:{age_years:30}}}]){s.humanDesigns={0:{design}};const b=motionStudio.applyWardrobe();rows.push({age:b.receipt.actors[0].ageYears,label:b.receipt.actors[0].label});}s.humanDesigns=old;motionStudio.applyWardrobe();return {rows};})()`,r=>{assert.equal(r.rows.length,2);for(const row of r.rows){assert.equal(row.age,0);assert.match(row.label,/Infant romper/)}});

  await check('concurrent_scan_rejected_before_first_await',`(async()=>{const a=motionStudio.scanContacts(),b=motionStudio.scanContacts();setTimeout(()=>document.getElementById('contact-cancel').click(),0);const results=await Promise.allSettled([a,b]);return {results:results.map(r=>({status:r.status,message:r.reason?.message||null})),scan_enabled:!document.getElementById('contact-scan').disabled};})()`,r=>{assert.equal(r.results[0].status,'rejected');assert.match(r.results[0].message,/cancelled/i);assert.equal(r.results[1].status,'rejected');assert.match(r.results[1].message,/already running/i);assert(r.scan_enabled)});
  await check('pose_check_and_scan_share_lock',`(async()=>{const a=motionStudio.checkContacts(),b=motionStudio.scanContacts();const results=await Promise.allSettled([a,b]);return {results:results.map(r=>({status:r.status,message:r.reason?.message||null,returned_report:r.status==='fulfilled'&&!!r.value}))};})()`,r=>{assert.equal(r.results[0].status,'fulfilled');assert(r.results[0].returned_report);assert.equal(r.results[1].status,'rejected');assert.match(r.results[1].message,/already running/i)});

  // Observe real event-loop yields while the bounded inspector samples other
  // times. A clothing event must never upload or frame that temporary pose.
  await check('scan_keeps_live_pose_gpu_and_camera_unchanged',`(async()=>{const s=motionStudio.state,r=s.renderer;s.time=1.1;r.pose(s.clip.animation_name,s.time);r.frame();const before={worlds:r.model.worlds,target:[...r.target],distance:r.distance,azimuth:r.azimuth,elevation:r.elevation,body:r.gpuVertices(0)},observed=[];let changed=false;const timer=setInterval(()=>{const text=document.getElementById('contact-status').textContent;if(!/^Sampling pose [2-9]/.test(text)&&!/^Sampling pose 1[0-3]/.test(text))return;if(changed)return;changed=true;const cpu=r.model.vertices(0),gpu=r.gpuVertices(0);let mismatch=0,bodyChange=0;for(let i=0;i<gpu.length;i++){mismatch=Math.max(mismatch,Math.abs(gpu[i]-cpu[i]));bodyChange=Math.max(bodyChange,Math.abs(gpu[i]-before.body[i]));}document.getElementById('wardrobe-visible').click();observed.push({state_time:s.time,model_time:r.model.time,same_world_array:r.model.worlds===before.worlds,gpu_cpu_difference_m:mismatch,gpu_body_change_m:bodyChange,camera_change_m:Math.hypot(...r.target.map((x,i)=>x-before.target[i])),distance_change_m:r.distance-before.distance,azimuth_change:r.azimuth-before.azimuth,elevation_change:r.elevation-before.elevation});document.getElementById('contact-cancel').click();},0);let reason;try{await motionStudio.scanContacts()}catch(e){reason=e.message}finally{clearInterval(timer)}return {observed,reason,final_model_time:r.model.time,final_state_time:s.time};})()`,r=>{assert.equal(r.observed.length,1);assert.match(r.reason,/cancelled/i);const o=r.observed[0];assert.equal(o.model_time,1.1);assert.equal(o.state_time,1.1);assert(o.same_world_array);assert(o.gpu_cpu_difference_m<1e-5);for(const k of ['gpu_body_change_m','camera_change_m','distance_change_m','azimuth_change','elevation_change'])assert.equal(o[k],0,k);assert.equal(r.final_model_time,r.final_state_time)});

  await check('later_package_selection_cancels_pending_build',`(async()=>{const work=motionStudio.buildActivity('partner-handshake');motionStudio.selectPackage('r245-female185flat');const r=await work;return {expected_package:'r245-female185flat',actual_package:motionStudio.state.selected.id,build_returned_null:r===null,active:motionStudio.state.activeActivity};})()`,r=>{assert.equal(r.actual_package,r.expected_package);assert(r.build_returned_null);assert.equal(r.active,null)});
  await check('later_package_selection_during_fetch_cancels_build',`(async()=>{motionStudio.selectPackage('r245-male185flat');const work=motionStudio.buildActivity('partner-handshake');await new Promise(r=>setTimeout(r,0));const intermediate=motionStudio.state.selected.id;motionStudio.selectPackage('r245-female185flat');const r=await work;return {intermediate,expected_package:'r245-female185flat',actual_package:motionStudio.state.selected.id,build_returned_null:r===null,active:motionStudio.state.activeActivity};})()`,r=>{assert.equal(r.intermediate,'r255-wrestling-partner-takedown-v2');assert.equal(r.actual_package,r.expected_package);assert(r.build_returned_null);assert.equal(r.active,null)});
  await value('motionStudio.load3d()');
  await check('later_clip_selection_cancels_pending_build',`(async()=>{const chosen=motionStudio.state.selected.clips.find(c=>c.id!==motionStudio.state.clip.id);if(!chosen)throw Error('Source needs a second clip for the selection-race regression');const work=motionStudio.buildActivity('pushup-palms');motionStudio.selectClip(chosen.id);const r=await work;return {expected_clip:chosen.id,actual_clip:motionStudio.state.clip.id,build_returned_null:r===null,active:motionStudio.state.activeActivity};})()`,r=>{assert.equal(r.actual_clip,r.expected_clip);assert(r.build_returned_null);assert.equal(r.active,null)});

  await check('source_heel_proxies_hidden_but_mat_retained',`(async()=>{motionStudio.selectPackage('r255-stiletto-heel-break-v2');await motionStudio.load3d();const r=motionStudio.state.renderer,b=r.wardrobe,sourceNames=b.sourceApparelMeshIndices.map(i=>r.model.doc.nodes[r.model.meshes[i].node].name),box=document.getElementById('wardrobe-visible');if(box.checked)box.click();const e=motionStudio.exportActivity(),v=new DataView(e.bytes.buffer),n=v.getUint32(12,true),d=JSON.parse(new TextDecoder().decode(e.bytes.subarray(20,20+n))),exportMeshNodes=d.nodes.filter(x=>x.mesh!==undefined).map(x=>x.name||'');return {classified_source_apparel:sourceNames,hidden_indices:b.sourceApparelMeshIndices,export_mesh_nodes:exportMeshNodes,apparel_primitives:d.meshes.flatMap(m=>m.primitives).filter(p=>p.extras?.schema==='oneirifact.fitted-apparel/v1').length};})()`,r=>{for(const name of ['L heel support proxy','L forefoot support proxy','R heel support proxy','R forefoot support proxy']){assert(r.classified_source_apparel.includes(name),name);assert(!r.export_mesh_nodes.includes(name),name)}assert(!r.classified_source_apparel.includes('Visible support mat'));assert(r.export_mesh_nodes.includes('Visible support mat'));assert.equal(r.apparel_primitives,0)});
  await screenshot('heel-proxy-free-morphology');
  assert.equal(errors.length,0,JSON.stringify(errors));
  report.status='PASS';report.browser=await value('navigator.userAgent');
  report.webgl=await value(`(()=>{const g=motionStudio.state.renderer.gl,e=g.getExtension('WEBGL_debug_renderer_info');return {version:g.getParameter(g.VERSION),renderer:e?g.getParameter(e.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER)}})()`);
  console.log('ACTIVITY_LAB_BROWSER_PASS',report.checks.length);
}catch(e){report.status='FAIL';report.failure=String(e);report.browser_stderr=stderr;process.exitCode=1;console.error(e.stack)}
finally{
  report.errors=errors;report.request_count=requests.length;
  await writeFile(join(out,'activity-lab-browser-regression.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();browser?.kill();server.close();await delay(200);
  await rm(profile,{recursive:true,force:true,maxRetries:3});
}
