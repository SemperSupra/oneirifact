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
// Read-only exact-source topology and attachment provenance, not anatomical attachment validation.
assert.equal(parts.length,3);assert.equal(targets.length,4);
function topology(p,idx,rest=p){
 const keys=new Map(),canon=[];for(let i=0;i<rest.length/3;i++){const k=pt(rest,i).join(',');if(!keys.has(k))keys.set(k,keys.size);canon.push(keys.get(k))}
 const edges=new Map(),parent=Array.from({length:keys.size},(_,i)=>i),faces=[],faceKeys=new Map();
 function root(i){while(parent[i]!==i)i=parent[i];return i}function union(a,b){parent[root(a)]=root(b)}
 let deg=0;for(let k=0;k<idx.length;k+=3){const ids=Array.from(idx.subarray(k,k+3)),v=ids.map(i=>canon[i]),q=ids.map(i=>pt(p,i));const ar=Math.hypot(...cross(sub(q[1],q[0]),sub(q[2],q[0])));deg+=ar<1e-14;
 const fk=v.slice().sort((a,b)=>a-b).join(',');faceKeys.set(fk,(faceKeys.get(fk)||0)+1);const es=[];
 for(let j=0;j<3;j++){const a=v[j],b=v[(j+1)%3],ek=[Math.min(a,b),Math.max(a,b)].join(',');union(a,b);if(!edges.has(ek))edges.set(ek,{count:0,balance:0,triangles:[]});const e=edges.get(ek);e.count++;e.balance+=a<b?1:-1;e.triangles.push(k/3);es.push(ek)}
 faces.push({ids,v,es,ar});
 }
 const vals=[...edges.values()],hist={};for(const e of vals)hist[e.count]=(hist[e.count]||0)+1;
 const summary={component_count:new Set(Array.from(idx,i=>root(canon[i]))).size,source_exact_coordinate_seam_vertices:p.length/3-keys.size,boundary_edges:vals.filter(e=>e.count===1).length,nonmanifold_edges:vals.filter(e=>e.count>2).length,inconsistent_winding_edges:vals.filter(e=>e.count===2&&e.balance!==0).length,degenerate_triangles:deg,edge_incidence_histogram:hist,duplicate_face_occurrences:[...faceKeys.values()].reduce((s,n)=>s+Math.max(0,n-1),0)};
 summary.closed_oriented_single_component=summary.component_count===1&&summary.boundary_edges===0&&summary.nonmanifold_edges===0&&summary.inconsistent_winding_edges===0&&deg===0;
 assert.equal(Object.entries(hist).reduce((s,[k,v])=>s+Number(k)*v,0),idx.length);
 return {summary,faces,edges};
}
function matchTopology(p,s){const a=topology(p,s.idx),r=audit([{id:s.id,actor:0,positions:p,indices:s.idx}],{...opts,self:false,between:false,containment_samples:0}).meshes[0].topology;
 for(const [k,v] of Object.entries(r))assert.equal(a.summary[k],v,'topology oracle '+s.id+' '+k);return a;
}
const partRows=[];
for(const s of [...parts,...targets]){
 const native=matchTopology(s.raw,s),neutral=matchTopology(s.p,s);
 const row=rows.get(s.id),a=s.part.attachment||{},hosts=new Map();
 for(let i=0;i<s.part.vertexCount;i++)for(let j=0;j<s.mesh.weights.length;j++)for(let k=0;k<4;k++){const v=(s.part.firstVertex+i)*4+k,w=s.mesh.weights[j][v];if(w>0){const ji=s.mesh.joints[j][v],name=m.doc.nodes[m.skins[s.mesh.skin].joints[ji]]?.name||'UNNAMED';hosts.set(name,(hosts.get(name)||0)+1)}}
 const attachment={method:a.method||null,joint_name:a.jointName||null,reviewed_host_id:a.reviewedHostSourceId||null,anatomical_attachment:a.anatomical_attachment||'UNSPECIFIED',component_attachment_count:(s.part.componentAttachments||[]).length,actual_positive_influence_occurrences:Object.fromEntries([...hosts].sort())};
 const candidates=[...channels.values()].map(x=>x.name).sort();
 partRows.push({id:s.id,source_names:row.names,source_category:row.category||null,primary_system:s.part.primarySystem,source_system:s.part.sourceSystem,vertices:s.p.length/3,triangles:s.idx.length/3,index_sha256:hash(s.idx),native_sha256:hash(s.raw),neutral_sha256:hash(s.p),native:native.summary,registered_neutral:neutral.summary,attachment,candidate_tongue_joints:candidates,source_semantic_status:'NAMED_ATLAS_SEGMENT_NOT_VERIFIED_PHYSICAL_CONTACT_OR_FIBRE_ATTACHMENT'});
}
const configs=[['neutral',{},'original'],['up-0.8-original',{faceUnits:{TongueUp:.8}},'original'],['up-0.8-gauss',{faceUnits:{TongueUp:.8}},'gauss20'],['held-combined-left',{faceUnits:{TongueUp:.8,TongueLeft:.25}},'gauss20'],['held-combined-right',{faceUnits:{TongueUp:.8,TongueRight:.25}},'gauss20']];
const s=parts.find(x=>x.id==='hra_0945_VH_F_ventral_tongue'),b=targets.find(x=>x.id==='hra_0435_VH_F_hard_palate');assert(s&&b);
const patchRows=[];
function patch(t,id){const f=t.faces[id];assert(f);const incident=f.es.map(e=>t.edges.get(e));return {triangle:id,vertex_ids:f.ids,edge_incidence:incident.map(x=>x.count),edge_balance:incident.map(x=>x.balance),one_ring_faces:[...new Set(incident.flatMap(x=>x.triangles))].sort((a,b)=>a-b),double_area_m2:f.ar}}
for(const [id,ctl,method] of configs){
 clear();if(Object.keys(ctl).length){const c=compileDetailControls(m,ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0)}
 const p=method==='original'?original(s.mesh,s.part):candidate(s,method),q=target(b),gap=lower(box(p),box(q));
 const t=topology(p,s.idx,s.p),u=topology(q,b.idx,b.p),rn=topology(s.raw,s.idx),rb=topology(b.raw,b.idx);
 const w=[];let status='AABB_SEPARATED',crossings=0,complete=true,inside=0;
 if(gap<=opts.tolerance_m){
 const r=audit([{id:s.id,actor:'tongue',positions:p,restPositions:s.p,indices:s.idx},{id:b.id,actor:'palate',positions:q,restPositions:b.p,indices:b.idx}],{...opts,max_witnesses:64});
 const x=r.between[0];crossings=x.strict_surface_crossings;complete=x.complete&&!r.coverage.budget_exhausted;inside=r.summary.interior_samples;
 status=crossings||inside?'OBSERVED_INTERSECTION':!complete?'HELD_BUDGET':'HELD_NO_CONTINUOUS_OR_SOLID_CERTIFICATE';
 for(const v of x.witnesses)if(v.kind==='STRICT_SURFACE_CROSSING'){const a=patch(t,v.triangle_a),z=patch(u,v.triangle_b);assert.deepEqual(a.vertex_ids,v.source_vertices_a);assert.deepEqual(z.vertex_ids,v.source_vertices_b);witness(p,a.vertex_ids,v.point_m);witness(q,z.vertex_ids,v.point_m);w.push({tongue:a,palate:z,native_tongue:patch(rn,v.triangle_a),native_palate:patch(rb,v.triangle_b),intersection_length_m:v.intersection_length_m});}
 }
 patchRows.push({id,method,gap_m:gap,crossings,inside,complete,status,witnesses:w});
 clear();assert.equal(hash(candidate(s,'gauss20')),hash(s.p));assert.equal(hash(target(b)),hash(b.p));assert.equal(hash(m.vertices(ext)),extHash);
}
assert.equal(hash(m.buffer),src);
assert(patchRows[0].status==='AABB_SEPARATED'&&patchRows[1].status==='AABB_SEPARATED'&&patchRows[2].crossings>0&&patchRows[2].witnesses.length>0);
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify({scope:'ACTUAL_ORAL_PATCH_SOURCE_SEMANTICS_AND_HOST_PROVENANCE_ONLY',source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_public_head:'a8c2d849bc7273043c50cb4d661dbc2021f53395',prior_blob:'443057d4177fc0ba76c35b79ff3d5249d6f900b4',source_pins:ref.sourcePins,registration_status:bind.receipt.registration,partRows,patchRows,limits:['Exact names and host metadata are provenance, not actual attachment/ligament/muscle physiology. No inferred repair or raw coordinates.','Strict surface witness and local edge incidence only, no continuous contact or penetration-depth claim.']},null,2)+'\n');
