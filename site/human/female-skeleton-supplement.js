/* Six exact female CT arm meshes, registered as an optional source supplement.
 * Registration is a proper uniform similarity per segment. It is never a
 * source replacement, a new donor identity, or a claim of anatomical fit.
 */
import {ANATOMY_BINDING_VERSION,parseReferenceGLB,inverseMatrix,assertRigidAnatomyPose} from '../motion/anatomy-motion.js';

const need=(ok,message)=>{if(!ok)throw Error(message)};
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm=a=>Math.hypot(...a);
const unit=a=>{const n=norm(a);need(Number.isFinite(n)&&n>1e-9,'Degenerate CT registration axis');return a.map(x=>x/n)};
const point=(m,p)=>[0,1,2].map(k=>m[k]*p[0]+m[k+4]*p[1]+m[k+8]*p[2]+m[k+12]);
const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
const verifiedSources=new WeakMap();
export const FEMALE_UPPER_LIMB_SOURCE=Object.freeze({
  schema:'oneirifact.female-ct-upper-limb-source/v1',
  reference:'ct-regional.glb',bytes:2606412,sha256:'bdc27ee603d1925744d1ce5268070a549f89ec44f0b58036f481831a713060a1',
  manifest:'female-upper-limb-source.json',manifestSha256:'6c33c454e9152c99397905155d812b8b8801c16e5eb8a90293a3074695d586c9',
  ids:Object.freeze(['bone_134_HUMERUS_LEFT','bone_135_RADIUS_LEFT','bone_137_ULNA_LEFT','bone_139_HUMERUS_RIGHT','bone_140_RADIUS_RIGHT','bone_142_ULNA_RIGHT'])
});

/** Read the admitted source once. No source placement or body morphology here. */
export async function loadFemaleUpperLimbReference({assetURL=new URL('../anatomy/data/ct-regional.glb',import.meta.url),manifestURL=new URL('./female-upper-limb-source.json',import.meta.url),fetchImpl=fetch}={}){
  const read=async url=>{const response=await fetchImpl(String(url));need(response.ok,'Female CT source is unavailable');return response.arrayBuffer()};
  const [bytes,manifestBytes]=await Promise.all([read(assetURL),read(manifestURL)]);
  need(bytes.byteLength===FEMALE_UPPER_LIMB_SOURCE.bytes&&await digest(bytes)===FEMALE_UPPER_LIMB_SOURCE.sha256,'Female CT source integrity mismatch');
  need(manifestBytes.byteLength<250000&&await digest(manifestBytes)===FEMALE_UPPER_LIMB_SOURCE.manifestSha256,'Female CT source manifest integrity mismatch');
  const manifest=JSON.parse(new TextDecoder().decode(manifestBytes));need(manifest.schema===FEMALE_UPPER_LIMB_SOURCE.schema,'Unsupported female CT source manifest');
  need(JSON.stringify(manifest.inventory.map(row=>row.id))===JSON.stringify(FEMALE_UPPER_LIMB_SOURCE.ids),'Female CT identity census differs');
  const parsed=parseReferenceGLB(bytes),parts=[];
  for(const row of manifest.inventory){
    const matches=parsed.parts.filter(p=>p.id===row.id);need(matches.length===1,'Female CT source ID is ambiguous');const p=matches[0];
    const positions=parsed.positions.slice(p.firstVertex*3,(p.firstVertex+p.vertexCount)*3),indices=Uint32Array.from(parsed.indices.subarray(p.firstIndex,p.firstIndex+p.indexCount),i=>i-p.firstVertex);
    need(p.vertexCount===row.vertices&&p.indexCount===row.triangles*3,'Female CT source geometry census differs');
    need(await digest(positions.buffer)===row.positions_float64_sha256&&await digest(indices.buffer)===row.indices_uint32_sha256,'Female CT source component integrity mismatch');
    parts.push({id:row.id,name:row.name,side:row.side,bone:row.bone,positions,indices,vertexCount:p.vertexCount,indexCount:p.indexCount,color:[.88,.82,.65,1],sourcePositionSha256:row.positions_float64_sha256,sourceIndicesSha256:row.indices_uint32_sha256});
  }
  const reference={schema:manifest.schema,manifest,parts,sourceGeometrySha256:FEMALE_UPPER_LIMB_SOURCE.sha256};
  // Keep verified working arrays private. Public inspection data cannot be
  // changed into a different mesh while retaining the original source pin.
  verifiedSources.set(reference,{...reference,manifest:structuredClone(manifest),parts:parts.map(part=>({...part,positions:part.positions.slice(),indices:part.indices.slice(),color:[...part.color]}))});
  return reference;
}

function jointsFor(model,skinIndex){
  const skin=model.skins[skinIndex];need(skin&&skin.joints.length===163,'Female CT supplement requires the admitted 163-joint actor');
  const rows=skin.joints.map((node,index)=>{const matrix=inverseMatrix(skin.inverseBind.subarray(index*16,index*16+16));return {node,index,name:model.doc.nodes[node].name,matrix,point:[matrix[12],matrix[13],matrix[14]]}});
  return name=>{const matches=rows.filter(row=>row.name===name||row.name.endsWith('__'+name)||row.name.endsWith('_'+name)||row.name.endsWith('/'+name)||row.name.endsWith(':'+name));need(matches.length===1,'Female CT target joint is missing or ambiguous: '+name);return matches[0]};
}

function frame(axis,radial){
  const y=unit(axis),projected=sub(radial,y.map(x=>x*dot(radial,y))),x=unit(projected),z=unit(cross(x,y));
  return [x,y,z];
}

/** Uniform proper similarity preserves every source angle and relative gap.
 * Radius and ulna use the same transform, so they cannot collapse onto one
 * independently centered axis. The target roll uses the source rig's thumb
 * and little-finger roots; it does not infer sex or anatomy from appearance.
 */
function register(segment,target){
  const start=target(segment.joint),end=target(segment.end_joint),t0=start.point,t1=end.point,s0=segment.proximal.point,s1=segment.distal.point;
  const radial=sub(target('finger1-1.'+segment.side).point,target('finger5-1.'+segment.side).point);
  const sourceFrame=frame(sub(s1,s0),segment.radial_direction),targetFrame=frame(sub(t1,t0),radial),scale=norm(sub(t1,t0))/norm(sub(s1,s0));
  need(Number.isFinite(scale)&&scale>.2&&scale<5,'Female CT segment scale outside qualified numeric envelope');
  const matrix=new Float64Array(16);matrix[15]=1;
  for(let row=0;row<3;row++)for(let col=0;col<3;col++)matrix[col*4+row]=scale*sourceFrame.reduce((sum,axis,k)=>sum+targetFrame[k][row]*axis[col],0);
  for(let row=0;row<3;row++)matrix[12+row]=t0[row]-matrix[row]*s0[0]-matrix[4+row]*s0[1]-matrix[8+row]*s0[2];
  const landmarkResidual=Math.max(norm(sub(point(matrix,s0),t0)),norm(sub(point(matrix,s1),t1)));
  need(landmarkResidual<1e-10,'Female CT proxy endpoints do not meet the target rest segment');
  return {matrix,scale,start,end,receipt:{id:segment.id,source_ids:[...segment.source_ids],source_proximal:[...s0],source_distal:[...s1],target_start:t0,target_end:t1,source_radial_direction:[...segment.radial_direction],target_radial_direction:radial,matrix:Array.from(matrix),uniform_scale:scale,rest_proxy_residual_m:landmarkResidual,pose_joint:start.name,pose_joint_index:start.index,end_joint:end.name,end_joint_index:end.index,transform:'PROPER_UNIFORM_SIMILARITY; shared_transform_for_radius_and_ulna',landmarks:'GEOMETRIC_ENDCAP_AND_ROLL_PROXIES_NOT_ANATOMICAL_ACCEPTANCE'}};
}

function normals(positions,indices){
  const result=new Float32Array(positions.length);
  for(let i=0;i<indices.length;i+=3){const a=indices[i]*3,b=indices[i+1]*3,c=indices[i+2]*3,u=[0,1,2].map(k=>positions[b+k]-positions[a+k]),v=[0,1,2].map(k=>positions[c+k]-positions[a+k]),n=cross(u,v);for(const base of [a,b,c])for(let k=0;k<3;k++)result[base+k]+=n[k]}
  for(let i=0;i<result.length;i+=3){const n=Math.hypot(result[i],result[i+1],result[i+2])||1;for(let k=0;k<3;k++)result[i+k]/=n}return result;
}

/** Rebind only from the model's actual current rest rig, never a posed frame. */
export function bindFemaleUpperLimbSupplement(model,reference,{skinIndex=0,actorIndex=0,modelHash=null,morphologyRevision=null,anatomicalConfiguration='female_reference'}={}){
  need(anatomicalConfiguration==='female_reference','Female CT supplement requires an explicit female anatomical configuration');
  reference=verifiedSources.get(reference);need(reference,'Verified female CT source required');
  const target=jointsFor(model,skinIndex),transforms=reference.manifest.segments.map(segment=>register(segment,target)),meshes=[];
  for(const source of reference.parts){
    const match=transforms.filter(row=>row.receipt.source_ids.includes(source.id));need(match.length===1,'CT source part has no unique segment registration');const transform=match[0],count=source.vertexCount,position=new Float32Array(count*3),weights=new Float32Array(count*4),joints=new Uint16Array(count*4);
    for(let v=0;v<count;v++){position.set(point(transform.matrix,source.positions.subarray(v*3,v*3+3)),v*3);weights[v*4]=1;joints[v*4]=transform.start.index}
    const attachment={sourceId:source.id,sourceIdentity:source.name,joint:transform.start.index,node:transform.start.node,jointName:transform.start.name,method:'EXACT_FEMALE_CT_BONE_TO_EXPLICIT_RIG_SEGMENT',poseRule:'ONE_RIGID_PALETTE_PER_SOURCE_STRUCTURE',anatomical_attachment:'UNQUALIFIED_GEOMETRIC_PROXY_REGISTRATION',continuity:'NOT_ARTICULAR_CONTACT_QUALIFIED'};
    meshes.push({id:'female-ct-'+source.id+'-actor-'+actorIndex,referenceDataset:'female_ct_upper_limb',system:'skeletal',memberships:['skeletal'],label:source.name+' · additional CT reference',actorIndex,skinIndex,skin:skinIndex,position,normals:normals(position,source.indices),indices:new Uint32Array(source.indices),count,joints:[joints],weights:[weights],weightSets:1,color:[...source.color],referenceShell:false,skinningMode:'RIGID_COMPONENT',motionRole:'OPTIONAL_CT_SKELETAL_REFERENCE',sourceIds:[source.id],parts:[{id:source.id,skinningMode:'RIGID_COMPONENT',names:[source.name,source.id],firstVertex:0,vertexCount:count,firstIndex:0,indexCount:source.indexCount,sourceSystem:'skeletal',primarySystem:'skeletal',secondarySystems:[],attachment}],sourceGeometrySha256:reference.sourceGeometrySha256,sourcePositions:source.positions.slice(),bindingState:'HOLD_ANATOMICAL_SURFACE_FIT',supplementalSource:'female_ct_upper_limb'});
  }
  const binding={meshes,layers:meshes,systems:[{id:'skeletal',label:'Skeleton',sourceNodes:meshes.length}],receipt:{schema:ANATOMY_BINDING_VERSION,dataset:'female_ct_upper_limb',actorIndex,skinIndex,target_model_sha256:modelHash,target_morphology_revision:morphologyRevision,anatomical_configuration:anatomicalConfiguration,source_node_count:6,source_ids:[...FEMALE_UPPER_LIMB_SOURCE.ids],source_pins:structuredClone(reference.manifest.source),source_quality:structuredClone(reference.manifest.source_quality),segments:transforms.map(t=>t.receipt),registration:'HOLD_ANATOMICAL_SURFACE_FIT',weight_method:'one_rigid_source_joint_per_CT_bone; paired_radius_and_ulna_share_transform',max_weights:1,source_geometry:'UNCHANGED_SOURCE_POSITIONS_AND_INDICES; separate_registered_display',source_rig:'UNCHANGED',tissue_mechanics:'NOT_SIMULATED',visibility_rule:'VISIBILITY_ONLY_NO_REFIT_NO_RESCALE_NO_RECENTER',source_census:'SIX_ADDITIONAL_CT_MESHES; never_counted_as_HRA_DONOR_GEOMETRY',limits:[...reference.manifest.limits]}};
  binding.receipt.initial_palette_check=assertRigidAnatomyPose(model,binding);return binding;
}

/** Attach to one actor's binding while keeping atlas and supplement censuses. */
export function appendFemaleUpperLimbSupplement(atlas,supplement){
  need(atlas.receipt.dataset==='female'&&supplement.receipt.dataset==='female_ct_upper_limb','CT supplement requires a female atlas binding');
  need(atlas.receipt.actorIndex===supplement.receipt.actorIndex&&atlas.receipt.skinIndex===supplement.receipt.skinIndex,'CT supplement actor mismatch');
  const existing=new Set(atlas.meshes.flatMap(mesh=>mesh.sourceIds));need(supplement.meshes.every(mesh=>mesh.sourceIds.every(id=>!existing.has(id))),'Duplicate CT supplement source IDs');
  const meshes=[...atlas.meshes,...supplement.meshes],systems=atlas.systems.map(system=>({...system,sourceNodes:system.sourceNodes+(system.id==='skeletal'?6:0)}));
  return {...atlas,meshes,layers:meshes,systems,receipt:{...atlas.receipt,atlas_source_node_count:atlas.receipt.source_node_count,source_node_count:atlas.receipt.source_node_count+6,source_ids:[...atlas.receipt.source_ids,...supplement.receipt.source_ids],supplemental_sources:[supplement.receipt]}};
}
