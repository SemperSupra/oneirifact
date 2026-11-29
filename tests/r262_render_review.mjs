// R262 real full-weight GLB and WebGL2 screenshot qualification.
// Uses standard public CPU-hosted Chromium; no wardrobe/organ physics claim.
import {createServer} from 'node:http';
import {spawn,execFileSync} from 'node:child_process';
import {readFile,writeFile,mkdir,mkdtemp,rm} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {appendActivityClip} from '../site/human/activity-motion.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {readMotionFixture} from './motion_fixture.mjs';

const site=resolve(process.argv[2]||'site'),out=resolve(process.argv[3]||join(tmpdir(),'r262-view'));
await mkdir(out,{recursive:true});
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const catalog=[
 ['gait-walk',.27,'front'],['gait-jog',.32,'front'],['gait-run',.37,'side'],
 ['shower-face',.5,'front'],['shower-scalp',.5,'front'],
 ['shower-upper',.5,'front'],['shower-lower',.5,'side'],
 ['shower-sequence',.375,'front'],
 ['pushup-palms',.5,'side'],['pushup-fists',.5,'side'],
 ['pushup-fingertips',.5,'side']
];
const models=[];
for(const [name,fixture] of [['male','r245-male185flat'],['female','r245-female155flat']]){
 const original=await readMotionFixture(join(site,'motion/data'),fixture),model=new MotionModel(original);
 const old=sha(Buffer.from(original)),oldNames=model.animations.map(a=>a.name);
 for(const [id] of catalog)appendActivityClip(model,id,{fps:12});
 assert(model.animations.slice(0,oldNames.length).every((a,i)=>a.name===oldNames[i]));
 assert.equal(sha(Buffer.from(model.buffer)),old);
 const data=serializeMotionGLB(model),file=name+'-r262-fullweight.glb';
 await writeFile(join(out,file),data);
 const copy=new MotionModel(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength));
 assert.equal(copy.maximumInfluences,9);assert(copy.animations.some(a=>a.name==='r260:shower-sequence'));
 models.push({name,fixture,source_sha256:old,filename:file,bytes:data.byteLength,sha256:sha(data),original_clips:oldNames.length,generated_clips:catalog.length});
}
await writeFile(join(out,'render.html'),await readFile(resolve('tests/fixtures/r262-render.html')));
const mime={'.html':'text/html','.js':'text/javascript','.json':'application/json','.glb':'model/gltf-binary','.png':'image/png','.css':'text/css'};
const errors=[];
const server=createServer(async(req,res)=>{try{
 const path=new URL(req.url,'http://127.0.0.1').pathname;if(path==='/favicon.ico'){res.writeHead(204);res.end();return;}const source=path.startsWith('/oneirifact/')?site:path.startsWith('/__r262__/')?out:null;
 if(!source)throw Error('Invalid path prefix');
 const prefix=source===site?'/oneirifact/':'/__r262__/',file=resolve(source,path.slice(prefix.length));assert(file.startsWith(source+'/'));
 const bytes=await readFile(file);
 res.writeHead(200,{'Content-Type':mime[extname(file)]||'application/octet-stream','Cache-Control':'no-store'});res.end(bytes);
 }catch(e){res.writeHead(404);res.end();errors.push({request:req.url,error:e.message});}});
const report={schema:'oneirifact.r262-fullweight-render/v1',source_head:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),models,frames:[],status:'RUNNING',limitations:['Actual 9-influence source skin; no body, garment or organ continuous-time contact/forces.','Sampled screenshots do not prove biomechanics or physical breathing.']};
let browser,ws,profile=null,stderr='';
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const binary=[process.env.MOTION_BROWSER_BINARY,'/usr/bin/google-chrome','/usr/bin/chromium'].filter(Boolean).find(existsSync);
 assert(binary,'Public runner Chromium unavailable');
 profile=await mkdtemp(join(tmpdir(),'r262-render-'));
 browser=spawn(binary,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
 browser.stderr.on('data',buf=>stderr=(stderr+buf).slice(-10000));
 let port;
 for(let i=0;i<200;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break;}catch{}if(browser.exitCode!==null)break;await delay(100);}
 assert(port,'Browser startup: '+stderr);
 const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true});});
 const pending=new Map(),runtime=[];let serial=0;
 ws.addEventListener('message',event=>{const msg=JSON.parse(event.data);if(pending.has(msg.id)){const [yes,no]=pending.get(msg.id);pending.delete(msg.id);msg.error?no(Error(msg.error.message)):yes(msg.result);}if(msg.method==='Runtime.exceptionThrown')runtime.push(msg.params.exceptionDetails);});
 const call=(method,params={})=>new Promise((yes,no)=>{const id=++serial;pending.set(id,[yes,no]);ws.send(JSON.stringify({id,method,params}));setTimeout(()=>{if(pending.delete(id))no(Error('CDP timeout '+method));},90000).unref();});
 const evalJS=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const until=async expression=>{for(let i=0;i<240;i++){try{if(await evalJS(expression))return;}catch{}await delay(100);}throw Error('Browser timeout '+expression)};
 await call('Page.enable');await call('Runtime.enable');
 await call('Emulation.setDeviceMetricsOverride',{width:1440,height:960,deviceScaleFactor:1,mobile:false});
 await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/__r262__/render.html'});
 await until('window.r262Ready===true');
 for(const item of models){
  const loaded=await evalJS('r262.load('+JSON.stringify(item.name)+')');
  assert.equal(loaded.max_influences,9);
  for(const [id,phase,view]of catalog){
   const metrics=await evalJS('r262.pose('+JSON.stringify(id)+','+phase+','+JSON.stringify(view)+')');
   assert.equal(metrics.vertices,13380);assert.equal(metrics.gpu_vertices,13380);assert.equal(metrics.webgl_error,0);
   const shot=await call('Page.captureScreenshot',{format:'png'});
   const raw=Buffer.from(shot.data,'base64'),file=item.name+'-'+id+'-'+view+'.png';
   await writeFile(join(out,file),raw);
   report.frames.push({...metrics,filename:file,bytes:raw.length,sha256:sha(raw)});
   console.log('R262_RENDERED',item.name,id,'vertices',metrics.vertices,'png_bytes',raw.length);
  }
 }
 assert.deepEqual(errors,[]);assert.deepEqual(runtime,[]);
 report.status='PASS_SAMPLED_SOURCE_SKIN_RENDER';
 console.log('R262_WEBGL_SOURCE_REVIEW_PASS',report.frames.length);
}catch(error){report.status='FAIL';report.error=error.stack;report.stderr=stderr;report.errors=errors;throw error;
}finally{
 await writeFile(join(out,'r262-review-receipt.json'),JSON.stringify(report,null,2)+'\n');
 ws?.close();
 if(browser){
  const done=new Promise(resolve=>{if(browser.exitCode!==null||browser.signalCode!==null)resolve();else browser.once('close',resolve);});
  browser.kill();await Promise.race([done,new Promise(resolve=>setTimeout(resolve,2000))]);
  if(browser.exitCode===null&&browser.signalCode===null)browser.kill('SIGKILL');
 }
 await new Promise(resolve=>server.close(resolve));
 if(profile)await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:250});
}
