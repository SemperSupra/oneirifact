/* Read-only export of an exact posed exterior fixture from existing MotionModel. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const pins={
  'site/motion/motion-runtime.js':'896a90705dc8364e454eebcf261abdee1dcb62bc',
  'tests/motion_fixture.mjs':'2b3570e45cb51c6cc67cbd246ca89434001dcd34',
  'gallery/motion-release-lock.json':'069ccd02c2bc6a53007bfb3cf1d90b6fbe63fdf1'
};
const sha=b=>createHash('sha256').update(b).digest('hex');
for(const [p,expected] of Object.entries(pins)){
  const b=await fs.readFile(p);
  assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),expected);
}
const [id,out]=process.argv.slice(2);
assert(['r245-male185flat','r245-female155flat'].includes(id)&&out);
const raw=await readMotionFixture('site/motion/data',id),original=sha(new Uint8Array(raw)),m=new MotionModel(raw);
assert.equal(m.maximumInfluences,9);assert.equal(m.maximumWeightSets,3);
const exterior=m.meshes.map((x,i)=>({x,i})).filter(({x})=>x.skin!==undefined&&x.count===13380&&m.skins[x.skin].joints.length===163);
assert.equal(exterior.length,1);
const {x,i}=exterior[0],prior=m.animations[0];
m.pose(prior.name,prior.duration*.373);
const baseline=Array.from(m.vertices(i));
const clip=m.animations.find((a,j)=>j>0&&/walk/i.test(a.name))||m.animations[1];
assert(clip&&clip.name!==prior.name&&clip.duration>0);
const priorWalking=clip.duration*.641;
m.pose(clip.name,priorWalking);
const walking=Array.from(m.vertices(i));
const t=clip.duration*.219;
m.pose(clip.name,t);
const p=Array.from(m.vertices(i)),f=Array.from(x.indices);
const delta=Math.max(...p.map((v,j)=>Math.abs(v-baseline[j])));
const walkingDelta=Math.max(...p.map((v,j)=>Math.abs(v-walking[j])));
assert(delta>1e-4&&walkingDelta>1e-4);
assert.equal(original,id==='r245-male185flat'?'00d167fb3403d3e346088523082269eadd0b6286772f2687759d48cde1a8b430':'fdb5b25c56d9f9d332194bfa8954ac7c3b27dcc2433878c2100b406430af94f5');
assert(p.length===13380*3&&f.length%3===0&&f.every(v=>Number.isSafeInteger(v)&&v>=0&&v<x.count));
assert(p.every(Number.isFinite));assert.equal(sha(new Uint8Array(raw)),original);
await fs.writeFile(out,JSON.stringify({fixture:id,source_sha256:original,clip:clip.name,seconds:t,
  prior_clip:prior.name,prior_seconds:prior.duration*.373,max_prior_pose_vertex_delta:delta,
  prior_walking_seconds:priorWalking,prior_walking_delta:walkingDelta,
  joints:163,weight_sets:m.maximumWeightSets,max_influences:m.maximumInfluences,positions:p,indices:f,
  scope:'actual source skinned exterior at one authored pose; no physical or anatomical truth claim'}));
console.log(JSON.stringify({fixture:id,vertices:p.length/3,triangles:f.length/3,clip:clip.name,seconds:t,prior_clip:prior.name,max_prior_pose_vertex_delta:delta,source_sha256:original}));
