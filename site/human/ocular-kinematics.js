/* Source-eye kinematics. The original anatomy and actor rig are immutable.
 * Each globe rotates around its own measured registered sclera center, then
 * follows its existing rigid head host. This is not an orbit-fit or lid solver.
 */
import {EYE_PARTS} from './eye-source-parts.js';
const check=(ok,message)=>{if(!ok)throw Error(message)};
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const dot=(a,b)=>a.reduce((n,x,i)=>n+x*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=v=>{const n=Math.hypot(...v);check(n>1e-8,'Degenerate ocular direction');return v.map(x=>x/n)};
const rotate=(v,axis,angle)=>{const c=Math.cos(angle),s=Math.sin(angle),d=dot(axis,v),x=cross(axis,v);return v.map((a,i)=>a*c+x[i]*s+axis[i]*d*(1-c))};
const roles=Object.freeze(['sclera','cornea','iris','lens','retina','choroid','vitreous','pupil']);
export const OCULAR_GAZE_LIMITS=Object.freeze({yawDeg:25,pitchDeg:20});
export const OCULAR_GAZE_KEYS=Object.freeze(['leftEyeYawDeg','leftEyePitchDeg','rightEyeYawDeg','rightEyePitchDeg']);
export function validateOcularGaze(controls){
  const result={};for(const [side,label] of [['L','left'],['R','right']]){
    const yaw=controls[label+'EyeYawDeg'],pitch=controls[label+'EyePitchDeg'];
    if(yaw===undefined&&pitch===undefined)continue;
    for(const [value,bound] of [[yaw,25],[pitch,20]])check(value===undefined||typeof value==='number'&&Number.isFinite(value)&&Math.abs(value)<=bound,'Eye gaze outside bounded display control');
    result[side]={yawDeg:yaw??0,pitchDeg:pitch??0};
  }return result;
}
function records(binding,actorIndex){return new Map(binding.meshes.filter(m=>m.actorIndex===actorIndex).flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}])))}
function referencedVertices(record){
  const {mesh,part}=record,vertices=new Set();for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i++)vertices.add(mesh.indices[i]);
  return [...vertices].map(v=>Array.from(mesh.position.subarray(v*3,v*3+3)));
}
function surfaceCentroid(components){
  let area=0;const total=[0,0,0];for(const {mesh,part} of components)for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i+=3){const a=Array.from(mesh.position.subarray(mesh.indices[i]*3,mesh.indices[i]*3+3)),b=Array.from(mesh.position.subarray(mesh.indices[i+1]*3,mesh.indices[i+1]*3+3)),c=Array.from(mesh.position.subarray(mesh.indices[i+2]*3,mesh.indices[i+2]*3+3)),weight=Math.hypot(...cross(sub(b,a),sub(c,a)))/2;area+=weight;for(let k=0;k<3;k++)total[k]+=weight*(a[k]+b[k]+c[k])/3}check(area>1e-10,'Degenerate iris surface');return total.map(x=>x/area);
}
// Centered algebraic sphere least squares; centering avoids cancellation at
// body-scale Y coordinates. A measured residual accompanies every fitted eye.
function sphereFit(points){
  check(points.length>=12,'Insufficient source sclera geometry');const origin=[0,1,2].map(i=>points.reduce((n,p)=>n+p[i],0)/points.length),a=Array.from({length:4},()=>Array(5).fill(0));
  for(const p of points){const q=sub(p,origin),row=[2*q[0],2*q[1],2*q[2],1],rhs=dot(q,q);for(let i=0;i<4;i++){for(let j=0;j<4;j++)a[i][j]+=row[i]*row[j];a[i][4]+=row[i]*rhs}}
  for(let i=0;i<4;i++){let best=i;for(let j=i+1;j<4;j++)if(Math.abs(a[j][i])>Math.abs(a[best][i]))best=j;check(Math.abs(a[best][i])>1e-12,'Degenerate source sclera fit');[a[i],a[best]]=[a[best],a[i]];const d=a[i][i];for(let j=i;j<5;j++)a[i][j]/=d;for(let k=0;k<4;k++)if(k!==i){const f=a[k][i];for(let j=i;j<5;j++)a[k][j]-=f*a[i][j]}}
  const local=a.slice(0,3).map(row=>row[4]),center=origin.map((x,i)=>x+local[i]),radius=Math.sqrt(a[3][4]+dot(local,local));check(Number.isFinite(radius)&&radius>.003&&radius<.04,'Source sclera outside bounded eye-size envelope');
  const residuals=points.map(p=>Math.abs(Math.hypot(...sub(p,center))-radius)),rms=Math.sqrt(residuals.reduce((n,x)=>n+x*x,0)/residuals.length),maximum=Math.max(...residuals);
  check(rms/radius<.25,'Source sclera does not support a stable globe pivot');return {center,radius,rms,maximum,vertices:points.length};
}
function eyeFrame(binding,actor,side){
  const source=EYE_PARTS[actor.dataset];check(source,'Unsupported ocular source');const index=records(binding,actor.actorIndex),requirePart=id=>{const value=index.get(id);check(value,'Missing ocular source component: '+id);return value};
  const sclera=source.sclera[side].flatMap(id=>referencedVertices(requirePart(id))),fit=sphereFit(sclera),irisCenter=surfaceCentroid(source.iris[side].map(requirePart)),forward=unit(sub(irisCenter,fit.center)),right=unit(cross([0,1,0],forward)),up=unit(cross(forward,right));
  check(dot(forward,[0,0,1])>.5,'Source iris direction is outside admitted forward frame');
  const ids=roles.flatMap(role=>source[role][side]),selected=ids.map(requirePart);let host=null,skin=null;
  for(const {mesh,part} of selected){check(!part.componentAttachments?.length,'Ocular source has unresolved component attachments');for(let v=part.firstVertex;v<part.firstVertex+part.vertexCount;v++){const joint=mesh.joints[0][v*4];check(mesh.weights[0][v*4]===1&&mesh.weights[0][v*4+1]===0&&mesh.weights[0][v*4+2]===0&&mesh.weights[0][v*4+3]===0,'Ocular gaze requires rigid source components');if(host===null){host=joint;skin=mesh.skin}check(joint===host&&mesh.skin===skin,'Ocular components do not share a rigid head frame')}}
  return {fit,forward,right,up,sourceIds:ids,hostJoint:host,skin,irisCenter,sourceScleraIds:source.sclera[side],sourceIrisIds:source.iris[side]};
}
function receiptFrame(frame){return {center_registered_m:frame.fit.center,radius_fit_m:frame.fit.radius,sclera_fit_rms_m:frame.fit.rms,sclera_fit_maximum_m:frame.fit.maximum,referenced_sclera_vertices:frame.fit.vertices,source_sclera_ids:frame.sourceScleraIds,source_iris_ids:frame.sourceIrisIds,forward:frame.forward,right:frame.right,up:frame.up,host_joint:frame.hostJoint,skin:frame.skin,pivot_method:'CENTERED_SPHERE_LEAST_SQUARES_ON_REFERENCED_REGISTERED_SCLERA_VERTICES',direction_method:'REGISTERED_SCLERA_CENTER_TO_IRIS_SURFACE_AREA_CENTROID',fit_acceptance:'GEOMETRIC_PIVOT_ONLY; EXTERIOR_ORBIT_REGISTRATION_UNQUALIFIED'};}
export function ocularGazeCapabilities(binding){return (binding.receipt.actors||[binding.receipt]).map(actor=>({actorIndex:actor.actorIndex,dataset:actor.dataset,eyes:Object.fromEntries(['L','R'].map(side=>[side,receiptFrame(eyeFrame(binding,actor,side))])),status:'SOURCE_COMPONENT_RIGID_GAZE',eyelid_contact:'NOT_SIMULATED',optic_nerve_and_muscle_response:'NOT_SIMULATED',orbital_fit:'UNQUALIFIED'}))}

/** Re-evaluate from the immutable, freshly bound baseline on every change.
 * Filters never enter pivot estimation. Shape and relative distances of all
 * selected globe components are conserved, including their original defects.
 */
export function withAnatomicalGaze(binding,actorControls={}){
  check(!binding.receipt.ocular_gaze,'Reapply eye gaze from the unchanged base binding');
  const actors=binding.receipt.actors||[binding.receipt],known=new Map(actors.map(actor=>[String(actor.actorIndex),actor]));
  check(actorControls&&typeof actorControls==='object'&&!Array.isArray(actorControls)&&Object.keys(actorControls).every(key=>known.has(key)),'Unknown gaze actor');
  const transforms=new Map(),eyes=[];
  for(const [index,controls] of Object.entries(actorControls)){const actor=known.get(index);check(controls&&typeof controls==='object'&&!Array.isArray(controls)&&Object.keys(controls).every(key=>OCULAR_GAZE_KEYS.includes(key)),'Invalid eye-gaze controls');for(const [side,value] of Object.entries(validateOcularGaze(controls))){const frame=eyeFrame(binding,actor,side),yaw=value.yawDeg*Math.PI/180,pitch=value.pitchDeg*Math.PI/180,turn=v=>rotate(rotate(v,frame.right,-pitch),frame.up,yaw);for(const id of frame.sourceIds)transforms.set(index+':'+id,{frame,turn});eyes.push({actorIndex:actor.actorIndex,dataset:actor.dataset,side,...value,...receiptFrame(frame),source_ids:frame.sourceIds,rotation_order:'pitch about source-eye right, then yaw about source-eye up',positive_direction:'yaw toward anatomical left; pitch upward'})}}
  if(!eyes.length)return binding;
  const meshes=binding.meshes.map(mesh=>{const selected=mesh.parts.filter(p=>transforms.has(mesh.actorIndex+':'+p.id));if(!selected.length)return mesh;const position=new Float32Array(mesh.position),normals=new Float32Array(mesh.normals);for(const part of selected){const {frame,turn}=transforms.get(mesh.actorIndex+':'+part.id);for(let v=part.firstVertex;v<part.firstVertex+part.vertexCount;v++){const q=turn(sub(Array.from(mesh.position.subarray(v*3,v*3+3)),frame.fit.center));position.set(q.map((x,i)=>x+frame.fit.center[i]),v*3);normals.set(turn(Array.from(mesh.normals.subarray(v*3,v*3+3))),v*3)}}return {...mesh,position,normals}});
  return {...binding,meshes,layers:meshes,receipt:{...binding.receipt,ocular_gaze:{schema:'oneirifact.source-ocular-gaze/v1',eyes,source_geometry_indices_weights:'UNCHANGED_INPUTS',registered_display:'RIGID_PER_EYE_ROTATION_ABOUT_MEASURED_SCLERA_CENTER',pose_transport:'EXISTING_RIGID_HEAD_PALETTE_AFTER_GAZE',orbital_registration:'UNQUALIFIED',globe_deformation:'NONE',ocular_soft_tissue_response:'NOT_SIMULATED',optics:'NOT_SIMULATED'}}};
}
