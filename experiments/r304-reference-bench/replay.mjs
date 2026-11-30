// Actual source-exact released human squat model replay for fixed-camera comparison.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../tests/independent_gltf.mjs';
const [site,out]=process.argv.slice(2);await fs.mkdir(out,{recursive:true});
const sha=x=>createHash('sha256').update(new Uint8Array(x)).digest('hex');
const mapping={11:'upperarm01.L',12:'upperarm01.R',13:'lowerarm01.L',14:'lowerarm01.R',15:'wrist.L',16:'wrist.R',23:'upperleg01.L',24:'upperleg01.R',25:'lowerleg01.L',26:'lowerleg01.R',27:'foot.L',28:'foot.R'};
const ids=Object.keys(mapping).map(Number),reports=[];
for(const [fixture,id] of [['r245-male185flat','male-squat'],['r245-female155flat','female-squat']]){
 const raw=await readMotionFixture(path.join(site,'motion/data'),fixture),hash=sha(raw);
 const d=decodeIndependentGLB(raw),clip='squatting',a=d.doc.animations.find(x=>x.name===clip);
 assert(a,'Exact released squatting clip required');
 const skin=d.doc.skins[0];assert.equal(skin.joints.length,163);
 const names=new Map(skin.joints.map(n=>[d.doc.nodes[n].name.split('__').at(-1),n]));
 const indices=ids.map(i=>{assert(names.has(mapping[i]));return names.get(mapping[i])});
 const duration=Math.max(...a.samplers.map(s=>d.accessor(s.input).data.at(-1)));
 assert(duration>0&&duration<=12);
 const frames=49,points=[],joints=[];let faces,vertices;
 for(let i=0;i<frames;i++){
  const pose=evaluateIndependentGLB(d,clip,duration*i/(frames-1));
  const mesh=pose.meshes.find(x=>x.skin===0);assert(mesh);
  const v=mesh.points;assert(v.length===13380*3&&v.every(Number.isFinite));
  const ix=d.accessor(mesh.primitive.indices).data;assert(ix.length%3===0);
  if(!faces){faces=Uint32Array.from(ix);vertices=v.length/3}
  assert.equal(v.length,vertices*3);points.push(Buffer.from(Float32Array.from(v).buffer));
  joints.push(indices.map(n=>[pose.worlds[n][3],pose.worlds[n][7],pose.worlds[n][11]]));
 }
 await fs.writeFile(path.join(out,id+'.vertices.f32'),Buffer.concat(points));
 await fs.writeFile(path.join(out,id+'.faces.u32'),Buffer.from(faces.buffer));
 const glb=id+'.glb';await fs.writeFile(path.join(out,glb),new Uint8Array(raw));assert.equal(sha(raw),hash);
 reports.push({id,fixture,clip,source_sha256:hash,glb,glb_sha256:hash,duration_s:duration,frames,vertices,faces:faces.length/3,joints,landmark_ids:ids});
}
await fs.writeFile(path.join(out,'models.json'),JSON.stringify({schema:'oneirifact.r304.source-replay/v1',reports},null,2)+'\n');
