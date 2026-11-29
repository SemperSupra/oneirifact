// R275: actual adult-reference anatomy motion replay, deliberately NOT age-specific organs.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {decodeParametricBasis,lifespanPreset,retargetMotionModel} from '../../site/human/parametric-human.js';
import {decodeLifeStageBasis,anatomyAgeCompatibility} from '../../site/human/life-stages.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {serializeAnatomyMotionGLB} from '../../site/human/anatomy-export.js';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../tests/independent_gltf.mjs';
const [siteArg,outArg,cell]=process.argv.slice(2);
assert(siteArg&&outArg&&['male-adult','female-adult','under18-guard'].includes(cell));
const site=path.resolve(siteArg),out=path.resolve(outArg);await fs.mkdir(out,{recursive:true});
const sha=b=>createHash('sha256').update(b instanceof ArrayBuffer?new Uint8Array(b):b).digest('hex');
const buf=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const files={};for(const n of ['basis.bin','faces.bin','rig.json'])files[n]=await fs.readFile(path.join(site,'morph/data',n));
const basis=await decodeParametricBasis(files);
const lifeBasis=await decodeLifeStageBasis(await fs.readFile(path.join(site,'human/data/life-stage-basis.bin')));
const taxonomy=JSON.parse(await fs.readFile(path.join(site,'human/anatomy-taxonomy.json'),'utf8'));
const fetchImpl=async url=>{
 const name=new URL(url).pathname.split('/').at(-1);
 return {ok:true,arrayBuffer:async()=>buf(await fs.readFile(path.join(site,'anatomy/data',name)))};
};
const refs={};
async function atlas(sex){return refs[sex]??=await loadAnatomyReference(sex,{catalogURL:'https://source.invalid/catalog.json',fetchImpl,taxonomy})}
const fixture=sex=>'r245-'+sex+(sex==='male'?'185':'155')+'flat';
const report={schema:'oneirifact.r275.age-anatomy-motion/v1',cell,adult_atlas_origin:'PINNED_ORIGINAL_PUBLIC_REFERENCE',age_specific_internal:'NOT_AVAILABLE',tissue_mechanics:'NOT_SIMULATED',reps:[],limits:['Adult donor anatomy is not biologically age-fitted for 25 or 75 years.','Proxy-cage rigid/axial animation is not pressure, mass, organ sliding, or tissue simulation.','A source retarget is not an age-appropriate movement model.','Automatic adult donor binding is forbidden for under-18 morphology.']};
if(cell==='under18-guard'){
 for(const sex of ['male','female']){
  const reference=await atlas(sex),raw=await readMotionFixture(path.join(site,'motion/data'),fixture(sex));
  for(const stage of ['early_childhood','middle_childhood','adolescence']){
   const design=await lifespanPreset(sex,stage,{basis,lifeBasis}),age=design.shape.common.age_years;
   assert(age<18,'unexpected source stage');
   const {model}=await retargetMotionModel(new MotionModel(raw),design,{basis,lifeBasis});
   const compatibility=anatomyAgeCompatibility(age);
   assert.equal(compatibility.automaticBindingAllowed,false);
   assert.equal(compatibility.referenceDisplayAllowed,false);
   assert.throws(()=>bindAnatomy(model,reference,{morphologyRevision:'r275-'+stage}),/available atlas is an adult reference/);
   const clip=model.animations.find(a=>a.name==='walking');assert(clip);
   for(const phase of [0,.33,.67,1]){model.pose(clip.name,clip.duration*phase);assert(model.vertices(0).slice(0,120).every(Number.isFinite));}
   report.reps.push({sex,stage,morphology_age_years:age,exterior_source_replay_phases:4,original_motion_sha256:sha(raw),adult_atlas_automatic_binding:'REJECTED',pediatric_organ_geometry:'NOT_AVAILABLE'});
  }
 }
}else{
 const sex=cell.split('-')[0],reference=await atlas(sex),original=await readMotionFixture(path.join(site,'motion/data'),fixture(sex));
 for(const stage of ['early_adulthood','late_adulthood']){
  const design=await lifespanPreset(sex,stage,{basis,lifeBasis}),age=design.shape.common.age_years;
  assert(age>=18);
  const {model}=await retargetMotionModel(new MotionModel(original),design,{basis,lifeBasis});
  const binding=bindAnatomy(model,reference,{modelHash:sha(original),morphologyRevision:'r275-'+stage});
  assert.equal(binding.receipt.source_node_count,sex==='male'?2234:948);
  assert.equal(binding.receipt.age_compatibility.status,'ADULT_REFERENCE_AGE_SPECIFIC_FIT_UNQUALIFIED');
  assert.equal(binding.receipt.registration,'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE');
  assert.equal(binding.receipt.tissue_mechanics,'NOT_SIMULATED');
  const exported=serializeAnatomyMotionGLB(model,binding,{visibleSystems:['cardiac','respiratory','digestive'],exteriorMode:'ghost'});
  assert(exported.receipt.anatomical_structure_count>20);
  const name=sex+'-'+stage+'-adult-reference-organs.glb';
  await fs.writeFile(path.join(out,name),exported.bytes);
  const decoded=decodeIndependentGLB(exported.bytes),nodes=decoded.doc.nodes.map((n,i)=>({i,record:n.extras?.oneirifact_anatomical_structure})).filter(x=>x.record);
  assert.equal(nodes.length,exported.receipt.anatomical_structure_count);
  const inspected=nodes.find(x=>x.record.primary_system==='cardiac')||nodes[0];assert(inspected);
  const samples=[];
  for(const clipName of ['walking','sitting']){
   const clip=model.animations.find(a=>a.name===clipName);assert(clip);
   for(const fraction of [0,.33,.67,1]){
    const posed=evaluateIndependentGLB(decoded,clipName,clip.duration*fraction);
    const mesh=posed.meshes.find(x=>x.node===inspected.i);assert(mesh&&mesh.points.length>3);
    const first=[mesh.points[0],mesh.points[1],mesh.points[2]];assert(first.every(Number.isFinite));
    samples.push({clip:clipName,fraction,time_s:clip.duration*fraction,source_id:inspected.record.source_id,first_vertex_m:first});
   }
  }
  report.reps.push({sex,stage,morphology_age_years:age,original_motion_sha256:sha(original),original_adult_atlas_nodes:binding.receipt.source_node_count,exported_selected_structures:exported.receipt.anatomical_structure_count,exported_glb:name,glb_bytes:exported.bytes.length,glb_sha256:sha(exported.bytes),independently_replayed_poses:samples.length,scope:'ADULT_REFERENCE_DISPLAY_ANIMATED_NOT_AGE_SPECIFIC_ORGANS',samples});
 }
}
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log('R275_SOURCE_AGE_ORGAN_REPS_PASS',JSON.stringify({cell,reps:report.reps.map(r=>({sex:r.sex,stage:r.stage,age:r.morphology_age_years,organ_parts:r.exported_selected_structures||0,poses:r.independently_replayed_poses||r.exterior_source_replay_phases})),pediatric_organs:false,physiology:false}));
