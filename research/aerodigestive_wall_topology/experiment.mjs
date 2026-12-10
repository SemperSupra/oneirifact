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

const groups={
 larynx:/\b(larynx|vocal fold|vocal folds|vocal cord|vocal cords|glottis|epiglottis|cricoid cartilage|thyroid cartilage|arytenoid cartilage)\b/,
 nasal:/\b(nasal cavity|nostril|nasal concha|nasal septum|paranasal sinus|maxillary sinus|frontal sinus|sphenoidal sinus|ethmoidal sinus)\b/,
 pharynx:/\b(pharynx|oropharynx|nasopharynx|laryngopharynx|hypopharynx|pharyngeal constrictor)\b/,
 velum:/\b(soft palate|velum|uvula|levator veli palatini|tensor veli palatini|palatopharyngeus)\b/,
 palate:/\b(hard palate|palatine bone)\b/,
 tongue:/\b(tongue|genioglossus|hyoglossus|styloglossus|palatoglossus)\b/,
 jaw:/\b(mandible|maxilla)\b/,
 lip:/\b(lip|lips|orbicularis oris|buccinator|cheek)\b/,
 trachea:/\b(trachea|tracheal cartilage)\b/,
 esophageal:/\b(esophagus|oesophagus|esophageal sphincter|oesophageal sphincter|cricopharyngeus)\b/
};
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ');
function topology(pos,idx,weld){
 const n=pos.length/3, remap=new Int32Array(n),coords=new Map(),vertices=[];
 for(let i=0;i<n;i++){const xyz=Array.from(pos.subarray(i*3,i*3+3));assert(xyz.every(Number.isFinite));const key=xyz.join(',');if(weld&&coords.has(key))remap[i]=coords.get(key);else{remap[i]=vertices.length;vertices.push(xyz);coords.set(key,remap[i])}}
 const edges=new Map(),faces=new Map(),adj=new Map(),parents=new Int32Array(vertices.length).fill(-1);
 const root=a=>{while(parents[a]!==a){parents[a]=parents[parents[a]];a=parents[a]}return a};
 const mark=a=>{if(parents[a]<0){parents[a]=a;adj.set(a,new Set())}};
 const link=(a,b)=>{mark(a);mark(b);const x=root(a),y=root(b);if(x!==y)parents[y]=x;adj.get(a).add(b);adj.get(b).add(a);const k=a<b?a+':'+b:b+':'+a;let e=edges.get(k);if(!e){e=[0,0];edges.set(k,e)}e[0]++;e[1]+=a<b?1:-1};
 let collapsed=0,zeroArea=0,duplicate=0;
 for(let k=0;k<idx.length;k+=3){const raw=Array.from(idx.subarray(k,k+3));assert(raw.every(x=>Number.isInteger(x)&&x>=0&&x<n));const [a,b,c]=raw.map(x=>remap[x]);if(a===b||b===c||a===c){collapsed++;continue}
  const x=vertices[a],y=vertices[b],z=vertices[c],u=y.map((v,i)=>v-x[i]),v=z.map((v,i)=>v-x[i]);
  if(Math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])===0)zeroArea++;
  const key=[a,b,c].sort((a,b)=>a-b).join(':');if(faces.has(key))duplicate++;faces.set(key,true);
  link(a,b);link(b,c);link(c,a)
 }
 const uf=new Map();for(const a of adj.keys()){const r=root(a);uf.set(r,(uf.get(r)||0)+1)}
 const seen=new Set(),sizes=[];for(const a of adj.keys()){if(seen.has(a))continue;const q=[a];seen.add(a);for(const b of q)for(const c of adj.get(b)){if(!seen.has(c)){seen.add(c);q.push(c)}}sizes.push(q.length)}
 assert.deepEqual(sizes.sort((a,b)=>a-b),[...uf.values()].sort((a,b)=>a-b));
 const incidence=[...edges.values()],boundary=incidence.filter(e=>e[0]===1).length,nonmanifold=incidence.filter(e=>e[0]>2).length,orientation=incidence.filter(e=>e[0]===2&&e[1]!==0).length;
 return {vertices:n,unique_coordinate_vertices:vertices.length,used_vertices:adj.size,triangles:idx.length/3,components:sizes.length,largest_component:sizes.at(-1)||0,boundary_edges:boundary,nonmanifold_edges:nonmanifold,orientation_conflicts:orientation,duplicate_faces:duplicate,collapsed_faces:collapsed,zero_area_faces:zeroArea,closed_edge_screen:adj.size>0&&boundary===0&&nonmanifold===0&&orientation===0&&duplicate===0&&collapsed===0&&zeroArea===0}
}
const tet=new Float64Array([0,0,0,1,0,0,0,1,0,0,0,1]),tf=new Uint32Array([0,2,1,0,1,3,1,2,3,2,0,3]);
assert(topology(tet,tf,true).closed_edge_screen);assert.equal(topology(tet,tf.slice(0,9),true).boundary_edges,3);
assert.equal(topology(tet,new Uint32Array([...tf,0,2,1]),true).duplicate_faces,1);
const dup=new Float64Array([...tet,...tet]),two=new Uint32Array([...tf,...Array.from(tf,x=>x+4)]);
assert.equal(topology(dup,two,false).components,2);assert(!topology(dup,two,true).closed_edge_screen);
const selected=[];
for(const [id,r] of rows){const hits=Object.entries(groups).filter(([g,re])=>r.names.some(n=>re.test(norm(n)))).map(([g])=>g);if(!hits.length)continue;
 const {mesh,part}=loc.get(id),pos=mesh.position.slice(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3),idx=new Uint32Array(mesh.indices.slice(part.firstIndex,part.firstIndex+part.indexCount).map(x=>x-part.firstVertex));
 const raw=topology(pos,idx,false),weld=topology(pos,idx,true);
 const weights=new Set();for(let j=part.firstVertex;j<part.firstVertex+part.vertexCount;j++)for(let s=0;s<mesh.weights.length;s++)for(let k=0;k<4;k++)if(mesh.weights[s][j*4+k]>0)weights.add(mesh.joints[s][j*4+k]);
 const hosts=[...weights].sort((a,b)=>a-b).map(i=>({joint:i,node:m.skins[mesh.skin].joints[i],name:m.doc.nodes[m.skins[mesh.skin].joints[i]]?.name}));
 selected.push({id,names:r.names,category:r.category,groups:hits,attachment_method:part.attachment?.method||null,hosts,raw,weld,geometry_sha256:hash(pos),index_sha256:hash(idx),lumen_boundary_status:'HELD_NO_SEMANTIC_LUMEN_WALL_REGISTRATION'})
}
assert(selected.length>0);
const ext=m.meshes.findIndex(x=>x.skin===0);assert(ext>=0);const neutral=hash(m.vertices(ext));
const baseline=m.palettes.map(p=>p.slice()),baselineSource=hash(m.buffer);
const poses=[];
for(const [name,ctl] of [['jaw',{jawOpenDeg:20}],['tongue',{faceUnits:{TongueOut:.4,TongueUp:.2,JawDrop:.25}}],['pucker',{faceUnits:{LipsKiss:.65}}]]){
 clear();const c=compileDetailControls(m,ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0);
 const changed=selected.map(s=>{const {mesh}=loc.get(s.id),p=m.palettes[mesh.skin],b=baseline[mesh.skin];let max=0;for(const h of s.hosts)for(let k=0;k<16;k++)max=Math.max(max,Math.abs(p[h.joint*16+k]-b[h.joint*16+k]));return {id:s.id,max_host_palette_delta:max,direct_override:s.hosts.some(h=>c.overrides.has(h.node))}});
 poses.push({name,exterior_changed:hash(m.vertices(ext))!==neutral,override_nodes:[...c.overrides.keys()],changed,host_palette_changed:changed.filter(x=>x.max_host_palette_delta>1e-8).length,direct_override_count:changed.filter(x=>x.direct_override).length});
 clear();assert.equal(hash(m.vertices(ext)),neutral);assert.deepEqual(m.palettes.map(p=>hash(p)),baseline.map(p=>hash(p)))
}
assert.equal(hash(m.buffer),baselineSource);
const report={scope:'ACTUAL_ATLAS_CANDIDATE_SURFACE_TOPOLOGY_AND_HOST_REACHABILITY_ONLY',dataset,fixture,source_model_sha256:modelHash,source_inventory_sha256:hash(inventoryBytes),source_pins:ref.sourcePins,prior_census_blob:'37c1fecc9dbac7083d45a5d76796f998c015533c',selected,poses,limits:['Name matches are not semantic wall or lumen registration. Exact-coordinate weld is diagnostic only; not a proposed repair, closure certificate, self-intersection or manifold-vertex proof. Connected components computed over indexed edges.','Palette delta is a kinematic host witness, not tissue strain or deformation; exact anatomical registration and lumen topology held.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({scope:report.scope,dataset,parts:selected.length,raw_closed:selected.filter(x=>x.raw.closed_edge_screen).length,welded_closed:selected.filter(x=>x.weld.closed_edge_screen).length,raw_open:selected.filter(x=>x.raw.boundary_edges>0).length,welded_open:selected.filter(x=>x.weld.boundary_edges>0).length,welded_nonmanifold:selected.filter(x=>x.weld.nonmanifold_edges>0).length,duplicate_faces:selected.filter(x=>x.weld.duplicate_faces>0).length,poses:poses.map(({changed,override_nodes,...p})=>p)}));
