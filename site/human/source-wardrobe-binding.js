/* Bridge pinned MHCLO garments into the established removable wardrobe layer.
 * The display binding owns geometry and coverage; the source model stays intact.
 */
import {loadParametricBasis,loadLifeStageBasis,parseHumanDesign,evaluateHumanShape,verifySourceBody} from './parametric-human.js';
import {loadWardrobeAssets,fitWardrobeAssets,sourceActorDesign} from './wardrobe-geometry.js';
import {resolveWardrobeProfile,wardrobeActivity,WARDROBE_OUTFITS,WARDROBE_FOOTWEAR} from './wardrobe-profile.js';
const check=(ok,message)=>{if(!ok)throw Error(message);};
const copy=value=>JSON.parse(JSON.stringify(value));
const sourceName=(model,mesh)=>String(model.doc.nodes[mesh.node]?.name||'').split('__').at(-1);
const sourceShoes=new Set(['Shoe rigid L','Shoe toe L','Shoe rigid R','Shoe toe R','L heel support proxy','L forefoot support proxy','R heel support proxy','R forefoot support proxy']);

export function sourceBodyDisplayMask(indices,coveredBodyVertices){
  check(indices.length===26756*3,'Body coverage requires the exact admitted source topology.');
  const covered=new Set(coveredBodyVertices),visible=[];let hiddenQuads=0;
  for(let i=0;i<indices.length;i+=6){const [a,b,c,A,C,d]=indices.subarray(i,i+6);check(a===A&&c===C&&new Set([a,b,c,d]).size===4,'Source quad topology does not match the coverage contract.');
    if([a,b,c,d].every(v=>covered.has(v)))hiddenQuads++;else for(let k=0;k<6;k++)visible.push(indices[i+k]);}
  return {indices:new Uint32Array(visible),receipt:{schema:'oneirifact.source-body-visibility/v1',policy:'HIDE_PAIRED_SOURCE_TRIANGLES_ONLY_WHEN_ALL_FOUR_QUAD_VERTICES_ARE_COVERED',source_revision:'a8bc2d54ff0ac92e78ff71431b1023eda42bf482',original_triangles:indices.length/3,hidden_quads:hiddenQuads,displayed_triangles:visible.length/3,original_geometry_retained:true}};
}

function activityCategory(activity,style){
  if(style==='everyday')return 'casual';
  if(style==='swim')return 'swim';
  // Preserve the existing Activity Lab's barefoot floor/support defaults.
  const floor=/push.?up|cartwheel|wrestl|karate|judo|somersault|handstand|gymnastic|yoga/i.test(activity);
  if(style==='sport')return floor?'floor':'fitness';
  if(/swim|crawl|backstroke|breaststroke|butterfly|sidestroke|bathing|shower/i.test(activity))return 'swim';
  return floor?'floor':wardrobeActivity(activity);
}

/** Configurations correspond to source skins and may include a verified design
 * and the actual catalog actor. Neither presentation nor age labels prove a
 * source shape. Original actors require complete neutral vertex parity.
 */
export async function buildSourceWardrobe(model,actors,{activity=model.animation?.name||'',style='activity',basis,lifeBasis,assets}={}){
  check(Array.isArray(actors)&&actors.length===model.skins.length&&actors.length>=1&&actors.length<=2,'Supply one wardrobe configuration per source skin.');
  check(['activity','everyday','sport','swim'].includes(style),'Choose a source garment style.');
  check(typeof activity==='string'&&activity.length<200,'Invalid wardrobe activity.');
  basis||=await loadParametricBasis();assets||=await loadWardrobeAssets();
  const meshes=[],receipts=[],bodyDisplayMasks=[],seenSkins=new Set();
  const sourceApparelMeshIndices=model.meshes.flatMap((m,i)=>m.skin===undefined&&sourceShoes.has(sourceName(model,m))?[i]:[]),hiddenSourceMeshIndices=[];
  for(const [actorIndex,input] of actors.entries()){
    const skinIndex=input.skinIndex??actorIndex;check(Number.isInteger(skinIndex)&&model.skins[skinIndex]&&!seenSkins.has(skinIndex),'Invalid or repeated source wardrobe skin.');seenSkins.add(skinIndex);
    const proof=verifySourceBody(model,skinIndex,basis),body=model.meshes[proof.meshIndex],actor=input.actor;
    const saved=model.parametricReceipt;
    let design=input.design||model.parametricDesigns?.get(skinIndex)||(saved?.actor_index===skinIndex?(model.parametricDesign||saved.design):saved?.actor_receipts?.find(x=>x.actor_index===skinIndex)?.design),shape,helperReceipt;
    if(design){
      design=parseHumanDesign(design);if(design.schema.endsWith('/v2'))lifeBasis||=await loadLifeStageBasis();shape=evaluateHumanShape(design,basis,{lifeBasis});
      let maximum=0;for(let i=0;i<body.position.length;i++)maximum=Math.max(maximum,Math.abs(body.position[i]-shape.neutral[i]));
      check(Number.isFinite(maximum)&&maximum<=2e-6,'Actor '+(actorIndex+1)+' clothing design does not match its actual body. Apply the body design before fitting source garments.');
      helperReceipt={status:'EXPLICIT_REVISED_BODY_DESIGN',source_body_proof:proof,max_neutral_coordinate_error_m:maximum,tolerance_m:2e-6};
    }else{
      const resolved=await sourceActorDesign(actor,model,skinIndex,basis,{lifeBasis});
      check(resolved.design,'Actor '+(actorIndex+1)+' source clothing fit is unavailable: '+resolved.receipt.reason+'. Choose Surface shell preview to inspect the fallback.');
      ({design,shape,receipt:helperReceipt}=resolved);
    }
    if(input.presentation!==undefined){check(['feminine','masculine','blended'].includes(input.presentation),'Unknown wardrobe presentation.');design={...design,presentation:input.presentation};}
    const selection=resolveWardrobeProfile({design,activity:activityCategory(activity,style),outfit:input.outfit||'auto',footwear:input.footwear||'auto',sourceFootwear:actor?.footwear||null});
    const fit=fitWardrobeAssets(assets,{helpers:shape.helpers,jointNames:model.skins[skinIndex].joints.map(n=>model.doc.nodes[n].name),skinIndex,nodeIndex:body.node,selection});
    fit.meshes.forEach(m=>{m.actorIndex=actorIndex;m.id='wardrobe-'+actorIndex+'-'+m.name;m.kind='source_garment';m.exportExtras={...m.exportExtras,schema:'oneirifact.source-apparel/v1',id:m.id,actor_index:actorIndex,kind:m.kind};});meshes.push(...fit.meshes);
    const mask=sourceBodyDisplayMask(body.indices,fit.coveredBodyVertices);bodyDisplayMasks.push({meshIndex:proof.meshIndex,indices:mask.indices,receipt:mask.receipt});
    if(!selection.preserveSourceFootwear)for(const i of sourceApparelMeshIndices){const name=String(model.doc.nodes[model.meshes[i].node]?.name||'');if(actors.length===1||actor?.id&&name.startsWith(actor.id+'__'))hiddenSourceMeshIndices.push(i);else if(!actors.some(config=>config.actor?.id&&name.startsWith(config.actor.id+'__')))throw Error('Source footwear does not have an unambiguous actor namespace.');}
    const label=WARDROBE_OUTFITS.find(o=>o.id===selection.outfit).label+' · '+WARDROBE_FOOTWEAR.find(f=>f.id===selection.footwear).label;
    receipts.push({actorIndex,skinIndex,style,provider:'PINNED_SOURCE_MHCLO',label,presentation:design.presentation,ageYears:design.life_profile?.chronological_age_years??design.shape.common.age_years,
      morphology_age_years:design.shape.common.age_years,chronological_age_years:design.life_profile?.chronological_age_years??null,
      design:copy(design),source_helpers:helperReceipt,selection:selection.receipt,fit:fit.receipt,source_body_coverage_mask_vertices:fit.coveredBodyVertices.length,coverage_mask_application:mask.receipt,
      meshes:fit.meshes.map(m=>({id:m.id,kind:m.kind,source_id:m.sourceGarmentId,source_component:m.sourceComponent,vertices:m.count,triangles:m.indices.length/3,displayed_triangles:(m.displayIndices||m.indices).length/3,fully_occluded:!!m.displayHidden}))});
  }
  return {meshes,bodyDisplayMasks,hiddenSourceMeshIndices:[...new Set(hiddenSourceMeshIndices)],sourceApparelMeshIndices,receipt:{schema:'oneirifact.wardrobe-binding/v1',provider:'PINNED_SOURCE_MHCLO',asset_sha256:assets.sha256,activity,selection_style:style,actors:receipts,
    source_body_rig_and_motion:'UNCHANGED',anatomical_frame:'UNCHANGED_SOURCE_BODY; GARMENTS_IN_SEPARATE_BINDING',
    hidden_original_footwear:hiddenSourceMeshIndices.map(i=>({mesh_index:i,name:model.doc.nodes[model.meshes[i].node]?.name})),
    attribution:'Swimming trunks and one-piece swimsuit by Mindfront (Sweden), CC BY 4.0; body-relative fit, triangulation, complete skinning and plain display materials. System garments: CC0 source credit retained.',
    limits:['Original source garment geometry and all positive skin influences are retained. Source masks are removable display coverage, not cloth dynamics or collision response.',
      'Younger bodies use source helper mapping of adult-authored garments; no child-authored sewing patterns or clinical fit are claimed.',
      'Deep squat waist/thigh fit and some boundary overlaps remain unqualified. Changing footwear does not correct original clip contacts.',
      'Original study downloads remain unchanged. Revised exports preserve source geometry for visible components and explicitly identify fully occluded components omitted from export.']}};
}
