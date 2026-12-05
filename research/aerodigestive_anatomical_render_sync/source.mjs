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
// Actual source-bound measurement stream. No raw mesh or anatomical images emitted.
const s=parts[0],b=targets[0],ext0=m.vertices(ext).slice();
// Same neutral-derived head mask method as existing public gallery #295.
const ms=m.meshes[ext],ys=Array.from(ext0).filter((_,k)=>k%3===1),ymax=Math.max(...ys),ymin=Math.min(...ys),cut=ymax-(ymax-ymin)*.175;
const ids=Array.from({length:ms.count},(_,i)=>i).filter(i=>ext0[3*i+1]>=cut),lookup=new Map(ids.map((v,k)=>[v,k])),ix=[],orig=ms.displayIndices||ms.indices;
for(let k=0;k<orig.length;k+=3){const t=Array.from(orig.subarray(k,k+3));if(t.every(v=>lookup.has(v)))ix.push(...t.map(v=>lookup.get(v)))}
assert(ix.length>300&&ids.length>100);
const crop=p=>ids.flatMap(v=>pt(p,v));
const head=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='head'),lip=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='oris06');
assert(head!==undefined&&lip!==undefined);const front=Math.sign(m.worlds[lip][14]-m.worlds[head][14]);assert(front);
const cam=p=>{const a=box(p);return {center:a.lo.map((v,k)=>(v+a.hi[k])/2),span:Math.max(...a.hi.map((v,k)=>v-a.lo[k]))*1.50,front}};
const headCam=cam(crop(ext0)),oralCam=cam([...s.p,...b.p]),renderFrames=[];
const frames=[];const N=100,FPS=50;
function level(f,a,b,peak){return f>=a&&f<b?peak*Math.sin(Math.PI*(f-a+.5)/(b-a)):0}
const rms=(a,b)=>{assert.equal(a.length,b.length);let q=0;for(let i=0;i<a.length;i++)q+=(a[i]-b[i])**2;return Math.sqrt(q/(a.length/3))};
for(let i=0;i<N;i++){
 clear();const u=level(i,10,35,.80)+level(i,54,86,.52),j=level(i,10,35,.18)+level(i,54,86,.38),l=level(i,54,86,.25);
 const ctl={faceUnits:{TongueUp:u,JawDrop:j,TongueLeft:l}};
 if(u||j||l){const c=compileDetailControls(m,ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0)}
 const v=m.vertices(ext),t=candidate(s,'gauss20'),q=target(b),o=original(s.mesh,s.part);
 const a={frame:i,time_ms:i*1000/FPS,up:u,jaw:j,left:l,exterior_rms_m:rms(v,ext0),candidate_tongue_rms_m:rms(t,s.p),original_tongue_rms_m:rms(o,s.p),aabb_gap_m:lower(box(t),box(q))};
 assert(Object.values(a).every(Number.isFinite));frames.push(a);renderFrames.push({head:crop(v),tongue_original:Array.from(o),tongue_candidate:Array.from(t),palate:Array.from(q)});
 clear();assert.equal(hash(m.vertices(ext)),extHash);assert.equal(hash(candidate(s,'gauss20')),hash(s.p));assert.equal(hash(target(b)),hash(b.p));
}
assert.equal(hash(m.buffer),src);assert(frames.some(f=>f.exterior_rms_m>1e-7)&&frames.some(f=>f.candidate_tongue_rms_m>1e-7));
const maxima={exterior:Math.max(...frames.map(x=>x.exterior_rms_m)),tongue:Math.max(...frames.map(x=>x.candidate_tongue_rms_m))};
for(const f of frames){f.ext_meter=Math.round(100*f.exterior_rms_m/maxima.exterior);f.int_meter=Math.round(100*f.candidate_tongue_rms_m/maxima.tongue);f.original_meter=Math.min(100,Math.round(100*f.original_tongue_rms_m/maxima.tongue));assert(f.ext_meter>=0&&f.ext_meter<=100&&f.int_meter>=0&&f.int_meter<=100)}
assert(frames.filter(f=>f.up===0&&f.jaw===0&&f.left===0).every(f=>f.ext_meter===0&&f.int_meter===0));
await fs.writeFile(path.join(out,'source-frames.json'),JSON.stringify({scope:'ACTUAL_SOURCE_GEOMETRY_RENDER_DIAGNOSTIC_ONLY',dataset,fixture,source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_public_head:'a4d9cc65f6f6d9a16859715520002c6f15352ca6',prior_blob:'b4b96c4b664956b6e55d3d864dd3c72ace7eb227',source_pins:ref.sourcePins,parts:[s.id,b.id],fps:FPS,frames,maxima,limits:['Exact authored control and public source proxy geometry summaries only; Gaussian candidate is not anatomically qualified. AABB gap is not complete contact testing.','Raw public-admitted geometry scratch is ephemeral and excluded from evidence. Diagnostic sound derived from displacement meter, not human voice.']},null,2)+'\n');

assert(renderFrames.length===N);
const scratch=process.argv[4];assert(scratch&&path.isAbsolute(scratch)&&!path.resolve(scratch).startsWith(path.resolve(out)+path.sep));
await fs.writeFile(scratch,JSON.stringify({headCam,oralCam,indices:{head:ix,tongue:Array.from(s.idx),palate:Array.from(b.idx)},frames:renderFrames}));
await fs.writeFile(path.join(out,'render-source.json'),JSON.stringify({source_model_sha256:src,source_pins:ref.sourcePins,prior_public_head:'a8c2d849bc7273043c50cb4d661dbc2021f53395',prior_blob:'443057d4177fc0ba76c35b79ff3d5249d6f900b4',head_vertices:ids.length,head_triangles:ix.length/3,oral_parts:[s.id,b.id],oral_triangles:[s.idx.length/3,b.idx.length/3],head_index_sha256:hash(Uint32Array.from(ix)),oral_index_sha256:[hash(s.idx),hash(b.idx)],headCam,oralCam,render_input_sha256:hash(await fs.readFile(scratch)),scope:'SOURCE_DERIVED_RASTER_DIAGNOSTIC_NO_PHYSIOLOGY'},null,2)+'\n');
