// Independently verify every actual vertex from the Python audit's dump.
// node tests/r260_contact_replay_independent.mjs MODEL PROBE_DIR [OUTPUT_JSON]
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {decodeIndependentGLB,evaluateIndependentGLB} from './independent_gltf.mjs';

const [modelPath,probeDir,outputPath]=process.argv.slice(2);
assert(modelPath&&probeDir,'Expected actual GLB path and Python replay probe directory');
const meta=JSON.parse(fs.readFileSync(path.join(probeDir,'metadata.json'),'utf8'));
const bytes=fs.readFileSync(modelPath);
const digest=crypto.createHash('sha256').update(bytes).digest('hex');
assert.equal(digest,meta.model_sha256,'Replay probe must describe these exact GLB bytes');
const replay=evaluateIndependentGLB(decodeIndependentGLB(bytes),meta.clip,meta.time_s);
if(meta.included_rigid_props)assert.equal(meta.meshes.length,replay.meshes.length,'All rigid props must be present in the probe');
let maxError=0,vertices=0,rigidPropVertices=0,rigidPropMeshes=0;
for(const expected of meta.meshes){
  const mesh=replay.meshes.filter(m=>m.node===expected.node)[expected.primitive||0];
  assert(mesh,'Missing source mesh node');
  const raw=fs.readFileSync(path.join(probeDir,expected.file));
  assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),expected.sha256);
  assert.equal(raw.byteLength,expected.vertices*3*8);
  const positions=new Float64Array(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength));
  assert.equal(mesh.points.length,positions.length);
  if(mesh.skin===undefined){rigidPropVertices+=expected.vertices;rigidPropMeshes++;}
  for(let i=0;i<positions.length;i+=3){
    const error=Math.hypot(...[0,1,2].map(k=>mesh.points[i+k]-positions[i+k]));
    assert(Number.isFinite(error));maxError=Math.max(maxError,error);vertices++;
  }
}
assert(maxError<1e-9,`Actual full-source replay mismatch: ${maxError} m`);
const result={status:'PASS_INDEPENDENT_NUMPY_GLB_REPLAY',maxErrorM:maxError,vertices,
  skinnedVertices:vertices-rigidPropVertices,rigidPropVertices,rigidPropMeshes,
  modelSha256:digest,clip:meta.clip,timeS:meta.time_s,
  scope:'Every audited vertex including opted-in rigid props; independent decoder, animated hierarchy, SLERP, inverse binds and all skin influence slots'};
if(outputPath)fs.writeFileSync(outputPath,JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result,null,2));
