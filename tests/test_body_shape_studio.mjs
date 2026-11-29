import assert from 'node:assert/strict';
import {setBodyClothingVisible,captureBodyCamera,restoreBodyCamera,CLOTHING_VISIBILITY_KEY,STUDIO_SOURCE,makeStudioRestPose,createStudioViewerModel,studioFrameCamera} from '../site/human/body-shape-studio.js';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {decodeParametricBasis,preset,createLifeStageHumanDesign,evaluateHumanShape,retargetMotionModel,serializeMotionGLB,verifySourceBody} from '../site/human/parametric-human.js';
import {decodeLifeStageBasis,LIFE_STAGES} from '../site/human/life-stages.js';
import {decodeWardrobeAssets} from '../site/human/wardrobe-geometry.js';
import {buildWardrobeBinding,withWardrobeForExport} from '../site/human/wardrobe.js';
import {decodeIndependentGLB,evaluateIndependentGLB} from './independent_gltf.mjs';

function material(color,mode='OPAQUE'){
  return {mode,calls:0,pbrMetallicRoughness:{baseColorFactor:color.slice(),setBaseColorFactor(value){this.baseColorFactor=value.slice();}},
    getAlphaMode(){return this.mode;},setAlphaMode(value){this.mode=value;this.calls++;}};
}
const body=material([.6,.7,.8,1]),shirt=material([.2,.3,.4,1]),sheer=material([.1,.2,.3,.4],'BLEND');
const view={src:'exact-source',loaded:true,model:{materials:[body,shirt,sheer]},positions:new Float32Array([0,1,2,3,4,5]),
  getCameraOrbit:()=>({theta:.7,phi:1.3,radius:2.8}),getCameraTarget:()=>({x:.1,y:.9,z:-.2}),getFieldOfView:()=>32,
  updateComplete:Promise.resolve(),jumpCameraToGoal(){this.cameraRestored=true;}};
const originalPositions=Array.from(view.positions),camera=captureBodyCamera(view);
for(let i=0;i<3;i++){
  assert(setBodyClothingVisible(view,false));assert.equal(shirt.mode,'BLEND');assert.equal(shirt.pbrMetallicRoughness.baseColorFactor[3],0);assert.equal(sheer.pbrMetallicRoughness.baseColorFactor[3],0);
  assert(setBodyClothingVisible(view,true));assert.equal(shirt.mode,'OPAQUE');assert.deepEqual(shirt.pbrMetallicRoughness.baseColorFactor,[.2,.3,.4,1]);assert.equal(sheer.mode,'BLEND');assert.deepEqual(sheer.pbrMetallicRoughness.baseColorFactor,[.1,.2,.3,.4]);
}
assert.equal(body.calls,0);assert.deepEqual(body.pbrMetallicRoughness.baseColorFactor,[.6,.7,.8,1]);assert.equal(view.src,'exact-source');assert.deepEqual(Array.from(view.positions),originalPositions);assert.deepEqual(captureBodyCamera(view),camera);
assert.equal(setBodyClothingVisible({model:{materials:[body]}},false),false);assert.equal(setBodyClothingVisible({},true),false);assert.throws(()=>setBodyClothingVisible(view,0),/explicit/);
await restoreBodyCamera(view,camera);assert.equal(view.cameraOrbit,'0.7rad 1.3rad 2.8m');assert.equal(view.cameraTarget,'0.1m 0.9m -0.2m');assert.equal(view.fieldOfView,'32deg');assert(view.cameraRestored);
assert.equal(captureBodyCamera({...view,loaded:false}),null);assert.equal(captureBodyCamera({...view,getFieldOfView:()=>NaN}),null);assert.equal(CLOTHING_VISIBILITY_KEY,'oneirifact-clothing-visible');
console.log('BODY_SHAPE_CLOTHING_AND_CAMERA_PASS');

// A coverage material reveals exactly the previously masked body triangles;
// the original complete body material remains opaque throughout the toggle.
const coverage=material([.6,.7,.8,1]),garment=material([.1,.2,.3,1]);
const partitionView={model:{materials:[body,coverage,garment]}};
const roles={coverage:[1],garments:[2]};
setBodyClothingVisible(partitionView,true,roles);assert.equal(coverage.pbrMetallicRoughness.baseColorFactor[3],0);assert.equal(garment.pbrMetallicRoughness.baseColorFactor[3],1);
setBodyClothingVisible(partitionView,false,roles);assert.equal(coverage.pbrMetallicRoughness.baseColorFactor[3],1);assert.equal(garment.pbrMetallicRoughness.baseColorFactor[3],0);assert.equal(body.calls,0);

const site=path.resolve(process.argv[2]||'site'),out=path.resolve(process.argv[3]||process.env.RUNNER_TEMP||'/tmp/oneirifact-current-body-studio');
await mkdir(out,{recursive:true});
const buffer=x=>x.buffer.slice(x.byteOffset,x.byteOffset+x.byteLength),hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const difference=(a,b)=>{assert.equal(a.length,b.length);let maximum=0;for(let i=0;i<a.length;i++){assert(Number.isFinite(a[i])&&Number.isFinite(b[i]));maximum=Math.max(maximum,Math.abs(a[i]-b[i]));}return maximum;};
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>[name,await readFile(path.join(site,'morph/data',name))])));
const basis=await decodeParametricBasis(files),lifeBasis=await decodeLifeStageBasis(await readFile(path.join(site,'human/data/life-stage-basis.bin'))),assets=await decodeWardrobeAssets(await readFile(path.join(site,'human/data/wardrobe-r260.bin')));
const raw=await readFile(path.resolve(site,'human',STUDIO_SOURCE.path));assert.equal(raw.length,STUDIO_SOURCE.bytes);assert.equal(hash(raw),STUDIO_SOURCE.sha256);
const source=new MotionModel(buffer(raw)),sourceState={bytes:hash(source.buffer),positions:source.meshes.map(x=>hash(x.position)),indices:source.meshes.map(x=>hash(x.indices)),rest:JSON.stringify(source.rest),tracks:JSON.stringify(source.animations.map(a=>a.tracks.map(t=>hash(t.values))))};
const report={schema:'oneirifact.body-shape-source-wardrobe/v1',status:'RUNNING',cases:[],negative_controls:[],source:STUDIO_SOURCE};
let lastModel,lastBinding;
for(const sex of ['female','male'])for(const stage of LIFE_STAGES.filter(x=>x.sourceSupported!==false)){
  const design=await createLifeStageHumanDesign(preset(sex),{stage:stage.id},{basis,lifeBasis});design.shape.common.spine_flexion_deg=sex==='female'?13:-7;
  const shape=evaluateHumanShape(design,basis,{lifeBasis}),{model}=await retargetMotionModel(source,design,{basis,lifeBasis});
  makeStudioRestPose(model);assert.equal(model.meshes.length,1);assert.equal(model.skins[0].joints.length,163);assert.equal(model.maximumInfluences,9);assert.equal(model.animations[0].duration,0);
  const canonicalBody=model.meshes[0],before={position:hash(canonicalBody.position),indices:hash(canonicalBody.indices),joints:canonicalBody.joints.map(hash),weights:canonicalBody.weights.map(hash),binds:hash(model.skins[0].inverseBind),rest:JSON.stringify(model.rest)};
  const binding=await buildWardrobeBinding(model,[{skinIndex:0,design,actor:STUDIO_SOURCE.actor}],{activity:'standing',style:'everyday',basis,lifeBasis,assets});
  assert(binding.meshes.length>0);assert(binding.meshes.every(m=>m.motionRole==='SOURCE_MAPPED_WARDROBE'));
  const preview=createStudioViewerModel(model,binding),display=preview.model.meshes[0],covered=preview.roles.coverage.map(i=>preview.model.meshes[i]);
  const frame=studioFrameCamera(preview.model,768,680),tangent=Math.tan(frame.fov*Math.PI/360);let clipMaximum=0;for(const part of preview.model.meshes)for(let v=0;v<part.position.length;v+=3){const depth=frame.orbit[2]-(part.position[v+2]-frame.target[2]);assert(depth>0);clipMaximum=Math.max(clipMaximum,Math.abs((part.position[v]-frame.target[0])/(depth*tangent*768/680)),Math.abs((part.position[v+1]-frame.target[1])/(depth*tangent)));}assert(clipMaximum<1);
  assert.equal(covered.length,1);assert(preview.receipt.covered_body_triangles>0);assert.equal(preview.receipt.visible_body_triangles+preview.receipt.covered_body_triangles,26756);
  const sourceTriangles=Array.from({length:canonicalBody.indices.length/3},(_,i)=>Array.from(canonicalBody.indices.subarray(i*3,i*3+3)).join(','));
  const visibleTriangles=Array.from({length:display.indices.length/3},(_,i)=>Array.from(display.indices.subarray(i*3,i*3+3)).join(','));
  const coveredTriangles=Array.from({length:covered[0].indices.length/3},(_,i)=>Array.from(covered[0].indices.subarray(i*3,i*3+3)).join(','));
  const visibleSet=new Set(visibleTriangles),coveredSet=new Set(coveredTriangles);assert.equal(visibleSet.size,visibleTriangles.length);assert.equal(coveredSet.size,coveredTriangles.length);assert(!visibleTriangles.some(t=>coveredSet.has(t)));assert.deepEqual(sourceTriangles.filter(t=>visibleSet.has(t)),visibleTriangles);assert.deepEqual(sourceTriangles.filter(t=>coveredSet.has(t)),coveredTriangles);assert(sourceTriangles.every(t=>visibleSet.has(t)||coveredSet.has(t)));
  assert.equal(difference(display.position,covered[0].position),0);const sourceRestError=difference(display.position,shape.visible);assert(sourceRestError<2e-6);
  const dressed=withWardrobeForExport(model,binding,{visible:true}),bytes=serializeMotionGLB(dressed),decoded=decodeIndependentGLB(bytes),independent=evaluateIndependentGLB(decoded,'body_shape_rest',0),reopened=new MotionModel(buffer(bytes));
  verifySourceBody(reopened,0,basis);assert.equal(reopened.skins[0].joints.length,163);assert.equal(reopened.meshes[0].indices.length,80268);assert.deepEqual(reopened.meshes[0].indices,canonicalBody.indices);assert.deepEqual(reopened.meshes[0].displayIndices,display.indices);
  assert(decoded.doc.accessors.every(a=>a.count>0));assert(decoded.doc.animations.every(a=>a.samplers.every(s=>decoded.accessor(s.input).data.every(Number.isFinite))));
  let exportError=difference(display.position,independent.meshes[0].points);assert(exportError<2e-6);
  for(const index of preview.roles.garments){const m=preview.model.meshes[index],id=m.exportExtras.oneirifact_wardrobe,expected=independent.meshes.find(part=>part.primitive.extras?.oneirifact_wardrobe?.source_id===id.source_id&&part.primitive.extras.oneirifact_wardrobe.source_component===id.source_component);assert(expected);exportError=Math.max(exportError,difference(m.position,expected.points));}
  assert(exportError<2e-6);assert.equal(preview.model.skins.length,0);assert(preview.model.meshes.every(m=>m.weightSets===0));
  const bare=decodeIndependentGLB(serializeMotionGLB(withWardrobeForExport(model,binding,{visible:false})));assert.equal(bare.doc.meshes[bare.doc.nodes[canonicalBody.node].mesh].primitives.length,1);const bareBody=evaluateIndependentGLB(bare,'body_shape_rest',0).meshes[0];assert.deepEqual(Array.from(bare.accessor(bareBody.primitive.indices).data),Array.from(canonicalBody.indices));assert(difference(bareBody.points,display.position)<2e-6);
  assert.deepEqual({position:hash(canonicalBody.position),indices:hash(canonicalBody.indices),joints:canonicalBody.joints.map(hash),weights:canonicalBody.weights.map(hash),binds:hash(model.skins[0].inverseBind),rest:JSON.stringify(model.rest)},before);
  assert.deepEqual({bytes:hash(source.buffer),positions:source.meshes.map(x=>hash(x.position)),indices:source.meshes.map(x=>hash(x.indices)),rest:JSON.stringify(source.rest),tracks:JSON.stringify(source.animations.map(a=>a.tracks.map(t=>hash(t.values))))},sourceState);
  report.cases.push({sex,stage:stage.id,age:design.shape.common.age_years,stature_m:design.shape.common.height_m,source_rest_error_m:sourceRestError,frame_maximum_clip_coordinate:clipMaximum,maximum_export_error_m:exportError,source_bones:163,original_body_indices:80268,source_influences:40156,coverage_partition:preview.receipt,source_unchanged:true});lastModel=model;lastBinding=binding;
}
assert.throws(()=>makeStudioRestPose(source),/Apply a body design/);report.negative_controls.push('unretargeted source cannot be changed into a Studio preview');
const invalidBinding={...lastBinding,bodyDisplayMasks:lastBinding.bodyDisplayMasks.map(x=>({...x,indices:new Uint32Array(x.indices)}))};
[invalidBinding.bodyDisplayMasks[0].indices[0],invalidBinding.bodyDisplayMasks[0].indices[1]]=[invalidBinding.bodyDisplayMasks[0].indices[1],invalidBinding.bodyDisplayMasks[0].indices[0]];
assert.throws(()=>createStudioViewerModel(lastModel,invalidBinding),/source triangle order/);report.negative_controls.push('out-of-order coverage is rejected by the same source partition constructor');
const invalid=preset();invalid.shape.common.height_m=NaN;assert.throws(()=>evaluateHumanShape(invalid,basis));report.negative_controls.push('raw NaN cannot be silently converted to a valid design');
const complete=serializeMotionGLB(withWardrobeForExport(lastModel,lastBinding,{visible:true})),truncated=new Uint8Array(complete),witness=decodeIndependentGLB(truncated),bodyPrimitive=witness.doc.meshes[0].primitives[0];
const ninth=witness.accessor(bodyPrimitive.attributes.WEIGHTS_2);for(let i=0;i<ninth.count;i++)for(let k=0;k<4;k++)witness.view.setFloat32(ninth.offset+i*ninth.stride+k*4,0,true);
const incomplete=evaluateIndependentGLB(decodeIndependentGLB(truncated),'body_shape_rest',0).meshes[0].points,expected=createStudioViewerModel(lastModel,lastBinding).model.meshes[0].position;
const missingSetError=difference(incomplete,expected);assert(missingSetError>1e-5);assert.throws(()=>assert(missingSetError<2e-6));report.negative_controls.push({case:'omitted third influence set fails the same independent full-body coordinate oracle',maximum_error_m:missingSetError});
report.status='PASS';await writeFile(path.join(out,'body-shape-studio-source.json'),JSON.stringify(report,null,2)+'\n');console.log('BODY_SHAPE_SOURCE_GARMENT_PASS',report.cases.length,Math.max(...report.cases.map(x=>x.maximum_export_error_m)));
