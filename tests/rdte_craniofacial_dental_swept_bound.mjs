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
const out=process.argv[2]||'dental-swept-evidence';await fs.mkdir(out,{recursive:true});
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

// Continuous-angle conservative surface separation bounds. At interval midpoint,
// every lower triangle vertex can move at most 2*r*sin(halfAngle/2).
// The same bound applies to each convex combination of those vertices.
// Positive projection or box separation at midpoint, minus this bound and
// a floating-point guard, excludes surface intersection throughout interval.
// This is not a formal interval-arithmetic implementation or a solid-volume proof.
const guard=1e-8, maxDepth=9, budget=150000;
contactOnly=true;
function triBounds(tris){
 const p=tris.flatMap(t=>t.p),b=box(p.flat());
 return {...b,r:Math.max(...p.map(v=>Math.hypot(...cross(sub(v,mid),axis))))};
}
function tree(tris){
 const b=triBounds(tris);
 if(tris.length<=4)return {...b,tris,n:tris.length};
 const spans=b.hi.map((v,k)=>v-b.lo[k]);const k=spans.indexOf(Math.max(...spans));
 const sorted=[...tris].sort((a,b)=>a.c[k]-b.c[k]||a.i-b.i),n=Math.floor(sorted.length/2);
 return {...b,n:tris.length,left:tree(sorted.slice(0,n)),right:tree(sorted.slice(n))};
}
function build(q){
 const tris=[];
 for(let i=0;i<q.indices.length;i+=3){
  const p=Array.from(q.indices.subarray(i,i+3),v=>pt(q.positions,v));
  tris.push({p,c:mean(p),i:i/3,r:Math.max(...p.map(v=>Math.hypot(...cross(sub(v,mid),axis))))});
 }
 return tree(tris);
}
function axisGap(A,B){
 const ea=[sub(A[1],A[0]),sub(A[2],A[1]),sub(A[0],A[2])],eb=[sub(B[1],B[0]),sub(B[2],B[1]),sub(B[0],B[2])];
 const na=cross(ea[0],ea[1]),nb=cross(eb[0],eb[1]);
 const axes=[na,nb,...ea.flatMap(x=>eb.map(y=>cross(x,y))),...ea.map(x=>cross(na,x)),...eb.map(x=>cross(nb,x))];
 let gap=0;
 for(const x of axes){
  const n=Math.hypot(...x);if(n<1e-15)continue;
  const u=mul(x,1/n),a=A.map(p=>dot(p,u)),b=B.map(p=>dot(p,u));
  gap=Math.max(gap,Math.min(...a)-Math.max(...b),Math.min(...b)-Math.max(...a));
 }
 return gap;
}
assert(axisGap([[0,0,0],[1,0,0],[0,1,0]],[[0,0,2],[1,0,2],[0,1,2]])>=2-guard);
assert(axisGap([[0,0,0],[1,0,0],[0,1,0]],[[.25,.25,-1],[.25,.25,1],[.75,.25,0]])<guard);
function certify(A,B,h,stats){
 if(++stats.checks>budget)return null;
 const travel=2*A.r*Math.sin(h/2),gap=bound(A,B)-travel-guard;
 if(gap>0){stats.boxCertificates++;return gap}
 if(A.tris&&B.tris){
  let minimum=Infinity;
  for(const a of A.tris)for(const b of B.tris){
   stats.triangleTests++;
   const sep=axisGap(a.p,b.p)-2*a.r*Math.sin(h/2)-guard;
   if(sep<=0)return null;
   minimum=Math.min(minimum,sep);
  }
  return minimum;
 }
 const splitA=!A.tris&&(B.tris||A.n>=B.n);
 const z=splitA?[certify(A.left,B,h,stats),certify(A.right,B,h,stats)]:[certify(A,B.left,h,stats),certify(A,B.right,h,stats)];
 return z.every(x=>x!==null)?Math.min(...z):null;
}
// Negative control: coincident triangles must not be certified; separated
// triangles whose movement bound covers the initial gap must also be held.
const ta={p:[[0,0,0],[.01,0,0],[0,.01,0]],r:1,c:[.003,.003,0],i:0};
const tb={...ta,p:ta.p.map(p=>[p[0],p[1],p[2]+.002]),c:[.003,.003,.002]};
const testStats=()=>({checks:0,boxCertificates:0,triangleTests:0});
assert(certify(tree([ta]),tree([ta]),0,testStats())===null);
assert(certify(tree([ta]),tree([tb]),0,testStats())>0);
// Test interval travel guard on known unit-radius witness, not actual geometry.
assert(axisGap(ta.p,tb.p)-2*1*Math.sin(.01/2)-guard<0);
const upperTrees=new Map(upper.map(s=>[s.id,build(mesh(s,neutral.get(s.id),1))]));
const caches=new Map();
function lowerTree(s,angle){
 const k=s.id+':'+angle.toFixed(12);
 if(!caches.has(k)){
  const theta=angle*Math.PI/180*sign;
  const p=Float64Array.from(Array.from({length:neutral.get(s.id).length/3},(_,i)=>rotate(pt(neutral.get(s.id),i),theta)).flat());
  caches.set(k,build(mesh(s,p,0)));
 }
 return caches.get(k);
}
function interval(a,b,lo,hi,depth,out){
 const stats=testStats(),m=(lo+hi)/2,h=(hi-lo)*Math.PI/360;
 const clearance=certify(lowerTree(a,m),upperTrees.get(b.id),h,stats);
 if(clearance!==null){
  out.push({lo_deg:lo,hi_deg:hi,status:'CERTIFIED_SURFACE_SEPARATION_BOUND',lower_bound_m:clearance,...stats});return;
 }
 if(depth>=maxDepth){
  out.push({lo_deg:lo,hi_deg:hi,status:'HELD_UNRESOLVED_BOUND',lower_bound_m:null,...stats});return;
 }
 interval(a,b,lo,m,depth+1,out);interval(a,b,m,hi,depth+1,out);
}
const rows=[];
for(const a of lower)for(const b of upper){
 const leaves=[];
 for(let start=0;start<25;start+=5)interval(a,b,start,start+5,0,leaves);
 assert(leaves[0].lo_deg===0&&leaves.at(-1).hi_deg===25);
 for(let i=1;i<leaves.length;i++)assert.equal(leaves[i].lo_deg,leaves[i-1].hi_deg);
 const held=leaves.filter(x=>x.status.startsWith('HELD'));
 const good=leaves.filter(x=>x.status.startsWith('CERTIFIED'));
 const heldWidth=held.reduce((n,x)=>n+x.hi_deg-x.lo_deg,0);
 rows.push({lower:a.id,upper:b.id,status:held.length?'HELD_UNRESOLVED_INTERVALS':'BOUND_SEPARATED_FULL_ANGLE_RANGE',held_width_deg:heldWidth,certified_width_deg:25-heldWidth,minimum_certified_bound_m:good.length?Math.min(...good.map(x=>x.lower_bound_m)):null,leaves});
 // Bound retained tree memory to one lower tooth's evaluation family.
 if(b===upper.at(-1))caches.clear();
}
assert.equal(rows.length,196);assert.equal(hash(model.buffer),sourceHash);
for(const s of source)assert.equal(hash(s.sourcePositions),s.sourceDigest);
assert.equal(hash(molar.indices),sourceIndexDigest);
const summary={pairs:rows.length,full_range_pairs:rows.filter(r=>!r.held_width_deg).length,held_pairs:rows.filter(r=>r.held_width_deg>0).length,pair_angle_degrees_total:196*25,certified_pair_angle_degrees:rows.reduce((n,r)=>n+r.certified_width_deg,0),unresolved_pair_angle_degrees:rows.reduce((n,r)=>n+r.held_width_deg,0),leaf_intervals:rows.reduce((n,r)=>n+r.leaves.length,0),unresolved_leaf_intervals:rows.reduce((n,r)=>n+r.leaves.filter(x=>x.status.startsWith('HELD')).length,0),minimum_certified_bound_m:Math.min(...rows.filter(r=>r.minimum_certified_bound_m!==null).map(r=>r.minimum_certified_bound_m))};
assert(Math.abs(summary.certified_pair_angle_degrees+summary.unresolved_pair_angle_degrees-summary.pair_angle_degrees_total)<1e-8);
const report={schema:'oneirifact.rdte.dental-swept-bound/v1',scope:'EXACT_SOURCE_PURE_CAP_ROTATION_SURFACE_SEPARATION_BOUND',source_model_sha256:sourceHash,inventory_sha256:hash(inventoryBytes),source_pins:reference.sourcePins,registration:{axis,mid,sign,scale:scale0},guard_m:guard,max_depth:maxDepth,base_interval_deg:5,controls:{separated_triangle:true,crossing_triangle:true,coincident_triangle_held:true,travel_guard:true},summary,rows,limits:['Conservative midpoint projection/AABB lower bounds with rigid rotation displacement, floating-point guard; not formal interval arithmetic. Only triangle surface separation, not a closed-solid containment proof.','Exact derived contact mesh excludes isolated duplicate molar sheet; original source unchanged. One male geometry with unqualified cap proxy and no coupled condyle translation.','Unresolved intervals are held, not contact or collision evidence; no force, physiological occlusion or continuous-time whole oral system acceptance.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const csv=['lower,upper,lo_deg,hi_deg,status,lower_bound_m'];for(const r of rows)for(const q of r.leaves)csv.push([r.lower,r.upper,q.lo_deg,q.hi_deg,q.status,q.lower_bound_m??''].join(','));
await fs.writeFile(path.join(out,'intervals.csv'),csv.join('\n')+'\n');
let svg='<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="470"><rect width="1000" height="470" fill="white"/><text x="20" y="23" font-size="16">Actual oral assembly — continuous-angle surface separation bounds</text>';
for(let i=0;i<rows.length;i++){
 const r=rows[i],x=20+(i%14)*69,y=43+Math.floor(i/14)*28;
 svg+='<text x="'+x+'" y="'+(y+10)+'" font-size="8">'+r.lower+'/'+r.upper+'</text>';
 for(const q of r.leaves)svg+='<rect x="'+(x+q.lo_deg/25*65)+'" y="'+(y+14)+'" width="'+((q.hi_deg-q.lo_deg)/25*65)+'" height="9" fill="'+(q.status.startsWith('HELD')?'#d5a35b':'#6aa596')+'"/>';
}
svg+='<text x="20" y="451" font-size="11">Each strip: 0–25 degrees. Green = positive conservative surface separation bound; amber = unresolved.</text></svg>';
await fs.writeFile(path.join(out,'swept-bounds.svg'),svg);
console.log(JSON.stringify({scope:report.scope,summary,limits:report.limits}));
