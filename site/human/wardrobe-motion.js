/* Shared source-derived garments for the neutral/refitted body and its rig.
 * This is a separate derived instance: the source body's bytes, triangles,
 * weights, inverse binds, animation and anatomical reference frame stay intact.
 */
import {loadParametricBasis,loadLifeStageBasis,evaluateHumanShape,verifySourceBody,parseHumanDesign} from './parametric-human.js';
import {loadWardrobeAssets,fitWardrobeAssets,sourceActorDesign} from './wardrobe-geometry.js';
import {resolveWardrobeProfile,wardrobeActivity} from './wardrobe-profile.js';
const copy=value=>JSON.parse(JSON.stringify(value));
const SOURCE_SHOES=new Set(['Shoe rigid L','Shoe toe L','Shoe rigid R','Shoe toe R','L heel support proxy','L forefoot support proxy','R heel support proxy','R forefoot support proxy']);
// The admitted source body is 13,378 quads triangulated as [a,b,c,a,c,d].
// MakeHuman core/guicommon.py changeVertexMask keeps a quad when ANY vertex
// remains visible. Apply the same ALL-four coverage rule to both triangles.
export function sourceBodyDisplayMask(indices,coveredBodyVertices){
  if(indices.length!==26756*3)throw Error('Body coverage requires the exact admitted source topology.');
  const covered=new Set(coveredBodyVertices),visible=[];let hiddenQuads=0;
  for(let i=0;i<indices.length;i+=6){const [a,b,c,A,C,d]=indices.subarray(i,i+6);if(a!==A||c!==C||new Set([a,b,c,d]).size!==4)throw Error('Source quad topology does not match the coverage contract.');
    if([a,b,c,d].every(v=>covered.has(v)))hiddenQuads++;else for(let k=0;k<6;k++)visible.push(indices[i+k]);}
  return {indices:new Uint32Array(visible),receipt:{schema:'oneirifact.source-body-visibility/v1',policy:'HIDE_PAIRED_SOURCE_TRIANGLES_ONLY_WHEN_ALL_FOUR_QUAD_VERTICES_ARE_COVERED',source_revision:'a8bc2d54ff0ac92e78ff71431b1023eda42bf482',original_triangles:indices.length/3,hidden_quads:hiddenQuads,displayed_triangles:visible.length/3,original_geometry_retained:true}};
}
export function wardrobeActorSkin(model,actor,actorIndex,actorCount){
  const ids=[...new Set(model.meshes.filter(m=>m.skin!==undefined&&m.motionRole!=='SOURCE_MAPPED_WARDROBE'&&(actorCount===1||model.doc.nodes[m.node].name?.startsWith(actor.id+'__'))).map(m=>m.skin))];
  if(ids.length!==1)throw Error('Actor '+(actorIndex+1)+' has no unambiguous source body rig.');return ids[0];
}

/** Returns {model,receipt}; never mutates the source/current renderer model.
 * designs are indexed by catalog actor index; entries may be {design} or a design.
 * choices optionally supplies {outfit,footwear} independently for each actor.
 */
export async function appendWardrobeToModel(input,{actors,designs={},activity='casual',outfit='auto',footwear='auto',choices={},basis,lifeBasis,assets}={}){
  if(!Array.isArray(actors)||actors.length<1||actors.length>2)throw Error('One or two declared source actors are required.');
  const base=input.wardrobeBaseModel||input;basis||=await loadParametricBasis();assets||=await loadWardrobeAssets();
  const resolved=[];
  for(let actorIndex=0;actorIndex<actors.length;actorIndex++){
    const actor=actors[actorIndex],skinIndex=wardrobeActorSkin(base,actor,actorIndex,actors.length),proof=verifySourceBody(base,skinIndex,basis);
    const supplied=designs instanceof Map?designs.get(actorIndex):designs[actorIndex];
    let design=supplied?.design||supplied,shape,helperReceipt;
    if(!design){const saved=base.parametricReceipt;design=base.parametricDesigns?.get(skinIndex)||(saved?.actor_index===skinIndex?(base.parametricDesign||saved.design):saved?.actor_receipts?.find(x=>x.actor_index===skinIndex)?.design);}
    if(design){design=parseHumanDesign(design);if(design.schema.endsWith('/v2'))lifeBasis||=await loadLifeStageBasis();shape=evaluateHumanShape(design,basis,lifeBasis);const body=base.meshes[proof.meshIndex];let maximum=0;for(let i=0;i<body.position.length;i++)maximum=Math.max(maximum,Math.abs(body.position[i]-shape.neutral[i]));if(!Number.isFinite(maximum)||maximum>2e-6)throw Error('Actor '+(actorIndex+1)+' clothing design does not match its actual body. Apply that body design before fitting garments.');helperReceipt={status:'EXPLICIT_REVISED_BODY_DESIGN',source_body_proof:proof,max_neutral_coordinate_error_m:maximum,tolerance_m:2e-6};}
    else{const source=await sourceActorDesign(actor,base,skinIndex,basis,{lifeBasis});if(!source.design)throw Error('Actor '+(actorIndex+1)+' clothing fit is unavailable: '+source.receipt.reason);({design,shape,receipt:helperReceipt}=source);}
    const selected=choices instanceof Map?choices.get(actorIndex):choices[actorIndex];
    const selection=resolveWardrobeProfile({design,activity:wardrobeActivity(activity),outfit:selected?.outfit||outfit,footwear:selected?.footwear||footwear,sourceFootwear:actor.footwear||null});
    resolved.push({actor,actorIndex,skinIndex,design,shape,helperReceipt,selection});
  }
  const model=Object.assign(Object.create(Object.getPrototypeOf(base)),base);
  model.doc=copy(base.doc);model.rest=base.rest.map(r=>({...r}));model.meshes=base.meshes.map(m=>({...m}));model.parents=new Map(base.parents);model.poseOverrides=new Map(input.poseOverrides);model.detailReceipt=input.detailReceipt;
  model.wardrobeBaseModel=base;const receipts=[];
  for(const row of resolved){
    const {actor,actorIndex,skinIndex,shape,helperReceipt,selection}=row;
    const node=model.doc.nodes.length;
    const fit=fitWardrobeAssets(assets,{helpers:shape.helpers,jointNames:model.skins[skinIndex].joints.map(n=>model.doc.nodes[n].name),skinIndex,nodeIndex:node,selection});
    if(fit.meshes.length){model.doc.nodes.push({name:(actor.id||'actor-'+actorIndex)+'__wardrobe',skin:skinIndex,extras:{oneirifact_motion_role:'SOURCE_MAPPED_WARDROBE',oneirifact_wardrobe_actor:actorIndex}});model.rest.push({translation:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]});model.doc.scenes[model.doc.scene||0].nodes.push(node);model.meshes.push(...fit.meshes);}
    const hiddenSourceFootwear=[];
    // The admitted legacy source footwear has these exact mesh-node names.
    // Replacing its display preserves its original transforms and source bytes.
    if(!selection.preserveSourceFootwear&&actors.length===1)for(const mesh of model.meshes){const name=model.doc.nodes[mesh.node].name;if(mesh.skin===undefined&&SOURCE_SHOES.has(name)){mesh.displayHidden=true;hiddenSourceFootwear.push({node:mesh.node,name});}}
    const body=model.meshes.find(m=>m.skin===skinIndex&&m.motionRole!=='SOURCE_MAPPED_WARDROBE');
    const mask=sourceBodyDisplayMask(body.indices,fit.coveredBodyVertices);body.displayIndices=mask.indices;body.bodyVisibility=mask.receipt;
    receipts.push({actor_index:actorIndex,skin_index:skinIndex,design:row.design,source_helpers:helperReceipt,selection:selection.receipt,fit:fit.receipt,source_footwear_hidden_in_derived_display:hiddenSourceFootwear,source_body_coverage_mask_vertices:fit.coveredBodyVertices.length,coverage_mask_application:mask.receipt});
  }
  model.maximumInfluences=Math.max(base.maximumInfluences,...model.meshes.filter(m=>m.motionRole==='SOURCE_MAPPED_WARDROBE').map(m=>m.exportExtras.oneirifact_wardrobe.maximum_influences));
  model.wardrobeReceipt={schema:'oneirifact.wardrobe-motion/v1',asset_sha256:assets.sha256,actors:receipts,source_body_geometry:'UNCHANGED',anatomical_frame:'BODY_ONLY; GARMENTS_EXCLUDED',contact:'NOT_REQUALIFIED',physics:'KINEMATIC_SOURCE_WEIGHTS; NO_CLOTH_SIMULATION'};
  model.pose(input.animation?.name||base.animations[0].name,input.time||0);
  return {model,receipt:model.wardrobeReceipt};
}
