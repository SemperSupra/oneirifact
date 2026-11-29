// Cross-surface actual browser DOM geometry and screenshot review.
// No model/scene files are altered, and these are CPU-hosted Chromium results.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile,writeFile,mkdir,mkdtemp,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
const root=resolve(process.argv[2]||'site'),out=resolve(process.argv[3]||join(tmpdir(),'r263-cross-ui'));
await mkdir(out,{recursive:true});
const delay=ms=>new Promise(r=>setTimeout(r,ms)),missing=[],checks=[];
const report={schema:'oneirifact.r263-cross-surface-browser/v1',sha:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),status:'RUNNING',checks,limitations:['Chrome CPU/SwiftShader is not native iOS or Android hardware.','The pinned Body Shape Studio is preserved; responsive overrides are additive.','Unavailable standalone gallery preview images are not part of this source-only layout test.']};
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.glb':'model/gltf-binary','.png':'image/png','.svg':'image/svg+xml','.bin':'application/octet-stream','.jpg':'image/jpeg'};
const server=createServer(async(req,res)=>{try{
 const p=new URL(req.url,'http://127.0.0.1').pathname;if(p==='/favicon.ico'){res.writeHead(204);res.end();return;}
 assert(p.startsWith('/oneirifact/'));let rel=p.slice('/oneirifact/'.length);if(!rel||rel.endsWith('/'))rel+='index.html';
 const target=resolve(root,rel);assert(target.startsWith(root+'/'));
 const bytes=await readFile(target);res.writeHead(200,{'Content-Type':mime[extname(target)]||'application/octet-stream','Cache-Control':'no-store'});res.end(bytes);
}catch(e){missing.push({url:req.url,message:e.message});res.writeHead(404);res.end();}});
let browser,ws,profile,stderr='';
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const binary=[process.env.MOTION_BROWSER_BINARY,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);assert(binary,'Chromium unavailable');
 profile=await mkdtemp(join(tmpdir(),'r263-cross-chrome-'));
 browser=spawn(binary,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
 browser.stderr.on('data',d=>stderr=(stderr+d).slice(-9000));
 let port;for(let i=0;i<220;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break}catch{}if(browser.exitCode!==null)break;await delay(100)}
 assert(port,'Browser startup '+stderr);
 const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true})});
 const pending=new Map(),runtime=[];let serial=0;
 ws.addEventListener('message',event=>{const m=JSON.parse(event.data);if(pending.has(m.id)){const [yes,no]=pending.get(m.id);pending.delete(m.id);m.error?no(Error(m.error.message)):yes(m.result)}if(m.method==='Runtime.exceptionThrown')runtime.push(m.params.exceptionDetails)});
 const call=(method,params={})=>new Promise((yes,no)=>{const id=++serial;pending.set(id,[yes,no]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))no(Error('CDP timeout '+method));},90000).unref()});
 const value=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
 const until=async expression=>{for(let i=0;i<200;i++){try{if(await value(expression))return}catch{}await delay(100)}throw Error('DOM readiness timeout '+expression+'; '+JSON.stringify(runtime.slice(-3))+'; '+JSON.stringify(missing.slice(-4)))};
 const image=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(out,name+'.png'),Buffer.from(r.data,'base64'))};
 await call('Page.enable');await call('Runtime.enable');
 const routes=[['home',''],['anatomy','anatomy/'],['construction','construction/'],['morph','morph/']];
 const sizes=[['phone-320',320,720,4],['phone-390',390,844,3],['laptop-1366',1366,768,1],['ultrawide-2560',2560,1440,2]];
 for(const [label,width,height,dpr] of sizes){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:false});
  for(const [page,path]of routes){
   await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/oneirifact/'+path});
   await until("document.readyState==='complete'&&Boolean(document.querySelector('main'))");
   await delay(350);
   const metrics=await value("(()=>{const rect=x=>{if(!x)return null;const r=x.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,b:r.bottom}};const $=s=>document.querySelector(s),page=location.pathname.split('/').filter(Boolean).pop(),m=$('main');return {route:document.documentElement.dataset.humanRoute||'unknown',viewport:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,main:rect(m),header:rect($('header')),studioView:rect($('#view')),studioControls:rect($('#controls')),studioFields:rect($('#fields')),anatomyViewer:rect($('#display')),anatomyControls:rect($('.layout .controls')),constructionView:rect($('.workbench .stage')),constructionBuild:rect($('.workbench .configuration')),constructionTree:rect($('.workbench .hierarchy')),productHub:rect($('.product-hub')),productCards:document.querySelectorAll('.product-hub>.status').length,cssComputedColumns:$('.workbench')?getComputedStyle($('.workbench')).gridTemplateColumns:null};})()");
   const row={label,page,width,height,dpr,...metrics};checks.push(row);
   assert(row.main&&row.main.w>0,page+' main exists');
   assert(row.scroll<=row.viewport+2,page+' horizontal body overflow at '+width+': '+JSON.stringify(row));
   if(width>=1500)assert(row.main.w>1500,page+' must use expanded CSS viewport width');
   if(page==='home')assert.equal(row.productCards,4);
   if(page==='anatomy')assert(row.anatomyViewer&&row.anatomyControls);
   if(page==='construction')assert(row.constructionView&&row.constructionBuild&&row.constructionTree);
   if(page==='construction'&&width<=390){
    const links=await value("(()=>[...document.querySelectorAll('.topbar nav>a')].map(e=>({href:e.getAttribute('href'),visible:getComputedStyle(e).display!=='none',height:e.getBoundingClientRect().height})))()");
    assert(links.length>=2&&links.every(x=>x.visible&&x.height>=40),'Mobile construction must not hide cross-workspace links: '+JSON.stringify(links));
    row.navigation=links;
   }
   if(page==='anatomy'||page==='construction'){
    await until("Boolean(window.oneirifactPanelLayout)");
    const panels=await value("(async()=>{const ui=oneirifactPanelLayout,before=ui.getState(),root=before.surface==='anatomy'?document.getElementById('anatomy-layout'):document.getElementById('workbench'),keys=Object.keys(before.panels),stage=root.querySelector('.stage'),initial=stage.getBoundingClientRect().width,buttons=[...document.querySelectorAll('[data-viewer-panels] button[data-panel]')];let firstHidden=false;ui.setPanelVisible(keys[0],false);firstHidden=getComputedStyle(root.querySelector('#'+buttons[0].getAttribute('aria-controls'))).display==='none';ui.setPanels('none');const hidden=keys.every(k=>{const b=buttons.find(x=>x.dataset.panel===k);return getComputedStyle(document.getElementById(b.getAttribute('aria-controls'))).display==='none'&&b.getAttribute('aria-expanded')==='false';});const expanded=stage.getBoundingClientRect().width,handles=buttons.every(b=>b.getBoundingClientRect().height>=40&&getComputedStyle(b).display!=='none');ui.setPanels('all');const restored=keys.every(k=>ui.getState().panels[k]);ui.setFocus(true);const focusHidden=keys.every(k=>{const b=buttons.find(x=>x.dataset.panel===k);return getComputedStyle(document.getElementById(b.getAttribute('aria-controls'))).display==='none';});ui.setFocus(false);const focusRestored=keys.every(k=>ui.getState().panels[k]);ui.setExplanations('all');const all=ui.getState().openExplanations.length;ui.setExplanations('suggested');const suggested=ui.getState().openExplanations.length;ui.setExplanations('none');const none=ui.getState().openExplanations.length;const help=await fetch('../guide.html').then(async r=>({status:r.status,ok:(await r.text()).includes('Oneirifact viewer guide')}));return {initial,expanded,firstHidden,hidden,handles,restored,focusHidden,focusRestored,all,suggested,none,help,bodyWidth:document.documentElement.scrollWidth,viewportWidth:document.documentElement.clientWidth};})()");
    assert(panels.firstHidden&&panels.hidden&&panels.handles&&panels.restored&&panels.focusHidden&&panels.focusRestored,page+' independent controls');
    assert(panels.all>=2&&panels.none===0&&panels.suggested>=1&&panels.suggested<panels.all,page+' progressive help');
    assert(panels.help.status===200&&panels.help.ok,page+' linked guide');
    assert(panels.bodyWidth<=panels.viewportWidth+2,page+' post-collapse horizontal overflow');
    if(width>=1500)assert(panels.expanded>panels.initial+90,page+' side panel must release real viewer width');
    row.panelReview=panels;
   }
   if(page==='morph')assert(row.studioView&&row.studioControls&&row.studioFields);
   await image(label+'-'+page);
   console.log('R263_CROSS_VIEW',label,page,'main',Math.round(row.main.w),'scroll',row.scroll);
  }
 }
 report.status='PASS_CROSS_SURFACE_RESPONSIVE';
 report.missing_assets=missing.filter(x=>!x.url.startsWith('/oneirifact/gallery/')).slice(0,10);
 console.log('R263_CROSS_UI_PASS',checks.length);
}catch(error){report.status='FAIL';report.error=error.stack||String(error);report.missing_assets=missing;report.stderr=stderr;throw error;
}finally{
 await writeFile(join(out,'r263-cross-surface-receipt.json'),JSON.stringify(report,null,2)+'\n');
 ws?.close();if(browser){const ended=new Promise(r=>{if(browser.exitCode!==null||browser.signalCode!==null)return r();browser.once('close',r)});browser.kill();await Promise.race([ended,delay(2000)]);if(browser.exitCode===null&&browser.signalCode===null)browser.kill('SIGKILL')}
 await new Promise(r=>server.close(r));
 if(profile)await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
