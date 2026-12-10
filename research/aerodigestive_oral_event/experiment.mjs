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
// Same original pair and index identity across all frames; source similarity
// is a comparison coordinate frame, not anatomical landmark registration.
const configurations=[['native',{},'native'],['shared-seed',{},'seed'],['registered-neutral',{},'original'],...Array.from({length:16},(_,i)=>(i+1)/20).flatMap(a=>[['up-'+a.toFixed(2)+'-original',{faceUnits:{TongueUp:a}},'original'],['up-'+a.toFixed(2)+'-gauss',{faceUnits:{TongueUp:a}},'gauss20']])];
const records=[];let checksTotal=0;
function segmentHits(A,B,tol){
 const n=cross(sub(B[1],B[0]),sub(B[2],B[0])),len=Math.hypot(...n);if(len<1e-20)return [];
 const nn=n.map(x=>x/len),d=A.map(p=>dot(nn,sub(p,B[0]))),hits=[];
 for(let i=0;i<3;i++){const j=(i+1)%3;if(d[i]*d[j]>=0)continue;const a=d[i]/(d[i]-d[j]),q=A[i].map((x,k)=>x+a*(A[j][k]-x));
  const u=sub(B[1],B[0]),v=sub(B[2],B[0]),w=sub(q,B[0]),n2=dot(n,n);
  const beta=dot(cross(w,v),n)/n2,gamma=dot(cross(u,w),n)/n2;
  if(Math.min(beta,gamma,1-beta-gamma)>=-1e-6)hits.push(q)
 }return hits;
}
for(const [config,ctl,method] of configurations){
 clear();if(Object.keys(ctl).length){const c=compileDetailControls(m,ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0)}
 const rawFrame=method==='native'||method==='seed',tol=method==='seed'?opts.tolerance_m*scale0:opts.tolerance_m;
 const ts=targets.map(s=>({s,p:method==='native'?s.raw:method==='seed'?s.seed:target(s)}));
 for(const s of parts){
  const p=method==='native'?s.raw:method==='seed'?s.seed:method==='original'?original(s.mesh,s.part):candidate(s,method),A=box(p);
  for(const {s:b,p:q} of ts){
   const B=box(q),gap=lower(A,B);assert(Math.abs(gap-independentlyBound(A,B))<1e-12);
   const row={config,tongue:s.id,target:b.id,method,tol,gap,box_a:A,box_b:B,crossings:0,inside:0,coplanar:0,verified:0,witness_pairs:[],candidate_pairs:0,complete:false};
   if(gap>tol){records.push({...row,status:'AABB_SEPARATED',complete:true});continue}
   let r;try{r=audit([{id:s.id,actor:'tongue',positions:p,restPositions:rawFrame?p:s.p,indices:s.idx},{id:b.id,actor:'target',positions:q,restPositions:rawFrame?q:b.p,indices:b.idx}],{...opts,tolerance_m:tol,max_witnesses:8})}catch(e){records.push({...row,status:'HELD_SOURCE_REJECTED',error:String(e.message)});continue}
   const x=r.between[0];assert(x);
   let failed=0,verified=0;const pairs=[];
   for(const w of x.witnesses||[])if(w.kind==='STRICT_SURFACE_CROSSING'){
    const a=Array.from(s.idx.subarray(w.triangle_a*3,w.triangle_a*3+3)),z=Array.from(b.idx.subarray(w.triangle_b*3,w.triangle_b*3+3));
    assert.deepEqual(a,w.source_vertices_a);assert.deepEqual(z,w.source_vertices_b);
    try{
     witness(p,a,w.point_m);witness(q,z,w.point_m);
     const A=a.map(i=>pt(p,i)),B=z.map(i=>pt(q,i)),hits=[...segmentHits(A,B,tol),...segmentHits(B,A,tol)];
     let span=0;for(let i=0;i<hits.length;i++)for(let j=i+1;j<hits.length;j++)span=Math.max(span,distance(hits[i],hits[j]));
     assert(span>tol&&Math.abs(span-w.intersection_length_m)<Math.max(1e-8,tol*.01));
     verified++;pairs.push([w.triangle_a,w.triangle_b])
    }catch(e){failed++}
   }
   checksTotal+=verified;
   const complete=x.complete&&!r.coverage.budget_exhausted,qualified=r.meshes.every(m=>m.topology.closed_oriented_single_component)&&r.containment.length===2&&r.containment.every(c=>c.status==='SAMPLED_CLOSED_SURFACE_INTERIOR'&&!c.ambiguous_samples);
   const status=failed?'HELD_WITNESS_DISAGREEMENT':x.strict_surface_crossings||r.summary.interior_samples?'OBSERVED_INTERSECTION':!complete?'HELD_BUDGET':!qualified||x.coplanar_overlaps_unresolved||r.summary.strict_self_crossings?'HELD_TOPOLOGY_OR_AMBIGUITY':'SAMPLED_NO_DEFECT';
   records.push({...row,status,crossings:x.strict_surface_crossings,inside:r.summary.interior_samples,coplanar:x.coplanar_overlaps_unresolved,verified,witness_pairs:pairs,failed,complete,qualified,candidate_pairs:r.coverage.candidate_pairs})
  }
 }
 clear();assert.equal(hash(m.vertices(ext)),extHash);for(const s of parts){assert.equal(hash(original(s.mesh,s.part)),hash(s.p));assert.equal(hash(candidate(s,'gauss20')),hash(s.p))}for(const t of targets)assert.equal(hash(target(t)),hash(t.p));
}
assert.equal(hash(m.buffer),src);assert.equal(records.length,configurations.length*parts.length*targets.length);
const by=new Map(records.map(x=>[x.config+'|'+x.tongue+'|'+x.target,x]));
const attribution=[];for(const s of parts)for(const b of targets){
 const get=c=>by.get(c+'|'+s.id+'|'+b.id),a=get('native'),seed=get('shared-seed'),n=get('registered-neutral');
 const similarityAgreement=a.status===seed.status&&a.crossings===seed.crossings&&a.inside===seed.inside;
 const registration=n.status==='OBSERVED_INTERSECTION'?(a.status==='OBSERVED_INTERSECTION'&&seed.status==='OBSERVED_INTERSECTION'?'NATIVE_AND_REGISTERED_OBSERVED':a.status==='AABB_SEPARATED'&&seed.status==='AABB_SEPARATED'?'REGISTERED_OBSERVED_NATIVE_AABB_SEPARATED':'NEUTRAL_ORIGIN_UNRESOLVED'):'NEUTRAL_NOT_OBSERVED';
 const motion=configurations.slice(3).map(([config])=>{const x=get(config);return {config,status:x.status,origin:x.status==='OBSERVED_INTERSECTION'?(n.status==='OBSERVED_INTERSECTION'?'NEUTRAL_PAIR_ALREADY_OBSERVED':n.status==='AABB_SEPARATED'?'POSE_OBSERVED_NEUTRAL_AABB_SEPARATED':'POSE_OBSERVED_NEUTRAL_UNRESOLVED'):'POSE_NOT_OBSERVED'}});
 attribution.push({tongue:s.id,target:b.id,native:a.status,seed:seed.status,neutral:n.status,similarityAgreement,registration,motion});
}
const report={scope:'ACTUAL_FEMALE_ORAL_ACTIVATION_EVENT_SAMPLING_ONLY',dataset,fixture,source_model_sha256:src,inventory_sha256:hash(inventoryBytes),source_pins:ref.sourcePins,prior_blob:'f2674f60f4fc9ea62cce0522aa7a16d3d8d71e67',similarity_scale:scale0,configurations:configurations.map(x=>x[0]),parts:parts.map(x=>({id:x.id,raw_sha256:hash(x.raw),neutral_sha256:hash(x.p),indices_sha256:hash(x.idx)})),targets:targets.map(x=>({id:x.id,raw_sha256:hash(x.raw),neutral_sha256:hash(x.p),indices_sha256:hash(x.idx)})),records,attribution,checksTotal,limits:['Same-source native vs common similarity vs proxy display and sampled motion; not landmark validation or anatomy fusion. Observed pair transitions localize evidence, not causation from a missing sampled witness. No continuous, force or solid-clearance claim.','Actual triangle witness IDs retained; independent segment/triangle check performed in runner; no raw geometry exported. Holds preserved.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
// Readable two-row event diagnostic, preserving the original numerical evidence.
const colors={AABB_SEPARATED:'#8fbfa6',OBSERVED_INTERSECTION:'#b34b4b',SAMPLED_NO_DEFECT:'#90b0cf'};
const W=1150,H=226,esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const pair=attribution[0];assert.equal(attribution.length,1);
const status=c=>by.get(c+'|'+pair.tongue+'|'+pair.target).status;
let svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'"><rect width="100%" height="100%" fill="white"/><g fill="#202020" font-family="sans-serif" font-size="12"><text x="12" y="20" font-size="17">Female ventral tongue / hard palate — sampled activation</text><text x="12" y="40">Original source binding vs Gaussian20 candidate; not continuous clearance or anatomical acceptance.</text>';
for(const [i,c] of ['native','shared-seed','registered-neutral'].entries()){
 const x=12+i*235,s=status(c);svg+='<rect x="'+x+'" y="53" width="18" height="14" fill="'+(colors[s]||'#e3b46d')+'"/><text x="'+(x+23)+'" y="65">'+esc(c+' '+s)+'</text>';
}
const x0=174,step=56,cell=48;assert(x0+15*step+cell<W);
for(let i=0;i<16;i++){
 const a=((i+1)/20).toFixed(2),x=x0+i*step;
 svg+='<text x="'+(x+cell/2)+'" y="93" text-anchor="middle" font-size="11">'+a+'</text>';
 for(const [j,m] of ['original','gauss'].entries()){
  const y=102+j*37,s=status('up-'+a+'-'+m),letter=s==='AABB_SEPARATED'?'S':s==='OBSERVED_INTERSECTION'?'X':s==='SAMPLED_NO_DEFECT'?'N':'?';
  svg+='<rect x="'+x+'" y="'+y+'" width="'+cell+'" height="28" fill="'+(colors[s]||'#e3b46d')+'"><title>'+esc(a+' '+m+' '+s)+'</title></rect><text x="'+(x+cell/2)+'" y="'+(y+19)+'" text-anchor="middle" font-weight="bold">'+letter+'</text>';
 }
}
svg+='<text x="12" y="121">Original binding</text><text x="12" y="158">Gaussian 20 mm</text><text x="12" y="191">S = AABB separated   ? = unresolved / held   X = observed intersection   N = sampled no defect</text><text x="12" y="209">Source witness IDs and exact states are in receipt.json. Do not infer the first continuous contact time.</text></g></svg>';
await fs.writeFile(path.join(out,'source-frame-pair-matrix.svg'),svg);
