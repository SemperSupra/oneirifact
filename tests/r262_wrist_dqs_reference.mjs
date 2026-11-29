// Experimental CPU-only source-bound dual-quaternion (DQS) wrist bakeoff.
// All 3 original JOINTS/WEIGHTS influence sets are retained unchanged.
// Not an engine integration, garment treatment, organ model or physical claim.
import assert from 'node:assert/strict';
import {writeFile,mkdir} from 'node:fs/promises';
import {dirname} from 'node:path';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {appendActivityClip} from '../site/human/activity-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';
const source=process.argv[2]||'site/motion/data',dest=process.argv[3]||null;
const add=(a,b)=>a.map((x,i)=>x+b[i]),sc=(v,k)=>v.map(x=>x*k),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const norm=a=>Math.hypot(...a),distance=(a,b)=>norm(a.map((x,i)=>x-b[i]));
const qmul=(a,b)=>[
 a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],
 a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],
 a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],
 a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]
];
const qc=a=>[-a[0],-a[1],-a[2],a[3]];
const qrotate=(q,p)=>qmul(qmul(q,[...p,0]),qc(q)).slice(0,3);
function matrixQuaternion(m){
 const a=m[0],b=m[5],c=m[10],t=a+b+c;let q;
 if(t>0){const s=2*Math.sqrt(1+t);q=[(m[6]-m[9])/s,(m[8]-m[2])/s,(m[1]-m[4])/s,s/4];}
 else if(a>b&&a>c){const s=2*Math.sqrt(1+a-b-c);q=[s/4,(m[4]+m[1])/s,(m[8]+m[2])/s,(m[6]-m[9])/s];}
 else if(b>c){const s=2*Math.sqrt(1+b-a-c);q=[(m[4]+m[1])/s,s/4,(m[9]+m[6])/s,(m[8]-m[2])/s];}
 else {const s=2*Math.sqrt(1+c-a-b);q=[(m[8]+m[2])/s,(m[9]+m[6])/s,s/4,(m[1]-m[4])/s];}
 return sc(q,1/norm(q));
}
function rigidDuals(palette) {
 const result=[];
 for(let i=0;i<palette.length;i+=16){
  const m=palette.subarray(i,i+16),qr=matrixQuaternion(m),qd=sc(qmul([m[12],m[13],m[14],0],qr),.5);
  result.push({qr,qd});
 }
 return result;
}
function dqVertex(mesh,vid,bones){
 let ref=null,highest=-1;
 for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const w=mesh.weights[set][4*vid+k];if(w>highest){highest=w;ref=bones[mesh.joints[set][4*vid+k]].qr;}}
 assert(ref&&highest>0);
 let qr=[0,0,0,0],qd=[0,0,0,0],weight=0;
 for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){
  const w=mesh.weights[set][4*vid+k];if(!w)continue;
  const b=bones[mesh.joints[set][4*vid+k]],signed=w*(dot(ref,b.qr)<0?-1:1);
  qr=add(qr,sc(b.qr,signed));qd=add(qd,sc(b.qd,signed));weight+=w;
 }
 assert(Math.abs(weight-1)<2e-5);
 const d=norm(qr);assert(d>1e-6);qr=sc(qr,1/d);qd=sc(qd,1/d);
 const t=sc(qmul(qd,qc(qr)).slice(0,3),2),p=Array.from(mesh.position.subarray(3*vid,3*vid+3));
 const point=add(qrotate(qr,p),t);assert(point.every(Number.isFinite));return point;
}
const xyz=(x,i)=>Array.from(x.subarray(3*i,3*i+3));
const percentile=(a,p)=>a.sort((a,b)=>a-b)[Math.floor(p*(a.length-1))];
function ring(model){
 const mesh=model.meshes.find(m=>m.skin===0);assert(mesh);const index=model.meshes.indexOf(mesh);
 const rig=model.skins[0],nodes=new Map(rig.joints.map(n=>[model.doc.nodes[n].name.split('__').at(-1),n])),rest=model.vertices(index);
 const edges=[],unique=new Set(),selected=new Set();
 for(const side of ['L','R']){
  const joints=['wrist.'+side,'lowerarm01.'+side].map(x=>{assert(nodes.has(x));return xyz(model.worlds[nodes.get(x)],4);});
  const valid=new Uint8Array(mesh.count);
  for(let i=0;i<mesh.count;i++)valid[i]=Math.min(...joints.map(j=>distance(xyz(rest,i),j)))<=.105?1:0;
  for(let i=0;i<mesh.indices.length;i+=3)for(const [a,b] of [[mesh.indices[i],mesh.indices[i+1]],[mesh.indices[i+1],mesh.indices[i+2]],[mesh.indices[i+2],mesh.indices[i]]]){
   if(!valid[a]||!valid[b])continue;const k=Math.min(a,b)+':'+Math.max(a,b);if(unique.has(k))continue;
   unique.add(k);const len=distance(xyz(rest,a),xyz(rest,b));if(len>1e-5&&len<.06){edges.push([a,b,len]);selected.add(a);selected.add(b);}
  }
 }
 assert(edges.length>1200);return {mesh,index,edges,selected:Array.from(selected)};
}
function measure(edges,coords){const ratios=edges.map(([a,b,len])=>distance(coords.get(a),coords.get(b))/len);assert(ratios.every(Number.isFinite));return {p05:percentile([...ratios],.05),p95:percentile([...ratios],.95),p99:percentile([...ratios],.99),max:Math.max(...ratios)};}
const report={schema:'oneirifact.r262-dual-quaternion-reference/v1',status:'EXPERIMENTAL_DQS_NOT_INTEGRATED',skin_weights:'ALL_SOURCE_INFLUENCES_PRESERVED',samples:[.125,.25,.375,.5,.625,.75,.875],source_models:[]};
for(const fixture of ['r245-male185flat','r245-female155flat']){
 const m=new MotionModel(await readMotionFixture(source,fixture));m.pose('standing',0);const ringVertices=ring(m),records=[];
 for(const id of ['pushup-palms','pushup-fists','pushup-fingertips']){
  const clip=appendActivityClip(m,id,{fps:12}).animation;
  for(const u of report.samples){
   m.pose(clip.name,u*clip.duration);
   const skin=ringVertices.mesh,LBS=m.vertices(ringVertices.index),dqs=rigidDuals(m.palettes[skin.skin]);
   const candidates=new Map();
   for(const vi of ringVertices.selected)candidates.set(vi,{lbs:xyz(LBS,vi),dqs:dqVertex(skin,vi,dqs)});
   const metrics={};for(const factor of [0,.25,.5,.75,1]){
    const coordinates=new Map();
    for(const [i,point]of candidates)coordinates.set(i,add(sc(point.lbs,1-factor),sc(point.dqs,factor)));
    metrics[factor.toFixed(2)]=measure(ringVertices.edges,coordinates);
   }
   records.push({activity:id,time_s:u*clip.duration,metrics});
  }
 }
 report.source_models.push({fixture,wrist_edges:ringVertices.edges.length,vertices:ringVertices.selected.length,samples:records});
}
if(dest){await mkdir(dirname(dest),{recursive:true});await writeFile(dest,JSON.stringify(report,null,2)+'\n');}
const summary=report.source_models.map(m=>({fixture:m.fixture,edges:m.wrist_edges,activities:['pushup-palms','pushup-fists','pushup-fingertips'].map(id=>({id,factors:[0,.25,.5,.75,1].map(f=>({factor:f,maximum_p99:Math.max(...m.samples.filter(x=>x.activity===id).map(x=>x.metrics[f.toFixed(2)].p99)),maximum_single_edge:Math.max(...m.samples.filter(x=>x.activity===id).map(x=>x.metrics[f.toFixed(2)].max))}))}))}));
console.log(JSON.stringify({schema:report.schema,status:report.status,summary},null,2));
