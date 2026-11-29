/* Source MHCLO geometry is fitted in the body's neutral coordinate frame.
 * This module does not replace the body, reframe the camera or simulate cloth.
 * The original source body must pass its strict topology/weight gate before
 * consumers append these separately identified garment primitives.
 */
import {evaluateHumanShape,preset,PARAMETRIC_ASSETS,verifySourceBody} from './parametric-human.js';
import {loadLifeStageBasis} from './life-stages.js';
import {TSHIRT_SOURCE_COVERAGE} from './wardrobe-coverage.js';
import {WARDROBE_SURFACE_SOURCES} from './wardrobe-surface-metadata.js';
const freeze=value=>{if(value&&typeof value==='object'){for(const v of Object.values(value))freeze(v);Object.freeze(value);}return value;};
const require=(ok,code)=>{if(!ok){const error=new Error(code);error.code=code;throw error;}};
const clone=value=>JSON.parse(JSON.stringify(value));
const bytesOf=value=>value instanceof ArrayBuffer?new Uint8Array(value):ArrayBuffer.isView(value)?new Uint8Array(value.buffer,value.byteOffset,value.byteLength):null;
const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
const storage=new WeakMap();let loading;
export const WARDROBE_ASSET=freeze({release:'wardrobe-r260-v1',path:'data/wardrobe-r260.bin',bytes:1688100,sha256:'71859d2e40a22fa2d5e0692885d638f95a39cb4b7a22197039282c88d9525b9b',sourceVertices:12839,sourceGarments:7,maximumInfluences:10,weightSets:3});

export async function decodeWardrobeAssets(input){
  const bytes=bytesOf(input)?.slice();
  require(bytes&&bytes.byteLength===WARDROBE_ASSET.bytes&&await digest(bytes)===WARDROBE_ASSET.sha256,'WARDROBE_ASSET_IDENTITY');
  const view=new DataView(bytes.buffer),length=view.getUint32(4,true);
  require(new TextDecoder().decode(bytes.subarray(0,4))==='OWR1'&&length%4===0&&length<bytes.length-8,'WARDROBE_CONTAINER');
  const header=JSON.parse(new TextDecoder().decode(bytes.subarray(8,8+length)));
  require(header.schema==='oneirifact.wardrobe-geometry/v1'&&header.release===WARDROBE_ASSET.release&&header.weight_slots===12&&header.bone_names.length===163&&header.assets.length===7,'WARDROBE_SCHEMA');
  const payload=8+length,assets=new Map();
  for(const source of header.assets){
    const arrays={};
    for(const [key,descriptor] of Object.entries(source.arrays)){
      const Type=descriptor.type==='uint16'?Uint16Array:descriptor.type==='float32'?Float32Array:null;
      require(Type&&descriptor.offset>=0&&descriptor.offset%4===0&&descriptor.length>0&&payload+descriptor.offset+descriptor.length*Type.BYTES_PER_ELEMENT<=bytes.length,'WARDROBE_ARRAY_BOUNDS');
      arrays[key]=new Type(bytes.buffer,payload+descriptor.offset,descriptor.length);
    }
    const n=source.vertex_count;
    require(arrays.references.length===n*3&&arrays.coefficients.length===n*3&&arrays.offsets.length===n*3&&arrays.source_positions.length===n*3&&arrays.indices.length===source.triangle_count*3&&arrays.components.length===n&&arrays.joints.length===n*12&&arrays.weights.length===n*12,'WARDROBE_ARRAY_LAYOUT');
    assets.set(source.id,{source,arrays});
  }
  const token=freeze({schema:'oneirifact.verified-wardrobe/v1',...WARDROBE_ASSET,assets:header.assets.map(a=>({id:a.id,label:a.label,license:a.license,author:a.author,vertices:a.vertex_count,positiveInfluences:a.positive_influences,maximumInfluences:a.maximum_influences}))});
  storage.set(token,{header,assets});return token;
}

export async function loadWardrobeAssets({assetURL}={}){
  const read=async()=>{const response=await fetch(assetURL||new URL(WARDROBE_ASSET.path,import.meta.url));require(response.ok,'WARDROBE_ASSET_UNAVAILABLE');return decodeWardrobeAssets(await response.arrayBuffer());};
  if(assetURL)return read();
  if(!loading)loading=read().catch(error=>{loading=undefined;throw error;});
  return loading;
}

function normals(positions,indices){
  const result=new Float32Array(positions.length);
  for(let i=0;i<indices.length;i+=3){
    const a=indices[i]*3,b=indices[i+1]*3,c=indices[i+2]*3;
    const u=[0,1,2].map(k=>positions[b+k]-positions[a+k]),v=[0,1,2].map(k=>positions[c+k]-positions[a+k]);
    const cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
    for(const p of [a,b,c])for(let k=0;k<3;k++)result[p+k]+=cross[k];
  }
  for(let i=0;i<result.length;i+=3){const n=Math.hypot(result[i],result[i+1],result[i+2])||1;for(let k=0;k<3;k++)result[i+k]/=n;}
  return result;
}

function displayColor(id,component){
  if(id==='shoes01')return component<2?[.12,.075,.04,1]:[.35,.38,.44,1];
  if(id==='shoes05')return [.65,.69,.73,1];
  if(id==='mindfront_male_swimming_trunks_01')return [.045,.24,.39,1];
  if(id==='mindfront_f_one-piece_swimsuit_01')return [.08,.25,.34,1];
  if(id==='female_sportsuit01')return component===0?[.27,.08,.18,1]:[.045,.07,.11,1];
  return component===0?(id==='male_casualsuit04'?[.12,.25,.37,1]:[.35,.16,.25,1]):[.035,.075,.13,1];
}

function sourceLayerVisibility(meshes,layers){
  require(WARDROBE_SURFACE_SOURCES.asset_sha256===WARDROBE_ASSET.sha256,'WARDROBE_SURFACE_SOURCE');
  const covered=new Uint8Array(19158),previous=[],receipts=[];
  // Native MakeHuman sorts (z_depth, uuid), then applies upper masks first.
  layers.sort((a,b)=>b.metadata.z_depth-a.metadata.z_depth||(a.source.source_uuid<b.source.source_uuid?1:a.source.source_uuid>b.source.source_uuid?-1:0));
  for(const layer of layers){
    const {source,arrays,metadata,mask}=layer;
    require(metadata.source_uuid===source.source_uuid&&metadata.source_vertex_count===source.vertex_count&&metadata.source_quad_count*2===source.triangle_count&&metadata.delete_vertex_count===source.mask_source_count,'WARDROBE_SURFACE_IDENTITY');
    require(source.files.some(f=>f.name.endsWith('.mhclo')&&f.sha256===metadata.mhclo_sha256)&&source.files.some(f=>f.name.endsWith('.obj')&&f.sha256===metadata.obj_sha256),'WARDROBE_SURFACE_PINS');
    const hidden=new Uint8Array(source.vertex_count);
    for(let i=0;i<hidden.length;i++){
      const at=i*3,r=arrays.references;
      hidden[i]=arrays.coefficients[at+1]===0&&arrays.coefficients[at+2]===0?covered[r[at]]:Number(covered[r[at]]+covered[r[at+1]]+covered[r[at+2]]>=2);
    }
    let hiddenQuads=0;const fullyOccluded=[];
    for(const mesh of meshes.filter(m=>m.sourceGarmentId===source.id)){
      const visible=[];let masked=0;const indices=mesh.indices,ids=mesh.sourceVertexIds;
      require(indices.length%6===0,'WARDROBE_SOURCE_QUADS');
      for(let i=0;i<indices.length;i+=6){
        const [a,b,c,A,C,d]=indices.subarray(i,i+6);
        require(a===A&&c===C&&new Set([a,b,c,d]).size===4,'WARDROBE_SOURCE_QUADS');
        if([a,b,c,d].every(v=>hidden[ids[v]]))masked++;else for(let k=0;k<6;k++)visible.push(indices[i+k]);
      }
      mesh.surfaceVisibility={schema:'oneirifact.source-garment-visibility/v1',policy:WARDROBE_SURFACE_SOURCES.face_rule,
        source_revision:WARDROBE_SURFACE_SOURCES.source_revision,source_methods:clone(WARDROBE_SURFACE_SOURCES.source_methods),
        layer_order:WARDROBE_SURFACE_SOURCES.layer_order,vertex_rule:WARDROBE_SURFACE_SOURCES.vertex_rule,
        source_id:source.id,source_component:mesh.sourceComponent,source_mhclo_sha256:metadata.mhclo_sha256,source_obj_sha256:metadata.obj_sha256,
        z_depth:metadata.z_depth,upper_source_layers:clone(previous),original_triangles:indices.length/3,hidden_quads:masked,displayed_triangles:visible.length/3,
        original_geometry_retained:true,fully_occluded_component:visible.length===0,
        export_geometry_scope:visible.length?'COMPLETE_SOURCE_INDICES_PLUS_DISPLAY_SUBSET':'OMITTED_FULLY_OCCLUDED_COMPONENT; ORIGINAL_RETAINED_IN_RUNTIME_AND_PINNED_SOURCE_ASSET',
        physics:'SOURCE_DISPLAY_COVERAGE; NOT_COLLISION_OR_CLOTH_PHYSICS'};
      if(masked){mesh.displayIndices=new Uint32Array(visible);if(!visible.length){mesh.displayHidden=true;fullyOccluded.push(mesh.sourceComponent);}}
      hiddenQuads+=masked;
    }
    if(mask){
      let count=0;
      for(const [start,end] of mask.delete_vertex_ranges){require(Number.isInteger(start)&&Number.isInteger(end)&&start>=0&&end>=start&&end<covered.length,'WARDROBE_SOURCE_MASK_RANGE');for(let i=start;i<=end;i++){covered[i]=1;count++;}}
      require(count===mask.delete_vertex_count,'WARDROBE_SOURCE_MASK_CENSUS');
      previous.push({source_id:source.id,source_uuid:source.source_uuid,z_depth:metadata.z_depth,
        selected_components:layer.components.slice(),coverage:layer.complete?'COMPLETE_ORIGINAL_SOURCE_MASK':'REVIEWED_SOURCE_COMPONENT_PARTITION',
        delete_vertex_count:count,delete_vertex_ids_sha256:mask.delete_vertex_ids_sha256});
    }
    receipts.push({source_id:source.id,z_depth:metadata.z_depth,hidden_quads:hiddenQuads,selected_components:layer.components.slice(),fully_occluded_components:fullyOccluded,
      applied_delete_vertices:mask?.delete_vertex_count||0,coverage:mask?(layer.complete?'COMPLETE_ORIGINAL_SOURCE_MASK':'REVIEWED_SOURCE_COMPONENT_PARTITION'):'NO_UNQUALIFIED_PARTIAL_SOURCE_MASK'});
  }
  return {schema:'oneirifact.source-garment-layers/v1',source_revision:WARDROBE_SURFACE_SOURCES.source_revision,
    layer_order:WARDROBE_SURFACE_SOURCES.layer_order,vertex_rule:WARDROBE_SURFACE_SOURCES.vertex_rule,face_rule:WARDROBE_SURFACE_SOURCES.face_rule,
    layers:receipts,original_geometry_retained:true,
    export_geometry_scope:receipts.some(r=>r.fully_occluded_components.length)?'VISIBLE_COMPONENTS; FULLY_OCCLUDED_ORIGINALS_RETAINED_IN_RUNTIME_AND_PINNED_SOURCE_ASSET':'ALL_SELECTED_COMPONENTS_WITH_COMPLETE_ORIGINAL_INDICES',
    physics:'SOURCE_DISPLAY_COVERAGE; NOT_COLLISION_OR_CLOTH_PHYSICS'};
}

export function fitWardrobeAssets(verified,{helpers,jointNames,skinIndex=0,nodeIndex=0,selection}={}){
  const data=storage.get(verified);require(data,'UNVERIFIED_WARDROBE_ASSET');
  require((helpers instanceof Float64Array||helpers instanceof Float32Array)&&helpers.length===19158*3&&helpers.every(Number.isFinite),'WARDROBE_HELPER_COORDINATES');
  require(Array.isArray(jointNames)&&jointNames.length===163&&jointNames.every(n=>typeof n==='string'),'WARDROBE_PALETTE_NAMES');
  const canonical=jointNames.map(name=>name.split('__').at(-1));
  require(new Set(canonical).size===163&&data.header.bone_names.every(name=>canonical.includes(name)),'WARDROBE_PALETTE_IDENTITY');
  const remap=data.header.bone_names.map(name=>canonical.indexOf(name));
  require(Number.isInteger(skinIndex)&&skinIndex>=0&&Number.isInteger(nodeIndex)&&nodeIndex>=0,'WARDROBE_BINDING_INDEX');
  require(selection&&Array.isArray(selection.garments)&&selection.garments.length<=7,'WARDROBE_SELECTION');
  const meshes=[],sourceReceipts=[],covered=new Set(),seen=new Set(),layers=[];
  for(const requested of selection.garments){
    require(requested&&typeof requested.id==='string'&&!seen.has(requested.id)&&Object.keys(requested).every(k=>['id','components'].includes(k)),'WARDROBE_SELECTED_ASSET');seen.add(requested.id);
    const asset=data.assets.get(requested.id);require(asset,'WARDROBE_UNKNOWN_ASSET');
    const {source,arrays}=asset,n=source.vertex_count;
    const components=requested.components??source.components.map(c=>c.id);
    require(Array.isArray(components)&&components.length>0&&new Set(components).size===components.length&&components.every(c=>Number.isInteger(c)&&source.components.some(v=>v.id===c)),'WARDROBE_COMPONENT_SELECTION');
    const complete=components.length===source.components.length;
    const metadata=WARDROBE_SURFACE_SOURCES.assets[source.id];require(metadata,'WARDROBE_SURFACE_METADATA');
    if(complete)for(const i of arrays.covered_body_vertices)covered.add(i);
    const componentCoverage=!complete&&source.id===TSHIRT_SOURCE_COVERAGE.source_id&&components.length===1&&components[0]===TSHIRT_SOURCE_COVERAGE.source_component?TSHIRT_SOURCE_COVERAGE:null;
    if(componentCoverage){
      require(componentCoverage.source_asset_sha256===WARDROBE_ASSET.sha256,'WARDROBE_COMPONENT_COVERAGE_SOURCE');
      const originalMask=new Set(arrays.covered_body_vertices);let count=0;
      for(const [start,end] of componentCoverage.ranges)for(let i=start;i<=end;i++){require(originalMask.has(i),'WARDROBE_COMPONENT_COVERAGE_EXPANSION');covered.add(i);count++;}
      require(count===componentCoverage.covered_vertices,'WARDROBE_COMPONENT_COVERAGE_CENSUS');
    }
    layers.push({source,arrays,metadata,components,complete,mask:complete?metadata:componentCoverage?metadata.component_masks?.[components[0]]:null});
    const scale=source.scales.map(([a,b,denominator],axis)=>Math.abs(helpers[a*3+axis]-helpers[b*3+axis])/(denominator*.1));
    require(scale.every(x=>Number.isFinite(x)&&x>1e-8&&x<1e8),'WARDROBE_DEGENERATE_SCALE');
    const fitted=new Float32Array(n*3);
    for(let i=0;i<n;i++)for(let axis=0;axis<3;axis++){
      let value=arrays.offsets[i*3+axis]*.1*scale[axis];
      for(let k=0;k<3;k++)value+=helpers[arrays.references[i*3+k]*3+axis]*arrays.coefficients[i*3+k];
      fitted[i*3+axis]=value;
    }
    require(fitted.every(Number.isFinite),'WARDROBE_NONFINITE_FIT');
    const sourceReceipt={source_id:source.id,source_uuid:source.source_uuid,author:source.author,license:source.license,license_url:source.license_url,source_page:source.source_page,
      source_archive:clone(source.source_archive),source_files:clone(source.files),changes:source.changes,selected_components:components.slice(),source_vertices:n,
      complete_source_garment:complete,source_axis_scales:scale,
      coverage_mask:complete?'SOURCE_VISIBLE_DELETE_VERTICES':componentCoverage?'REVIEWED_COMPONENT_PARTITION_OF_SOURCE_DELETE_VERTICES':'FULL_GARMENT_MASK_NOT_APPLIED_TO_COMPONENT_SUBSET',
      ...(componentCoverage?{coverage_derivation:clone(Object.fromEntries(Object.entries(componentCoverage).filter(([key])=>key!=='ranges')))}:{}),
      mapping:'SOURCE_THREE_HELPER_VERTICES_PLUS_AXIS_SCALED_DECIMETRE_OFFSETS',negative_geometry_coefficients_preserved:source.negative_geometry_coefficients,
      skinning:source.weight_method,physics:'KINEMATIC_SKINNING; NOT_CLOTH_SIMULATION'};
    sourceReceipts.push(sourceReceipt);
    for(const component of components){
      const ids=[];for(let i=0;i<n;i++)if(arrays.components[i]===component)ids.push(i);
      const local=new Map(ids.map((id,i)=>[id,i])),count=ids.length,position=new Float32Array(count*3),joints=Array.from({length:3},()=>new Uint16Array(count*4)),weights=Array.from({length:3},()=>new Float32Array(count*4));
      let positive=0,maximum=0;
      ids.forEach((id,i)=>{position.set(fitted.subarray(id*3,id*3+3),i*3);let vertexPositive=0;
        for(let slot=0;slot<12;slot++){const value=arrays.weights[id*12+slot],set=slot>>2,at=i*4+(slot%4);weights[set][at]=value;joints[set][at]=value?remap[arrays.joints[id*12+slot]]:0;if(value){positive++;vertexPositive++;}}
        maximum=Math.max(maximum,vertexPositive);
      });
      const indices=[];for(let i=0;i<arrays.indices.length;i+=3)if(local.has(arrays.indices[i])){
        require(local.has(arrays.indices[i+1])&&local.has(arrays.indices[i+2]),'WARDROBE_COMPONENT_TOPOLOGY');
        indices.push(local.get(arrays.indices[i]),local.get(arrays.indices[i+1]),local.get(arrays.indices[i+2]));
      }
      const triangles=new Uint32Array(indices),componentSource=source.components.find(x=>x.id===component);
      const exportExtras={oneirifact_motion_role:'SOURCE_MAPPED_WARDROBE',oneirifact_wardrobe:{...clone(sourceReceipt),source_component:component,source_component_label:componentSource.label,source_vertex_ids:ids.slice(),positive_influences:positive,maximum_influences:maximum,asset_sha256:WARDROBE_ASSET.sha256}};
      meshes.push({node:nodeIndex,skin:skinIndex,position,normals:normals(position,triangles),indices:triangles,joints,weights,count,color:displayColor(source.id,component),weightSets:3,
        name:source.id+'__component_'+component,motionRole:'SOURCE_MAPPED_WARDROBE',referenceDataset:'makehuman_wardrobe',sourceVertexIds:new Uint16Array(ids),sourceGarmentId:source.id,sourceComponent:component,exportExtras});
    }
  }
  const surfaceLayers=sourceLayerVisibility(meshes,layers);
  return {meshes,coveredBodyVertices:new Uint16Array([...covered].sort((a,b)=>a-b)),receipt:{schema:'oneirifact.wardrobe-fit/v1',asset_sha256:WARDROBE_ASSET.sha256,skin_index:skinIndex,source_garments:sourceReceipts,surface_layers:surfaceLayers,
    selected_vertices:meshes.reduce((sum,m)=>sum+m.count,0),selected_triangles:meshes.reduce((sum,m)=>sum+m.indices.length/3,0),
    positive_influences:meshes.reduce((sum,m)=>sum+m.exportExtras.oneirifact_wardrobe.positive_influences,0),weight_sets:3,weights_truncated:false,
    coordinate_frame:'UNCHANGED_BODY_NEUTRAL_METRES_X_Y_UP_Z_FORWARD',body_geometry_mutated:false,cloth_physics:'NOT_SIMULATED',contact:'NOT_REQUALIFIED',
    child_pattern_fit:data.header.child_pattern_fit,display_materials:data.header.texture_images,profile:selection.receipt?clone(selection.receipt):null}};
}

/** Reconstruct source helper coordinates only after full visible source parity.
 * An actor's declared source shape is a candidate, not trusted geometry proof.
 * The legacy older candidate is sourced from the public producer receipt; it is
 * never selected from a sex or age label without matching all visible vertices.
 */
export async function sourceActorDesign(actor,model,skinIndex,basis,{lifeBasis}={}){
  const hold=(reason,extra={})=>({design:null,shape:null,receipt:{schema:'oneirifact.source-helper-resolution/v1',status:'HOLD_SOURCE_HELPERS_UNRESOLVED',reason,...extra}});
  if(!actor||!Number.isInteger(skinIndex)||!model.skins?.[skinIndex])return hold('SOURCE_ACTOR_UNAVAILABLE');
  let bodyProof;try{bodyProof=verifySourceBody(model,skinIndex,basis);}catch(error){return hold('SOURCE_BODY_IDENTITY_REJECTED',{error:error.code||error.message});}
  const bodies=model.meshes.filter(mesh=>mesh.skin===skinIndex&&mesh.motionRole!=='SOURCE_MAPPED_WARDROBE');
  if(bodies.length!==1||bodies[0].count!==13380||bodies[0].weightSets!==3)return hold('EXACT_ORIGINAL_BODY_REQUIRED');
  const body=bodies[0],faces=new Uint32Array(body.indices);
  if(faces.byteLength!==PARAMETRIC_ASSETS['faces.bin'].bytes||await digest(faces)!==PARAMETRIC_ASSETS['faces.bin'].sha256)return hold('SOURCE_TOPOLOGY_MISMATCH');
  let positive=0,maximum=0;for(let i=0;i<body.count;i++){let count=0;for(const weights of body.weights)for(let k=0;k<4;k++)if(weights[i*4+k]>0){count++;positive++;}maximum=Math.max(maximum,count);}
  if(positive!==40156||maximum!==9||model.skins[skinIndex].joints.length!==163)return hold('SOURCE_WEIGHT_CENSUS_MISMATCH');
  const sex=actor.sex_variant;if(!['male','female'].includes(sex))return hold('SOURCE_PROFILE_UNAVAILABLE');
  const height=actor.stature_m;if(!Number.isFinite(height)||height<.45||height>2.2)return hold('SOURCE_STATURE_UNAVAILABLE');
  const candidates=[];
  if(actor.source_shape){const d=preset(sex);d.shape=clone(actor.source_shape);d.shape.common.height_m=height;if(d.shape.schema==='oneirifact.shared-human-morphology/v2'){d.schema='oneirifact.shared-human-design/v2';d.life_profile={schema:'oneirifact.human-life-profile/v1',chronological_age_years:null,functional_capability:'unspecified'};}candidates.push({design:d,origin:'DECLARED_SOURCE_SHAPE'});}
  const athletic=preset(sex);athletic.shape.common.height_m=height;candidates.push({design:athletic,origin:'LEGACY_ATHLETIC_SOURCE_CANDIDATE'});
  if(sex==='male'){const older=clone(athletic);older.shape.common.age_years=65;older.shape.common.torso_vshape=0;candidates.push({design:older,origin:'LEGACY_OLDER_SOURCE_CANDIDATE',sourceReceipt:{path:'motion-r253-v2/r245-maleolderflat/producer-receipt.json',bytes:84995,sha256:'78e026adf9d0fe65118cf52bff32296249f5ef98e3a856af98b278aba0a85157'}});}
  const attempts=[];
  for(const candidate of candidates){
    try{
      if(candidate.design.schema.endsWith('/v2'))lifeBasis||=await loadLifeStageBasis();
      const shape=evaluateHumanShape(candidate.design,basis,lifeBasis);let error=0;
      for(let i=0;i<body.position.length;i++)error=Math.max(error,Math.abs(body.position[i]-shape.neutral[i]));
      attempts.push({origin:candidate.origin,max_coordinate_error_m:error});
      if(Number.isFinite(error)&&error<=2e-6)return {design:candidate.design,shape,receipt:{schema:'oneirifact.source-helper-resolution/v1',status:'PASS_ALL_SOURCE_VISIBLE_VERTICES',origin:candidate.origin,source_receipt:candidate.sourceReceipt||null,
        source_stature_m:height,visible_vertices:13380,helper_vertices:19158,max_coordinate_error_m:error,tolerance_m:2e-6,source_body_proof:bodyProof,geometry:'SOURCE_BASIS_RECONSTRUCTION',clinical_fit:'NOT_CLAIMED'}};
    }catch(error){attempts.push({origin:candidate.origin,rejected:error.code||error.message});}
  }
  return hold('NO_COMPLETE_SOURCE_GEOMETRY_MATCH',{attempts});
}
