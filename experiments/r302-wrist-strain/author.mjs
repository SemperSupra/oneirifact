// Produce actual editable authored support clips from previously admitted source GLBs.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {appendActivityClip} from '../../site/human/activity-motion.js';
import {serializeMotionGLB} from '../../site/human/parametric-human.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [site,out,sex]=process.argv.slice(2);assert(['male','female'].includes(sex));
await fs.mkdir(out,{recursive:true});
const sha=x=>createHash('sha256').update(new Uint8Array(x)).digest('hex');
const fixture=sex==='male'?'r245-male185flat':'r245-female155flat';
const raw=await readMotionFixture(path.join(site,'motion/data'),fixture),source=sha(raw);
const rows=[];
for(const activity of ['pushup-palms','pushup-fists','pushup-fingertips']){
 const model=new MotionModel(raw),r=appendActivityClip(model,activity,{fps:24});
 const b=serializeMotionGLB(model),name=activity+'.glb';assert.equal(sha(raw),source);
 await fs.writeFile(path.join(out,name),new Uint8Array(b));
 rows.push({activity,clip:r.animation.name,filename:name,sha256:sha(b),fixture,source_sha256:source,authoring:r.receipt});
}
await fs.writeFile(path.join(out,'manifest.json'),JSON.stringify({sex,rows},null,2)+'\n');
