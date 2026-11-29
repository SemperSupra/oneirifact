/* Source-supported detail controls. This module does not invent absent parts,
 * infer anatomy from presentation labels, or imply expression/biomechanics QA.
 */
import {inverseMatrix} from '../motion/anatomy-motion.js';
import {compileFacialControls,FACIAL_CONTROL_KEYS,FACIAL_UNITS,FACE_PRESETS,FACE_UNIT_SOURCE} from './facial-controls.js';
import {validateOcularGaze,OCULAR_GAZE_KEYS} from './ocular-kinematics.js';
export {FACIAL_UNITS,FACE_PRESETS,FACE_UNIT_SOURCE} from './facial-controls.js';
const check=(ok,message)=>{if(!ok)throw Error(message)};
const validNumber=(x,a,b)=>typeof x==='number'&&Number.isFinite(x)&&x>=a&&x<=b;
const norm=a=>{const n=Math.hypot(...a);check(n>1e-10,'Degenerate control axis');return a.map(x=>x/n)};
const subtract=(a,b)=>a.map((x,i)=>x-b[i]);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const axisQuaternion=(axis,degrees)=>{const a=norm(axis),half=degrees*Math.PI/360,s=Math.sin(half);return [...a.map(x=>x*s),Math.cos(half)]};
const localAxis=(worldMatrix,axis)=>norm([0,1,2].map(c=>worldMatrix[c*4]*axis[0]+worldMatrix[c*4+1]*axis[1]+worldMatrix[c*4+2]*axis[2]));
export const HAND_PRESETS=Object.freeze({authored:null,open:[0,0,0,0,0],relaxed:[.2,.15,.18,.2,.22],fist:[1,1,1,1,1],point:[.7,0,1,1,1],victory:[.7,0,0,1,1]});
export const IRIS_COLORS=Object.freeze({brown:'#69452c',blue:'#5c83ab',green:'#62845a',gray:'#89949b',hazel:'#928044'});
import {EYE_PARTS} from './eye-source-parts.js';
export {EYE_PARTS} from './eye-source-parts.js';
export {withAnatomicalGaze,ocularGazeCapabilities} from './ocular-kinematics.js';

function jointsFor(model,skinIndex){
  const skin=model.skins?.[skinIndex];check(skin,'Unsupported actor skin');const all=skin.joints.map((node,index)=>({node,index,name:model.doc.nodes[node].name||'',rest:inverseMatrix(skin.inverseBind.subarray(index*16,index*16+16))}));
  const find=name=>{const candidates=all.filter(j=>j.name===name||j.name.endsWith(':'+name)||j.name.endsWith('/'+name)||j.name.endsWith('__'+name)||j.name.endsWith('_'+name));check(candidates.length===1,'Unsupported or ambiguous detail joint: '+name);return candidates[0]};
  return {all,find};
}
function influenceCount(model,skinIndex,index){let count=0,total=0;for(const m of model.meshes.filter(m=>m.skin===skinIndex))for(let v=0;v<m.count;v++){let weight=0;for(let set=0;set<m.weightSets;set++)for(let k=0;k<4;k++)if(m.joints[set][v*4+k]===index)weight+=m.weights[set][v*4+k];if(weight>0)count++;total+=weight}return {weighted_vertices:count,total_vertex_weight:total};}

export function detailCapabilities(model,{skinIndex=0}={}){
  const joints=jointsFor(model,skinIndex),read=name=>{try{const j=joints.find(name);return {node:j.node,joint:j.index,...influenceCount(model,skinIndex,j.index)}}catch{return null}};
  const eyes={L:read('eye.L'),R:read('eye.R')},jaw=read('jaw'),fingers={},toes={};
  for(const side of ['L','R']){fingers[side]=Array.from({length:5},(_,i)=>Array.from({length:3},(_,k)=>read(`finger${i+1}-${k+1}.${side}`)));toes[side]=Array.from({length:5},(_,i)=>Array.from({length:i===0?2:3},(_,k)=>read(`toe${i+1}-${k+1}.${side}`)))}
  return {schema:'oneirifact.human-detail-capabilities/v1',skinIndex,source_joints:joints.all.length,hands:{status:Object.values(fingers).flat(2).every(Boolean)?'SOURCE_BONE_KINEMATIC_CONTROLS':'PARTIAL',fingers,thumb_opposition:'NOT_QUALIFIED',grasp_contact:'NOT_SIMULATED'},feet:{status:Object.values(toes).flat(2).every(Boolean)?'SOURCE_BONE_KINEMATIC_CONTROLS':'PARTIAL',toes,contact_preservation:'NOT_QUALIFIED'},face:{jaw:{...jaw,status:jaw?.weighted_vertices?'SOURCE_BONE_KINEMATIC_CONTROL':'UNAVAILABLE'},eyes,blink:'SOURCE_UPPER_LID_CLOSURE_UNIT; GLOBE_CONTACT_UNQUALIFIED',gaze:'SOURCE_COMPONENT_GAZE_REQUIRES_ANATOMICAL_BINDING',expressions:'PINNED_SOURCE_FACIAL_UNITS; EXPRESSION_REALISM_UNQUALIFIED',facial_units:FACIAL_UNITS,facial_source:FACE_UNIT_SOURCE},limits:['Source facial units move the full-weight exterior; they do not establish eyelid-globe contact or orbital fit. Anatomy gaze uses measured globe pivots.','Hand presets are source-joint poses, not validated grasp, contact or sign-language gestures.','Toe or jaw overrides may invalidate activity contacts; no anatomical range-of-motion claim.']};
}

/** Compile an explicit masked pose layer. Unselected channels remain authored.
 * Call model.setPoseOverrides(result.overrides,result.receipt) once; the runtime
 * applies the same rest-relative targets after each original clip evaluation.
 */
export function compileDetailControls(model,controls={}, {skinIndex=0,actorIndex=0}={}){
  const allowed=['leftHand','rightHand','leftFingerCurl','rightFingerCurl','leftToeCurlDeg','rightToeCurlDeg','jawOpenDeg',...FACIAL_CONTROL_KEYS,...OCULAR_GAZE_KEYS];check(controls&&typeof controls==='object'&&!Array.isArray(controls)&&Object.keys(controls).every(k=>allowed.includes(k)),'Unsupported detail control; use documented side-specific eye and source facial controls');
  const joints=jointsFor(model,skinIndex),facial=compileFacialControls(model,controls,{skinIndex}),overrides=new Map(facial.overrides),channels=[...facial.channels],gaze=validateOcularGaze(controls);
  const set=(name,axis,degrees,evidence)=>{const j=joints.find(name),q=axisQuaternion(axis,degrees);overrides.set(j.node,{rotation:q,mode:'rest-relative'});channels.push({name,node:j.node,joint:j.index,axis_local:axis,degrees,mode:'rest-relative',evidence})};
  for(const [side,label] of [['L','left'],['R','right']]){
    const preset=controls[label+'Hand']??'authored';check(Object.hasOwn(HAND_PRESETS,preset),'Unknown hand preset');let curls=HAND_PRESETS[preset];
    if(Object.hasOwn(controls,label+'FingerCurl')){const a=controls[label+'FingerCurl'];check(Array.isArray(a)&&a.length===5&&a.every(x=>validNumber(x,0,1)),'Finger curl must contain five values in [0,1]');curls=a}
    if(curls)for(let finger=1;finger<=5;finger++)for(let segment=1;segment<=3;segment++)set(`finger${finger}-${segment}.${side}`,[1,0,0],[50,65,40][segment-1]*curls[finger-1],'R255 native producer source local-X finger diagnostic: 50/65/40 degrees; no joint-limit or grasp acceptance');
    const curl=controls[label+'ToeCurlDeg'];if(curl!==undefined&&curl!==null){check(validNumber(curl,-10,30),'Toe curl outside bounded design control');const foot=joints.find('foot.'+side),tip=joints.find('toe2-1.'+side),forward=norm(subtract([tip.rest[12],tip.rest[13],tip.rest[14]],[foot.rest[12],foot.rest[13],foot.rest[14]])),flexion=norm(cross([0,1,0],forward));
      for(let toe=1;toe<=5;toe++)for(let segment=1;segment<=(toe===1?2:3);segment++){const name=`toe${toe}-${segment}.${side}`,j=joints.find(name);set(name,localAxis(j.rest,flexion),curl*[1,.7,.4][segment-1],'Source-rest forefoot direction crossed with Y-up; explicit kinematic curl proxy, contact and physiological range unqualified')}}
  }
  if(controls.jawOpenDeg!==undefined&&controls.jawOpenDeg!==null){check(validNumber(controls.jawOpenDeg,0,25),'Jaw opening outside bounded design control');const j=joints.find('jaw');set('jaw',localAxis(j.rest,[1,0,0]),controls.jawOpenDeg,'Source-rest transverse X axis; jaw articulation proxy, dental contact and TMJ motion unqualified')}
  return {overrides,receipt:{schema:'oneirifact.human-detail-controls/v1',actorIndex,skinIndex,controls:structuredClone(controls),channels,source_animation:'UNCHANGED',source_geometry_and_weights:'UNCHANGED',composition:'EXPLICIT_REST_RELATIVE_MASK_AFTER_AUTHORED_CLIP',kinematic_control:'CANDIDATE',joint_limits:'UNQUALIFIED',contact_preservation:'NOT_QUALIFIED',tissue_response:'NOT_SIMULATED',expression_acceptance:'NOT_QUALIFIED',facial:facial.receipt,ocular_gaze:{requested:gaze,scope:'ANATOMICAL_REFERENCE_DISPLAY; SEPARATE_FROM_EXTERIOR_EYE_BONE_WEIGHTS',requires:'Loaded compatible anatomical reference'}}};
}

export function mergeDetailOverrides(results){const overrides=new Map();for(const r of results)for(const [node,value] of r.overrides){check(!overrides.has(node),'Overlapping actor detail masks');overrides.set(node,value)}return {overrides,receipt:{schema:'oneirifact.human-detail-composition/v1',actors:results.map(r=>r.receipt)}};}

export function eyeCoverage(binding){
  const actors=binding.receipt.actors||[binding.receipt];return actors.map(actor=>{const parts=EYE_PARTS[actor.dataset];check(parts,'Unsupported ocular source');const present=new Set(binding.meshes.filter(m=>m.actorIndex===actor.actorIndex).flatMap(m=>m.parts.map(p=>p.id))),roles={};for(const [role,sides] of Object.entries(parts))roles[role]=Object.fromEntries(['L','R'].map(side=>[side,{source_ids:sides[side].filter(id=>present.has(id)),status:sides[side].length&&sides[side].every(id=>present.has(id))?'SOURCE_GEOMETRY_PRESENT':'NO_EXPLICIT_SOURCE_GEOMETRY'}]));return {actorIndex:actor.actorIndex,dataset:actor.dataset,roles,complete_eye:'NOT_CLAIMED',pupil_note:'A pupil is an aperture; absence of a separate source mesh does not establish absence of an iris opening.',optics:'NOT_SIMULATED',gaze_and_lids:'SOURCE_GLOBE_GAZE_AND_EXTERIOR_LID_UNITS; CONTACT_UNQUALIFIED',appearance:'IRIS_ONLY_MATERIAL_VARIANT_SUPPORTED'}});
}

function linearColor(value){const hex=IRIS_COLORS[value]||value;check(typeof hex==='string'&&/^#[0-9a-fA-F]{6}$/.test(hex),'Use an iris color preset or #RRGGBB');const rgb=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4);return [...rgb,1]}
function partition(mesh,parts,id,color){
  const count=parts.reduce((n,p)=>n+p.vertexCount,0),indexCount=parts.reduce((n,p)=>n+p.indexCount,0),position=new Float32Array(count*3),normals=new Float32Array(count*3),sourcePositions=new Float64Array(count*3),indices=new Uint32Array(indexCount),joints=mesh.joints.map(()=>new Uint16Array(count*4)),weights=mesh.weights.map(()=>new Float32Array(count*4)),records=[];let vertex=0,index=0;
  for(const part of parts){const a=part.firstVertex,b=a+part.vertexCount;position.set(mesh.position.subarray(a*3,b*3),vertex*3);normals.set(mesh.normals.subarray(a*3,b*3),vertex*3);sourcePositions.set(mesh.sourcePositions.subarray(a*3,b*3),vertex*3);for(let set=0;set<joints.length;set++){joints[set].set(mesh.joints[set].subarray(a*4,b*4),vertex*4);weights[set].set(mesh.weights[set].subarray(a*4,b*4),vertex*4)}for(let k=0;k<part.indexCount;k++)indices[index+k]=mesh.indices[part.firstIndex+k]-a+vertex;records.push({...part,firstVertex:vertex,firstIndex:index});vertex+=part.vertexCount;index+=part.indexCount}
  return {...mesh,id,position,normals,sourcePositions,indices,joints,weights,count,parts:records,sourceIds:records.map(p=>p.id),color};
}

/** Exact-ID color variants preserve all iris geometry, indices and weights.
 * Use an immutable base binding for each edit/reset; no material is propagated
 * to the sclera, cornea, pupil, lenses, skin or other source anatomy.
 */
export function withIrisColors(binding,actorColors={}){
  const actors=binding.receipt.actors||[binding.receipt],choices=new Map();for(const actor of actors){const config=actorColors[actor.actorIndex];if(config===undefined||config===null)continue;const colors=typeof config==='string'?{L:config,R:config}:config;check(colors&&Object.keys(colors).every(k=>['L','R'].includes(k)),'Iris configuration supports L/R only');for(const side of ['L','R'])if(colors[side])for(const id of EYE_PARTS[actor.dataset].iris[side])choices.set(actor.actorIndex+':'+id,linearColor(colors[side]))}
  const changed=[],meshes=[];for(const mesh of binding.meshes){const selected=mesh.parts.filter(p=>choices.has(mesh.actorIndex+':'+p.id));if(!selected.length){meshes.push(mesh);continue}const rest=mesh.parts.filter(p=>!selected.includes(p));if(rest.length)meshes.push(partition(mesh,rest,mesh.id+'-base',mesh.color));for(const p of selected){meshes.push(partition(mesh,[p],mesh.id+'-iris-'+p.id,choices.get(mesh.actorIndex+':'+p.id)));changed.push({actorIndex:mesh.actorIndex,sourceId:p.id})}}
  check(changed.length===choices.size,'Iris source geometry missing; color variant not applied');return {...binding,meshes,layers:meshes,receipt:{...binding.receipt,appearance:{schema:'oneirifact.iris-material-variant/v1',actor_colors:structuredClone(actorColors),changed_source_ids:changed,geometry_and_weights:'UNCHANGED',scope:'IRIS_SOURCE_PARTS_ONLY',optical_response:'NOT_SIMULATED'}}};
}

/** Optional inspectable ocular materials. Transparency is a display aid, not
 * refraction, accommodation, tear-film or measured optical simulation.
 */
export function withEyeDisplayMaterials(binding){
  const actors=binding.receipt.actors||[binding.receipt],choices=new Map(),materials={cornea:[.68,.84,.93,.10],lens:[.84,.88,.80,.10],vitreous:[.72,.82,.87,.025],sclera:[.82,.82,.75,1],pupil:[.003,.003,.003,1],retina:[.0025,.0015,.001,1],choroid:[.002,.001,.0005,1]};
  for(const actor of actors)for(const [role,color] of Object.entries(materials))for(const ids of Object.values(EYE_PARTS[actor.dataset][role]))for(const id of ids)choices.set(actor.actorIndex+':'+id,{role,color});
  const meshes=[],changed=[];for(const mesh of binding.meshes){const selected=mesh.parts.filter(p=>choices.has(mesh.actorIndex+':'+p.id));if(!selected.length){meshes.push(mesh);continue}const rest=mesh.parts.filter(p=>!selected.includes(p));if(rest.length)meshes.push(partition(mesh,rest,mesh.id+'-nonocular',mesh.color));for(const p of selected){const value=choices.get(mesh.actorIndex+':'+p.id);meshes.push({...partition(mesh,[p],mesh.id+'-ocular-'+p.id,value.color),ocularRole:value.role});changed.push({actorIndex:mesh.actorIndex,sourceId:p.id,role:value.role})}}
  return {...binding,meshes,layers:meshes,receipt:{...binding.receipt,eye_display:{schema:'oneirifact.ocular-display-materials/v1',changed_source_ids:changed,source_geometry_and_weights:'UNCHANGED',source_materials:'SEPARATE_DISPLAY_OVERRIDE',optical_simulation:'NOT_IMPLEMENTED',scope:'Exact source cornea, lens and vitreous transparency; sclera and explicit pupil colors; dark retina/choroid display backing for pupil-aperture contrast. These inspection colors are not measured tissue reflectance or optical response.'}}};
}
