// Real process/profile lifecycle checks, independent of browser rendering load.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,mkdir,readFile,rm,writeFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {EventEmitter} from 'node:events';
import {observeBrowserClosure,closeBrowserProfile,cleanupFailure} from './browser_process_cleanup.mjs';

const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms)),checks=[];
async function writer(mode){
  const profile=await mkdtemp(join(tmpdir(),'browser-cleanup-writer-'));
  const code=`const fs=require('fs'),path=require('path'),dir=process.argv[1];fs.mkdirSync(path.join(dir,'Default'));let n=0;const tick=setInterval(()=>fs.writeFileSync(path.join(dir,'Default','active'),String(n++)),5);process.on('SIGTERM',()=>{${mode==='delayed'?'setTimeout(()=>{clearInterval(tick);process.exit(0);},150);':''}});process.stdout.write('ready');`;
  const child=spawn(process.execPath,['-e',code,profile],{stdio:['ignore','pipe','pipe']}),state=observeBrowserClosure(child);
  await new Promise((resolve,reject)=>{child.stdout.once('data',resolve);child.once('error',reject);});
  let profilePresentAtClose=false;child.once('close',()=>{profilePresentAtClose=existsSync(profile);});
  const started=performance.now(),result=await closeBrowserProfile(state,profile,{graceMs:mode==='delayed'?1000:80,killMs:1000});
  assert(profilePresentAtClose,'Profile must remain until actual process close');assert(!existsSync(profile));
  assert.deepEqual(result.signals,mode==='delayed'?['SIGTERM']:['SIGTERM','SIGKILL']);
  if(mode==='delayed')assert(performance.now()-started>=140);else assert.equal(result.close.signal,'SIGKILL');
  checks.push({name:mode==='delayed'?'delayed_writer_closes_before_removal':'stubborn_writer_requires_bounded_sigkill',...result});
}
await writer('delayed');await writer('stubborn');
{
  const profile=await mkdtemp(join(tmpdir(),'browser-cleanup-exited-')),child=spawn(process.execPath,['-e','process.exit(0)'],{stdio:'ignore'}),state=observeBrowserClosure(child);await state.promise;
  const result=await closeBrowserProfile(state,profile);assert.deepEqual(result.signals,[]);assert(!existsSync(profile));checks.push({name:'already_closed_process',...result});
}
{
  const profile=await mkdtemp(join(tmpdir(),'browser-cleanup-negative-')),fake=new EventEmitter();fake.kill=()=>false;const state=observeBrowserClosure(fake);
  const started=performance.now();await assert.rejects(()=>closeBrowserProfile(state,profile,{graceMs:15,killMs:15}),/did not close/);assert(existsSync(profile));assert(performance.now()-started<1000);await rm(profile,{recursive:true});
  const primary=Error('Original assertion failure'),cleanup=Error('Close timeout'),combined=cleanupFailure(primary,[cleanup]);assert.deepEqual(combined.errors,[primary,cleanup]);assert.equal(combined.cause,primary);assert.equal(cleanupFailure(null,[cleanup]),cleanup);
  checks.push({name:'failed_close_preserves_profile_and_original_failure',bounded_rejection:true,original_error_retained:true});
}
const binary=[process.env.MOTION_BROWSER_BINARY,process.env.ONEIRIFACT_CHROMIUM,'/usr/bin/google-chrome','/usr/bin/chromium'].find(path=>path&&existsSync(path));assert(binary,'Real Chromium required');
for(let repeat=0;repeat<3;repeat++){
  const profile=await mkdtemp(join(tmpdir(),'browser-cleanup-chromium-')),child=spawn(binary,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']}),state=observeBrowserClosure(child);let stderr='';child.stderr.on('data',data=>stderr=(stderr+data).slice(-2000));
  let ready=false;for(let attempt=0;attempt<100;attempt++){try{ready=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).length>0;if(ready)break;}catch{}if(state.closed)break;await pause(50);}
  assert(ready,'Chromium profile did not open: '+stderr);let profilePresentAtClose=false;child.once('close',()=>{profilePresentAtClose=existsSync(profile);});
  const result=await closeBrowserProfile(state,profile);assert(profilePresentAtClose);assert(!existsSync(profile));checks.push({name:'actual_chromium_profile_close_'+repeat,...result});
}
const report={schema:'oneirifact.browser-process-cleanup-qualification/v1',status:'PASS_BOUNDED_PROCESS_LIFECYCLE',node_version:process.version,browser_binary:binary,checks};
if(process.argv[2]){const out=resolve(process.argv[2]);await mkdir(out,{recursive:true});await writeFile(join(out,'browser-process-cleanup.json'),JSON.stringify(report,null,2)+'\n');}
console.log(JSON.stringify({status:report.status,checks:checks.length,actual_chromium_runs:3}));
