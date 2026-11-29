/* Derived, explicitly unqualified anatomical reference kinematics.
 * Source meshes and source rig remain immutable. A single body-wide proxy cage
 * is evaluated before any visibility selection; every source ID remains legible.
 */
import {IDENTITY,multiply,trs} from './motion-runtime.js';
import {anatomyAgeCompatibility} from '../human/life-stages.js';
import {ANATOMY_RIG_ATTACHMENTS,ANATOMY_RIG_MAP_RECEIPT} from '../human/anatomy-rig-map.js';
import {ANATOMY_COMPONENT_ATTACHMENTS,ANATOMY_COMPONENT_MAP_SCHEMA} from '../human/anatomy-component-map.js';
import {RIGID_COMPONENT,REVIEWED_AXIAL_LBS,continuityRule,verifyContinuitySources,splitContinuityLayers,applyContinuityField,verifyBoundContinuity} from './anatomy-continuity.js';

const check=(ok,message)=>{if(!ok)throw Error(message)};
const finite=a=>{for(const value of a)if(!Number.isFinite(value))return false;return true};
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const scale=(a,s)=>a.map(v=>v*s);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const length=a=>Math.hypot(...a);
const normalize=a=>scale(a,1/(length(a)||1));
const point=(m,p)=>[0,1,2].map(i=>m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12]);
const lerp=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
const COMPONENT={5121:[Uint8Array,1],5123:[Uint16Array,2],5125:[Uint32Array,4],5126:[Float32Array,4]};
const WIDTH={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16};
export const ANATOMY_BINDING_VERSION='oneirifact.reference-kinematics/v3';
export const ANATOMY_LIMITATIONS=Object.freeze([
  'Reference atlas placement uses measured source endcap proxies and explicit stature proxies; anatomical registration is unqualified.',
  'Bones and unreviewed reference components follow rigid source joints. Reviewed female trunk vessels, lung/airway partitions and two ducts use a continuous two-weight axial kinematic field, not tissue mechanics.',
  'Only the explicitly reviewed source-coordinate tissue seams are constrained to remain coincident. Other tissue interfaces, gaps, overlap, nerves and muscles remain unqualified.',
  'The whole atlas skin is a separate rigid reference shell, not the articulated moving human exterior.',
  'Contact, collision, organ sliding, volume preservation, pressure, mass, inertia and physiological response are not simulated.',
  'Source anatomy is incomplete; the female reference lacks a complete upper-limb skeleton. Pregnancy references remain separate.',
  'Different exterior morphology is rebound from its actual rest geometry; source-organ morphology and sex-specific completeness are not established.'
]);
const SOURCE_PINS={male:'18c2089c2878a6729515754795779fd34b59e887809646d45fa84d829e6906d9',female:'513163f8e9cfee7ba3867a5b9f0c5b17f893114061d74ec3d4f43ec12b1e1542'};
const SYSTEM_LABELS={skin:'Exterior / skin',skeletal:'Skeleton',muscular:'Muscles',connective:'Connective tissue',vascular:'Blood vessels',neural:'Nervous system',lymphatic:'Lymphatic system',reproductive:'Reproductive anatomy',respiratory:'Respiratory system',digestive:'Digestive system',urinary:'Urinary system',endocrine:'Endocrine system',sensory:'Sensory organs',cardiac:'Heart',other:'Other / unclassified'};

export function inverseMatrix(a){
  check(a.length===16&&finite(a),'Invalid affine matrix');
  const rows=Array.from({length:4},(_,r)=>Array.from({length:8},(_,c)=>c<4?a[c*4+r]:Number(c-4===r)));
  for(let c=0;c<4;c++){
    let pivot=c;for(let r=c+1;r<4;r++)if(Math.abs(rows[r][c])>Math.abs(rows[pivot][c]))pivot=r;
    check(Math.abs(rows[pivot][c])>1e-12,'Singular bind matrix');[rows[c],rows[pivot]]=[rows[pivot],rows[c]];
    const d=rows[c][c];for(let k=0;k<8;k++)rows[c][k]/=d;
    for(let r=0;r<4;r++)if(r!==c){const f=rows[r][c];for(let k=0;k<8;k++)rows[r][k]-=f*rows[c][k]}
  }
  return new Float64Array(Array.from({length:16},(_,i)=>rows[i%4][4+Math.floor(i/4)]));
}

function bounds(positions){const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let i=0;i<positions.length;i++){const k=i%3;lo[k]=Math.min(lo[k],positions[i]);hi[k]=Math.max(hi[k],positions[i])}check(finite(lo)&&finite(hi),'Empty reference geometry');return {min:lo,max:hi};}
function unionBounds(parts){const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(const b of parts)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],b.min[k]);hi[k]=Math.max(hi[k],b.max[k])}return {min:lo,max:hi};}
function normalArray(positions,indices){
  const out=new Float32Array(positions.length);
  for(let i=0;i<indices.length;i+=3){const a=indices[i]*3,b=indices[i+1]*3,c=indices[i+2]*3,ux=positions[b]-positions[a],uy=positions[b+1]-positions[a+1],uz=positions[b+2]-positions[a+2],vx=positions[c]-positions[a],vy=positions[c+1]-positions[a+1],vz=positions[c+2]-positions[a+2],nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;for(const j of [a,b,c]){out[j]+=nx;out[j+1]+=ny;out[j+2]+=nz}}
  for(let i=0;i<out.length;i+=3){const n=Math.hypot(out[i],out[i+1],out[i+2])||1;out[i]/=n;out[i+1]/=n;out[i+2]/=n}return out;
}

/** Parse static reference GLB without importing a motion model or fitting parts. */
export function parseReferenceGLB(buffer){
  const v=new DataView(buffer);check(v.byteLength>=28&&v.getUint32(0,true)===0x46546c67&&v.getUint32(4,true)===2&&v.getUint32(8,true)===v.byteLength,'Invalid reference GLB');
  const size=v.getUint32(12,true);check(size<=v.byteLength-28&&v.getUint32(16,true)===0x4e4f534a,'Invalid reference JSON chunk');
  const d=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,size))),start=28+size;
  check(v.getUint32(24+size,true)===0x004e4942&&start+v.getUint32(20+size,true)===buffer.byteLength,'Invalid reference binary chunk');
  check(!d.extensionsRequired?.length&&!d.skins?.length&&!d.animations?.length&&!d.images?.length&&d.buffers?.length===1&&!d.buffers[0].uri,'Unsupported animated, textured or external reference');
  check(d.nodes?.length<=5000&&d.meshes?.length<=5000,'Reference node budget');
  const accessor=i=>{
    const a=d.accessors?.[i],bv=d.bufferViews?.[a?.bufferView];check(a&&bv&&!a.sparse&&!a.normalized&&bv.buffer===0,'Unsupported reference accessor');
    const spec=COMPONENT[a.componentType],width=WIDTH[a.type];check(spec&&width&&Number.isInteger(a.count)&&a.count>0&&a.count<=2000000,'Reference accessor budget');
    const [Type,bytes]=spec,stride=bv.byteStride||bytes*width,offset=(bv.byteOffset||0)+(a.byteOffset||0);
    check(stride>=bytes*width&&stride%bytes===0&&offset%bytes===0&&offset>=0&&offset+(a.count-1)*stride+width*bytes<=d.buffers[0].byteLength&&offset+(a.count-1)*stride+width*bytes<=(bv.byteOffset||0)+bv.byteLength,'Reference accessor bounds');
    const data=new Type(a.count*width);for(let n=0;n<a.count;n++)data.set(new Type(buffer,start+offset+n*stride,width),n*width);
    check(finite(data),'Nonfinite reference geometry');return {data,count:a.count,width};
  };
  const parent=new Map(),worlds=[],visiting=new Set();d.nodes.forEach((n,i)=>(n.children||[]).forEach(c=>{check(Number.isInteger(c)&&c>=0&&c<d.nodes.length&&!parent.has(c),'Invalid reference parent');parent.set(c,i)}));
  const world=i=>{if(worlds[i])return worlds[i];check(!visiting.has(i),'Cyclic reference hierarchy');visiting.add(i);const n=d.nodes[i],m=n.matrix?new Float64Array(n.matrix):trs(n.translation||[0,0,0],n.rotation||[0,0,0,1],n.scale||[1,1,1]);check(finite(m),'Nonfinite reference transform');worlds[i]=parent.has(i)?multiply(world(parent.get(i)),m):m;visiting.delete(i);return worlds[i]};
  const parts=[];let vertices=0,indexCount=0;
  d.nodes.forEach((node,ni)=>{if(node.mesh===undefined)return;check(typeof node.name==='string'&&node.name.length>0&&node.name.length<=200,'Reference source ID missing');const mesh=d.meshes[node.mesh];check(mesh,'Missing reference mesh');
    for(const primitive of mesh.primitives){check((primitive.mode??4)===4&&!primitive.targets,'Unsupported reference primitive');const p=accessor(primitive.attributes.POSITION),f=accessor(primitive.indices);check(p.width===3&&f.width===1&&f.data.length%3===0&&Array.from(f.data).every(x=>Number.isInteger(x)&&x>=0&&x<p.count),'Invalid reference triangles');
      const positions=new Float64Array(p.data.length),m=world(ni);for(let i=0;i<p.count;i++)positions.set(point(m,p.data.subarray(i*3,i*3+3)),i*3);
      const material=d.materials?.[primitive.material]?.pbrMetallicRoughness?.baseColorFactor||[.7,.5,.4,1];parts.push({id:node.name,positions,indices:new Uint32Array(f.data),firstVertex:vertices,vertexCount:p.count,firstIndex:indexCount,indexCount:f.data.length,sourceTransform:Array.from(m),bounds:bounds(positions),color:material});vertices+=p.count;indexCount+=f.data.length;
    }
  });
  check(parts.length&&vertices<=2000000,'Empty or oversized reference layer');
  const positions=new Float64Array(vertices*3),indices=new Uint32Array(indexCount);
  for(const p of parts){positions.set(p.positions,p.firstVertex*3);for(let i=0;i<p.indices.length;i++)indices[p.firstIndex+i]=p.indices[i]+p.firstVertex;delete p.positions;delete p.indices}
  return {positions,indices,parts,bounds:bounds(positions),count:vertices,color:parts[0].color};
}

const hex=bytes=>Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
const digest=async data=>hex(await crypto.subtle.digest('SHA-256',data));

async function verifySourceComponentDigests(reference){
  const rules=ANATOMY_COMPONENT_ATTACHMENTS[reference.dataset]||{};
  for(const layer of reference.layers)for(const part of layer.parts){const rule=rules[part.id];if(!rule)continue;part.sourceComponentDigests=[];
    for(const component of rule.components){
      check(component.localVertexIndices.every(v=>Number.isInteger(v)&&v>=0&&v<part.vertexCount)&&component.localTriangleIndices.every(t=>Number.isInteger(t)&&t>=0&&t<part.indexCount/3),'Source component digest bounds differ');
      const coordinates=Float64Array.from(component.localVertexIndices.flatMap(v=>Array.from(layer.positions.subarray((part.firstVertex+v)*3,(part.firstVertex+v)*3+3)))),indices=Uint32Array.from(component.localTriangleIndices.flatMap(t=>Array.from(layer.indices.subarray(part.firstIndex+t*3,part.firstIndex+t*3+3),v=>v-part.firstVertex)));
      const sourceVerticesSha256=await digest(coordinates.buffer),sourceIndicesSha256=await digest(indices.buffer);check(sourceVerticesSha256===component.sourceVerticesSha256&&sourceIndicesSha256===component.sourceIndicesSha256,'Source component vertex or index digest differs');
      part.sourceComponentDigests.push({componentIndex:component.componentIndex,sourceVerticesSha256,sourceIndicesSha256,verification:'VERIFIED_AT_REFERENCE_LOAD'});
    }
  }
  return reference;
}

export async function loadAnatomyReference(dataset,{catalogURL='../anatomy/data/catalog.json',fetchImpl=fetch,onProgress=()=>{},taxonomy=null}={}){
  check(dataset==='male'||dataset==='female','Select a supported anatomical source configuration');
  const url=new URL(catalogURL,globalThis.location?.href||'http://localhost/'),response=await fetchImpl(url.href);check(response.ok,'Anatomy catalog unavailable');
  const bytes=await response.arrayBuffer();check(bytes.byteLength<1000000,'Anatomy catalog budget');const catalog=JSON.parse(new TextDecoder().decode(bytes));
  check(catalog.schema==='oneirifact.reference-viewer/v1','Unsupported anatomy catalog');const source=catalog.datasets.find(d=>d.id===dataset);
  check(source&&source.source_archive_sha256===SOURCE_PINS[dataset],'Anatomy source identity changed');
  const descriptors=source.layers.filter(l=>!l.id.includes('pregnancy'));
  check(descriptors.length>0&&descriptors.length<=20,'Anatomy system budget');
  const excluded=source.layers.filter(l=>!descriptors.includes(l)).map(l=>({id:l.id,reason:'Pregnancy reference is a separate anatomical configuration, not the nonpregnant activity model.'}));
  const layers=[];let completed=0;
  const load=async descriptor=>{
    check(descriptor.id.startsWith(dataset+'-')&&/^data\/[a-z0-9-]+\.glb$/.test(descriptor.file)&&/^[a-f0-9]{64}$/.test(descriptor.sha256)&&descriptor.bytes<=8<<20,'Invalid reference layer descriptor');
    const assetURL=new URL(descriptor.file.replace(/^data\//,''),url),r=await fetchImpl(assetURL.href);check(r.ok,'Anatomical system unavailable: '+descriptor.label);
    const data=await r.arrayBuffer();check(data.byteLength===descriptor.bytes&&await digest(data)===descriptor.sha256,'Anatomical source integrity mismatch: '+descriptor.id);
    const parsed=parseReferenceGLB(data);check(new Set(parsed.parts.map(p=>p.id)).size===descriptor.nodes,'Anatomical source ID census differs');
    completed++;onProgress({completed,total:descriptors.length,label:descriptor.label});return {...parsed,id:descriptor.id,system:descriptor.id.slice(dataset.length+1),label:descriptor.label,sha256:descriptor.sha256,source_triangles:descriptor.source_triangles,display_triangles:descriptor.display_triangles};
  };
  // Limit simultaneous large GLB parses. Loading starts only after user opt-in.
  for(let i=0;i<descriptors.length;i+=3)layers.push(...await Promise.all(descriptors.slice(i,i+3).map(load)));
  const skin=layers.find(l=>l.system==='skin');check(skin,'A whole-body source skin is required for a stable anatomical frame');
  const frame={...skin.bounds,center:skin.bounds.min.map((x,i)=>(x+skin.bounds.max[i])/2),height:skin.bounds.max[1]-skin.bounds.min[1],units:'metres',up:'Y',handedness:'right',basis:'FULL_SOURCE_SKIN_NOT_FILTERED_BOUNDS'};
  check(frame.height>.5&&frame.height<3,'Source body frame outside metre envelope');
  const ids=layers.flatMap(l=>l.parts.map(p=>p.id));check(new Set(ids).size===ids.length,'Duplicate reference IDs across systems');
  let reference={dataset,layers,frame,sourceSkinIds:skin.parts.map(p=>p.id),sourcePins:{archive_sha256:source.source_archive_sha256,catalog_sha256:await digest(bytes),layers:Object.fromEntries(layers.map(l=>[l.id,l.sha256]))},excluded,sourceNodeCount:ids.length,sourceIds:ids,attribution:source.attribution};
  if(taxonomy){
    check(taxonomy.schema==='oneirifact.anatomy-taxonomy/v1'&&taxonomy.datasets?.[dataset],'Unsupported anatomy taxonomy');
    check(/^data\/[a-z0-9-]+\.json$/.test(source.inventory),'Invalid anatomy inventory path');
    const r=await fetchImpl(new URL(source.inventory.replace(/^data\//,''),url).href);check(r.ok,'Anatomy inventory unavailable');const raw=await r.arrayBuffer();check(raw.byteLength<3<<20&&await digest(raw)===taxonomy.datasets[dataset].inventory_sha256,'Anatomy taxonomy inventory identity mismatch');
    reference=regroupReference(reference,taxonomy,JSON.parse(new TextDecoder().decode(raw)));
  }
  return verifySourceComponentDigests(reference);
}

/** Canonical display membership only. No source vertices/triangles/IDs change. */
export function regroupReference(reference,taxonomy,inventory){
  const rule=taxonomy.datasets[reference.dataset];check(Array.isArray(inventory)&&inventory.length===rule.source_nodes,'Anatomy inventory census mismatch');const sourceRows=new Map(inventory.map(r=>[r.id,r])),groups=new Map(),applied=[];
  for(const layer of reference.layers)for(const part of layer.parts){
    const row=sourceRows.get(part.id),correction=rule.corrections[part.id];check(row,'Reference source ID missing from inventory');check(Array.isArray(row.names)&&row.names.every(name=>typeof name==='string'),'Invalid source anatomical names');
    let system=layer.system,secondary=[];
    if(correction){check(correction.source_category===row.category&&correction.source_category===layer.system,'Anatomical correction no longer matches the source category');check(row.names.includes(correction.identity)&&JSON.stringify(row.names)===JSON.stringify(correction.source_names),'Anatomical correction source identity differs');check(typeof correction.primary_system==='string'&&SYSTEM_LABELS[correction.primary_system],'Unknown canonical anatomical system');system=correction.primary_system;secondary=correction.secondary_systems||[];check(Array.isArray(secondary)&&secondary.every(s=>SYSTEM_LABELS[s]),'Unknown secondary anatomy membership');applied.push(part.id)}
    const memberships=[...new Set([system,...secondary])],key=memberships.join('--');if(!groups.has(key))groups.set(key,{key,system,memberships,label:SYSTEM_LABELS[system],parts:[],count:0,indexCount:0,color:layer.color,inputs:new Set()});const group=groups.get(key);
    group.parts.push({layer,sourcePart:part,names:[...row.names],firstVertex:group.count,firstIndex:group.indexCount,sourceSystem:layer.system,primarySystem:system,secondarySystems:secondary});group.count+=part.vertexCount;group.indexCount+=part.indexCount;group.inputs.add(layer.id);
  }
  const layers=Array.from(groups.values(),group=>{
    const positions=new Float64Array(group.count*3),indices=new Uint32Array(group.indexCount),parts=[];
    for(const p of group.parts){const src=p.sourcePart;positions.set(p.layer.positions.subarray(src.firstVertex*3,(src.firstVertex+src.vertexCount)*3),p.firstVertex*3);for(let i=0;i<src.indexCount;i++)indices[p.firstIndex+i]=p.layer.indices[src.firstIndex+i]-src.firstVertex+p.firstVertex;
      parts.push({...src,names:p.names,firstVertex:p.firstVertex,firstIndex:p.firstIndex,sourceSystem:p.sourceSystem,primarySystem:p.primarySystem,secondarySystems:p.secondarySystems,sourceLayer:p.layer.id,sourceGeometrySha256:p.layer.sha256});}
    return {id:reference.dataset+'-'+group.key,system:group.system,memberships:group.memberships,label:group.label,positions,indices,parts,count:group.count,color:group.color,bounds:bounds(positions),sha256:null,sourceFiles:[...group.inputs],classification:'EXACT_SOURCE_ID_MEMBERSHIP_CORRECTION'};
  });
  check(layers.reduce((n,l)=>n+l.count,0)===reference.layers.reduce((n,l)=>n+l.count,0)&&layers.reduce((n,l)=>n+l.indices.length,0)===reference.layers.reduce((n,l)=>n+l.indices.length,0),'Anatomy regrouping changed geometry census');
  return {...reference,layers,taxonomy:{schema:taxonomy.schema,version:taxonomy.version??null,revision:taxonomy.revision??null,applied_source_ids:applied,geometry:'UNCHANGED_SOURCE_COORDINATES_AND_TRIANGLES',secondary_memberships:'SINGLE_GEOMETRY_WITH_MULTIPLE_FILTER_MEMBERSHIPS'}};
}

/** Source endcaps are geometric proxies, not claimed anatomical joint centers. */
function endcap(reference,id,upper){
  for(const layer of reference.layers){const part=layer.parts.find(p=>p.id===id);if(!part)continue;const lo=part.bounds.min[1],hi=part.bounds.max[1],span=hi-lo;let total=0,p=[0,0,0];
    for(let i=part.firstVertex;i<part.firstVertex+part.vertexCount;i++){const y=layer.positions[i*3+1];if(upper?y>=hi-span*.10:y<=lo+span*.10){for(let k=0;k<3;k++)p[k]+=layer.positions[i*3+k];total++}}
    if(total)return {point:scale(p,1/total),evidence:{id,method:upper?'upper_y_10_percent_vertex_mean':'lower_y_10_percent_vertex_mean'}};
  }return null;
}

function targetJoints(model,skinIndex){
  const skin=model.skins[skinIndex];check(skin&&skin.joints.length>=20,'Anatomy requires the admitted skeletal adapter');
  const map=new Map();skin.joints.forEach((ni,j)=>{const full=model.doc.nodes[ni]?.name||'',name=full.replace(/^.*(?:[:/]|__)/,'');check(!map.has(name),'Ambiguous joint name inside actor skin');const rest=inverseMatrix(skin.inverseBind.subarray(j*16,j*16+16));map.set(name,{name,index:j,node:ni,point:[rest[12],rest[13],rest[14]],matrix:rest})});
  // Paired products may prefix the names with `actor-a_`; suffix matching is
  // restricted to this exact skin and rejects ambiguity.
  const joint=name=>{let q=map.get(name);if(!q){const candidates=Array.from(map.values()).filter(x=>x.name.endsWith('_'+name)||x.name.endsWith('.'+name));check(candidates.length===1,'Unsupported or ambiguous actor joint: '+name);q=candidates[0]}return q};
  return {skin,map,joint};
}

function rotationBetween(a,b){const u=normalize(a),v=normalize(b),c=Math.max(-1,Math.min(1,dot(u,v)));let axis=cross(u,v),s=length(axis);
  if(s<1e-10){if(c>0)return p=>p;axis=normalize(cross(u,Math.abs(u[0])<.8?[1,0,0]:[0,1,0]));return p=>sub(scale(axis,2*dot(axis,p)),p)}
  axis=scale(axis,1/s);return p=>add(add(scale(p,c),scale(cross(axis,p),s)),scale(axis,dot(axis,p)*(1-c)));
}
function segmentTransform(s0,s1,t0,t1,radialScale){
  const u=sub(s1,s0),v=sub(t1,t0),ul=length(u),vl=length(v);check(ul>1e-5&&vl>1e-5,'Degenerate anatomical cage segment');const e=scale(u,1/ul),rotate=rotationBetween(u,v),alongScale=vl/ul;
  const run=p=>{const delta=sub(p,s0),along=dot(delta,e),offset=add(scale(e,along*alongScale),scale(sub(delta,scale(e,along)),radialScale));return add(t0,rotate(offset))};
  const zero=run([0,0,0]),cols=[[1,0,0],[0,1,0],[0,0,1]].map(p=>sub(run(p),zero));return new Float64Array([...cols[0],0,...cols[1],0,...cols[2],0,...zero,1]);
}

function sourceCage(reference,target,bodyBounds){
  const f=reference.frame,H=f.height,y0=f.min[1],cx=f.center[0],cz=f.center[2],targetHeight=bodyBounds.max[1]-bodyBounds.min[1],ratio=targetHeight/H;
  const p=(x,y,z=0)=>[cx+x*H,y0+y*H,cz+z*H],anchors={},evidence=[];
  const assign=(name,value,source)=>{anchors[name]=value;evidence.push({anchor:name,point:value,...source})};
  for(const [name,y,z] of [['spine05',.53,-.018],['spine04',.59,-.022],['spine03',.65,-.020],['spine02',.70,-.025],['spine01',.77,-.030],['neck01',.85,-.005],['neck02',.87,0],['neck03',.89,.005],['head',.91,.008]])assign(name,p(0,y,z),{method:'declared_full_body_stature_proxy',accepted_anatomical_landmark:false});
  assign('headTip',p(0,1,.01),{method:'full_source_skin_height_proxy',accepted_anatomical_landmark:false});
  for(const side of ['L','R']){
    const sign=side==='L'?1:-1,male=reference.dataset==='male';
    const femur=male?(side==='L'?'FJ3259':'FJ3365'):(side==='L'?'hra_0405_VH_F_femur_L':'hra_0406_VH_F_femur_R');
    const tibia=male?(side==='L'?'FJ3282':'FJ3387'):(side==='L'?'hra_0919_VH_F_tibia_L':'hra_0920_VH_F_tibia_R');
    const humerus=male?(side==='L'?'FJ3262':'FJ3368'):null;
    const specifications=[['upperleg01',femur,true,p(sign*.055,.53,-.006)],['lowerleg01',femur,false,p(sign*.055,.27,-.006)],['foot',tibia,false,p(sign*.055,.045,-.006)],['upperarm01',humerus,true,p(sign*.105,.81,-.015)],['lowerarm01',humerus,false,p(sign*(male?.135:.155),.65,-.005)],['wrist',null,false,p(sign*(male?.165:.235),.53,.010)]];
    for(const [name,id,upper,fallback] of specifications){const hit=id&&endcap(reference,id,upper);assign(name+'.'+side,hit?.point||fallback,hit?{...hit.evidence,accepted_anatomical_landmark:false}:{method:'declared_full_body_stature_proxy',reason:id?'source proxy unavailable':'source landmark not available',accepted_anatomical_landmark:false})}
    assign('toe2-1.'+side,p(sign*.055,.035,.065),{method:'declared_source_foot_proxy',accepted_anatomical_landmark:false});
    const hand=add(anchors['wrist.'+side],p(sign*.025,-.065,.015).map((x,i)=>x-[cx,y0,cz][i]));assign('finger3-1.'+side,hand,{method:'declared_source_hand_proxy',accepted_anatomical_landmark:false});
    for(const [name,a,b,t] of [['upperleg02','upperleg01','lowerleg01',.36],['lowerleg02','lowerleg01','foot',.5],['upperarm02','upperarm01','lowerarm01',.3],['lowerarm02','lowerarm01','wrist',.5]])assign(name+'.'+side,lerp(anchors[a+'.'+side],anchors[b+'.'+side],t),{method:'subdivision_of_source_segment_proxy',accepted_anatomical_landmark:false});
  }
  const definitions=[['spine05','spine04','axial'],['spine04','spine03','axial'],['spine03','spine02','axial'],['spine02','spine01','axial'],['spine01','neck01','axial'],['neck01','neck02','axial'],['neck02','neck03','axial'],['neck03','head','axial'],['head','headTip','axial']];
  for(const side of ['L','R'])for(const [a,b,region] of [['upperleg01','upperleg02','leg'],['upperleg02','lowerleg01','leg'],['lowerleg01','lowerleg02','leg'],['lowerleg02','foot','leg'],['foot','toe2-1','leg'],['upperarm01','upperarm02','arm'],['upperarm02','lowerarm01','arm'],['lowerarm01','lowerarm02','arm'],['lowerarm02','wrist','arm'],['wrist','finger3-1','arm']])definitions.push([a+'.'+side,b+'.'+side,region]);
  const segments=definitions.map(([a,b,region])=>{const joint=target.joint(a),t0=joint.point,t1=b==='headTip'?[t0[0],bodyBounds.max[1],t0[2]]:target.joint(b).point;return {name:a,joint:joint.index,sourceStart:anchors[a],sourceEnd:anchors[b],targetStart:t0,targetEnd:t1,region,matrix:Array.from(segmentTransform(anchors[a],anchors[b],t0,t1,ratio))}});
  const seed=new Float64Array([ratio,0,0,0,0,ratio,0,0,0,0,ratio,0,(bodyBounds.min[0]+bodyBounds.max[0])/2-cx*ratio,bodyBounds.min[1]-y0*ratio,(bodyBounds.min[2]+bodyBounds.max[2])/2-cz*ratio,1]);
  return {segments,evidence,seed:Array.from(seed),scale:ratio};
}

function distanceSquared(p,segment){const a=segment.sourceStart,u=sub(segment.sourceEnd,a),t=Math.max(0,Math.min(1,dot(sub(p,a),u)/dot(u,u))),q=sub(p,add(a,scale(u,t)));return dot(q,q)}

// Exact admitted source identities already used by the registration cage.
// The remaining structures use an explicitly recorded geometric proxy.

function attachRigidPart(reference,target,layer,part,position,weights,joints){
  const scores=new Float64Array(target.skin.joints.length);let area=0;
  for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i+=3){
    const a=layer.indices[i],b=layer.indices[i+1],c=layer.indices[i+2],ux=position[b*3]-position[a*3],uy=position[b*3+1]-position[a*3+1],uz=position[b*3+2]-position[a*3+2],vx=position[c*3]-position[a*3],vy=position[c*3+1]-position[a*3+1],vz=position[c*3+2]-position[a*3+2],doubleArea=Math.hypot(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx);area+=doubleArea;
    for(const vertex of [a,b,c])for(let k=0;k<4;k++)scores[joints[vertex*4+k]]+=doubleArea*weights[vertex*4+k];
  }
  if(area===0)for(let vertex=part.firstVertex;vertex<part.firstVertex+part.vertexCount;vertex++)for(let k=0;k<4;k++)scores[joints[vertex*4+k]]+=weights[vertex*4+k];
  let chosen=0;for(let j=1;j<scores.length;j++)if(scores[j]>scores[chosen])chosen=j;
  const exact=ANATOMY_RIG_ATTACHMENTS[reference.dataset]?.[part.id];if(exact){if(part.names?.length)check(part.names.includes(exact.identity)&&JSON.stringify(part.names)===JSON.stringify(exact.source_names),'Anatomical bone attachment source identity differs');chosen=target.joint(exact.joint).index;}
  for(let vertex=part.firstVertex;vertex<part.firstVertex+part.vertexCount;vertex++){joints.set([chosen,0,0,0],vertex*4);weights.set([1,0,0,0],vertex*4)}
  const node=target.skin.joints[chosen],joint=Array.from(target.map.values()).find(j=>j.index===chosen);
  return {sourceId:part.id,sourceIdentity:exact?.identity||null,joint:chosen,node,jointName:joint.name,method:exact?(exact.host_bone_id?'EXACT_SOURCE_REGION_TO_REVIEWED_BONE_HOST':'EXACT_SOURCE_BONE_ID_TO_SOURCE_RIG_JOINT'):area>0?'DOMINANT_SURFACE_AREA_INTEGRATED_CAGE_JOINT_PROXY':'DOMINANT_VERTEX_CAGE_JOINT_PROXY_DEGENERATE_SURFACE',reviewedHostSourceId:exact?.host_bone_id||null,mappingProvenance:exact?ANATOMY_RIG_MAP_RECEIPT.schema:null,poseRule:'ONE_RIGID_PALETTE_PER_SOURCE_STRUCTURE',anatomical_attachment:'UNQUALIFIED',continuity:'NOT_ENFORCED_BETWEEN_PARTS'};
}

function attachSourceComponents(reference,target,sourceParts,layer,part,weights,joints,fallback){
  const rule=ANATOMY_COMPONENT_ATTACHMENTS[reference.dataset]?.[part.id];if(!rule)return undefined;
  check((part.sourceGeometrySha256||layer.sha256)===rule.sourceGeometrySha256,'Source component geometry identity differs');if(part.names?.length)check(JSON.stringify(part.names)===JSON.stringify(rule.sourceNames),'Source component names differ');
  const parents=Int32Array.from({length:part.vertexCount},(_,i)=>i),root=i=>{while(parents[i]!==i){parents[i]=parents[parents[i]];i=parents[i]}return i},join=(a,b)=>{parents[root(a)]=root(b)};
  for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i+=3){const a=layer.indices[i]-part.firstVertex,b=layer.indices[i+1]-part.firstVertex,c=layer.indices[i+2]-part.firstVertex;join(a,b);join(a,c)}
  const byRoot=new Map();for(let v=0;v<part.vertexCount;v++){const key=root(v);if(!byRoot.has(key))byRoot.set(key,[]);byRoot.get(key).push(v)}const components=[...byRoot.values()].sort((a,b)=>a[0]-b[0]);check(components.length===rule.components.length,'Source component census differs');
  return rule.components.map((component,index)=>{
    const verified=part.sourceComponentDigests?.[index];check(verified?.sourceVerticesSha256===component.sourceVerticesSha256&&verified?.sourceIndicesSha256===component.sourceIndicesSha256,'Source component digests were not verified at reference load');
    check(component.componentIndex===index&&JSON.stringify(component.localVertexIndices)===JSON.stringify(components[index]),'Source component vertex ownership differs');const vertices=new Set(components[index]),triangles=[];
    for(let i=0;i<part.indexCount;i+=3)if(vertices.has(layer.indices[part.firstIndex+i]-part.firstVertex)){check([0,1,2].every(k=>vertices.has(layer.indices[part.firstIndex+i+k]-part.firstVertex)),'Source triangle crosses declared components');triangles.push(i/3)}check(JSON.stringify(triangles)===JSON.stringify(component.localTriangleIndices),'Source component triangles differ');
    for(const seam of component.sourceSeamWitnesses){const host=sourceParts.get(seam.source_id);check(host,'Source component host witness is missing');if(host.part.names?.length)check(JSON.stringify(host.part.names)===JSON.stringify(seam.names),'Source host witness identity differs');for(const match of seam.matches){check(vertices.has(match.component_local_vertex)&&match.host_local_vertex>=0&&match.host_local_vertex<host.part.vertexCount,'Source host vertex witness differs');for(let k=0;k<3;k++)check(layer.positions[(part.firstVertex+match.component_local_vertex)*3+k]===host.layer.positions[(host.part.firstVertex+match.host_local_vertex)*3+k],'Source component seam coordinate differs')}}
    const selected=component.joint?target.joint(component.joint):{index:fallback.joint,node:fallback.node,name:fallback.jointName};for(const v of components[index]){joints.set([selected.index,0,0,0],(part.firstVertex+v)*4);weights.set([1,0,0,0],(part.firstVertex+v)*4)}
    return {componentIndex:index,localVertexIndices:[...components[index]],localTriangleIndices:triangles,joint:selected.index,node:selected.node,jointName:selected.name,reviewedHostSourceId:component.sourceHostId,sourceHostIds:component.sourceSeamWitnesses.map(s=>s.source_id),method:component.joint?'EXACT_SOURCE_COMPONENT_TO_REVIEWED_BONE_HOST':'UNMATCHED_COMPONENT_DOMINANT_PROXY_HOLD',mappingProvenance:ANATOMY_COMPONENT_MAP_SCHEMA,sourcePartId:part.id,sourceIdentityRetained:true,poseRule:'ONE_RIGID_PALETTE_PER_ORIGINAL_INDEXED_COMPONENT',sourceVerticesSha256:verified.sourceVerticesSha256,sourceIndicesSha256:verified.sourceIndicesSha256,sourceDigestVerification:verified.verification,anatomical_attachment:'UNQUALIFIED'};
  });
}

/** Once per upload, reject undeclared blending, malformed influence arrays and
 * source identities outside the explicit continuous-tissue review. This guard
 * is shared by the renderer and CPU tests; it is not a tissue acceptance test.
 */
export function assertAnatomySkinningLayout(model,binding){
  check(binding?.receipt?.schema===ANATOMY_BINDING_VERSION&&binding.meshes?.length,'The anatomical display requires the current source-reviewed binding');
  let rigidParts=0,continuousParts=0;
  for(const mesh of binding.meshes){
    check([RIGID_COMPONENT,REVIEWED_AXIAL_LBS].includes(mesh.skinningMode),'Unknown anatomical skinning mode');
    check(Number.isInteger(mesh.skin)&&model.skins[mesh.skin]&&Number.isInteger(mesh.count)&&mesh.count>0&&mesh.position?.length===mesh.count*3&&mesh.normals?.length===mesh.position.length&&mesh.weightSets===1&&mesh.joints?.length===1&&mesh.weights?.length===1&&mesh.joints[0]?.length===mesh.count*4&&mesh.weights[0]?.length===mesh.count*4&&finite(mesh.position)&&finite(mesh.normals),'Invalid anatomical binding arrays');
    let vertices=0,indices=0;
    for(const part of mesh.parts){
      check(part.skinningMode===mesh.skinningMode&&part.firstVertex===vertices&&part.firstIndex===indices&&Number.isInteger(part.vertexCount)&&part.vertexCount>0&&Number.isInteger(part.indexCount)&&part.indexCount>0&&part.indexCount%3===0,'Anatomical source part ranges or modes differ');
      vertices+=part.vertexCount;indices+=part.indexCount;check(vertices<=mesh.count&&indices<=mesh.indices.length,'Anatomical source part range exceeds mesh');
      for(let i=part.firstIndex;i<indices;i++){const vertex=mesh.indices[i];check(Number.isInteger(vertex)&&vertex>=part.firstVertex&&vertex<vertices,'Anatomical triangle crosses its declared source part');}
      const rule=continuityRule(mesh.referenceDataset,part.id),continuous=part.skinningMode===REVIEWED_AXIAL_LBS,used=new Set();
      if(continuous){
        check(rule?.mode===REVIEWED_AXIAL_LBS&&part.attachment?.method==='EXACT_SOURCE_CONTINUITY_AXIAL_FIELD'&&part.attachment.mappingProvenance==='oneirifact.reviewed-source-continuity-map/v1'&&part.attachment.sourceGeometrySha256===rule.sourceGeometrySha256&&part.vertexCount===rule.vertexCount&&part.indexCount===rule.indexCount,'Unreviewed anatomical part cannot use continuous skinning');continuousParts++;
      }else{check(!rule||rule.mode===RIGID_COMPONENT,'Reviewed tissue requires its declared continuous field');if(rule)check(part.attachment?.method==='EXACT_SOURCE_RIGID_COMPARTMENT'&&part.attachment.compartment===rule.compartment&&part.attachment.reviewedHostSourceId===rule.hostSourceId&&part.attachment.mappingProvenance==='oneirifact.reviewed-source-continuity-map/v1'&&part.attachment.sourceGeometrySha256===rule.sourceGeometrySha256,'Reviewed rigid compartment attachment differs');rigidParts++}
      for(let v=part.firstVertex;v<vertices;v++){
        let total=0,active=0;for(let k=0;k<4;k++){
          const j=mesh.joints[0][v*4+k],w=mesh.weights[0][v*4+k];check(Number.isInteger(j)&&j>=0&&j<model.skins[mesh.skin].joints.length&&Number.isFinite(w)&&w>=0&&w<=1,'Invalid anatomical skin joint or weight');total+=w;if(w>0){used.add(j);active++}
          if(k>=(continuous?2:1))check(w===0&&j===0,'Anatomical skinning has undeclared extra influence slots');
        }
        check(active>0&&active<=(continuous?2:1)&&Math.abs(total-1)<2e-7,'Anatomical weights must be normalized within the declared influence count');
        if(!continuous)check(mesh.weights[0][v*4]===1,'Rigid reference structure has nonrigid skin weights');
      }
      if(continuous){
        check(Array.isArray(part.attachment.jointIndices)&&Array.isArray(part.attachment.jointNames)&&part.attachment.jointIndices.length===part.attachment.jointNames.length&&JSON.stringify([...used].sort((a,b)=>a-b))===JSON.stringify(part.attachment.jointIndices),'Continuous tissue palette declaration differs');
        for(let i=0;i<part.attachment.jointIndices.length;i++){
          const j=part.attachment.jointIndices[i],name=model.doc.nodes[model.skins[mesh.skin].joints[j]]?.name||'',declared=part.attachment.jointNames[i];check(/^(spine0[1-5]|neck0[1-3]|head)$/.test(declared)&&(name===declared||name.endsWith('_'+declared)||name.endsWith('.'+declared)||name.endsWith(':'+declared)||name.endsWith('/'+declared)),'Continuous tissue palette is outside the reviewed axial chain');
        }
        const chain=['spine05','spine04','spine03','spine02','spine01','neck01','neck02','neck03','head'],order=new Map(part.attachment.jointIndices.map((j,i)=>[j,chain.indexOf(part.attachment.jointNames[i])]));for(let v=part.firstVertex;v<vertices;v++)if(mesh.weights[0][v*4]>0&&mesh.weights[0][v*4+1]>0)check(Math.abs(order.get(mesh.joints[0][v*4])-order.get(mesh.joints[0][v*4+1]))===1,'Continuous tissue weights must use adjacent axial palettes');
      }else{
        const expected=new Int32Array(part.vertexCount).fill(part.attachment?.joint);check(Number.isInteger(part.attachment?.joint),'Rigid anatomical source attachment is missing');
        if(rule){const name=model.doc.nodes[model.skins[mesh.skin].joints[part.attachment.joint]]?.name||'',host=rule.rigidJoint;check(name===host||name.endsWith('_'+host)||name.endsWith('.'+host)||name.endsWith(':'+host)||name.endsWith('/'+host),'Reviewed rigid compartment uses a different source host');}
        for(const component of part.componentAttachments||[])for(const localVertex of component.localVertexIndices){check(Number.isInteger(localVertex)&&localVertex>=0&&localVertex<part.vertexCount&&Number.isInteger(component.joint),'Rigid source component vertex or joint differs');expected[localVertex]=component.joint}
        for(let v=part.firstVertex;v<vertices;v++)check(mesh.joints[0][v*4]===expected[v-part.firstVertex],'Rigid anatomical vertex differs from its declared component');
      }
    }
    check(vertices===mesh.count&&indices===mesh.indices.length,'Anatomical source part coverage is incomplete');
  }
  return {status:'VALIDATED_SOURCE_REVIEWED_SKINNING_LAYOUT',rigid_parts:rigidParts,continuous_parts:continuousParts};
}

/** Call before drawing each posed assembly. A source scale/shear must stop the
 * rigid reference presentation rather than silently deform bones or organs.
 * Tolerance is numerical matrix roundoff, not an anatomical acceptance band.
 */
export function assertRigidAnatomyPose(model,binding,{tolerance=2e-5}={}){
  check(Number.isFinite(tolerance)&&tolerance>0&&tolerance<=1e-3,'Invalid rigid palette numerical tolerance');const checked=new Set();let maximumError=0;
  for(const mesh of binding.meshes)for(const part of mesh.parts)for(const attachment of part.componentAttachments||[part.attachment])for(const joint of attachment?.jointIndices||[attachment?.joint]){
    check(Number.isInteger(joint),'Anatomy structure lacks a rigid attachment');const key=mesh.skin+':'+joint;if(checked.has(key))continue;checked.add(key);
    const palette=model.palettes[mesh.skin],a=joint*16;check(palette&&a+16<=palette.length,'Anatomy palette unavailable');const m=palette.subarray(a,a+16);check(finite(m),'Nonfinite anatomical source palette');
    let error=Math.max(Math.abs(m[3]),Math.abs(m[7]),Math.abs(m[11]),Math.abs(m[15]-1));
    for(let c=0;c<3;c++)for(let d=c;d<3;d++){const dot=m[c*4]*m[d*4]+m[c*4+1]*m[d*4+1]+m[c*4+2]*m[d*4+2];error=Math.max(error,Math.abs(dot-Number(c===d)))}
    const determinant=m[0]*(m[5]*m[10]-m[6]*m[9])-m[4]*(m[1]*m[10]-m[2]*m[9])+m[8]*(m[1]*m[6]-m[2]*m[5]);error=Math.max(error,Math.abs(determinant-1));maximumError=Math.max(maximumError,error);
    check(error<=tolerance,'Nonrigid source joint palette; anatomical reference stopped: '+key);
  }
  return {status:'RIGID_SOURCE_PALETTES',checked_joint_palettes:checked.size,maximum_orthonormal_affine_error:maximumError,numerical_tolerance:tolerance};
}

/** Always recompute from this model's inverse binds and original exterior.
 * No global/name-only cache and no dependence on current pose or visibility.
 */
export function bindAnatomy(model,reference,{skinIndex=0,actorIndex=0,modelHash=null,morphologyRevision=null,explicitAdultReference=false}={}){
  const saved=model.parametricReceipt||model.doc?.extras?.oneirifact_parametric_motion;
  const design=model.parametricDesigns?.get(skinIndex)||(saved?.actor_index===skinIndex?(model.parametricDesign||saved.design):saved?.actor_receipts?.find(r=>r.actor_index===skinIndex)?.design);
  const age=design?.shape?.common?.age_years,ageCompatibility=age===undefined?null:anatomyAgeCompatibility(age,{explicitAdultReference});
  check(!ageCompatibility||ageCompatibility.referenceDisplayAllowed,'The available atlas is an adult reference. Age-matched internal anatomy is not available for this younger body.');
  check(reference?.layers?.length&&reference.frame?.basis==='FULL_SOURCE_SKIN_NOT_FILTERED_BOUNDS','Missing complete reference frame');
  const target=targetJoints(model,skinIndex),sourceMeshes=model.meshes.filter(m=>m.skin===skinIndex&&m.motionRole!=='SOURCE_MAPPED_WARDROBE');check(sourceMeshes.length,'Actor exterior missing');
  const sourceParts=new Map(reference.layers.flatMap(layer=>layer.parts.map(part=>[part.id,{layer,part}])));
  const continuityReview=verifyContinuitySources(reference,sourceParts);
  const bodyBounds=unionBounds(sourceMeshes.map(m=>bounds(m.position))),cage=sourceCage(reference,target,bodyBounds),H=reference.frame.height,epsilon=(H*.012)**2;
  const meshes=splitContinuityLayers(reference).map(layer=>{
    const position=new Float32Array(layer.positions.length),weights=new Float32Array(layer.count*4),joints=new Uint16Array(layer.count*4),segments=cage.segments.map(s=>{const u=sub(s.sourceEnd,s.sourceStart);return {...s,u,lengthSquared:dot(u,u)}}),best=new Int32Array(4),dist=new Float64Array(4),raw=new Float64Array(4);
    for(let i=0;i<layer.count;i++){
      const x=layer.positions[i*3],y=layer.positions[i*3+1],z=layer.positions[i*3+2];dist.fill(Infinity);best.fill(-1);
      // Coordinate-only smooth axial core discourages arm segments from moving
      // the central thorax. Neither layer labels nor visibility enter this field.
      const heightFraction=(y-reference.frame.min[1])/H,coreRadius=H*(.07+.02*Math.sin(Math.PI*Math.max(0,Math.min(1,(heightFraction-.53)/.32)))),armPenalty=20*Math.max(0,coreRadius-Math.abs(x-reference.frame.center[0]))**2;
      for(let si=0;si<segments.length;si++){const s=segments[si],a=s.sourceStart,u=s.u,dx=x-a[0],dy=y-a[1],dz=z-a[2],t=Math.max(0,Math.min(1,(dx*u[0]+dy*u[1]+dz*u[2])/s.lengthSquared)),px=dx-u[0]*t,py=dy-u[1]*t,pz=dz-u[2]*t,d=px*px+py*py+pz*pz+(s.region==='arm'?armPenalty:0);let n=3;if(d>=dist[n])continue;while(n>0&&dist[n-1]>d){dist[n]=dist[n-1];best[n]=best[n-1];n--}dist[n]=d;best[n]=si;}
      let sum=0;for(let k=0;k<4;k++){raw[k]=1/(dist[k]+epsilon)**2;sum+=raw[k]}check(Number.isFinite(sum)&&sum>0,'Invalid reference cage weights');
      let qx=0,qy=0,qz=0;for(let k=0;k<4;k++){const s=segments[best[k]],m=s.matrix,w=raw[k]/sum;weights[i*4+k]=w;joints[i*4+k]=s.joint;qx+=(m[0]*x+m[4]*y+m[8]*z+m[12])*w;qy+=(m[1]*x+m[5]*y+m[9]*z+m[13])*w;qz+=(m[2]*x+m[6]*y+m[10]*z+m[14])*w;}
      check(Number.isFinite(qx)&&Number.isFinite(qy)&&Number.isFinite(qz),'Nonfinite derived anatomy position');position[i*3]=qx;position[i*3+1]=qy;position[i*3+2]=qz;
    }
    const attachments=layer.parts.map(part=>{const original=attachRigidPart(reference,target,layer,part,position,weights,joints);return applyContinuityField(reference,target,cage,layer,part,weights,joints,original)}),componentAttachments=layer.parts.map((part,i)=>attachSourceComponents(reference,target,sourceParts,layer,part,weights,joints,attachments[i])),referenceShell=layer.parts.every(p=>reference.sourceSkinIds?.includes(p.id));
    return {id:layer.id+'-actor-'+actorIndex,referenceDataset:reference.dataset,skinningMode:layer.skinningMode,system:layer.system,memberships:layer.memberships||[layer.system],label:layer.label,actorIndex,skinIndex,skin:skinIndex,position,normals:normalArray(position,layer.indices),indices:new Uint32Array(layer.indices),count:layer.count,joints:[joints],weights:[weights],weightSets:1,color:[...layer.color.slice(0,3),layer.system==='skin'?.14:1],referenceShell,motionRole:referenceShell?'RIGID_REFERENCE_SHELL_NOT_ARTICULATED_BODY':layer.skinningMode===REVIEWED_AXIAL_LBS?'REVIEWED_CONTINUOUS_TISSUE_KINEMATICS':'RIGID_REFERENCE_STRUCTURE_ASSEMBLY',sourceIds:layer.parts.map(p=>p.id),parts:layer.parts.map((p,i)=>({id:p.id,skinningMode:layer.skinningMode,names:[...(p.names||[])],firstVertex:p.firstVertex,vertexCount:p.vertexCount,firstIndex:p.firstIndex,indexCount:p.indexCount,sourceSystem:p.sourceSystem||layer.system,primarySystem:p.primarySystem||layer.system,secondarySystems:p.secondarySystems||[],attachment:attachments[i],componentAttachments:componentAttachments[i]})),sourceGeometrySha256:layer.sha256,sourcePositions:layer.positions,bindingState:layer.skinningMode===REVIEWED_AXIAL_LBS?'HOLD_CONTINUOUS_KINEMATICS_NOT_TISSUE_MECHANICS':'HOLD_RIGID_REFERENCE_ASSEMBLY'};
  });
  const systems=[];for(const layer of reference.layers)for(const id of layer.memberships||[layer.system]){const existing=systems.find(s=>s.id===id);if(existing)existing.sourceNodes+=layer.parts.length;else systems.push({id,label:SYSTEM_LABELS[id]||layer.label,sourceNodes:layer.parts.length})}
  const binding={meshes,layers:meshes,systems,receipt:{schema:ANATOMY_BINDING_VERSION,version:3,dataset:reference.dataset,actorIndex,skinIndex,target_model_sha256:modelHash,target_morphology_revision:morphologyRevision,age_compatibility:ageCompatibility,source_pins:reference.sourcePins,source_node_count:reference.sourceNodeCount,source_ids:reference.sourceIds,excluded:reference.excluded,taxonomy:reference.taxonomy||null,source_frame:reference.frame,target_rest_bounds:bodyBounds,registration_seed_matrix:cage.seed,registration_method:'shared_source_proxy_cage_to_actual_inverse_bind_segments; unchanged_v1_registered_positions',source_anchors:cage.evidence,segments:cage.segments,weight_method:'rigid_source_joint_per_original_indexed_component_except_exact_reviewed_continuous_axial_tissue; at_most_two_adjacent_axial_weights; no_filter_or_category_dependency',max_weights:continuityReview?2:1,structure_attachments:meshes.flatMap(m=>m.parts.map(p=>({...p.attachment,componentAttachments:p.componentAttachments}))),pose_method:continuityReview?'MIXED_RIGID_AND_REVIEWED_CONTINUOUS_KINEMATICS':'RIGID_REFERENCE_STRUCTURE_ASSEMBLY',exact_rig_map:ANATOMY_RIG_MAP_RECEIPT,continuity:continuityReview?'EXACT_REVIEWED_SOURCE_SEAMS_PRESERVED; UNREVIEWED_INTERFACES_HOLD':'NOT_ENFORCED_BETWEEN_SOURCE_PARTS',continuity_review:continuityReview,atlas_skin:'SEPARATE_RIGID_REFERENCE_SHELL_NOT_ARTICULATED_BODY',source_geometry:'UNCHANGED_REFERENCE_INPUTS',registered_geometry:'SEPARATE_DERIVED_DISPLAY; V1_BIND_POSITIONS_PRESERVED',source_rig:'UNCHANGED',registration:'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE',tissue_mechanics:'NOT_SIMULATED',morphology:'REBIND_FROM_ACTUAL_EXTERIOR_REST; ORGAN_MORPHOLOGY_UNQUALIFIED',visibility_rule:'VISIBILITY_ONLY_NO_REFIT_NO_RESCALE_NO_RECENTER',limitations:[...ANATOMY_LIMITATIONS]}};
  const components=meshes.flatMap(mesh=>mesh.parts.flatMap(part=>part.componentAttachments||[]));binding.receipt.component_host_review={original_source_parts:meshes.flatMap(mesh=>mesh.parts).filter(part=>part.componentAttachments).length,original_indexed_components:components.length,reviewed_host_components:components.filter(c=>c.method==='EXACT_SOURCE_COMPONENT_TO_REVIEWED_BONE_HOST').length,unmatched_proxy_hold_components:components.filter(c=>c.method==='UNMATCHED_COMPONENT_DOMINANT_PROXY_HOLD').length,source_component_vertices_and_indices:'SHA256_VERIFIED_AT_REFERENCE_LOAD'};verifyBoundContinuity(reference,meshes);assertAnatomySkinningLayout(model,binding);binding.receipt.initial_palette_check=assertRigidAnatomyPose(model,binding);return binding;
}

export function mergeAnatomyBindings(bindings){
  check(Array.isArray(bindings)&&bindings.length>0&&bindings.length<=2,'Anatomy actor budget');const meshes=bindings.flatMap(b=>b.meshes),systems=[];for(const b of bindings)for(const s of b.systems)if(!systems.some(x=>x.id===s.id))systems.push({...s});
  return {meshes,layers:meshes,systems,receipt:{schema:ANATOMY_BINDING_VERSION,actors:bindings.map(b=>b.receipt),source_node_count:bindings.reduce((a,b)=>a+b.receipt.source_node_count,0),registration:'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE',tissue_mechanics:'NOT_SIMULATED',limitations:[...ANATOMY_LIMITATIONS]}};
}
