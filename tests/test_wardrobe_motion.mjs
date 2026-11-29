// Independent shared-consumer audit. Run against the integrated site argument.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {decodeIndependentGLB,evaluateIndependentGLB} from './independent_gltf.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),site=path.resolve(process.argv[2]||path.join(root,'site')),out=path.resolve(process.argv[3]||path.join(root,'wardrobe-motion-evidence'));
await mkdir(out,{recursive:true});
const load=relative=>import(pathToFileURL(path.join(site,relative)).href),hash=x=>createHash('sha256').update(x).digest('hex'),raw=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const {MotionModel}=await load('motion/motion-runtime.js');
const {decodeParametricBasis,preset,createLifeStageHumanDesign,retargetMotionActors,serializeMotionGLB,evaluateHumanShape,verifySourceBody}=await load('human/parametric-human.js');
const {decodeLifeStageBasis}=await load('human/life-stages.js');
const {decodeWardrobeAssets,fitWardrobeAssets}=await load('human/wardrobe-geometry.js');
const {resolveWardrobeProfile}=await load('human/wardrobe-profile.js');
const {appendWardrobeToModel,wardrobeActorSkin,sourceBodyDisplayMask}=await load('human/wardrobe-motion.js');
const {loadAnatomyReference,bindAnatomy}=await load('motion/anatomy-motion.js');
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await readFile(path.join(site,'morph/data',n))])));
const basis=await decodeParametricBasis(files),lifeBasis=await decodeLifeStageBasis(await readFile(path.join(site,'human/data/life-stage-basis.bin'))),assets=await decodeWardrobeAssets(await readFile(path.join(site,'human/data/wardrobe-r260.bin')));
const records=new Map();for(const pack of ['motion-r253-v2','r255-exercise-dance-v2','r255-acrobatics-combat-v2','r255-support-events-v2']){const dir=path.join(site,'motion/data',pack),catalog=JSON.parse(await readFile(path.join(dir,'catalog.json')));for(const entry of catalog.packages)records.set(entry.id,{...entry,dir});}
const source=async id=>{const record=records.get(id),bytes=await readFile(path.join(record.dir,record.assets.model.path));return{record,bytes,model:new MotionModel(raw(bytes))};};
const identity=model=>({buffer:hash(new Uint8Array(model.buffer)),doc:hash(JSON.stringify(model.doc)),rest:hash(JSON.stringify(model.rest)),meshes:hash(JSON.stringify(model.meshes.map(m=>[hash(m.position),hash(m.indices),m.displayIndices?hash(m.displayIndices):null,...m.joints.map(hash),...m.weights.map(hash),!!m.displayHidden]))),inverse:model.skins.map(s=>hash(s.inverseBind)),animations:hash(JSON.stringify(model.animations.map(a=>a.tracks.map(t=>hash(t.values))))),overrides:JSON.stringify([...model.poseOverrides]),clock:[model.animation.name,model.time]});
const report={schema:'oneirifact.shared-wardrobe-motion-review/v1',status:'RUNNING',helper_sha256:hash(await readFile(path.join(site,'human/wardrobe-motion.js'))),cases:[],negativeControls:[],limitations:['Kinematic transport and source identity only; contacts and cloth mechanics unqualified.','Visual body/garment intersections are reviewed separately; source masks are not automatically assumed sufficient.']};
const sourceFaces=new Uint32Array(raw(files['faces.bin'])),firstQuad=[sourceFaces[0],sourceFaces[1],sourceFaces[2],sourceFaces[5]];
assert.deepEqual(sourceBodyDisplayMask(sourceFaces,firstQuad.slice(0,3)).indices,sourceFaces,'three covered vertices cannot remove one triangle of an original source quad');
const allFour=sourceBodyDisplayMask(sourceFaces,firstQuad);assert.equal(allFour.receipt.hidden_quads,1);assert.deepEqual(allFour.indices,sourceFaces.subarray(6));
report.negativeControls.push('three-of-four quad coverage leaves both original triangles visible');
const cases=[
  {id:'male-source',package:'r245-male185flat'},
  {id:'female-source',package:'r245-female155flat'},
  {id:'male-child',package:'r245-male155flat',revised:[{sex:'male',age:10,height:1.2}],activity:'squatting'},
  {id:'female-child',package:'r245-female155flat',revised:[{sex:'female',age:4,height:.92}],activity:'swimming'},
  {id:'female-toddler',package:'r245-female155flat',revised:[{sex:'female',age:1,height:.6}],activity:'walking'},
  {id:'male-older',package:'r245-male185flat',revised:[{sex:'male',age:75,height:1.68}],activity:'squatting'},
  {id:'paired-source',package:'r255-wrestling-partner-takedown-v2',activity:'wrestling'},
  {id:'paired-revised',package:'r255-wrestling-partner-takedown-v2',revised:[{sex:'male',age:10,height:1.25},{sex:'female',age:75,height:1.8}],activity:'squatting'}
];
let femaleReference;
for(const scenario of cases){
  const {record,bytes,model:original}=await source(scenario.package),originalIdentity=identity(original);let model=original;
  const designs={};if(scenario.revised){for(const [i,spec]of scenario.revised.entries())designs[i]=await createLifeStageHumanDesign(preset(spec.sex),{morphologyAgeYears:spec.age,heightM:spec.height},{basis,lifeBasis});model=(await retargetMotionActors(original,Object.entries(designs).map(([actorIndex,design])=>({actorIndex:Number(actorIndex),design})),{basis,lifeBasis})).model;}
  const animation=model.animations.find(a=>/squat/.test(a.name))||model.animations[0];model.pose(animation.name,animation.duration*.31);
  const originalAtAppend=identity(original),before=identity(model),appended=await appendWardrobeToModel(model,{actors:record.actors,designs,activity:scenario.activity||'casual',basis,lifeBasis,assets});
  assert.deepEqual(identity(model),before,'append mutated supplied model');assert.deepEqual(identity(original),originalAtAppend,'append mutated original source');if(scenario.revised)assert.deepEqual(identity(original),originalIdentity,'refit mutated original source');
  const clothed=appended.model,garments=clothed.meshes.filter(m=>m.motionRole==='SOURCE_MAPPED_WARDROBE');assert.ok(garments.length);
  assert.equal(clothed.animation.name,animation.name);assert.equal(clothed.time,animation.duration*.31);
  assert.equal(appended.receipt.actors.length,record.actors.length);assert.equal(clothed.maximumInfluences,10);
  const skins=record.actors.map((actor,i)=>wardrobeActorSkin(model,actor,i,record.actors.length));assert.equal(new Set(skins).size,record.actors.length);
  for(const [i,receipt]of appended.receipt.actors.entries()){assert.equal(receipt.skin_index,skins[i]);assert.ok(garments.some(m=>m.skin===skins[i]));assert.equal(receipt.fit.weights_truncated,false);}
  const exported=serializeMotionGLB(clothed),decoded=decodeIndependentGLB(exported),roundtrip=new MotionModel(raw(exported));assert.equal(roundtrip.maximumInfluences,10);assert.ok(decoded.doc.extras.oneirifact_wardrobe);
  assert.ok(decoded.doc.accessors.every(a=>a.count>0),'no zero-count export accessors');
  let hiddenBodyQuads=0,hiddenGarmentQuads=0;
  for(const [i,actorReceipt] of appended.receipt.actors.entries()){
    const skin=skins[i],body=clothed.meshes.find(m=>m.skin===skin&&m.motionRole!=='SOURCE_MAPPED_WARDROBE'),originalBody=model.meshes.find(m=>m.skin===skin&&m.motionRole!=='SOURCE_MAPPED_WARDROBE');
    const selection=resolveWardrobeProfile({design:actorReceipt.design,outfit:actorReceipt.selection.selected_outfit,footwear:actorReceipt.selection.selected_footwear}),shape=evaluateHumanShape(actorReceipt.design,basis,lifeBasis);
    const fit=fitWardrobeAssets(assets,{helpers:shape.helpers,jointNames:clothed.skins[skin].joints.map(n=>clothed.doc.nodes[n].name),skinIndex:skin,selection}),covered=new Set(fit.coveredBodyVertices),expected=[];
    // Independent source-quad oracle, separate from sourceBodyDisplayMask.
    for(let q=0;q<originalBody.indices.length;q+=6){const face=Array.from(originalBody.indices.subarray(q,q+6));if(![face[0],face[1],face[2],face[5]].every(v=>covered.has(v)))expected.push(...face);}
    assert.deepEqual(new Uint32Array(body.indices),new Uint32Array(originalBody.indices),'original source body indices changed');
    assert.deepEqual(Array.from(body.displayIndices),expected,'display mask differs from exact source quad oracle');
    const primitive=decoded.doc.meshes[decoded.doc.nodes[body.node].mesh].primitives.find(p=>p.extras?.oneirifact_body_visibility),visibility=primitive.extras.oneirifact_body_visibility;
    assert.deepEqual(Array.from(decoded.accessor(primitive.indices).data),expected,'export mask differs from selected draw triangles');
    assert.deepEqual(Array.from(decoded.accessor(visibility.original_indices_accessor).data),Array.from(originalBody.indices),'export cannot recover every original body triangle');
    const restoredBody=roundtrip.meshes.find(m=>m.node===body.node&&m.count===13380);assert.deepEqual(new Uint32Array(restoredBody.indices),new Uint32Array(originalBody.indices));assert.deepEqual(Array.from(restoredBody.displayIndices),expected);verifySourceBody(roundtrip,skin,basis);
    hiddenBodyQuads+=(body.indices.length-expected.length)/6;
  }
  for(const mesh of garments){
    const primitive=decoded.doc.meshes[decoded.doc.nodes[mesh.node].mesh].primitives.find(p=>p.extras?.oneirifact_wardrobe?.source_id===mesh.sourceGarmentId&&p.extras.oneirifact_wardrobe.source_component===mesh.sourceComponent);
    if(mesh.displayIndices){const v=primitive.extras.oneirifact_surface_visibility;assert.ok(v&&!primitive.extras.oneirifact_body_visibility);assert.deepEqual(Array.from(decoded.accessor(v.original_indices_accessor).data),Array.from(mesh.indices));assert.deepEqual(Array.from(decoded.accessor(primitive.indices).data),Array.from(mesh.displayIndices));hiddenGarmentQuads+=(mesh.indices.length-mesh.displayIndices.length)/6;}
    const restored=roundtrip.meshes.find(m=>m.node===mesh.node&&m.exportExtras?.oneirifact_wardrobe?.source_id===mesh.sourceGarmentId&&m.exportExtras.oneirifact_wardrobe.source_component===mesh.sourceComponent);assert.deepEqual(new Uint32Array(restored.indices),mesh.indices);if(mesh.displayIndices)assert.deepEqual(new Uint32Array(restored.displayIndices),mesh.displayIndices);
  }
  let maximum=0;for(const fraction of [.17,.53,.89]){
    const time=animation.duration*fraction;clothed.pose(animation.name,time);const independent=evaluateIndependentGLB(decoded,animation.name,time);
    for(const mesh of garments){const candidates=independent.meshes.filter(m=>m.node===mesh.node&&m.primitive.extras?.oneirifact_wardrobe?.source_id===mesh.sourceGarmentId&&m.primitive.extras.oneirifact_wardrobe.source_component===mesh.sourceComponent);assert.equal(candidates.length,1);const expected=candidates[0],actual=clothed.vertices(clothed.meshes.indexOf(mesh));assert.equal(expected.skin,mesh.skin);for(let i=0;i<actual.length;i++)maximum=Math.max(maximum,Math.abs(actual[i]-expected.points[i]));assert.equal(expected.primitive.extras.oneirifact_wardrobe.maximum_influences,mesh.exportExtras.oneirifact_wardrobe.maximum_influences);assert.ok(expected.primitive.attributes.WEIGHTS_2!==undefined);}
  }
  assert.ok(maximum<2e-5,'independent GLB evaluation differs from complete-weight runtime');assert.deepEqual(identity(model),before,'posing/exporting derived wardrobe mutated its base');
  // Reapplying starts from the retained body model, preserving current time.
  const next=await appendWardrobeToModel(clothed,{actors:record.actors,designs,activity:'swimming',outfit:'swim_covered',footwear:'barefoot',basis,lifeBasis,assets});
  assert.equal(next.model.wardrobeBaseModel,model);assert.equal(next.model.time,clothed.time);assert.equal(next.model.doc.nodes.length,model.doc.nodes.length+record.actors.length);assert.equal(next.model.meshes.filter(m=>m.motionRole==='SOURCE_MAPPED_WARDROBE').length,record.actors.length*2);
  const removed=await appendWardrobeToModel(clothed,{actors:record.actors,designs,outfit:'none',footwear:'barefoot',basis,lifeBasis,assets});assert.equal(removed.model.meshes.filter(m=>m.motionRole==='SOURCE_MAPPED_WARDROBE').length,0);for(const m of removed.model.meshes.filter(m=>m.count===13380))assert.deepEqual(new Uint32Array(m.displayIndices),new Uint32Array(m.indices),'removing garments must restore every original body face');
  if(scenario.id==='female-source'){
    const fetchImpl=async url=>({ok:true,arrayBuffer:async()=>raw(await readFile(path.join(site,'anatomy/data',new URL(url).pathname.split('/').at(-1))))});
    femaleReference=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://source.invalid/catalog.json',taxonomy:JSON.parse(await readFile(path.join(site,'human/anatomy-taxonomy.json')))});
    const bare=bindAnatomy(model,femaleReference),dressed=bindAnatomy(clothed,femaleReference);
    assert.deepEqual(dressed.receipt.target_rest_bounds,bare.receipt.target_rest_bounds);assert.deepEqual(dressed.receipt.registration_seed_matrix,bare.receipt.registration_seed_matrix);assert.deepEqual(dressed.meshes.map(m=>hash(m.position)),bare.meshes.map(m=>hash(m.position)));
    report.anatomy={source:'female HRA',structures:bare.receipt.source_node_count,bodyBoundsInvariant:true,allRegisteredPositionsInvariant:true};
  }
  if(scenario.id==='female-child')assert.throws(()=>bindAnatomy(clothed,femaleReference),/adult reference/);
  report.cases.push({id:scenario.id,actors:record.actors.length,garmentMeshes:garments.length,garmentVertices:garments.reduce((sum,m)=>sum+m.count,0),maximumIndependentExportErrorM:maximum,sourceImmutable:true,reapplicationNoAccumulation:true,skinNamespaces:skins,hiddenBodyQuads,hiddenGarmentQuads,allOriginalBodyAndGarmentIndicesRecoverable:true,bodySourceGateAfterReload:true,removingWardrobeRestoresAllBodyFaces:true,clothPhysics:'NOT_SIMULATED'});
}
const shoes=await source('r245-male155stiletto');const baseIdentity=identity(shoes.model);
const preserved=await appendWardrobeToModel(shoes.model,{actors:shoes.record.actors,activity:'stiletto_heel_break',footwear:'source',basis,assets}),replaced=await appendWardrobeToModel(preserved.model,{actors:shoes.record.actors,footwear:'sneakers',basis,assets});
assert.equal(preserved.model.meshes.filter(m=>m.displayHidden).length,0);assert.equal(replaced.model.meshes.filter(m=>m.displayHidden).length,4);assert.deepEqual(identity(shoes.model),baseIdentity);
const shoeExport=decodeIndependentGLB(serializeMotionGLB(replaced.model));for(const m of replaced.model.meshes.filter(m=>m.displayHidden))assert.equal(shoeExport.doc.nodes[m.node].mesh,undefined,'hidden source footwear exported geometry');
report.sourceFootwear={study:'male stiletto',explicitSourcePreserved:true,replacedSourceMeshes:4,hiddenSourceGeometryAbsentFromExport:true,sourceImmutable:true};
const mismatch=preset('male');mismatch.shape.common.height_m=2;await assert.rejects(()=>appendWardrobeToModel(shoes.model,{actors:shoes.record.actors,designs:{0:mismatch},basis,assets}),/does not match its actual body/);report.negativeControls.push('unapplied explicit body design rejected');
const altered=new MotionModel(raw(shoes.bytes));altered.meshes.find(m=>m.skin===0).joints[0][0]=(altered.meshes.find(m=>m.skin===0).joints[0][0]+1)%163;await assert.rejects(()=>appendWardrobeToModel(altered,{actors:shoes.record.actors,basis,assets}));report.negativeControls.push('altered source bone influence rejected');
report.status='PASS';await writeFile(path.join(out,'wardrobe-motion-review.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
