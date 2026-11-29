import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
import {decodeWardrobeAssets,fitWardrobeAssets,WARDROBE_ASSET} from '../site/human/wardrobe-geometry.js';
import {decodeLifeStageBasis,createLifeStageDesign,evaluateLifeStageRaw} from '../site/human/life-stages.js';
import {decodeParametricBasis,evaluateHumanShape,retargetMotionModel,serializeMotionGLB,preset} from '../site/human/parametric-human.js';
import {MotionModel} from '../site/motion/motion-runtime.js';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),site=path.resolve(process.argv[2]||path.join(root,'site'));
const assets=path.resolve(process.argv[3]||path.join(site,'human/data')),output=process.argv[4]&&path.resolve(process.argv[4]),cache=process.argv[5]&&path.resolve(process.argv[5]);
const bytes=await readFile(path.join(assets,'wardrobe-r260.bin')),token=await decodeWardrobeAssets(bytes);
assert.equal(token.assets.length,7);assert.equal(token.sourceVertices,12839);assert.equal(Object.isFrozen(token),true);
const race=Uint8Array.from(bytes),pending=decodeWardrobeAssets(race);race.fill(0);const racedToken=await pending;
const bad=Uint8Array.from(bytes);bad[bad.length-4]^=1;
await assert.rejects(()=>decodeWardrobeAssets(bad),/WARDROBE_ASSET_IDENTITY/);
await assert.rejects(()=>decodeWardrobeAssets(bytes.subarray(0,100)),/WARDROBE_ASSET_IDENTITY/);
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await readFile(path.join(site,'morph/data',n))]))),basis=await decodeParametricBasis(files);
const rig=JSON.parse(files['rig.json']),jointNames=rig.bones.map(b=>b.id),adult=new Float32Array(files['basis.bin'].buffer.slice(files['basis.bin'].byteOffset,files['basis.bin'].byteOffset+files['basis.bin'].byteLength));
const lifePath=path.join(assets,'life-stage-basis.bin'),life=await decodeLifeStageBasis(await readFile(lifePath));
const all={garments:token.assets.map(asset=>({id:asset.id}))};
const helperCases=[],caseNames=[],fits=[];
for(const sex of ['male','female'])for(const [age,height] of [[1,.6],[10,1.2],[30,1.55],[75,1.85],[1,.45],[90,2.2]]){
  const design=createLifeStageDesign(preset(sex),{morphologyAgeYears:age,heightM:height},{adultData:adult,lifeBasis:life});
  const {raw}=evaluateLifeStageRaw(design.shape,adult,life);let lo=Infinity,hi=-Infinity;
  for(let i=0;i<13380;i++){lo=Math.min(lo,raw[3*i+2]);hi=Math.max(hi,raw[3*i+2]);}
  const scale=height/(hi-lo),helpers=new Float64Array(raw.length);
  for(let i=0;i<19158;i++)helpers.set([raw[3*i]*scale,(raw[3*i+2]-lo)*scale,-raw[3*i+1]*scale],i*3);
  const fitted=fitWardrobeAssets(token,{helpers,jointNames,selection:all});
  assert.equal(fitted.receipt.selected_vertices,12839);assert.equal(fitted.receipt.selected_triangles,24700);assert.equal(fitted.receipt.positive_influences,56436);assert.equal(fitted.receipt.weights_truncated,false);
  const sourceCount=new Map(),sourceWeights=new Map();
  for(const mesh of fitted.meshes){
    assert.equal(mesh.motionRole,'SOURCE_MAPPED_WARDROBE');assert.equal(mesh.exportExtras.oneirifact_motion_role,mesh.motionRole);
    assert.ok(mesh.position.every(Number.isFinite)&&mesh.normals.every(Number.isFinite));assert.equal(mesh.weightSets,3);
    const selected=sourceCount.get(mesh.sourceGarmentId)||new Set();for(const id of mesh.sourceVertexIds){assert.equal(selected.has(id),false);selected.add(id);}sourceCount.set(mesh.sourceGarmentId,selected);
    let count=0;for(let i=0;i<mesh.count;i++){let sum=0;for(let s=0;s<3;s++)for(let k=0;k<4;k++){const value=mesh.weights[s][i*4+k],joint=mesh.joints[s][i*4+k];assert.ok(Number.isFinite(value)&&value>=0&&joint>=0&&joint<163);sum+=value;if(value)count++;}assert.ok(Math.abs(sum-1)<1.2e-7);}
    sourceWeights.set(mesh.sourceGarmentId,(sourceWeights.get(mesh.sourceGarmentId)||0)+count);
  }
  for(const asset of token.assets){assert.equal(sourceCount.get(asset.id).size,asset.vertices);assert.equal(sourceWeights.get(asset.id),asset.positiveInfluences);}
  helperCases.push(helpers);caseNames.push(`${sex}-${age}-${height}`);fits.push(fitted);
}
const helpers=helperCases[2],fitted=fits[2];
assert.deepEqual(fitWardrobeAssets(racedToken,{helpers,jointNames,selection:all}).meshes.map(m=>m.position),fitted.meshes.map(m=>m.position),'digest race cannot mutate retained source');
const translated=Float64Array.from(helpers,(v,i)=>v+[2,-.25,.8][i%3]);
const shifted=fitWardrobeAssets(token,{helpers:translated,jointNames,selection:all});let translationError=0;
for(let m=0;m<fitted.meshes.length;m++)for(let i=0;i<fitted.meshes[m].position.length;i++)translationError=Math.max(translationError,Math.abs(shifted.meshes[m].position[i]-fitted.meshes[m].position[i]-[2,-.25,.8][i%3]));
// Source MHCLO coefficient sums carry ~1e-5 decimal rounding. Preserve them.
assert.ok(translationError<2.1e-5,'fit stays in body frame within original mapping precision');
const doubled=fitWardrobeAssets(token,{helpers:Float64Array.from(helpers,x=>x*2),jointNames,selection:all});let scaleError=0;
for(let m=0;m<fitted.meshes.length;m++)for(let i=0;i<fitted.meshes[m].position.length;i++)scaleError=Math.max(scaleError,Math.abs(doubled.meshes[m].position[i]-fitted.meshes[m].position[i]*2));
assert.equal(scaleError,0,'uniform stature multiplies all mapped geometry and offsets together');
const reversed=fitWardrobeAssets(token,{helpers,jointNames:jointNames.slice().reverse().map(n=>'actor__'+n),selection:all});
for(let m=0;m<fitted.meshes.length;m++)for(let s=0;s<3;s++)for(let i=0;i<fitted.meshes[m].weights[s].length;i++)if(fitted.meshes[m].weights[s][i]>0)assert.equal(reversed.meshes[m].joints[s][i],162-fitted.meshes[m].joints[s][i]);
const top=fitWardrobeAssets(token,{helpers,jointNames,selection:{garments:[{id:'male_casualsuit04',components:[0]}]}});
assert.equal(top.receipt.selected_vertices,810);assert.equal(top.coveredBodyVertices.length,1354,'only reviewed T-shirt source mask partition is applied');
const wholeSuit=fitWardrobeAssets(token,{helpers,jointNames,selection:{garments:[{id:'male_casualsuit04'}]}}),wholeMask=new Set(wholeSuit.coveredBodyVertices);
assert.ok(top.coveredBodyVertices.every(i=>wholeMask.has(i)),'component coverage cannot expand the original source mask');
for(const current of helperCases){
  const component=fitWardrobeAssets(token,{helpers:current,jointNames,selection:{garments:[{id:'male_casualsuit04',components:[0]}]}}),positions=component.meshes[0].position;
  const lo=[0,1,2].map(axis=>Math.min(...positions.filter((_,i)=>i%3===axis))),hi=[0,1,2].map(axis=>Math.max(...positions.filter((_,i)=>i%3===axis)));
  for(const id of component.coveredBodyVertices)for(let axis=0;axis<3;axis++)assert.ok(current[id*3+axis]>=lo[axis]-2e-5&&current[id*3+axis]<=hi[axis]+2e-5,'component mask must not remove body vertices outside its garment bounds across age and stature');
}
for(const request of [{helpers:new Float64Array(3)}, {helpers:Float64Array.from(helpers,(v,i)=>i? v:NaN)}, {helpers:new Float64Array(helpers.length)}, {jointNames:jointNames.slice(1)}, {jointNames:jointNames.map(()=>jointNames[0])}, {selection:{garments:[{id:'invented'}]}}, {selection:{garments:[{id:'male_casualsuit04',components:[99]}]}}, {selection:{garments:[{id:'shoes05'},{id:'shoes05'}]}}])assert.throws(()=>fitWardrobeAssets(token,{helpers,jointNames,selection:all,...request}));
assert.throws(()=>fitWardrobeAssets({...token},{helpers,jointNames,selection:all}),/UNVERIFIED_WARDROBE_ASSET/);

const catalogDir=path.join(site,'motion/data/motion-r253-v2'),catalog=JSON.parse(await readFile(path.join(catalogDir,'catalog.json'))),pkg=catalog.packages.find(p=>p.id==='r245-male155flat');
const sourceBytes=await readFile(path.join(catalogDir,pkg.assets.model.path)),original=new MotionModel(sourceBytes.buffer.slice(sourceBytes.byteOffset,sourceBytes.byteOffset+sourceBytes.byteLength));
const motion=[];let lostThirdSetWitness=0;
for(const height of [1.45,2]){
  const design=preset('male');design.shape.common.height_m=height;
  const {model}=await retargetMotionModel(original,design,{basis}),shape=evaluateHumanShape(design,basis),body=model.meshes.find(m=>m.skin===0);
  const binding=fitWardrobeAssets(token,{helpers:shape.helpers,jointNames:model.skins[0].joints.map(n=>model.doc.nodes[n].name),skinIndex:0,nodeIndex:body.node,selection:all});
  const start=model.meshes.length;model.meshes.push(...binding.meshes);
  const clip=model.animations.find(a=>a.name==='squatting')||model.animations[0];model.pose(clip.name,clip.duration*.55);
  const outputs=binding.meshes.map((_,i)=>model.vertices(start+i));assert.ok(outputs.every(p=>p.every(Number.isFinite)));
  const exported=serializeMotionGLB(model),readback=new MotionModel(exported.buffer.slice(exported.byteOffset,exported.byteOffset+exported.byteLength));readback.pose(clip.name,clip.duration*.55);
  assert.equal(readback.maximumInfluences,10);assert.equal(readback.maximumWeightSets,3);
  const garmentPrimitives=readback.doc.meshes.flatMap(m=>m.primitives).filter(p=>p.extras?.oneirifact_motion_role==='SOURCE_MAPPED_WARDROBE');assert.equal(garmentPrimitives.length,binding.meshes.filter(m=>!m.displayHidden).length);
  assert.ok(readback.doc.accessors.every(a=>a.count>0),'fully occluded programmatic combinations cannot emit zero-count glTF accessors');
  let error=0;for(let i=0;i<binding.meshes.length;i++){
    const expected=outputs[i],mesh=binding.meshes[i],reread=readback.meshes.find(m=>m.exportExtras?.oneirifact_wardrobe?.source_id===mesh.sourceGarmentId&&m.exportExtras.oneirifact_wardrobe.source_component===mesh.sourceComponent);
    if(mesh.displayHidden){assert.equal(reread,undefined);assert.equal(mesh.displayIndices.length,0);assert.ok(mesh.indices.length>0);}
    else{assert.ok(reread);const actual=readback.vertices(readback.meshes.indexOf(reread));for(let k=0;k<expected.length;k++)error=Math.max(error,Math.abs(expected[k]-actual[k]));assert.deepEqual(new Uint32Array(reread.indices),mesh.indices);assert.ok(reread.exportExtras.oneirifact_wardrobe.source_files.every(p=>/^[a-f0-9]{64}$/.test(p.sha256)));}
    const saved=mesh.weights[2];mesh.weights[2]=new Float32Array(saved.length);const missing=model.vertices(start+i);mesh.weights[2]=saved;for(let k=0;k<missing.length;k++)lostThirdSetWitness=Math.max(lostThirdSetWitness,Math.abs(missing[k]-expected[k]));
  }
  assert.ok(error<2e-6,'GLB preserves fitted coordinates, complete weights and actual palettes');motion.push({height,clip:clip.name,time:clip.duration*.55,roundtripMaxErrorM:error});
}
assert.ok(lostThirdSetWitness>1e-5,'negative control dropping ninth/tenth influences changes posed garment vertices');
let native=null;
if(cache){
  assert.ok(output,'native witness needs an evidence directory');await mkdir(output,{recursive:true});
  const input=path.join(output,'wardrobe-native-helpers.bin'),descriptor=path.join(output,'wardrobe-native-cases.json'),target=path.join(output,'wardrobe-native-output.bin');
  await writeFile(input,Buffer.concat(helperCases.map(x=>Buffer.from(x.buffer))));await writeFile(descriptor,JSON.stringify({cases:caseNames})+'\n');
  const result=execFileSync(process.env.CODEX_PRIMARY_RUNTIME_PYTHON||'python3',[path.join(root,'tests/qualify_wardrobe_native.py'),cache,input,descriptor,target],{encoding:'utf8'});console.log(result.trim());
  const report=JSON.parse(await readFile(target.replace(/\.bin$/,'.json'))),raw=await readFile(target),coordinates=new Float64Array(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength));let error=0,count=0;
  for(const record of report.records){const fit=fits[caseNames.indexOf(record.case)];for(const mesh of fit.meshes.filter(m=>m.sourceGarmentId===record.asset))for(let i=0;i<mesh.count;i++)for(let k=0;k<3;k++){const expected=coordinates[record.start+mesh.sourceVertexIds[i]*3+k];error=Math.max(error,Math.abs(mesh.position[i*3+k]-expected));count++;}}
  assert.equal(count,12839*12*3);assert.ok(error<2e-7,'all source vertices must agree with original upstream mapping methods');native={mappingSourceSha256:report.mapping_source_sha256,records:report.records.length,vertices:count/3,maxErrorM:error};
}
const receipt={schema:'oneirifact.wardrobe-qualification/v1',status:'PASS',asset:WARDROBE_ASSET,sourceCases:caseNames,sourceVerticesPerCase:12839,positiveInfluencesPerCase:56436,maximumInfluences:10,sourceThirdSetNegativeControlMaxDisplacementM:lostThirdSetWitness,translationErrorM:translationError,sourceNativeParity:native,motion,limits:['Kinematic cloth deformation only; no cloth material, collision, footwear contact or clinical fit qualification.','Younger morphology uses source helper mapping; no child-authored sewing patterns are claimed.']};
if(output){await mkdir(output,{recursive:true});await writeFile(path.join(output,'wardrobe-qualification.json'),JSON.stringify(receipt,null,2)+'\n');}
console.log(JSON.stringify(receipt,null,2));
