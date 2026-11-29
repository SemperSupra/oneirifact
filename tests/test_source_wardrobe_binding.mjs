// Verify actual source garments through the established removable binding API.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {decodeParametricBasis,createLifeStageHumanDesign,preset,retargetMotionActors,serializeMotionGLB,verifySourceBody} from '../site/human/parametric-human.js';
import {decodeLifeStageBasis} from '../site/human/life-stages.js';
import {decodeWardrobeAssets} from '../site/human/wardrobe-geometry.js';
import {buildWardrobeBinding,withWardrobeForExport} from '../site/human/wardrobe.js';
import {decodeIndependentGLB,evaluateIndependentGLB} from './independent_gltf.mjs';
const site=resolve(process.argv[2]||'site'),out=resolve(process.argv[3]||'source-wardrobe-binding-evidence');await mkdir(out,{recursive:true});
const hash=b=>createHash('sha256').update(b).digest('hex'),raw=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await readFile(join(site,'morph/data',n))]))),basis=await decodeParametricBasis(files),lifeBasis=await decodeLifeStageBasis(await readFile(join(site,'human/data/life-stage-basis.bin'))),assets=await decodeWardrobeAssets(await readFile(join(site,'human/data/wardrobe-r260.bin')));
const records=new Map();for(const pack of ['motion-r253-v2','r255-exercise-dance-v2','r255-acrobatics-combat-v2','r255-support-events-v2']){const dir=join(site,'motion/data',pack),catalog=JSON.parse(await readFile(join(dir,'catalog.json')));for(const record of catalog.packages)records.set(record.id,{...record,dir});}
const identity=m=>JSON.stringify({bytes:hash(new Uint8Array(m.buffer)),doc:m.doc,rest:m.rest,meshes:m.meshes.map(x=>[x.node,x.skin,hash(x.position),hash(x.indices),...x.joints.map(hash),...x.weights.map(hash),x.displayIndices?hash(x.displayIndices):null,x.displayHidden]),inverse:m.skins.map(s=>hash(s.inverseBind)),animations:m.animations.map(a=>a.tracks.map(t=>hash(t.values))),pose:[m.animation.name,m.time],worlds:m.worlds.map(w=>hash(w)),palettes:m.palettes.map(hash),detail:[...m.poseOverrides]});
const cases=[
  {id:'male-source',package:'r245-male185flat'},
  {id:'female-source',package:'r245-female155flat'},
  {id:'male-child',package:'r245-male155flat',designs:[{sex:'male',age:10,height:1.2}],activity:'squatting'},
  {id:'female-child',package:'r245-female155flat',designs:[{sex:'female',age:4,height:.92}],activity:'swimming'},
  {id:'female-toddler',package:'r245-female155flat',designs:[{sex:'female',age:1,height:.6}]},
  {id:'male-older',package:'r245-male185flat',designs:[{sex:'male',age:75,height:1.68}]},
  {id:'paired-source',package:'r255-wrestling-partner-takedown-v2'},
  {id:'paired-revised',package:'r255-wrestling-partner-takedown-v2',designs:[{sex:'male',age:10,height:1.25},{sex:'female',age:75,height:1.8}]}
];
const report={schema:'oneirifact.source-wardrobe-binding-review/v1',status:'RUNNING',cases:[],negative_controls:[],limits:['Source masks preserve the author display recipe; they do not qualify cloth collisions or footwear contacts.','Garments are separate from the body/contact/anatomy model. Fully occluded garment components are explicitly omitted from visible export.']};
for(const spec of cases){
  const record=records.get(spec.package),bytes=await readFile(join(record.dir,record.assets.model.path)),original=new MotionModel(raw(bytes));let model=original;
  const designs=[];for(const input of spec.designs||[])designs.push(await createLifeStageHumanDesign(preset(input.sex),{morphologyAgeYears:input.age,heightM:input.height},{basis,lifeBasis}));
  if(designs.length)model=(await retargetMotionActors(original,designs.map((design,actorIndex)=>({actorIndex,design})),{basis,lifeBasis})).model;
  const animation=model.animations.find(a=>/squat/.test(a.name))||model.animations[0];model.pose(animation.name,animation.duration*.37);
  const before=identity(model),originalBefore=identity(original),configs=record.actors.map((actor,i)=>({skinIndex:i,actor,...(designs[i]?{design:designs[i]}:{})}));
  const binding=await buildWardrobeBinding(model,configs,{basis,lifeBasis,assets,activity:spec.activity||'walking'});
  assert.equal(binding.receipt.provider,'PINNED_SOURCE_MHCLO');assert.equal(binding.bodyDisplayMasks.length,record.actors.length);assert.equal(identity(model),before);assert.equal(identity(original),originalBefore);assert.ok(model.meshes.every(m=>m.motionRole!=='SOURCE_MAPPED_WARDROBE'));
  const view=withWardrobeForExport(model,binding),decoded=decodeIndependentGLB(serializeMotionGLB(view)),roundtrip=new MotionModel(raw(decoded.bytes));assert.ok(decoded.doc.accessors.every(a=>a.count>0));
  assert.equal(roundtrip.maximumInfluences,10);let maskedQuads=0;
  for(const mask of binding.bodyDisplayMasks){const body=model.meshes[mask.meshIndex];assert.ok(!body.displayIndices,'binding mutated original body draw indices');const replay=roundtrip.meshes.find(m=>m.node===body.node&&m.count===13380);assert.deepEqual(new Uint32Array(replay.indices),new Uint32Array(body.indices));assert.deepEqual(new Uint32Array(replay.displayIndices),mask.indices);verifySourceBody(roundtrip,body.skin,basis);maskedQuads+=mask.receipt.hidden_quads;}
  let maxError=0,vertices=0;
  for(const fraction of [.137,.513,.883]){const time=animation.duration*fraction;model.pose(animation.name,time);const evaluated=evaluateIndependentGLB(decoded,animation.name,time);
    for(const mesh of binding.meshes){if(mesh.displayHidden)continue;const expected=evaluated.meshes.find(m=>m.primitive.extras?.id===mesh.id);assert.ok(expected);assert.equal(expected.skin,mesh.skin);const actual=MotionModel.prototype.vertices.call({...model,meshes:[mesh]},0);for(let i=0;i<actual.length;i++)maxError=Math.max(maxError,Math.abs(actual[i]-expected.points[i]));vertices+=actual.length/3;
      assert.ok(expected.primitive.attributes.WEIGHTS_2!==undefined);assert.equal(expected.primitive.extras.oneirifact_motion_role,'SOURCE_MAPPED_WARDROBE');
      if(mesh.displayIndices){const visibility=expected.primitive.extras.oneirifact_surface_visibility;assert.deepEqual(Array.from(decoded.accessor(visibility.original_indices_accessor).data),Array.from(mesh.indices));assert.deepEqual(Array.from(decoded.accessor(expected.primitive.indices).data),Array.from(mesh.displayIndices));}
    }
  }
  assert.ok(maxError<2e-5);model.pose(animation.name,animation.duration*.37);assert.equal(identity(model),before,'binding export/pose evaluation altered the body model');
  const bare=withWardrobeForExport(model,binding,{visible:false}),bareDecoded=decodeIndependentGLB(serializeMotionGLB(bare));assert.ok(bare.meshes.every(m=>m.motionRole!=='SOURCE_MAPPED_WARDROBE'));for(const body of bare.meshes.filter(m=>m.count===13380)){assert.ok(!body.displayIndices);const primitive=bareDecoded.doc.meshes[bareDecoded.doc.nodes[body.node].mesh].primitives.find(p=>bareDecoded.doc.accessors[p.attributes.POSITION].count===13380);assert.deepEqual(Array.from(bareDecoded.accessor(primitive.indices).data),Array.from(body.indices));}
  const shell=await buildWardrobeBinding(model,configs,{style:'shell'});assert.equal(shell.receipt.provider,'EXPLICIT_SOURCE_SURFACE_PREVIEW');assert.ok(shell.meshes.every(m=>m.exportExtras.schema==='oneirifact.fitted-apparel/v1'));
  const study=await buildWardrobeBinding(model,configs,{style:'source'});assert.equal(study.meshes.length,0);assert.equal(study.hiddenSourceMeshIndices.length,0);
  assert.equal(identity(model),before);report.cases.push({id:spec.id,actors:record.actors.length,sourceGarmentMeshes:binding.meshes.length,independentlyEvaluatedGarmentVertices:vertices,maximumExportErrorM:maxError,maskedSourceBodyQuads:maskedQuads,sourceBodyModelImmutable:true,completeSourceIndicesRecovered:true,visibilityRestoresCompleteBody:true,explicitShellPreviewPreserved:true});
  if(spec.id==='male-source'){
    const wrong=preset('male');wrong.shape.common.height_m=2;await assert.rejects(()=>buildWardrobeBinding(model,[{...configs[0],design:wrong}],{basis,lifeBasis,assets}),/does not match its actual body/);report.negative_controls.push('unapplied explicit shape rejected');
    await assert.rejects(()=>buildWardrobeBinding(model,[{skinIndex:0,presentation:'masculine'}],{basis,lifeBasis,assets}),/source clothing fit is unavailable/);report.negative_controls.push('presentation label does not establish source helper geometry');
  }
}
report.status='PASS';await writeFile(join(out,'source-wardrobe-binding-review.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
