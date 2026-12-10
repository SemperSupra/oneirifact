import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {compileDetailControls} from '../../site/human/detail-controls.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [dataset,out]=process.argv.slice(2);assert(['male','female'].includes(dataset));await fs.mkdir(out,{recursive:true});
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
function candidate(s,method){const out=new Float64Array(s.p.length),pal=m.palettes[0];for(let i=0;i<s.part.vertexCount;i++){const x=pt(s.p,i),w=method==='rigid'?[[s.rigid,1]]:s.weights[i];let y=[0,0,0];for(const [j,g] of w){const now=pal.subarray(j.joint*16,j.joint*16+16),old=neutralPal[0].subarray(j.joint*16,j.joint*16+16);const a=now.every((v,k)=>v===old[k])?x:transform(now,transform(j.inverse_neutral,x));for(let k=0;k<3;k++)y[k]+=g*a[k]}
 if(w.every(([j])=>pal.subarray(j.joint*16,j.joint*16+16).every((v,k)=>v===neutralPal[0][j.joint*16+k])))y=x;
 out.set(y,i*3)}assert(out.every(Number.isFinite));return out}
function area(p,a,b,c){const x=pt(p,a),u=pt(p,b).map((v,i)=>v-x[i]),v=pt(p,c).map((v,i)=>v-x[i]);return .5*Math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])}
function measure(s,p){let movement=0,edge=0,areaDelta=0,edgeFlags=0,areaFlags=0,degenerate=0;for(let i=0;i<p.length/3;i++)movement=Math.max(movement,distance(pt(p,i),pt(s.p,i)));for(let k=0;k<s.idx.length;k+=3){const [a,b,c]=s.idx.subarray(k,k+3);for(const [u,v] of [[a,b],[b,c],[c,a]]){const l=distance(pt(s.p,u),pt(s.p,v)),q=distance(pt(p,u),pt(p,v));edge=Math.max(edge,Math.abs(q-l));if(l>1e-7&&Math.abs(q/l-1)>.25)edgeFlags++}const ar=area(s.p,a,b,c),now=area(p,a,b,c);areaDelta=Math.max(areaDelta,Math.abs(now-ar));if(ar>1e-12){if(Math.abs(now/ar-1)>.5)areaFlags++;if(now<1e-12)degenerate++}}
 return {max_move_m:movement,max_edge_delta_m:edge,max_area_delta_m2:areaDelta,edge_occurrence_flags:edgeFlags,area_flags:areaFlags,new_degenerate_faces:degenerate}}
const poses=[{id:'jaw',ctl:{jawOpenDeg:20}},{id:'pucker',ctl:{faceUnits:{LipsKiss:.65}}},...['TongueOut','TongueUp','TongueDown'].flatMap(u=>[.3,.8].map(v=>({id:u+'-'+v,ctl:{faceUnits:{[u]:v}}}))),{id:'heldout-combined',ctl:{faceUnits:{TongueUp:.55,TongueLeft:.35,JawDrop:.25}}}];
const records=[];for(const pose of poses){clear();const c=compileDetailControls(m,pose.ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0);const ph=hash(m.vertices(ext));for(const s of parts){for(const method of ['original','rigid','blend']){const q=method==='original'?original(s.mesh,s.part):candidate(s,method),v=measure(s,q);if(method==='rigid')assert(v.max_edge_delta_m<5e-6,'single-joint rigid invariant failed');records.push({pose:pose.id,id:s.id,method,...v,exterior_changed:ph!==extHash})}}
 clear();assert.equal(hash(m.vertices(ext)),extHash);for(const s of parts){assert.equal(hash(candidate(s,'rigid')),hash(s.p));assert.equal(hash(candidate(s,'blend')),hash(s.p));assert.equal(hash(original(s.mesh,s.part)),hash(s.p));assert.equal(hash(s.mesh.position.subarray(s.part.firstVertex*3,(s.part.firstVertex+s.part.vertexCount)*3)),s.source)}}
assert.equal(hash(m.buffer),src);assert.equal(records.length,poses.length*parts.length*3);
const active=records.filter(x=>x.pose.startsWith('Tongue')||x.pose==='heldout-combined');assert(active.some(x=>x.method!=='original'&&x.max_move_m>1e-6),'No transferred movement');
const report={scope:'ACTUAL_ATLAS_TONGUE_NEUTRAL_RELATIVE_KINEMATIC_CANDIDATE_ONLY',dataset,fixture,source_model_sha256:src,inventory_sha256:hash(inventoryBytes),source_pins:ref.sourcePins,joints:joints.map(({inverse_neutral,...x})=>x),parts:parts.map(s=>({id:s.id,name:s.name,vertices:s.part.vertexCount,triangles:s.idx.length/3,neutral_sha256:hash(s.p),rigid_joint:s.rigid.name,host:s.part.attachment?.jointName||null})),records,limits:['Exact atlas identities, actual rig controls and derived neutral-relative transfer. Nearest joint centers do not prove anatomical attachments or physiological tongue shape.','No muscle, contact, lumen, speech or production acceptance. Female compartment seams unverified, male cluster not individual muscles. Edge and area flags are diagnostic thresholds, not clinical tolerances.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const summary=['original','rigid','blend'].map(method=>{const a=active.filter(x=>x.method===method);return {method,cells:a.length,moved:a.filter(x=>x.max_move_m>1e-6).length,max_move_m:Math.max(...a.map(x=>x.max_move_m)),max_edge_delta_m:Math.max(...a.map(x=>x.max_edge_delta_m)),edge_flags:a.reduce((s,x)=>s+x.edge_occurrence_flags,0),area_flags:a.reduce((s,x)=>s+x.area_flags,0),new_degenerate:a.reduce((s,x)=>s+x.new_degenerate_faces,0)}});
console.log(JSON.stringify({scope:report.scope,dataset,parts:parts.length,joints:joints.map(x=>x.name),records:records.length,summary}));
