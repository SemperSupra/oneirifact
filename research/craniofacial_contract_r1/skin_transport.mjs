/* Actual pinned human GLB: original skin triangle tracking and independent
 * LBS/barycentric oracle. Selection uses head-joint influence only, NOT
 * anatomical face segmentation or muscle/volume/contact inference.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {compileDetailControls} from '../../site/human/detail-controls.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [dataset,out]=process.argv.slice(2);
assert(['male','female'].includes(dataset)&&out);await fs.mkdir(out,{recursive:true});
const sha=b=>createHash('sha256').update(b instanceof ArrayBuffer?new Uint8Array(b):b).digest('hex');
const fixture=dataset==='male'?'r245-male185flat':'r245-female155flat';
const model=new MotionModel(await readMotionFixture('site/motion/data',fixture));
const inputSha=sha(model.buffer);
const si=model.meshes.findIndex(x=>x.skin===0&&x.count===13380);
assert(si>=0,'Frozen rigged exterior mesh identity missing');
const mesh=model.meshes[si],skin=model.skins[0];
assert(mesh.weightSets>=1&&mesh.indices?.length>0);
const head=skin.joints.map((node,i)=>({name:model.doc.nodes[node].name,i})).find(x=>x.name==='head');
assert(head,'Source head joint missing');
const point=(p,i)=>[p[i*3],p[i*3+1],p[i*3+2]];
const minus=(a,b)=>a.map((x,i)=>x-b[i]);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]*0+a[0]*b[1]-a[1]*b[0]];
const len=p=>Math.hypot(...p);
const area2=(p,ids)=>len(cross(minus(point(p,ids[1]),point(p,ids[0])),minus(point(p,ids[2]),point(p,ids[0]))));
const wHead=v=>{let w=0;for(let s=0;s<mesh.weightSets;s++)for(let k=0;k<4;k++)if(mesh.joints[s][4*v+k]===head.i)w+=mesh.weights[s][4*v+k];return w};
const candidate=[];
for(let i=0;i<mesh.indices.length;i+=3){
 const ids=Array.from(mesh.indices.subarray(i,i+3));if(new Set(ids).size<3)continue;
 if(ids.some(v=>!Number.isInteger(v)||v<0||v>=mesh.count))continue;
 const weights=ids.map(wHead),a=area2(mesh.position,ids);
 if(weights.every(w=>w>.10)&&a>1e-10)candidate.push({triangle:i/3,ids,head_min_weight:Math.min(...weights),rest_double_area_m2:a});
}
assert(candidate.length>=12,'Head-joint-influenced triangle source unavailable');
const selected=Array.from({length:12},(_,k)=>candidate[Math.floor((candidate.length-1)*k/11)]);
assert.equal(new Set(selected.map(x=>x.triangle)).size,12);
const bary=[.2,.3,.5],baryBad=[1.1,-.1,0],EPS=3e-6;
const anchor=(p,ids,weights)=>[0,1,2].map(d=>ids.reduce((sum,v,i)=>sum+weights[i]*p[v*3+d],0));
function oracle(idx){
 const [x,y,z]=point(mesh.position,idx),p=model.palettes[mesh.skin],res=[0,0,0];
 for(let s=0;s<mesh.weightSets;s++)for(let k=0;k<4;k++){
  const w=mesh.weights[s][idx*4+k];if(!w)continue;
  const j=mesh.joints[s][idx*4+k]*16;
  for(let r=0;r<3;r++)res[r]+=w*(p[j+r]*x+p[j+4+r]*y+p[j+8+r]*z+p[j+12+r]);
 }
 return res;
}
function validate(args){
 assert.equal(args.model_sha256,inputSha,'Wrong source GLB');
 assert.equal(args.skin_index,si,'Wrong mesh host');
 assert.equal(args.joint_name,'head','Wrong head source');
 assert.deepEqual(args.weights,bary,'Invalid source barycentric coordinates');
 assert(Number.isSafeInteger(args.triangle_id)&&args.triangle_id>=0&&args.triangle_id<mesh.indices.length/3);
 const expectedIds=Array.from(mesh.indices.subarray(args.triangle_id*3,args.triangle_id*3+3));
 assert.deepEqual(args.vertex_ids,expectedIds,'Triangle ID or winding corrupted');
 assert.equal(args.transform_determinant,1,'No mirror or scale');
 return true;
}
const first=selected[0],base={model_sha256:inputSha,skin_index:si,joint_name:'head',
 triangle_id:first.triangle,vertex_ids:first.ids,weights:bary,transform_determinant:1};
assert(validate(base));
const clone=x=>JSON.parse(JSON.stringify(x)),neg=[];
for(const [name,mutate] of [
 ['wrong_host',x=>x.skin_index=1],['wrong_source',x=>x.model_sha256='0'.repeat(64)],
 ['unknown_joint',x=>x.joint_name='jaw'],['invalid_barycentric',x=>x.weights=baryBad],
 ['permuted_winding',x=>x.vertex_ids=[x.vertex_ids[0],x.vertex_ids[2],x.vertex_ids[1]]],
 ['mirrored_frame',x=>x.transform_determinant=-1],
 ['other_triangle',x=>x.triangle_id=selected[1].triangle]
 ]){
 const c=clone(base);mutate(c);let outcome='REJECT';
 try{validate(c);outcome='INCORRECTLY_ACCEPTED'}catch(e){if(e.name!=='AssertionError')throw e}
 assert.equal(outcome,'REJECT',name);neg.push({control:name,decision:outcome});
}
function pose(ctl){
 model.setPoseOverrides(new Map());model.pose('standing',0);
 if(Object.keys(ctl).length){const r=compileDetailControls(model,ctl);model.setPoseOverrides(r.overrides,r.receipt)}
 model.pose('standing',0);
}
const controls=[['neutral',{}],['smile',{expression:'smile',expressionStrength:.7}],
 ['jaw20',{jawOpenDeg:20}],['pucker',{faceUnits:{LipsKiss:.65}}]];
pose({});const neutral=model.vertices(si),neutralSha=sha(neutral.buffer);
const neutralAnchor=selected.map(t=>anchor(neutral,t.ids,bary));
const rows=[];let globalMaxError=0,maxProxyError=0;
for(const [name,ctl] of controls){
 pose(ctl);const evaluated=model.vertices(si);
 assert(evaluated.every(Number.isFinite));
 const repeat=sha(model.vertices(si).buffer);assert.equal(repeat,sha(evaluated.buffer),'Nondeterministic evaluated mesh');
 for(let s=0;s<selected.length;s++){
  const t=selected[s],expected=t.ids.map(oracle);
  const individual=t.ids.map((v,k)=>len(minus(point(evaluated,v),expected[k])));
  const err=Math.max(...individual),tracked=anchor(evaluated,t.ids,bary);
  const independent=[0,1,2].map(i=>expected.reduce((sum,v,k)=>sum+bary[k]*v[i],0));
  const baryErr=len(minus(tracked,independent));
  const proxyError=len(minus(tracked,neutralAnchor[s]));
  const deformedDoubleArea=area2(evaluated,t.ids);
  assert(err<=EPS&&baryErr<=EPS,'Runtime LBS/barycentric oracle discrepancy');
  assert(deformedDoubleArea>1e-10,'Surface triangle degenerate in evaluated pose');
  globalMaxError=Math.max(globalMaxError,err,baryErr);maxProxyError=Math.max(maxProxyError,proxyError);
  rows.push({control:name,triangle:t.triangle,skin_joints_head_min_weight:t.head_min_weight,
    rest_double_area_m2:t.rest_double_area_m2,deformed_double_area_m2:deformedDoubleArea,
    skin_oracle_max_error_m:err,anchor_oracle_error_m:baryErr,
    stationary_proxy_error_m:proxyError});
 }
}
pose({});assert.equal(sha(model.vertices(si).buffer),neutralSha,'Reset changed neutral exterior');
assert.equal(sha(model.buffer),inputSha,'Frozen GLB mutated');
assert.equal(rows.length,48);assert.equal(neg.length,7);
const report={schema:'oneirifact.rdte.craniofacial-actual-surface-bridge/v1',dataset,fixture,
 source_glb_sha256:inputSha,head_joint:head.i,mesh_index:si,
 selection:'FIRST_12_EVENLY_SPACED_HEAD_INFLUENCED_TRIANGLES_NOT_SEMANTIC_FACE_REGION',
 candidate_count:candidate.length,chosen: selected.map(t=>t),
 controls:controls.map(x=>x[0]),observations:rows,negative_controls:neg,
 max_skin_or_anchor_oracle_error_m:globalMaxError,max_stationary_proxy_error_m:maxProxyError,
 source_tolerance_m:EPS,status:'PASS_SCOPED_ACTUAL_RIGGED_SURFACE_LBS_ONLY',
 holds:['No validated face/cheek semantic labels or anatomical correspondence',
 'No true soft tissue, pressure, volumetric Jacobian, attachment force or collision',
 'One publication-quality face, private identity, target-specific registration and Stable Character integration NOT TESTED']};
await fs.writeFile(out+'/receipt.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({dataset,source_glb_sha256:inputSha,candidate_count:candidate.length,triangles:selected.length,observations:rows.length,
 negatives:neg.length,max_skin_or_anchor_oracle_error_m:globalMaxError,
 max_stationary_proxy_error_m:maxProxyError,status:report.status}));
