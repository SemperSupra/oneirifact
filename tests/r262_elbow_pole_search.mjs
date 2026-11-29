// Actual same-source forearm/wrist deformation versus elbow-pole geometry.
// All original mesh weights, bind matrices, GLB bytes and clips stay unchanged.
import assert from 'node:assert/strict';
import {writeFile,mkdir} from 'node:fs/promises';
import {dirname} from 'node:path';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {appendActivityClip} from '../site/human/activity-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';
const src=process.argv[2]||'site/motion/data',dest=process.argv[3]||null,groups=['pushup-palms','pushup-fists','pushup-fingertips'];
const dx=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const pt=(positions,index)=>Array.from(positions.subarray(index*3,index*3+3));
const poles=[];
for(const lateral of [.10,.16,.24])for(const anterior of [.12,.23,.34])poles.push({lateral,vertical:.45,anterior});
function ring(model){
 model.pose('standing',0);const mesh=model.meshes.find(m=>m.skin===0),mi=model.meshes.indexOf(mesh),original=model.vertices(mi);
 const skin=model.skins[0],byName=new Map(skin.joints.map(n=>[model.doc.nodes[n].name.split('__').at(-1),n])),edges=[],seen=new Set();
 for(const side of ['L','R']){
  const center=['wrist.','lowerarm01.'].map(x=>{const n=byName.get(x+side);assert(n!==undefined);return Array.from(model.worlds[n].subarray(12,15))});
  const selected=new Uint8Array(mesh.count);
  for(let i=0;i<mesh.count;i++)selected[i]=Math.min(...center.map(c=>dx(pt(original,i),c)))<.105?1:0;
  for(let i=0;i<mesh.indices.length;i+=3)for(const [a,b]of [[mesh.indices[i],mesh.indices[i+1]],[mesh.indices[i+1],mesh.indices[i+2]],[mesh.indices[i+2],mesh.indices[i]]]){
   if(!selected[a]||!selected[b])continue;const k=Math.min(a,b)+':'+Math.max(a,b);if(seen.has(k))continue;seen.add(k);
   const len=dx(pt(original,a),pt(original,b));if(len>1e-5&&len<.06)edges.push([a,b,len]);
  }
 }
 assert(edges.length>1000);
 return {index:mi,edges};
}
const report={schema:'oneirifact.r262-elbow-pole-wrist-search/v1',status:'SOURCE_CORRECTION_RESEARCH_NOT_INTEGRATED',poles,models:[],samples:[.125,.25,.375,.5,.625,.75,.875]};
for(const fixture of ['r245-male185flat','r245-female155flat']){
 const m=new MotionModel(await readMotionFixture(src,fixture)),ringData=ring(m);
 const rows=[],original=m.animations.map(a=>a.name);
 for(const id of groups)for(const pole of poles){
  const {animation,receipt}=appendActivityClip(m,id,{fps:12,forearmTwistShare:0,supportElbowPole:pole});
  assert.deepEqual(receipt.wrist_refinement.supportElbowPole,pole);assert.equal(receipt.wrist_refinement.share,0);
  let p99=0,p05=1,max=0;
  for(const phase of report.samples){
   m.pose(animation.name,animation.duration*phase);const body=m.vertices(ringData.index),values=[];
   for(const [a,b,L]of ringData.edges)values.push(dx(pt(body,a),pt(body,b))/L);
   values.sort((a,b)=>a-b);
   p99=Math.max(p99,values[Math.floor(values.length*.99)]);
   p05=Math.min(p05,values[Math.floor(values.length*.05)]);
   max=Math.max(max,values.at(-1));
  }
  rows.push({id,pole,p99_ratio:p99,p05_ratio:p05,max_ratio:max,
   ik_max_target_error_m:receipt.target_evaluation.max_target_residual_m,
   max_quaternion_step_rad:receipt.target_evaluation.max_adjacent_quaternion_step_rad});
 }
 assert(original.every((name,i)=>m.animations[i].name===name));
 report.models.push({fixture,edges:ringData.edges.length,rows});
}
if(dest){await mkdir(dirname(dest),{recursive:true});await writeFile(dest,JSON.stringify(report,null,2)+'\n');}
const summary=groups.map(id=>({id,candidates:poles.map(p=>{const rows=report.models.map(m=>m.rows.find(r=>r.id===id&&JSON.stringify(r.pole)===JSON.stringify(p)));
 return {pole:p,worst_p99:Math.max(...rows.map(r=>r.p99_ratio)),worst_max:Math.max(...rows.map(r=>r.max_ratio)),best_p05:Math.min(...rows.map(r=>r.p05_ratio)),per_model:rows.map(r=>({p99:r.p99_ratio,max:r.max_ratio}))};
}).sort((a,b)=>a.worst_p99-b.worst_p99)}));
console.log(JSON.stringify({schema:report.schema,status:report.status,summary},null,2));
