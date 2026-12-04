import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {compileDetailControls} from '../../site/human/detail-controls.js';
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const sourceHash=m=>hash(Buffer.concat([Buffer.from(m.buffer),...m.meshes.flatMap(x=>[x.position,x.indices,...x.joints,...x.weights].map(a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength)))]));
const dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i])),sub=(a,b)=>a.map((v,i)=>v-b[i]),add=(a,b)=>a.map((v,i)=>v+b[i]),mul=(a,k)=>a.map(v=>v*k),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>{const n=Math.hypot(...a);assert(n>1e-12&&Number.isFinite(n));return mul(a,1/n)};
const point=(p,i)=>Array.from(p.subarray(i*3,i*3+3));
const area=(a,b,c)=>Math.hypot(...cross(sub(b,a),sub(c,a)))/2;
const modelFor=async mode=>{assert(['male','female'].includes(mode));return new MotionModel(await readMotionFixture('site/motion/data',mode==='male'?'r245-male185flat':'r245-female155flat'))};
const setPose=(m,controls)=>{const a=compileDetailControls(m,controls);m.setPoseOverrides(a.overrides,a.receipt);m.pose('standing',0);return a};
const clear=m=>{m.setPoseOverrides(new Map());m.pose('standing',0)};
const write=async(out,name,x)=>{await fs.mkdir(out,{recursive:true});await fs.writeFile(path.join(out,name),JSON.stringify(x,null,2)+'\n')};
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {withAnatomicalGaze,ocularGazeCapabilities} from '../../site/human/ocular-kinematics.js';
const out=process.argv[2]||'evidence';
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8')),fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join('site/anatomy/data',new URL(url).pathname.split('/').at(-1)))});
const rad=Math.PI/180;
function solve(center,frame,target){const v=unit(sub(target,center)),x=dot(v,frame.right),y=dot(v,frame.up),z=dot(v,frame.forward);
const yaw=Math.atan2(x,z)/rad,pitch=Math.asin(Math.max(-1,Math.min(1,y)))/rad;
return z>0&&Math.abs(yaw)<=25&&Math.abs(pitch)<=20?{yaw,pitch}:{hold:'HEAD_REORIENTATION_REQUIRED',yaw,pitch}}
const fixtureFrame={right:[1,0,0],up:[0,1,0],forward:[0,0,1]};
assert(Math.abs(solve([0,0,0],fixtureFrame,[0,0,1]).yaw)<1e-10);
assert(solve([0,0,0],fixtureFrame,[1,0,0]).hold);
assert(solve([0,0,0],fixtureFrame,[0,0,-1]).hold);
function centroid(binding,ids){let weight=0,total=[0,0,0];for(const m of binding.meshes)for(const p of m.parts)if(ids.includes(p.id))for(let i=p.firstIndex;i<p.firstIndex+p.indexCount;i+=3){const [a,b,c]=[0,1,2].map(k=>point(m.position,m.indices[i+k])),w=area(a,b,c);weight+=w;total=add(total,mul(add(add(a,b),c),w/3))}assert(weight>1e-12);return mul(total,1/weight)}
const ang=(a,b)=>Math.acos(Math.max(-1,Math.min(1,dot(unit(a),unit(b)))))/rad;
// Original scripted target locations in a common source-head frame, not
// empirical fixation durations or safe driving recommendations.
const tasks=[
{id:'reading-ltr',points:[[-.10,-.08,.46],[-.03,-.08,.46],[.04,-.08,.46],[.11,-.08,.46],[-.10,-.12,.46]]},
{id:'reading-rtl',points:[[.11,-.08,.46],[.04,-.08,.46],[-.03,-.08,.46],[-.10,-.08,.46],[.11,-.12,.46]]},
{id:'computer',points:[[0,.01,.65],[.15,.01,.65],[0,-.17,.54],[-.16,.02,.65],[0,.01,.65]]},
{id:'driving',points:[[0,.03,8.0],[-.3,.04,.65],[0,-.16,.65],[.3,.04,.65],[0,.03,8.0]]},
{id:'conversation',points:[[.02,.04,.8],[-.03,.01,.8],[.16,-.05,.75],[.02,.04,.8],[.8,0,.2]]},
{id:'attention-switch',points:[[0,0,.7],[.18,.08,.8],[.9,0,.3],[0,-.06,.7],[0,0,.7]]}];

import {inverseMatrix} from '../../site/motion/anatomy-motion.js';
import {quaternionMultiply} from '../../site/motion/motion-runtime.js';
const transform=(M,p,w=1)=>[0,1,2].map(i=>M[i]*p[0]+M[i+4]*p[1]+M[i+8]*p[2]+w*M[i+12]);
const mat=(model,f)=>Array.from(model.palettes[f.skin].subarray(f.host_joint*16,(f.host_joint+1)*16));
const qaxis=(a,d)=>{const h=d*rad/2;return [...mul(unit(a),Math.sin(h)),Math.cos(h)]};
const results=[];
for(const mode of ['male','female']){
 const m=await modelFor(mode);clear(m);const immutable=sourceHash(m),ref=await loadAnatomyReference(mode,{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),base=bindAnatomy(m,ref),caps=ocularGazeCapabilities(base)[0].eyes;
 const hashes=base.meshes.map(x=>hash(x.position)),mid=mul(add(caps.L.center_registered_m,caps.R.center_registered_m),.5),forward=unit(add(caps.L.forward,caps.R.forward)),right=unit(cross([0,1,0],forward)),up=unit(cross(forward,right));
 const baselineM={L:mat(m,caps.L),R:mat(m,caps.R)},baseExteriorHash=hash(m.vertices(m.meshes.findIndex(x=>x.skin===0)));
 const hosts=['L','R'].map(s=>m.skins[caps[s].skin].joints[caps[s].host_joint]);
 const lineage=node=>{const v=[];while(node!==undefined){v.push(node);node=m.parents.get(node)}return v};
 const common=lineage(hosts[0]).filter(n=>lineage(hosts[1]).includes(n));
 const candidates=common.filter(n=>/(^|[:_\/])(head|neck0[123])$/.test(m.doc.nodes[n].name||'')&&!m.rest[n].matrix);
 assert(candidates.length>=1,'No declared head/neck ancestor of both actual globe hosts');
 const distal=candidates[0],prox=candidates.at(-1),worldUp=unit(transform(baselineM.L,up,0)),worldRight=unit(transform(baselineM.L,right,0));
 const localAxes=new Map(candidates.map(n=>{const inv=inverseMatrix(m.worlds[n]);return[n,{up:unit(transform(inv,worldUp,0)),right:unit(transform(inv,worldRight,0))}]}));
 function pose(policy,yaw,pitch){
  const weights=policy==='distal'?[[distal,1]]:distal===prox?[[distal,1]]:[[distal,.5],[prox,.5]];
  const o=new Map(weights.filter(([,w])=>w>0&&(yaw!==0||pitch!==0)).map(([n,w])=>{const a=localAxes.get(n);return [n,{mode:'add',rotation:quaternionMultiply(qaxis(a.up,yaw*w),qaxis(a.right,-pitch*w))}]}));m.setPoseOverrides(o);m.pose('standing',0);
  assert([...o.keys()].every(n=>candidates.includes(n)));
 }
 function eyeSolve(target){
  const s={};for(const k of ['L','R']){const f=caps[k],inv=inverseMatrix(mat(m,f)),t=transform(inv,target);s[k]=solve(f.center_registered_m,f,t)}
  return s;
 }
 function reachable(s){return !s.L.hold&&!s.R.hold}
 function verify(s,target){
  const g=withAnatomicalGaze(base,{0:{leftEyeYawDeg:s.L.yaw,leftEyePitchDeg:s.L.pitch,rightEyeYawDeg:s.R.yaw,rightEyePitchDeg:s.R.pitch}}),err={};
  for(const k of ['L','R']){const f=caps[k],M=mat(m,f),c=transform(M,f.center_registered_m),v=sub(transform(M,centroid(g,f.source_iris_ids)),c);err[k]=ang(v,sub(target,c))}
  assert(Math.max(err.L,err.R)<.05,'Independent world-space iris centroid residual');
  return err;
 }
 function search(policy,target,maxY,maxP){
  const ys=[-1,-.75,-.5,-.25,0,.25,.5,.75,1].map(x=>x*maxY),ps=[-1,-.5,0,.5,1].map(x=>x*maxP);
  const options=[];for(const yaw of ys)for(const pitch of ps){pose(policy,yaw,pitch);const s=eyeSolve(target);if(reachable(s))options.push({yaw,pitch,s,score:Math.hypot(yaw,pitch)})}
  options.sort((a,b)=>a.score-b.score||Math.abs(a.pitch)-Math.abs(b.pitch)||a.yaw-b.yaw);
  if(!options.length){clear(m);return {status:'HELD_NO_BOUNDED_SOLUTION',evaluated:ys.length*ps.length}}
  const best=options[0];pose(policy,best.yaw,best.pitch);const s=eyeSolve(target);assert(reachable(s));const errors=verify(s,target);
  clear(m);return {status:'SCOPED_WORLD_TARGET_PASS',evaluated:ys.length*ps.length,yaw:best.yaw,pitch:best.pitch,L:s.L,R:s.R,errors_deg:errors};
 }
 const rows=[];
 for(const task of [...tasks,{id:'heldout',points:[[-.7,.1,.35],[.7,.1,.35],[-1,-.05,.2],[1,-.05,.2],[.12,.4,.6],[-.12,-.4,.6]]},{id:'behind-negative',points:[[0,0,-.8]]}])for(let i=0;i<task.points.length;i++){
  const [x,y,z]=task.points[i],p=add(mid,add(add(mul(right,x),mul(up,y)),mul(forward,z))),target=transform(baselineM.L,p);clear(m);
  const old=eyeSolve(target);
  const row={task:task.id,event:i,requested_offset_m:[x,y,z],eye_only:reachable(old)?{status:'SCOPED_WORLD_TARGET_PASS',errors_deg:verify(old,target),L:old.L,R:old.R}:{status:'HELD_EYE_ONLY',L:old.L,R:old.R}};
  row.cells=[];
  for(const [maxY,maxP] of [[35,15],[65,30]])for(const policy of ['distal','distributed']){
   const ans=reachable(old)?{status:'SCOPED_WORLD_TARGET_PASS',evaluated:0,yaw:0,pitch:0,L:old.L,R:old.R,errors_deg:row.eye_only.errors_deg}:search(policy,target,maxY,maxP);
   if(ans.status==='SCOPED_WORLD_TARGET_PASS'){assert(Math.abs(ans.yaw)<=maxY&&Math.abs(ans.pitch)<=maxP);ans.rotation_cost_deg=Math.hypot(ans.yaw,ans.pitch)}
   row.cells.push({policy,maxY,maxP,...ans});
  }
  assert.equal(row.cells.length,4);
  if(task.id==='behind-negative')assert(row.eye_only.status==='HELD_EYE_ONLY'&&row.cells.every(c=>c.status.startsWith('HELD')),'Behind negative must remain held');
  clear(m);assert.equal(hash(m.vertices(m.meshes.findIndex(x=>x.skin===0))),baseExteriorHash);rows.push(row)
 }
 const original=rows.filter(x=>x.task!=='behind-negative'&&x.task!=='heldout'),fresh=rows.filter(x=>x.task==='heldout');
 assert.equal(original.length,30);assert.equal(fresh.length,6);assert.equal(original.filter(x=>x.eye_only.status.startsWith('HELD')).length,4);
 assert.equal(rows.length,37);assert.equal(sourceHash(m),immutable);assert.deepEqual(base.meshes.map(x=>hash(x.position)),hashes);
 const summary=[];
 for(const [block,events] of [['original',original],['heldout',fresh]])for(const [maxY,maxP] of [[35,15],[65,30]])for(const policy of ['distal','distributed']){
   const c=events.map(x=>x.cells.find(y=>y.maxY===maxY&&y.maxP===maxP&&y.policy===policy)),ok=c.filter(y=>y.status==='SCOPED_WORLD_TARGET_PASS');
   summary.push({block,policy,maxY,maxP,n:c.length,reachable:ok.length,held:c.length-ok.length,mean_rotation_cost_deg:ok.length?ok.reduce((s,y)=>s+y.rotation_cost_deg,0)/ok.length:null,max_residual_deg:ok.length?Math.max(...ok.flatMap(y=>Object.values(y.errors_deg))):null});
 }
 results.push({mode,source:immutable,hosts:hosts.map(n=>m.doc.nodes[n].name),ancestor_names:candidates.map(n=>m.doc.nodes[n].name),summary,rows});
}
await write(out,'receipt.json',{scope:'SOURCE_HEAD_NECK_EQUAL_BUDGET_COMPARISON',results,limits:['Same total yaw/pitch budgets and grid for both policies, not matched physiological joint limits.','Original targets and separately labeled exploratory heldout targets; no temporal or driving/physical behavior qualification.','Static source geometry and gaze residual only.']});
console.log('FACE_EQUAL_BUDGET_AUDIT '+JSON.stringify(results.map(({rows,...r})=>r)));
