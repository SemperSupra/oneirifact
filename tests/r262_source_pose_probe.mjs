// R262 read-only source pose/skin diagnostic. Source GLBs are never modified.
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {dirname} from 'node:path';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {readMotionFixture} from './motion_fixture.mjs';
import {appendActivityClip} from '../site/human/activity-motion.js';
const directory=process.argv[2]||'site/motion/data',dest=process.argv[3]||null;
const arm=['upperarm01.L','lowerarm01.L','wrist.L','upperarm01.R','lowerarm01.R','wrist.R'];
const torso=/^(?:pelvis|spine|neck|head|chest|rib|clavicle|shoulder|root)/i;
const segment=(v,i)=>[v[3*i],v[3*i+1],v[3*i+2]];
const dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const vpos=(matrix)=>Array.from(matrix.subarray(12,15));
function angularDelta(a,b) {
  // Relative world rotation; uniformly scaled orthogonal axes only.
  const dot=(i,j)=>a[i]*b[j]+a[i+1]*b[j+1]+a[i+2]*b[j+2];
  const tr=dot(0,0)+dot(4,4)+dot(8,8);
  return Math.acos(Math.min(1,Math.max(-1,(tr-1)/2)))*180/Math.PI;
}
function strandEdges(mesh,rest,wrist,forearm) {
 const inZone=new Set();
 for(let i=0;i<mesh.count;i++){
  const p=segment(rest,i);
  if(Math.min(dist(p,wrist),dist(p,forearm))<=.105)inZone.add(i);
 }
 const edges=new Set(),out=[];
 for(let i=0;i<mesh.indices.length;i+=3){
  const v=Array.from(mesh.indices.subarray(i,i+3));
  for(const [a,b] of [[v[0],v[1]],[v[1],v[2]],[v[2],v[0]]]) {
   if(!inZone.has(a)||!inZone.has(b))continue;
   const key=Math.min(a,b)+','+Math.max(a,b);if(edges.has(key))continue;edges.add(key);
   const len=dist(segment(rest,a),segment(rest,b));
   if(len>1e-5&&len<.06)out.push([a,b,len]);
  }
 }
 return out;
}
function percentile(a,p){if(!a.length)return null;a.sort((x,y)=>x-y);return a[Math.floor(p*(a.length-1))];}
async function scanFixture(fixture){
 const raw=await readMotionFixture(directory,fixture),m=new MotionModel(raw),skin=m.skins[0],joints=new Map(skin.joints.map(n=>[m.doc.nodes[n].name.split('__').at(-1),n]));
 const names=[...joints.keys()].filter(n=>torso.test(n)||/finger1-/.test(n));
 if(!fixture.startsWith('r255-'))for(const id of ['pushup-palms','pushup-fists','pushup-fingertips'])appendActivityClip(m,id,{fps:12});
 m.pose(m.animations.some(a=>a.name==='standing')?'standing':m.animations[0].name,0);
 const neutral=m.vertices(0),neutralWorlds=new Map([...joints].map(([name,index])=>[name,new Float64Array(m.worlds[index])]));
 const neutralEdges={};for(const side of ['L','R'])neutralEdges[side]=strandEdges(m.meshes[0],neutral,vpos(neutralWorlds.get('wrist.'+side)),vpos(neutralWorlds.get('lowerarm01.'+side)));
 const sources=m.animations.map(c=>({name:c.name,duration_s:c.duration}));
 const results=[];
 for(const alias of ['walking','jogging','running','showering','push_up','r260:pushup-palms','r260:pushup-fists','r260:pushup-fingertips']){
  const clip=m.animations.find(c=>c.name===alias);if(!clip)continue;
  const sampleTimes=[0,.2,.4,.6,.8,1].map(p=>clip.duration*p);m.pose(clip.name,0);
  const worlds0=new Map([...joints].map(([name,index])=>[name,new Float64Array(m.worlds[index])]));
  const base=m.vertices(0),wristEdges={};
  for(const side of ['L','R']){const wrist=worlds0.get('wrist.'+side),elbow=worlds0.get('lowerarm01.'+side);if(wrist&&elbow)wristEdges[side]=strandEdges(m.meshes[0],base,vpos(wrist),vpos(elbow));}
  const frames=[];
  for(const t of sampleTimes){
   m.pose(clip.name,t);const posed=m.vertices(0);
   const jointMotion=Object.fromEntries(names.map(name=>[name,worlds0.get(name)&&m.worlds[joints.get(name)]?{
    travel_m:dist(vpos(worlds0.get(name)),vpos(m.worlds[joints.get(name)])),
    world_rotation_delta_deg:angularDelta(worlds0.get(name),m.worlds[joints.get(name)])
   }:null]));
   const wristSkin={},neutralSkin={};
   for(const [side,edges]of Object.entries(wristEdges)){
    const strains=edges.map(([a,b,len])=>dist(segment(posed,a),segment(posed,b))/len);
    wristSkin[side]={edges:edges.length,p95_ratio:percentile(strains,.95),p99_ratio:percentile(strains,.99),max_ratio:percentile(strains,1)};
    const ratios=neutralEdges[side].map(([a,b,len])=>dist(segment(posed,a),segment(posed,b))/len);
    neutralSkin[side]={edges:ratios.length,p95_ratio:percentile(ratios,.95),p99_ratio:percentile(ratios,.99),max_ratio:percentile(ratios,1)};
   }
   frames.push({time_s:t,tracked_joint_motion:jointMotion,wrist_edge_stretch:wristSkin,neutral_wrist_edge_stretch:neutralSkin});
  }
  results.push({clip:alias,duration_s:clip.duration,frames});
 }
 return {fixture,joint_count:skin.joints.length,torso_and_thumb_joint_names:names,clips:sources,results};
}
const fixtures=['r245-male185flat','r245-female155flat','r255-push-up-v2'];
const report={schema:'oneirifact.r262-source-pose-diagnostic/v1',status:'OBSERVATION_ONLY',source_unchanged:true,scope:'World joint transform and wrist-zone triangulated edge strain, not penetration depth or muscle/tissue physical validation.',fixtures:[]};
for(const name of fixtures)report.fixtures.push(await scanFixture(name));
if(dest){await mkdir(dirname(dest),{recursive:true});await writeFile(dest,JSON.stringify(report,null,2)+'\n');}
const compact=report.fixtures.map(f=>({fixture:f.fixture,names:f.torso_and_thumb_joint_names,clips:f.clips.map(x=>x.name),observations:f.results.map(r=>({clip:r.clip,frames:r.frames.map(x=>({time:x.time_s,wrist:x.wrist_edge_stretch,head:x.tracked_joint_motion.head,torso:Object.fromEntries(Object.entries(x.tracked_joint_motion).filter(([n])=>n.startsWith('spine')).map(([n,v])=>[n,v.world_rotation_delta_deg]))}))}))}));
console.log(JSON.stringify({schema:report.schema,status:report.status,summary:compact},null,2));
