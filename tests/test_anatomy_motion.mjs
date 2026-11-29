/* Actual-asset invariants for the separately derived anatomical motion adapter.
 * Usage: node tests/test_anatomy_motion.mjs ANATOMY_DATA_DIR MOTION_MODEL_DIR [TAXONOMY_JSON]
 * No anatomy/physiology acceptance follows from these transport checks.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel,IDENTITY,multiply} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,parseReferenceGLB,inverseMatrix,mergeAnatomyBindings,regroupReference,assertRigidAnatomyPose,assertAnatomySkinningLayout} from '../site/motion/anatomy-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';

const [atlasDirectory,modelDirectory,taxonomyPath]=process.argv.slice(2);
assert(atlasDirectory&&modelDirectory,'Pass actual restored anatomy and motion directories.');
const hash=a=>createHash('sha256').update(a).digest('hex');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const fetchImpl=async url=>{const data=await raw(path.join(atlasDirectory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>data}};
const taxonomy=taxonomyPath?JSON.parse(await fs.readFile(taxonomyPath,'utf8')):null;
const references={},results=[];
await assert.rejects(()=>loadAnatomyReference('unknown',{fetchImpl}),/supported anatomical source/);
assert.throws(()=>inverseMatrix(new Float64Array(16)),/Singular/);
assert.throws(()=>parseReferenceGLB(new ArrayBuffer(28)),/Invalid reference GLB/);

function streamSource(model){return model.meshes.map(m=>[hash(m.position),hash(m.indices),...m.weights.map(hash),...m.joints.map(hash)])}
function cornerHashes(reference){const result={};for(const layer of reference.layers)for(const p of layer.parts){const h=createHash('sha256');for(let i=p.firstIndex;i<p.firstIndex+p.indexCount;i++){const v=layer.indices[i]*3;h.update(Buffer.from(layer.positions.buffer,layer.positions.byteOffset+v*8,24))}result[p.id]=h.digest('hex')}return result}
for(const [dataset,file] of [['male','r245-male185flat.glb'],['female','r245-female155flat.glb']]){
  const source=await readMotionFixture(modelDirectory,file),model=new MotionModel(source),before=streamSource(model),reference=await loadAnatomyReference(dataset,{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy});references[dataset]=reference;
  const original=taxonomy?await loadAnatomyReference(dataset,{fetchImpl,catalogURL:'http://localhost/catalog.json'}):reference;
  assert.deepEqual(cornerHashes(reference),cornerHashes(original),'Taxonomy must preserve every ordered source triangle corner.');
  const binding=bindAnatomy(model,reference,{modelHash:hash(new Uint8Array(source)),morphologyRevision:file});
  assert.deepEqual(streamSource(model),before,'Source mesh, index and influence arrays are immutable.');
  assert.equal(binding.receipt.source_node_count,dataset==='male'?2234:948);
  assert.equal(new Set(binding.meshes.flatMap(m=>m.parts.map(p=>p.id))).size,binding.receipt.source_node_count);
  assert.equal(binding.meshes.reduce((n,m)=>n+m.count,0),reference.layers.reduce((n,m)=>n+m.count,0));
  assert.equal(binding.receipt.tissue_mechanics,'NOT_SIMULATED');
  assert.equal(binding.receipt.registration,'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE');
  assert.equal(binding.receipt.pose_method,dataset==='female'?'MIXED_RIGID_AND_REVIEWED_CONTINUOUS_KINEMATICS':'RIGID_REFERENCE_STRUCTURE_ASSEMBLY');
  assertAnatomySkinningLayout(model,binding);
  const bindPositionHash=createHash('sha256');for(const {mesh,part} of binding.meshes.flatMap(mesh=>mesh.parts.map(part=>({mesh,part}))).sort((a,b)=>a.part.id.localeCompare(b.part.id))){bindPositionHash.update(part.id);bindPositionHash.update(mesh.position.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3))}
  assert.equal(bindPositionHash.digest('hex'),{male:'a85c5d996e42aa14051b932ba6c64d168284b03df60091f891e3195631afefee',female:'b428508245efba16e135cd602789916ea0775ce07270f4c6d4234a6bb38eef7b'}[dataset],'V2 pose correction must retain every V1 registered bind position.');
  for(const mesh of binding.meshes)for(const part of mesh.parts){if(part.skinningMode==='REVIEWED_AXIAL_LBS')continue;const expected=new Int32Array(part.vertexCount).fill(part.attachment.joint);for(const c of part.componentAttachments||[])for(const v of c.localVertexIndices)expected[v]=c.joint;for(let v=part.firstVertex;v<part.firstVertex+part.vertexCount;v++){assert.deepEqual(Array.from(mesh.weights[0].subarray(v*4,v*4+4)),[1,0,0,0]);assert.equal(mesh.joints[0][v*4],expected[v-part.firstVertex])}}
  assert(binding.meshes.some(mesh=>mesh.referenceShell&&mesh.motionRole==='RIGID_REFERENCE_SHELL_NOT_ARTICULATED_BODY'));
  assertRigidAnatomyPose(model,binding);const palette=model.palettes[0],slot=binding.meshes[0].parts[0].attachment.joint*16,saved=palette.slice(slot,slot+16);for(let k=0;k<3;k++)palette[slot+k]*=1.1;assert.throws(()=>assertRigidAnatomyPose(model,binding),/Nonrigid source joint palette/);palette.set(saved,slot);assertRigidAnatomyPose(model,binding);
  if(taxonomy){const inventory=JSON.parse(await fs.readFile(path.join(atlasDirectory,dataset+'-inventory.json'),'utf8')),names=new Map(inventory.map(row=>[row.id,row.names]));for(const mesh of binding.meshes)for(const part of mesh.parts)assert.deepEqual(part.names,names.get(part.id),'Every bound part must preserve exact source inventory names, including uncorrected entries.');}
  // A taxonomy correction or filter label is not an anatomical deformation.
  // Relabel every layer across axial/limb-oriented categories; its exact source
  // points must receive identical registration and identical derived weights.
  const relabeled=bindAnatomy(model,{...reference,layers:reference.layers.map((l,i)=>({...l,system:i%2?'cardiac':'muscular'}))});
  assert.deepEqual(relabeled.meshes.map(m=>hash(m.position)),binding.meshes.map(m=>hash(m.position)),'System labels must never influence the coordinate field.');
  assert.deepEqual(relabeled.meshes.map(m=>hash(m.weights[0])),binding.meshes.map(m=>hash(m.weights[0])),'System labels must never influence pose weights.');
  assert.deepEqual(relabeled.meshes.map(m=>hash(m.joints[0])),binding.meshes.map(m=>hash(m.joints[0])));
  if(taxonomy){const altered=structuredClone(taxonomy),entry=Object.values(altered.datasets[dataset].corrections)[0];entry.identity='UNRELATED_STRUCTURE';const inventory=JSON.parse(await fs.readFile(path.join(atlasDirectory,dataset+'-inventory.json'),'utf8'));assert.throws(()=>regroupReference(original,altered,inventory),/source identity differs/)}
  for(const mesh of binding.meshes){
    assert(mesh.position.every(Number.isFinite)&&mesh.normals.every(Number.isFinite));
    for(let i=0;i<mesh.count;i++){let sum=0;for(let k=0;k<4;k++){const j=mesh.joints[0][i*4+k],w=mesh.weights[0][i*4+k];assert(j>=0&&j<model.skins[0].joints.length&&w>=0);sum+=w}assert(Math.abs(sum-1)<2e-7)}
  }
  // Rebinding after a different current pose must be byte-identical. The first
  // clip at t=0 is often not the source rest pose, so it cannot be our oracle.
  const animation=model.animations.at(-1);model.pose(animation.name,animation.duration*.731);
  const rebound=bindAnatomy(model,reference,{modelHash:hash(new Uint8Array(source)),morphologyRevision:file});
  assert.deepEqual(rebound.meshes.map(m=>hash(m.position)),binding.meshes.map(m=>hash(m.position)));
  assert.deepEqual(rebound.meshes.map(m=>hash(m.weights[0])),binding.meshes.map(m=>hash(m.weights[0])));
  // Each actual source inverse bind must have a finite inverse and identity
  // round trip; malformed actor binds fail rather than substitute another actor.
  let worst=0;for(let i=0;i<model.skins[0].joints.length;i++){const m=model.skins[0].inverseBind.subarray(i*16,i*16+16),r=multiply(inverseMatrix(m),m);for(let k=0;k<16;k++)worst=Math.max(worst,Math.abs(r[k]-IDENTITY[k]))}assert(worst<1e-10);
  assert.throws(()=>bindAnatomy(model,reference,{skinIndex:99}),/admitted skeletal adapter/);
  results.push({dataset,file,sourceNodes:binding.receipt.source_node_count,displayVertices:binding.meshes.reduce((n,m)=>n+m.count,0),draws:binding.meshes.length,sourceInverseBindRoundTrip:worst,restIndependent:true,sourceImmutable:true,sourceCornerConservation:true,categoryIndependentCoordinateField:true,registration:binding.receipt.registration,tissueMechanics:binding.receipt.tissue_mechanics});
}

// Paired scenes contain repeated bone names. Each derived atlas must resolve
// indices only in its own source skin namespace.
const paired=new MotionModel(await readMotionFixture(modelDirectory,'r255-wrestling-partner-takedown-v2.glb')),pairBefore=streamSource(paired);
const male=bindAnatomy(paired,references.male,{skinIndex:0,actorIndex:0}),female=bindAnatomy(paired,references.female,{skinIndex:1,actorIndex:1}),both=mergeAnatomyBindings([male,female]);
assert(both.meshes.filter(m=>m.actorIndex===0).every(m=>m.skin===0));assert(both.meshes.filter(m=>m.actorIndex===1).every(m=>m.skin===1));assert.equal(both.receipt.source_node_count,3182);assert.deepEqual(streamSource(paired),pairBefore);
assert.notDeepEqual(male.receipt.target_rest_bounds,female.receipt.target_rest_bounds,'Distinct actor morphologies retain distinct bindings.');
console.log(JSON.stringify({schema:'oneirifact.anatomy-motion-invariants/v1',status:'PASS_BOUNDED_DERIVED_TRANSPORT_INVARIANTS',sources:results,paired:{actors:2,sourceNodes:3182,sourceImmutable:true,skinNamespacesDistinct:true},negativeCases:taxonomy?7:5,physiologicalAcceptance:'NOT_TESTED_NOT_CLAIMED'},null,2));
