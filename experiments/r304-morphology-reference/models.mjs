// Actual source-qualified lifespan/parameter variants and adult-reference internal structure replay.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {decodeParametricBasis,lifespanPreset,retargetMotionModel,evaluateHumanShape} from '../../site/human/parametric-human.js';
import {decodeLifeStageBasis,anatomyAgeCompatibility} from '../../site/human/life-stages.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {serializeAnatomyMotionGLB} from '../../site/human/anatomy-export.js';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../tests/independent_gltf.mjs';
const [siteArg,outArg,sex,head]=process.argv.slice(2);
assert(['male','female'].includes(sex));
const site=path.resolve(siteArg),out=path.resolve(outArg);await fs.mkdir(out,{recursive:true});
const sha=b=>createHash('sha256').update(b instanceof ArrayBuffer?new Uint8Array(b):b).digest('hex');
const buf=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const files={};for(const n of ['basis.bin','faces.bin','rig.json'])files[n]=await fs.readFile(path.join(site,'morph/data',n));
const basis=await decodeParametricBasis(files),rig=JSON.parse(files['rig.json'].toString('utf8')),lifeBasis=await decodeLifeStageBasis(await fs.readFile(path.join(site,'human/data/life-stage-basis.bin')));
const taxonomy=JSON.parse(await fs.readFile(path.join(site,'human/anatomy-taxonomy.json'),'utf8'));
const fetchImpl=async url=>({ok:true,arrayBuffer:async()=>buf(await fs.readFile(path.join(site,'anatomy/data',new URL(url).pathname.split('/').at(-1))))});
const atlas=await loadAnatomyReference(sex,{catalogURL:'https://source.invalid/catalog.json',fetchImpl,taxonomy});
const fixture=sex==='male'?'r245-male185flat':'r245-female155flat',raw=await readMotionFixture(path.join(site,'motion/data'),fixture),source=sha(raw);
const stages=['toddlerhood','early_childhood','middle_childhood','adolescence','early_adulthood','middle_adulthood','late_adulthood'];
const designs=[];
for(const stage of stages)designs.push({id:stage,design:await lifespanPreset(sex,stage,{basis,lifeBasis}),stage});
const early=designs.find(x=>x.id==='early_adulthood').design;
for(const [id,change] of [['mass-low',{mass_morph:.2}],['mass-high',{mass_morph:.8}],['height-high',{height_m:Math.min(2.2,early.shape.common.height_m*1.10)}],['torso-wide',{torso_width:.85}]]){
 const design=structuredClone(early);Object.assign(design.shape.common,change);designs.push({id,design,stage:'early_adulthood'});
}
const nmap=new Map(rig.bones.map((b,i)=>[b.id,i]));
const headpos=(shape,n)=>{assert(nmap.has(n),n);return Array.from(shape.heads.subarray(nmap.get(n)*3,nmap.get(n)*3+3))};
const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
function bounds(p){
 const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity],c=[0,0,0];
 for(let i=0;i<p.length;i+=3)for(let k=0;k<3;k++){const x=p[i+k];assert(Number.isFinite(x));lo[k]=Math.min(lo[k],x);hi[k]=Math.max(hi[k],x);c[k]+=x;}
 return {lo,hi,extent:hi.map((x,i)=>x-lo[i]),centroid:c.map(x=>x/(p.length/3))};
}
function torsoProxy(p,h){
 const bands=[];
 for(const f of [.55,.65,.75]){
  let count=0,xlo=Infinity,xhi=-Infinity,zlo=Infinity,zhi=-Infinity;
  for(let i=0;i<p.length;i+=3)if(Math.abs(p[i+1]-h*f)<h*.015&&Math.abs(p[i])<h*.22){
   count++;xlo=Math.min(xlo,p[i]);xhi=Math.max(xhi,p[i]);zlo=Math.min(zlo,p[i+2]);zhi=Math.max(zhi,p[i+2]);
  }
  assert(count>10);bands.push({height_fraction:f,vertices:count,central_width_m:xhi-xlo,central_depth_m:zhi-zlo});
 }
 return bands;
}
const bytes=x=>Buffer.from(x.buffer,x.byteOffset,x.byteLength);
const write=(name,x)=>fs.writeFile(path.join(out,name),JSON.stringify(x,null,2)+'\n');
// Explicit large-buffer append negative/regression witness; do not lower male atlas geometry.
const large=new Float32Array(300000).fill(.25),witness=[];for(const v of large)witness.push(v);assert.equal(witness.length,large.length);assert.equal(witness.at(-1),.25);
const records=[],organRows=[];let commonFaces=null;
const organIds=new Set(['early_adulthood','late_adulthood','mass-high','height-high']);
for(const {id,design,stage} of designs){
 const spec=evaluateHumanShape(design,basis,{lifeBasis}),age=design.shape.common.age_years,h=design.shape.common.height_m;
 assert(spec.visible.length===13380*3&&spec.heads.length===163*3);
 const neutral=bounds(spec.neutral),standing=bounds(spec.visible);assert(Math.abs(neutral.extent[1]-h)<1e-6);
 const {model}=await retargetMotionModel(new MotionModel(raw),design,{basis,lifeBasis});
 assert.equal(sha(raw),source);
 const meshIndex=model.meshes.findIndex(x=>x.skin===0&&x.count===13380&&x.motionRole!=='SOURCE_MAPPED_WARDROBE');assert(meshIndex>=0);
 const mesh=model.meshes[meshIndex],faces=Uint32Array.from(mesh.indices);
 if(!commonFaces){commonFaces=faces;await fs.writeFile(path.join(out,'faces.u32'),bytes(faces));}
 else assert.deepEqual(faces,commonFaces);
 const samples=[];
 for(const clipName of ['walking','squatting']){
  const clip=model.animations.find(a=>a.name===clipName);assert(clip,clipName);
  for(const phase of [.125,.375,.625,.875]){
   model.pose(clipName,clip.duration*phase);const p=Float32Array.from(model.vertices(meshIndex));assert(p.length===13380*3&&p.every(Number.isFinite));
   const b=bounds(p);samples.push({clip:clipName,phase,bounds:b,pose_sha256:sha(bytes(p))});
   if(clipName==='squatting'&&phase===.375)await fs.writeFile(path.join(out,id+'-squat.f32'),bytes(p));
  }
 }
 await fs.writeFile(path.join(out,id+'-neutral.f32'),bytes(spec.visible));
 const arm=dist(headpos(spec,'upperarm01.L'),headpos(spec,'lowerarm01.L')),thigh=dist(headpos(spec,'upperleg01.L'),headpos(spec,'lowerleg01.L'));
 const shoulder=dist(headpos(spec,'upperarm01.L'),headpos(spec,'upperarm01.R'));
 const rec={id,stage,age_years:age,shape:design.shape.common,exterior_vertices:13380,triangles:faces.length/3,neutral_height_m:neutral.extent[1],posed_rest_height_m:standing.extent[1],rest_bounds:standing,upper_arm_joint_center_distance_m:arm,upper_leg_joint_center_distance_m:thigh,shoulder_joint_center_distance_m:shoulder,arm_height_ratio:arm/h,thigh_height_ratio:thigh/h,shoulder_height_ratio:shoulder/h,central_torso_proxy_bands:torsoProxy(spec.neutral,h),samples,internal_status:'NOT_QUALIFIED'};
 if(age<18){
  assert.equal(anatomyAgeCompatibility(age).automaticBindingAllowed,false);
  assert.throws(()=>bindAnatomy(model,atlas,{morphologyRevision:'r304-'+id}),/available atlas is an adult reference/);
  rec.internal_status='ADULT_DONOR_REJECTED_PEDIATRIC_NOT_AVAILABLE';
 }else if(organIds.has(id)){
  const binding=bindAnatomy(model,atlas,{modelHash:source,morphologyRevision:'r304-'+id});
  assert.equal(binding.receipt.age_compatibility.status,'ADULT_REFERENCE_AGE_SPECIFIC_FIT_UNQUALIFIED');
  assert.equal(binding.receipt.registration,'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE');assert.equal(binding.receipt.tissue_mechanics,'NOT_SIMULATED');
  const ex=serializeAnatomyMotionGLB(model,binding,{visibleSystems:['cardiac','respiratory','digestive'],exteriorMode:'ghost'});
  const glb=id+'-adult-reference.glb';await fs.writeFile(path.join(out,glb),ex.bytes);
  const dec=decodeIndependentGLB(ex.bytes),nodes=dec.doc.nodes.map((n,i)=>({i,record:n.extras?.oneirifact_anatomical_structure})).filter(x=>x.record);
  assert.equal(nodes.length,ex.receipt.anatomical_structure_count);assert(nodes.length>20);
  const rest=evaluateIndependentGLB(dec,'',0,true);
  const refs=new Map(nodes.map(n=>[n.i,n.record]));
  const organs=rest.meshes.filter(m=>refs.has(m.node)).map(m=>{const r=refs.get(m.node);return {node:m.node,source_id:r.source_id,system:r.primary_system,vertices:m.points.length/3,rest:bounds(m.points),samples:[]}});
  const bynode=new Map(organs.map(r=>[r.node,r]));
  assert(organs.length===nodes.length);
  const allIds=new Set(organs.map(r=>r.source_id));assert(allIds.size===organs.length);
  for(const clipName of ['walking','squatting']){
   const anim=dec.doc.animations.find(a=>a.name===clipName);assert(anim);
   const duration=Math.max(...anim.samplers.map(s=>dec.accessor(s.input).data.at(-1)));
   for(const phase of [.125,.375,.625,.875]){
    const pose=evaluateIndependentGLB(dec,clipName,duration*phase);
    for(const m of pose.meshes)if(bynode.has(m.node)){const r=bynode.get(m.node),b=bounds(m.points);assert.equal(r.vertices,m.points.length/3);r.samples.push({clip:clipName,phase,bounds:b,centroid_displacement_m:dist(b.centroid,r.rest.centroid)});}
    // Keep actual derived organ triangle geometry for a side-by-side image, source GLB also retained.
    if(clipName==='squatting'&&phase===.375){
     const positions=[],indices=[],colors=[];let offset=0;
     for(const m of pose.meshes)if(refs.has(m.node)){
      const r=refs.get(m.node);for(const v of m.points)positions.push(v);
      const ix=dec.accessor(m.primitive.indices).data;for(const v of ix)indices.push(v+offset);
      const code={cardiac:1,respiratory:2,digestive:3}[r.primary_system]||4;for(let i=0;i<ix.length/3;i++)colors.push(code);
      offset+=m.points.length/3;
     }
     await fs.writeFile(path.join(out,id+'-organ-pos.f32'),bytes(Float32Array.from(positions)));
     await fs.writeFile(path.join(out,id+'-organ-tri.u32'),bytes(Uint32Array.from(indices)));
     await fs.writeFile(path.join(out,id+'-organ-system.u8'),bytes(Uint8Array.from(colors)));
    }
   }
  }
  assert(organs.every(r=>r.samples.length===8));
  rec.internal_status='ADULT_REFERENCE_PROXY_ONLY';rec.organ_model=glb;rec.organ_sha256=sha(ex.bytes);rec.structure_count=nodes.length;
  organRows.push({id,age,glb,glb_sha256:rec.organ_sha256,registration:binding.receipt.registration,tissue_mechanics:binding.receipt.tissue_mechanics,structures:organs});
 }else rec.internal_status='ADULT_REFERENCE_NOT_EVALUATED_THIS_VARIANT';
 records.push(rec);console.log('R304_MORPH',sex,id,age,rec.neutral_height_m,rec.internal_status);
}
const base=organRows.find(r=>r.id==='early_adulthood');assert(base);
for(const row of organRows){
 const a=new Map(base.structures.map(r=>[r.source_id,r]));
 assert.equal(a.size,row.structures.length);
 row.static_morphology_comparison=row.structures.map(r=>{const q=a.get(r.source_id);assert(q&&q.vertices===r.vertices&&q.system===r.system);return {source_id:r.source_id,system:r.system,rest_centroid_delta_m:dist(q.rest.centroid,r.rest.centroid),rest_extent_ratio:r.rest.extent.map((v,k)=>q.rest.extent[k]>1e-9?v/q.rest.extent[k]:null)}});
}
await write('receipt.json',{schema:'oneirifact.r304.morphology-reference/v1',source_commit:head,sex,source_fixture:fixture,source_sha256:source,source_unchanged:sha(raw)===source,source_basis_sha256:sha(files['basis.bin']),source_faces_sha256:sha(files['faces.bin']),records,organ_models:organRows.map(({structures,static_morphology_comparison,...r})=>({...r,structures:structures.length})),scope:'Actual authored geometry and adult proxy display; no pediatric organs, age-specific organ fit, physiological or clinical acceptance. Central torso bands and joint distances are not standardized tape landmarks; mass_morph is not kilograms.'});
await write('internal-structure-evidence.json',{organ_models:organRows,scope:'Coordinate/bounds/centroid diagnostics on actual source-indexed adult reference meshes; not physical deformation or organ volume acceptance'});
