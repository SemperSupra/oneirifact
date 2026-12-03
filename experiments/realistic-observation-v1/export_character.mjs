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
const {x,i}=exterior[0],clip=m.animations[0],t=clip.duration*.373;
m.pose(clip.name,t);
const p=Array.from(m.vertices(i)),f=Array.from(x.indices);
assert(p.length===13380*3&&f.length%3===0&&f.every(v=>Number.isSafeInteger(v)&&v>=0&&v<x.count));
assert(p.every(Number.isFinite));assert.equal(sha(new Uint8Array(raw)),original);
await fs.writeFile(out,JSON.stringify({fixture:id,source_sha256:original,clip:clip.name,seconds:t,
  joints:163,weight_sets:m.maximumWeightSets,max_influences:m.maximumInfluences,positions:p,indices:f,
  scope:'actual source skinned exterior at one authored pose; no physical or anatomical truth claim'}));
console.log(JSON.stringify({fixture:id,vertices:p.length/3,triangles:f.length/3,clip:clip.name,seconds:t,source_sha256:original}));
