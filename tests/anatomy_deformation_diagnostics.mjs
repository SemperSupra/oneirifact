/* Geometric diagnostics of the derived reference display. These measurements
 * do not identify tissue materials, forces, strain limits or physiological
 * validity. Run with ATLAS_DIR MOTION_DATA_DIR TAXONOMY_JSON OUTPUT_JSON.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {readMotionFixture} from './motion_fixture.mjs';

const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const rounded=value=>Number.isFinite(value)?Number(value.toPrecision(9)):null;
const distance=(p,a,b)=>Math.hypot(p[a*3]-p[b*3],p[a*3+1]-p[b*3+1],p[a*3+2]-p[b*3+2]);
const area2=(p,a,b,c)=>{
  const ux=p[b*3]-p[a*3],uy=p[b*3+1]-p[a*3+1],uz=p[b*3+2]-p[a*3+2];
  const vx=p[c*3]-p[a*3],vy=p[c*3+1]-p[a*3+1],vz=p[c*3+2]-p[a*3+2];
  return Math.hypot(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx);
};

function geometry(mesh,part){
  const first=part.firstVertex,end=first+part.vertexCount,triangles=mesh.indices.subarray(part.firstIndex,part.firstIndex+part.indexCount);
  const edges=new Map(),parents=Int32Array.from({length:part.vertexCount},(_,i)=>i),links=Array.from({length:part.vertexCount},()=>[]);
  const root=n=>{while(parents[n]!==n){parents[n]=parents[parents[n]];n=parents[n]}return n};
  const join=(a,b)=>{parents[root(a-first)]=root(b-first)};
  let degenerate=0;
  for(let i=0;i<triangles.length;i+=3){
    const t=Array.from(triangles.subarray(i,i+3));
    assert(t.every(v=>v>=first&&v<end),'Part triangle references another source ID');
    if(new Set(t).size!==3||area2(mesh.position,...t)<=1e-18)degenerate++;
    for(let k=0;k<3;k++){
      const a=t[k],b=t[(k+1)%3],lo=Math.min(a,b),hi=Math.max(a,b),key=(lo-first)*part.vertexCount+(hi-first);
      if(!edges.has(key))edges.set(key,{a:lo,b:hi,count:0,orientation:0});
      const e=edges.get(key);e.count++;e.orientation+=a<b?1:-1;join(a,b);
      links[a-first].push([t[(k+1)%3],t[(k+2)%3]]);
    }
  }
  let badVertexLinks=0,unusedVertices=0;
  for(const pairs of links){
    if(!pairs.length){unusedVertices++;continue}
    const adj=new Map();
    for(const [a,b] of pairs){if(!adj.has(a))adj.set(a,[]);if(!adj.has(b))adj.set(b,[]);adj.get(a).push(b);adj.get(b).push(a)}
    const visited=new Set(),queue=[adj.keys().next().value];while(queue.length){const n=queue.pop();if(visited.has(n))continue;visited.add(n);queue.push(...adj.get(n).filter(v=>!visited.has(v)))}
    if([...adj.values()].some(a=>a.length!==2)||visited.size!==adj.size)badVertexLinks++;
  }
  const boundary=[...edges.values()].filter(e=>e.count===1).length,nonmanifold=[...edges.values()].filter(e=>e.count>2).length,winding=[...edges.values()].filter(e=>e.count===2&&e.orientation!==0).length;
  const components=new Set([...links.keys()].filter(i=>links[i].length).map(root)).size;
  const validEdges=[...edges.values()].map(e=>({...e,rest:distance(mesh.position,e.a,e.b)})).filter(e=>e.rest>1e-12);
  const topology={triangles:triangles.length/3,unique_indexed_edges:edges.size,boundary_edges:boundary,nonmanifold_edges:nonmanifold,winding_conflicts:winding,noncyclic_vertex_links:badVertexLinks,components,unused_vertices:unusedVertices,degenerate_bind_triangles:degenerate,zero_or_tiny_bind_edges:edges.size-validEdges.length,welding:'NONE; exact source vertex indices'};
  const eligible=boundary===0&&nonmanifold===0&&winding===0&&badVertexLinks===0&&components===1&&degenerate===0&&validEdges.length===edges.size;
  return {mesh,part,triangles,edges:validEdges,topology,volumeEligible:eligible};
}

function signedVolume(g,positions){
  // Translation-invariant tetrahedron sum around one source part vertex.
  const origin=g.part.firstVertex*3,ox=positions[origin],oy=positions[origin+1],oz=positions[origin+2];let total=0;
  for(let i=0;i<g.triangles.length;i+=3){
    const a=g.triangles[i]*3,b=g.triangles[i+1]*3,c=g.triangles[i+2]*3;
    const ax=positions[a]-ox,ay=positions[a+1]-oy,az=positions[a+2]-oz,bx=positions[b]-ox,by=positions[b+1]-oy,bz=positions[b+2]-oz,cx=positions[c]-ox,cy=positions[c+1]-oy,cz=positions[c+2]-oz;
    total+=ax*(by*cz-bz*cy)+ay*(bz*cx-bx*cz)+az*(bx*cy-by*cx);
  }
  return total/6;
}

function measure(g,positions){
  const ratios=new Float64Array(g.edges.length);let squares=0,restSquares=0;
  for(let i=0;i<g.edges.length;i++){const e=g.edges[i],length=distance(positions,e.a,e.b);ratios[i]=length/e.rest;squares+=(length-e.rest)**2;restSquares+=e.rest**2}
  ratios.sort();
  const q=f=>ratios.length?ratios[Math.round((ratios.length-1)*f)]:NaN;
  let volume=null;
  if(g.volumeEligible&&Math.abs(g.bindVolume)>1e-15){
    let collapsed=false;for(let i=0;i<g.triangles.length;i+=3)if(area2(positions,...g.triangles.subarray(i,i+3))<=1e-18){collapsed=true;break}
    if(!collapsed)volume=signedVolume(g,positions)/g.bindVolume;
  }
  return [q(0),q(.05),q(.5),q(.95),q(1),Math.sqrt(squares/restSquares),volume].map(rounded);
}

function poseMesh(mesh,palette){
  const out=new Float64Array(mesh.position.length),w=mesh.weights[0],j=mesh.joints[0];
  for(let v=0;v<mesh.count;v++){
    const x=mesh.position[v*3],y=mesh.position[v*3+1],z=mesh.position[v*3+2];let px=0,py=0,pz=0;
    for(let k=0;k<4;k++){const weight=w[v*4+k],a=j[v*4+k]*16;px+=weight*(palette[a]*x+palette[a+4]*y+palette[a+8]*z+palette[a+12]);py+=weight*(palette[a+1]*x+palette[a+5]*y+palette[a+9]*z+palette[a+13]);pz+=weight*(palette[a+2]*x+palette[a+6]*y+palette[a+10]*z+palette[a+14])}
    out[v*3]=px;out[v*3+1]=py;out[v*3+2]=pz;
  }
  return out;
}

function sharedSourcePoints(binding){
  const stride=2000000,total=binding.meshes.reduce((n,m)=>n+m.count,0),points=new Float64Array(total*3),partAt=new Uint32Array(total),address=new Uint32Array(total),order=Uint32Array.from({length:total},(_,i)=>i),parts=[];let offset=0;
  binding.meshes.forEach((mesh,mi)=>{
    assert(mesh.count<stride);points.set(mesh.sourcePositions,offset*3);
    for(const part of mesh.parts){const index=parts.length;parts.push(part);partAt.fill(index,offset+part.firstVertex,offset+part.firstVertex+part.vertexCount)}
    for(let v=0;v<mesh.count;v++)address[offset+v]=mi*stride+v;offset+=mesh.count;
  });
  order.sort((a,b)=>points[a*3]-points[b*3]||points[a*3+1]-points[b*3+1]||points[a*3+2]-points[b*3+2]||a-b);
  const pairs=new Map();let shared=0;
  for(let start=0;start<order.length;){
    let end=start+1;const a=order[start];while(end<order.length){const b=order[end];if(points[a*3]!==points[b*3]||points[a*3+1]!==points[b*3+1]||points[a*3+2]!==points[b*3+2])break;end++}
    if(end-start>1){const distinct=new Map();for(let i=start;i<end;i++){const v=order[i];if(!distinct.has(partAt[v]))distinct.set(partAt[v],address[v])}const group=[...distinct];if(group.length>1){shared++;for(let i=0;i<group.length;i++)for(let j=i+1;j<group.length;j++){
      const [ap,aa]=group[i],[bp,ba]=group[j],key=Math.min(ap,bp)+':'+Math.max(ap,bp);
      if(!pairs.has(key))pairs.set(key,{source_ids:[parts[ap].id,parts[bp].id],joint_indices:[binding.meshes[Math.floor(aa/stride)].joints[0][(aa%stride)*4],binding.meshes[Math.floor(ba/stride)].joints[0][(ba%stride)*4]],matches:[]});pairs.get(key).matches.push([Math.floor(aa/stride),aa%stride,Math.floor(ba/stride),ba%stride]);
    }}}
    start=end;
  }
  return {coincident_source_locations:shared,pairs:[...pairs.values()]};
}

function separation(pair,positions){let max=0,sum=0;for(const [am,av,bm,bv] of pair.matches){const a=positions[am],b=positions[bm],d=Math.hypot(a[av*3]-b[bv*3],a[av*3+1]-b[bv*3+1],a[av*3+2]-b[bv*3+2]);max=Math.max(max,d);sum+=d*d}return [rounded(max),rounded(Math.sqrt(sum/pair.matches.length))]}

function posedSeparation(pair,binding,palettes){
  const point=(mi,v)=>{const mesh=binding.meshes[mi],palette=palettes[mesh.skin],x=mesh.position[v*3],y=mesh.position[v*3+1],z=mesh.position[v*3+2],out=[0,0,0];for(let slot=0;slot<4;slot++){const weight=mesh.weights[0][v*4+slot];if(!weight)continue;const a=mesh.joints[0][v*4+slot]*16;for(let k=0;k<3;k++)out[k]+=weight*(palette[a+k]*x+palette[a+k+4]*y+palette[a+k+8]*z+palette[a+k+12])}return out};
  let max=0,sum=0;for(const [am,av,bm,bv] of pair.matches){const a=point(am,av),b=point(bm,bv),d=Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);max=Math.max(max,d);sum+=d*d}return [rounded(max),rounded(Math.sqrt(sum/pair.matches.length))];
}

function methodControls(){
  const position=new Float32Array([0,0,0,1,0,0,0,1,0,0,0,1]),indices=new Uint32Array([0,2,1,0,1,3,1,2,3,2,0,3]),part={firstVertex:0,vertexCount:4,firstIndex:0,indexCount:12},g=geometry({position,indices},part);g.bindVolume=signedVolume(g,position);
  assert(g.volumeEligible);const rigid=position.map((x,i)=>i%3===0?-position[i+1]+3:i%3===1?position[i-1]+2:x-1),doubled=position.map(x=>x*2);
  assert.deepEqual(measure(g,rigid),[1,1,1,1,1,0,1]);assert.deepEqual(measure(g,doubled),[2,2,2,2,2,1,8]);
  const open=geometry({position,indices:indices.subarray(0,9)},{...part,indexCount:9});assert(!open.volumeEligible&&open.topology.boundary_edges===3);
  const reversed=indices.slice();[reversed[1],reversed[2]]=[reversed[2],reversed[1]];assert(!geometry({position,indices:reversed},part).volumeEligible);
  return {rigid_transform_preserves_lengths_and_volume:true,uniform_scale_matches_linear_lengths_and_cubed_volume:true,open_and_inconsistently_oriented_surface_volume_rejected:true};
}

const [atlasDirectory,modelDirectory,taxonomyPath,output]=process.argv.slice(2);
assert(atlasDirectory&&modelDirectory&&taxonomyPath&&output,'Pass ATLAS_DIR MOTION_DATA_DIR TAXONOMY_JSON OUTPUT_JSON');
const includeSharedBoundaries=process.argv.includes('--shared-boundaries');
const taxonomyRaw=await fs.readFile(taxonomyPath),taxonomy=JSON.parse(taxonomyRaw);
const codePins=Object.fromEntries(await Promise.all(['./anatomy_deformation_diagnostics.mjs','../site/motion/motion-runtime.js','../site/motion/anatomy-motion.js','../site/human/anatomy-rig-map.js','../site/human/anatomy-component-map.js','../site/human/anatomy-continuity-map.js','../site/motion/anatomy-continuity.js'].map(async relative=>[relative,sha(await fs.readFile(new URL(relative,import.meta.url)))])));
const readRaw=async filename=>{const b=await fs.readFile(filename);return b.buffer.slice(b.byteOffset,b.byteOffset+b.length)};
const fetchImpl=async url=>({ok:true,arrayBuffer:async()=>readRaw(path.join(atlasDirectory,new URL(url).pathname.split('/').at(-1)))});
const receipt={schema:'oneirifact.anatomy-deformation-diagnostics/v1',created_utc:new Date().toISOString(),status:'MEASURED_GEOMETRIC_LIMITS_NOT_MECHANICS_ACCEPTANCE',source_code_sha256:codePins,taxonomy_sha256:sha(taxonomyRaw),method_controls:methodControls(),method:{reference:'Registered derived bind positions; not first clip frame and not pre-registration atlas positions.',edge:'Every unique indexed edge in each exact source part. No cross-part welding or smoothing.',columns:['minimum_edge_ratio','p05_edge_ratio','median_edge_ratio','p95_edge_ratio','maximum_edge_ratio','relative_edge_length_rms','closed_oriented_algebraic_volume_ratio_or_null'],relative_edge_length_rms:'sqrt(sum((posed_length-bind_length)^2)/sum(bind_length^2))',quantiles:'Nearest-rank index round((n-1)*fraction), unweighted over unique edges.',tiny_edge_cutoff_m:1e-12,degenerate_triangle_double_area_cutoff_m2:1e-18,minimum_absolute_bind_volume_m3:1e-15,volume_gate:'One connected closed indexed two-manifold; every edge has two oppositely directed incident faces; cyclic vertex links; no degenerate bind/posed triangles or tiny bind edges.',volume_interpretation:'Algebraic oriented closed-surface diagnostic only. Self-intersections, overlapping tissues, cavity semantics and filled physical volume are not verified.',enclosed_physical_volume:'UNAVAILABLE_WITHOUT_SELF_INTERSECTION_AND_COMPARTMENT_VALIDATION',source_geometry_preserved:true,pose_evaluation:'Declared derived display weights using original source clip palette; no detail masks or morphology changes.'},datasets:[],limits:['This is a geometric screen of display meshes and authored animation, not physical strain, stiffness, tissue stress, pressure or material validation.','Sampling does not establish maximum error over unsampled clip time.','A closed indexed mesh can still self-intersect, overlap another part, or represent a boundary rather than material.','Topology is examined without repairing or welding source seams; an unavailable volume is not evidence that the biological organ is open.','Bone shape change is reported as a defect of shared smooth kinematic following; no rigid-bone acceptance follows from transport.']};

for(const [dataset,id] of [['male','r245-male185flat'],['female','r245-female155flat']]){
  const input=await readMotionFixture(modelDirectory,id),model=new MotionModel(input),reference=await loadAnatomyReference(dataset,{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),binding=bindAnatomy(model,reference,{modelHash:sha(new Uint8Array(input)),morphologyRevision:'SOURCE_UNCHANGED'});
  const samples=['walking','squatting','sitting','brushing_teeth'].flatMap(clip=>[0,.25,.5,.75].map(fraction=>({clip,fraction,time_s:fraction*model.animations.find(a=>a.name===clip).duration})));
  const shared=includeSharedBoundaries?sharedSourcePoints(binding):{coincident_source_locations:null,pairs:[]};
  const result={dataset,model_id:id,model_sha256:sha(new Uint8Array(input)),source_pins:reference.sourcePins,binding_version:binding.receipt.schema,binding_registration:binding.receipt.registration,binding_pose_method:binding.receipt.pose_method,source_nodes:reference.sourceNodeCount,samples,palette_checks:[],parts:[]};
  result.continuity={method:'Exact coincident original source positions across distinct source IDs; no proximity threshold, welding or contact inference.',status:includeSharedBoundaries?'MEASURED_SOURCE_COINCIDENCE_SEPARATION_NOT_CONTACT_ACCEPTANCE':'NOT_RUN_OPTION_DISABLED; USE --shared-boundaries WITH_ADEQUATE_MEMORY',columns:['maximum_separation_m','rms_separation_m'],coincident_source_locations:shared.coincident_source_locations,pairs:shared.pairs.map(pair=>({source_ids:pair.source_ids,joint_indices:pair.joint_indices,coincident_source_points:pair.matches.length,bind_separation:separation(pair,binding.meshes.map(m=>m.position)),observations:[]}))};
  const snapshots=samples.map(sample=>{model.pose(sample.clip,sample.time_s);result.palette_checks.push(assertRigidAnatomyPose(model,binding));return model.palettes.map(p=>p.slice())});
  // Keep edge and vertex-link data for one draw group at a time. Retaining the
  // entire atlas topology at once needlessly exceeds small runner heaps.
  for(const mesh of binding.meshes){
    const geometries=mesh.parts.map(part=>{const g=geometry(mesh,part);g.bindVolume=signedVolume(g,mesh.position);return g}),records=geometries.map(g=>({id:g.part.id,names:g.part.names,system:g.part.primarySystem,source_system:g.part.sourceSystem,skinning_mode:g.part.skinningMode,secondary_systems:g.part.secondarySystems,attachment:g.part.attachment||null,component_attachments:g.part.componentAttachments||null,vertices:g.part.vertexCount,topology:g.topology,bind_algebraic_volume_m3:g.volumeEligible?rounded(g.bindVolume):null,volume_status:g.volumeEligible&&Math.abs(g.bindVolume)>1e-15?'CLOSED_ORIENTED_ALGEBRAIC_DIAGNOSTIC_ONLY':'UNAVAILABLE_TOPOLOGY_OR_DEGENERACY',observations:[]}));
    for(const palettes of snapshots){const positions=poseMesh(mesh,palettes[mesh.skin]);for(let i=0;i<geometries.length;i++)records[i].observations.push(measure(geometries[i],positions))}
    result.parts.push(...records);
  }
  for(const palettes of snapshots)for(let i=0;i<shared.pairs.length;i++)result.continuity.pairs[i].observations.push(posedSeparation(shared.pairs[i],binding,palettes));
  result.summary={sampled_poses:samples.length,source_parts:result.parts.length,parts_with_closed_oriented_volume_diagnostic:result.parts.filter(p=>p.volume_status==='CLOSED_ORIENTED_ALGEBRAIC_DIAGNOSTIC_ONLY').length,parts_with_unavailable_volume:result.parts.filter(p=>p.volume_status!=='CLOSED_ORIENTED_ALGEBRAIC_DIAGNOSTIC_ONLY').length};
  assert.equal(result.parts.length,result.source_nodes);assert(result.parts.every(p=>p.observations.length===samples.length));receipt.datasets.push(result);process.stderr.write(dataset+': '+result.parts.length+' exact source parts, '+samples.length+' poses measured\n');
}
await fs.mkdir(path.dirname(path.resolve(output)),{recursive:true});await fs.writeFile(output,JSON.stringify(receipt));
process.stdout.write(JSON.stringify({status:receipt.status,output,datasets:receipt.datasets.map(d=>({dataset:d.dataset,...d.summary})),bytes:(await fs.stat(output)).size},null,2)+'\n');
