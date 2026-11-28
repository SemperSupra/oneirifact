/* Exact source-coordinate witnesses for the two composite knee cartilage IDs.
 * Indexed components are not newly invented anatomical source identities.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {loadAnatomyReference} from '../site/motion/anatomy-motion.js';

const [directory,taxonomyPath,output]=process.argv.slice(2);assert(directory&&taxonomyPath&&output);
const raw=await fs.readFile(taxonomyPath),taxonomy=JSON.parse(raw),fetchImpl=async url=>{const b=await fs.readFile(path.join(directory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
const reference=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),source=new Map(reference.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}])));
const targetIds=['hra_0311_VH_F_articular_cartilage_of_knee_L','hra_0312_VH_F_articular_cartilage_of_knee_R'],atPoint=new Map(),targets=[];
const pointKey=(positions,v)=>positions[v*3]+','+positions[v*3+1]+','+positions[v*3+2];
for(const id of targetIds){
  const {layer,part}=source.get(id),parents=Uint32Array.from({length:part.vertexCount},(_,i)=>i),root=i=>{while(parents[i]!==i){parents[i]=parents[parents[i]];i=parents[i]}return i},join=(a,b)=>{parents[root(a)]=root(b)};
  for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i+=3){const a=layer.indices[i]-part.firstVertex,b=layer.indices[i+1]-part.firstVertex,c=layer.indices[i+2]-part.firstVertex;join(a,b);join(a,c)}
  const groups=new Map();for(let v=0;v<part.vertexCount;v++){const r=root(v);if(!groups.has(r))groups.set(r,[]);groups.get(r).push(v)}
  const components=[...groups.values()].sort((a,b)=>a[0]-b[0]).map((vertices,componentIndex)=>({componentIndex,local_vertex_indices:vertices,local_triangle_indices:[],source_bounds:{min:[Infinity,Infinity,Infinity],max:[-Infinity,-Infinity,-Infinity]},seams:[]}));
  for(const component of components){const ids=new Set(component.local_vertex_indices);for(let k=0;k<part.indexCount;k+=3)if(ids.has(layer.indices[part.firstIndex+k]-part.firstVertex)){assert([0,1,2].every(j=>ids.has(layer.indices[part.firstIndex+k+j]-part.firstVertex)));component.local_triangle_indices.push(k/3)}
    const coordinates=Float64Array.from(component.local_vertex_indices.flatMap(v=>Array.from(layer.positions.subarray((part.firstVertex+v)*3,(part.firstVertex+v)*3+3)))),indices=Uint32Array.from(component.local_triangle_indices.flatMap(t=>Array.from(layer.indices.subarray(part.firstIndex+t*3,part.firstIndex+t*3+3),v=>v-part.firstVertex)));
    component.source_vertices_sha256=createHash('sha256').update(coordinates).digest('hex');component.source_indices_sha256=createHash('sha256').update(indices).digest('hex');component.digest_encoding='Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE.';
    for(const localVertex of component.local_vertex_indices){const v=part.firstVertex+localVertex,key=pointKey(layer.positions,v);if(!atPoint.has(key))atPoint.set(key,[]);atPoint.get(key).push({id,component,localVertex});for(let k=0;k<3;k++){component.source_bounds.min[k]=Math.min(component.source_bounds.min[k],layer.positions[v*3+k]);component.source_bounds.max[k]=Math.max(component.source_bounds.max[k],layer.positions[v*3+k])}}
  }
  targets.push({id,names:part.names,source_geometry_sha256:part.sourceGeometrySha256,components});
}
for(const [id,{layer,part}] of source)if(!targetIds.includes(id))for(let localVertex=0;localVertex<part.vertexCount;localVertex++){
  const hits=atPoint.get(pointKey(layer.positions,part.firstVertex+localVertex));if(!hits)continue;
  for(const hit of hits){let seam=hit.component.seams.find(s=>s.source_id===id);if(!seam){seam={source_id:id,names:part.names,matches:[]};hit.component.seams.push(seam)}seam.matches.push({component_local_vertex:hit.localVertex,host_local_vertex:localVertex})}
}
const result={schema:'oneirifact.anatomy-component-witness/v1',taxonomy_sha256:createHash('sha256').update(raw).digest('hex'),source_pins:reference.sourcePins,method:'Exact source coordinate equality; original indexed connected components sorted by minimum local vertex index. No welding, tolerance, geometry resampling or anatomical IDs added.',targets,limits:['A shared coordinate alone is not an anatomical attachment decision. Host identity, component coverage and conflicting source matches require review.','Unmatched components must not receive invented host assignments.']};
await fs.mkdir(path.dirname(path.resolve(output)),{recursive:true});await fs.writeFile(output,JSON.stringify(result,null,2));
console.log(JSON.stringify(targets.map(t=>({id:t.id,components:t.components.map(c=>({index:c.componentIndex,vertices:c.local_vertex_indices.length,triangles:c.local_triangle_indices.length,seams:c.seams.map(s=>({id:s.source_id,matches:s.matches.length}))}))})),null,2));
