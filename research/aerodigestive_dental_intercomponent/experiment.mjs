import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {compileDetailControls} from '../../site/human/detail-controls.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [dataset,out]=process.argv.slice(2);assert.equal(dataset,'female');await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const root='site/anatomy/data',fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join(root,new URL(url).pathname.split('/').at(-1)))});
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8')),catalog=JSON.parse(await fs.readFile(path.join(root,'catalog.json'),'utf8'));
const entry=catalog.datasets.find(d=>d.id===dataset),rule=taxonomy.datasets[dataset],inventoryBytes=await fs.readFile(path.join(root,path.basename(entry.inventory)));
assert.equal(hash(inventoryBytes),rule.inventory_sha256);const inv=JSON.parse(inventoryBytes),excluded=new Set(rule.excluded_from_adult_motion);
assert.equal(inv.length,rule.source_nodes);const rows=new Map(inv.filter(x=>!excluded.has(x.id)).map(x=>[x.id,x]));assert.equal(rows.size,rule.adult_motion_source_nodes);
const ref=await loadAnatomyReference(dataset,{catalogURL:'http://localhost/catalog.json',fetchImpl,taxonomy});assert.deepEqual([...ref.sourceIds].sort(),[...rows.keys()].sort());
const fixture=dataset==='male'?'r245-male185flat':'r245-female155flat',m=new MotionModel(await readMotionFixture('site/motion/data',fixture)),modelHash=hash(m.buffer);
const clear=()=>{m.setPoseOverrides(new Map());m.pose('standing',0)};clear();
const bind=bindAnatomy(m,ref,{modelHash}),loc=new Map();
for(const mesh of bind.meshes)for(const part of mesh.parts){assert(!loc.has(part.id));loc.set(part.id,{mesh,part})}
assert.deepEqual([...loc.keys()].sort(),[...rows.keys()].sort());


import {inverseMatrix} from '../../site/motion/anatomy-motion.js';
const specs=dataset==='male'?[['FJ2761','tongue']]:[['hra_0387_VH_F_dorsal_tongue','VH_F_dorsal_tongue'],['hra_0726_VH_F_posterior_part_of_tongue','VH_F_posterior_part_of_tongue'],['hra_0945_VH_F_ventral_tongue','VH_F_ventral_tongue']];
const skin=m.skins[0],channels=new Map();
for(const u of ['TongueOut','TongueUp','TongueDown','TongueLeft','TongueRight']){const c=compileDetailControls(m,{faceUnits:{[u]:.5}});for(const x of c.receipt.channels){if(/tongue/i.test(x.name))channels.set(x.joint,{name:x.name,node:x.node,joint:x.joint})}}
assert(channels.size>=2,'Source tongue joints absent or ambiguous');
clear();const src=hash(m.buffer),neutralPal=m.palettes.map(p=>p.slice()),ext=m.meshes.findIndex(x=>x.skin===0);assert(ext>=0);const extHash=hash(m.vertices(ext));
const joints=[...channels.values()].sort((a,b)=>a.joint-b.joint).map(x=>({...x,center:Array.from(m.worlds[x.node].slice(12,15)),inverse_neutral:inverseMatrix(neutralPal[0].subarray(x.joint*16,x.joint*16+16))}));
assert(joints.every(x=>x.center.every(Number.isFinite)));
const pt=(p,i)=>[p[i*3],p[i*3+1],p[i*3+2]],distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const transform=(M,p)=>[0,1,2].map(r=>M[r]*p[0]+M[r+4]*p[1]+M[r+8]*p[2]+M[r+12]);
const centroid=p=>[0,1,2].map(k=>{let s=0;for(let i=k;i<p.length;i+=3)s+=p[i];return s/(p.length/3)});
function original(mesh,part){const p=new Float64Array(part.vertexCount*3),pal=m.palettes[mesh.skin];for(let j=0;j<part.vertexCount;j++){const v=part.firstVertex+j,x=pt(mesh.position,v);for(let set=0;set<mesh.weights.length;set++)for(let k=0;k<4;k++){const w=mesh.weights[set][v*4+k],i=mesh.joints[set][v*4+k]*16;if(w>0){const y=transform(pal.subarray(i,i+16),x);for(let r=0;r<3;r++)p[j*3+r]+=w*y[r]}}}assert(p.every(Number.isFinite));return p}
const nearest=x=>joints.map(j=>({j,d:distance(j.center,x)})).sort((a,b)=>a.d-b.d||a.j.joint-b.j.joint);
const blend=x=>{const [a,b]=nearest(x);if(a.d<1e-12)return [[a.j,1]];const q=b.d/(a.d+b.d);return [[a.j,q],[b.j,1-q]]};
const parts=specs.map(([id,name])=>{const r=rows.get(id),l=loc.get(id);assert(r&&l&&r.names.includes(name),'Exact source identity mismatch '+id);const {mesh,part}=l;assert.equal(mesh.skin,0);const p=original(mesh,part),idx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);assert(idx.every(x=>x<part.vertexCount));
 const rigid=nearest(centroid(p))[0].j,weights=Array.from({length:part.vertexCount},(_,i)=>blend(pt(p,i)));assert(weights.every(w=>w.every(([j,a])=>channels.has(j.joint)&&Number.isFinite(a)&&a>=0&&a<=1)&&Math.abs(w.reduce((s,[j,a])=>s+a,0)-1)<1e-12));
 const source=hash(mesh.position.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3));
 return {id,name,mesh,part,p,idx,rigid,weights,source};
});

function smooth(x,method){
 const scale=Number(method.match(/\d+$/)[0])/1000;
 const ds=joints.map(j=>distance(j.center,x)**2),min=Math.min(...ds);
 const a=ds.map(d=>method.startsWith('gauss')?Math.exp(-(d-min)/(2*scale*scale)):1/(d+scale*scale)),sum=a.reduce((s,v)=>s+v,0);
 assert(sum>0&&Number.isFinite(sum));const w=joints.map((j,i)=>[j,a[i]/sum]);assert(w.every(([j,v])=>channels.has(j.joint)&&v>=0&&v<=1&&Number.isFinite(v))&&Math.abs(w.reduce((s,[j,v])=>s+v,0)-1)<1e-12);return w;
}
for(const s of parts){s.fields=new Map(['gauss20'].map(method=>[method,Array.from({length:s.part.vertexCount},(_,i)=>smooth(pt(s.p,i),method))]));}
function candidate(s,method){
 const out=new Float64Array(s.p.length),pal=m.palettes[0];
 const transforms=new Map(joints.map(j=>{const now=pal.subarray(j.joint*16,j.joint*16+16),old=neutralPal[0].subarray(j.joint*16,j.joint*16+16);return [j.joint,{now,unchanged:now.every((v,k)=>v===old[k])}]}));
 for(let i=0;i<s.part.vertexCount;i++){
 const x=pt(s.p,i),w=method==='rigid'?[[s.rigid,1]]:method==='blend'?s.weights[i]:s.fields.get(method)[i];let y=[0,0,0];
 if(w.every(([j])=>transforms.get(j.joint).unchanged)){out.set(x,i*3);continue}
 for(const [j,g] of w){const t=transforms.get(j.joint),a=t.unchanged?x:transform(t.now,transform(j.inverse_neutral,x));for(let k=0;k<3;k++)y[k]+=g*a[k]}
 out.set(y,i*3)
 }assert(out.every(Number.isFinite));return out;
}

import {auditContactGeometry as audit} from '../../site/human/contact-audit.js';
const tSpec=dataset==='male'?[['FJ3273','left palatine bone','native'],['FJ3379','right palatine bone','native'],...Array.from({length:28},(_,i)=>{const id='FJ'+(1254+i),r=rows.get(id),c=rule.corrections[id];assert(r&&c);assert.deepEqual(r.names,c.source_names);const upper=r.names.some(n=>/\bupper\b/.test(n)),lower=r.names.some(n=>/\blower\b/.test(n));assert(upper!==lower);return [id,c.identity,upper?'head':'jaw']})]:[['hra_0435_VH_F_hard_palate','VH_F_hard_palate','native'],['hra_0656_VH_F_mucosa_of_soft_palate','VH_F_mucosa_of_soft_palate','native'],['hra_0854_VH_F_set_of_lower_jaw_teeth','VH_F_set_of_lower_jaw_teeth','jaw'],['hra_0855_VH_F_set_of_upper_jaw_teeth','VH_F_set_of_upper_jaw_teeth','head']];
const targets=tSpec.map(([id,name,host])=>{const r=rows.get(id),l=loc.get(id);assert(r&&l&&r.names.includes(name),'identity '+id);const {mesh,part}=l,p=original(mesh,part),idx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);assert(idx.every(x=>x<part.vertexCount));let j=null;if(host!=='native'){const found=skin.joints.map((node,i)=>({node,i})).filter(x=>m.doc.nodes[x.node].name===host);assert.equal(found.length,1);j=found[0].i}return {id,name,host,mesh,part,p,idx,j,old:j===null?null:inverseMatrix(neutralPal[0].subarray(j*16,j*16+16))}});
function target(s){if(s.j===null)return original(s.mesh,s.part);const pal=m.palettes[0].subarray(s.j*16,s.j*16+16);if(pal.every((x,k)=>x===neutralPal[0][s.j*16+k]))return s.p.slice();return Float64Array.from(Array.from({length:s.part.vertexCount},(_,i)=>transform(pal,transform(s.old,pt(s.p,i)))).flat())}
const box=p=>{const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i++){lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i])}return {lo,hi}};
const lower=(a,b)=>Math.hypot(...a.lo.map((v,k)=>Math.max(0,v-b.hi[k],b.lo[k]-a.hi[k])));
const independentlyBound=(a,b)=>Math.sqrt(a.lo.reduce((s,x,i)=>s+(a.hi[i]<b.lo[i]?(b.lo[i]-a.hi[i])**2:b.hi[i]<x?(x-b.hi[i])**2:0),0));
const opts={floor_y_m:null,tolerance_m:1e-4,max_candidate_pairs:100000,max_witnesses:8,containment_samples:16,self:true,between:true};
const cube=(id,actor,center,h=.5)=>({id,actor,positions:[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]].flatMap(p=>p.map((x,k)=>x*h+center[k])),indices:[0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]});
assert(audit([cube('a',0,[0,0,0]),cube('b',1,[.61,.12,.19])],opts).summary.strict_between_crossings>0);
assert(audit([cube('a',0,[0,0,0]),cube('b',1,[.03,.04,.05],.1)],opts).summary.interior_samples>0);
assert(lower(box(cube('a',0,[0,0,0]).positions),box(cube('b',1,[2,0,0]).positions))>0);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),sub=(a,b)=>a.map((x,i)=>x-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function witness(p,ids,q){const [a,b,c]=ids.map(i=>pt(p,i)),u=sub(b,a),v=sub(c,a),w=sub(q,a),n=cross(u,v),n2=dot(n,n);assert(n2>0);const distance=Math.abs(dot(n,w))/Math.sqrt(n2);const beta=dot(cross(w,v),n)/n2,gamma=dot(cross(u,w),n)/n2;assert(distance<1e-8&&Math.min(beta,gamma,1-beta-gamma)>-1e-6);return distance}

const sourceParts=new Map(ref.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}])));
const seed=bind.receipt.registration_seed_matrix;
assert(seed.length===16&&seed.every(Number.isFinite));
const scale0=seed[0];assert(scale0>0&&[seed[5],seed[10]].every(x=>Math.abs(x-scale0)<1e-12)&&[1,2,4,6,8,9].every(i=>Math.abs(seed[i])<1e-12));
for(const s of [...parts,...targets]){
 const found=sourceParts.get(s.id);assert(found,'missing source '+s.id);const {layer,part}=found;
 const idx=Uint32Array.from(layer.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);
 assert.deepEqual(idx,s.idx,'source indices drift '+s.id);
 s.raw=Float64Array.from(layer.positions.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3));assert(s.raw.length===s.p.length);
 s.seed=Float64Array.from(s.raw,(v,i)=>scale0*v+seed[12+i%3]);
}
// Read-only source frame and component attribution; no proposed fusion or repair.
const lo=targets.find(s=>s.id==='hra_0854_VH_F_set_of_lower_jaw_teeth'),up=targets.find(s=>s.id==='hra_0855_VH_F_set_of_upper_jaw_teeth'),pa=targets.find(s=>s.id==='hra_0435_VH_F_hard_palate');assert(lo&&up&&pa);
const selected=[lo,up,pa],pairs=[[up,pa],[lo,up]];
function components(s,p){
 const n=p.length/3,keys=new Map(),can=[];
 for(let i=0;i<n;i++){const k=pt(p,i).join(',');if(!keys.has(k))keys.set(k,keys.size);can.push(keys.get(k))}
 const par=Array.from({length:keys.size},(_,i)=>i),root=i=>{while(par[i]!==i)i=par[i];return i},union=(a,b)=>{par[root(a)]=root(b)};
 for(let k=0;k<s.idx.length;k+=3){const v=Array.from(s.idx.subarray(k,k+3),x=>can[x]);union(v[0],v[1]);union(v[1],v[2])}
 const groups=new Map();
 for(let k=0;k<s.idx.length;k+=3){const id=root(can[s.idx[k]]);if(!groups.has(id))groups.set(id,[]);groups.get(id).push(k/3)}
 const faceToComponent=[],rows=[];
 for(const ids of [...groups.values()].sort((a,b)=>a[0]-b[0])){
  const id=ids[0],verts=[...new Set(ids.flatMap(i=>Array.from(s.idx.subarray(i*3,i*3+3))))].sort((a,b)=>a-b),edges=new Map(),fkeys=new Map();
  let degenerates=0;
  for(const i of ids){faceToComponent[i]=id;const v=Array.from(s.idx.subarray(i*3,i*3+3),x=>can[x]);const k=v.slice().sort((a,b)=>a-b).join(',');fkeys.set(k,(fkeys.get(k)||0)+1);
   const [a,b,c]=Array.from(s.idx.subarray(i*3,i*3+3),x=>pt(p,x));degenerates+=Math.hypot(...cross(sub(b,a),sub(c,a)))<1e-14;
   for(let j=0;j<3;j++){const a=v[j],b=v[(j+1)%3],k=[Math.min(a,b),Math.max(a,b)].join(',');const e=edges.get(k)||[0,0];e[0]++;e[1]+=a<b?1:-1;edges.set(k,e)}
  }
  const es=[...edges.values()],boundary=es.filter(e=>e[0]===1).length,nonmanifold=es.filter(e=>e[0]>2).length,winding=es.filter(e=>e[0]===2&&e[1]!==0).length,duplicates=[...fkeys.values()].reduce((s,c)=>s+Math.max(0,c-1),0);
  assert.equal(es.reduce((s,e)=>s+e[0],0),ids.length*3);
  rows.push({id,faces:ids,vertices:verts.length,coordinate_vertices:new Set(verts.map(i=>can[i])).size,triangles:ids.length,boundary,nonmanifold,winding,duplicates,degenerates,edge_closed_candidate:!boundary&&!nonmanifold&&!winding&&!duplicates&&!degenerates});
 }
 assert.equal(faceToComponent.length,s.idx.length/3);
 const oracle=audit([{id:s.id,actor:0,positions:p,indices:s.idx}],{...opts,self:false,between:false,containment_samples:0}).meshes[0].topology;
 assert.equal(rows.length,oracle.component_count);
 for(const [k,v] of [['boundary','boundary_edges'],['nonmanifold','nonmanifold_edges'],['winding','inconsistent_winding_edges'],['degenerates','degenerate_triangles']])assert.equal(rows.reduce((a,x)=>a+x[k],0),oracle[v]);
 return {rows,faceToComponent,oracle};
}
// Exact-coordinate equivalence is a diagnostic only, never a mesh edit.
// A closed edge manifold can have a disconnected vertex link (bow tie).
function vertexLinks(p,idx){
 const map=new Map(),coords=[],canonical=[];
 for(let i=0;i<p.length/3;i++){const q=pt(p,i),key=q.join(',');if(!map.has(key)){map.set(key,coords.length);coords.push(q)}canonical.push(map.get(key))}
 const links=new Map(),edges=new Map(),faceKeys=new Map(),used=new Set();
 let badFaces=0,volume6=0;const anchor=coords[canonical[idx[0]]];
 for(let k=0;k<idx.length;k+=3){
  const v=Array.from(idx.subarray(k,k+3),i=>canonical[i]);
  if(new Set(v).size!==3){badFaces++;continue}
  const [a,b,c]=v.map(i=>sub(coords[i],anchor));volume6+=dot(a,cross(b,c));
  if(Math.hypot(...cross(sub(b,a),sub(c,a)))<1e-14)badFaces++;
  const f=v.slice().sort((x,y)=>x-y).join(':');faceKeys.set(f,(faceKeys.get(f)||0)+1);
  for(let i=0;i<3;i++){
   const x=v[i],y=v[(i+1)%3],z=v[(i+2)%3];used.add(x);
   if(!links.has(x))links.set(x,[]);
   links.get(x).push([y,z]);
   const e=[Math.min(x,y),Math.max(x,y)].join(':');const a=edges.get(e)||[0,0];a[0]++;a[1]+=x<y?1:-1;edges.set(e,a)
  }
 }
 const bad=[],hist={};
 for(const [v,es] of links){
  const adj=new Map(),mult=new Map();
  for(const [a,b] of es){if(!adj.has(a))adj.set(a,new Set());if(!adj.has(b))adj.set(b,new Set());adj.get(a).add(b);adj.get(b).add(a);const k=[Math.min(a,b),Math.max(a,b)].join(':');mult.set(k,(mult.get(k)||0)+1)}
  const seen=new Set();let components=0;
  for(const a of adj.keys()){if(seen.has(a))continue;components++;const q=[a];seen.add(a);for(const n of q)for(const z of adj.get(n))if(!seen.has(z)){seen.add(z);q.push(z)}}
  const nonCycleDegree=[...adj.values()].filter(a=>a.size!==2).length,repeatEdges=[...mult.values()].filter(n=>n!==1).length;
  const good=components===1&&adj.size>=3&&nonCycleDegree===0&&repeatEdges===0&&es.length===adj.size;
  if(!good)bad.push({canonical_vertex:v,representative_source_vertex:canonical.indexOf(v),link_components:components,link_nodes:adj.size,link_edges:es.length,noncycle_degree:nonCycleDegree,repeated_link_edges:repeatEdges});
  hist[components]=(hist[components]||0)+1;
 }
 const edgeRecords=[...edges.values()],boundary=edgeRecords.filter(a=>a[0]===1).length,nonmanifold=edgeRecords.filter(a=>a[0]>2).length,winding=edgeRecords.filter(a=>a[0]===2&&a[1]!==0).length;
 const duplicateFaces=[...faceKeys.values()].reduce((s,c)=>s+Math.max(0,c-1),0);
 const edgeClosed=!badFaces&&!boundary&&!nonmanifold&&!winding&&!duplicateFaces;
 const chi=used.size-edges.size+idx.length/3;
 const closedOrientedVertexManifold=edgeClosed&&bad.length===0;
 if(closedOrientedVertexManifold){assert.equal((2-chi)%2,0);assert(chi<=2)}
 return {vertices:p.length/3,used_canonical_vertices:used.size,edges:edges.size,faces:idx.length/3,euler_characteristic:chi,edge_boundary:boundary,edge_nonmanifold:nonmanifold,winding_conflicts:winding,duplicate_faces:duplicateFaces,degenerate_faces:badFaces,link_component_histogram:hist,bad_vertex_links:bad,closed_edge_candidate:edgeClosed,closed_oriented_vertex_manifold:closedOrientedVertexManifold,signed_volume_coordinate_units3:volume6/6};
}
const tet=new Float64Array([0,0,0,1,0,0,0,1,0,0,0,1]),tf=new Uint32Array([0,2,1,0,1,3,1,2,3,2,0,3]);
const t=vertexLinks(tet,tf);assert(t.closed_oriented_vertex_manifold&&t.euler_characteristic===2&&Math.abs(t.signed_volume_coordinate_units3-1/6)<1e-15);
const open=vertexLinks(tet,tf.slice(0,9));assert(!open.closed_edge_candidate&&!open.closed_oriented_vertex_manifold);
const bow=new Float64Array([...tet,-1,0,0,0,-1,0,0,0,-1]),bf=new Uint32Array([...tf,0,4,5,0,6,4,4,6,5,5,6,0]);
const bt=vertexLinks(bow,bf);assert(bt.closed_edge_candidate&&!bt.closed_oriented_vertex_manifold&&bt.bad_vertex_links.some(x=>x.link_components===2));
const doubleFace=vertexLinks(tet,new Uint32Array([...tf,0,2,1]));assert(!doubleFace.closed_edge_candidate&&doubleFace.duplicate_faces===1);
// Frozen component partition; no geometric repair or new anatomical labels.
const sourceComponents=[];
for(const s of selected){
 const n=components(s,s.raw),r=components(s,s.p);
 assert.deepEqual(n.faceToComponent,r.faceToComponent,'source component identity drift');
 for(const c of n.rows){
  const faces=c.faces,vertices=[...new Set(faces.flatMap(i=>Array.from(s.idx.subarray(i*3,i*3+3))))].sort((a,b)=>a-b);
  const map=new Map(vertices.map((v,i)=>[v,i])),indices=Uint32Array.from(faces.flatMap(i=>Array.from(s.idx.subarray(i*3,i*3+3),v=>map.get(v))));
  sourceComponents.push({id:s.id+':'+c.id,part:s.id,s,component:c.id,faces,vertices,indices,raw:Float64Array.from(vertices.flatMap(i=>pt(s.raw,i))),rest:Float64Array.from(vertices.flatMap(i=>pt(s.p,i)))});
 }
}
assert.equal(sourceComponents.length,37);
const configs=[{id:'native',frame:'native'},{id:'shared-seed',frame:'seed'},{id:'registered-neutral',frame:'registered'},{id:'semantic-jaw-12',frame:'pose',jaw:12,yaw:0},{id:'semantic-jaw-22-yaw15',frame:'pose',jaw:22,yaw:15}];
const hn=skin.joints[up.j],partRows=[],pairRows=[];
function classify(c,p,rest,tol){
 const link=vertexLinks(rest,c.indices),a=audit([{id:c.id,actor:0,positions:p,restPositions:rest,indices:c.indices}],{...opts,tolerance_m:tol,self:true,between:false,containment_samples:0,max_candidate_pairs:250000,max_witnesses:0});
 const q=a.self[0];assert(q);
 return {closed_vertex_link:link.closed_oriented_vertex_manifold,self_complete:q.complete&&!a.coverage.budget_exhausted,self_crossings:q.strict_surface_crossings,self_coplanar:q.coplanar_overlaps_unresolved,eligible:link.closed_oriented_vertex_manifold&&q.complete&&!a.coverage.budget_exhausted&&!q.strict_surface_crossings&&!q.coplanar_overlaps_unresolved};
}
function signedAngle(point,p,ix){
 let a=0;
 for(let j=0;j<ix.length;j+=3){const v=Array.from(ix.subarray(j,j+3),i=>sub(pt(p,i),point)),l=v.map(x=>Math.hypot(...x));
 if(l.some(x=>x<1e-14))return null;
 const n=dot(v[0],cross(v[1],v[2])),d=l[0]*l[1]*l[2]+dot(v[0],v[1])*l[2]+dot(v[1],v[2])*l[0]+dot(v[2],v[0])*l[1];
 a+=2*Math.atan2(n,d);
 }return Math.abs(a)/(4*Math.PI);
}
for(const config of configs){
 clear();if(config.frame==='pose'){
  const c=compileDetailControls(m,{jawOpenDeg:config.jaw}),o=new Map(c.overrides);
  if(config.yaw){const a=config.yaw*Math.PI/360;o.set(hn,{mode:'add',rotation:[0,Math.sin(a),0,Math.cos(a)]})}
  m.setPoseOverrides(o);m.pose('standing',0)
 }
 const tol=config.frame==='seed'?opts.tolerance_m*scale0:opts.tolerance_m;
 const full=new Map(selected.map(s=>[s.id,config.frame==='native'?s.raw:config.frame==='seed'?s.seed:config.frame==='registered'?s.p:target(s)]));
 const c=sourceComponents.map(s=>{
  const p=Float64Array.from(s.vertices.flatMap(i=>pt(full.get(s.part),i))),rest=config.frame==='native'||config.frame==='seed'?p:s.rest;
  const g=classify(s,p,rest,tol);partRows.push({config:config.id,id:s.id,part:s.part,component:s.component,source_faces:s.faces,source_vertices:s.vertices.length,...g});
  return {...s,p,rest,box:box(p),g}
 });
 for(let i=0;i<c.length;i++)for(let j=i+1;j<c.length;j++){
  const a=c[i],b=c[j],gap=lower(a.box,b.box);assert(Math.abs(gap-independentlyBound(a.box,b.box))<1e-12);
  const base={config:config.id,a:a.id,b:b.id,part_a:a.part,part_b:b.part,tolerance:tol,gap,eligible_targets:[a.g.eligible,b.g.eligible]};
  if(gap>tol){pairRows.push({...base,status:'AABB_SEPARATED',complete:true,crossings:0,coplanar:0,witnesses:[],containment:[],positive_interior_samples:0,independent_disagreement:0});continue}
  const mesh=(v,actor)=>({id:v.id,actor,positions:v.p,restPositions:v.rest,indices:v.indices});
  const q=audit([mesh(a,0),mesh(b,1)],{...opts,tolerance_m:tol,self:true,between:true,containment_samples:32,max_candidate_pairs:500000,max_witnesses:64}),v=q.between[0];
  assert(v);const w=[];for(const x of v.witnesses)if(x.kind==='STRICT_SURFACE_CROSSING'){
   const ia=Array.from(a.indices.subarray(x.triangle_a*3,x.triangle_a*3+3)),ib=Array.from(b.indices.subarray(x.triangle_b*3,x.triangle_b*3+3));
   assert.deepEqual(ia,x.source_vertices_a);assert.deepEqual(ib,x.source_vertices_b);witness(a.p,ia,x.point_m);witness(b.p,ib,x.point_m);
   w.push({triangles:[a.faces[x.triangle_a],b.faces[x.triangle_b]],source_vertex_ids:[ia.map(k=>a.vertices[k]),ib.map(k=>b.vertices[k])],length:x.intersection_length_m})
  }
  const con=[];let positive=0,disagree=0;
  for(const z of q.containment){
   const source=z.source_mesh===a.id?a:b,target=z.target_mesh===a.id?a:b;
   const eligible=target.g.eligible&&z.status==='SAMPLED_CLOSED_SURFACE_INTERIOR';
   if(!eligible){con.push({source:source.id,target:target.id,status:'HELD_TARGET_GEOMETRY_OR_BUDGET',samples:0,inside:0,ambiguous:0,positive_witnesses:[]});continue}
   const pw=[];
   for(const u of z.witnesses){
    const ang=signedAngle(pt(source.p,u.vertex),target.p,target.indices);
    const checked=ang!==null&&Math.abs(ang-1)<1e-5;if(!checked)disagree++;
    pw.push({source_vertex:source.vertices[u.vertex],solid_angle_abs_turns:ang,independent_positive:checked})
   }
   positive+=z.interior_samples;
   con.push({source:source.id,target:target.id,status:'SAMPLED_INTERIOR_ONLY',samples:z.samples,inside:z.interior_samples,ambiguous:z.ambiguous_samples,positive_witnesses:pw})
  }
  const complete=v.complete&&!q.coverage.budget_exhausted;
  const status=disagree?'HELD_INTERIOR_ORACLE_DISAGREEMENT':v.strict_surface_crossings||positive?'OBSERVED_GEOMETRIC_INTERSECTION_OR_INTERIOR':!complete?'HELD_BUDGET':!a.g.eligible||!b.g.eligible||con.length!==2||con.some(x=>x.status!=='SAMPLED_INTERIOR_ONLY'||x.ambiguous)||v.coplanar_overlaps_unresolved?'HELD_TOPOLOGY_OR_AMBIGUITY':'NO_DEFECT_IN_SAMPLED_COMPONENT_SCREEN';
  pairRows.push({...base,status,complete,crossings:v.strict_surface_crossings,coplanar:v.coplanar_overlaps_unresolved,witnesses:w,containment:con,positive_interior_samples:positive,independent_disagreement:disagree})
 }
 clear();assert.equal(hash(original(lo.mesh,lo.part)),hash(lo.p));assert.equal(hash(original(up.mesh,up.part)),hash(up.p));assert.equal(hash(original(pa.mesh,pa.part)),hash(pa.p));assert.equal(hash(m.vertices(ext)),extHash);
}
assert.equal(hash(m.buffer),src);assert.equal(pairRows.length,configs.length*37*36/2);
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify({scope:'ACTUAL_DENTAL_INTERCOMPONENT_SAMPLED_PAIR_SCREEN_ONLY',source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_public_head:'230bb08e5669f9ee90612dfac71d915edd74e7e6',prior_blob:'b336d7a2e952eac119051f3f48f80353f344de03',source_pins:ref.sourcePins,registration_status:bind.receipt.registration,scale0,configs,partRows,pairRows,limits:['All source components and pair records retained, even unqualified ones. Strict crossings and bounded vertex interiors are observations, not penetration depth or physical solid/contact certification. Positive interior witnesses independently checked by oriented solid-angle sum; absent samples not clearance proof.','Exact-coordinate canonicalization diagnostic only; no welding, source repair, contact response or anatomical semantics. Source coordinates not archived.']},null,2)+'\n');
