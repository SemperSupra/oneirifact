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
const out=process.argv[2]||'oral-articulation-evidence';await fs.mkdir(out,{recursive:true});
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
const originalAuthored=mapPose('original'),candidateAuthored=mapPose('candidate');
const drift=all.map(s=>({id:s.id,host:s.host,authored_neutral_host_change_m:maxDelta(originalAuthored.get(s.id),candidateAuthored.get(s.id))}));
pose(0);const orig0=mapPose('original'),cand0=mapPose('candidate');
const observations=[],products=[];
async function exportObj(name,mode,now){
 let offset=0;const lines=['# Actual admitted source display geometry; derived articulation diagnostic only; metres.'];
 for(const s of all){
  lines.push('o '+s.id+'_'+s.host+'_'+s.role);const p=now.get(s.id);
  for(let v=0;v<p.length/3;v++)lines.push('v '+pt(p,v).map(x=>x.toFixed(9)).join(' '));
  for(let i=0;i<s.indices.length;i+=3)lines.push('f '+[s.indices[i],s.indices[i+1],s.indices[i+2]].map(x=>offset+x+1).join(' '));
  offset+=s.part.vertexCount;
 }
 const body=lines.join('\n')+'\n',file=name+'-'+mode+'.obj';await fs.writeFile(path.join(out,file),body);products.push({file,sha256:hash(body),parts:all.length,vertices:offset,faces:all.reduce((n,s)=>n+s.indices.length/3,0)});
}
for(const [degrees,yaw] of [[0,0],[5,0],[10,0],[20,0],[25,0],[0,15],[20,15]]){
 pose(degrees,yaw);const a=mapPose('original'),b=mapPose('candidate');
 const om=geometryMetrics(orig0,a),cm=geometryMetrics(cand0,b);
 assert(cm.max_within_part_edge_change_m<5e-6&&cm.max_same_arch_centroid_distance_change_m<5e-6,'Rigid arch invariant failed');
 if(!yaw&&degrees>0){
  assert(cm.rows.filter(r=>r.host==='head').every(r=>r.max_movement_m<2e-6),'Jaw must not move maxilla/upper teeth');
  assert(cm.rows.filter(r=>r.host==='jaw'&&r.role!=='gingiva-rigid-proxy').every(r=>r.max_movement_m>1e-5),'Mandible/lower teeth must follow jaw');
 }
 const gaps=[['FJ1258','FJ1265'],['FJ1272','FJ1279'],['FJ1254','FJ1261'],['FJ1268','FJ1276']];
 observations.push({degrees,head_yaw_deg:yaw,original:om,candidate:cm,original_gaps:gaps.map(([x,y])=>sampleGap(a,x,y)),candidate_gaps:gaps.map(([x,y])=>sampleGap(b,x,y))});
 if(!yaw&&[0,20].includes(degrees)){await exportObj('jaw-'+degrees,'original',a);await exportObj('jaw-'+degrees,'candidate',b)}
 const h=hash(model.vertices(model.meshes.findIndex(m=>m.skin===0)));pose(degrees,yaw);assert.equal(hash(model.vertices(model.meshes.findIndex(m=>m.skin===0))),h);
}
pose(0);for(const s of all){assert.equal(hash(posed(s,'candidate')),hash(cand0.get(s.id)));assert.equal(hash(s.positions),s.position_sha256)}
assert.equal(hash(model.buffer),sourceHash);
const report={schema:'oneirifact.rdte.oral-articulation/v1',source_model_sha256:sourceHash,inventory_sha256:hash(inventoryBytes),scope:'EXACT_SOURCE_ID_RIGID_ATTACHMENT_CANDIDATE_ONLY',parts:all.map(({mesh,part,positions,indices,...s})=>s),neutral_host_change:drift,observations,products,limits:['No native source or weights changed; all geometry uses already registered approximate display surfaces.','Single male adult source reference only; female and life-stage fit held. Gingiva is a rigid proxy, not soft tissue.','Existing jaw pivot is a rig helper, not registered TMJ condyles/disc/translation. Sampled vertex distance is unsigned, not contact or triangle collision. No tongue or muscle mechanics.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const at20=observations.find(x=>x.degrees===20&&x.head_yaw_deg===0);
console.log(JSON.stringify({scope:report.scope,parts:all.length,teeth:28,pose_count:observations.length,products:products.length,max_neutral_host_change_m:Math.max(...drift.map(r=>r.authored_neutral_host_change_m)),at20:{original_mandible_m:at20.original.rows.find(r=>r.id==='FJ3289').max_movement_m,candidate_mandible_m:at20.candidate.rows.find(r=>r.id==='FJ3289').max_movement_m,candidate_upper_max_m:Math.max(...at20.candidate.rows.filter(r=>r.host==='head').map(r=>r.max_movement_m)),candidate_lower_min_m:Math.min(...at20.candidate.rows.filter(r=>r.host==='jaw'&&r.role!=='gingiva-rigid-proxy').map(r=>r.max_movement_m)),max_edge_change_m:at20.candidate.max_within_part_edge_change_m,max_arch_change_m:at20.candidate.max_same_arch_centroid_distance_change_m,gaps:at20.candidate_gaps},limits:report.limits}));
