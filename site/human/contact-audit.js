/* Bounded geometric inspection of evaluated surfaces. No collision response,
 * load-bearing contact, medical fit or continuous-time clearance is inferred.
 * Triangle IDs refer to the caller's original index order; input is immutable.
 */
import {inverseMatrix} from '../motion/anatomy-motion.js';

const check=(ok,message)=>{if(!ok)throw new Error(message)};
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const add=(a,b)=>a.map((x,i)=>x+b[i]);
const mul=(a,k)=>a.map(x=>x*k);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const length=a=>Math.hypot(...a);
const unit=a=>{const n=length(a);return n>1e-14?mul(a,1/n):null};
const point=(p,i)=>[p[3*i],p[3*i+1],p[3*i+2]];
const aborted=()=>{const e=new Error('Contact inspection was cancelled.');e.name='AbortError';return e};
const defaults=Object.freeze({tolerance_m:1e-4,floor_y_m:0,support_band_m:.005,max_candidate_pairs:1000000,max_witnesses:64,max_triangles:160000,max_vertices:240000,containment_samples:32,self:true,between:true});
export const CONTACT_AUDIT_DEFAULTS=defaults;

function optionsFor(input={}){
  const o={...defaults,...input};
  check(Number.isFinite(o.tolerance_m)&&o.tolerance_m>=1e-8&&o.tolerance_m<=.01,'Contact tolerance must be in [1e-8, .01] metres.');
  check((o.floor_y_m===null||Number.isFinite(o.floor_y_m))&&Number.isFinite(o.support_band_m)&&o.support_band_m>=o.tolerance_m&&o.support_band_m<=.1,'Invalid support plane or band.');
  for(const [key,min,max] of [['max_candidate_pairs',1,5000000],['max_witnesses',0,1000],['max_triangles',1,300000],['max_vertices',1,600000],['containment_samples',0,256]])check(Number.isSafeInteger(o[key])&&o[key]>=min&&o[key]<=max,'Invalid '+key+' budget.');
  check(typeof o.self==='boolean'&&typeof o.between==='boolean','Invalid contact scope.');
  if(o.mesh_indices!==undefined)check(Array.isArray(o.mesh_indices)&&o.mesh_indices.length>0&&o.mesh_indices.length<=16&&new Set(o.mesh_indices).size===o.mesh_indices.length&&o.mesh_indices.every(i=>Number.isSafeInteger(i)&&i>=0),'Invalid explicit mesh selection.');
  if(o.signal?.aborted||o.isCurrent&& !o.isCurrent())throw aborted();
  return o;
}

function canonicalVertices(positions){
  const lookup=new Map(),ids=new Uint32Array(positions.length/3);let next=0;
  for(let i=0;i<ids.length;i++){const key=positions[3*i]+','+positions[3*i+1]+','+positions[3*i+2];if(!lookup.has(key))lookup.set(key,next++);ids[i]=lookup.get(key)}return ids;
}

function prepare(input,index,o){
  check(input&&input.positions&&input.indices,'Each contact mesh needs positions and indices.');
  check(!input.restPositions||input.restPositions.length===input.positions.length,'Rest seam positions must match the evaluated vertex dimensions.');
  const p=new Float64Array(input.positions),idx=new Uint32Array(input.indices),rest=input.restPositions?new Float64Array(input.restPositions):p;
  check(p.length>0&&p.length%3===0&&idx.length>0&&idx.length%3===0&&rest.length===p.length,'Invalid contact mesh dimensions.');
  check(p.every(x=>Number.isFinite(x)&&Math.abs(x)<=1e6)&&rest.every(x=>Number.isFinite(x)&&Math.abs(x)<=1e6),'Nonfinite or excessive coordinate magnitude in contact geometry.');
  check(Array.from(input.indices).every(x=>Number.isInteger(x)&&x>=0&&x<p.length/3),'Invalid contact triangle index.');
  const canonical=canonicalVertices(rest),triangles=[],edges=new Map(),parent=Array.from({length:p.length/3},(_,i)=>i),root=i=>{while(parent[i]!==i){parent[i]=parent[parent[i]];i=parent[i]}return i},join=(a,b)=>{parent[root(a)]=root(b)};
  let degenerates=0,minimum=Infinity,minimumVertex=-1,support=0;
  for(let i=0;i<p.length/3;i++){if(p[3*i+1]<minimum){minimum=p[3*i+1];minimumVertex=i}if(o.floor_y_m!==null&&Math.abs(p[3*i+1]-o.floor_y_m)<=o.support_band_m)support++}
  const canonicalRepresentative=new Map();for(let i=0;i<canonical.length;i++){const c=canonical[i];if(canonicalRepresentative.has(c))join(i,canonicalRepresentative.get(c));else canonicalRepresentative.set(c,i)}
  for(let i=0;i<idx.length;i+=3){const ids=Array.from(idx.subarray(i,i+3)),v=ids.map(x=>point(p,x)),normal=cross(sub(v[1],v[0]),sub(v[2],v[0]));join(ids[0],ids[1]);join(ids[1],ids[2]);
    for(let k=0;k<3;k++){const a=canonical[ids[k]],b=canonical[ids[(k+1)%3]],key=Math.min(a,b)+','+Math.max(a,b),entry=edges.get(key)||{count:0,balance:0};entry.count++;entry.balance+=a<b?1:-1;edges.set(key,entry)}
    const normalLength=length(normal);if(normalLength<1e-14){degenerates++;continue}
    const lo=[0,1,2].map(k=>Math.min(...v.map(x=>x[k]))),hi=[0,1,2].map(k=>Math.max(...v.map(x=>x[k])));
    triangles.push({id:i/3,ids,canonical:ids.map(x=>canonical[x]),v,normal:mul(normal,1/normalLength),lo,hi,center:lo.map((x,k)=>(x+hi[k])/2)});
  }
  const componentCount=new Set(Array.from(idx).map(root)).size,boundaryEdges=[...edges.values()].filter(e=>e.count===1).length,nonmanifoldEdges=[...edges.values()].filter(e=>e.count>2).length,inconsistentEdges=[...edges.values()].filter(e=>e.count===2&&e.balance!==0).length;
  const topology={component_count:componentCount,source_exact_coordinate_seam_vertices:p.length/3-canonicalRepresentative.size,boundary_edges:boundaryEdges,nonmanifold_edges:nonmanifoldEdges,inconsistent_winding_edges:inconsistentEdges,degenerate_triangles:degenerates,closed_oriented_single_component:!boundaryEdges&&!nonmanifoldEdges&&!inconsistentEdges&&!degenerates&&componentCount===1};
  const mesh={...input,id:input.id??'mesh-'+index,actor:input.actor??index,positions:p,indices:idx,triangles,topology,floor:{minimum_y_m:minimum,signed_clearance_m:o.floor_y_m===null?null:minimum-o.floor_y_m,penetration_m:o.floor_y_m===null?null:Math.max(0,o.floor_y_m-minimum),lowest_vertex:minimumVertex,lowest_point_m:point(p,minimumVertex),vertices_in_support_band:o.floor_y_m===null?null:support,support_band_m:o.support_band_m,status:o.floor_y_m===null?'NOT_EVALUATED_NO_SUPPORT_PLANE':minimum<o.floor_y_m-o.tolerance_m?'FLOOR_PENETRATION':'NO_FLOOR_PENETRATION_AT_SAMPLED_FRAME',load_bearing:'NOT_INFERRED'}};
  mesh.bvh=buildBVH(triangles);return mesh;
}

function buildBVH(tris){
  if(!tris.length)return null;
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(const t of tris)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],t.lo[k]);hi[k]=Math.max(hi[k],t.hi[k])}const node={lo,hi,size:tris.length};
  if(tris.length<=8){node.triangles=tris;return node}
  const span=hi.map((x,k)=>x-lo[k]),axis=span.indexOf(Math.max(...span)),sorted=tris.slice().sort((a,b)=>a.center[axis]-b.center[axis]||a.id-b.id),half=sorted.length>>1;
  node.left=buildBVH(sorted.slice(0,half));node.right=buildBVH(sorted.slice(half));return node;
}
const overlaps=(a,b,e)=>a&&b&&[0,1,2].every(k=>a.lo[k]<=b.hi[k]+e&&b.lo[k]<=a.hi[k]+e);

function barycentric(p,t){const u=sub(t.v[1],t.v[0]),v=sub(t.v[2],t.v[0]),w=sub(p,t.v[0]),a=dot(u,u),b=dot(u,v),c=dot(v,v),d=dot(w,u),e=dot(w,v),den=a*c-b*b;if(Math.abs(den)<1e-25)return null;const y=(c*d-b*e)/den,z=(a*e-b*d)/den;return [1-y-z,y,z]}
const orient2=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
function coplanarOverlap(a,b,e){
  const axis=a.normal.map(Math.abs).indexOf(Math.max(...a.normal.map(Math.abs))),keep=[0,1,2].filter(k=>k!==axis),A=a.v.map(v=>keep.map(k=>v[k])),B=b.v.map(v=>keep.map(k=>v[k]));
  const inside=(p,t)=>{const values=t.map((v,i)=>orient2(v,t[(i+1)%3],p));return Math.min(...values)>e*e||Math.max(...values)<-e*e};
  if(A.some(p=>inside(p,B))||B.some(p=>inside(p,A)))return true;
  for(let i=0;i<3;i++)for(let j=0;j<3;j++){const x=orient2(A[i],A[(i+1)%3],B[j]),y=orient2(A[i],A[(i+1)%3],B[(j+1)%3]),u=orient2(B[j],B[(j+1)%3],A[i]),v=orient2(B[j],B[(j+1)%3],A[(i+1)%3]);if(x*y<0&&u*v<0)return true}return false;
}
function triangleRelation(a,b,e){
  const da=a.v.map(p=>dot(b.normal,sub(p,b.v[0]))),db=b.v.map(p=>dot(a.normal,sub(p,a.v[0]))),amin=Math.min(...da),amax=Math.max(...da),bmin=Math.min(...db),bmax=Math.max(...db);
  if(amin>e||amax< -e||bmin>e||bmax< -e)return null;
  if(Math.max(...da.map(Math.abs),...db.map(Math.abs))<=e)return coplanarOverlap(a,b,e)?{kind:'COPLANAR_OVERLAP_UNRESOLVED'}:null;
  if(!(amin< -e&&amax>e&&bmin< -e&&bmax>e))return null;
  const direction=unit(cross(a.normal,b.normal));if(!direction)return null;
  const section=(t,d)=>{const p=[];for(let i=0;i<3;i++){const j=(i+1)%3;if(Math.abs(d[i])<1e-12)p.push(t.v[i]);if(d[i]*d[j]<0)p.push(add(t.v[i],mul(sub(t.v[j],t.v[i]),d[i]/(d[i]-d[j]))))}return p};
  const pa=section(a,da),pb=section(b,db);if(pa.length<2||pb.length<2)return null;
  const aa=pa.map(p=>dot(p,direction)),bb=pb.map(p=>dot(p,direction)),lo=Math.max(Math.min(...aa),Math.min(...bb)),hi=Math.min(Math.max(...aa),Math.max(...bb));
  return hi-lo>e?{kind:'STRICT_SURFACE_CROSSING',point_m:add(pa[0],mul(direction,(lo+hi)/2-dot(pa[0],direction))),intersection_length_m:hi-lo}:null;
}
function region(mesh,t){if(!mesh.vertexRegions)return null;const names=t.ids.map(i=>mesh.vertexRegions[i]),counts=new Map();for(const n of names)counts.set(n,(counts.get(n)||0)+1);return [...counts].sort((a,b)=>b[1]-a[1])[0]?.[0]??null}
function inspectPair(A,B,self,o,budget){
  const result={mesh_a:A.id,mesh_b:B.id,actor_a:A.actor,actor_b:B.actor,scope:self?'SELF':'BETWEEN_ACTORS',candidate_pairs:0,adjacent_or_source_seam_pairs_skipped:0,strict_surface_crossings:0,coplanar_overlaps_unresolved:0,region_pairs:{},witnesses:[],complete:true};
  const test=(a,b)=>{
    if(!overlaps(a,b,o.tolerance_m))return;
    if(self&&a.canonical.some(i=>b.canonical.includes(i))){result.adjacent_or_source_seam_pairs_skipped++;return}
    if(budget.count>=o.max_candidate_pairs){result.complete=false;budget.exhausted=true;return}
    budget.count++;result.candidate_pairs++;if(budget.count%256===0&&(o.signal?.aborted||o.isCurrent&&!o.isCurrent()))throw aborted();
    const r=triangleRelation(a,b,o.tolerance_m);if(!r)return;
    if(r.kind==='STRICT_SURFACE_CROSSING'){result.strict_surface_crossings++;const names=[region(A,a)||'unspecified',region(B,b)||'unspecified'],key=self?names.sort().join(' / '):names.join(' / ');result.region_pairs[key]=(result.region_pairs[key]||0)+1}else result.coplanar_overlaps_unresolved++;
    if(result.witnesses.length<o.max_witnesses)result.witnesses.push({...r,triangle_a:a.id,triangle_b:b.id,source_vertices_a:a.ids,source_vertices_b:b.ids,region_a:region(A,a),region_b:region(B,b)});
  };
  const visit=(a,b,same)=>{
    if(budget.exhausted||!overlaps(a,b,o.tolerance_m))return;
    if(a.triangles&&b.triangles){for(let i=0;i<a.triangles.length;i++)for(let j=same?i+1:0;j<b.triangles.length;j++){test(a.triangles[i],b.triangles[j]);if(budget.exhausted)return}return}
    if(same){visit(a.left,a.left,true);visit(a.left,a.right,false);visit(a.right,a.right,true)}
    else if(!a.triangles&&(b.triangles||a.size>=b.size)){visit(a.left,b,false);visit(a.right,b,false)}else{visit(a,b.left,false);visit(a,b.right,false)}
  };
  visit(A.bvh,B.bvh,self);if(budget.exhausted)result.complete=false;
  result.status=result.strict_surface_crossings?'SURFACE_CROSSING_OBSERVED':result.complete?'NO_STRICT_SURFACE_CROSSING_AT_SAMPLED_FRAME':'INCOMPLETE_BUDGET';return result;
}

function rayBox(origin,dir,box,e){let lo=0,hi=Infinity;for(let k=0;k<3;k++){if(Math.abs(dir[k])<1e-14){if(origin[k]<box.lo[k]-e||origin[k]>box.hi[k]+e)return false;continue}let a=(box.lo[k]-origin[k])/dir[k],b=(box.hi[k]-origin[k])/dir[k];if(a>b)[a,b]=[b,a];lo=Math.max(lo,a);hi=Math.min(hi,b);if(hi<lo)return false}return true}
function rayTriangle(origin,dir,t,e){const den=dot(t.normal,dir);if(Math.abs(den)<1e-12)return null;const distance=dot(t.normal,sub(t.v[0],origin))/den;if(distance<=e)return null;const p=add(origin,mul(dir,distance)),bc=barycentric(p,t);return bc&&Math.min(...bc)>=-1e-10?distance:null}
function pointTriangleDistance(p,t){const signed=dot(t.normal,sub(p,t.v[0])),projection=sub(p,mul(t.normal,signed)),bc=barycentric(projection,t);if(bc&&Math.min(...bc)>=0)return Math.abs(signed);let best=Infinity;for(let i=0;i<3;i++){const a=t.v[i],edge=sub(t.v[(i+1)%3],a),den=dot(edge,edge),u=den?Math.max(0,Math.min(1,dot(sub(p,a),edge)/den)):0;best=Math.min(best,length(sub(p,add(a,mul(edge,u)))))}return best}
function insideClosed(p,target,e){
  if(!target.bvh||p.some((x,k)=>x<=target.bvh.lo[k]+e||x>=target.bvh.hi[k]-e))return false;
  let boundary=false;const near=n=>{if(boundary||p.some((x,k)=>x<n.lo[k]-e||x>n.hi[k]+e))return;if(n.triangles){for(const t of n.triangles)if(pointTriangleDistance(p,t)<=e){boundary=true;return}}else{near(n.left);near(n.right)}};near(target.bvh);if(boundary)return null;
  const answers=[];for(const direction of [[1,.371,.127],[.173,1,.419],[.271,.137,1]]){const dir=unit(direction),hits=[];const visit=n=>{if(!rayBox(p,dir,n,e))return;if(n.triangles){for(const t of n.triangles){const d=rayTriangle(p,dir,t,e);if(d!==null)hits.push(d)}}else{visit(n.left);visit(n.right)}};visit(target.bvh);hits.sort((a,b)=>a-b);const distinct=hits.filter((x,i)=>i===0||Math.abs(x-hits[i-1])>e);answers.push(distinct.length%2===1)}return answers.every(Boolean)?true:answers.every(x=>!x)?false:null;
}
function containment(A,B,selfResults,o){
  const output=[];
  for(const [source,target] of [[A,B],[B,A]]){
    const selfResult=selfResults.find(r=>r.mesh_a===target.id),eligible=target.topology.closed_oriented_single_component&&selfResult?.complete&&selfResult.strict_surface_crossings===0&&selfResult.coplanar_overlaps_unresolved===0;
    const row={source_mesh:source.id,target_mesh:target.id,status:eligible?'SAMPLED_CLOSED_SURFACE_INTERIOR':'NOT_RUN_TARGET_SOLID_UNQUALIFIED',samples:0,interior_samples:0,ambiguous_samples:0,witnesses:[]};
    if(eligible&&o.containment_samples){const count=source.positions.length/3,n=Math.min(count,o.containment_samples);for(let i=0;i<n;i++){const vertex=Math.floor(i*count/n),p=point(source.positions,vertex),inside=insideClosed(p,target,o.tolerance_m);row.samples++;if(inside===null)row.ambiguous_samples++;if(inside){row.interior_samples++;if(row.witnesses.length<o.max_witnesses)row.witnesses.push({vertex,point_m:p})}}}
    output.push(row);
  }return output;
}

/** Inspect immutable evaluated positions. `restPositions` supplies exact source
 * seam identities only; no near-coordinate welding occurs. Indices stay exact.
 */
export function auditContactGeometry(meshes,input={}){
  const o=optionsFor(input);check(Array.isArray(meshes)&&meshes.length>0&&meshes.length<=16,'Inspect between one and sixteen meshes.');
  check(meshes.every(m=>m&&(Array.isArray(m.positions)||ArrayBuffer.isView(m.positions))&&(Array.isArray(m.indices)||ArrayBuffer.isView(m.indices))&&Number.isSafeInteger(m.positions.length)&&m.positions.length>0&&m.positions.length%3===0&&Number.isSafeInteger(m.indices.length)&&m.indices.length>0&&m.indices.length%3===0),'Invalid contact mesh buffers.');
  check(meshes.reduce((n,m)=>n+m.positions.length/3,0)<=o.max_vertices,'Contact vertex budget exceeded.');
  check(meshes.reduce((n,m)=>n+(m.indices?.length||0)/3,0)<=o.max_triangles,'Contact triangle budget exceeded.');
  const data=meshes.map((m,i)=>prepare(m,i,o));check(new Set(data.map(m=>m.id)).size===data.length,'Contact mesh IDs must be unique.');
  const budget={count:0,exhausted:false},self=[],between=[];
  if(o.self)for(const m of data)self.push(inspectPair(m,m,true,o,budget));
  if(o.self)for(let i=0;i<data.length;i++)for(let j=i+1;j<data.length;j++)if(data[i].actor===data[j].actor){const r=inspectPair(data[i],data[j],false,o,budget);r.scope='SELF_CROSS_MESH';self.push(r)}
  if(o.between)for(let i=0;i<data.length;i++)for(let j=i+1;j<data.length;j++)if(data[i].actor!==data[j].actor)between.push(inspectPair(data[i],data[j],false,o,budget));
  const interiors=[];if(o.between&&o.containment_samples&&!budget.exhausted)for(let i=0;i<data.length;i++)for(let j=i+1;j<data.length;j++)if(data[i].actor!==data[j].actor)interiors.push(...containment(data[i],data[j],self,o));
  const crossings=[...self,...between].reduce((n,r)=>n+r.strict_surface_crossings,0),floor=o.floor_y_m!==null&&data.some(m=>m.floor.penetration_m>o.tolerance_m),inside=interiors.some(r=>r.interior_samples);
  const unresolved=[...self,...between].reduce((n,r)=>n+r.coplanar_overlaps_unresolved,0),degenerate=data.reduce((n,m)=>n+m.topology.degenerate_triangles,0);
  return {schema:'oneirifact.evaluated-contact-audit/v1',status:crossings||floor||inside?'GEOMETRIC_DEFECT_OBSERVED':budget.exhausted?'INCOMPLETE_BUDGET':unresolved||degenerate?'AMBIGUOUS_GEOMETRY':'NO_DEFECT_IN_SAMPLED_TESTS',tolerance_m:o.tolerance_m,floor_y_m:o.floor_y_m,coverage:{frame_only:true,continuous_time:'NOT_TESTED',self:o.self,between_actors:o.between,triangle_count:data.reduce((n,m)=>n+m.indices.length/3,0),candidate_pairs:budget.count,max_candidate_pairs:o.max_candidate_pairs,budget_exhausted:budget.exhausted,all_requested_pairs_tested:!budget.exhausted,witness_limit_per_pair:o.max_witnesses},meshes:data.map(m=>({id:m.id,actor:m.actor,vertex_count:m.positions.length/3,triangle_count:m.indices.length/3,topology:m.topology,floor:m.floor})),self,between,containment:interiors,summary:{strict_self_crossings:self.reduce((n,r)=>n+r.strict_surface_crossings,0),strict_between_crossings:between.reduce((n,r)=>n+r.strict_surface_crossings,0),coplanar_overlaps_unresolved:unresolved,interior_samples:interiors.reduce((n,r)=>n+r.interior_samples,0),minimum_floor_clearance_m:o.floor_y_m===null?null:Math.min(...data.map(m=>m.floor.signed_clearance_m))},limitations:['Strict noncoplanar triangle crossings are surface-intersection witnesses, not measured penetration depths.','Coplanar overlaps remain ambiguous; boundary-only touch and overlap below tolerance are not classified as penetration.','Adjacent triangles and exact source-coordinate seams are excluded only from self pairs.','Containment uses bounded vertex samples against a single closed, consistently wound, non-self-crossing target; other solids remain unqualified.','Only supplied exterior surfaces at this frame are inspected. Anatomy, garments, props and between-frame motion require separate inputs.','Ground proximity does not establish stable or load-bearing support. Collision response, friction, soft tissues and biomechanics are not simulated.']};
}

function jointRecord(model,skin,name){const candidates=skin.joints.map((node,index)=>({node,index,name:model.doc.nodes[node]?.name||''})).filter(j=>j.name===name||j.name.endsWith('__'+name)||j.name.endsWith(':'+name)||j.name.endsWith('/'+name));return candidates.length===1?candidates[0]:null}
function bodyRegion(name){const n=name.split('__').at(-1);if(/^finger|^wrist/.test(n))return 'hand.'+n.split('.').at(-1);if(/^toe|^foot/.test(n))return 'foot.'+n.split('.').at(-1);if(/^upperarm|^lowerarm/.test(n))return 'arm.'+n.split('.').at(-1);if(/^upperleg|^lowerleg/.test(n))return 'leg.'+n.split('.').at(-1);if(/^spine|^pelvis|^root/.test(n))return 'trunk';if(/^head|^neck|^eye|^jaw/.test(n))return 'head';return n}
function regions(model,mesh){return Array.from({length:mesh.count},(_,v)=>{let best=-1,joint=0;for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const w=mesh.weights[set][v*4+k];if(w>best){best=w;joint=mesh.joints[set][v*4+k]}}return bodyRegion(model.doc.nodes[model.skins[mesh.skin].joints[joint]].name||'unknown')})}

/** Measure the orientation of a side-qualified source palmar
 * patch from actual evaluated triangles, plus full weighted hand/foot heights.
 * The cross product of finger direction and radial direction uses explicit
 * source handedness (L positive / R negative). A global +Z sign selected the
 * dorsal surface in the original source; it is not a valid palm-side oracle.
 * Measured skin normals remain distinct from wrist-frame and target normals.
 */
function supportDetails(model,mesh,vertices,o){
  const skin=model.skins[mesh.skin],rows=[];
  for(const side of ['L','R']){
    const wrist=jointRecord(model,skin,'wrist.'+side),middle=jointRecord(model,skin,'finger3-1.'+side),index=jointRecord(model,skin,'finger2-1.'+side),little=jointRecord(model,skin,'finger5-1.'+side);if(!wrist||!middle||!index||!little)continue;
    const rest=j=>Array.from(inverseMatrix(skin.inverseBind.subarray(j.index*16,j.index*16+16)).subarray(12,15)),w=rest(wrist),forward=sub(rest(middle),w),across=sub(rest(index),rest(little));let normal=unit(cross(forward,across));if(!normal)continue;if(side==='R')normal=mul(normal,-1);
    const sourceFingerCurvature=Array.from({length:5},(_,i)=>{const proximal=jointRecord(model,skin,'finger'+(i+1)+'-1.'+side),distal=jointRecord(model,skin,'finger'+(i+1)+'-3.'+side);return proximal&&distal?dot(sub(rest(distal),rest(proximal)),normal):null});
    const center=add(add(w,mul(forward,.65)),mul(normal,.007)),handJoints=new Set(skin.joints.map((n,i)=>({name:model.doc.nodes[n]?.name?.split('__').at(-1)||'',i})).filter(x=>x.name==='wrist.'+side||x.name.startsWith('finger')&&x.name.endsWith('.'+side)).map(x=>x.i)),footJoints=new Set(skin.joints.map((n,i)=>({name:model.doc.nodes[n]?.name?.split('__').at(-1)||'',i})).filter(x=>x.name==='foot.'+side||x.name.startsWith('toe')&&x.name.endsWith('.'+side)).map(x=>x.i));
    const membership=(v,set)=>{let sum=0;for(let s=0;s<mesh.weightSets;s++)for(let k=0;k<4;k++)if(set.has(mesh.joints[s][v*4+k]))sum+=mesh.weights[s][v*4+k];return sum};
    const hand=[],foot=[];for(let i=0;i<mesh.count;i++){if(membership(i,handJoints)>.5)hand.push(i);if(membership(i,footJoints)>.5)foot.push(i)}if(!hand.length)continue;
    const anchor=hand.reduce((a,b)=>length(sub(point(mesh.position,a),center))<length(sub(point(mesh.position,b),center))?a:b),patch=[],sum=[0,0,0];
    for(let i=0;i<mesh.indices.length;i+=3){const ids=Array.from(mesh.indices.subarray(i,i+3));if(!ids.includes(anchor))continue;const source=ids.map(v=>point(mesh.position,v)),sourceNormal=unit(cross(sub(source[1],source[0]),sub(source[2],source[0])));if(!sourceNormal||dot(sourceNormal,normal)<.2)continue;const v=ids.map(id=>point(vertices,id)),n=cross(sub(v[1],v[0]),sub(v[2],v[0]));sum.forEach((_,k)=>sum[k]+=n[k]);patch.push(i/3)}
    const evaluated=unit(sum),direction=evaluated?dot(evaluated,[0,-1,0]):null,minHand=Math.min(...hand.map(v=>vertices[v*3+1])),minFoot=foot.length?Math.min(...foot.map(v=>vertices[v*3+1])):null;
    rows.push({side,palm:{status:evaluated?'EVALUATED_SIDE_QUALIFIED_PALMAR_PATCH':'PATCH_UNAVAILABLE',source_vertex:anchor,source_triangles:patch,source_palmar_normal:normal,source_finger_curvature_projection_m:sourceFingerCurvature,source_side_convention:'L:+cross(forward,index-minus-little); R:-cross(forward,index-minus-little)',point_m:point(vertices,anchor),normal:evaluated,dot_toward_ground:direction,orientation:direction===null?'UNKNOWN':direction>.7?'TOWARD_GROUND':direction<-.7?'AWAY_FROM_GROUND':'OBLIQUE',orientation_reference:o.floor_y_m===null?'NEGATIVE_WORLD_Y; NO_SUPPORT_PLANE_SUPPLIED':'DOWN_TOWARD_CONFIGURED_HORIZONTAL_SUPPORT_PLANE',surface_identity:'PALMAR_SIDE_FROM_SOURCE_HANDEDNESS; LOAD_BEARING_AND_TECHNIQUE_UNQUALIFIED'},hand:{weighted_vertices:hand.length,minimum_y_m:minHand,floor_clearance_m:o.floor_y_m===null?null:minHand-o.floor_y_m},foot:{weighted_vertices:foot.length,minimum_y_m:minFoot,floor_clearance_m:minFoot===null||o.floor_y_m===null?null:minFoot-o.floor_y_m},grasp_or_load_bearing:'NOT_INFERRED'});
  }return rows;
}

/** Snapshot the current full-weight exterior skin only; leaves pose unchanged. */
export function auditModelContacts(model,input={}){
  const o=optionsFor(input);check(model?.meshes&&typeof model.vertices==='function','Expected an evaluated MotionModel.');
  if(o.mesh_indices)check(o.mesh_indices.every(i=>i<model.meshes.length&&model.meshes[i].skin!==undefined),'Explicit selection must name existing skinned meshes.');
  const selected=model.meshes.map((m,index)=>({m,index})).filter(({m,index})=>o.mesh_indices?o.mesh_indices.includes(index):m.skin!==undefined&&m.count===13380&&model.skins[m.skin].joints.length===163),snapshots=selected.map(({m,index})=>({id:'skin-'+m.skin+'-mesh-'+index,actor:m.skin,mesh_index:index,positions:model.vertices(index),restPositions:m.position,indices:m.indices,vertexRegions:regions(model,m)}));
  check(selected.length>0,'No admitted exterior surface found; supply an explicit mesh_indices selection for another model.');
  const report=auditContactGeometry(snapshots,o);report.selection={mode:o.mesh_indices?'EXPLICIT_SKIN_MESH_INDICES':'CANONICAL_13380_VERTEX_163_JOINT_EXTERIOR',mesh_indices:selected.map(x=>x.index),omitted_mesh_count:model.meshes.length-selected.length};report.frame={animation:model.animation?.name??null,time_s:model.time??null,revision:input.revision??null};report.actor_support=selected.map(({m,index},i)=>({actor:m.skin,mesh_index:index,details:supportDetails(model,m,snapshots[i].positions,o)}));return report;
}

/** A frame runner. Callers yield between frames and discard stale revisions. */
export function createContactAuditSession(model){return Object.freeze({inspect:(options={})=>auditModelContacts(model,options)})}
