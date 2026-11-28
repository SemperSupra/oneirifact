/* Bounded source-identity correction for reviewed connected tissue surfaces.
 * Standard linear blend skinning supplies continuity, not a material solver.
 */
import {ANATOMY_CONTINUITY_MAP} from '../human/anatomy-continuity-map.js';
const check=(ok,message)=>{if(!ok)throw Error(message)};
export const RIGID_COMPONENT='RIGID_COMPONENT';
export const REVIEWED_AXIAL_LBS='REVIEWED_AXIAL_LBS';
export const continuityRule=(dataset,id)=>ANATOMY_CONTINUITY_MAP.datasets[dataset]?.parts[id];

export function verifyContinuitySources(reference,sourceParts){
  const review=ANATOMY_CONTINUITY_MAP.datasets[reference.dataset];if(!review)return null;
  check(reference.sourcePins?.archive_sha256===ANATOMY_CONTINUITY_MAP.sourceArchiveSha256,'Continuity source archive identity differs');
  for(const [id,rule] of Object.entries(review.parts)){
    const source=sourceParts.get(id);check(source,'Reviewed continuity source is missing');const {layer,part}=source;
    check((part.sourceGeometrySha256||layer.sha256)===rule.sourceGeometrySha256,'Continuity source geometry identity differs');
    check(part.vertexCount===rule.vertexCount&&part.indexCount===rule.indexCount,'Continuity source geometry census differs');
    if(part.names?.length)check(JSON.stringify(part.names)===JSON.stringify(rule.sourceNames),'Continuity source names differ');
  }
  let count=0;for(const pair of review.sourceSeams){
    const a=sourceParts.get(pair.sourceIds[0]),b=sourceParts.get(pair.sourceIds[1]);
    for(const [av,bv] of pair.matches){
      check(Number.isInteger(av)&&av>=0&&av<a.part.vertexCount&&Number.isInteger(bv)&&bv>=0&&bv<b.part.vertexCount,'Continuity source witness index differs');
      for(let k=0;k<3;k++)check(a.layer.positions[(a.part.firstVertex+av)*3+k]===b.layer.positions[(b.part.firstVertex+bv)*3+k],'Continuity source witness coordinate differs');count++;
    }
  }
  return {schema:ANATOMY_CONTINUITY_MAP.schema,source_parts:Object.keys(review.parts).length,continuous_source_parts:Object.values(review.parts).filter(p=>p.mode===REVIEWED_AXIAL_LBS).length,rigid_compartment_source_parts:Object.values(review.parts).filter(p=>p.mode===RIGID_COMPONENT).length,source_seam_pairs:review.sourceSeams.length,exact_source_point_witnesses:count,source_witnesses:'EXACT_COORDINATES_VERIFIED_AT_BIND',kinematics:'CONTINUOUS_AXIAL_LINEAR_BLEND_AND_REVIEWED_RIGID_COMPARTMENTS',tissue_mechanics:'NOT_SIMULATED'};
}

/** Split only draw membership so rigid and blended parts cannot accidentally
 * take the same shader mode. Source order, IDs and every triangle are retained.
 */
export function splitContinuityLayers(reference){
  return reference.layers.flatMap(layer=>{
    const groups=[layer.parts.filter(p=>continuityRule(reference.dataset,p.id)?.mode!==REVIEWED_AXIAL_LBS),layer.parts.filter(p=>continuityRule(reference.dataset,p.id)?.mode===REVIEWED_AXIAL_LBS)];
    return groups.flatMap((parts,index)=>{
      if(!parts.length)return [];const skinningMode=index?REVIEWED_AXIAL_LBS:RIGID_COMPONENT;
      if(parts.length===layer.parts.length)return [{...layer,skinningMode}];
      const count=parts.reduce((n,p)=>n+p.vertexCount,0),indexCount=parts.reduce((n,p)=>n+p.indexCount,0),positions=new Float64Array(count*3),indices=new Uint32Array(indexCount),result=[];let firstVertex=0,firstIndex=0;
      for(const part of parts){
        positions.set(layer.positions.subarray(part.firstVertex*3,(part.firstVertex+part.vertexCount)*3),firstVertex*3);
        for(let i=0;i<part.indexCount;i++)indices[firstIndex+i]=layer.indices[part.firstIndex+i]-part.firstVertex+firstVertex;
        result.push({...part,firstVertex,firstIndex});firstVertex+=part.vertexCount;firstIndex+=part.indexCount;
      }
      return [{...layer,id:layer.id+(index?'-continuous':'-rigid'),parts:result,positions,indices,count,skinningMode}];
    });
  });
}

export function applyContinuityField(reference,target,cage,layer,part,weights,joints,originalAttachment){
  const rule=continuityRule(reference.dataset,part.id);if(!rule)return originalAttachment;
  if(rule.mode===RIGID_COMPONENT){
    const joint=target.joint(rule.rigidJoint);for(let vertex=part.firstVertex;vertex<part.firstVertex+part.vertexCount;vertex++){joints.set([joint.index,0,0,0],vertex*4);weights.set([1,0,0,0],vertex*4)}
    return {sourceId:part.id,sourceIdentity:rule.sourceNames[0],joint:joint.index,node:joint.node,jointName:joint.name,method:'EXACT_SOURCE_RIGID_COMPARTMENT',poseRule:'ONE_RIGID_PALETTE_FOR_REVIEWED_SOURCE_COMPARTMENT',compartment:rule.compartment,reviewedHostSourceId:rule.hostSourceId,mappingProvenance:ANATOMY_CONTINUITY_MAP.schema,sourceGeometrySha256:rule.sourceGeometrySha256,continuity:'EXACT_REVIEWED_SOURCE_SEAMS_PRESERVED',anatomical_attachment:'UNQUALIFIED',tissue_mechanics:'NOT_SIMULATED',originalRigidProxy:{joint:originalAttachment.joint,jointName:originalAttachment.jointName,method:originalAttachment.method}};
  }
  check(rule.mode===REVIEWED_AXIAL_LBS,'Unknown reviewed source skinning mode');
  const anchors=cage.segments.filter(s=>s.region==='axial').map(s=>({height:s.sourceStart[1],joint:s.joint,name:s.name})).sort((a,b)=>a.height-b.height);
  check(anchors.length===9&&anchors.every((a,i)=>Number.isFinite(a.height)&&(!i||a.height>anchors[i-1].height)),'Continuity axial anchors are invalid');
  const used=new Map();for(let vertex=part.firstVertex;vertex<part.firstVertex+part.vertexCount;vertex++){
    const y=layer.positions[vertex*3+1];let a=anchors[0],b=a,t=0;
    if(y>=anchors.at(-1).height)a=b=anchors.at(-1);
    else if(y>a.height){let i=1;while(y>anchors[i].height)i++;a=anchors[i-1];b=anchors[i];t=(y-a.height)/(b.height-a.height)}
    const w0=Math.fround(1-t),w1=Math.fround(t);joints.set([a.joint,w1>0?b.joint:0,0,0],vertex*4);weights.set([w0,w1,0,0],vertex*4);
    if(w0>0)used.set(a.joint,a.name);if(w1>0)used.set(b.joint,b.name);
  }
  const jointIndices=[...used.keys()].sort((a,b)=>a-b);
  return {sourceId:part.id,sourceIdentity:rule.sourceNames[0],joint:null,node:null,jointName:null,jointIndices,jointNames:jointIndices.map(j=>used.get(j)),method:'EXACT_SOURCE_CONTINUITY_AXIAL_FIELD',poseRule:'AT_MOST_TWO_ADJACENT_AXIAL_SOURCE_PALETTES',mappingProvenance:ANATOMY_CONTINUITY_MAP.schema,sourceGeometrySha256:rule.sourceGeometrySha256,continuity:'EXACT_REVIEWED_SOURCE_SEAMS_PRESERVED',anatomical_attachment:'UNQUALIFIED',tissue_mechanics:'NOT_SIMULATED',originalRigidProxy:{joint:originalAttachment.joint,jointName:originalAttachment.jointName,method:originalAttachment.method}};
}

/** Validate all declared original-source seam witnesses in the derived bind.
 * Equal positions and weights imply equal positions for every source palette,
 * not just the particular animation samples used by a regression test.
 */
export function verifyBoundContinuity(reference,meshes){
  const review=ANATOMY_CONTINUITY_MAP.datasets[reference.dataset];if(!review)return;
  const parts=new Map(meshes.flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}])));
  for(const pair of review.sourceSeams){const a=parts.get(pair.sourceIds[0]),b=parts.get(pair.sourceIds[1]);
    for(const [av,bv] of pair.matches){const ai=a.part.firstVertex+av,bi=b.part.firstVertex+bv;
      for(let k=0;k<3;k++)check(a.mesh.position[ai*3+k]===b.mesh.position[bi*3+k],'Reviewed derived bind seam coordinates differ');
      for(let k=0;k<4;k++)check(a.mesh.joints[0][ai*4+k]===b.mesh.joints[0][bi*4+k]&&a.mesh.weights[0][ai*4+k]===b.mesh.weights[0][bi*4+k],'Reviewed derived bind seam weights differ');
    }
  }
}
