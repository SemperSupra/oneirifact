/* Actual source identity, independent similarity/edge witnesses, morphology,
 * and inherited motion tests for the six optional female CT arm meshes.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {loadFemaleUpperLimbReference,bindFemaleUpperLimbSupplement,appendFemaleUpperLimbSupplement,FEMALE_UPPER_LIMB_SOURCE} from '../site/human/female-skeleton-supplement.js';
import {decodeParametricBasis,preset,retargetMotionModel} from '../site/human/parametric-human.js';
import {readMotionFixture} from './motion_fixture.mjs';

const site=path.resolve(process.argv[2]||'site'),out=process.argv[3]&&path.resolve(process.argv[3]);
const sha=data=>createHash('sha256').update(new Uint8Array(data.buffer||data,data.byteOffset||0,data.byteLength)).digest('hex');
const buffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const fetchImpl=async url=>{const name=new URL(url).pathname.split('/').at(-1),root=name==='female-upper-limb-source.json'?'human':'anatomy/data',b=await fs.readFile(path.join(site,root,name));return {ok:true,arrayBuffer:async()=>buffer(b)}};
const source=await loadFemaleUpperLimbReference({fetchImpl}),sourceHashes=source.parts.map(p=>[sha(p.positions),sha(p.indices)]),report={schema:'oneirifact.female-ct-upper-limb-witness/v1',status:'RUNNING',source_sha256:FEMALE_UPPER_LIMB_SOURCE.sha256,source_meshes:source.parts.length,source_vertices:source.parts.reduce((n,p)=>n+p.vertexCount,0),source_triangles:source.parts.reduce((n,p)=>n+p.indexCount/3,0),morphologies:[],negative_controls:[]};
assert.equal(source.parts.length,6);assert.deepEqual(source.parts.map(p=>p.id),FEMALE_UPPER_LIMB_SOURCE.ids);
const basis=await decodeParametricBasis(Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>[name,await fs.readFile(path.join(site,'morph/data',name))]))));
const original=new MotionModel(await readMotionFixture(path.join(site,'motion/data'),'r245-female155flat'));
const transform=(matrix,p)=>[0,1,2].map(k=>matrix[k]*p[0]+matrix[k+4]*p[1]+matrix[k+8]*p[2]+matrix[k+12]);
const distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const points=mesh=>Array.from({length:mesh.count},(_,i)=>Array.from(mesh.position.subarray(i*3,i*3+3)));
const snapshot=model=>JSON.stringify({rest:model.rest,skins:model.skins.map(s=>sha(s.inverseBind)),meshes:model.meshes.map(m=>[sha(m.position),sha(m.indices)]),clips:model.animations.map(a=>a.tracks.map(t=>sha(t.values)))});
const originalSnapshot=snapshot(original);
let firstBinding,firstModel;
for(const height of [1.45,1.7,2]){
  const design=preset('female');design.shape.common.height_m=height;design.shape.regional.shoulder=height===1.45?0:height===2?1:.5;
  // This intentionally changes appearance without changing explicit anatomy.
  design.shape.appearance_mix=height===1.7?1:0;
  design.mode='advanced';design.linked=false;design.presentation=height===1.7?'masculine':'feminine';
  const {model}=await retargetMotionModel(original,design,{basis}),before=snapshot(model),binding=bindFemaleUpperLimbSupplement(model,source,{anatomicalConfiguration:design.shape.anatomical_configuration});
  assert.equal(snapshot(model),before);assert.equal(binding.receipt.registration,'HOLD_ANATOMICAL_SURFACE_FIT');assert.equal(binding.receipt.source_node_count,6);
  const measured={height_m:height,appearance_mix:design.shape.appearance_mix,segments:[],poses:0,max_edge_ratio_relative_error:0,max_vertex_transport_error_m:0,max_endpoint_joint_residual_m:0,max_registered_endcap_mean_residual_m:0,worst_pose_endpoint:null};
  for(const segment of binding.receipt.segments){
    const m=segment.matrix,cols=[0,1,2].map(c=>[m[c*4],m[c*4+1],m[c*4+2]]),lengths=cols.map(x=>Math.hypot(...x));
    for(const length of lengths)assert.ok(Math.abs(length-segment.uniform_scale)<1e-12);
    for(let i=0;i<3;i++)for(let j=i+1;j<3;j++)assert.ok(Math.abs(cols[i].reduce((sum,x,k)=>sum+x*cols[j][k],0))<1e-12);
    const det=m[0]*(m[5]*m[10]-m[6]*m[9])-m[4]*(m[1]*m[10]-m[2]*m[9])+m[8]*(m[1]*m[6]-m[2]*m[5]);assert.ok(Math.abs(det-segment.uniform_scale**3)<1e-12,'Proper rotation, not reflection');
    assert.ok(distance(transform(m,segment.source_proximal),segment.target_start)<1e-12);assert.ok(distance(transform(m,segment.source_distal),segment.target_end)<1e-12);
    const sourceSegment=source.manifest.segments.find(s=>s.id===segment.id),endcapMeans=[];
    for(const [cap,targetPoint] of [[sourceSegment.proximal,segment.target_start],[sourceSegment.distal,segment.target_end]]){
      const vertices=[];for(const [id,indices] of Object.entries(cap.vertices_by_source_id)){const mesh=binding.meshes.find(m=>m.sourceIds[0]===id);for(const index of indices)vertices.push(Array.from(mesh.position.subarray(index*3,index*3+3)));}
      const mean=[0,1,2].map(k=>vertices.reduce((sum,p)=>sum+p[k],0)/vertices.length),error=distance(mean,targetPoint);endcapMeans.push({point:mean,source_vertices:vertices.length,residual_m:error});measured.max_registered_endcap_mean_residual_m=Math.max(measured.max_registered_endcap_mean_residual_m,error);
    }
    measured.segments.push({id:segment.id,uniform_scale:segment.uniform_scale,rest_proxy_residual_m:segment.rest_proxy_residual_m,actual_registered_endcap_means:endcapMeans});
  }
  for(const mesh of binding.meshes){
    const input=source.parts.find(p=>p.id===mesh.sourceIds[0]),segment=binding.receipt.segments.find(s=>s.source_ids.includes(input.id));assert.deepEqual(mesh.indices,input.indices);assert.deepEqual(mesh.sourcePositions,input.positions);
    assert.equal(mesh.parts[0].attachment.joint,segment.pose_joint_index);
    for(let v=0;v<mesh.count;v++){assert.deepEqual(Array.from(mesh.weights[0].subarray(v*4,v*4+4)),[1,0,0,0]);assert.equal(mesh.joints[0][v*4],segment.pose_joint_index);}
    // Each source edge must retain one uniform registered length ratio.
    for(let i=0;i<input.indices.length;i+=3)for(let k=0;k<3;k++){
      const a=input.indices[i+k],b=input.indices[i+(k+1)%3],length=distance(Array.from(input.positions.subarray(a*3,a*3+3)),Array.from(input.positions.subarray(b*3,b*3+3)));if(length<1e-6)continue;
      const registered=distance(Array.from(mesh.position.subarray(a*3,a*3+3)),Array.from(mesh.position.subarray(b*3,b*3+3))),error=Math.abs(registered/(length*segment.uniform_scale)-1);measured.max_edge_ratio_relative_error=Math.max(measured.max_edge_ratio_relative_error,error);
    }
  }
  for(const animation of model.animations)for(const fraction of [0,.25,.5,.75,1]){
    model.pose(animation.name,animation.duration*fraction);assertRigidAnatomyPose(model,binding);measured.poses++;
    for(const segment of binding.receipt.segments){
      const palette=model.palettes[0].subarray(segment.pose_joint_index*16,segment.pose_joint_index*16+16),tip=transform(palette,segment.target_end),endNode=model.skins[0].joints[segment.end_joint_index],actual=Array.from(model.worlds[endNode].subarray(12,15));
      const residual=distance(tip,actual);if(residual>measured.max_endpoint_joint_residual_m){measured.max_endpoint_joint_residual_m=residual;measured.worst_pose_endpoint={segment:segment.id,animation:animation.name,time:animation.duration*fraction,residual_m:residual};}
    }
    for(const mesh of binding.meshes){
      const attachment=mesh.parts[0].attachment,palette=model.palettes[0].subarray(attachment.joint*16,attachment.joint*16+16),restJoint=mesh.parts[0].attachment.node;
      // World * inverse-bind is evaluated independently by direct four-term
      // multiplication, including every original indexed source vertex.
      const world=model.worlds[restJoint],inverseBind=model.skins[0].inverseBind.subarray(attachment.joint*16,attachment.joint*16+16);
      for(const p of points(mesh)){const observed=transform(palette,p),expected=transform(world,transform(inverseBind,p));measured.max_vertex_transport_error_m=Math.max(measured.max_vertex_transport_error_m,distance(observed,expected));}
    }
  }
  assert.ok(measured.max_edge_ratio_relative_error<.0005,'Source shape uniformity including small display triangles');
  assert.ok(measured.max_vertex_transport_error_m<5e-7,'Independent source bone transport');
  assert.ok(measured.max_registered_endcap_mean_residual_m<2e-7,'Actual registered endcap vertices reproduce fitted rest proxies');
  model.pose('standing',0);const elbowSegment=binding.receipt.segments.find(s=>s.id==='forearm-L'),elbowNode=model.skins[0].joints[elbowSegment.pose_joint_index],beforeLeft=Array.from(model.palettes[0].subarray(elbowSegment.pose_joint_index*16,elbowSegment.pose_joint_index*16+16));
  measured.elbow_rotations=[];
  for(const degrees of [45,90,120]){const radians=degrees*Math.PI/360;model.setPoseOverrides(new Map([[elbowNode,{rotation:[Math.sin(radians),0,0,Math.cos(radians)],mode:'rest-relative'}]]));assertRigidAnatomyPose(model,binding);const palette=model.palettes[0].subarray(elbowSegment.pose_joint_index*16,elbowSegment.pose_joint_index*16+16),tip=transform(palette,elbowSegment.target_end),wrist=model.worlds[model.skins[0].joints[elbowSegment.end_joint_index]],residual=distance(tip,Array.from(wrist.subarray(12,15)));assert.ok(residual<5e-7);assert.notDeepEqual(Array.from(palette),beforeLeft);measured.elbow_rotations.push({degrees,endpoint_residual_m:residual});}
  model.setPoseOverrides(new Map());
  // Actual split-joint source rig may move the segment endpoint. Report it;
  // proximity of a fitting proxy is not an anatomical contact acceptance.
  measured.endpoint_contact_status='MEASURED_DIAGNOSTIC_NOT_ARTICULAR_ACCEPTANCE';
  model.pose('standing',0);const rebound=bindFemaleUpperLimbSupplement(model,source);for(let i=0;i<binding.meshes.length;i++)assert.deepEqual(rebound.meshes[i].position,binding.meshes[i].position,'Binding is independent of current frame');
  report.morphologies.push(measured);if(height===1.7){firstBinding=binding;firstModel=model;}
}
assert.equal(snapshot(original),originalSnapshot);assert.deepEqual(source.parts.map(p=>[sha(p.positions),sha(p.indices)]),sourceHashes);
const mutableInspection=bindFemaleUpperLimbSupplement(firstModel,source);mutableInspection.meshes[0].sourcePositions[0]+=1;mutableInspection.receipt.segments[0].source_proximal[0]+=1;mutableInspection.receipt.source_pins.sha256='edited inspection copy';
const intactSource=bindFemaleUpperLimbSupplement(firstModel,source);for(let i=0;i<firstBinding.meshes.length;i++)assert.deepEqual(intactSource.meshes[i].position,firstBinding.meshes[i].position);assert.equal(intactSource.receipt.source_pins.sha256,FEMALE_UPPER_LIMB_SOURCE.sha256);report.source_inspection_mutations='ISOLATED_FROM_VERIFIED_SOURCE_AND_FUTURE_BINDINGS';
const paired=new MotionModel(await readMotionFixture(path.join(site,'motion/data'),'r255-wrestling-partner-takedown-v2')),pairedBinding=bindFemaleUpperLimbSupplement(paired,source,{skinIndex:1,actorIndex:1}),otherPalette=paired.palettes[0].slice();
for(const mesh of pairedBinding.meshes)assert.ok(paired.doc.nodes[mesh.parts[0].attachment.node].name.startsWith('actor-b__'));
const pairedElbow=pairedBinding.receipt.segments.find(s=>s.id==='forearm-L'),pairedElbowNode=paired.skins[1].joints[pairedElbow.pose_joint_index];paired.setPoseOverrides(new Map([[pairedElbowNode,{rotation:[Math.SQRT1_2,0,0,Math.SQRT1_2],mode:'rest-relative'}]]));assert.deepEqual(paired.palettes[0],otherPalette);assertRigidAnatomyPose(paired,pairedBinding);report.paired_actor_namespace='PASS_ACTOR_B_ONLY; ACTOR_A_PALETTE_UNCHANGED';
const taxonomy=JSON.parse(await fs.readFile(path.join(site,'human/anatomy-taxonomy.json'))),atlas=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),atlasBinding=bindAnatomy(firstModel,atlas),combined=appendFemaleUpperLimbSupplement(atlasBinding,firstBinding);
assert.equal(combined.receipt.atlas_source_node_count,948);assert.equal(combined.receipt.source_node_count,954);assert.equal(combined.receipt.supplemental_sources[0].source_node_count,6);assert.equal(combined.meshes.length,atlasBinding.meshes.length+6);assert.equal(atlasBinding.receipt.source_node_count,948);assert.ok(combined.meshes.slice(0,atlasBinding.meshes.length).every((m,i)=>m===atlasBinding.meshes[i]),'Original atlas placement and source remain unchanged');
for(const [name,operation] of [
  ['wrong anatomical configuration',()=>bindFemaleUpperLimbSupplement(firstModel,source,{anatomicalConfiguration:'male_reference'})],
  ['unspecified anatomy',()=>bindFemaleUpperLimbSupplement(firstModel,source,{anatomicalConfiguration:'UNSPECIFIED'})],
  ['invalid actor skin',()=>bindFemaleUpperLimbSupplement(firstModel,source,{skinIndex:9})],
  ['unverified copied source object',()=>bindFemaleUpperLimbSupplement(firstModel,{...source})],
  ['duplicate source addition',()=>appendFemaleUpperLimbSupplement(combined,firstBinding)],
  ['corrupt source bytes',()=>loadFemaleUpperLimbReference({fetchImpl:async url=>{const response=await fetchImpl(url),raw=new Uint8Array(await response.arrayBuffer());if(String(url).endsWith('.glb'))raw[100]^=1;return {ok:true,arrayBuffer:async()=>raw.buffer}}})],
  ['corrupt manifest bytes',()=>loadFemaleUpperLimbReference({fetchImpl:async url=>{const response=await fetchImpl(url),raw=new Uint8Array(await response.arrayBuffer());if(String(url).endsWith('.json'))raw[100]^=1;return {ok:true,arrayBuffer:async()=>raw.buffer}}})],
]){await assert.rejects(async()=>operation(),undefined,name);report.negative_controls.push({name,status:'REJECTED'});}
report.source_unchanged=true;report.atlas_geometry_unchanged=true;report.no_new_binary_assets=true;report.status='PASS_SOURCE_AND_RIGID_TRANSPORT; ANATOMICAL_FIT_REMAINS_HELD';
if(out){await fs.mkdir(out,{recursive:true});await fs.writeFile(path.join(out,'female-upper-limb-qualification.json'),JSON.stringify(report,null,2)+'\n');await fs.writeFile(path.join(out,'female-upper-limb-registration.json'),JSON.stringify(firstBinding.receipt,null,2)+'\n');firstModel.pose('standing',0);const skin=firstModel.meshes.find(m=>m.skin===0);await fs.writeFile(path.join(out,'female-upper-limb-rest-geometry.json'),JSON.stringify({skin:{positions:Array.from(skin.position),indices:Array.from(skin.indices)},bones:firstBinding.meshes.map(m=>({id:m.sourceIds[0],positions:Array.from(m.position),indices:Array.from(m.indices)}))}));}
console.log(JSON.stringify(report,null,2));
