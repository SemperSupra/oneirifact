/* Actual public atlas source-ID and native display binding falsifiers.
 * Data is rights-admitted public display geometry, NOT patient anatomy or source-FEM.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [dataset,out] = process.argv.slice(2);
assert(['male','female'].includes(dataset)); assert(out); await fs.mkdir(out,{recursive:true});
const sha=b=>createHash('sha256').update(b instanceof ArrayBuffer ? new Uint8Array(b) : b).digest('hex');
const bytes=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const root='site/anatomy/data';
const rawFetch=async url=>({ok:true,arrayBuffer:()=>bytes(path.join(root,new URL(url).pathname.split('/').at(-1)))});
const release=JSON.parse(await fs.readFile('gallery/anatomy-release-lock.json','utf8'));
assert.equal(release.tag,'anatomy-display-r257-v4');
assert.equal(release.sha256,'98c4a5345b07733d1d54da4bc3ce9f937cdcb4e5b37d4e1cb6c8549f2ed2db7d');
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8'));
const catalog=JSON.parse(await fs.readFile(root+'/catalog.json','utf8'));
const entry=catalog.datasets.find(d=>d.id===dataset);assert(entry,'Missing dataset');
const rule=taxonomy.datasets[dataset];assert(rule);
const inventoryBytes=await fs.readFile(path.join(root,path.basename(entry.inventory)));
assert.equal(sha(inventoryBytes),rule.inventory_sha256,'Inventory identity drift');
const inventory=JSON.parse(inventoryBytes);
assert.equal(inventory.length,rule.source_nodes);
const excluded=new Set(rule.excluded_from_adult_motion);
const allowed=new Map(inventory.filter(x=>!excluded.has(x.id)).map(x=>[x.id,x]));
assert.equal(allowed.size,rule.adult_motion_source_nodes);
const reference=await loadAnatomyReference(dataset,{catalogURL:'http://localhost/catalog.json',fetchImpl:rawFetch,taxonomy});
assert.deepEqual([...reference.sourceIds].sort(),[...allowed.keys()].sort());
assert.equal(reference.sourcePins.archive_sha256,dataset==='male'?
  '18c2089c2878a6729515754795779fd34b59e887809646d45fa84d829e6906d9':
  '513163f8e9cfee7ba3867a5b9f0c5b17f893114061d74ec3d4f43ec12b1e1542');
const fixture=dataset==='male'?'r245-male185flat':'r245-female155flat';
const model=new MotionModel(await readMotionFixture('site/motion/data',fixture));
const modelHash=sha(model.buffer);model.setPoseOverrides(new Map());model.pose('standing',0);
const b=bindAnatomy(model,reference,{modelHash});
const locations=new Map();
for(const mesh of b.meshes)for(const part of mesh.parts){assert(!locations.has(part.id));locations.set(part.id,{mesh,part})}
assert.deepEqual([...locations.keys()].sort(),[...allowed.keys()].sort());
const specifications=dataset==='male'?
  [['FJ3289','mandible'],['FJ3269','left maxilla'],['FJ3375','right maxilla']]:
  [['hra_0435_VH_F_hard_palate','VH_F_hard_palate'],
   ['hra_0945_VH_F_ventral_tongue','VH_F_ventral_tongue'],
   ['hra_0854_VH_F_set_of_lower_jaw_teeth','VH_F_set_of_lower_jaw_teeth'],
   ['hra_0855_VH_F_set_of_upper_jaw_teeth','VH_F_set_of_upper_jaw_teeth']];
const parts=[];
for(const [id,name] of specifications){
 const row=allowed.get(id),loc=locations.get(id);assert(row&&loc,'Exact public source ID missing '+id);
 assert(row.names.includes(name),'Pinned source label not present '+id);
 const {mesh,part}=loc;
 assert(part.vertexCount>=3&&part.indexCount>=3&&part.indexCount%3===0);
 const points=mesh.position.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3);
 const indices=mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount);
 assert(points.every(Number.isFinite));
 assert(Array.from(indices).every(i=>Number.isSafeInteger(i)&&i>=part.firstVertex&&i<part.firstVertex+part.vertexCount));
 const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<points.length;i++){const k=i%3;low[k]=Math.min(low[k],points[i]);high[k]=Math.max(high[k],points[i])}
 assert(low.every(Number.isFinite)&&high.every(Number.isFinite));
 const signature=sha(Buffer.concat([Buffer.from(points.buffer,points.byteOffset,points.byteLength),Buffer.from(indices.buffer,indices.byteOffset,indices.byteLength)]));
 parts.push({id,name,source_names:row.names,source_category:row.category,source_mesh_sha256:signature,vertices:part.vertexCount,triangles:part.indexCount/3,
  source_attachment:part.attachment?.method||'UNREPORTED',source_host:part.attachment?.jointName||null,bounds_m:{low,high}});
}
function determinant(r){return r[0][0]*(r[1][1]*r[2][2]-r[1][2]*r[2][1])-r[0][1]*(r[1][0]*r[2][2]-r[1][2]*r[2][0])+r[0][2]*(r[1][0]*r[2][1]-r[1][1]*r[2][0])}
const expected={source_digest:modelHash,atlas_digest:release.sha256,inventory_digest:rule.inventory_sha256,
 dataset,unit_scale_m:1,transform:[[1,0,0],[0,1,0],[0,0,1]],parts};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function admit(x){
 assert.equal(x.dataset,dataset,'Dataset crossfeed');assert.equal(x.source_digest,modelHash,'Wrong rig');
 assert.equal(x.atlas_digest,release.sha256,'Wrong atlas pack');assert.equal(x.inventory_digest,rule.inventory_sha256,'Wrong corpus');
 assert.equal(x.unit_scale_m,1,'Unit conversion unadmitted');
 assert(x.transform.length===3&&x.transform.every(r=>Array.isArray(r)&&r.length===3));
 const rr=x.transform;assert(rr.flat().every(Number.isFinite));
 for(let a=0;a<3;a++)for(let c=0;c<3;c++)
  assert(Math.abs(rr.reduce((s,row)=>s+row[a]*row[c],0)-(a===c?1:0))<1e-12,'Orthonormal frame required');
 assert(Math.abs(determinant(rr)-1)<1e-12,'Reflections unsupported');
 assert(same(x.parts,parts),'Source part/geometry/label identity cannot be relabeled');
 return true;
}
const clone=x=>JSON.parse(JSON.stringify(x));
assert(admit(expected));const tests=[];
for(const [label,mutate] of [
 ['source_stale',x=>x.source_digest='0'.repeat(64)],
 ['atlas_stale',x=>x.atlas_digest='0'.repeat(64)],
 ['inventory_stale',x=>x.inventory_digest='0'.repeat(64)],
 ['unit_cm',x=>x.unit_scale_m=.01],
 ['mirrored_frame',x=>x.transform[0][0]=-1],
 ['nonrigid_frame',x=>x.transform[0][1]=.01],
 ['part_id_swap',x=>{const a=x.parts[0];x.parts[0]=x.parts[1];x.parts[1]=a}],
 ['source_name_alias',x=>x.parts[0].name='unverified-human-name'],
 ['source_geometry_alias',x=>x.parts[0].source_mesh_sha256='0'.repeat(64)],
 ['missing_component',x=>x.parts.pop()]
 ]){
 const candidate=clone(expected);mutate(candidate);
 let result='REJECT';try{admit(candidate);result='INCORRECTLY_ACCEPTED'}catch(e){if(e.name!=='AssertionError')throw e}
 assert.equal(result,'REJECT',label);tests.push({control:label,decision:result});
}
assert.equal(sha(model.buffer),modelHash,'Frozen motion GLB changed');
const report={schema:'oneirifact.rdte.craniofacial-actual-atlas-bridge/v1',dataset,fixture,
 source_lock:release.tag,atlas_pack_sha256:release.sha256,atlas_reference_sha256:reference.sourcePins.archive_sha256,
 inventory_sha256:rule.inventory_sha256,motion_glb_sha256:modelHash,source_parts:parts,
 checks:{actual_ids:allowed.size,selected:parts.length,valid:1,rejected:tests.length,controls:tests},
 status:'PASS_SCOPED_SOURCE_DISPLAY_IDENTITY_ONLY',
 holds:['No reference atlas-to-skin physical fit','No validated condyles, sutures, tooth contact, tissue, clinical or sex/age anatomy claim',
        'No identity linkage to any real person or Stable Character CharacterPack']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({dataset,selected:parts.length,source_nodes:allowed.size,negatives:tests.length,scope:report.status}));
