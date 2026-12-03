/* Original isolated actual-source replay. A scientific diagnostic, not model acceptance.
 * Immutable release inputs; all trial edits are in-memory module substitutions. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {auditModelContacts} from '../site/human/contact-audit.js';
import {readMotionFixture} from './motion_fixture.mjs';
import * as original from '../site/human/activity-motion.js';
import {pathToFileURL} from 'node:url';
const mode=process.argv[2],output=process.argv[3];
assert(['gait','paired'].includes(mode)&&output);
const pins={
  "site/human/activity-motion.js": "853e110128782703b97200f99664811ed5272ed9",
  "site/human/contact-audit.js": "403c5c99ea64efef7cc139a4a6753864307c432a",
  "site/human/parametric-human.js": "93c0937c2fe3f4a60e980b4b40070d0aa6ca89fa",
  "site/human/secondary-motion.js": "fdc7487601b60aebf7209964ef1479555ccafe08",
  "site/motion/motion-runtime.js": "896a90705dc8364e454eebcf261abdee1dcb62bc",
  "site/motion/anatomy-motion.js": "ebd411aeeb5e0bda2649104334e9282e29da390b",
  "tests/motion_fixture.mjs": "2b3570e45cb51c6cc67cbd246ca89434001dcd34",
  "gallery/motion-release-lock.json": "069ccd02c2bc6a53007bfb3cf1d90b6fbe63fdf1"
};
const hash=b=>createHash('sha256').update(b).digest('hex');
for(const [p,expected] of Object.entries(pins)){
 const b=await fs.readFile(p);
 assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),expected,'Source pin '+p);
}
await fs.mkdir(output,{recursive:true});
const src=await fs.readFile('site/human/activity-motion.js','utf8');
const replace=(s,a,b)=>{assert.equal(s.split(a).length,2,'Unique patch anchor '+a);return s.replace(a,b)};
const phase=replace(src,'-sign*armSwing*step','-armSwing*Math.cos(cycle+phaseOffset)');
const elbowOld="const shoulder=b.position('upperarm01.'+side),handTarget=add(shoulder,rotate(bodyQ,[sign*.063*h,-Math.min(.78*rig.armLengths[side],.34*h),-sign*armSwing*step]));";
const elbowNew="const shoulder=b.position('upperarm01.'+side),l1=length(sub(b.position('lowerarm01.'+side),shoulder)),l2=length(sub(b.position('wrist.'+side),b.position('lowerarm01.'+side))),flex=((run?85:jog?70:35)+5*Math.sin(cycle+phaseOffset))*Math.PI/180,radius=Math.sqrt(l1*l1+l2*l2+2*l1*l2*Math.cos(flex)),x=sign*Math.min(.063*h,.35*radius),limit=.8*Math.sqrt(radius*radius-x*x),z=limit*Math.tanh((-armSwing*Math.cos(cycle+phaseOffset))/limit),handTarget=add(shoulder,rotate(bodyQ,[x,-Math.sqrt(radius*radius-x*x-z*z),z]));";
let trial=replace(src,elbowOld,elbowNew);
trial=replace(trial,"else if(def.group==='Partners'){const forearm=","else if(def.group==='Locomotion'){forward=unit(sub(b.position('wrist.'+side),b.position('lowerarm01.'+side)));normal=rotate(bodyQ,[side==='L'?-1:1,0,0]);}else if(def.group==='Partners'){const forearm=");
const shared=replace(src,'.70*minH-squat*.5','.70*minH-.05*minH*pulse(u,.14,.5,.86)');
const load=async code=>{
 const absolute=pathToFileURL(path.resolve('site/human/activity-motion.js'));
 // Source module has only relative static imports; retain the exact dependency modules.
 const rewritten=code.replace(/(from\s+)(['"])(\.[^'"]+)\2/g,(_,prefix,q,rel)=>prefix+JSON.stringify(new URL(rel,absolute).href));
 return import('data:text/javascript;base64,'+Buffer.from(rewritten).toString('base64'));
};
const variants=mode==='gait'?[['existing',original],['phase',await load(phase)],['trial',await load(trial)]]:[['existing',original],['shared',await load(shared)]];
const sub=(a,b)=>a.map((v,k)=>v-b[k]),dot=(a,b)=>a.reduce((s,v,k)=>s+v*b[k],0),unit=a=>a.map(v=>v/Math.hypot(...a));
const position=(m,skin,name)=>{const a=m.skins[skin].joints.filter(n=>m.doc.nodes[n].name.split('__').at(-1)===name);assert.equal(a.length,1);return Array.from(m.worlds[a[0]].subarray(12,15))};
const correlation=(a,b)=>{const mean=x=>x.reduce((s,v)=>s+v,0)/x.length,ma=mean(a),mb=mean(b),x=a.map(v=>v-ma),y=b.map(v=>v-mb),d=Math.sqrt(dot(x,x)*dot(y,y));return d>1e-12?dot(x,y)/d:null};
const range=a=>a.length?[Math.min(...a),Math.max(...a)]:null;
const exterior=m=>m.meshes.map((mesh,index)=>({mesh,index})).filter(({mesh})=>mesh.skin!==undefined&&mesh.count===13380&&m.skins[mesh.skin].joints.length===163).map(x=>x.index);
const report={schema:'oneirifact.actual-motion-comparison/v1',mode,scope:'public source human GLB, authored motion, sampled contact only; NOT anatomical or physical acceptance',pins,rows:[],errors:[]};
const flush=()=>fs.writeFile(path.join(output,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const poseContact=(m,indices)=>{const r=auditModelContacts(m,{mesh_indices:indices,self:true,between:mode==='paired',floor_y_m:null,max_candidate_pairs:1000000,max_witnesses:8,containment_samples:16});return {status:r.status,summary:r.summary,coverage:r.coverage,between:r.between,containment:r.containment,self:r.self.map(x=>({mesh_a:x.mesh_a,mesh_b:x.mesh_b,region_pairs:x.region_pairs,strict_surface_crossings:x.strict_surface_crossings,complete:x.complete,witnesses:x.witnesses})),actor_support:r.actor_support}};
const gait=(m,engine,clip)=>{
 const arms=[[],[]],feet=[[],[]],elbow=[],palm=[],alignment=[];
 for(let i=0;i<32;i++){const t=clip.duration*(i+.37)/32;m.pose(clip.name,t);for(const [k,s] of ['L','R'].entries()){
  const w=position(m,0,'wrist.'+s),e=position(m,0,'lowerarm01.'+s),a=position(m,0,'upperarm01.'+s),f=position(m,0,'foot.'+s),h=position(m,0,'upperleg01.'+s);
  arms[k].push(w[2]-a[2]);feet[k].push(f[2]-h[2]);const d=unit(sub(w,e));elbow.push(Math.acos(Math.max(-1,Math.min(1,dot(unit(sub(e,a)),d))))*180/Math.PI);
  const x=engine.activityHandFrames(m)[s];palm.push(x.palmNormal[0]*(k===0?-1:1));alignment.push(dot(x.fingerDirection,d));
 }}
 return {bilateral:correlation(...arms),ipsilateral:arms.map((a,i)=>correlation(a,feet[i])),elbow_deg:range(elbow),inward_palm_dot:range(palm),hand_forearm_dot:range(alignment)};
};
const pair=(m,engine,clip,id)=>{
 const observations=[];
 for(const frac of [.31,.4,.5,.61]){
  const t=frac*clip.duration,plan=engine.sampleActivityIntent(m,id,t);m.pose(clip.name,t);
  const a=engine.activityHandFrames(m,{actorIndex:0}),b=engine.activityHandFrames(m,{actorIndex:1});
  const contacts=plan.actors[0].contacts.filter(x=>x.kind==='PARTNER_CONTACT_INTENT'),other=plan.actors[1].contacts.filter(x=>x.kind==='PARTNER_CONTACT_INTENT');
  const pairs=contacts.map(c=>{const q=other.find(q=>q.side===(id==='partner-counterbalance'?(c.side==='L'?'R':'L'):c.side));if(!q)return {side:c.side,status:'MISSING_PAIR'};const x=a[c.side],y=b[q.side];return {side:c.side,other_side:q.side,palm_anchor_m:Math.hypot(...sub(x.palmAnchor,y.palmAnchor)),normal_dot:dot(x.palmNormal,y.palmNormal),intended_plane_delta_m:Math.hypot(...sub(c.plane.point,q.plane.point))}});
  observations.push({frac,declared:[contacts.length,other.length],pairs});
 }
 return observations;
};
const fixtures=mode==='gait'?['r245-male185flat','r245-female155flat']:['r255-wrestling-partner-takedown-v2'];
const ids=mode==='gait'?['gait-walk','gait-jog','gait-run']:['partner-handshake','partner-high-five','partner-counterbalance'];
for(const fixture of fixtures){
 const raw=await readMotionFixture('site/motion/data',fixture),digest=hash(new Uint8Array(raw));
 for(const id of ids)for(const [variant,engine] of variants){
  const row={fixture,source_sha256:digest,id,variant};report.rows.push(row);
  try{
   const m=new MotionModel(raw),indices=exterior(m);assert(indices.length>= (mode==='paired'?2:1));
   assert.equal(m.maximumInfluences,9,'Original source must retain nine influences');assert.equal(m.maximumWeightSets,3);
   row.mesh_indices=indices;row.source_actor_count=m.skins.length;
   const sourceTrackHashes=m.animations.map(a=>a.tracks.map(t=>[hash(t.times),hash(t.values)]));
   const c=engine.appendActivityClip(m,id,{fps:12}),clip=c.animation;
   row.intent_receipt=c.receipt;
   row.kinematics=mode==='gait'?gait(m,engine,clip):pair(m,engine,clip,id);
   row.sampled_contacts=[];
   // Two frozen non-keyframe phase observations per model/variant, plus replay integrity.
   for(const frac of [.373,.619]){m.pose(clip.name,clip.duration*frac);row.sampled_contacts.push({frac,...poseContact(m,indices)});await flush();}
   assert.deepEqual(m.animations.slice(0,sourceTrackHashes.length).map(a=>a.tracks.map(t=>[hash(t.times),hash(t.values)])),sourceTrackHashes);
   assert.equal(hash(new Uint8Array(raw)),digest);
   if(variant==='trial'||variant==='shared'){
    const packed=serializeMotionGLB(m),reload=new MotionModel(packed.buffer);
    let error=0;assert.equal(reload.maximumInfluences,m.maximumInfluences);assert.equal(reload.maximumWeightSets,m.maximumWeightSets);
    for(const frac of [.137,.619]){m.pose(clip.name,clip.duration*frac);reload.pose(clip.name,clip.duration*frac);for(const mi of indices){const a=m.vertices(mi),b=reload.vertices(mi);assert.equal(a.length,b.length);for(let i=0;i<a.length;i++)error=Math.max(error,Math.abs(a[i]-b[i]));}}
    row.export={sha256:hash(packed),bytes:packed.byteLength,max_replay_error_m:error};assert(error<2e-6);
    await fs.writeFile(path.join(output,fixture+'-'+id+'-'+variant+'.glb'),packed);
   }
   row.execution='OBSERVED';row.admission='HOLD_SAMPLED_ONLY';
  }catch(e){row.execution='ERROR';row.error=String(e);report.errors.push({fixture,id,variant,error:String(e)});}
  await flush();console.log(JSON.stringify({fixture,id,variant,execution:row.execution,kinematics:row.kinematics,contact:row.sampled_contacts?.map(x=>({frac:x.frac,status:x.status,summary:x.summary})),error:row.error}));
 }
}
report.status=report.errors.length?'EXECUTION_FAILED':'DIAGNOSTIC_COMPLETE_NOT_ACCEPTED';await flush();
assert.equal(report.rows.length,fixtures.length*ids.length*variants.length);
assert.equal(report.errors.length,0,'Preserved errors in receipt');
