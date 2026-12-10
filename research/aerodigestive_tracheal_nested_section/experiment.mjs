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

// Geometric loop nesting only. An odd/even region is not a labeled air lumen.
const pt=(p,i)=>[p[3*i],p[3*i+1],p[3*i+2]];
const bounds=p=>{const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i++){lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i])}return {lo,hi}};
function section(p,idx,axis,height,eps){
 const keys=new Map(),vertices=[],canon=[],rep=[];
 for(let i=0;i<p.length/3;i++){const q=pt(p,i),k=q.join(',');if(!keys.has(k)){keys.set(k,vertices.length);vertices.push(q);rep.push(i)}canon.push(keys.get(k))}
 const side=vertices.map(q=>q[axis]-height),planar=side.filter(x=>Math.abs(x)<=eps).length;
 const out={axis,height,eps,vertex_plane_ambiguities:planar,segments:0,nodes:0,degree_histogram:{},component_sizes:[],duplicate_segments:0,loops:[],relations:[],parity_area:null,semantics:'HELD_NO_VALIDATED_AIR_LUMEN_LABEL_OR_CENTERLINE'};
 const held=(status,extra={})=>({...out,status,...extra});
 if(planar)return held('HELD_VERTEX_ON_PLANE');
 const nodes=new Map(),adj=new Map(),segments=new Set(),other=[0,1,2].filter(i=>i!==axis);
 function intersect(a,b){
  const u=Math.min(a,b),v=Math.max(a,b),k=u+':'+v;
  if(!nodes.has(k)){const x=vertices[u],y=vertices[v],f=side[u]/(side[u]-side[v]);assert(f>0&&f<1);
   const q=other.map(j=>x[j]+f*(y[j]-x[j]));assert(q.every(Number.isFinite));nodes.set(k,{q,source_edge:[rep[u],rep[v]]});adj.set(k,new Set())}
  return k;
 }
 for(let k=0;k<idx.length;k+=3){const v=Array.from(idx.subarray(k,k+3),x=>canon[x]),hits=[];
  for(let j=0;j<3;j++){const a=v[j],b=v[(j+1)%3];if((side[a]<0)!==(side[b]<0))hits.push(intersect(a,b))}
  if(!hits.length)continue;
  if(hits.length!==2||hits[0]===hits[1])return held('HELD_COLLAPSED_INTERSECTION');
  const [a,b]=hits,sk=[a,b].sort().join('|');if(segments.has(sk)){out.duplicate_segments++;continue}
  segments.add(sk);adj.get(a).add(b);adj.get(b).add(a);
 }
 out.segments=segments.size;out.nodes=nodes.size;
 for(const a of adj.values())out.degree_histogram[a.size]=(out.degree_histogram[a.size]||0)+1;
 const seen=new Set(),groups=[];
 for(const a of adj.keys()){if(seen.has(a))continue;const q=[a];seen.add(a);for(const v of q)for(const b of adj.get(v))if(!seen.has(b)){seen.add(b);q.push(b)}groups.push(q.sort())}
 groups.sort((a,b)=>a[0].localeCompare(b[0]));out.component_sizes=groups.map(g=>g.length);
 assert.equal(Object.entries(out.degree_histogram).reduce((s,[k,v])=>s+Number(k)*v,0),2*out.segments);
 if(!segments.size)return held('NO_INTERSECTION');
 if(out.duplicate_segments)return held('HELD_DUPLICATE_SEGMENTS');
 if([...adj.values()].some(x=>x.size!==2))return held('HELD_OPEN_OR_BRANCHING_CONTOUR');
 if(nodes.size>2400||groups.some(g=>g.length<3))return held('HELD_CONTOUR_BUDGET_OR_SIZE');
 const orient=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
 const overlap=(a,b,c,d)=>[0,1].every(k=>Math.min(a[k],b[k])<=Math.max(c[k],d[k])+eps&&Math.min(c[k],d[k])<=Math.max(a[k],b[k])+eps);
 const ext=bounds(p),extent=Math.max(eps,...other.map(k=>ext.hi[k]-ext.lo[k])),oe=4*eps*extent;
 function edgeRelation(a,b,c,d){
  if(!overlap(a,b,c,d))return 'separated';
  const s=[orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)];
  if((s[0]>oe&&s[1]<-oe||s[0]<-oe&&s[1]>oe)&&(s[2]>oe&&s[3]<-oe||s[2]<-oe&&s[3]>oe))return 'crossing';
  if(s.some(v=>Math.abs(v)<=oe))return 'ambiguous';
  return 'separated';
 }
 const polys=[];
 for(const group of groups){
  const start=group[0],order=[start];let prev=null,next=start;
  do{const a=[...adj.get(next)].sort().find(v=>v!==prev);prev=next;next=a;if(next!==start)order.push(next);assert(order.length<=group.length)}while(next!==start);
  assert.equal(order.length,group.length);const q=order.map(k=>nodes.get(k).q),n=q.length;
  for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
   if(j===i+1||(i===0&&j===n-1))continue;
   const r=edgeRelation(q[i],q[(i+1)%n],q[j],q[(j+1)%n]);if(r!=='separated')return held(r==='crossing'?'HELD_SELF_CROSSING_CONTOUR':'HELD_AMBIGUOUS_SELF_CONTOUR');
  }
  const o=q[0],z=q.map(v=>v.map((x,k)=>x-o[k]));let twice=0,trap=0,per=0;
  for(let i=0;i<n;i++){const a=z[i],b=z[(i+1)%n];twice+=a[0]*b[1]-a[1]*b[0];trap+=(a[0]+b[0])*(b[1]-a[1])/2;per+=Math.hypot(a[0]-b[0],a[1]-b[1])}
  const area=Math.abs(twice)/2,err=Math.abs(area-Math.abs(trap));assert(err<=Math.max(1e-15,area*1e-10));
  if(area<=eps*extent)return held('HELD_NEAR_ZERO_AREA');
  polys.push(q);out.loops.push({id:polys.length-1,vertices:n,source_edge_sha256:hash(JSON.stringify(order.map(k=>nodes.get(k).source_edge).map(e=>e.slice().sort((a,b)=>a-b)).sort((a,b)=>a[0]-b[0]||a[1]-b[1]))),area,perimeter:per,independent_area_error:err,depth:null});
 }
 // Distinct cycles are never merged. Check every cross-loop edge pair first.
 function inside(q,v){
  let parity=false,winding=0;
  for(let i=0;i<q.length;i++){const a=q[i],b=q[(i+1)%q.length],s=orient(a,b,v);
   if(Math.abs(s)<=oe&&overlap(a,b,v,v))return null;
   if((a[1]>v[1])!==(b[1]>v[1])){const x=a[0]+(b[0]-a[0])*(v[1]-a[1])/(b[1]-a[1]);if(Math.abs(x-v[0])<=eps)return null;if(x>v[0])parity=!parity}
   if(a[1]<=v[1]&&b[1]>v[1]&&s>0)winding++;
   if(a[1]>v[1]&&b[1]<=v[1]&&s<0)winding--;
  }
  assert.equal(parity,winding!==0,'parity/winding disagreement');
  return parity;
 }
 const depth=polys.map(()=>0);
 for(let i=0;i<polys.length;i++)for(let j=i+1;j<polys.length;j++){
  const a=polys[i],b=polys[j];
  for(let u=0;u<a.length;u++)for(let v=0;v<b.length;v++){
   const r=edgeRelation(a[u],a[(u+1)%a.length],b[v],b[(v+1)%b.length]);if(r!=='separated')return held(r==='crossing'?'HELD_CROSSING_LOOPS':'HELD_AMBIGUOUS_LOOP_CONTACT');
  }
  const ai=inside(b,a[0]),bi=inside(a,b[0]);
  if(ai===null||bi===null||ai&&bi)return held('HELD_AMBIGUOUS_NESTING');
  if(ai){depth[i]++;assert(out.loops[i].area<out.loops[j].area)}
  if(bi){depth[j]++;assert(out.loops[j].area<out.loops[i].area)}
  out.relations.push({a:i,b:j,relation:ai?'A_INSIDE_B':bi?'B_INSIDE_A':'DISJOINT'});
 }
 out.loops.forEach((v,i)=>v.depth=depth[i]);
 out.parity_area=out.loops.reduce((s,v)=>s+(v.depth%2?-1:1)*v.area,0);
 assert(out.parity_area>0);const nested=depth.some(v=>v>0);
 return {...out,status:polys.length===1?'GEOMETRIC_SINGLE_LOOP_ONLY':nested?'GEOMETRIC_NESTED_LOOPS_ONLY':'GEOMETRIC_DISJOINT_LOOPS_ONLY'};
}
const cube=new Float64Array([-1,-1,-1,1,-1,-1,1,1,-1,-1,1,-1,-1,-1,1,1,-1,1,1,1,1,-1,1,1]);
const faces=new Uint32Array([0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]);
const combined=(other)=>new Float64Array([...cube,...other]),two=new Uint32Array([...faces,...Array.from(faces,x=>x+8)]);
const single=section(cube,faces,2,0,1e-10);assert(single.status==='GEOMETRIC_SINGLE_LOOP_ONLY'&&Math.abs(single.parity_area-4)<1e-12);
const nested=section(combined(Float64Array.from(cube,v=>v*.5)),two,2,0,1e-10);assert(nested.status==='GEOMETRIC_NESTED_LOOPS_ONLY'&&Math.abs(nested.parity_area-3)<1e-12);
const disjoint=section(combined(Float64Array.from(cube,(v,i)=>v+(i%3===0?4:0))),two,2,0,1e-10);assert(disjoint.status==='GEOMETRIC_DISJOINT_LOOPS_ONLY'&&Math.abs(disjoint.parity_area-8)<1e-12);
const crossing=section(combined(Float64Array.from(cube,(v,i)=>v+(i%3===0?.73:i%3===1?.37:0))),two,2,0,1e-10);assert(crossing.status==='HELD_CROSSING_LOOPS'||crossing.status==='HELD_AMBIGUOUS_LOOP_CONTACT');
const duplicate=section(cube,new Uint32Array([...faces,0,1,5]),2,0,1e-10);assert(duplicate.status==='HELD_DUPLICATE_SEGMENTS');
const open=section(cube,faces.slice(0,-6),2,0,1e-10);assert(open.status==='HELD_OPEN_OR_BRANCHING_CONTOUR');
const plane=section(cube,faces,2,1,1e-10);assert(plane.status==='HELD_VERTEX_ON_PLANE');
const sourceParts=new Map(ref.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}]))),seed=bind.receipt.registration_seed_matrix;
assert(seed.length===16&&seed[0]>0&&[seed[5],seed[10]].every(v=>Math.abs(v-seed[0])<1e-12)&&[1,2,4,6,8,9].every(i=>Math.abs(seed[i])<1e-12));const scale=seed[0];
const exact=dataset==='male'?['FJ2541']:['hra_0923_VH_F_trachea','hra_0924_VH_F_tracheal_cartilage'],selected=[];
for(const id of exact){
 const r=rows.get(id);assert(r&&sourceParts.has(id)&&loc.has(id));
 const {layer,part:raw}=sourceParts.get(id),{mesh,part}=loc.get(id),p=Float64Array.from(layer.positions.subarray(raw.firstVertex*3,(raw.firstVertex+raw.vertexCount)*3)),idx=Uint32Array.from(layer.indices.subarray(raw.firstIndex,raw.firstIndex+raw.indexCount),v=>v-raw.firstVertex);
 const reg=Float64Array.from(mesh.position.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3)),ridx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),v=>v-part.firstVertex);
 assert.deepEqual(idx,ridx);assert.equal(p.length,reg.length);assert(p.every(Number.isFinite)&&reg.every(Number.isFinite));
 const sp=Float64Array.from(p,(v,i)=>scale*v+seed[12+i%3]);const box=bounds(p),lengths=box.hi.map((v,k)=>v-box.lo[k]),axis=lengths.indexOf(Math.max(...lengths)),eps=Math.max(1e-12,1e-9*lengths[axis]);const sections=[];
 assert(lengths[axis]>0);
 for(const fraction of [.2,.35,.5,.65,.8]){
  const h=box.lo[axis]+fraction*lengths[axis],sh=scale*h+seed[12+axis];
  const native=section(p,idx,axis,h,eps),similarity=section(sp,idx,axis,sh,eps*scale),registered=section(reg,idx,axis,sh,eps*scale);
  let area_scale_error=null;
  if(native.parity_area!==null&&similarity.parity_area!==null){area_scale_error=Math.abs(similarity.parity_area-native.parity_area*scale*scale);assert(area_scale_error<Math.max(1e-12,native.parity_area*scale*scale*1e-7))}
  sections.push({fraction,native,similarity,registered,status_agreement:native.status===similarity.status,area_scale_error});
 }
 selected.push({id,names:r.names,category:r.category,vertices:p.length/3,triangles:idx.length/3,index_sha256:hash(idx),native_sha256:hash(p),registered_sha256:hash(reg),axis,sections,attachment:part.attachment?.anatomical_attachment||'UNKNOWN',lumen_admission:'HELD_NO_VALIDATED_LUMEN_WALL_SEMANTICS_OR_CENTERLINE'});
}
assert.equal(hash(m.buffer),modelHash);
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify({scope:'ACTUAL_TRACHEAL_CONTOUR_NESTING_ONLY',dataset,source_model_sha256:modelHash,inventory_sha256:hash(inventoryBytes),prior_public_head:'7386fc1020c2bc7424d193df11a57262e869cd7d',prior_blob:'6a6a91c0958e34cc451ebafce35c60c1d738c86d',source_pins:ref.sourcePins,registration_status:bind.receipt.registration,scale,selected,controls:{single,nested,disjoint,crossing,duplicate,open,plane},limits:['Exact coordinate edge keys, bounded sampled source-axis polygons and parity/winding nesting only. Parity area is an unlabeled geometric quantity; not verified air or tissue area. Duplicate segments and ambiguous or open loops remain held; no topology repair.','No validated centerline, physical lumen, acoustic admission, raw geometry export, anatomical/physiological claim.']},null,2)+'\n');
