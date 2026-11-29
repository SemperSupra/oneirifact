import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {sourceActorDesign} from '../site/human/wardrobe-geometry.js';
import {decodeParametricBasis} from '../site/human/parametric-human.js';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {createHash} from 'node:crypto';
import {loadLockedMotionCatalogs} from './motion_catalog_contract.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),site=path.resolve(process.argv[2]||path.join(root,'site')),out=process.argv[3]&&path.resolve(process.argv[3]);
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await readFile(path.join(site,'morph/data',n))]))),basis=await decodeParametricBasis(files),rows=[];
let sample;
const releaseLock=JSON.parse(await readFile(path.join(root,'gallery/motion-release-lock.json'),'utf8')),locked=await loadLockedMotionCatalogs(site,releaseLock);
for(const {entry,catalog} of locked.packs){
  const dir=path.join(site,'motion',entry.base_url);
  for(const item of catalog.packages){
    const bytes=await readFile(path.join(dir,item.assets.model.path));assert.equal(createHash('sha256').update(bytes).digest('hex'),item.assets.model.sha256,'Exact source GLB '+item.id);const model=new MotionModel(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
    for(let actor=0;actor<item.actors.length;actor++){
      const result=await sourceActorDesign(item.actors[actor],model,actor,basis);
      assert.equal(result.receipt.status,'PASS_ALL_SOURCE_VISIBLE_VERTICES',item.id);
      assert.equal(result.receipt.source_body_proof.status,'EXACT_SOURCE_TOPOLOGY_HIERARCHY_AND_WEIGHTS');
      assert.ok(result.receipt.max_coordinate_error_m<=2e-6);
      rows.push({package:item.id,actor,source_footwear:item.actors[actor].footwear,...result.receipt});
      sample??={actor:item.actors[actor],model,bytes};
    }
  }
}
assert.equal(rows.length,locked.census.actors,'Every actor from all seven releases must receive the exact source geometry proof');
const fresh=()=>new MotionModel(sample.bytes.buffer.slice(sample.bytes.byteOffset,sample.bytes.byteOffset+sample.bytes.byteLength));
let bad=fresh(),body=bad.meshes.find(m=>m.skin===0);body.position[0]+=.01;
assert.equal((await sourceActorDesign(sample.actor,bad,0,basis)).receipt.reason,'NO_COMPLETE_SOURCE_GEOMETRY_MATCH');
bad=fresh();body=bad.meshes.find(m=>m.skin===0);body.indices[0]=body.indices[1];
assert.equal((await sourceActorDesign(sample.actor,bad,0,basis)).receipt.reason,'SOURCE_BODY_IDENTITY_REJECTED');
bad=fresh();body=bad.meshes.find(m=>m.skin===0);body.joints[0][0]=(body.joints[0][0]+1)%163;
assert.equal((await sourceActorDesign(sample.actor,bad,0,basis)).receipt.reason,'SOURCE_BODY_IDENTITY_REJECTED');
assert.equal((await sourceActorDesign({...sample.actor,stature_m:1.9},fresh(),0,basis)).receipt.status,'HOLD_SOURCE_HELPERS_UNRESOLVED');
assert.equal((await sourceActorDesign(sample.actor,fresh(),99,basis)).receipt.status,'HOLD_SOURCE_HELPERS_UNRESOLVED');
if(out){await mkdir(out,{recursive:true});await writeFile(path.join(out,'source-actor-catalog-parity.json'),JSON.stringify({schema:'oneirifact.source-actor-helper-qualification/v1',status:'PASS',catalog:locked.census,actors:rows.length,negativeControls:5,rows},null,2)+'\n');}
console.log(JSON.stringify({status:'PASS_SOURCE_ACTOR_HELPERS',actors:rows.length,negativeControls:5,maximumCoordinateErrorM:Math.max(...rows.map(r=>r.max_coordinate_error_m))}));
