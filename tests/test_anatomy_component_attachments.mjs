import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {ANATOMY_COMPONENT_ATTACHMENTS} from '../site/human/anatomy-component-map.js';
import {readMotionFixture} from './motion_fixture.mjs';

const [directory,modelDirectory,taxonomyPath]=process.argv.slice(2);assert(directory&&modelDirectory&&taxonomyPath);
const taxonomy=JSON.parse(await fs.readFile(taxonomyPath)),fetchImpl=async url=>{const b=await fs.readFile(path.join(directory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
const reference=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),model=new MotionModel(await readMotionFixture(modelDirectory,'r245-female155flat')),binding=bindAnatomy(model,reference),parts=new Map(binding.meshes.flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}])));
assert.equal(parts.size,948);let reviewed=0,held=0,seamPoints=0,worst=0;
for(const [id,rule] of Object.entries(ANATOMY_COMPONENT_ATTACHMENTS.female)){
  const {mesh,part}=parts.get(id),seen=new Set(),triangles=new Set();assert.equal(part.componentAttachments.length,5);
  for(const c of part.componentAttachments){
    const source=reference.layers.flatMap(layer=>layer.parts.map(sourcePart=>({layer,part:sourcePart}))).find(row=>row.part.id===id),coordinates=Float64Array.from(c.localVertexIndices.flatMap(v=>Array.from(source.layer.positions.subarray((source.part.firstVertex+v)*3,(source.part.firstVertex+v)*3+3)))),indices=Uint32Array.from(c.localTriangleIndices.flatMap(t=>Array.from(source.layer.indices.subarray(source.part.firstIndex+t*3,source.part.firstIndex+t*3+3),v=>v-source.part.firstVertex)));
    assert.equal(createHash('sha256').update(coordinates).digest('hex'),c.sourceVerticesSha256);assert.equal(createHash('sha256').update(indices).digest('hex'),c.sourceIndicesSha256);assert.equal(c.sourceDigestVerification,'VERIFIED_AT_REFERENCE_LOAD');
    for(const v of c.localVertexIndices){assert(!seen.has(v));seen.add(v);assert.equal(mesh.joints[0][(part.firstVertex+v)*4],c.joint)}
    for(const t of c.localTriangleIndices){assert(!triangles.has(t));triangles.add(t)}
    if(rule.components[c.componentIndex].joint){reviewed++;assert.equal(c.method,'EXACT_SOURCE_COMPONENT_TO_REVIEWED_BONE_HOST')}
    else{held++;assert.equal(c.method,'UNMATCHED_COMPONENT_DOMINANT_PROXY_HOLD');assert.equal(c.joint,part.attachment.joint)}
  }
  assert.equal(seen.size,part.vertexCount);assert.equal(triangles.size,part.indexCount/3);
}
assert.equal(reviewed,6);assert.equal(held,4);
assert.equal(binding.receipt.component_host_review.reviewed_host_components,6);assert.equal(binding.receipt.component_host_review.unmatched_proxy_hold_components,4);
const posed=(mesh,part,localVertex)=>{const v=part.firstVertex+localVertex,a=mesh.joints[0][v*4]*16,m=model.palettes[mesh.skin],p=mesh.position;return [0,1,2].map(k=>m[a+k]*p[v*3]+m[a+k+4]*p[v*3+1]+m[a+k+8]*p[v*3+2]+m[a+k+12])};
for(const clip of ['walking','squatting','sitting','brushing_teeth'])for(const fraction of [0,.25,.5,.75]){
  const animation=model.animations.find(a=>a.name===clip);model.pose(clip,animation.duration*fraction);assertRigidAnatomyPose(model,binding);
  for(const [id,rule] of Object.entries(ANATOMY_COMPONENT_ATTACHMENTS.female))for(const c of rule.components)if(c.joint)for(const seam of c.sourceSeamWitnesses){
    const a=parts.get(id),b=parts.get(seam.source_id);
    for(const match of seam.matches){const ap=posed(a.mesh,a.part,match.component_local_vertex),bp=posed(b.mesh,b.part,match.host_local_vertex),distance=Math.hypot(...ap.map((v,i)=>v-bp[i]));worst=Math.max(worst,distance);assert(distance<1e-12,'Witnessed cartilage/femoral surface seam must stay coincident');seamPoints++}
  }
}
// An original source-geometry witness is mandatory, not a nearest-point guess.
const changed={...reference,layers:reference.layers.map(layer=>({...layer,parts:layer.parts.map(part=>part.id==='hra_0311_VH_F_articular_cartilage_of_knee_L'?{...part,sourceGeometrySha256:'0'.repeat(64)}:part)}))};
assert.throws(()=>bindAnatomy(model,changed),/component geometry identity differs/);
console.log(JSON.stringify({status:'PASS_EXACT_SOURCE_COMPONENT_ATTACHMENTS',source_ids_retained:948,reviewed_components:reviewed,unmatched_components_retained_with_explicit_hold:held,source_components_with_verified_vertex_and_index_digests:reviewed+held,witnessed_point_pose_observations:seamPoints,maximum_source_witness_separation_m:worst,original_source_vertex_and_triangle_ownership_preserved:true,anatomical_pivot_and_cartilage_mechanics:'UNQUALIFIED'},null,2));
