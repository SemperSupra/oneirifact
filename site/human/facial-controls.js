/* Source facial pose units, independently pinned from the admitted MakeHuman
 * 163-bone rig. Standard quaternion interpolation/composition, no new solver.
 */
import {quaternionMultiply as multiply,slerp} from '../motion/motion-runtime.js';
import {inverseMatrix} from '../motion/anatomy-motion.js';
import {FACE_UNIT_DATA,FACE_UNIT_ORDER,FACE_UNIT_SOURCE} from './face-poseunits.js';
const check=(ok,message)=>{if(!ok)throw Error(message)};
const valid=(v,lo=0,hi=1)=>typeof v==='number'&&Number.isFinite(v)&&v>=lo&&v<=hi;
const identity=[0,0,0,1],conjugate=q=>[-q[0],-q[1],-q[2],q[3]];
const normalize=q=>{const n=Math.hypot(...q);check(n>1e-8&&Number.isFinite(n),'Invalid facial rotation');return q.map(x=>x/n)};
const eyeUnits=new Set(['LeftEyeDown','RightEyeDown','LeftEyeUp','RightEyeUp','LeftEyeturnRight','RightEyeturnRight','LeftEyeturnLeft','RightEyeturnLeft']);
export const FACIAL_UNITS=Object.freeze(FACE_UNIT_ORDER.filter(name=>name!=='Rest'&&!eyeUnits.has(name)));
export const FACE_PRESETS=Object.freeze({authored:null,smile:{MouthLeftPullUp:.5,MouthRightPullUp:.5,LeftCheekUp:.15,RightCheekUp:.15},frown:{MouthLeftPullDown:.4,MouthRightPullDown:.4},surprise:{LeftOuterBrowUp:.35,RightOuterBrowUp:.35,LeftInnerBrowUp:.35,RightInnerBrowUp:.35,LeftUpperLidOpen:.35,RightUpperLidOpen:.35,JawDrop:.25}});
export const FACIAL_CONTROL_KEYS=Object.freeze(['expression','expressionStrength','faceUnits','leftBlink','rightBlink','leftBrowRaise','rightBrowRaise']);
export {FACE_UNIT_SOURCE};

function eulerXYZ(a){const q=a.map((x,i)=>{const h=x*Math.PI/360,out=[0,0,0,Math.cos(h)];out[i]=Math.sin(h);return out});return multiply(multiply(q[0],q[1]),q[2])}
function globalUnit(record){const q=multiply(eulerXYZ(record.pose),conjugate(eulerXYZ(record.rest)));return normalize([q[0],q[2],-q[1],q[3]])}
function quaternionFromRotation(m){
  const m00=m[0],m11=m[5],m22=m[10],trace=m00+m11+m22;let q;
  if(trace>0){const s=2*Math.sqrt(trace+1);q=[(m[6]-m[9])/s,(m[8]-m[2])/s,(m[1]-m[4])/s,s/4]}
  else if(m00>m11&&m00>m22){const s=2*Math.sqrt(1+m00-m11-m22);q=[s/4,(m[4]+m[1])/s,(m[8]+m[2])/s,(m[6]-m[9])/s]}
  else if(m11>m22){const s=2*Math.sqrt(1+m11-m00-m22);q=[(m[4]+m[1])/s,s/4,(m[9]+m[6])/s,(m[8]-m[2])/s]}
  else{const s=2*Math.sqrt(1+m22-m00-m11);q=[(m[8]+m[2])/s,(m[9]+m[6])/s,s/4,(m[1]-m[4])/s]}return normalize(q);
}
function resolveUnits(controls){
  const preset=controls.expression??'authored';check(Object.hasOwn(FACE_PRESETS,preset),'Unknown facial expression preset');const strength=controls.expressionStrength??1;check(valid(strength),'Expression strength outside [0,1]');
  const units={};for(const [name,weight] of Object.entries(FACE_PRESETS[preset]||{}))units[name]=weight*strength;
  if(controls.faceUnits!==undefined){check(controls.faceUnits&&typeof controls.faceUnits==='object'&&!Array.isArray(controls.faceUnits),'Facial units must be a named object');for(const [name,weight] of Object.entries(controls.faceUnits)){check(FACIAL_UNITS.includes(name),'Unsupported facial unit; eye direction uses anatomical gaze controls');check(valid(weight),'Facial unit strength outside [0,1]');units[name]=weight}}
  for(const [side,label] of [['Left','left'],['Right','right']]){
    if(controls[label+'Blink']!==undefined){const value=controls[label+'Blink'];check(valid(value),'Blink strength outside [0,1]');units[side+'UpperLidClosed']=value;delete units[side+'UpperLidOpen']}
    if(controls[label+'BrowRaise']!==undefined){const value=controls[label+'BrowRaise'];check(valid(value),'Brow raise outside [0,1]');units[side+'OuterBrowUp']=value*.6;units[side+'InnerBrowUp']=value*.4;delete units[side+'BrowDown']}
  }
  return FACE_UNIT_ORDER.filter(name=>Object.hasOwn(units,name)).map(name=>({name,strength:units[name]}));
}
export function compileFacialControls(model,controls,{skinIndex=0}={}){
  const units=resolveUnits(controls),skin=model.skins?.[skinIndex];check(skin,'Unsupported facial actor skin');const entries=skin.joints.map((node,joint)=>({node,joint,name:model.doc.nodes[node].name||''})),composed=new Map();
  for(const unit of units)for(const [name,record] of Object.entries(FACE_UNIT_DATA[unit.name])){
    const previous=composed.get(name)||{rotation:identity,sources:[]};previous.rotation=normalize(multiply(slerp(identity,globalUnit(record),unit.strength),previous.rotation));previous.sources.push(unit);composed.set(name,previous);
  }
  const overrides=new Map(),channels=[];
  for(const [name,value] of composed){if(name==='jaw'&&controls.jawOpenDeg!==undefined&&controls.jawOpenDeg!==null)continue;const matches=entries.filter(j=>j.name===name||j.name.endsWith('__'+name)||j.name.endsWith(':'+name)||j.name.endsWith('/'+name)||j.name.endsWith('_'+name));check(matches.length===1,'Unsupported or ambiguous facial joint: '+name);const j=matches[0],rest=inverseMatrix(skin.inverseBind.subarray(j.joint*16,j.joint*16+16)),restRotation=quaternionFromRotation(rest),q=normalize(multiply(multiply(conjugate(restRotation),value.rotation),restRotation));
    overrides.set(j.node,{rotation:q,mode:'rest-relative'});channels.push({name,node:j.node,joint:j.joint,rotation_local:q,mode:'rest-relative',source_units:value.sources,evidence:'PINNED_CC0_MAKEHUMAN_FACE_UNITS_IN_ACTUAL_SOURCE_REST_AXES'});
  }
  return {overrides,channels,receipt:{schema:'oneirifact.source-facial-controls/v1',source:FACE_UNIT_SOURCE,units,expression_preset:controls.expression??'authored',preset_provenance:'ONEIRIFACT_BOUNDED_COMPOSITION_OF_NAMED_SOURCE_UNITS; NOT_SOURCE_AUTHORED_EMOTION_PRESET',priority:'source-frame ordered composition; explicit face units replace preset units; explicit blink/brow replace corresponding units; explicit jaw angle replaces source jaw channel',morphology:'RECOMPUTED_FROM_CURRENT_ACTOR_INVERSE_BINDS',geometry:'ORIGINAL_FULL_WEIGHT_EXTERIOR',eyelid_globe_contact:'NOT_SIMULATED',expression_realism:'NOT_QUALIFIED'}};
}
