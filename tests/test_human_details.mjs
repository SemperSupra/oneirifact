import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,mergeAnatomyBindings} from '../site/motion/anatomy-motion.js';
import {compileDetailControls,mergeDetailOverrides,detailCapabilities,withIrisColors,withEyeDisplayMaterials,eyeCoverage,EYE_PARTS} from '../site/human/detail-controls.js';
import {readMotionFixture} from './motion_fixture.mjs';
const [atlasDirectory,modelDirectory,taxonomyPath]=process.argv.slice(2);assert(atlasDirectory&&modelDirectory,'Pass actual restored anatomy and motion directories.');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const hash=a=>createHash('sha256').update(a).digest('hex');
const fetchImpl=async url=>({ok:true,arrayBuffer:async()=>raw(path.join(atlasDirectory,new URL(url).pathname.split('/').at(-1)))});
const taxonomy=taxonomyPath?JSON.parse(await fs.readFile(taxonomyPath,'utf8')):null;
const references={},bindings=[],receipts=[];
const partHashes=binding=>Object.fromEntries(binding.meshes.flatMap(m=>m.parts.map(p=>{const h=createHash('sha256'),a=p.firstVertex,b=a+p.vertexCount;for(const data of [m.position.subarray(a*3,b*3),m.sourcePositions.subarray(a*3,b*3),m.normals.subarray(a*3,b*3),...m.weights.map(w=>w.subarray(a*4,b*4)),...m.joints.map(j=>j.subarray(a*4,b*4))])h.update(data);for(let i=p.firstIndex;i<p.firstIndex+p.indexCount;i++){const x=new Uint32Array([m.indices[i]-a]);h.update(x)}return [m.actorIndex+':'+p.id,h.digest('hex')]})));
for(const [dataset,file] of [['male','r245-male185flat.glb'],['female','r245-female155flat.glb']]){
  const input=await readMotionFixture(modelDirectory,file),model=new MotionModel(input),bufferHash=hash(new Uint8Array(input));model.pose('standing',0);const baseline=hash(model.vertices(0)),cap=detailCapabilities(model);
  assert.equal(cap.hands.status,'SOURCE_BONE_KINEMATIC_CONTROLS');assert.equal(cap.feet.status,'SOURCE_BONE_KINEMATIC_CONTROLS');assert.equal(cap.face.gaze,'SOURCE_COMPONENT_GAZE_REQUIRES_ANATOMICAL_BINDING');assert.match(cap.face.blink,/SOURCE_UPPER_LID_CLOSURE_UNIT/);assert.equal(cap.face.eyes.L.weighted_vertices,40);
  const fist=compileDetailControls(model,{leftHand:'fist'});assert.equal(fist.overrides.size,15);model.setPoseOverrides(fist.overrides,fist.receipt);assert.notEqual(hash(model.vertices(0)),baseline,'Actual hand skin must respond.');
  assert([...fist.overrides.keys()].every(node=>model.doc.nodes[node].name.startsWith('finger')&&model.doc.nodes[node].name.endsWith('.L')));
  // The rest-relative mask remains the chosen gesture through arbitrary source
  // clip time, rather than accumulating/reapplying another curl every frame.
  model.pose('walking',.25);const once=hash(model.vertices(0));model.pose('walking',.25);assert.equal(hash(model.vertices(0)),once);
  model.setPoseOverrides(new Map());model.pose('standing',0);assert.equal(hash(model.vertices(0)),baseline,'Clearing detail controls restores source animation byte-exactly.');assert.equal(hash(new Uint8Array(model.buffer)),bufferHash);
  const jaw=compileDetailControls(model,{jawOpenDeg:20});model.setPoseOverrides(jaw.overrides);const jawMotion=model.vertices(0);assert.notEqual(hash(jawMotion),baseline,'Actual jaw-weighted exterior must respond.');
  model.setPoseOverrides(new Map());const toes=compileDetailControls(model,{leftToeCurlDeg:20,rightToeCurlDeg:20});assert.equal(toes.overrides.size,28);model.setPoseOverrides(toes.overrides);assert.notEqual(hash(model.vertices(0)),baseline,'Actual toe-weighted exterior must respond.');model.setPoseOverrides(new Map());
  assert.throws(()=>model.setPoseOverrides(new Map([[0,[0,0,0,2]]])),/unit length/);assert.throws(()=>model.setPoseOverrides(new Map([[model.doc.nodes.length,{rotation:[0,0,0,1],mode:'add'}]])),/node/);assert.throws(()=>compileDetailControls(model,{leftHand:'unknown'}),/hand preset/);assert.throws(()=>compileDetailControls(model,{jawOpenDeg:90}),/bounded/);assert.throws(()=>compileDetailControls(model,{gazeYawDeg:10}),/Unsupported detail control/);
  const reference=await loadAnatomyReference(dataset,{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy});references[dataset]=reference;const binding=bindAnatomy(model,reference),before=partHashes(binding),colored=withIrisColors(binding,{0:{L:'blue',R:'green'}});assert.deepEqual(partHashes(colored),before,'Iris material changes must preserve every source part position, index, normal and weight.');
  const wanted=[...EYE_PARTS[dataset].iris.L,...EYE_PARTS[dataset].iris.R];assert.deepEqual(colored.receipt.appearance.changed_source_ids.map(x=>x.sourceId).sort(),wanted.sort());
  for(const m of colored.meshes){const changed=m.sourceIds.some(id=>wanted.includes(id));if(changed)assert(m.sourceIds.every(id=>wanted.includes(id)),'No sclera/cornea/pupil recoloring.');else{const original=binding.meshes.find(o=>o.sourceIds.includes(m.sourceIds[0]));assert.deepEqual(m.color,original.color)}}
  assert.throws(()=>withIrisColors(binding,{0:'red-ish'}),/iris color/);const eye=eyeCoverage(binding)[0];assert.equal(eye.roles.iris.L.status,'SOURCE_GEOMETRY_PRESENT');assert.equal(eye.roles.pupil.L.status,dataset==='male'?'NO_EXPLICIT_SOURCE_GEOMETRY':'SOURCE_GEOMETRY_PRESENT');
  const transparentEyes=withEyeDisplayMaterials(colored);assert.deepEqual(partHashes(transparentEyes),before);assert(transparentEyes.meshes.filter(m=>m.ocularRole==='cornea').every(m=>m.color[3]===.1));assert.equal(transparentEyes.receipt.eye_display.optical_simulation,'NOT_IMPLEMENTED');assert(transparentEyes.meshes.filter(m=>['retina','choroid'].includes(m.ocularRole)).every(m=>m.color[0]<.004&&m.color[3]===1),'Exact inner-eye meshes provide dark display backing without synthesized pupil geometry.');
  receipts.push({dataset,handOverrideNodes:15,toeOverrideNodes:28,jawWeightedVertices:cap.face.jaw.weighted_vertices,eyes:eye,sourceBufferUnchanged:true,clearRestoresExact:true,irisPartGeometryConserved:true});bindings.push(binding);
}
const paired=new MotionModel(await readMotionFixture(modelDirectory,'r255-wrestling-partner-takedown-v2.glb'));paired.pose(paired.animations[0].name,.4);const originalSecond=hash(paired.vertices(paired.meshes.findIndex(m=>m.skin===1)));const a=compileDetailControls(paired,{leftHand:'point'},{skinIndex:0,actorIndex:0});paired.setPoseOverrides(a.overrides);assert.equal(hash(paired.vertices(paired.meshes.findIndex(m=>m.skin===1))),originalSecond,'Changing actor A must not move actor B.');const b=compileDetailControls(paired,{rightHand:'victory'},{skinIndex:1,actorIndex:1});const merged=mergeDetailOverrides([a,b]);assert.equal(merged.overrides.size,30);assert.throws(()=>mergeDetailOverrides([a,a]),/Overlapping/);
console.log(JSON.stringify({schema:'oneirifact.human-detail-invariants/v1',status:'PASS_BOUNDED_SOURCE_DETAIL_CONTROLS',sources:receipts,pairedActorIsolation:true,quaternionValidation:true,unsupportedAmbiguousGazeRejected:true,physiologicalAndExpressionAcceptance:'NOT_CLAIMED'},null,2));
