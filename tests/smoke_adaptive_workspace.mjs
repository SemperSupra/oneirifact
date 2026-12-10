// Actual Chromium/SwiftShader responsive and keyboard smoke; no native device claims.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {readFile,writeFile,mkdir,mkdtemp,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
const root=resolve(process.argv[2]||'site'),out=resolve(process.argv[3]||join(tmpdir(),'r263-ui'));
await mkdir(out,{recursive:true});
const waitMs=ms=>new Promise(r=>setTimeout(r,ms)),errors=[],checks=[];
const report={schema:'oneirifact.r263-adaptive-layout-browser/v1',source_sha:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),status:'RUNNING',checks,limitations:['A SwiftShader browser test is not physical iOS/Android hardware.','No native desktop/CLI/MCP implementation is inferred from layout validation.']};
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.glb':'model/gltf-binary','.svg':'image/svg+xml','.png':'image/png','.mp4':'video/mp4'};
const trackedAssets=new Set(),delivery=[];
const server=createServer(async(req,res)=>{try{
 const pathname=new URL(req.url,'http://127.0.0.1').pathname;if(pathname==='/favicon.ico'){res.writeHead(204);res.end();return;}
 assert(pathname.startsWith('/oneirifact/'));
 let rel=pathname.slice('/oneirifact/'.length);if(!rel||rel.endsWith('/'))rel+='index.html';
 const target=resolve(root,rel);assert(target.startsWith(root+'/'));
 const bytes=await readFile(target);if(trackedAssets.has(pathname))delivery.push({path:pathname,bytes:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')});res.writeHead(200,{'Content-Type':mime[extname(target)]||'application/octet-stream','Cache-Control':'no-store'});res.end(bytes);
}catch(error){errors.push({url:req.url,error:error.message});res.writeHead(404);res.end();}});
let browser,ws,profile,stderr='';
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const bin=[process.env.MOTION_BROWSER_BINARY,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);assert(bin,'Chromium required');
 profile=await mkdtemp(join(tmpdir(),'r263-chromium-'));
 browser=spawn(bin,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
 browser.stderr.on('data',d=>stderr=(stderr+d).slice(-12000));
 let port;for(let i=0;i<220;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break;}catch{}if(browser.exitCode!==null)break;await waitMs(100);}
 assert(port,'Chromium startup: '+stderr);
 const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true})});
 const pending=new Map(),runtime=[];let seq=0;
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [yes,no]=pending.get(m.id);pending.delete(m.id);m.error?no(Error(m.error.message)):yes(m.result);}if(m.method==='Runtime.exceptionThrown')runtime.push(m.params.exceptionDetails);});
 const call=(method,params={})=>new Promise((yes,no)=>{const id=++seq;pending.set(id,[yes,no]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))no(Error('CDP timeout '+method));},90000).unref();});
 const value=async code=>{const r=await call('Runtime.evaluate',{expression:code,awaitPromise:true,returnByValue:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const until=async code=>{for(let i=0;i<250;i++){try{if(await value(code))return;}catch{}await waitMs(100);}throw Error('Browser state timeout '+code+'; context='+JSON.stringify(await value("({workspace:!!window.oneirifactWorkspace,motion:!!window.motionStudio,catalog:window.motionStudio?.state?.packages?.length,status:document.getElementById('status')?.textContent,ready:document.readyState,panes:document.getElementById('workspace-tabs')?.children?.length})"))+'; runtime='+JSON.stringify(runtime.slice(-4))+'; requests='+JSON.stringify(errors.slice(-8)))};
 const shot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(out,name+'.png'),Buffer.from(r.data,'base64'));};
 await call('Page.enable');await call('Runtime.enable');
 const sizes=[['zoom-320',320,720,4,'compact'],['phone-390',390,844,3,'compact'],['tablet-820',820,1180,2,'compact'],['laptop-1366',1366,768,1,'medium'],['desktop-2560',2560,1440,2,'expanded']];
 for(const [name,width,height,dpr,mode] of sizes){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:false});
  await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/oneirifact/motion/?package=r245-male185flat&clip=walking'});
  await until("Boolean(window.oneirifactWorkspace)&&Boolean(window.motionStudio?.state?.packages?.length)");
  const result=await value("(()=>{const r=e=>{const b=e.getBoundingClientRect();return {x:b.x,y:b.y,width:b.width,height:b.height}};const u=window.oneirifactWorkspace;return {mode:u.getState().viewportClass,scrollWidth:document.documentElement.scrollWidth,clientWidth:document.documentElement.clientWidth,viewer:r(document.getElementById('viewer-column')),clips:r(document.querySelector('.clip-panel')),tools:r(document.getElementById('tool-column')),stage:r(document.getElementById('stage')),tabs:document.querySelectorAll('#workspace-tabs [role=tab]').length,visible:document.querySelectorAll('#tool-column [role=tabpanel]:not([hidden])').length};})()");
  checks.push({name,width,height,dpr,...result});
  assert.equal(result.mode,mode,name+' layout class');
  assert.equal(result.tabs,5,name+' inspector tab count');assert.equal(result.visible,1,name+' active inspector count');
  assert(result.scrollWidth<=result.clientWidth+2,name+' body overflow '+JSON.stringify(result));
  assert(result.stage.width>0&&result.stage.height>0);
  if(mode==='expanded'){
   assert(result.clips.x<result.viewer.x&&result.viewer.x<result.tools.x,'Desktop should have lateral zones');
   assert(result.viewer.width>result.clientWidth*.44,'Widescreen source viewport is still narrowed by shared styles: '+JSON.stringify(result));
  }
  if(mode==='medium')assert(result.viewer.x<result.tools.x&&result.clips.y>=result.viewer.y,'Laptop should have 2 panes and a clip row');
  if(mode==='compact')assert(result.viewer.y<result.clips.y&&result.clips.y<result.tools.y,'Compact should stack relevant panes');
  const tabs=await value("(()=>{const u=oneirifactWorkspace,s=motionStudio.state,source=s.selected.id,t=s.time;u.activatePane('body');const open=document.getElementById('human-morphology-editor').open;u.activatePane('score');const score=!document.getElementById('motion-language').hidden,b=document.getElementById('workspace-tab-score');b.focus();b.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));const arrow=document.activeElement.id;document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));const keyboard=u.getState().activePane;u.activatePane('activity');return {open,score,arrow,keyboard,unchanged:s.selected.id===source&&s.time===t};})()");
  assert(tabs.open&&tabs.score&&tabs.unchanged,name+' no state mutation via tabs');
  assert.equal(tabs.arrow,'workspace-tab-body');assert.equal(tabs.keyboard,'body');
  const collapsed=await value("(async()=>{const u=oneirifactWorkspace,s=motionStudio.state,source=s.selected.id,clock=s.time,viewer=document.getElementById('viewer-column'),tools=document.getElementById('tool-column'),library=document.getElementById('clip-panel');const initial=viewer.getBoundingClientRect().width;u.setPanelVisible('library',false);const leftHidden=getComputedStyle(library).display==='none'&&document.getElementById('workspace-toggle-library').getAttribute('aria-expanded')==='false',afterLeft=viewer.getBoundingClientRect().width;u.setPanelVisible('inspector',false);const bothHidden=getComputedStyle(tools).display==='none'&&getComputedStyle(library).display==='none',afterBoth=viewer.getBoundingClientRect().width;const handles=[...document.querySelectorAll('#workspace-toggle-library,#workspace-toggle-inspector')].map(x=>({visible:getComputedStyle(x).display!=='none',height:x.getBoundingClientRect().height}));u.setPanels('all');const restored=u.getState().panels.library&&u.getState().panels.inspector;u.setExplanations('all');const all=u.getState().explanations;u.setExplanations('none');const none=u.getState().explanations;u.setExplanations('suggested');const suggested=u.getState().explanations;u.setExplanations('none');const e=document.querySelector('details[data-help-key=current-models]');e.open=true;await new Promise(r=>setTimeout(r,0));const custom=u.getState().explanations;u.setExplanations('none');const help=await fetch('./help.html').then(async r=>({status:r.status,document:(await r.text()).includes('Motion Studio user guide')}));return {initial,afterLeft,afterBoth,leftHidden,bothHidden,handles,restored,all,none,suggested,custom,help,sourceUnchanged:s.selected.id===source,clockUnchanged:s.time===clock,explanationsVisible:document.querySelector('#current-review .quiet.small')?.getBoundingClientRect().height>0};})()");
  assert(collapsed.leftHidden&&collapsed.bothHidden&&collapsed.restored,name+' side-panel independent visibility');
  assert(collapsed.handles.every(h=>h.visible&&h.height>=38),name+' always-reachable panel handles');
  assert(collapsed.sourceUnchanged&&collapsed.clockUnchanged,name+' collapsing panels must preserve source and time');
  assert(collapsed.explanationsVisible,name+' critical research limitation must remain visible');
  assert(collapsed.all.openKeys.length===collapsed.all.total&&collapsed.all.total>=8,name+' help all');
  assert(collapsed.none.openKeys.length===0&&collapsed.none.mode==='none',name+' help none');
  assert(collapsed.suggested.openKeys.length>=1&&collapsed.suggested.openKeys.length<collapsed.all.total,name+' suggested help subset');
  assert(collapsed.custom.mode==='custom'&&collapsed.custom.openKeys.includes('current-models'),name+' individual disclosure');
  assert(collapsed.help.status===200&&collapsed.help.document,'Current guide should be accessible as first-party help');
  if(mode==='expanded')assert(collapsed.afterBoth>collapsed.initial+300&&collapsed.afterLeft>collapsed.initial,'Collapsing panels must visibly enlarge 3D viewer');
  checks.at(-1).collapsible=collapsed;
  const journeys=await value("(()=>{const u=oneirifactWorkspace,s=motionStudio.state,id=s.selected.id,t=s.time;u.activateJourney('watch');const watch=u.getState();u.activateJourney('shape');const shape=u.getState();u.activateJourney('inspect');const inspect=u.getState();u.activateJourney('export');const exportState={state:u.getState(),open:document.getElementById('evidence-files').open};u.activateJourney('create');const create=u.getState();u.setPanels('all');return {watch,shape,inspect,exportState,create,sourceUnchanged:s.selected.id===id,clockUnchanged:s.time===t};})()");
  assert(journeys.watch.panels.library&&!journeys.watch.panels.inspector,'Watch journey prioritizes source browser');
  assert(journeys.shape.activePane==='body'&&journeys.shape.panels.inspector,'Shape journey selects current body');
  assert(journeys.inspect.activePane==='anatomy'&&journeys.inspect.panels.inspector,'Inspect journey selects anatomy');
  assert(journeys.exportState.open,'Export journey reveals evidence and original files');
  assert(journeys.create.activePane==='activity'&&journeys.create.panels.inspector,'Create journey selects activity tools');
  assert(journeys.sourceUnchanged&&journeys.clockUnchanged,'Guided task selection is presentation-only');
  checks.at(-1).journeys={watch:'library',shape:'body',inspect:'anatomy',export:'evidence',create:'activity',sourceUnchanged:journeys.sourceUnchanged};
  await value("document.getElementById('studio').scrollIntoView({behavior:'instant',block:'start'})");
  await shot(name+'-motion');
  if(mode==='expanded'){
   const contrast=await value("(()=>{const node=document.getElementById('tool-column'),style=getComputedStyle(node),parse=c=>[...c.matchAll(/[0-9]+(?:\\.[0-9]+)?/g)].slice(0,3).map(x=>Number(x[0])/255),lum=c=>{const p=parse(c).map(x=>x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));return .2126*p[0]+.7152*p[1]+.0722*p[2]},a=lum(style.color),b=lum(style.backgroundColor);return {foreground:style.color,background:style.backgroundColor,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};})()");
   assert(contrast.ratio>=4.5,'Inspector color contrast must be readable: '+JSON.stringify(contrast));
   checks.at(-1).contrast=contrast;
   const darkContrast=await value("(()=>{const theme=document.querySelector('.human-theme select');if(!theme)throw Error('Shared theme selector missing');const prior=theme.value;theme.value='dark';theme.dispatchEvent(new Event('change',{bubbles:true}));const element=document.getElementById('tool-column'),style=getComputedStyle(element),parse=c=>[...c.matchAll(/[0-9]+(?:\\.[0-9]+)?/g)].slice(0,3).map(x=>Number(x[0])/255),lum=c=>{const p=parse(c).map(x=>x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));return .2126*p[0]+.7152*p[1]+.0722*p[2]},a=lum(style.color),b=lum(style.backgroundColor);const result={foreground:style.color,background:style.backgroundColor,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};theme.value=prior;theme.dispatchEvent(new Event('change',{bubbles:true}));return result;})()");
   assert(darkContrast.ratio>=4.5,'Dark inspector color contrast must be readable: '+JSON.stringify(darkContrast));
   checks.at(-1).darkContrast=darkContrast;
   const focused=await value("(()=>{const ui=oneirifactWorkspace,before=document.getElementById('viewer-column').getBoundingClientRect().width;ui.setFocus(true);const after=document.getElementById('viewer-column').getBoundingClientRect().width,hidden=getComputedStyle(document.getElementById('tool-column')).display==='none';ui.setFocus(false);return {before,after,hidden,restored:!ui.getState().focusViewer};})()");
   assert(focused.after>focused.before&&focused.hidden&&focused.restored,'Focus mode must enlarge stage and restore tools');
   checks.at(-1).focus=focused;
   await value("oneirifactWorkspace.activatePane('anatomy')");
   await shot(name+'-anatomy');
   await value("oneirifactWorkspace.activatePane('activity')");
   const gpu=await value("(async()=>{await motionStudio.load3d();const r=motionStudio.state.renderer,c=r.canvas;return {maxInfluences:r.model.maximumInfluences,width:c.width,height:c.height,cssWidth:c.clientWidth,cssHeight:c.clientHeight,webglError:r.gl.getError()};})()");
   assert.equal(gpu.maxInfluences,9);assert.equal(gpu.webglError,0);
   assert(gpu.width>gpu.cssWidth&&gpu.height>gpu.cssHeight);
   assert(gpu.width*gpu.height<=8000000+6000);
   checks.at(-1).gpu=gpu;await shot(name+'-fullweight');
  }
 }

 // R12: actual pointer input, not HTMLElement.click() or a direct runtime setter.
 // Trace the ordinary action across hit testing, trusted event, runtime, DOM,
 // URL, server-observed bytes and captured pixels. This is browser-local,
 // not evidence of shared canonical edit/CAS or native app parity.
 report.pointer_causal=[];
 for(const [width,height] of [[390,844],[1050,900],[1366,768],[1440,900],[1499,900],[1500,900]]){
  for(const packageId of ['r245-female185flat','r245-female155flat']){
   const name='r12-'+width+'x'+height+'-'+packageId;
   await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
   await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/oneirifact/motion/?package='+packageId+'&clip=walking'});
   await until("window.motionStudio?.state?.clip?.id==='walking' && document.getElementById('poster').naturalWidth>0");
   const before=await value("(()=>{const s=motionStudio.state,p=s.selected,c=p.clips.find(x=>x.id==='walking_brush'),a=c?.poster||p.assets.poster;return {package:p.id,model:p.assets.model.sha256,clip:s.clip.id,initialPoster:document.getElementById('poster').currentSrc,expectedPoster:c?new URL(a.path,p.baseURL).href:null,expectedSha:a?.sha256||null}})()");
   assert.equal(before.package,packageId);assert(before.expectedPoster,'fixture clip absent');
   const path=new URL(before.expectedPoster).pathname;
   trackedAssets.clear();trackedAssets.add(path);delivery.length=0;
   await value("(()=>{oneirifactWorkspace.setPanels('all');oneirifactWorkspace.activatePane('anatomy');const b=document.querySelector('[data-clip=\"walking_brush\"]');b.scrollIntoView({block:'center',inline:'center',behavior:'instant'});window.r12Pointer=null;document.addEventListener('pointerdown',e=>{window.r12Pointer={trusted:e.isTrusted,clip:e.target.closest('button[data-clip]')?.dataset.clip||null}}, {once:true,capture:true});return true})()");
   await waitMs(150);
   const target=await value("(()=>{const b=document.querySelector('[data-clip=\"walking_brush\"]'),r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,h=document.elementFromPoint(x,y),t=document.getElementById('tool-column').getBoundingClientRect(),c=document.getElementById('clip-panel').getBoundingClientRect();return {x,y,hit:h?.closest('button[data-clip]')?.dataset.clip||null,hitClass:h?.className?.toString()||null,inspectorBottom:t.bottom,pickerTop:c.top,scrollWidth:document.documentElement.scrollWidth}})()");
   const row={name,width,height,before,target,status:'RUNNING'};report.pointer_causal.push(row);
   await shot(name+'-before');
   await call('Input.dispatchMouseEvent',{type:'mouseMoved',x:target.x,y:target.y});
   await call('Input.dispatchMouseEvent',{type:'mousePressed',x:target.x,y:target.y,button:'left',buttons:1,clickCount:1});
   await call('Input.dispatchMouseEvent',{type:'mouseReleased',x:target.x,y:target.y,button:'left',buttons:0,clickCount:1});
   await waitMs(150);
   try{await until("motionStudio.state.clip.id==='walking_brush' && document.getElementById('poster').complete && document.getElementById('poster').naturalWidth>0")}catch(error){row.waitError=String(error)}
   row.after=await value("(()=>{const s=motionStudio.state,u=new URLSearchParams(location.search),img=document.getElementById('poster'),b=document.querySelector('#clip-list button[aria-pressed=true]');return {package:s.selected.id,model:s.selected.assets.model.sha256,clip:s.clip.id,urlPackage:u.get('package'),urlClip:u.get('clip'),pressed:b?.dataset.clip||null,event:window.r12Pointer,poster:img.currentSrc,loaded:img.complete&&img.naturalWidth>0,title:document.getElementById('clip-title').textContent,expectedTitle:s.clip.title}})()");
   row.delivery=[...delivery];trackedAssets.clear();
   await shot(name+'-after');
   row.status='OBSERVED';
   assert.equal(target.hit,'walking_brush',name+' pointer intercepted');
   assert.equal(row.after.event?.trusted,true,name+' requires trusted pointer');
   assert.equal(row.after.event?.clip,'walking_brush',name+' actual event target');
   assert.equal(row.after.clip,'walking_brush');assert.equal(row.after.urlClip,'walking_brush');assert.equal(row.after.pressed,'walking_brush');
   assert.equal(row.after.package,before.package);assert.equal(row.after.urlPackage,before.package);assert.equal(row.after.model,before.model);
   assert.equal(row.after.title,row.after.expectedTitle);
   assert.equal(row.after.poster,before.expectedPoster);assert(row.after.loaded);
   if(before.initialPoster!==before.expectedPoster){assert(row.delivery.length>0,name+' expected image response not observed');if(before.expectedSha)assert(row.delivery.some(d=>d.sha256===before.expectedSha),name+' image bytes mismatch');}
   row.status='PASS_SCOPED_BROWSER_ACTION_CHAIN';
  }
 }

 assert.deepEqual(runtime,[]);assert.deepEqual(errors,[]);
 report.status='PASS_ACTUAL_ADAPTIVE_LAYOUT';console.log('R263_ADAPTIVE_BROWSER_PASS',checks.map(c=>c.name+':'+c.mode).join(','));
}catch(error){report.status='FAIL';report.error=error.stack||String(error);report.stderr=stderr;throw error;
}finally{
 await writeFile(join(out,'r263-layout-receipt.json'),JSON.stringify(report,null,2)+'\n');
 ws?.close();
 if(browser){const ended=new Promise(r=>{if(browser.exitCode!==null||browser.signalCode!==null)return r();browser.once('close',r);});browser.kill();await Promise.race([ended,waitMs(2000)]);if(browser.exitCode===null&&browser.signalCode===null)browser.kill('SIGKILL');}
 await new Promise(r=>server.close(r));
 if(profile)await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
