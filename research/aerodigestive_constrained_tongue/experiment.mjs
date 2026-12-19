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

const rawdir=process.argv[4];assert(rawdir);await fs.mkdir(rawdir,{recursive:true});
const methods=['rigid','blend','gauss20','lap01','lap1','lap10','mix25','mix50','mix75'];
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
function area(p,a,b,c){const x=pt(p,a),u=pt(p,b).map((v,i)=>v-x[i]),v=pt(p,c).map((v,i)=>v-x[i]);return .5*Math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])}
function measure(s,p){let movement=0,edge=0,areaDelta=0,degenerate=0;const ef=[],af=[];for(let i=0;i<p.length/3;i++)movement=Math.max(movement,distance(pt(p,i),pt(s.p,i)));for(let k=0;k<s.idx.length;k+=3){const [a,b,c]=s.idx.subarray(k,k+3);for(const [e,[u,v]] of [[a,b],[b,c],[c,a]].entries()){const l=distance(pt(s.p,u),pt(s.p,v)),q=distance(pt(p,u),pt(p,v));edge=Math.max(edge,Math.abs(q-l));if(l>1e-7&&Math.abs(q/l-1)>.25)ef.push(k+e)}const ar=area(s.p,a,b,c),now=area(p,a,b,c);areaDelta=Math.max(areaDelta,Math.abs(now-ar));if(ar>1e-12){if(Math.abs(now/ar-1)>.5)af.push(k/3);if(now<1e-12)degenerate++}}
 return {max_move_m:movement,max_edge_delta_m:edge,max_area_delta_m2:areaDelta,edge_occurrence_flags:ef.length,area_flags:af.length,new_degenerate_faces:degenerate,ef,af}}
const poses=[{id:'jaw',ctl:{jawOpenDeg:20}},{id:'pucker',ctl:{faceUnits:{LipsKiss:.65}}},...['TongueOut','TongueUp','TongueDown'].flatMap(u=>[.3,.8].map(v=>({id:u+'-'+v,ctl:{faceUnits:{[u]:v}}}))),{id:'heldout-combined',ctl:{faceUnits:{TongueUp:.55,TongueLeft:.35,JawDrop:.25}}},{id:'heldout-right',ctl:{faceUnits:{TongueRight:.65,TongueDown:.25}}},{id:'heldout-left',ctl:{faceUnits:{TongueLeft:.65,TongueOut:.4}}}];
function response(base,p,ref){let aa=0,bb=0,ab=0;for(let i=0;i<base.length;i++){const a=p[i]-base[i],b=ref[i]-base[i];aa+=a*a;bb+=b*b;ab+=a*b}return {norm_ratio:bb>1e-20?Math.sqrt(aa/bb):null,cosine:aa>1e-20&&bb>1e-20?ab/Math.sqrt(aa*bb):null}}
async function rawFile(name,a){await fs.writeFile(path.join(rawdir,name),Buffer.from(a.buffer,a.byteOffset,a.byteLength))}
for(let k=0;k<parts.length;k++){await rawFile('p'+k+'.neutral',parts[k].p);await rawFile('p'+k+'.indices',parts[k].idx)}
const coords=new Map();for(let k=0;k<parts.length;k++)for(let i=0;i<parts[k].part.vertexCount;i++){const key=pt(parts[k].p,i).join(',');const a=coords.get(key)||[];a.push([k,i]);coords.set(key,a)}
const coincident=[...coords.values()].filter(a=>new Set(a.map(([k])=>k)).size>1);

const nodes=[...coords.values()],nodeOf=parts.map(s=>new Int32Array(s.part.vertexCount)),links=nodes.map(()=>new Set());
nodes.forEach((g,i)=>g.forEach(([k,j])=>nodeOf[k][j]=i));
for(const [k,s] of parts.entries())for(let j=0;j<s.idx.length;j+=3){const t=Array.from(s.idx.subarray(j,j+3),v=>nodeOf[k][v]);for(const [x,y] of [[t[0],t[1]],[t[1],t[2]],[t[2],t[0]]])if(x!==y){links[x].add(y);links[y].add(x)}}
const degree=links.map(x=>x.size),graphResiduals=[];
function allFields(pi){
 const fields=new Map(['rigid','blend','gauss20'].map(method=>[method,parts.map(s=>candidate(s,method))]));
 const ref=fields.get('blend'),g=fields.get('gauss20'),u0=new Float64Array(nodes.length*3);
 for(const [i,group] of nodes.entries()){
  const [k,v]=group[0];for(let c=0;c<3;c++)u0[i*3+c]=ref[k][v*3+c]-parts[k].p[v*3+c];
  for(const [j,w] of group)for(let c=0;c<3;c++)assert(Math.abs(ref[j][w*3+c]-parts[j].p[w*3+c]-u0[i*3+c])<1e-12);
 }
 for(const [method,lambda] of [['lap01',.1],['lap1',1],['lap10',10]]){
  let x=u0.slice();
  for(let it=0;it<40;it++){const y=new Float64Array(x.length);for(let n=0;n<nodes.length;n++)for(let c=0;c<3;c++){let sum=0;for(const j of links[n])sum+=x[j*3+c];y[n*3+c]=(u0[n*3+c]+lambda*sum)/(1+lambda*degree[n])}x=y}
  let residual=0;for(let n=0;n<nodes.length;n++)for(let c=0;c<3;c++){let sum=0;for(const j of links[n])sum+=x[j*3+c];residual=Math.max(residual,Math.abs((1+lambda*degree[n])*x[n*3+c]-lambda*sum-u0[n*3+c]))}
  assert(Number.isFinite(residual));if(pi!==null)graphResiduals.push({pose_index:pi,method,lambda,iterations:40,max_residual_m:residual});
  fields.set(method,parts.map((s,k)=>Float64Array.from(s.p,(v,i)=>{const u=x[nodeOf[k][Math.floor(i/3)]*3+i%3];return u===0?v:v+u})));
 }
 for(const [method,t] of [['mix25',.25],['mix50',.5],['mix75',.75]])fields.set(method,parts.map((s,k)=>Float64Array.from(s.p,(v,i)=>ref[k][i]===g[k][i]?ref[k][i]:(1-t)*ref[k][i]+t*g[k][i])));
 return fields;
}

const records=[],seams=[];for(const [pi,pose] of poses.entries()){
 clear();const c=compileDetailControls(m,pose.ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0);const ph=hash(m.vertices(ext));const fields=allFields(pi);
 for(const [k,s] of parts.entries()){
 const ref=fields.get('blend')[k],rm=measure(s,ref),es=new Set(rm.ef),as=new Set(rm.af);
 for(const method of methods){const q=fields.get(method)[k],v=measure(s,q);if(method==='rigid')assert(v.max_edge_delta_m<5e-6);
 const re=response(s.p,q,ref),newEdge=v.ef.filter(i=>!es.has(i)).length,newArea=v.af.filter(i=>!as.has(i)).length;
 const eligible=re.norm_ratio!==null&&re.norm_ratio>=.90&&re.cosine!==null&&re.cosine>=.98&&newEdge===0&&newArea===0&&v.new_degenerate_faces===0&&(v.edge_occurrence_flags<rm.edge_occurrence_flags||v.area_flags<rm.area_flags);
 const file='p'+k+'-pose'+pi+'-'+method+'.f64';await rawFile(file,q);
 const {ef,af,...metrics}=v;records.push({pose:pose.id,pose_index:pi,part_index:k,id:s.id,method,file,sha256:hash(q),...metrics,...re,new_edge_ids:newEdge,new_area_ids:newArea,eligible,exterior_changed:ph!==extHash})
 }}
 for(const method of methods){let max=0;for(const g of coincident){const [k,i]=g[0],x=pt(fields.get(method)[k],i);for(const [l,j] of g.slice(1))max=Math.max(max,distance(x,pt(fields.get(method)[l],j)))}if(method!=='rigid')assert(max<1e-12,'identical coordinates must share global field');seams.push({pose:pose.id,method,groups:coincident.length,max_delta_m:max})}
 clear();assert.equal(hash(m.vertices(ext)),extHash);const reset=allFields(null);for(const [k,s] of parts.entries()){for(const method of methods)assert.equal(hash(reset.get(method)[k]),hash(s.p));assert.equal(hash(original(s.mesh,s.part)),hash(s.p));assert.equal(hash(s.mesh.position.subarray(s.part.firstVertex*3,(s.part.firstVertex+s.part.vertexCount)*3)),s.source)}
}
assert.equal(hash(m.buffer),src);assert.equal(records.length,poses.length*parts.length*methods.length);
const report={scope:'ACTUAL_TONGUE_LOCAL_GRAPH_REGULARIZATION_CANDIDATES_ONLY',dataset,fixture,source_model_sha256:src,inventory_sha256:hash(inventoryBytes),prior_experiment_blob:'7070782b7e728ce1a96c059555361fe80094c992',graph_nodes:nodes.length,graph_edges:degree.reduce((a,b)=>a+b,0)/2,graphResiduals,source_pins:ref.sourcePins,parts:parts.map((s,k)=>({id:s.id,part_index:k,vertices:s.part.vertexCount,triangles:s.idx.length/3,neutral_sha256:hash(s.p),indices_sha256:hash(s.idx)})),methods,poses:poses.map(p=>p.id),records,seams,exact_cross_part_coordinate_groups:coincident.length,limits:['Local graph quadratic regularization, global interpolated comparators and finite fixed Jacobi iteration residual, not anatomically correct muscle/fibre attachments. No inferred seam from proximity. No source mutation.','Exploratory retention and indexed edge/area criteria relative to flawed nearest-two baseline, not clinical or physiological bounds. Raw admitted geometry used ephemerally for independent check, not included in evidence.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
