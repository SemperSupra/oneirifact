// R262 source-bound authored motion and contact diagnosis.
// Every measured pass is explicitly kinematic; no force or tissue claim.
import assert from 'node:assert/strict';
import {writeFile,mkdir} from 'node:fs/promises';
import {dirname} from 'node:path';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {compileActivityClip,appendActivityClip,sampleActivityIntent} from '../site/human/activity-motion.js';
import {auditContactGeometry} from '../site/human/contact-audit.js';
import {readMotionFixture} from './motion_fixture.mjs';
const source=process.argv[2]||'site/motion/data',out=process.argv[3];
const ids=['gait-walk','gait-jog','gait-run','shower-face','shower-scalp','shower-upper','shower-lower','shower-sequence'];
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),mag=a=>Math.hypot(...a),sub=(a,b)=>a.map((v,i)=>v-b[i]);
function nameOf(m,n){return m.doc.nodes[n]?.name?.split('__').at(-1)}
function node(m,name){const n=m.skins[0].joints.find(n=>nameOf(m,n)===name);assert(n!==undefined,'source rig missing '+name);return n}
function poseAngle(m,name,a,b){m.pose(a.name,a.duration*.25);const n=node(m,name),first=Array.from(m.worlds[n]);m.pose(b.name,b.duration*.5);const second=Array.from(m.worlds[n]);const tr=([0,4,8].map((i)=>first[i]*second[i]+first[i+1]*second[i+1]+first[i+2]*second[i+2]).reduce((s,x)=>s+x,0)-1)/2;return Math.acos(Math.max(-1,Math.min(1,tr)))*180/Math.PI}
function counts(m){
 const skin=m.skins[0],x=m.meshes.find(t=>t.skin===0);assert(x);
 const groups={handL:[],handR:[],thumbL:[],thumbR:[],head:[],torso:[]};
 const region=(name,key)=>key==='handL'?(/^(?:finger|metacarpal|wrist)/.test(name)&&name.endsWith('.L')):key==='handR'?(/^(?:finger|metacarpal|wrist)/.test(name)&&name.endsWith('.R')):key==='thumbL'?name.startsWith('finger1-')&&name.endsWith('.L'):key==='thumbR'?name.startsWith('finger1-')&&name.endsWith('.R'):key==='head'?/^(?:head|neck0)/.test(name):/^(?:spine0|pelvis|upperleg01)/.test(name);
 for(const key of Object.keys(groups)){
  const eligible=new Uint8Array(x.count);
  for(let i=0;i<x.count;i++){let w=0;for(let set=0;set<x.weightSets;set++)for(let k=0;k<4;k++){const at=i*4+k;if(region(nameOf(m,skin.joints[x.joints[set][at]])||'',key))w+=x.weights[set][at]};eligible[i]=w>.55?1:0}
  for(let t=0;t<x.indices.length;t+=3){const a=x.indices[t],b=x.indices[t+1],c=x.indices[t+2];if(eligible[a]&&eligible[b]&&eligible[c])groups[key].push(a,b,c)}
 }
 return Object.fromEntries(Object.entries(groups).map(([k,indices])=>[k,Uint32Array.from(indices)]));
}
function contact(m,groups,first,second){
 const p=m.vertices(0),A=groups[first],B=groups[second];
 if(!A?.length||!B?.length)return {state:'MISSING_REGION_TRIANGLES',first,second,triangles_a:A?.length/3||0,triangles_b:B?.length/3||0};
 const r=auditContactGeometry([{id:first,actor:'groupA',positions:p,indices:A},{id:second,actor:'groupB',positions:p,indices:B}],{self:false,between:true,floor_y_m:null,containment_samples:0,max_candidate_pairs:150000,max_witnesses:8,max_triangles:30000,max_vertices:60000});
 return {state:r.status,first,second,triangles_a:A.length/3,triangles_b:B.length/3,crossing_pairs:r.summary.strict_between_crossings,coplanar_unresolved:r.summary.coplanar_overlaps_unresolved,budget_exhausted:r.coverage.budget_exhausted,witnesses:r.between[0]?.witnesses||[]};
}
const all=[];
for(const fixture of ['r245-male185flat','r245-female155flat']){
 const m=new MotionModel(await readMotionFixture(source,fixture)),groups=counts(m),rows=[];
 for(const id of ids){
  const c=appendActivityClip(m,id,{fps:12}),clip=c.animation;
  assert.equal(c.receipt.contact_acceptance,'UNQUALIFIED');
  assert.equal(c.receipt.collision_response,'NOT_SIMULATED');
  assert(c.receipt.target_evaluation.max_target_residual_m<1e-6,id+' unreachable');
  const head=node(m,'head'),spine=node(m,'spine04'),wL=node(m,'wrist.L'),wR=node(m,'wrist.R');
  const original=new Map([[head,[]],[spine,[]],[wL,[]],[wR,[]]]);
  for(const t of [0,.2,.4,.6,.8,1]){m.pose(clip.name,clip.duration*t);for(const [n,arr]of original)arr.push([...m.worlds[n]])}
  const rotation=(a,b)=>Math.acos(Math.max(-1,Math.min(1,([0,4,8].reduce((tr,i)=>tr+a[i]*b[i]+a[i+1]*b[i+1]+a[i+2]*b[i+2],0)-1)/2)))*180/Math.PI;
  const rot=n=>Math.max(...original.get(n).map(a=>rotation(original.get(n)[0],a)));
  const travel=n=>Math.max(...original.get(n).map(a=>mag(sub(a.slice(12,15),original.get(n)[0].slice(12,15)))));const moved={head_deg:rot(head),chest_deg:rot(spine),wrist_L_deg:rot(wL),wrist_R_deg:rot(wR),wrist_L_travel_m:travel(wL),wrist_R_travel_m:travel(wR)};
  if(id.startsWith('gait-')){
   assert(moved.head_deg>.03,'Head must respond independently: '+fixture+'/'+id);
   assert(moved.chest_deg>.03,'Spine must respond independently: '+fixture+'/'+id);
   assert(moved.wrist_L_travel_m>.025&&moved.wrist_R_travel_m>.025,'Hands must visibly travel with arm swing: '+fixture+'/'+id);
  }
  const contactRows=[];
  if(id.startsWith('gait-'))for(const frac of [.125,.25,.375,.5,.625,.75,.875]){
   m.pose(clip.name,clip.duration*frac);
   contactRows.push({phase:frac,contacts:[],hand_L_torso:contact(m,groups,'handL','torso'),hand_R_torso:contact(m,groups,'handR','torso'),torso_L:contact(m,groups,'thumbL','torso'),torso_R:contact(m,groups,'thumbR','torso')});
  }
  if(id.startsWith('shower-'))for(const frac of [.25,.5,.75]){
   m.pose(clip.name,clip.duration*frac);
   const wash=sampleActivityIntent(m,id,clip.duration*frac),w=wash.actors[0],physical=w.contacts.filter(x=>x.kind==='WASH_PROXIMITY_INTENT');
   for(const hand of physical)assert(hand.target[2]>0,'Hands must approach from the anterior');
   contactRows.push({phase:frac,contacts:physical.map(x=>({region:x.region,side:x.side,point:x.target})),
    head_L:contact(m,groups,'handL','head'),head_R:contact(m,groups,'handR','head'),
    torso_L:contact(m,groups,'thumbL','torso'),torso_R:contact(m,groups,'thumbR','torso')});
  }
  rows.push({id,model:fixture,angles:moved,contact_phases:contactRows,maximum_target_residual_m:c.receipt.target_evaluation.max_target_residual_m,maximum_quaternion_step_rad:c.receipt.target_evaluation.max_adjacent_quaternion_step_rad});
 }
 all.push({fixture,observations:rows});
}
const report={schema:'oneirifact.r262-motion-quality/v1',status:'SOURCE_BOUND_KINEMATIC_REVIEW',activities:ids.length,fixtures:all,source_preserved:true,limitations:['Full vertex buffers are retained; region triangle selection excludes blend boundaries and is a sampled diagnostic, not a closed-solid or physical force model.','Head and chest angles witness distinct articulated motion but do not establish breathing physiology.','Strict crossing totals are triangle-pair observations, not penetration depths.','Entire body/garments, continuous contact, thumb cortical anatomy and organ mechanics remain held.']};
if(out){await mkdir(dirname(out),{recursive:true});await writeFile(out,JSON.stringify(report,null,2)+'\n');}
console.log(JSON.stringify({schema:report.schema,status:report.status,results:all.map(x=>({fixture:x.fixture,observations:x.observations.map(y=>({activity:y.id,angles:y.angles,max_error:y.maximum_target_residual_m,max_step:y.maximum_quaternion_step_rad,contact:y.contact_phases.map(p=>({phase:p.phase,regions:p.contacts.map(c=>c.region),face:[p.head_L?.crossing_pairs,p.head_R?.crossing_pairs],hand_torso:[p.hand_L_torso?.crossing_pairs,p.hand_R_torso?.crossing_pairs],thumb_torso:[p.torso_L?.crossing_pairs,p.torso_R?.crossing_pairs]}))}))}))},null,2));
