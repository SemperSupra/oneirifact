/* Exact-ID derived oral articulation trial; no new anatomy or contact solver.
 * Existing registered display coordinates are immutable. Alternate host joints
 * apply only in this witness, never in the current product binding.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../site/motion/anatomy-motion.js';
import {compileDetailControls} from '../site/human/detail-controls.js';
import {readMotionFixture} from './motion_fixture.mjs';
const out=process.argv[2]||'dental-contact-quarantine-evidence';await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const root='site/anatomy/data';
const fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join(root,new URL(url).pathname.split('/').at(-1)))});
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8'));
const catalog=JSON.parse(await fs.readFile(path.join(root,'catalog.json'),'utf8'));
const entry=catalog.datasets.find(d=>d.id==='male'),rule=taxonomy.datasets.male;
const inventoryBytes=await fs.readFile(path.join(root,path.basename(entry.inventory)));assert.equal(hash(inventoryBytes),rule.inventory_sha256);
const inv=new Map(JSON.parse(inventoryBytes).map(r=>[r.id,r]));
const reference=await loadAnatomyReference('male',{catalogURL:'http://localhost/catalog.json',fetchImpl,taxonomy});
const model=new MotionModel(await readMotionFixture('site/motion/data','r245-male185flat')),sourceHash=hash(model.buffer);
model.setPoseOverrides(new Map());model.pose('standing',0);
const binding=bindAnatomy(model,reference,{modelHash:sourceHash});
const locations=new Map(binding.meshes.flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}])));
const specs=[
 {id:'FJ3289',identity:'mandible',host:'jaw',role:'bone'},
 {id:'FJ3269',identity:'left maxilla',host:'head',role:'bone'},
 {id:'FJ3375',identity:'right maxilla',host:'head',role:'bone'}
];
for(let i=1252;i<=1281;i++){
 const id='FJ'+i,correction=rule.corrections[id],row=inv.get(id);
 assert(correction&&row);assert.deepEqual(row.names,correction.source_names);
 const names=row.names.join(' '),upper=/\bupper\b/.test(names),lower=/\blower\b/.test(names);
 assert(upper!==lower,'Exact dental identity must unambiguously indicate arch');
 specs.push({id,identity:i<1254?(upper?'gingiva of upper jaw':'gingiva of lower jaw'):correction.identity,host:upper?'head':'jaw',role:i<1254?'gingiva-rigid-proxy':'tooth'});
}
assert.equal(specs.length,33);assert.equal(specs.filter(s=>s.role==='tooth').length,28);
const skin=model.skins[0],jointIndex=name=>{const matches=skin.joints.map((node,i)=>({node,i})).filter(j=>model.doc.nodes[j.node].name===name);assert.equal(matches.length,1);return matches[0].i};
const jointNames={head:jointIndex('head'),jaw:jointIndex('jaw')};
const all=[];
for(const s of specs){
 const row=inv.get(s.id),located=locations.get(s.id);assert(row&&located&&row.names.includes(s.identity),'Exact named source identity mismatch '+s.id);
 const {mesh,part}=located;assert(part.vertexCount>3&&part.indexCount>2);
 const start=part.firstVertex,positions=mesh.position.slice(start*3,(start+part.vertexCount)*3);
 const indices=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-start);
 assert(indices.every(i=>i<part.vertexCount));
 all.push({...s,mesh,part,positions,indices,position_sha256:hash(positions),source_names:row.names,source_joint:part.attachment?.jointName||null,source_attachment:part.attachment?.method||null,host_index:jointNames[s.host]});
}
const pt=(p,i)=>[p[i*3],p[i*3+1],p[i*3+2]];
const distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const center=p=>[0,1,2].map(k=>{let s=0;for(let i=k;i<p.length;i+=3)s+=p[i];return s/(p.length/3)});
function applyPalette(p,i,x,y,z,w=1){return [0,1,2].map(r=>w*(p[i+r]*x+p[i+4+r]*y+p[i+8+r]*z+p[i+12+r]))}
function posed(s,mode){
 const p=new Float64Array(s.positions.length),pal=model.palettes[s.mesh.skin];
 for(let v=0;v<s.part.vertexCount;v++){
  const [x,y,z]=pt(s.positions,v);let q=[0,0,0];
  if(mode==='candidate')q=applyPalette(pal,s.host_index*16,x,y,z);
  else for(let k=0;k<4;k++){
   const j=(s.part.firstVertex+v)*4+k,w=s.mesh.weights[0][j];
   if(w){const t=applyPalette(pal,s.mesh.joints[0][j]*16,x,y,z,w);q=q.map((v,i)=>v+t[i])}
  }
  assert(q.every(Number.isFinite));p.set(q,v*3);
 }
 return p;
}
function mapPose(mode){return new Map(all.map(s=>[s.id,posed(s,mode)]))}
function maxDelta(a,b){assert.equal(a.length,b.length);let max=0;for(let i=0;i<a.length/3;i++)max=Math.max(max,distance(pt(a,i),pt(b,i)));return max}
function geometryMetrics(baseline,now){
 let maxWithin=0,maxArch=0;const rows=[];
 for(const s of all){
  const a=baseline.get(s.id),b=now.get(s.id);let edge=0;
  for(let k=0;k<s.indices.length;k+=3){const t=[s.indices[k],s.indices[k+1],s.indices[k+2]];
   for(const [u,v] of [[t[0],t[1]],[t[1],t[2]],[t[2],t[0]]])edge=Math.max(edge,Math.abs(distance(pt(a,u),pt(a,v))-distance(pt(b,u),pt(b,v))));
  }
  maxWithin=Math.max(maxWithin,edge);
  rows.push({id:s.id,host:s.host,role:s.role,vertices:s.part.vertexCount,max_movement_m:maxDelta(a,b),max_edge_length_change_m:edge,centroid_m:center(b)});
 }
 for(let i=0;i<all.length;i++)for(let j=i+1;j<all.length;j++){const a=all[i],b=all[j];if(a.host!==b.host)continue;
  const before=distance(center(baseline.get(a.id)),center(baseline.get(b.id))),after=distance(center(now.get(a.id)),center(now.get(b.id)));
  maxArch=Math.max(maxArch,Math.abs(before-after));
 }
 return {rows,max_within_part_edge_change_m:maxWithin,max_same_arch_centroid_distance_change_m:maxArch};
}
function sampleGap(now,aId,bId){
 const a=now.get(aId),b=now.get(bId),sa=Math.max(1,Math.ceil(a.length/3/512)),sb=Math.max(1,Math.ceil(b.length/3/512));let min=Infinity,tests=0;
 for(let i=0;i<a.length/3;i+=sa)for(let j=0;j<b.length/3;j+=sb){min=Math.min(min,distance(pt(a,i),pt(b,j)));tests++}
 assert(Number.isFinite(min));return {pair:[aId,bId],sampled_min_vertex_distance_m:min,tests,stride:[sa,sb],scope:'unsigned sampled vertex distance; NOT triangle clearance or contact'};
}
const pose=(degrees,yaw=0)=>{
 model.setPoseOverrides(new Map());model.pose('standing',0);
 const c=compileDetailControls(model,{jawOpenDeg:degrees}),o=new Map(c.overrides);
 if(yaw){const node=skin.joints[jointNames.head],h=yaw*Math.PI/360;o.set(node,{mode:'add',rotation:[0,Math.sin(h),0,Math.cos(h)]})}
 model.setPoseOverrides(o);model.pose('standing',0);
};

import {auditContactGeometry as audit} from '../site/human/contact-audit.js';
// One stature-scaled source frame and one translation for the entire oral
// assembly. Translation is a bone-centroid proxy fit, not landmark validation.
// At rest both arches share this transform; only subsequent jaw pose separates
// the rigid lower assembly. No per-tooth geometry warp.
const sourceParts=new Map(reference.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}])));
const seed=binding.receipt.registration_seed_matrix;
assert(seed.length===16&&seed.every(Number.isFinite));
const scale0=seed[0];
assert(scale0>0&&[seed[5],seed[10]].every(x=>Math.abs(x-scale0)<1e-12));
assert([1,2,4,6,8,9].every(i=>Math.abs(seed[i])<1e-12));
const source=all.map(s=>{
 const {layer,part}=sourceParts.get(s.id);
 assert(part.vertexCount===s.part.vertexCount&&part.indexCount===s.part.indexCount);
 const sourcePositions=Float64Array.from(layer.positions.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3));
 const sourceIndices=Uint32Array.from(layer.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);
 assert.deepEqual(sourceIndices,s.indices);
 return {...s,sourcePositions,sourceDigest:hash(sourcePositions)};
});
const applySeed=p=>Float64Array.from(p,(x,i)=>scale0*x+seed[12+i%3]);
const offsets=source.filter(s=>s.role==='bone').map(s=>{
 const a=center(applySeed(s.sourcePositions)),b=center(s.positions);return b.map((x,i)=>x-a[i]);
});
assert.equal(offsets.length,3);
const shift=[0,1,2].map(k=>offsets.reduce((n,x)=>n+x[k],0)/offsets.length);
for(const s of source)s.rigidPosition=Float64Array.from(applySeed(s.sourcePositions),(x,i)=>x+shift[i%3]);
function rigidPose(s){
 const pal=model.palettes[s.mesh.skin],out=new Float64Array(s.rigidPosition.length);
 for(let v=0;v<s.part.vertexCount;v++)out.set(applyPalette(pal,s.host_index*16,...pt(s.rigidPosition,v)),v*3);
 return out;
}
const sourceMap=new Map(source.map(s=>[s.id,s.sourcePositions]));
function rigidMap(){return new Map(source.map(s=>[s.id,rigidPose(s)]))}
function maxScaledEdgeError(s,baseline,now,expectedScale){
 let err=0;
 for(let k=0;k<s.indices.length;k+=3){const t=[s.indices[k],s.indices[k+1],s.indices[k+2]];
  for(const [a,b] of [[t[0],t[1]],[t[1],t[2]],[t[2],t[0]]])err=Math.max(err,Math.abs(distance(pt(now,a),pt(now,b))-expectedScale*distance(pt(baseline,a),pt(baseline,b))));
 }return err;
}
const teeth=source.filter(s=>s.role==='tooth');
const upper=teeth.filter(s=>s.host==='head'),lower=teeth.filter(s=>s.host==='jaw');
assert.equal(upper.length,14);assert.equal(lower.length,14);
function box(p){const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i++){lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i])}return {lo,hi}}
function bound(a,b){return Math.hypot(...a.lo.map((v,k)=>Math.max(0,v-b.hi[k],b.lo[k]-a.hi[k])))}
const opts={floor_y_m:null,tolerance_m:1e-4,max_candidate_pairs:250000,max_witnesses:8,containment_samples:32,self:true,between:true};
// Quarantine exactly the already observed isolated two-face, zero-volume
// double sheet in FJ1275. Preserve source, assembly and render buffers.
const molar=teeth.find(s=>s.id==='FJ1275');
assert(molar&&molar.indices.length===534*3);
const keys=new Map(),welded=[];
for(let i=0;i<molar.sourcePositions.length/3;i++){
 const key=pt(molar.sourcePositions,i).join(',');
 if(!keys.has(key))keys.set(key,keys.size);
 welded[i]=keys.get(key);
}
const faces=Array.from({length:molar.indices.length/3},(_,i)=>Array.from(molar.indices.subarray(i*3,i*3+3)));
const parent=faces.map((_,i)=>i),byVertex=new Map();
function componentRoot(i){while(parent[i]!==i){parent[i]=parent[parent[i]];i=parent[i]}return i}
function unite(i,j){parent[componentRoot(i)]=componentRoot(j)}
for(let i=0;i<faces.length;i++)for(const v of faces[i]){
 const w=welded[v];if(byVertex.has(w))unite(i,byVertex.get(w));else byVertex.set(w,i);
}
const groups=new Map();
for(let i=0;i<faces.length;i++){const r=componentRoot(i);if(!groups.has(r))groups.set(r,[]);groups.get(r).push(i)}
const components=[...groups.values()].sort((a,b)=>a.length-b.length);
assert.deepEqual(components.map(x=>x.length),[2,532]);
const quarantine=components[0],keep=components[1];
const [fa,fb]=quarantine.map(i=>faces[i].map(v=>welded[v]));
assert.equal(new Set(fa).size,3);
assert([0,1,2].some(k=>fa.every((v,i)=>v===fb[(k-i+3)%3])),'Expected opposite winding of exact duplicate');
const points=faces[quarantine[0]].map(v=>pt(molar.sourcePositions,v));
const sub=(a,b)=>a.map((v,i)=>v-b[i]);const u=sub(points[1],points[0]),v=sub(points[2],points[0]);
const area=.5*Math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);
assert(area>0&&area<1e-8,'Expected tiny isolated source sheet');
const keepVertices=[...new Set(keep.flatMap(i=>faces[i]))].sort((a,b)=>a-b), remap=new Map(keepVertices.map((v,i)=>[v,i]));
const compact=p=>Float64Array.from(keepVertices.flatMap(v=>pt(p,v)));
const filteredIndices=Uint32Array.from(keep.flatMap(i=>faces[i].map(v=>remap.get(v))));
const sourceIndexDigest=hash(molar.indices),sourcePositionDigest=hash(molar.sourcePositions);
const filteredRest=compact(molar.sourcePositions),filteredIndexDigest=hash(filteredIndices);
let contactOnly=false;
function mesh(s,p,actor){
 if(contactOnly&&s.id==='FJ1275')return {id:s.id,actor,positions:compact(p),restPositions:filteredRest,indices:filteredIndices};
 return {id:s.id,actor,positions:p,restPositions:s.sourcePositions,indices:s.indices};
}
function selfScreen(now){
 const rows=teeth.map(s=>{const r=audit([mesh(s,now.get(s.id),0)],{...opts,between:false});const x=r.self[0];return {id:s.id,crossings:x.strict_surface_crossings,coplanar:x.coplanar_overlaps_unresolved,complete:x.complete&&!r.coverage.budget_exhausted,topology:r.meshes[0].topology,candidate_pairs:r.coverage.candidate_pairs}});
 return {rows,observed_crossings:rows.reduce((n,r)=>n+r.crossings,0),affected:rows.filter(r=>r.crossings>0).length,held:rows.filter(r=>!r.complete||r.coplanar>0||!r.topology.closed_oriented_single_component).length};
}
function crossScreen(now){
 const boxes=new Map(teeth.map(s=>[s.id,box(mesh(s,now.get(s.id),0).positions)]));const rows=[];
 for(const a of lower)for(const b of upper){
  const gap=bound(boxes.get(a.id),boxes.get(b.id));
  if(gap>opts.tolerance_m){rows.push({a:a.id,b:b.id,status:'AABB_SEPARATED_AT_SAMPLE',crossings:0,inside:0,gap});continue}
  const r=audit([mesh(a,now.get(a.id),0),mesh(b,now.get(b.id),1)],opts),x=r.between[0];
  const crossing=x.strict_surface_crossings,inside=r.summary.interior_samples;
  const complete=x.complete&&!r.coverage.budget_exhausted;
  const qualified=r.meshes.every(m=>m.topology.closed_oriented_single_component)&&r.containment.length===2&&r.containment.every(c=>c.status==='SAMPLED_CLOSED_SURFACE_INTERIOR'&&!c.ambiguous_samples);
  const status=crossing||inside?'OBSERVED_INTERSECTION':!complete||!qualified||x.coplanar_overlaps_unresolved||r.summary.strict_self_crossings?'HOLD':'SAMPLED_NO_DEFECT';
  rows.push({a:a.id,b:b.id,status,crossings:crossing,inside,gap,complete,qualified,coplanar:x.coplanar_overlaps_unresolved});
 }
 return {rows,observed:rows.filter(r=>r.status==='OBSERVED_INTERSECTION').length,held:rows.filter(r=>r.status==='HOLD').length,separated:rows.filter(r=>r.status==='AABB_SEPARATED_AT_SAMPLE').length};
}
function summarize(map){
 const self=selfScreen(map);return {self, cross:crossScreen(map)};
}
function centroidDistanceError(now,baseline,sameArchOnly){
 let err=0;
 for(let i=0;i<source.length;i++)for(let j=i+1;j<source.length;j++){
  const a=source[i],b=source[j];if(sameArchOnly&&a.host!==b.host)continue;
  const before=distance(center(baseline.get(a.id)),center(baseline.get(b.id))),after=distance(center(now.get(a.id)),center(now.get(b.id)));
  err=Math.max(err,Math.abs(after-scale0*before));
 }return err;
}

const before=[],after=[],products=[];
async function exportContact(name,now){
 let offset=0;const lines=['# Derived contact-only geometry; source render assembly remains unchanged.'];
 for(const s of teeth){
  const q=mesh(s,now.get(s.id),0);lines.push('o '+s.id);
  for(let i=0;i<q.positions.length/3;i++)lines.push('v '+pt(q.positions,i).map(x=>x.toFixed(12)).join(' '));
  for(let i=0;i<q.indices.length;i+=3)lines.push('f '+Array.from(q.indices.subarray(i,i+3),x=>offset+x+1).join(' '));
  offset+=q.positions.length/3;
 }
 const file=name+'.obj',body=lines.join('\n')+'\n';
 await fs.writeFile(path.join(out,file),body);products.push({file,sha256:hash(body),parts:28,vertices:offset,faces:teeth.reduce((n,s)=>n+mesh(s,now.get(s.id),0).indices.length/3,0)});
}
for(const angle of [0,1,2,5,10,20,25]){
 pose(angle);const now=rigidMap();
 contactOnly=false;const original=summarize(now);
 contactOnly=true;const candidate=summarize(now);
 assert.equal(candidate.cross.rows.length,196);assert.equal(original.cross.rows.length,196);
 assert.equal(candidate.self.rows.length,28);
 for(let i=0;i<196;i++){
  const a=original.cross.rows[i],b=candidate.cross.rows[i];
  assert(a.a===b.a&&a.b===b.b);
  if(a.b!=='FJ1275')assert.deepEqual(a,b,'Unrelated contact observation changed');
 }
 for(const a of original.self.rows)if(a.id!=='FJ1275')assert.deepEqual(a,candidate.self.rows.find(b=>b.id===a.id));
 const target=candidate.self.rows.find(r=>r.id==='FJ1275');
 assert(target.complete&&target.crossings===0&&target.topology.closed_oriented_single_component,'Derived molar is not a qualified sampled closed surface');
 assert.equal(hash(molar.indices),sourceIndexDigest);assert.equal(hash(molar.sourcePositions),sourcePositionDigest);
 before.push({angle,...original});after.push({angle,...candidate});
 if(angle===0||angle===20)await exportContact('contact-'+angle,now);
}
assert.equal(hash(filteredIndices),filteredIndexDigest);assert.equal(hash(model.buffer),sourceHash);
const report={schema:'oneirifact.rdte.dental-contact-quarantine/v1',scope:'EXACT_SOURCE_DERIVED_CONTACT_ONLY',source_model_sha256:sourceHash,inventory_sha256:hash(inventoryBytes),source_pins:reference.sourcePins,quarantine:{id:molar.id,source_index_sha256:sourceIndexDigest,source_position_sha256:sourcePositionDigest,source_faces:534,retained_faces:532,removed_face_indices:quarantine,removed_source_vertex_indices:quarantine.map(i=>faces[i]),isolated_exact_weld_component:true,opposite_wound_exact_duplicate:true,single_face_area_native2:area,filtered_indices_sha256:filteredIndexDigest,filtered_rest_sha256:hash(filteredRest),retained_source_vertex_indices:keepVertices,render_source_unchanged:true},before,after,products,limits:['Contact-only derived mesh excludes exact isolated zero-volume sheet. Full original render geometry and provenance retained.','One male reference, shared proxy registration unqualified, static sampled crossings and containment only; no continuous contact or physiological occlusion.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const summarizeRows=rows=>rows.map(r=>({angle:r.angle,self:r.self.observed_crossings,self_held:r.self.held,cross:r.cross.observed,cross_held:r.cross.held,separated:r.cross.separated}));
console.log(JSON.stringify({scope:report.scope,quarantine:{id:molar.id,removed:quarantine,retained:keep.length,area},before:summarizeRows(before),after:summarizeRows(after),products:products.length,limits:report.limits}));
