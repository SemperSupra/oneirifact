/* Verify original source palettes used by a rigid reference assembly. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';

const [directory,output]=process.argv.slice(2);assert(directory&&output,'Pass restored MOTION_DATA_DIR OUTPUT_JSON');
const rows=[];
for(const entry of await fs.readdir(directory,{withFileTypes:true}))if(entry.isDirectory()){
  const catalog=JSON.parse(await fs.readFile(path.join(directory,entry.name,'catalog.json')));
  assert.equal(catalog.schema,'oneirifact.motion-browser/v1');rows.push(...catalog.packages);
}
assert.equal(new Set(rows.map(p=>p.id)).size,rows.length,'Duplicate source package IDs');
const fractions=[0,.125,.25,.375,.5,.625,.75,.875,1],result={schema:'oneirifact.rigid-source-palette-diagnostics/v1',status:'PASS_SAMPLED_SOURCE_RIGID_PALETTES',fractions,packages:[],limits:['Sampling does not establish unsampled maxima; the runtime guard remains required for every rendered pose.','Original source palettes only. New morphology and pose overlays must pass the same runtime guard.','Rigidity is not anatomical registration, boundary continuity, contact or tissue mechanics.']};
for(const record of rows){
  const buffer=await readMotionFixture(directory,record.id),model=new MotionModel(buffer),assembly={meshes:model.skins.map((skin,index)=>({skin:index,parts:skin.joints.map((_,joint)=>({attachment:{joint}}))}))};
  const samples=[];for(const clip of model.animations)for(const fraction of fractions){model.pose(clip.name,clip.duration*fraction);samples.push({clip:clip.name,fraction,time_s:model.time,...assertRigidAnatomyPose(model,assembly)})}
  result.packages.push({id:record.id,sha256:createHash('sha256').update(new Uint8Array(buffer)).digest('hex'),actors:model.skins.length,clips:model.animations.length,maximum_orthonormal_affine_error:Math.max(...samples.map(s=>s.maximum_orthonormal_affine_error)),samples});
}
result.summary={packages:result.packages.length,clips:result.packages.reduce((n,p)=>n+p.clips,0),poses:result.packages.reduce((n,p)=>n+p.samples.length,0),maximum_orthonormal_affine_error:Math.max(...result.packages.map(p=>p.maximum_orthonormal_affine_error))};
await fs.mkdir(path.dirname(path.resolve(output)),{recursive:true});await fs.writeFile(output,JSON.stringify(result,null,2));console.log(JSON.stringify(result.summary,null,2));
