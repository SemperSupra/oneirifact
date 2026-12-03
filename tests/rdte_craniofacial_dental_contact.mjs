/* Exact-ID oral contact screening of the earlier derived jaw articulation.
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
const out=process.argv[2]||'dental-contact-evidence';await fs.mkdir(out,{recursive:true});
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

const TOL=.0001;
const bbox=p=>{const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i++){lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i])}return {lo,hi}};
const lowerBound=(a,b)=>Math.hypot(...a.lo.map((v,k)=>Math.max(0,v-b.hi[k],b.lo[k]-a.hi[k])));
const box=(id,actor,center,h=.5)=>({id,actor,positions:[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]].flatMap(p=>p.map((x,k)=>x*h+center[k])),indices:[0,2,1,0,3,2,4,5,6,4,5,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]});
// Independent simple closed cube controls with deliberately noncoplanar overlap.
const cube=(id,actor,center,h=.5)=>({...box(id,actor,center,h),indices:[0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]});
const opts={floor_y_m:null,tolerance_m:TOL,max_candidate_pairs:250000,max_witnesses:8,containment_samples:32,self:true,between:true};
assert(lowerBound(bbox(cube('a',0,[0,0,0]).positions),bbox(cube('b',1,[2,0,0]).positions))>0);
const overlap=audit([cube('a',0,[0,0,0]),cube('b',1,[.61,.12,.19])],opts);
assert(overlap.summary.strict_between_crossings>0);
const inside=audit([cube('a',0,[0,0,0]),cube('b',1,[.03,.04,.05],.1)],opts);
assert(inside.summary.interior_samples>0);
const far=audit([cube('a',0,[0,0,0]),cube('b',1,[2,0,0])],opts);
assert.equal(far.summary.strict_between_crossings,0);assert.equal(far.summary.interior_samples,0);
const upper=all.filter(s=>s.role==='tooth'&&s.host==='head'),lower=all.filter(s=>s.role==='tooth'&&s.host==='jaw');
assert.equal(upper.length,14);assert.equal(lower.length,14);
const observations=[],products=[];
pose(0);const baseline=mapPose('candidate');
function surface(s,now,arch){return {id:s.id,actor:arch,positions:now.get(s.id),restPositions:s.positions,indices:s.indices}};
function pair(a,b,now,boxes){
 const bound=lowerBound(boxes.get(a.id),boxes.get(b.id));
 const rec={lower:a.id,upper:b.id,aabb_distance_lower_bound_m:bound};
 if(bound>TOL)return {...rec,status:'AABB_SEPARATED_AT_SAMPLE',crossings:0,inside:0,coplanar:0,triangles_tested:0};
 try{
  // Actor is a diagnostic partition key here: opposite arches, NOT people.
  const r=audit([surface(a,now,'lower-arch'),surface(b,now,'upper-arch')],opts);
  const x=r.between[0];assert(x);
  const crossing=x.strict_surface_crossings,inside=r.summary.interior_samples,coplanar=x.coplanar_overlaps_unresolved;
  const self=r.summary.strict_self_crossings;
  const containmentQualified=r.containment.length===2&&r.containment.every(c=>c.status==='SAMPLED_CLOSED_SURFACE_INTERIOR'&&!c.ambiguous_samples);
  const closed=r.meshes.every(m=>m.topology.closed_oriented_single_component);
  const complete=x.complete&&!r.coverage.budget_exhausted;
  const status=crossing||inside?'OPPOSITE_ARCH_INTERSECTION_OBSERVED':!complete?'HOLD_BUDGET':coplanar||self||!closed||!containmentQualified?'HOLD_TOPOLOGY_OR_AMBIGUITY':'NO_DEFECT_IN_SAMPLED_TESTS';
  return {...rec,status,crossings:crossing,inside,coplanar,self_crossings:self,closed,containment_qualified:containmentQualified,complete,triangles_tested:r.coverage.candidate_pairs,topology:r.meshes.map(m=>({id:m.id,...m.topology})),witnesses:x.witnesses||[],containment:r.containment};
 }catch(e){return {...rec,status:'HOLD_SOURCE_REJECTED',error:String(e.message),crossings:0,inside:0,coplanar:0,triangles_tested:0}}
}
for(const angle of [0,1,2,5,10,20,25]){
 pose(angle);const now=mapPose('candidate'),boxes=new Map([...now].map(([id,p])=>[id,bbox(p)]));
 const rows=[];for(const a of lower)for(const b of upper)rows.push(pair(a,b,now,boxes));
 assert.equal(rows.length,196);assert.equal(new Set(rows.map(r=>r.lower+'/'+r.upper)).size,196);
 const summary={pairs:rows.length,aabb_separated:rows.filter(r=>r.status==='AABB_SEPARATED_AT_SAMPLE').length,observed_intersections:rows.filter(r=>r.status==='OPPOSITE_ARCH_INTERSECTION_OBSERVED').length,held:rows.filter(r=>r.status.startsWith('HOLD')).length,sampled_no_defect:rows.filter(r=>r.status==='NO_DEFECT_IN_SAMPLED_TESTS').length,crossings:rows.reduce((s,r)=>s+r.crossings,0),inside:rows.reduce((s,r)=>s+r.inside,0),coplanar:rows.reduce((s,r)=>s+r.coplanar,0),candidate_triangle_pairs:rows.reduce((s,r)=>s+r.triangles_tested,0)};
 assert.equal(summary.aabb_separated+summary.observed_intersections+summary.held+summary.sampled_no_defect,196);
 observations.push({angle,summary,rows});
}
pose(0);for(const s of all)assert.equal(hash(posed(s,'candidate')),hash(baseline.get(s.id)));assert.equal(hash(model.buffer),sourceHash);
const report={schema:'oneirifact.rdte.dental-contact-screen/v1',scope:'STATIC_SAMPLED_CROSS_ARCH_GEOMETRY_SCREEN_ONLY',parent_articulation_source_blob:'4fa28eeafdf0f12004c294ada691eb2983f86691',source_model_sha256:sourceHash,inventory_sha256:hash(inventoryBytes),tolerance_m:TOL,negative_controls:{separated_cube:true,strict_crossing_cube:true,contained_cube:true},observations,limits:['AABB lower bound is not exact surface clearance. Strict triangle crossings and sampled closed-surface containment are not signed penetration depths.','Only 28 source teeth at seven sampled angles. No continuous-time contact, force, condyles, tongue, bone registration, gingival response or clinical occlusion.','Actor IDs partition arches for this oracle only. Open/ambiguous/incomplete source meshes held, not promoted.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const csv=['angle_deg,lower,upper,status,aabb_lower_bound_m,strict_crossings,interior_samples,coplanar,triangle_candidates'];for(const o of observations)for(const r of o.rows)csv.push([o.angle,r.lower,r.upper,r.status,r.aabb_distance_lower_bound_m,r.crossings,r.inside,r.coplanar,r.triangles_tested].join(','));
await fs.writeFile(path.join(out,'cross-arch-pairs.csv'),csv.join('\n')+'\n');
const colors={'AABB_SEPARATED_AT_SAMPLE':'#b8d7ce','OPPOSITE_ARCH_INTERSECTION_OBSERVED':'#b44343','NO_DEFECT_IN_SAMPLED_TESTS':'#b6c8df'};
let svg='<svg xmlns="http://www.w3.org/2000/svg" width="1030" height="575" viewBox="0 0 1030 575"><rect width="1030" height="575" fill="white"/><text x="20" y="25" font-size="16" font-family="sans-serif">Actual source dental-pair screening — static sampled angles only</text>';
for(let k=0;k<observations.length;k++){const o=observations[k],x=20+(k%4)*250,y=42+Math.floor(k/4)*258;svg+='<text x="'+x+'" y="'+(y+12)+'" font-size="13">'+o.angle+' deg / intersections '+o.summary.observed_intersections+' / held '+o.summary.held+'</text>';for(let i=0;i<14;i++)for(let j=0;j<14;j++){const r=o.rows[i*14+j];svg+='<rect x="'+(x+14+j*14)+'" y="'+(y+20+i*14)+'" width="13" height="13" fill="'+(colors[r.status]||'#e4b46a')+'"><title>'+r.lower+' vs '+r.upper+': '+r.status+'</title></rect>'}}
svg+='<text x="20" y="563" font-size="11">Green: AABB separated · red: intersection observed · amber: held · blue: sampled no defect. Not occlusion acceptance.</text></svg>';
await fs.writeFile(path.join(out,'pair-screen.svg'),svg);
console.log(JSON.stringify({scope:report.scope,angles:observations.map(o=>({angle:o.angle,...o.summary})),pair_count:observations.length*196,limits:report.limits}));
