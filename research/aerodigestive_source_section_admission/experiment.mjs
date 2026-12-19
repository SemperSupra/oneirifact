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

// Frozen source-axis section diagnostic. A contour is NOT evidence that its interior is an air lumen.
const pt=(p,i)=>[p[3*i],p[3*i+1],p[3*i+2]];
const bounds=p=>{const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i++){lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i]);}return {lo,hi}};
function section(p,idx,axis,height,eps){
 const keys=new Map(),vertices=[],canon=[];for(let i=0;i<p.length/3;i++){const q=pt(p,i),k=q.join(',');if(!keys.has(k)){keys.set(k,vertices.length);vertices.push(q)}canon.push(keys.get(k))}
 const side=vertices.map(q=>q[axis]-height),planar=side.filter(x=>Math.abs(x)<=eps).length;
 const out={axis,height,eps,vertex_plane_ambiguities:planar,segments:0,endpoint_nodes:0,degree_histogram:{},components:0,area:null,perimeter:null,independent_area_error:null,semantics:'HELD_NO_VALIDATED_AIR_LUMEN_BOUNDARY'};
 const held=(status,extra={})=>({...out,status,...extra});
 if(planar)return held('HELD_VERTEX_ON_PLANE');
 const nodes=new Map(),adj=new Map(),segments=new Set(),other=[0,1,2].filter(i=>i!==axis);let duplicates=0;
 function intersect(a,b){
  const u=Math.min(a,b),v=Math.max(a,b),k=u+':'+v;
  if(!nodes.has(k)){const x=vertices[u],y=vertices[v],f=side[u]/(side[u]-side[v]);assert(f>0&&f<1);
   const q=other.map(j=>x[j]+f*(y[j]-x[j]));assert(q.every(Number.isFinite));nodes.set(k,q);adj.set(k,new Set())}
  return k;
 }
 for(let k=0;k<idx.length;k+=3){const v=Array.from(idx.subarray(k,k+3),x=>canon[x]),hits=[];
  for(let j=0;j<3;j++){const a=v[j],b=v[(j+1)%3];if((side[a]<0)!==(side[b]<0))hits.push(intersect(a,b))}
  if(!hits.length)continue;
  if(hits.length!==2||hits[0]===hits[1])return held('HELD_COLLAPSED_INTERSECTION');
  const [a,b]=hits,sk=[a,b].sort().join('|');if(segments.has(sk)){duplicates++;continue}
  segments.add(sk);adj.get(a).add(b);adj.get(b).add(a);
 }
 out.segments=segments.size;out.endpoint_nodes=nodes.size;out.duplicate_segments=duplicates;
 for(const a of adj.values())out.degree_histogram[a.size]=(out.degree_histogram[a.size]||0)+1;
 const seen=new Set(),groups=[];
 for(const a of adj.keys()){if(seen.has(a))continue;const q=[a];seen.add(a);for(const v of q)for(const b of adj.get(v))if(!seen.has(b)){seen.add(b);q.push(b)}groups.push(q)}
 out.components=groups.length;
 assert.equal(Object.entries(out.degree_histogram).reduce((s,[k,v])=>s+Number(k)*v,0),2*out.segments);
 if(!segments.size)return held('NO_INTERSECTION');
 if(duplicates)return held('HELD_DUPLICATE_SEGMENTS');
 if([...adj.values()].some(x=>x.size!==2))return held('HELD_OPEN_OR_BRANCHING_CONTOUR');
 if(groups.length!==1)return held('HELD_MULTIPLE_CONTOURS');
 if(nodes.size<3||nodes.size>1200)return held('HELD_CONTOUR_BUDGET_OR_SIZE');
 const start=[...nodes.keys()].sort()[0],order=[start];let prev=null,next=start;
 do{const a=[...adj.get(next)].sort().find(v=>v!==prev);prev=next;next=a;if(next!==start)order.push(next);assert(order.length<=nodes.size)}while(next!==start);
 assert.equal(order.length,nodes.size);
 const q=order.map(k=>nodes.get(k)),n=q.length;
 const orient=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
 const overlap=(a,b,c,d)=>[0,1].every(k=>Math.min(a[k],b[k])<=Math.max(c[k],d[k])+eps&&Math.min(c[k],d[k])<=Math.max(a[k],b[k])+eps);
 const extent=Math.max(...other.map(k=>Math.max(...vertices.map(v=>v[k]))-Math.min(...vertices.map(v=>v[k]))),eps);
 const oe=eps*extent*4;
 for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
  if(j===i+1||(i===0&&j===n-1))continue;
  const a=q[i],b=q[(i+1)%n],c=q[j],d=q[(j+1)%n];if(!overlap(a,b,c,d))continue;
  const s=[orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)];
  if(s[0]*s[1]<-oe*oe&&s[2]*s[3]<-oe*oe)return held('HELD_SELF_CROSSING_CONTOUR');
  if(s.some(v=>Math.abs(v)<=oe))return held('HELD_NEAR_COLLINEAR_CONTOUR');
 }
 // Translation-centered shoelace and independent trapezoidal line integral.
 const o=q[0],z=q.map(v=>v.map((x,k)=>x-o[k]));let twice=0,trap=0,per=0;
 for(let i=0;i<n;i++){const a=z[i],b=z[(i+1)%n];twice+=a[0]*b[1]-a[1]*b[0];trap+=(a[0]+b[0])*(b[1]-a[1])/2;per+=Math.hypot(a[0]-b[0],a[1]-b[1])}
 const area=Math.abs(twice)/2,err=Math.abs(area-Math.abs(trap));
 assert(err<=Math.max(1e-15,area*1e-10));
 if(area<=eps*extent)return held('HELD_NEAR_ZERO_AREA');
 return {...out,status:'GEOMETRIC_SINGLE_SIMPLE_SECTION_ONLY',area,perimeter:per,independent_area_error:err};
}
const cube=new Float64Array([-1,-1,-1,1,-1,-1,1,1,-1,-1,1,-1,-1,-1,1,1,-1,1,1,1,1,-1,1,1]);
const faces=new Uint32Array([0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]);
const a=section(cube,faces,2,0,1e-10);assert(a.status==='GEOMETRIC_SINGLE_SIMPLE_SECTION_ONLY'&&Math.abs(a.area-4)<1e-12&&Math.abs(a.perimeter-8)<1e-12);
const open=section(cube,faces.slice(0,-6),2,0,1e-10);assert(open.status==='HELD_OPEN_OR_BRANCHING_CONTOUR');
const second=Float64Array.from(cube,(v,i)=>v+(i%3===0?4:0)),double=new Float64Array([...cube,...second]),two=new Uint32Array([...faces,...Array.from(faces,x=>x+8)]);
assert(section(double,two,2,0,1e-10).status==='HELD_MULTIPLE_CONTOURS');assert(section(cube,faces,2,1,1e-10).status==='HELD_VERTEX_ON_PLANE');assert(section(cube,faces,2,2,1e-10).status==='NO_INTERSECTION');
const sourceParts=new Map(ref.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}]))),seed=bind.receipt.registration_seed_matrix;
assert(seed.length===16&&seed[0]>0&&[seed[5],seed[10]].every(v=>Math.abs(v-seed[0])<1e-12)&&[1,2,4,6,8,9].every(i=>Math.abs(seed[i])<1e-12));const scale=seed[0];
const pattern=/\b(trachea|tracheal cartilage|larynx|laryngeal cavity|pharynx|oropharynx|nasopharynx|laryngopharynx|hypopharynx|glottis|airway|vocal fold|vocal folds)\b/;
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ');
const selected=[];
for(const [id,r] of rows){
 const names=r.names.filter(n=>pattern.test(norm(n)));if(!names.length)continue;
 const {layer,part:raw}=sourceParts.get(id),{mesh,part}=loc.get(id),p=Float64Array.from(layer.positions.subarray(raw.firstVertex*3,(raw.firstVertex+raw.vertexCount)*3)),idx=Uint32Array.from(layer.indices.subarray(raw.firstIndex,raw.firstIndex+raw.indexCount),v=>v-raw.firstVertex);
 const reg=Float64Array.from(mesh.position.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3)),ridx=Uint32Array.from(mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount),v=>v-part.firstVertex);
 assert.deepEqual(idx,ridx);assert.equal(p.length,reg.length);assert(p.every(Number.isFinite)&&reg.every(Number.isFinite));
 const sp=Float64Array.from(p,(v,i)=>scale*v+seed[12+i%3]);const box=bounds(p),lengths=box.hi.map((v,k)=>v-box.lo[k]),axis=lengths.indexOf(Math.max(...lengths)),eps=Math.max(1e-12,1e-9*lengths[axis]);const sections=[];
 if(lengths[axis]<=0){selected.push({id,names,category:r.category,sections,held:'DEGENERATE_SOURCE_EXTENT'});continue}
 for(const fraction of [.2,.35,.5,.65,.8]){
  const h=box.lo[axis]+fraction*lengths[axis],sh=scale*h+seed[12+axis];
  const native=section(p,idx,axis,h,eps),similarity=section(sp,idx,axis,sh,eps*scale),registered=section(reg,idx,axis,sh,eps*scale);
  let area_scale_error=null,perimeter_scale_error=null;
  if(native.area!==null&&similarity.area!==null){area_scale_error=Math.abs(similarity.area-native.area*scale*scale);perimeter_scale_error=Math.abs(similarity.perimeter-native.perimeter*scale);assert(area_scale_error<Math.max(1e-12,native.area*scale*scale*1e-7)&&perimeter_scale_error<Math.max(1e-10,native.perimeter*scale*1e-7))}
  sections.push({fraction,native,similarity,registered,status_agreement:native.status===similarity.status,area_scale_error,perimeter_scale_error});
 }
 selected.push({id,names,category:r.category,vertices:p.length/3,triangles:idx.length/3,index_sha256:hash(idx),native_sha256:hash(p),registered_sha256:hash(reg),axis,sections,attachment:part.attachment?.anatomical_attachment||'UNKNOWN',lumen_admission:'HELD_NO_VALIDATED_LUMEN_WALL_SEMANTICS_OR_CENTERLINE'});
}
assert.equal(hash(m.buffer),modelHash);
const receipt={scope:'ACTUAL_SOURCE_AXIAL_SECTION_GEOMETRIC_ADMISSION_SCREEN_ONLY',dataset,source_model_sha256:modelHash,inventory_sha256:hash(inventoryBytes),prior_public_head:'27c95bd842839ee04cddfbea2307dec7eee015bd',prior_blob:'6ee99ed6ed273439445b365f7ce5a5cab8e090f0',source_pins:ref.sourcePins,registration_status:bind.receipt.registration,scale,selected,controls:['closed cube exact area/perimeter','open side','two closed loops','vertex-on-plane','no intersection'],limits:['Name-match source regions and fixed largest-extent coordinate slices are not a centerline or airway wall/air-space label. A simple section can enclose tissue or unrelated space. Native units as supplied; registered display coordinates not validated anatomical SI geometry.','No inferred lumen, union/capping, acoustic input or clinical acceptance. No raw geometry archived.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(receipt,null,2)+'\n');
