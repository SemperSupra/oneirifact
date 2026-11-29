/* Export the displayed anatomical assembly with the source or revised rig.
 * Every source part becomes a selectable glTF node. Visibility is an inclusion
 * mask; coordinates, skin palettes, clock and the source model are untouched.
 */
import {serializeMotionGLB} from './parametric-human.js';
import {assertAnatomySkinningLayout,assertRigidAnatomyPose} from '../motion/anatomy-motion.js';

const check=(ok,message)=>{if(!ok)throw Error(message)};
const clone=value=>JSON.parse(JSON.stringify(value));

export function serializeAnatomyMotionGLB(model,binding,{visibleSystems=null,selectedStructures=null,exteriorMode='ghost'}={}){
  check(model?.doc&&binding?.meshes?.length,'Load a human and its anatomy before exporting.');
  check(['solid','ghost','hidden'].includes(exteriorMode),'Unknown exterior display mode.');
  const systems=new Set(binding.meshes.flatMap(m=>m.memberships||[m.system]));
  check(visibleSystems===null||(Array.isArray(visibleSystems)&&visibleSystems.every(s=>systems.has(s))),'Unknown export system.');
  const known=new Set(binding.meshes.flatMap(m=>m.parts.map(p=>m.actorIndex+':'+p.id)));
  check(selectedStructures===null||(Array.isArray(selectedStructures)&&selectedStructures.every(s=>known.has(s))),'Unknown export structure.');
  assertAnatomySkinningLayout(model,binding);assertRigidAnatomyPose(model,binding);
  const visible=visibleSystems===null?systems:new Set(visibleSystems),selection=selectedStructures===null?null:new Set(selectedStructures);
  const doc=clone(model.doc),rest=model.rest.slice(),meshes=[],records=[];
  const scene=doc.scene??0;check(doc.scenes?.[scene]?.nodes,'The source has no active scene.');
  // Rigid scene props remain present. The exterior mode applies only to the
  // original articulated human meshes, as it does in the interactive display.
  for(const mesh of model.meshes){
    if(mesh.skin!==undefined&&exteriorMode==='hidden')continue;
    meshes.push(mesh.skin!==undefined&&exteriorMode==='ghost'?{...mesh,color:[...mesh.color.slice(0,3),.14]}:mesh);
  }
  for(const mesh of binding.meshes){
    if(!(mesh.memberships||[mesh.system]).some(s=>visible.has(s)))continue;
    for(const part of mesh.parts){
      if(selection&&!selection.has(mesh.actorIndex+':'+part.id))continue;
      const node=doc.nodes.length,a=part.firstVertex,b=a+part.vertexCount;
      const record={node,actor_index:mesh.actorIndex,source_id:part.id,names:part.names||[part.id],reference_dataset:mesh.referenceDataset||null,primary_system:part.primarySystem||mesh.system,system_memberships:mesh.memberships||[mesh.system],vertices:part.vertexCount,triangles:part.indexCount/3,skinning_mode:part.skinningMode||mesh.skinningMode,attachment:part.attachment,...(part.componentAttachments?{component_attachments:part.componentAttachments}:{})};
      const indices=new Uint32Array(part.indexCount);for(let i=0;i<indices.length;i++){const index=mesh.indices[part.firstIndex+i]-a;check(index>=0&&index<part.vertexCount,'An anatomical triangle crosses source parts.');indices[i]=index;}
      doc.nodes.push({name:'Actor '+(mesh.actorIndex+1)+' · '+record.names[0]+' · '+part.id,skin:mesh.skin,extras:{oneirifact_anatomical_structure:record}});
      doc.scenes[scene].nodes.push(node);rest.push({translation:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]});
      meshes.push({node,skin:mesh.skin,count:part.vertexCount,position:mesh.position.subarray(a*3,b*3),normals:mesh.normals.subarray(a*3,b*3),indices,weightSets:mesh.weightSets,joints:mesh.joints.map(j=>j.subarray(a*4,b*4)),weights:mesh.weights.map(w=>w.subarray(a*4,b*4)),color:mesh.color,exportExtras:{oneirifact_anatomical_structure:record}});
      records.push(record);
    }
  }
  check(records.length>0,'Choose at least one visible anatomical structure before exporting.');
  const receipt={schema:'oneirifact.anatomy-motion-export/v1',scope:'SELECTED_ANATOMY_EXTERIOR_SCENE_RIG_AND_ALL_CLIPS',structures:records,anatomical_structure_count:records.length,exterior_mode:exteriorMode,visible_systems:[...visible],selected_structures:selection?[...selection]:null,filter_rule:'ANY_SELECTED_MEMBERSHIP; EACH_SOURCE_PART_ONCE',binding:binding.receipt,anatomical_geometry:'CURRENT_DERIVED_REGISTERED_GEOMETRY; ORIGINAL_SOURCE_INPUTS_UNCHANGED',motion:'ORIGINAL_OR_REFITTED_SOURCE_CLIPS_WITH_EXPLICIT_DETAIL_MASKS_BAKED',source_model_and_live_view:'UNCHANGED',fit_and_tissue_mechanics:'EXPORT_DOES_NOT_UPGRADE_BINDING_QUALIFICATION'};
  doc.extras={...(doc.extras||{}),oneirifact_anatomy_motion:receipt};
  const bytes=serializeMotionGLB({...model,doc,rest,meshes});
  return {bytes,receipt};
}
