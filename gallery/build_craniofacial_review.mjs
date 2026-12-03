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
import {readMotionFixture} from '../tests/motion_fixture.mjs';
const out=process.argv[2]||'craniofacial-render-input';await fs.mkdir(out,{recursive:true});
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


// Exact-source geometric proxies, NOT expert segmented condyles.
const mean=ps=>[0,1,2].map(k=>ps.reduce((s,p)=>s+p[k],0)/ps.length);
const plus=(a,b)=>a.map((v,i)=>v+b[i]),mul=(a,k)=>a.map(v=>v*k),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>{const n=Math.hypot(...a);assert(n>1e-10);return mul(a,1/n)};
const byId=id=>{const s=source.find(s=>s.id===id);assert(s);return s};
const uniquePoints=p=>[...new Map(Array.from({length:p.length/3},(_,i)=>{const a=pt(p,i);return [a.join(','),a]})).values()];
const groupCenter=ids=>mean(ids.map(id=>center(byId(id).sourcePositions)));
const inc=groupCenter(['FJ1258','FJ1259','FJ1272','FJ1273']);
const mol=groupCenter(['FJ1254','FJ1256','FJ1268','FJ1270']);
const left=center(byId('FJ3269').sourcePositions),right=center(byId('FJ3375').sourcePositions);
const up=[0,1,0],flat=a=>sub(a,mul(up,dot(a,up)));
const lateral=unit(flat(sub(left,right)));
const anterior=unit(sub(flat(sub(inc,mol)),mul(lateral,dot(flat(sub(inc,mol)),lateral))));
assert(Math.abs(dot(lateral,anterior))<1e-10&&dot(sub(inc,mol),anterior)>0);
const origin=mul(plus(inc,mol),.5),mand=byId('FJ3289'),mandPts=uniquePoints(mand.sourcePositions);
const rank=(arr,q)=>{const z=[...arr].sort((a,b)=>a-b);return z[Math.floor(q*(z.length-1))]};
const coordinate=(p,a)=>dot(sub(p,origin),a);
const temporal=[];
for(const [id,row] of inv){
 const matches=row.names.filter(n=>/^(left|right) temporal bone$/i.test(n));
 if(row.category!=='skeletal'||!matches.length)continue;
 const found=sourceParts.get(id);
 if(!found)continue;
 const {layer,part}=found;
 const p=Float64Array.from(layer.positions.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3));
 temporal.push({id,names:matches,side:matches[0].toLowerCase().split(' ')[0],points:uniquePoints(p),sha256:hash(p)});
}
function cap(side,pq,hq){
 const sign=side==='left'?1:-1;
 const half=mandPts.filter(p=>sign*coordinate(p,lateral)>0);
 assert(half.length>100);
 const post=rank(half.map(p=>coordinate(p,anterior)),pq);
 const posterior=half.filter(p=>coordinate(p,anterior)<=post);
 const top=rank(posterior.map(p=>p[1]),hq);
 const subset=posterior.filter(p=>p[1]>=top);
 assert(subset.length>=3);
 const c=mean(subset);
 const t=temporal.filter(x=>x.side===side);
 let nearest=null;
 for(const x of t)for(const p of x.points){const d=distance(c,p);if(!nearest||d<nearest.distance_m)nearest={source_id:x.id,distance_m:d};}
 return {side,posterior_quantile:pq,height_quantile:hq,selected_vertices:subset.length,center_m:c,nearest_temporal_vertex:nearest,cap_radius_m:Math.max(...subset.map(p=>distance(p,c)))};
}
const sensitivity=[];
for(const side of ['left','right'])for(const pq of [.25,.35,.45])for(const hq of [.85,.90,.95])sensitivity.push(cap(side,pq,hq));
const selected=['left','right'].map(side=>sensitivity.find(r=>r.side===side&&r.posterior_quantile===.35&&r.height_quantile===.9));
const spread=selected.map(r=>Math.max(...sensitivity.filter(x=>x.side===r.side).map(x=>distance(x.center_m,r.center_m))));
const axisSource=unit(sub(selected[0].center_m,selected[1].center_m));
const width=distance(selected[0].center_m,selected[1].center_m);
assert(width>.02&&width<.25,'Candidate width must remain bounded');
const srcMid=mean(selected.map(r=>r.center_m));
const place=p=>plus(p.map((x,k)=>x*scale0+seed[12+k]),shift);
pose(0);const neutral=rigidMap();
const pal=model.palettes[0];
const headPoint=p=>applyPalette(pal,jointNames.head*16,...place(p));
const L=headPoint(selected[0].center_m),R=headPoint(selected[1].center_m);
const mid=mean([L,R]),axis=unit(sub(L,R));
// Actual current helper's world location at the standing sample.
const jawNode=skin.joints[jointNames.jaw];
const helper=[model.worlds[jawNode][12],model.worlds[jawNode][13],model.worlds[jawNode][14]];
assert(helper.every(Number.isFinite));
function rotate(p,theta){
 const a=sub(p,mid),c=Math.cos(theta),s=Math.sin(theta);
 return plus(mid,plus(plus(mul(a,c),mul(cross(axis,a),s)),mul(axis,dot(axis,a)*(1-c))));
}
const lowerInc=center(neutral.get('FJ1258'));
const sign=rotate(lowerInc,.01)[1]<lowerInc[1]?1:-1;
assert(rotate(lowerInc,.01*sign)[1]<lowerInc[1]);
function capPose(deg){
 const theta=deg*Math.PI/180*sign;
 return new Map(source.map(s=>[s.id,s.host==='head'?neutral.get(s.id):Float64Array.from(Array.from({length:s.sourcePositions.length/3},(_,i)=>rotate(pt(neutral.get(s.id),i),theta)).flat())]));
}

// Render-input producer. Exact PR286 cap-axis candidate, not product binding.
// All images are computed from already published source assets. No separate
// ArtiSynth donor geometry is imported, reconstructed or redistributed.
const frames=[];
const renderEvidence={schema:'oneirifact.craniofacial-render-source/v1',scope:'RESEARCH_DIAGNOSTIC_NOT_QUALIFIED_MODEL',oral:{source_model_sha256:sourceHash,inventory_sha256:hash(inventoryBytes),source_pins:reference.sourcePins,prior_diagnostic:'https://github.com/SemperSupra/oneirifact/pull/286',cap_axis:axis,cap_midpoint_m:mid,geometry_parts:source.map(s=>({id:s.id,role:s.role,host:s.host,source_position_sha256:s.sourceDigest}))},surfaces:[],atlas:[]};
function item(id,p,indices,rgb){
 assert(p.length%3===0&&indices.length%3===0&&indices.every(i=>i<p.length/3));
 return {id,p:Array.from(p),ix:Array.from(indices),rgb};
}
function writeFrame(id,caption,panels,angle=null){
 assert(panels.length&&panels.every(p=>p.items.length&&p.items.every(x=>x.p.every(Number.isFinite))));
 frames.push({id,caption,panels,angle});
}
// One consistent source frame throughout the jaw motion, including upper arch.
const oralFrames=[0,5,10,15,20,25];
const oralAll=oralFrames.map(capPose);
const oralBox=box(oralAll.flatMap(m=>source.filter(s=>s.role!=='gingiva-rigid-proxy').flatMap(s=>Array.from(m.get(s.id)))));
const oralCenter=oralBox.lo.map((v,k)=>(v+oralBox.hi[k])/2);
const oralSpan=Math.max(...oralBox.hi.map((v,k)=>v-oralBox.lo[k]))*1.12;
const oralItem=(s,p)=>item(s.id,p,s.indices,s.role==='tooth'?[234,231,211]:s.role==='gingiva-rigid-proxy'?[156,89,85]:s.host==='head'?[201,172,129]:[224,188,132]);
function oralPanels(deg){
 const now=capPose(deg);
 for(const s of source)assert(maxScaledEdgeError(s,s.sourcePositions,now.get(s.id),scale0)<2e-6);
 const items=source.filter(s=>s.role!=='gingiva-rigid-proxy').map(s=>oralItem(s,now.get(s.id)));
 const axisItems=[L,R].map((p,i)=>item('cap-'+i,[...p,...plus(p,[.0015,0,0]),...plus(p,[0,.0015,0])],[0,1,2],[70,195,189]));
 return [{label:'Front · rigid dental assembly',view:'front',center:oralCenter,span:oralSpan,front:Math.sign(anterior[2]),items:[...items,...axisItems]},{label:'Profile · mandible and maxilla',view:'profile',center:oralCenter,span:oralSpan,front:Math.sign(anterior[2]),items:[...items,...axisItems]}];
}
for(const angle of [0,20])writeFrame('jaw-'+angle,'Actual reference jaw · '+angle+'° cap-axis rotation',oralPanels(angle),angle);
for(let f=0;f<49;f++){
 const angle=25*(1-Math.cos(2*Math.PI*f/48))/2;
 writeFrame('jaw-frame-'+String(f).padStart(3,'0'),'Source-derived jaw opening and closing · '+angle.toFixed(1)+'°',oralPanels(angle),angle);
}
assert.equal(hash(model.buffer),sourceHash);
for(const s of source)assert.equal(hash(s.sourcePositions),s.sourceDigest);
// Source-mask visual diagnostics from the actual admitted male/female exterior.
// These are specifically not the anatomy-driven solver outputs.
const faceCases=[['neutral',{}],['smile',{MouthLeftPullUp:.7,MouthRightPullUp:.7,LeftCheekUp:.4,RightCheekUp:.4}],['surprise',{LeftOuterBrowUp:.65,RightOuterBrowUp:.65,LeftInnerBrowUp:.5,RightInnerBrowUp:.5,LeftUpperLidOpen:.6,RightUpperLidOpen:.6,JawDrop:.55}],['pucker',{LipsKiss:.65,LeftUpperLidClosed:.35,RightUpperLidClosed:.35}]];
for(const [sex,id] of [['male','r245-male185flat'],['female','r245-female155flat']]){
 const m=new MotionModel(await readMotionFixture('site/motion/data',id)),sha=hash(m.buffer);
 const i=m.meshes.findIndex(x=>x.skin===0),ms=m.meshes[i];assert(i>=0);
 m.setPoseOverrides(new Map());m.pose('standing',0);
 const b=m.vertices(i).slice(),bh=hash(b),ys=Array.from(b).filter((_,k)=>k%3===1);
 const ymin=Math.min(...ys),ymax=Math.max(...ys),cut=ymax-(ymax-ymin)*.175;
 const ids=[];for(let v=0;v<ms.count;v++)if(b[v*3+1]>=cut)ids.push(v);
 const lookup=new Map(ids.map((v,k)=>[v,k])),ix=[];
 const orig=ms.displayIndices||ms.indices;
 for(let k=0;k<orig.length;k+=3){const t=Array.from(orig.subarray(k,k+3));if(t.every(v=>lookup.has(v)))ix.push(...t.map(v=>lookup.get(v)))}
 assert(ix.length>300&&ids.length>100);
 const crop=p=>ids.flatMap(v=>pt(p,v));
 const bb=box(crop(b)),c=bb.lo.map((v,k)=>(v+bb.hi[k])/2),span=Math.max(...bb.hi.map((v,k)=>v-bb.lo[k]))*1.1;
 const head=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='head'),lip=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='oris06');
 assert(head!==undefined&&lip!==undefined);
 const front=Math.sign(m.worlds[lip][14]-m.worlds[head][14]);assert(front);
 const results=[];
 for(const [name,faceUnits] of faceCases){
  const ctl=compileDetailControls(m,{faceUnits});m.setPoseOverrides(ctl.overrides,ctl.receipt);m.pose('standing',0);
  const p=m.vertices(i).slice(),d=Math.max(...ids.map(v=>distance(pt(b,v),pt(p,v))));
  if(name!=='neutral')assert(d>1e-6);
  const items=[item('head-exterior',crop(p),ix,[187,168,151])];
  writeFrame(sex+'-'+name,sex+' source · '+name,[{label:'Front · exterior mask',view:'front',center:c,span,front,items},{label:'Profile · exterior mask',view:'profile',center:c,span,front,items}]);
  results.push({name,faceUnits,max_head_displacement_m:d,pose_sha256:hash(p)});
  m.setPoseOverrides(new Map());m.pose('standing',0);assert.equal(hash(m.vertices(i)),bh);
 }
 assert.equal(hash(m.buffer),sha);
 renderEvidence.surfaces.push({sex,id,source_sha256:sha,vertices:ids.length,triangles:ix.length/3,cases:results,scope:'HELD_SURFACE_ONLY_NO_ANATOMICAL_CAUSATION'});
}
// Additional actual partial atlas stills. Named source parts only; no
// new organs, invented segmentation or implied coupling. Raw source frame.
const exactAtlasGroups={
 skull:/^(?:(?:left|right) )?(?:skull|cranium|frontal bone|parietal bone|occipital bone|temporal bone|sphenoid bone|ethmoid bone|zygomatic bone|nasal bone|lacrimal bone|maxilla|mandible|palatine bone|vomer|hyoid bone)$/i,
 ocular:/^(?:(?:left|right) )?(?:eyeball|sclera|iris|cornea|retina|lens of eye|lens of eyeball|choroid|vitreous body|optic nerve)$/i,
 brain:/^(?:brain|brainstem|brain stem|cerebrum|cerebellum|medulla oblongata|pons|midbrain|left cerebral hemisphere|right cerebral hemisphere)$/i,
 tongue:/^(?:tongue|left genioglossus|right genioglossus|left hyoglossus|right hyoglossus|genioglossus|hyoglossus|left platysma|right platysma)$/i
};
const atlasGroups={skull:[],ocular:[],brain:[],tongue:[]};
for(const [id,{layer,part}] of sourceParts){
 const row=inv.get(id);if(!row)continue;
 const category=String(row.category||'');
 const found=Object.entries(exactAtlasGroups).filter(([g,r])=>row.names.some(n=>r.test(n))&&(g!=='skull'||category==='skeletal'));
 if(!found.length)continue;
 const p=Array.from(layer.positions.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3)),ix=Array.from(layer.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);
 const pb=box(p);if(pb.lo[1]<reference.frame.max[1]-reference.frame.height*.25)continue;
 const group=found[0][0],rgb={skull:[218,191,148],ocular:[103,164,187],brain:[191,135,125],tongue:[168,91,99]}[group];
 atlasGroups[group].push(item(id,p,ix,rgb));
 renderEvidence.atlas.push({id,group,names:row.names.filter(n=>found[0][1].test(n)),triangles:ix.length/3});
}
assert(atlasGroups.skull.length>2,'Exact named source skull parts required');
const atlasBounds=box(Object.values(atlasGroups).flat().flatMap(s=>s.p)),atlasCenter=atlasBounds.lo.map((v,k)=>(v+atlasBounds.hi[k])/2),atlasSpan=Math.max(...atlasBounds.hi.map((v,k)=>v-atlasBounds.lo[k]))*1.13;
const front=Math.sign(anterior[2]);
writeFrame('atlas-bones','Partial adult reference · named craniofacial bones',[{label:'Front · bones',view:'front',center:atlasCenter,span:atlasSpan,front,items:atlasGroups.skull},{label:'Profile · bones',view:'profile',center:atlasCenter,span:atlasSpan,front,items:atlasGroups.skull}]);
const internal=[...atlasGroups.ocular,...atlasGroups.brain,...atlasGroups.tongue];assert(internal.length>0);
writeFrame('atlas-soft','Partial adult reference · selected named internal structures',[{label:'Front · internal structures',view:'front',center:atlasCenter,span:atlasSpan,front,items:internal},{label:'Profile · internal structures',view:'profile',center:atlasCenter,span:atlasSpan,front,items:internal}]);
await fs.writeFile(path.join(out,'frames.json'),JSON.stringify(frames));
await fs.writeFile(path.join(out,'source.json'),JSON.stringify(renderEvidence,null,2)+'\n');
console.log(JSON.stringify({scope:renderEvidence.scope,frames:frames.length,still_count:frames.filter(f=>!f.id.startsWith('jaw-frame-')).length,source_parts:source.length,atlas_parts:renderEvidence.atlas.length,faces:renderEvidence.surfaces.map(s=>({sex:s.sex,triangles:s.triangles}))}));
