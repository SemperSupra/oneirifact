import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {ACTIVITY_CATALOG,compileActivityClip,appendActivityClip,sampleActivityIntent,activityHandFrames} from '../site/human/activity-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';
const directory=process.argv[2]||'site/motion/data',output=process.argv[3],hash=x=>createHash('sha256').update(x).digest('hex'),dot=(a,b)=>a.reduce((n,x,i)=>n+x*b[i],0),rows=[];
const sourceTracks=m=>m.animations.map(a=>({name:a.name,duration:a.duration,tracks:a.tracks.map(t=>({node:t.node,path:t.path,times:hash(t.times),values:hash(t.values)}))}));
assert.equal(new Set(ACTIVITY_CATALOG.map(a=>a.id)).size,13);
const failedRaw=await readMotionFixture(directory,'r255-push-up-v2'),failed=new MotionModel(failedRaw),baseline=[];for(const time of [0,1,2,3,4]){failed.pose('push_up',time);const frames=activityHandFrames(failed);assert(frames.L.palmNormal[1]>.99&&frames.R.palmNormal[1]>.99,'The immutable original demonstrates the palm-up failure');baseline.push({time_s:time,left_normal:frames.L.palmNormal,right_normal:frames.R.palmNormal})}rows.push({fixture:'r255-push-up-v2',sha256:hash(new Uint8Array(failedRaw)),status:'EXPECTED_FAIL_PALM_ORIENTATION',samples:baseline});
for(const fixture of ['r245-male185flat','r245-female155flat']){
 const raw=await readMotionFixture(directory,fixture),m=new MotionModel(raw),bufferHash=hash(new Uint8Array(raw)),source=sourceTracks(m),original=m.animations.length;
 assert.throws(()=>compileActivityClip(m,'unknown'),/Unknown activity/);
 assert.throws(()=>compileActivityClip(m,'partner-high-five'),/participant/);
 assert.throws(()=>compileActivityClip(m,'pushup-palms',{fps:120}),/budget/);
 assert.throws(()=>compileActivityClip(m,'pushup-palms',{duration:NaN}),/budget/);
 assert.throws(()=>compileActivityClip(m,'pushup-palms',{actorIndices:[0,0]}),/participant/);
 assert.throws(()=>compileActivityClip(m,'pushup-palms',{undocumented:true}),/Unknown activity option/);
 for(const entry of ACTIVITY_CATALOG.filter(a=>a.participants===1)){
   const result=appendActivityClip(m,entry.id,{fps:12}),clip=result.animation;let minY=Infinity,maxHandNormalError=0,geometrySamples=0;
   assert(result.receipt.target_evaluation.max_target_residual_m<1e-6,'Actual two-segment endpoint must reach the current-morphology target');
   assert(result.receipt.target_evaluation.max_adjacent_quaternion_step_rad<1.4,'Reject reproduced near-antipodal arm/forearm flips; this numerical screen is not a physiological limit');
   for(const track of clip.tracks){assert(track.values.every(Number.isFinite));if(track.path==='rotation')for(let i=0;i<track.values.length;i+=4)assert(Math.abs(Math.hypot(...track.values.subarray(i,i+4))-1)<1e-6);const first=Array.from(track.values.subarray(0,track.width)),last=Array.from(track.values.subarray(-track.width));if(track.path==='rotation')assert(Math.abs(dot(first,last))>1-1e-6,'Quaternion antipodes represent the same loop pose');else assert.deepEqual(first,last,'Generated cycle must return to the same first position');}
   const samples=entry.group==='Support'?17:9;
   for(let j=0;j<samples;j++){
     m.pose(clip.name,clip.duration*j/(samples-1));const posed=m.vertices(0);assert(posed.every(Number.isFinite));for(let k=1;k<posed.length;k+=3)minY=Math.min(minY,posed[k]);geometrySamples+=posed.length/3;
     if(entry.id==='pushup-palms')for(const frame of Object.values(activityHandFrames(m))){maxHandNormalError=Math.max(maxHandNormalError,Math.abs(frame.palmNormal[1]+1));assert(frame.fingerDirection[2]>.99999,'Flat-palm source frame points fingers forward');}
     if(entry.id==='pushup-fists'){const frame=activityHandFrames(m);assert(frame.L.palmNormal[0]<-.999&&frame.R.palmNormal[0]>.999,'Fist palms face inward, not upward');}
   }
   if(entry.group==='Support'){assert(minY>=-.0001,`Negative evaluated skin-ground height: ${fixture}/${entry.id}/${minY}`);assert(minY<.01,'Support does not solve penetration by floating the actor far above ground');}
   if(entry.id==='pushup-palms')assert(maxHandNormalError<1e-6);
   m.pose(clip.name,clip.duration*.375);const first=hash(m.vertices(0));m.pose(clip.name,clip.duration*.375);assert.equal(hash(m.vertices(0)),first,'Generated clips seek deterministically');
   rows.push({fixture,activity:entry.id,vertices_sampled:geometrySamples,min_skin_y_m:minY,max_palm_normal_error:maxHandNormalError,...result.receipt.target_evaluation});
 }
 assert.deepEqual(sourceTracks(m).slice(0,original),source,'No source clip edits');assert.equal(hash(new Uint8Array(raw)),bufferHash,'No source byte edits');assert.equal(m.maximumInfluences,9);assert.equal(m.maximumWeightSets,3);
 // Round-trip the actual generated animation tracks and all nine influences.
 const packed=serializeMotionGLB(m),reloaded=new MotionModel(packed.buffer);assert.equal(Object.keys(reloaded.doc.extras.oneirifact_activity_studies).length,8);let maxError=0;
 for(const id of ['pushup-palms','swim-front-crawl','swim-breaststroke'])for(const t of [.125,1.375,3.875]){m.pose('r260:'+id,t);reloaded.pose('r260:'+id,t);const a=m.vertices(0),b=reloaded.vertices(0);for(let i=0;i<a.length;i++)maxError=Math.max(maxError,Math.abs(a[i]-b[i]));}
 assert(maxError<2e-6,'Generated GLB replay mismatch');rows.push({fixture,export_bytes:packed.byteLength,export_sha256:hash(packed),max_roundtrip_coordinate_error_m:maxError});
}
const paired=new MotionModel(await readMotionFixture(directory,'r255-wrestling-partner-takedown-v2')),source=sourceTracks(paired),count=paired.animations.length;
for(const entry of ACTIVITY_CATALOG.filter(a=>a.participants===2)){
 const result=appendActivityClip(paired,entry.id,{fps:12}),clip=result.animation;
 assert(result.receipt.target_evaluation.max_target_residual_m<1e-6);
 const roots=clip.tracks.filter(t=>t.path==='translation');assert.equal(roots.length,2);assert.notDeepEqual(roots[0].values,roots[1].values,'Independent partner roles need distinct roots');
 for(const t of [0,1,2.5,clip.duration]){paired.pose(clip.name,t);for(let mi=0;mi<paired.meshes.length;mi++)if(paired.meshes[mi].skin!==undefined)assert(paired.vertices(mi).every(Number.isFinite));}
 const intent=sampleActivityIntent(paired,entry.id,clip.duration*.5);assert.equal(intent.actors.length,2);assert.equal(intent.physics,'NOT_SIMULATED');rows.push({fixture:'paired',activity:entry.id,participants:2,...result.receipt.target_evaluation});
}
assert.deepEqual(sourceTracks(paired).slice(0,count),source);
const existing=paired.animations.length;appendActivityClip(paired,'partner-high-five',{fps:12});assert.equal(paired.animations.length,existing,'Repeated selection replaces its own generated clip');
assert.throws(()=>sampleActivityIntent(paired,'partner-high-five',-1),/outside/);
const receipt={schema:'oneirifact.activity-motion-tests/v1',status:'PASS_BOUNDED_AUTHORED_KINEMATICS',studies:13,rows,source_clips_and_buffers_preserved:true,full_source_influences:9,negative_tests:7,qualification_scope:'Named endpoint, palm-frame, sampled full-skin floor, deterministic loop/seek and GLB replay tests. No continuous collision, physical support, biological fitness or stroke-technique acceptance.'};
if(output)await fs.writeFile(output,JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt,null,2));
