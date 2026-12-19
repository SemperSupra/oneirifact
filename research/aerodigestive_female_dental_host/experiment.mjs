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
// Exact admitted female arch host hypotheses. Source-owned pose controls; no anatomical repair.
const lo=targets.find(s=>s.id==='hra_0854_VH_F_set_of_lower_jaw_teeth'),up=targets.find(s=>s.id==='hra_0855_VH_F_set_of_upper_jaw_teeth'),pa=targets.find(s=>s.id==='hra_0435_VH_F_hard_palate');assert(lo&&up&&pa);
const hj=up.j,jj=lo.j,hn=skin.joints[hj];assert.equal(m.doc.nodes[hn].name,'head');assert.equal(m.doc.nodes[skin.joints[jj]].name,'jaw');
const joint=(name)=>{const a=skin.joints.map((node,i)=>({node,i})).filter(x=>m.doc.nodes[x.node].name===name);assert.equal(a.length,1);return a[0].i};
const neck=joint('neck03');const hostNames=['head','jaw','neck03'];
const parts3=[lo,up,pa],topology=parts3.map(s=>({id:s.id,source_host:s.part.attachment?.jointName,attachment:s.part.attachment?.anatomical_attachment,vertices:s.p.length/3,triangles:s.idx.length/3,index_sha256:hash(s.idx),neutral_sha256:hash(s.p),native:audit([{id:s.id,actor:0,positions:s.raw,indices:s.idx}],{...opts,self:false,between:false,containment_samples:0}).meshes[0].topology}));
assert.equal(topology[0].source_host,'neck03');assert.equal(topology[1].source_host,'neck03');assert.equal(topology[2].source_host,'head');assert(topology.every(s=>s.attachment==='UNQUALIFIED'));
const methods=[{id:'original',lower:null,upper:null},{id:'semantic',lower:jj,upper:hj},{id:'reversed',lower:hj,upper:jj},{id:'both-head',lower:hj,upper:hj}];
const configs=[{id:'neutral',jaw:0,yaw:0,split:'control'},...[5,10,15,20,25].map(jaw=>({id:'jaw-'+jaw,jaw,yaw:0,split:'train'})),{id:'held-yaw-left',jaw:0,yaw:-15,split:'held'},{id:'held-yaw-right',jaw:0,yaw:15,split:'held'},{id:'held-jaw-left',jaw:12,yaw:-15,split:'held'},{id:'held-jaw-right',jaw:22,yaw:15,split:'held'}];
const pose=(c)=>{clear();const ct=compileDetailControls(m,{jawOpenDeg:c.jaw}),o=new Map(ct.overrides);if(c.yaw){const a=c.yaw*Math.PI/360;o.set(hn,{mode:'add',rotation:[0,Math.sin(a),0,Math.cos(a)]})}m.setPoseOverrides(o);m.pose('standing',0)};
const neutralMatrix=j=>neutralPal[0].subarray(j*16,j*16+16);
const current=j=>m.palettes[0].subarray(j*16,j*16+16);
function byHost(s,j){if(j===null)return original(s.mesh,s.part);const old=neutralMatrix(j),now=current(j);if(now.every((x,k)=>x===old[k]))return s.p.slice();const inv=inverseMatrix(old),p=new Float64Array(s.p.length);for(let i=0;i<p.length/3;i++)p.set(transform(now,transform(inv,pt(s.p,i))),3*i);return p}
function inRestHead(p){const inv=inverseMatrix(current(hj)),n=neutralMatrix(hj),o=new Float64Array(p.length);for(let i=0;i<o.length/3;i++)o.set(transform(n,transform(inv,pt(p,i))),3*i);return o}
function stats(s,p){let rr=0,mm=0,edge=0;const local=inRestHead(p);for(let i=0;i<p.length/3;i++){const e=distance(pt(local,i),pt(s.p,i));rr+=e*e;mm=Math.max(mm,e)}
 for(let i=0;i<s.idx.length;i+=3){const v=Array.from(s.idx.subarray(i,i+3));for(let k=0;k<3;k++){const a=v[k],b=v[(k+1)%3];edge=Math.max(edge,Math.abs(distance(pt(p,a),pt(p,b))-distance(pt(s.p,a),pt(s.p,b))))}}
 return {head_relative_rms_m:Math.sqrt(rr/(p.length/3)),head_relative_max_m:mm,rigid_edge_error_m:edge}}
function pair(a,p,b,q){const A=box(p),B=box(q),gap=lower(A,B);assert(Math.abs(gap-independentlyBound(A,B))<1e-12);
 if(gap>opts.tolerance_m)return {gap_m:gap,status:'AABB_SEPARATED',crossings:0,witnesses:[],complete:true};
 const r=audit([{id:a.id,actor:0,positions:p,restPositions:a.p,indices:a.idx},{id:b.id,actor:1,positions:q,restPositions:b.p,indices:b.idx}],{...opts,self:false,between:true,containment_samples:0,max_candidate_pairs:250000,max_witnesses:16});
 const x=r.between[0];assert(x);const witnesses=[];for(const w of x.witnesses)if(w.kind==='STRICT_SURFACE_CROSSING'){const ia=Array.from(a.idx.subarray(w.triangle_a*3,w.triangle_a*3+3)),ib=Array.from(b.idx.subarray(w.triangle_b*3,w.triangle_b*3+3));assert.deepEqual(ia,w.source_vertices_a);assert.deepEqual(ib,w.source_vertices_b);witness(p,ia,w.point_m);witness(q,ib,w.point_m);witnesses.push([w.triangle_a,w.triangle_b])}
 return {gap_m:gap,status:x.strict_surface_crossings?'OBSERVED_INTERSECTION':!x.complete||r.coverage.budget_exhausted?'HELD_BUDGET':'HELD_NO_SOLID_OR_CONTINUOUS_CERTIFICATE',crossings:x.strict_surface_crossings,witnesses,complete:x.complete&&!r.coverage.budget_exhausted}}
const records=[];const EPS=5e-6,MIN=1e-4;
for(const c of configs){pose(c);for(const method of methods){
 const p=byHost(lo,method.lower),q=byHost(up,method.upper),r=original(pa.mesh,pa.part);
 const a=stats(lo,p),b=stats(up,q),k=stats(pa,r);
 const wantLower=c.jaw>0?a.head_relative_rms_m>=MIN:a.head_relative_max_m<=EPS;
 const eligible=wantLower&&b.head_relative_max_m<=EPS&&k.head_relative_max_m<=EPS&&Math.max(a.rigid_edge_error_m,b.rigid_edge_error_m,k.rigid_edge_error_m)<=EPS;
 records.push({pose:c.id,split:c.split,jaw_deg:c.jaw,yaw_deg:c.yaw,method:method.id,lower:a,upper:b,palate:k,semantic_kinematic_gate:eligible,cross_arch:pair(lo,p,up,q),upper_palate:pair(up,q,pa,r)});
 }
 clear();assert.equal(hash(original(lo.mesh,lo.part)),hash(lo.p));assert.equal(hash(original(up.mesh,up.part)),hash(up.p));assert.equal(hash(original(pa.mesh,pa.part)),hash(pa.p));assert.equal(hash(m.vertices(ext)),extHash);
}
assert.equal(hash(m.buffer),src);assert.equal(records.length,configs.length*methods.length);
const report={scope:'ACTUAL_FEMALE_DENTAL_HOST_KINEMATIC_HYPOTHESES_ONLY',source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_public_head:'06f0cc4c2802f1e24155fa5bbbda51e31b997704',prior_blob:'baaeac4b5d564c3248cf16044aa85a436ac27a7c',source_pins:ref.sourcePins,registration_status:bind.receipt.registration,topology,thresholds:{invariance_m:EPS,lower_motion_min_m:MIN},configs,methods:methods.map(x=>x.id),records,limits:['Named source-arch host hypothesis and source jaw rotation proxy only, no verified anatomical landmarks, TMJ, bite, contact forces or physiology.','No solid/continuous clearance from absent sampled intersections. Source is unchanged; open/nonmanifold and multi-component topology holds remain.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
