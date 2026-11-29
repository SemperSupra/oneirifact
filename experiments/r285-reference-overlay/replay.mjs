// Independent source GLB replay; no private assets and no model fitting.
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {appendActivityClip} from '../../site/human/activity-motion.js';
import {serializeMotionGLB} from '../../site/human/parametric-human.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../tests/independent_gltf.mjs';
const [site,out]=process.argv.slice(2);assert(site&&out);await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(new Uint8Array(x)).digest('hex');
const mapping={11:'upperarm01.L',12:'upperarm01.R',13:'lowerarm01.L',14:'lowerarm01.R',15:'wrist.L',16:'wrist.R',23:'upperleg01.L',24:'upperleg01.R',25:'lowerleg01.L',26:'lowerleg01.R',27:'foot.L',28:'foot.R'};
const ids=Object.keys(mapping).map(Number);
const specs=[['r255-push-up-v2','native-original',false],['r255-push-up-v2','authored-same-source',true],['r245-male185flat','authored-male',true],['r245-female155flat','authored-female',true]];
const reports=[];
for(const [fixture,id,author] of specs){
 const raw=await readMotionFixture(path.join(site,'motion/data'),fixture),m=new MotionModel(raw),before=hash(raw);
 let result,clip='push_up',bytes=new Uint8Array(raw);
 if(author){result=appendActivityClip(m,'pushup-palms',{fps:24});clip=result.animation.name;bytes=serializeMotionGLB(m);}
 assert.equal(hash(raw),before);
 const d=decodeIndependentGLB(bytes),a=d.doc.animations.find(x=>x.name===clip);assert(a,'required activity');
 const skin=d.doc.skins[0];assert.equal(skin.joints.length,163);
 const names=new Map(skin.joints.map(n=>[d.doc.nodes[n].name.split('__').at(-1),n]));
 const indices=ids.map(i=>{assert(names.has(mapping[i]),mapping[i]);return names.get(mapping[i])});
 const duration=Math.max(...a.samplers.map(s=>d.accessor(s.input).data.at(-1)));
 assert(duration>0&&duration<=12);
 const frames=49,points=[],joints=[];let faces,vertices;
 for(let i=0;i<frames;i++){
  const pose=evaluateIndependentGLB(d,clip,duration*i/(frames-1));
  const mesh=pose.meshes.find(x=>x.skin===0);assert(mesh);
  const v=mesh.points;assert(v.length>3000&&v.every(Number.isFinite));
  const ix=d.accessor(mesh.primitive.indices).data;assert(ix.length%3===0);
  if(!faces){faces=Uint32Array.from(ix);vertices=v.length/3}
  assert.equal(v.length,vertices*3);
  points.push(Buffer.from(Float32Array.from(v).buffer));
  joints.push(indices.map(n=>[pose.worlds[n][3],pose.worlds[n][7],pose.worlds[n][11]]));
 }
 await fs.writeFile(path.join(out,id+'.vertices.f32'),Buffer.concat(points));
 await fs.writeFile(path.join(out,id+'.faces.u32'),Buffer.from(faces.buffer));
 const glb=id+'.glb';await fs.writeFile(path.join(out,glb),bytes);
 reports.push({id,fixture,clip,source_sha256:before,glb,glb_sha256:hash(bytes),duration_s:duration,frames,vertices,faces:faces.length/3,joints,landmark_ids:ids,authoring:result?.receipt||null});
 console.log('R285_GLTF_REPLAY',id,vertices,frames,clip);
}
await fs.writeFile(path.join(out,'models.json'),JSON.stringify({schema:'oneirifact.r285.source-replay/v1',mapping,reports},null,2)+'\n');
