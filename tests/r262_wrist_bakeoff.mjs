// Same-source support variants: forearm axial twist share vs actual weighted
// wrist-junction edge stretch. This is a numeric bakeoff, not physiology.
import assert from 'node:assert/strict';
import {writeFile,mkdir} from 'node:fs/promises';
import {dirname} from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {appendActivityClip,activityHandFrames} from '../site/human/activity-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';
const directory=process.argv[2]||'site/motion/data',dest=process.argv[3];
const groups=['pushup-palms','pushup-fists','pushup-fingertips'],shares=[0,.2,.4,.6,.8];
const d=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const p=(pts,i)=>[pts[i*3],pts[i*3+1],pts[i*3+2]];
const q=(a,v)=>a[Math.max(0,Math.floor(v*(a.length-1)))];
const n=m=>m.skins[0].joints.find(j=>m.doc.nodes[j].name.split('__').at(-1)===m);
function sourceRing(model,side){
 const skin=model.skins[0],name=x=>skin.joints.find(j=>model.doc.nodes[j].name.split('__').at(-1)===x);
 const joint=name('wrist.'+side),forearm=name('lowerarm01.'+side),mesh=model.meshes.find(x=>x.skin===0);
 assert(joint!==undefined&&forearm!==undefined&&mesh);
 const rest=model.vertices(model.meshes.indexOf(mesh)),w=Array.from(model.worlds[joint].subarray(12,15)),f=Array.from(model.worlds[forearm].subarray(12,15));
 const members=new Uint8Array(mesh.count);
 for(let i=0;i<mesh.count;i++)if(Math.min(d(p(rest,i),w),d(p(rest,i),f))<.105)members[i]=1;
 const edges=[],seen=new Set();
 for(let i=0;i<mesh.indices.length;i+=3){const ix=mesh.indices;for(const [a,b] of [[ix[i],ix[i+1]],[ix[i+1],ix[i+2]],[ix[i+2],ix[i]]]){if(!members[a]||!members[b])continue;const key=Math.min(a,b)+':'+Math.max(a,b);if(seen.has(key))continue;seen.add(key);const len=d(p(rest,a),p(rest,b));if(len>1e-5&&len<.06)edges.push([a,b,len]);}}
 assert(edges.length>100,'Need actual source-ring edge coverage');
 return {meshIndex:model.meshes.indexOf(mesh),edges};
}
function measure(model,ring){const posed=model.vertices(ring.meshIndex),ratios=ring.edges.map(([a,b,L])=>d(p(posed,a),p(posed,b))/L).sort((a,b)=>a-b);assert(ratios.every(Number.isFinite));return {p05:q(ratios,.05),p95:q(ratios,.95),p99:q(ratios,.99),max:q(ratios,1)}}
const report={schema:'oneirifact.r262-wrist-bakeoff/v1',status:'MEASURED_NOT_PHYSICALLY_ACCEPTED',samples:[.125,.25,.375,.5,.625,.75,.875],source_models:[]};
for(const fixture of ['r245-male185flat','r245-female155flat']){
 const raw=await readMotionFixture(directory,fixture),m=new MotionModel(raw),original=new Uint8Array(raw).slice(),sourceClip=m.animations.map(x=>x.name);
 m.pose('standing',0);const rings={L:sourceRing(m,'L'),R:sourceRing(m,'R')},study=[];
 for(const id of groups){
  for(const share of shares){
   const {animation,receipt}=appendActivityClip(m,id,{fps:12,forearmTwistShare:share});
   assert.equal(receipt.wrist_refinement.share,share);
   let worstP99=0,worstMax=0,worstCompression=1,palmError=0;
   for(const u of report.samples){
    m.pose(animation.name,animation.duration*u);
    const frames=activityHandFrames(m);
    for(const side of ['L','R']){
     const r=measure(m,rings[side]);worstP99=Math.max(worstP99,r.p99);worstMax=Math.max(worstMax,r.max);worstCompression=Math.min(worstCompression,r.p05);
     if(id==='pushup-palms')palmError=Math.max(palmError,Math.abs(frames[side].palmNormal[1]+1));
    }
   }
   study.push({id,share,maximum_p99_stretch:worstP99,maximum_single_edge_stretch:worstMax,minimum_p05_ratio:worstCompression,palm_normal_error:palmError,source_joints:receipt.source_joints_per_actor});
  }
 }
 assert(original.every((v,i)=>v===new Uint8Array(m.buffer)[i]),'Original source bytes may not change');
 assert(sourceClip.every((name,i)=>m.animations[i].name===name),'Existing source clips must remain ordered');
 report.source_models.push({fixture,studies:study});
}
if(dest){await mkdir(dirname(dest),{recursive:true});await writeFile(dest,JSON.stringify(report,null,2)+'\n');}
const summaries=report.source_models.map(m=>({fixture:m.fixture,cases:groups.map(id=>({id,candidates:m.studies.filter(x=>x.id===id).map(x=>({share:x.share,p99:x.maximum_p99_stretch,max:x.maximum_single_edge_stretch,p05:x.minimum_p05_ratio}))}))}));
console.log(JSON.stringify({schema:report.schema,status:report.status,summary:summaries},null,2));
