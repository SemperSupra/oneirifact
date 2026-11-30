import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../donor/tests/independent_gltf.mjs';
const [scratch,out]=process.argv.slice(2);
const results=[];
for(const id of ['male-squat','female-squat']){
  const raw=await fs.readFile(path.join(scratch,id+'.glb'));
  const d=decodeIndependentGLB(raw),bin=await fs.readFile(path.join(scratch,id+'.f32'));
  const n=13380*3;
  assert.equal(bin.length,97*n*4);
  let max=0;
  for(let i=0;i<97;i++){
    const pose=evaluateIndependentGLB(d,'squatting',i/24);
    const p=pose.meshes.find(x=>x.skin===0).points;
    assert.equal(p.length,n);
    for(let k=0;k<n;k++){assert(Number.isFinite(p[k]));max=Math.max(max,Math.abs(p[k]-bin.readFloatLE((i*n+k)*4)));}
  }
  assert(max<2e-5,'independent candidate replay discrepancy '+max);
  results.push({id,native_frames:97,max_abs_m:max});
}
await fs.writeFile(path.join(out,'independent-candidate.json'),JSON.stringify({status:'PASS',results},null,2)+'\n');
