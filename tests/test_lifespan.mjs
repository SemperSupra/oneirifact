/* Native source targets through the complete body/helper/rig/export path.
 * The immutable adult evaluator and raw source-target evaluator are independent witnesses.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {readMotionFixture} from './motion_fixture.mjs';
const site=path.resolve(process.argv[2]||'site'),out=path.resolve(process.argv[3]||'/tmp/lifespan-evidence');
const api=await import(pathToFileURL(path.join(site,'human/parametric-human.js'))),life=await import(pathToFileURL(path.join(site,'human/life-stages.js'))),core=await import(pathToFileURL(path.join(site,'morph/core.mjs')));
const {MotionModel}=await import(pathToFileURL(path.join(site,'motion/motion-runtime.js')));
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await fs.readFile(path.join(site,'morph/data',n))])));
const buffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),basis=await api.decodeParametricBasis(files),adultData=new Float32Array(buffer(files['basis.bin'])),rig=JSON.parse(files['rig.json']),lifeBasis=await life.decodeLifeStageBasis(await fs.readFile(path.join(site,'human/data/life-stage-basis.bin')));
const sha=b=>createHash('sha256').update(b instanceof ArrayBuffer?new Uint8Array(b):b).digest('hex');
const error=(a,b)=>{assert.equal(a.length,b.length);let e=0;for(let i=0;i<a.length;i++){assert(Number.isFinite(a[i])&&Number.isFinite(b[i]));e=Math.max(e,Math.abs(a[i]-b[i]));}return e;};
const report={schema:'oneirifact.native-life-motion-qualification/v1',status:'RUNNING',legacy_parity:[],stages:[],motion:[],negative_controls:[],scope:'Source-backed exterior and helper morphology with kinematic refit. Growth, puberty, biological age, activity ability and pediatric organs are not validated.'};
await fs.mkdir(out,{recursive:true});
for(const sex of ['female','male'])for(const age of [25,30,65,90]){
  const d=core.preset(sex);d.shape.common.age_years=age;
  const expected=core.evaluate(d.shape,adultData,rig),v2=life.createLifeStageDesign(d,{heightM:d.shape.common.height_m},{adultData,lifeBasis});
  assert.equal(error(expected,api.evaluateHumanShape(d,basis).visible),0);
  assert.equal(error(expected,api.evaluateHumanShape(v2,basis,{lifeBasis}).visible),0);
  report.legacy_parity.push({sex,age,source_and_v2_error_m:0});
}
for(const sex of ['female','male'])for(const stage of life.LIFE_STAGES.filter(s=>s.sourceSupported!==false)){
  const design=await api.lifespanPreset(sex,stage.id,{basis,lifeBasis});design.shape.common.spine_flexion_deg=0;
  const shape=api.evaluateHumanShape(design,basis,{lifeBasis}),raw=life.evaluateLifeStageRaw(design.shape,adultData,lifeBasis).raw;
  let lo=Infinity,hi=-Infinity;for(let i=0;i<13380;i++){lo=Math.min(lo,raw[i*3+2]);hi=Math.max(hi,raw[i*3+2]);}const scale=design.shape.common.height_m/(hi-lo);let helperError=0;
  for(let i=0;i<19158;i++){helperError=Math.max(helperError,Math.abs(shape.helpers[i*3]-raw[i*3]*scale),Math.abs(shape.helpers[i*3+1]-(raw[i*3+2]-lo)*scale),Math.abs(shape.helpers[i*3+2]+raw[i*3+1]*scale));}
  assert.equal(helperError,0);
  for(let j=0;j<163;j++)for(let k=0;k<3;k++)assert.equal(shape.heads[j*3+k],rig.bones[j].head.reduce((v,i)=>v+shape.helpers[i*3+k]/rig.bones[j].head.length,0));
  assert(shape.visible.every(Number.isFinite));report.stages.push({sex,stage:stage.id,morphology_age_years:design.shape.common.age_years,stature_m:design.shape.common.height_m,helper_error_m:helperError,anatomy_age:shape.lifeProfile.anatomy_age.status});
}
const originalRaw=await readMotionFixture(path.join(site,'motion/data'),'r245-female155flat');
for(const stage of ['toddlerhood','middle_childhood','adolescence','late_adulthood']){
  const original=new MotionModel(originalRaw.slice(0)),before=sha(original.buffer),design=await api.lifespanPreset('female',stage,{basis,lifeBasis}),{model,receipt}=await api.retargetMotionModel(original,design,{basis,lifeBasis});
  assert.equal(sha(original.buffer),before);assert.equal(receipt.lifespan.geometry,'SOURCE_TARGET_MORPHOLOGY');assert.equal(receipt.contact,'NOT_REQUALIFIED');assert.equal(receipt.preserved.positive_influences,40156);assert(receipt.refit.max_head_error_m<1e-8);
  const expected=api.evaluateHumanShape(design,basis,{lifeBasis});model.animations.push({name:'native-rest-witness',tracks:[],duration:0});model.pose('native-rest-witness',0);const restError=error(model.vertices(0),expected.visible);assert(restError<2e-6);model.animations.pop();
  const bytes=api.serializeParametricGLB(model),replay=new MotionModel(buffer(bytes));let replayError=0;const clip=model.animations.find(a=>/walking/.test(a.name))||model.animations[0];
  for(const t of [0,.37,.83,1]){model.pose(clip.name,clip.duration*t);replay.pose(clip.name,clip.duration*t);replayError=Math.max(replayError,error(model.vertices(0),replay.vertices(0)));}assert(replayError<2e-6);
  const filename=stage+'-native.glb';await fs.writeFile(path.join(out,filename),bytes);report.motion.push({stage,rest_error_m:restError,replay_error_m:replayError,source_sha256:before,artifact:{filename,sha256:sha(bytes),bytes:bytes.byteLength}});
}
const d=await api.lifespanPreset('female','middle_childhood',{basis,lifeBasis});d.life_profile.chronological_age_years=0;d.life_profile.functional_capability='assisted_mobility';
const before=api.evaluateHumanShape(d,basis,{lifeBasis}),changed=api.transition(d,{mode:'advanced',linked:false,gender:'nonbinary',mix:.4,anatomy:'UNSPECIFIED'});assert.deepEqual(changed.shape.common,d.shape.common);assert.deepEqual(changed.life_profile,d.life_profile);
const metadata=structuredClone(d);metadata.life_profile.chronological_age_years=130;metadata.life_profile.functional_capability='independent';assert.equal(error(before.visible,api.evaluateHumanShape(metadata,basis,{lifeBasis}).visible),0);
for(const [name,fn] of [['missing verified life basis',()=>api.evaluateHumanShape(d,basis)],['legacy schema with young morphology',()=>{const n=core.preset();n.shape.common.age_years=10;api.parseHumanDesign(n)}],['unsupported infant geometry',()=>{const n=structuredClone(d);n.shape.common.age_years=0;api.parseHumanDesign(n)}],['unknown biological claim',()=>{const n=structuredClone(d);n.biological_age=4;api.parseHumanDesign(n)}]]){assert.throws(fn);report.negative_controls.push(name)}
for(const value of [NaN,Infinity,-Infinity]){const n=structuredClone(d);n.life_profile.chronological_age_years=value;assert.throws(()=>api.parseHumanDesign(n));report.negative_controls.push('nonfinite raw age rejected before JSON conversion: '+String(value));}
await assert.rejects(api.lifespanPreset('female','infancy',{basis,lifeBasis}));report.negative_controls.push('unsupported infant preset');
report.status='PASS_NATIVE_GEOMETRY_RIG_AND_EXPORT';await fs.writeFile(path.join(out,'lifespan-qualification.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({status:report.status,legacy_cases:report.legacy_parity.length,stages:report.stages.length,motion:report.motion.length,negative_controls:report.negative_controls.length,out},null,2));
