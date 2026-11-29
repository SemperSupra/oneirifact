import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const site=path.resolve(process.argv[2]||path.join(root,'site'));
const assets=path.resolve(process.argv[3]||path.join(site,'human/data'));
const out=process.argv[4]&&path.resolve(process.argv[4]);
const {
  decodeLifeStageBasis,ageWeights,evaluateLifeStageRaw,createLifeStageDesign,
  validateLifeStageDesign,lifeStageForAge,anatomyAgeCompatibility,LIFE_STAGE_ASSET
}=await import('../site/human/life-stages.js');
const {preset,evaluate}=await import(path.join(site,'morph/core.mjs'));
const raw=await readFile(path.join(assets,'life-stage-basis.bin'));
const verifiedBasis=await decodeLifeStageBasis(raw);
const raced=Uint8Array.from(raw),pending=decodeLifeStageBasis(raced);raced.fill(0);const racedToken=await pending;
const oldRaw=await readFile(path.join(site,'morph/data/basis.bin'));
const adult=new Float32Array(oldRaw.buffer.slice(oldRaw.byteOffset,oldRaw.byteOffset+oldRaw.byteLength));
const rig=JSON.parse(await readFile(path.join(site,'morph/data/rig.json'),'utf8'));
const bad=raw.slice();bad[100]^=1;
await assert.rejects(()=>decodeLifeStageBasis(bad),/LIFE_STAGE_BASIS_IDENTITY/);
await assert.rejects(()=>decodeLifeStageBasis(raw.subarray(0,100)),/LIFE_STAGE_BASIS_IDENTITY/);
assert.equal(verifiedBasis.sourceRevision,'a8bc2d54ff0ac92e78ff71431b1023eda42bf482');
assert.equal(verifiedBasis.assetSha256,LIFE_STAGE_ASSET.sha256);
assert.equal(Object.isFrozen(verifiedBasis),true);
for(const age of [1,4,10,15,18,24.999,25,40,65,90]){
  const w=ageWeights(age);assert.ok(Math.abs(Object.values(w).reduce((a,b)=>a+b,0)-1)<1e-12);
  assert.ok(Object.values(w).every(v=>v>=0&&v<=1));
}
for(const age of [0,90.01,-1,NaN,Infinity,'10'])assert.throws(()=>ageWeights(age),/MORPHOLOGY_AGE/);
assert.deepEqual(ageWeights(1),{baby:1,child:0,young:0,old:0});
assert.deepEqual(ageWeights(25),{baby:0,child:0,young:1,old:0});
assert.deepEqual(ageWeights(90),{baby:0,child:0,young:0,old:1});
assert.equal(lifeStageForAge(10).id,'adolescence');
assert.equal(lifeStageForAge(19.999).id,'adolescence');
assert.equal(lifeStageForAge(20).id,'early_adulthood');
assert.equal(lifeStageForAge(65).id,'late_adulthood');
assert.equal(lifeStageForAge(null).id,'unspecified');
assert.equal(anatomyAgeCompatibility(10).automaticBindingAllowed,false);
assert.equal(anatomyAgeCompatibility(10,{explicitAdultReference:true}).status,'EXPLICIT_ADULT_REFERENCE_NOT_PEDIATRIC');
assert.equal(anatomyAgeCompatibility(30).status,'ADULT_REFERENCE_AGE_SPECIFIC_FIT_UNQUALIFIED');

const normalize=(q,h=1)=>{let lo=Infinity,hi=-Infinity;for(let i=0;i<13380;i++){lo=Math.min(lo,q[3*i+2]);hi=Math.max(hi,q[3*i+2]);}return Float64Array.from(q,(v,i)=>(v-(i%3===2?lo:0))*h/(hi-lo));};
const rms=(a,b)=>Math.sqrt(a.reduce((sum,x,i)=>sum+(x-b[i])**2,0)/(a.length/3));
const headCoordinates=q=>rig.bones.flatMap(b=>[0,1,2].map(axis=>b.head.reduce((s,i)=>s+q[3*i+axis],0)/b.head.length));
const matrix=[],proportionWitnesses=[];
for(const sex of ['female','male']){
  const base=preset(sex),before=JSON.stringify(base);
  for(const age of [1,4,10,15,22,25,65,90]){
    const d=createLifeStageDesign(base,{morphologyAgeYears:age,chronologicalAgeYears:age},{adultData:adult,lifeBasis:verifiedBasis});
    assert.equal(JSON.stringify(base),before);
    assert.equal(d.schema,'oneirifact.shared-human-design/v2');
    assert.equal(d.shape.schema,'oneirifact.shared-human-morphology/v2');
    validateLifeStageDesign(d);
    const evaluated=evaluateLifeStageRaw(d.shape,adult,verifiedBasis);
    assert.equal(evaluated.raw.length,19158*3);
    assert.ok(evaluated.raw.every(Number.isFinite));
    assert.equal(d.life_profile.functional_capability,'unspecified');
    assert.equal(evaluated.receipt.functional_motion_effect,'NOT_INFERRED');
    assert.equal(evaluated.receipt.pediatric_internal_anatomy,'NOT_GENERATED');
    let lo=Infinity,hi=-Infinity;for(let i=0;i<13380;i++){lo=Math.min(lo,evaluated.raw[3*i+2]);hi=Math.max(hi,evaluated.raw[3*i+2]);}
    assert.ok(Math.abs(d.shape.common.height_m-(hi-lo))<1e-12,'preset stature must come from actual source bounds');
    if(age<25)assert.ok(evaluated.receipt.regional_adult_target_weight<1);
    if(age===25)assert.equal(evaluated.receipt.regional_adult_target_weight,1);
    for(const h of [.45,1,2.2]){const q=structuredClone(d);q.shape.common.height_m=h;validateLifeStageDesign(q);assert.deepEqual(evaluateLifeStageRaw(q.shape,adult,verifiedBasis).raw,evaluated.raw,'stature scaling follows source proportions');}
    const functional=structuredClone(d);functional.life_profile.chronological_age_years=85;functional.life_profile.functional_capability='assisted_mobility';validateLifeStageDesign(functional);
    assert.deepEqual(evaluateLifeStageRaw(functional.shape,adult,verifiedBasis).raw,evaluated.raw,'age metadata must not invent weakness or change shape');
    matrix.push({sex,age,sourceStatureM:d.shape.common.height_m,youngWeight:evaluated.ageWeights.young,oldWeight:evaluated.ageWeights.old});
    if(age>=25){const legacy=structuredClone(d.shape);legacy.schema='oneirifact.shared-adult-morphology/v1';legacy.common.height_m=1.68;legacy.common.spine_flexion_deg=0;const q=normalize(evaluated.raw,1.68);const old=evaluate(legacy,adult,rig);let error=0;for(let i=0;i<13380;i++)for(let axis=0;axis<3;axis++){const coord=axis===0?q[i*3]:axis===1?q[i*3+2]:-q[i*3+1];error=Math.max(error,Math.abs(coord-old[i*3+axis]));}assert.ok(error<2e-7,'adult path parity');}
  }
  const younger=createLifeStageDesign(base,{morphologyAgeYears:10},{adultData:adult,lifeBasis:verifiedBasis});
  const adultDesign=createLifeStageDesign(base,{morphologyAgeYears:25},{adultData:adult,lifeBasis:verifiedBasis});
  const y=normalize(evaluateLifeStageRaw(younger.shape,adult,verifiedBasis).raw),a=normalize(evaluateLifeStageRaw(adultDesign.shape,adult,verifiedBasis).raw);
  const displacement=rms(Array.from(y.slice(0,13380*3)),a),joints=rms(headCoordinates(y),headCoordinates(a));
  // Millimetre-scale separation at equal stature is well above float32 noise.
  // It demonstrates nonuniform source shape, not anthropometric accuracy.
  assert.ok(displacement>.001,'child shape cannot be a uniformly scaled adult');
  assert.ok(joints>.005,'helper joint layout must change with proportions');
  proportionWitnesses.push({sex,comparison:'child10 vs adult25 at identical 1m stature',surfaceRmsM:displacement,jointHeadRmsM:joints});
}
const design=createLifeStageDesign(preset('female'),{morphologyAgeYears:10},{adultData:adult,lifeBasis:verifiedBasis});
assert.deepEqual(evaluateLifeStageRaw(design.shape,adult,racedToken).raw,evaluateLifeStageRaw(design.shape,adult,verifiedBasis).raw,'verification snapshots before await');
for(const mutate of [d=>d.life_profile.biological_age_years=10,d=>d.life_profile.chronological_age_years=-1,d=>d.life_profile.functional_capability='inferred_frail',d=>d.shape.common.age_years=.9,d=>d.shape.common.height_m=.3,d=>d.shape.regional.unknown=1,d=>d.shape.appearance_mix=NaN]){const d=structuredClone(design);mutate(d);assert.throws(()=>validateLifeStageDesign(d));}
assert.throws(()=>evaluateLifeStageRaw(design.shape,adult,{}),/UNVERIFIED_LIFE_STAGE_BASIS/);
// Mutating the caller's original bytes cannot change the admitted private data.
const snapshot=evaluateLifeStageRaw(design.shape,adult,verifiedBasis).raw;raw.fill(0);assert.deepEqual(evaluateLifeStageRaw(design.shape,adult,verifiedBasis).raw,snapshot);
const report={schema:'oneirifact.life-stage-qualification/v1',status:'PASS',sourceRevision:verifiedBasis.sourceRevision,basisSha256:verifiedBasis.assetSha256,stageCases:matrix,proportionWitnesses,negativeControls:16,limits:['Authored source morphology; growth/puberty/clinical fit unqualified.','Chronological age and capability remain independent inputs.','Adult anatomy automatic binding held below morphology age 18.','This source test does not qualify motion contact or internal anatomy.']};
if(out){await mkdir(out,{recursive:true});await writeFile(path.join(out,'life-stage-qualification.json'),JSON.stringify(report,null,2)+'\n');}
console.log(JSON.stringify(report));
