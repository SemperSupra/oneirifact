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
const parts=specs.filter(([id])=>id==='hra_0945_VH_F_ventral_tongue').map(([id,name])=>{const r=rows.get(id),l=loc.get(id);assert(r&&l&&r.names.includes(name),'Exact source identity mismatch '+id);const {mesh,part}=l;assert.equal(mesh.skin,0);const p=original(mesh,part),idx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);assert(idx.every(x=>x<part.vertexCount));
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
const targets=tSpec.filter(([id])=>id==='hra_0435_VH_F_hard_palate').map(([id,name,host])=>{const r=rows.get(id),l=loc.get(id);assert(r&&l&&r.names.includes(name),'identity '+id);const {mesh,part}=l,p=original(mesh,part),idx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),x=>x-part.firstVertex);assert(idx.every(x=>x<part.vertexCount));let j=null;if(host!=='native'){const found=skin.joints.map((node,i)=>({node,i})).filter(x=>m.doc.nodes[x.node].name===host);assert.equal(found.length,1);j=found[0].i}return {id,name,host,mesh,part,p,idx,j,old:j===null?null:inverseMatrix(neutralPal[0].subarray(j*16,j*16+16))}});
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
// Conservative plane feasibility screen, NOT physical tissue contact.
// Source geometry remains ephemeral. Freeze orientation from neutral AABB only.
assert.equal(parts.length,1);assert.equal(targets.length,1);
const s=parts[0],b=targets[0],A0=box(s.p),B0=box(b.p);
const orientations=[];
for(let axis=0;axis<3;axis++)for(const sign of [-1,1]){
 const gap=sign===1?B0.lo[axis]-A0.hi[axis]:A0.lo[axis]-B0.hi[axis];
 orientations.push({axis,sign,gap});
}
orientations.sort((a,b)=>b.gap-a.gap||a.axis-b.axis||a.sign-b.sign);
const {axis,sign,gap:neutralGap}=orientations[0],margin=2e-4;assert(neutralGap>margin);
const bound=q=>{const B=box(q);return (sign===1?B.lo[axis]:-B.hi[axis])-margin};
const coord=(p,i)=>sign*p[3*i+axis];
const groups=[],lookup=new Map(),index=[];
for(let i=0;i<s.p.length/3;i++){
 const key=pt(s.p,i).join(',');if(!lookup.has(key)){lookup.set(key,groups.length);groups.push({members:[],adj:new Set()})}
 const k=lookup.get(key);groups[k].members.push(i);index.push(k);
}
for(let i=0;i<s.idx.length;i+=3){const v=Array.from(s.idx.subarray(i,i+3),j=>index[j]);for(let k=0;k<3;k++){const a=v[k],b=v[(k+1)%3];if(a!==b){groups[a].adj.add(b);groups[b].adj.add(a)}}}
const area=(p,a,b,c)=>.5*Math.hypot(...cross(sub(pt(p,b),pt(p,a)),sub(pt(p,c),pt(p,a))));
function shape(p){
 const ef=[],af=[];let deg=0,maxEdge=0,maxArea=0;
 for(let k=0;k<s.idx.length;k+=3){const [a,b,c]=s.idx.subarray(k,k+3);
 for(const [j,[u,v]] of [[a,b],[b,c],[c,a]].entries()){const l=distance(pt(s.p,u),pt(s.p,v)),q=distance(pt(p,u),pt(p,v));maxEdge=Math.max(maxEdge,Math.abs(q-l));if(l>1e-7&&Math.abs(q/l-1)>.25)ef.push(k+j)}
 const ar=area(s.p,a,b,c),q=area(p,a,b,c);maxArea=Math.max(maxArea,Math.abs(q-ar));if(ar>1e-12){if(Math.abs(q/ar-1)>.5)af.push(k/3);if(q<1e-12)deg++}
 }return {ef,af,deg,maxEdge,maxArea};
}
function retention(p,base){
 let aa=0,bb=0,ab=0,cc=0;const norms=[];
 for(let i=0;i<s.p.length/3;i++){let q=0;for(let j=0;j<3;j++){const k=i*3+j,u=p[k]-s.p[k],v=base[k]-s.p[k];aa+=u*u;bb+=v*v;ab+=u*v;cc+=(u-v)**2;q+=v*v}norms.push(q)}
 const sorted=norms.slice().sort((a,b)=>a-b),threshold=sorted[Math.floor(.75*(sorted.length-1))];
 let la=0,lb=0,n=0;for(let i=0;i<norms.length;i++)if(norms[i]>=threshold){n++;for(let j=0;j<3;j++){const k=i*3+j;la+=(p[k]-s.p[k])**2;lb+=(base[k]-s.p[k])**2}}
 return {norm_ratio:bb>1e-20?Math.sqrt(aa/bb):null,cosine:aa>1e-20&&bb>1e-20?ab/Math.sqrt(aa*bb):null,top_quartile_ratio:lb>1e-20?Math.sqrt(la/lb):null,correction_rms_m:Math.sqrt(cc/(s.p.length/3)),support_vertices:n,baseline_rms_m:Math.sqrt(bb/(s.p.length/3))};
}
const poses=[
 ...[.25,.4,.45,.6,.75,.8].map(a=>({id:'train-up-'+a,split:'train',ctl:{faceUnits:{TongueUp:a}}})),
 ...[.35,.55,.65,.7,.85,.9].map(a=>({id:'held-up-'+a,split:'held',ctl:{faceUnits:{TongueUp:a}}})),
 {id:'held-combined-left',split:'held',ctl:{faceUnits:{TongueUp:.8,TongueLeft:.25}}},
 {id:'held-combined-right',split:'held',ctl:{faceUnits:{TongueUp:.8,TongueRight:.25}}},
 {id:'neutral',split:'control',ctl:{}}
];
const methods=['gauss20','global-scale','point-project','graph-1','graph-10','graph-100'];
const records=[];const counts={};let strictVertexChecks=0;
for(const pose of poses){
 clear();if(Object.keys(pose.ctl).length){const c=compileDetailControls(m,pose.ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0)}
 const raw=candidate(s,'gauss20'),q=target(b),lim=bound(q),baseShape=shape(raw),oldEdge=new Set(baseShape.ef),oldArea=new Set(baseShape.af);
 const caps=groups.map(g=>Math.min(...g.members.map(i=>lim-coord(raw,i))));
 const feasibleNeutral=Array.from({length:s.p.length/3},(_,i)=>coord(s.p,i)<=lim+1e-12).every(Boolean);
 let scale=1;if(feasibleNeutral)for(let i=0;i<s.p.length/3;i++){const x=coord(s.p,i),y=coord(raw,i);if(y>x)scale=Math.min(scale,(lim-x)/(y-x))}
 scale=Math.max(0,Math.min(1,scale));
 for(const method of methods){
  let p=raw.slice(),residual=null,iterations=0,held=null;
  if(method==='global-scale'){
   if(!feasibleNeutral)held='NEUTRAL_NOT_FEASIBLE';
   else for(let j=0;j<p.length;j++)p[j]=s.p[j]+scale*(raw[j]-s.p[j]);
  }else if(method==='point-project'||method.startsWith('graph-')){
   const lambda=method==='point-project'?0:Number(method.split('-')[1]);
   let x=caps.map(v=>Math.min(0,v));
   const update=(x,k)=>Math.min(caps[k],lambda*[...groups[k].adj].reduce((a,j)=>a+x[j],0)/(1+lambda*groups[k].adj.size));
   if(lambda)for(let it=0;it<160;it++){x=x.map((_,k)=>update(x,k));iterations++}
   residual=Math.max(...x.map((v,k)=>Math.abs(v-update(x,k))));
   for(let i=0;i<index.length;i++)p[3*i+axis]+=sign*x[index[i]];
  }
  assert(p.every(Number.isFinite));
  // Independent per-vertex signed-plane and per-triangle convex-hull witnesses.
  let tMax=-Infinity,pMin=Infinity;
  for(let i=axis;i<p.length;i+=3)tMax=Math.max(tMax,sign*p[i]);
  for(let i=axis;i<q.length;i+=3)pMin=Math.min(pMin,sign*q[i]);
  const signedGap=pMin-tMax;
  const cert=signedGap>=margin-1e-12;
  if(cert){for(let k=0;k<s.idx.length;k++){assert(coord(p,s.idx[k])<=pMin-margin+1e-12);strictVertexChecks++}
   for(let k=0;k<b.idx.length;k++){assert(coord(q,b.idx[k])>=tMax+margin-1e-12);strictVertexChecks++}}
  const boundsGap=lower(box(p),box(q));if(cert)assert(boundsGap>=margin-1e-12);
  let seam=0;for(const g of groups)for(const i of g.members)seam=Math.max(seam,distance(pt(p,i),pt(p,g.members[0])));
  const sh=shape(p),ret=retention(p,raw),newE=sh.ef.filter(i=>!oldEdge.has(i)),newA=sh.af.filter(i=>!oldArea.has(i));
  const eligible=cert&&!held&&ret.norm_ratio!==null&&ret.norm_ratio>=.90&&ret.cosine>=.98&&ret.top_quartile_ratio>=.90&&newE.length===0&&newA.length===0&&sh.deg===0&&seam<1e-12;
  records.push({pose:pose.id,split:pose.split,method,held,plane_axis:axis,plane_sign:sign,margin_m:margin,target_min_m:pMin,tongue_max_m:tMax,signed_gap_m:signedGap,aabb_gap_m:boundsGap,certified_sampled_plane:cert,global_scale:method==='global-scale'?scale:null,graph_iterations:iterations,graph_fixed_point_residual_m:residual,edge_flags:sh.ef.length,area_flags:sh.af.length,new_edge_ids:newE,new_area_ids:newA,degenerate_faces:sh.deg,max_edge_delta_m:sh.maxEdge,max_area_delta_m2:sh.maxArea,seam_max_m:seam,...ret,eligible});
 }
 clear();assert.equal(hash(m.vertices(ext)),extHash);assert.equal(hash(candidate(s,'gauss20')),hash(s.p));assert.equal(hash(target(b)),hash(b.p));
}
assert.equal(hash(m.buffer),src);assert.equal(records.length,poses.length*methods.length);
const neg=records.find(r=>r.pose==='train-up-0.8'&&r.method==='gauss20');assert(neg&&!neg.certified_sampled_plane,'previous known candidate penetration must violate separator');
const control=records.filter(r=>r.pose==='neutral');assert(control.every(r=>r.certified_sampled_plane&&r.correction_rms_m===0));
const report={scope:'ACTUAL_ORAL_CONSERVATIVE_PLANE_CANDIDATES_ONLY',dataset,fixture,source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_public_head:'a4d9cc65f6f6d9a16859715520002c6f15352ca6',prior_blob:'b4b96c4b664956b6e55d3d864dd3c72ace7eb227',source_pins:ref.sourcePins,parts:[s.id,b.id],source_index_hashes:[hash(s.idx),hash(b.idx)],vertices:s.p.length/3,triangles:s.idx.length/3,groups:groups.length,coincident_groups:groups.filter(g=>g.members.length>1).length,plane:{axis,sign,neutralGap,margin},strictVertexChecks,methods,poses,records,limits:['The frozen separating half-space is sufficient for sampled pair disjointness only; conservative rejection can suppress legitimate motion. Not an anatomical interface or physiological contact model.','No global or continuous nonpenetration, no force/tissue/attachment validation. No raw geometry exported. Shape thresholds are exploratory, retention relative to flawed Gaussian baseline.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
