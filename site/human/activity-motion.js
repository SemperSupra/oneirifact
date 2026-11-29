/* Original morphology-aware kinematic studies. These are editable generated
 * clips, not motion capture, contact response, swimming dynamics or coaching.
 * The source GLB, full weights, inverse binds and authored clips are immutable.
 */
import {multiply,trs,quaternionMultiply as qm,slerp} from '../motion/motion-runtime.js';
import {inverseMatrix} from '../motion/anatomy-motion.js';
import {secondaryMotionIntent} from './secondary-motion.js';

const check=(ok,message)=>{if(!ok)throw Error(message)},finite=(v,a,b)=>typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b;
const add=(a,b)=>a.map((x,i)=>x+b[i]),sub=(a,b)=>a.map((x,i)=>x-b[i]),mul=(a,s)=>a.map(x=>x*s),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),length=a=>Math.hypot(...a),unit=a=>{const n=length(a);check(n>1e-9,'Degenerate activity frame');return mul(a,1/n)},cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],mix=(a,b,t)=>a.map((x,i)=>x+(b[i]-x)*t),clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const qi=q=>[-q[0],-q[1],-q[2],q[3]],qn=q=>mul(q,1/length(q)),identity=[0,0,0,1],axis=(a,t)=>[...mul(unit(a),Math.sin(t/2)),Math.cos(t/2)],rx=t=>axis([1,0,0],t),ry=t=>axis([0,1,0],t),rz=t=>axis([0,0,1],t);
const rotate=(q,v)=>{const a=qm(qm(q,[...v,0]),qi(q));return a.slice(0,3)},origin=m=>Array.from(m.subarray(12,15));
const smooth=x=>{x=clamp(x,0,1);return x*x*(3-2*x)},window=(x,a,b)=>smooth((x-a)/(b-a)),pulse=(x,a,b,c)=>window(x,a,b)*(1-window(x,b,c));
function matrixQ(m){const a=m[0],b=m[5],c=m[10],t=a+b+c;let q;if(t>0){const s=2*Math.sqrt(1+t);q=[(m[6]-m[9])/s,(m[8]-m[2])/s,(m[1]-m[4])/s,s/4]}else if(a>b&&a>c){const s=2*Math.sqrt(1+a-b-c);q=[s/4,(m[4]+m[1])/s,(m[8]+m[2])/s,(m[6]-m[9])/s]}else if(b>c){const s=2*Math.sqrt(1+b-a-c);q=[(m[4]+m[1])/s,s/4,(m[9]+m[6])/s,(m[8]-m[2])/s]}else{const s=2*Math.sqrt(1+c-a-b);q=[(m[8]+m[2])/s,(m[9]+m[6])/s,s/4,(m[1]-m[4])/s]}return qn(q)}
function between(a,b){a=unit(a);b=unit(b);const d=dot(a,b);if(d<-.999999){const c=cross(a,Math.abs(a[0])<.8?[1,0,0]:[0,1,0]);return axis(c,Math.PI)}return qn([...cross(a,b),1+d])}
function frame(forward,normal){const f=unit(forward),n=unit(sub(normal,mul(f,dot(normal,f)))),u=unit(cross(f,n));return new Float64Array([...u,0,...f,0,...n,0,0,0,0,1])}
function frameRotation(fromForward,fromNormal,toForward,toNormal){const from=frame(fromForward,fromNormal),to=frame(toForward,toNormal);return matrixQ(multiply(to,inverseMatrix(from)))}
function periodic(points,u){u=((u%1)+1)%1;for(let i=0;i<points.length-1;i++){const [a,p]=points[i],[b,q]=points[i+1];if(u<=b)return mix(p,q,smooth((u-a)/(b-a)))}return points.at(-1)[1].slice()}

const activity=(id,label,group,participants,duration,technique,contactIntent)=>Object.freeze({id,label,group,participants,duration,duration_s:duration,technique,contactIntent});
export const ACTIVITY_CATALOG=Object.freeze([
 activity('pushup-palms','Push-up · palms down','Support',1,4,'Flat palms, extended fingers, elbows behind the wrists and forefoot/toe support.','PALM_AND_TOE_SUPPORT'),
 activity('pushup-fists','Push-up · fists','Support',1,4,'Closed fingers, neutral wrist and metacarpal knuckle support.','KNUCKLE_AND_TOE_SUPPORT'),
 activity('pushup-fingertips','Push-up · fingertips','Support',1,4,'Raised palm with individually flexed fingers; contact capacity is not inferred.','FINGERTIP_AND_TOE_SUPPORT'),
 activity('swim-front-crawl','Swimming · front crawl','Swimming',1,4,'Alternating reach, bent-elbow catch/pull, complete finish, high-elbow recovery and body roll.','WATER_SURFACE_REFERENCE_ONLY'),
 activity('swim-backstroke','Swimming · backstroke','Swimming',1,4,'Supine alternating arms, straight overhead recovery, bent-elbow underwater catch and pull.','WATER_SURFACE_REFERENCE_ONLY'),
 activity('swim-breaststroke','Swimming · breaststroke','Swimming',1,4,'Simultaneous outward catch, inward forearm closure, forward recovery and glide; separate whip-kick timing.','WATER_SURFACE_REFERENCE_ONLY'),
 activity('swim-butterfly','Swimming · butterfly','Swimming',1,4,'Simultaneous catch and pull, wide recovery and two dolphin kicks per arm cycle.','WATER_SURFACE_REFERENCE_ONLY'),
 activity('swim-sidestroke','Swimming · sidestroke','Swimming',1,4,'Side-lying asymmetric leading/trailing arms and scissor-kick/glide sequence.','WATER_SURFACE_REFERENCE_ONLY'),
 activity('gait-walk','Walking · coordinated whole body','Locomotion',1,4,'In-place alternating steps with pelvis, spine, arms, head and subtle breathing. Travel along a path is a separate compositional operator.','FOOT_SUPPORT_INTENT'),
 activity('gait-jog','Jogging · coordinated whole body','Locomotion',1,3,'In-place short flight/stance cycles, reciprocal elbows, shoulder response and gaze stabilization.','FOOT_SUPPORT_INTENT'),
 activity('gait-run','Running · coordinated whole body','Locomotion',1,3,'In-place longer strides, pronounced arm drive, head stabilization and chest excursion.','FOOT_SUPPORT_INTENT'),
 activity('shower-face','Shower · face washing','Hygiene',1,4,'Both hands approach the face from the anterior with a positive skin-clearance target.','FACE_WASH_INTENT'),
 activity('shower-scalp','Shower · scalp massage','Hygiene',1,4,'Both hands approach the upper scalp from above and in front, with gentle finger articulation.','SCALP_MASSAGE_INTENT'),
 activity('shower-upper','Shower · upper-body wash','Hygiene',1,4,'Hands sweep the upper chest and shoulders from in front; no through-torso reach.','UPPER_BODY_WASH_INTENT'),
 activity('shower-lower','Shower · lower-body wash','Hygiene',1,4,'Hip and spine bend with hands traveling in front of the thighs; reach remains kinematic.','LOWER_BODY_WASH_INTENT'),
 activity('shower-sequence','Shower · complete wash sequence','Hygiene',1,8,'Composed scalp, face, upper-body and lower-body gestures with explicit phase and continuous breathing.','COMPOSED_WASH_INTENT'),
 activity('partner-handshake','Partners · handshake','Partners',2,5,'Approach, right-hand meet, small shared shake, release; independent source bodies.','HAND_TO_HAND'),
 activity('partner-high-five','Partners · high five','Partners',2,5,'Raised right palms meet face-to-face and withdraw.','PALM_TO_PALM'),
 activity('partner-counterbalance','Partners · counterbalance squat','Partners',2,5,'Both hands meet through a synchronized shallow squat with independent limb lengths.','TWO_HAND_SUPPORT_INTENT'),
 activity('partner-mirror-dance','Partners · mirrored arm study','Partners',2,6,'Separated partners mirror arm arcs, shallow bends and lateral translations; footfalls are not modeled.','NO_BODY_CONTACT'),
 activity('partner-passing','Partners · corridor translation study','Partners',2,6,'Opposing root translations with lateral clearance, then return; walking footfalls are not modeled.','NO_BODY_CONTACT')
]);
export const ACTIVITY_SOURCES=Object.freeze([
 {url:'https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-freestyle',scope:'Freestyle catch, recovery, roll and breath timing; qualitative reference, no copied trajectories.'},
 {url:'https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-backstroke',scope:'Straight recovery, shoulder-width entry and bent-arm pull.'},
 {url:'https://www.usms.org/fitness-and-training/guides/breaststroke/pull',scope:'Outward catch, inward closure and forward recovery.'},
 {url:'https://www.usms.org/fitness-and-training/articles-and-videos/articles/how-to-swim-butterfly',scope:'Shoulder-width entry, simultaneous pull/recovery, entry/exit kicks.'},
 {url:'https://www.netc.navy.mil/Portals/46/NETC/manual/P1552-16.pdf?ver=RzDF03PvBn4gFo7_2E9E6Q%3D%3D',scope:'U.S. Navy instructor manual, Chapter 8: sidestroke leading/trailing arm and scissor kick; not safety qualification.'}
]);
const rigs=new WeakMap();
function actorRig(model,index){
 let cache=rigs.get(model);if(!cache){cache=new Map();rigs.set(model,cache)}if(cache.has(index))return cache.get(index);
 const skin=model.skins[index];check(skin,'Missing activity actor');const byName=new Map(),restWorld=new Map();
 skin.joints.forEach((node,j)=>{const name=model.doc.nodes[node].name?.split('__').at(-1);check(name&&!byName.has(name),'Ambiguous activity joint identity');byName.set(name,node);restWorld.set(node,inverseMatrix(skin.inverseBind.subarray(j*16,j*16+16)))});
 const n=name=>{check(byName.has(name),'Missing activity joint '+name);return byName.get(name)},p=name=>origin(restWorld.get(n(name))),q=name=>matrixQ(restWorld.get(n(name)));
 check(skin.joints.length===163&&!model.parents.has(n('root')),'Activities require an independent 163-joint source actor');
 const meshes=model.meshes.filter(m=>m.skin===index);check(meshes.length>=1,'Missing actor skin');let lo=Infinity,hi=-Infinity;for(const m of meshes)for(let i=1;i<m.position.length;i+=3){lo=Math.min(lo,m.position[i]);hi=Math.max(hi,m.position[i])}const height=hi-lo;
 check(finite(height,.25,3),'Unsupported actor stature');const hands={},feet={};
 for(const [side,sign]of [['L',1],['R',-1]]){const wrist=p('wrist.'+side),f=sub(p('finger3-1.'+side),wrist),across=sub(p('finger2-1.'+side),p('finger5-1.'+side)),normal=mul(unit(cross(f,across)),sign);hands[side]={forward:unit(f),normal,wrist,palmOffset:add(mul(f,.62),mul(normal,.004)),length:length(f)};feet[side]={ankle:p('foot.'+side),toe:p('toe2-1.'+side)}}
 const regions={};for(const side of ['L','R']){const names=new Set(skin.joints.map((node,j)=>({name:model.doc.nodes[node].name.split('__').at(-1),j})).filter(x=>(x.name==='wrist.'+side||/^(finger|metacarpal)/.test(x.name)&&x.name.endsWith('.'+side))).map(x=>x.j));regions[side]=meshes.map(mesh=>({mesh,ids:Array.from({length:mesh.count},(_,i)=>i).filter(i=>{let w=0;for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++)if(names.has(mesh.joints[set][i*4+k]))w+=mesh.weights[set][i*4+k];return w>.5})}))}const armLengths=Object.fromEntries(['L','R'].map(side=>[side,length(sub(p('lowerarm01.'+side),p('upperarm01.'+side)))+length(sub(p('wrist.'+side),p('lowerarm01.'+side)))]));const value={index,skin,byName,restWorld,n,p,q,height,hands,feet,regions,armLengths,root:p('root')};cache.set(index,value);return value;
}
function poseBuilder(model,rig){
 const values=model.rest.map(r=>({translation:Array.from(r.translation),rotation:Array.from(r.rotation),scale:Array.from(r.scale),matrix:r.matrix}));let worlds=[];
 const fk=()=>{worlds=[];const visit=n=>{if(worlds[n])return worlds[n];const r=values[n],local=r.matrix?new Float64Array(r.matrix):trs(r.translation,r.rotation,r.scale);return worlds[n]=model.parents.has(n)?multiply(visit(model.parents.get(n)),local):local};rig.skin.joints.forEach(visit);return worlds};
 const children=new Map();for(const [child,parent]of model.parents){if(!children.has(parent))children.set(parent,[]);children.get(parent).push(child)}const refresh=node=>{const r=values[node],local=r.matrix?new Float64Array(r.matrix):trs(r.translation,r.rotation,r.scale);worlds[node]=model.parents.has(node)?multiply(worlds[model.parents.get(node)],local):local;for(const child of children.get(node)||[])refresh(child)};const position=name=>origin(worlds[rig.n(name)]),rotation=name=>matrixQ(worlds[rig.n(name)]);
 const setWorld=(name,w)=>{const node=rig.n(name),parent=model.parents.get(node);values[node].rotation=qn(parent===undefined?w:qm(qi(matrixQ(worlds[parent])),w));refresh(node)};
 const root=(p,q)=>{const node=rig.n('root');values[node].translation=p;values[node].rotation=qm(q,rig.q('root'));fk()};
 const aim=(name,end,target)=>{const delta=between(sub(position(end),position(name)),sub(target,position(name)));setWorld(name,qm(delta,rotation(name)))};
 function limb(part,side,target,pole){const a=(part==='arm'?'upperarm01.':'upperleg01.')+side,b=(part==='arm'?'lowerarm01.':'lowerleg01.')+side,c=(part==='arm'?'wrist.':'foot.')+side,A=position(a),B=position(b),C=position(c),l1=length(sub(B,A)),l2=length(sub(C,B)),delta=sub(target,A),distance=length(delta),d=clamp(distance,Math.abs(l1-l2)+1e-5,l1+l2-1e-5),axis=unit(delta),poleAxis=sub(sub(pole,A),mul(axis,dot(sub(pole,A),axis))),perp=length(poleAxis)>1e-8?unit(poleAxis):unit(cross(axis,Math.abs(axis[0])<.9?[1,0,0]:[0,1,0])),along=(l1*l1-l2*l2+d*d)/(2*d),elbow=add(add(A,mul(axis,along)),mul(perp,Math.sqrt(Math.max(0,l1*l1-along*along))));const endpoint=add(A,mul(axis,d)),sourceUpper=sub(rig.p(b),rig.p(a)),sourceLower=sub(rig.p(c),rig.p(b)),rawSourceNormal=cross(sourceUpper,sourceLower),sourceNormal=length(rawSourceNormal)>1e-7?unit(rawSourceNormal):unit(cross(sourceUpper,[1,0,0])),targetNormal=unit(cross(sub(elbow,A),sub(endpoint,elbow)));setWorld(a,qm(frameRotation(sourceUpper,sourceNormal,sub(elbow,A),targetNormal),rig.q(a)));setWorld(b,qm(frameRotation(sourceLower,sourceNormal,sub(endpoint,elbow),targetNormal),rig.q(b)));return {target,actual:position(c),unreachable:Math.abs(distance-d)>1e-4,residual:length(sub(position(c),target)),joint:b,pole};}
 function hand(side,forward,normal,{forearmTwistShare=0}={}){
  const h=rig.hands[side],delta=frameRotation(h.forward,h.normal,forward,normal),desired=qm(delta,rig.q('wrist.'+side));
  if(forearmTwistShare>0){
   // Wrist twist is not a single-point hinge. Split axial rotation into the
   // distal forearm while preserving the exact requested world palm frame.
   // This is a kinematic skinning improvement, NOT soft-tissue mechanics.
   const forearm='lowerarm01.'+side,wrist='wrist.'+side;
   const axisWorld=unit(sub(position(wrist),position(forearm)));
   let difference=qn(qm(desired,qi(rotation(wrist))));
   if(difference[3]<0)difference=mul(difference,-1);
   const axial=dot(difference.slice(0,3),axisWorld),projected=[...mul(axisWorld,axial),difference[3]];
   if(length(projected)>1e-6){
    const half=slerp(identity,qn(projected),forearmTwistShare);
    const before=position(wrist);
    setWorld(forearm,qm(half,rotation(forearm)));
    // An axial rotation should not translate the wrist endpoint; refuse a
    // geometry-dependent proxy rather than silently changing support contact.
    check(length(sub(before,position(wrist)))<.0001,'Forearm twist displaced wrist support target');
   }
  }
  setWorld('wrist.'+side,desired);
  return {normal:rotate(delta,h.normal),forward:rotate(delta,h.forward),sourceNormal:h.normal,sourceForward:h.forward};
 }
 const localOffset=(name,worldAxis,degrees)=>{const j=rig.n(name),rest=rig.restWorld.get(j),a=[0,1,2].map(c=>dot(Array.from(rest.subarray(c*4,c*4+3)),worldAxis));values[j].rotation=qm(model.rest[j].rotation,axis(a,degrees*Math.PI/180));refresh(j)};
 function fingers(side,kind){
   if(kind==='open'){for(let f=1;f<=5;f++)for(let s=1;s<=3;s++){const node=rig.n(`finger${f}-${s}.${side}`);values[node].rotation=Array.from(model.rest[node].rotation)}fk();return}
   // Source local X is not a reliable flexion axis. Construct each phalanx
   // in the anatomical palmar frame; the thumb opposes across the fingers.
   const delta=qm(rotation('wrist.'+side),qi(rig.q('wrist.'+side))),F=rotate(delta,rig.hands[side].forward),N=rotate(delta,rig.hands[side].normal),R=mul(cross(N,F),side==='L'?1:-1);
   for(let f=1;f<=5;f++)for(let s=1;s<=3;s++){
     const name=`finger${f}-${s}.${side}`,rest=rig.restWorld.get(rig.n(name)),from=s<3?sub(rig.p(`finger${f}-${s+1}.${side}`),rig.p(name)):Array.from(rest.subarray(4,7));let to,normal;
     if(f===1&&kind==='fist'){const coefficients=[[1,1.6,-.05],[.8,1.3,-.10],[.3,.3,-.9]][s-1];to=unit(add(add(mul(F,coefficients[0]),mul(N,coefficients[1])),mul(R,coefficients[2])));normal=N}
     else {const gentle=kind==='wash'||kind==='relaxed',theta=(kind==='fist'?[70,145,205]:gentle?[12,20,14]:[20,35,20])[s-1]*Math.PI/180,spread=f===1?(kind==='wash'?.85:kind==='relaxed'?.68:.5):(3-f)*(gentle?.065:.045),base=unit(add(F,mul(R,spread)));to=add(mul(base,Math.cos(theta)),mul(N,Math.sin(theta)));normal=sub(mul(N,Math.cos(theta)),mul(base,Math.sin(theta)))}
     setWorld(name,qm(frameRotation(from,rig.hands[side].normal,to,normal),rig.q(name)));
   }
 }
 fk();return {values,fk,position,rotation,setWorld,root,limb,hand,localOffset,fingers,get worlds(){return worlds}};
}

function regionFloor(rig,b,side){const matrices=rig.skin.joints.map((node,j)=>multiply(b.worlds[node],rig.skin.inverseBind.subarray(j*16,j*16+16)));let minimum=Infinity;for(const {mesh,ids}of rig.regions[side])for(const i of ids){const x=mesh.position[3*i],y=mesh.position[3*i+1],z=mesh.position[3*i+2];let value=0;for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const at=4*i+k,w=mesh.weights[set][at],m=matrices[mesh.joints[set][at]];if(w)value+=w*(m[1]*x+m[5]*y+m[9]*z+m[13])}minimum=Math.min(minimum,value)}return minimum}
function handExtent(rig,b,side,direction){const matrices=rig.skin.joints.map((node,j)=>multiply(b.worlds[node],rig.skin.inverseBind.subarray(j*16,j*16+16)));let maximum=-Infinity;for(const {mesh,ids}of rig.regions[side])for(const i of ids){const p=Array.from(mesh.position.subarray(3*i,3*i+3)),value=[0,0,0];for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const at=4*i+k,w=mesh.weights[set][at],m=matrices[mesh.joints[set][at]];if(w)for(let r=0;r<3;r++)value[r]+=w*(m[r]*p[0]+m[r+4]*p[1]+m[r+8]*p[2]+m[r+12])}maximum=Math.max(maximum,dot(value,direction))}return maximum}
function flattenFingers(rig,b,side,forward,normal){const sign=side==='L'?1:-1;for(let f=1;f<=5;f++)for(let seg=1;seg<=3;seg++){const name=`finger${f}-${seg}.${side}`,rest=rig.restWorld.get(rig.n(name)),from=seg<3?sub(rig.p(`finger${f}-${seg+1}.${side}`),rig.p(name)):Array.from(rest.subarray(4,7)),spread=f===1?-.6*sign:(f-3)*.05*sign,to=unit(add(forward,[spread,0,0]));b.setWorld(name,qm(frameRotation(from,rig.hands[side].normal,to,normal),rig.q(name)))}}
function actorSample(model,rig,def,u,role,partner,settings={}){
 const b=poseBuilder(model,rig),h=rig.height,phase=((u%1)+1)%1,cycle=2*Math.PI*phase,contacts=[],limits=[],hands={},limbs=[];let bodyQ=identity,root=rig.root.slice(),water=null;
 const secondary=secondaryMotionIntent({family:def.group,normalizedTime:phase,duration_s:settings.duration_s??def.duration,control:def.group==='Support'?.35:0});
 // Evaluate skeletal secondary channels BEFORE world-space contact IK so subsequent
 // palm, finger, toe and partner constraints are solved in the final parent frame.
 // This is a deterministic kinematic order repair, not a deformable tissue solver.
 for(const correction of secondary.channels)if(rig.byName.has(correction.node))b.localOffset(correction.node,correction.axis,correction.angle_deg);
 const transform=p=>add(root,rotate(bodyQ,sub(p,rig.root))),wp=(x,y,z)=>add(root,rotate(bodyQ,[x*h,y*h,z*h]));
 const arm=(side,target,pole,forward,normal,kind='open')=>{limbs.push({part:'arm',side,...b.limb('arm',side,target,pole)});if(def.group==='Swimming'){const delta=qm(b.rotation('lowerarm01.'+side),qi(rig.q('lowerarm01.'+side))),neutralForward=rotate(delta,rig.hands[side].forward),neutralNormal=rotate(delta,rig.hands[side].normal);forward=unit(mix(neutralForward,unit(forward),.20));normal=unit(mix(neutralNormal,unit(normal),.25))}else if(def.group==='Partners'){const forearm=unit(sub(b.position('wrist.'+side),b.position('lowerarm01.'+side))),requested=unit(forward),cos=clamp(dot(forearm,requested),-1,1),maximum=.95;if(cos<Math.cos(maximum)){const perpendicular=sub(requested,mul(forearm,cos)),fallback=rotate(bodyQ,[side==='L'?1:-1,0,0]),bounded=add(mul(forearm,Math.cos(maximum)),mul(unit(length(perpendicular)>1e-8?perpendicular:cross(forearm,fallback)),Math.sin(maximum))),adjust=between(requested,bounded);forward=bounded;normal=rotate(adjust,normal)}}hands[side]=b.hand(side,forward,normal,{forearmTwistShare:def.group==='Support'?settings.forearmTwistShare:0});b.fingers(side,kind)};
 const leg=(side,target,pole)=>limbs.push({part:'leg',side,...b.limb('leg',side,target,pole)});
 if(def.group==='Support'){
   const incline=(2+11*(.5+.5*Math.cos(cycle)))*Math.PI/180;bodyQ=rx(Math.PI/2-incline);
   const footQ=rx(68*Math.PI/180),meanAnkle=mul(add(rig.feet.L.ankle,rig.feet.R.ankle),.5),toeOffset=rotate(footQ,sub(rig.feet.L.toe,rig.feet.L.ankle)),ankleHeight=.018*h-toeOffset[1];root=sub([0,ankleHeight,-.46*h],rotate(bodyQ,sub(meanAnkle,rig.root)));b.root(root,bodyQ);
   const grip=def.id==='pushup-fists'?'fist':def.id==='pushup-fingertips'?'tips':'open';
   for(const [side,sign]of [['L',1],['R',-1]]){
     const normal=grip==='fist'?[-sign,0,0]:grip==='tips'?[0,-.848,-.53]:[0,-1,0],forward=grip==='fist'?[0,-1,0]:grip==='tips'?[0,-.53,.848]:[0,0,1];const palmTarget=[sign*.125*h,.010*h,.25*h],handQ=frameRotation(rig.hands[side].forward,rig.hands[side].normal,forward,normal),offset=rotate(handQ,rig.hands[side].palmOffset);let wristTarget=sub(palmTarget,offset);
     if(grip==='fist')wristTarget=[palmTarget[0],.070*h,palmTarget[2]-.015*h];if(grip==='tips')wristTarget=[palmTarget[0],.058*h,palmTarget[2]-.018*h];
     const pole=[sign*settings.supportElbowPole.lateral*h,settings.supportElbowPole.vertical*h,settings.supportElbowPole.anterior*h];arm(side,wristTarget,pole,forward,normal,grip);if(grip==='open')flattenFingers(rig,b,side,forward,normal);for(let fit=0;fit<2;fit++){const dy=.002*h-regionFloor(rig,b,side);wristTarget[1]+=dy;limbs.push({part:'arm',side,...b.limb('arm',side,wristTarget,pole)});b.hand(side,forward,normal,{forearmTwistShare:settings.forearmTwistShare});b.fingers(side,grip);if(grip==='open')flattenFingers(rig,b,side,forward,normal)}
     b.setWorld('foot.'+side,qm(footQ,rig.q('foot.'+side)));
     for(let t=1;t<=5;t++)b.setWorld(`toe${t}-1.${side}`,rig.q(`toe${t}-1.${side}`));
     contacts.push({actorIndex:rig.index,region:grip==='fist'?'knuckles':grip==='tips'?'fingertips':'palm',side,target:palmTarget,normal:[0,-1,0],palmNormal:normal,kind:'SUPPORT_INTENT'},{actorIndex:rig.index,region:'toe-pad',side,target:b.position('toe2-1.'+side),normal:[0,-1,0],kind:'SUPPORT_INTENT'});
   }
   limits.push('Support is kinematic intent; source-skin penetration, fingertip load and wrist limits require independent evaluation.');
 }else if(def.group==='Swimming'){
   const back=def.id==='swim-backstroke',sideways=def.id==='swim-sidestroke',roll=(def.id==='swim-front-crawl'||back)?(back?-1:1)*.22*Math.sin(cycle):0,pitch=Math.PI/2+(def.id==='swim-butterfly'?.025*Math.sin(2*cycle):0);
   bodyQ=qm(rx(pitch),ry(sideways?Math.PI/2:back?Math.PI+roll:roll));root=[0,.65*h,0];water=.65*h;b.root(root,bodyQ);
   for(const [side,sign]of [['L',1],['R',-1]]){
     const alternating=def.id==='swim-front-crawl'||back,p=(phase+(alternating&&side==='R'?.5:0))%1;let path,polePath;
     // Body-local coordinates: +Y is toward the head, +Z is the chest side.
     if(def.id==='swim-front-crawl'){
       path=[[0,[.13,.53,.04]],[.12,[.15,.54,.10]],[.32,[.17,.28,.24]],[.52,[.15,-.005,.14]],[.64,[.17,-.005,.02]],[.79,[.25,.20,-.10]],[.92,[.16,.47,-.06]],[1,[.13,.53,.04]]];
       polePath=[[0,[.27,.39,.00]],[.32,[.31,.30,.04]],[.64,[.27,.05,-.02]],[.79,[.31,.36,-.23]],[1,[.27,.39,.00]]];
     }else if(back){
       path=[[0,[.13,.53,-.02]],[.17,[.20,.49,-.11]],[.37,[.20,.25,-.18]],[.58,[.15,-.005,-.02]],[.76,[.13,.24,.33]],[.89,[.13,.45,.26]],[1,[.13,.53,-.02]]];
       polePath=[[0,[.23,.38,.03]],[.37,[.31,.25,-.08]],[.58,[.27,.03,-.03]],[.76,[.15,.26,.37]],[1,[.23,.38,.03]]];
     }else if(def.id==='swim-breaststroke'){
       path=[[0,[.075,.56,.02]],[.15,[.18,.51,.05]],[.31,[.27,.38,.11]],[.46,[.13,.23,.23]],[.58,[.075,.33,.23]],[.65,[.075,.45,.20]],[.80,[.075,.56,.02]],[1,[.075,.56,.02]]];
       polePath=[[0,[.22,.41,.04]],[.31,[.31,.38,.02]],[.58,[.23,.24,.01]],[1,[.22,.41,.04]]];
     }else if(def.id==='swim-butterfly'){
       path=[[0,[.13,.53,.04]],[.16,[.20,.48,.12]],[.34,[.18,.25,.25]],[.55,[.15,-.005,.08]],[.70,[.30,.15,-.10]],[.87,[.26,.42,-.10]],[1,[.13,.53,.04]]];
       polePath=[[0,[.28,.41,.01]],[.34,[.32,.30,.05]],[.55,[.27,.03,.00]],[.75,[.35,.26,-.10]],[1,[.28,.41,.01]]];
     }else{
       path=side==='L'?[[0,[.13,.56,.02]],[.22,[.22,.40,.22]],[.45,[.20,.20,.23]],[.60,[.18,.35,.25]],[.75,[.13,.56,.02]],[1,[.13,.56,.02]]]:[[0,[.18,-.005,.08]],[.28,[.14,.24,.20]],[.48,[.11,.25,.22]],[.7,[.18,-.005,.08]],[1,[.18,-.005,.08]]];
       polePath=[[0,[.27,.25,.02]],[.5,[.29,.31,.05]],[1,[.27,.25,.02]]];
     }
     const local=periodic(path,p);local[0]*=sign;const localPole=periodic(polePath,p);localPole[0]=(def.id==='swim-breaststroke'?.20+.30*(1-window(p,.40,.58)*(1-window(p,.65,.80))):Math.max(.50,localPole[0]))*sign;const shoulder=b.position('upperarm01.'+side),reference=[.11*sign,.27,.04],reach=rig.armLengths[side]/.30,offset=mul(sub(local,reference),reach),straight=(back?1-window(p,.05,.18)+window(p,.58,.70):def.id==='swim-butterfly'?1-window(p,.04,.18)+window(p,.55,.69):0),desired=mix(offset,mul(unit(offset),.99*rig.armLengths[side]),clamp(straight,0,1)),target=add(shoulder,rotate(bodyQ,desired)),pole=add(shoulder,rotate(bodyQ,mul(sub(localPole,reference),reach)));
     const power=window(p,.12,.27)*(1-window(p,def.id==='swim-breaststroke'?.43:.55,def.id==='swim-breaststroke'?.66:.76)),powerQ=rx(1.99*power),recoveryQ=frameRotation([0,1,0],[0,0,1],unit(desired),back?[sign,0,0]:[0,0,1]),handQ=qm(bodyQ,slerp(powerQ,recoveryQ,clamp(straight,0,1))),direction=rotate(handQ,[0,1,0]),normal=rotate(handQ,[0,0,1]);arm(side,target,pole,direction,normal);
     if(def.id==='swim-breaststroke'){let fitted=target;const inward=[-sign,0,0];for(let fit=0;fit<2;fit++){const excess=handExtent(rig,b,side,inward)+.0008*h;if(excess<=0)break;fitted=sub(fitted,mul(inward,excess));arm(side,fitted,pole,direction,normal)}}
     let hip=0,knee=0,abduct=0;
     if(def.id==='swim-breaststroke'){const k=pulse(phase,.28,.46,.72);hip=18*k;knee=72*k;abduct=22*k}
     else if(sideways){const k=Math.sin(cycle);hip=sign*23*k;knee=side==='R'?36*Math.max(0,k):14*Math.max(0,-k)}
     else{hip=(def.id==='swim-butterfly'?8*Math.sin(2*cycle):sign*7*Math.sin(3*cycle));knee=Math.max(0,-hip)*1.4}
     b.localOffset('upperleg01.'+side,[1,0,0],hip);if(abduct){const name='upperleg01.'+side;b.setWorld(name,qm(axis(rotate(bodyQ,[0,0,1]),sign*abduct*Math.PI/180),b.rotation(name)))}b.localOffset('lowerleg01.'+side,[1,0,0],knee);b.localOffset('foot.'+side,[1,0,0],def.id==='swim-breaststroke'?15-35*pulse(phase,.28,.46,.72):15);if(abduct)b.setWorld('foot.'+side,qm(axis(rotate(bodyQ,[0,1,0]),sign*abduct*Math.PI/180),b.rotation('foot.'+side)));
   }
   const breathe=def.id==='swim-front-crawl'?pulse(phase,.55,.73,.94)*35:def.id==='swim-breaststroke'?pulse(phase,.24,.46,.65)*-15:def.id==='swim-butterfly'?pulse(phase,.35,.56,.72)*-12:0;
   b.localOffset('head',def.id==='swim-front-crawl'?[0,1,0]:[1,0,0],breathe);
   limits.push('Water surface is a reference only; buoyancy, forces, breathing clearance and stroke efficiency are not simulated.');
 }else if(def.group==='Locomotion'){
   // Kinematically coupled treadmill gait. Global path travel, COM/force and
   // planted-foot contact remain separate unresolved constraints.
   const run=def.id==='gait-run',jog=def.id==='gait-jog',pace=run?1:jog?.68:.40;
   const stride=(run?.095:jog?.069:.046)*h,armSwing=(run?.15:jog?.11:.070)*h;
   const rise=(run?.013:jog?.009:.005)*h;
   root=[rig.root[0]+.004*h*Math.sin(cycle),rig.root[1]+rise*(1-Math.cos(2*cycle)),rig.root[2]+.006*h*Math.sin(cycle)];
   bodyQ=ry(.016*Math.sin(cycle));b.root(root,bodyQ);
   // Counter-rotating torso and head compensate pelvis yaw. Breathing is only
   // a small skeletal respiratory proxy, not diaphragm or organ inflation.
   const breath=Math.sin(cycle),counter=Math.sin(cycle+.45);
   for(const [bone,worldAxis,degree] of [['spine02',[0,0,1],.7*pace*counter],['spine04',[0,1,0],-1.7*pace*counter],['spine05',[1,0,0],.65*breath],['neck02',[0,1,0],.5*pace*counter],['head',[0,1,0],-1.1*pace*counter],['head',[1,0,0],.45*breath]])if(rig.byName.has(bone))b.localOffset(bone,worldAxis,degree);
   for(const [side,sign,phaseOffset] of [['L',1,0],['R',-1,Math.PI]]){
     const step=Math.sin(cycle+phaseOffset),swing=Math.max(0,step),rest=transform(rig.feet[side].ankle);
     const intended=[rest[0]+sign*.006*h,rig.feet[side].ankle[1]+swing*(run?.038:jog?.029:.018)*h,rest[2]+stride*Math.cos(cycle+phaseOffset)];
     const hip=b.position('upperleg01.'+side),knee=b.position('lowerleg01.'+side),ankle=b.position('foot.'+side);
     const lengthLimit=.985*(length(sub(hip,knee))+length(sub(knee,ankle)));
     const delta=sub(intended,hip),distance=length(delta),target=distance>lengthLimit?add(hip,mul(delta,lengthLimit/distance)):intended;
     leg(side,target,add(hip,rotate(bodyQ,[sign*.10*h,-.16*h,.17*h])));
     b.setWorld('foot.'+side,qm(bodyQ,rig.q('foot.'+side)));
     if(swing<.025)contacts.push({actorIndex:rig.index,side,region:'foot',target,kind:'FOOT_PLANT_INTENT',reaction_force:'NOT_SIMULATED'});
     const shoulder=b.position('upperarm01.'+side),handTarget=add(shoulder,rotate(bodyQ,[sign*.063*h,-Math.min(.78*rig.armLengths[side],.34*h),-sign*armSwing*step]));
     const elbowPole=add(shoulder,rotate(bodyQ,[sign*.21*h,-.13*h,.16*h]));
     // Lateral target places thumbs outside the pelvis/thigh envelope;
     // independent actual-surface crossing must still qualify the result.
     arm(side,handTarget,elbowPole,rotate(bodyQ,[0,-1,0]),rotate(bodyQ,[sign,0,0]),'relaxed');
   }
   limits.push('Authored whole-body gait is in place. No force-ground reaction, flight dynamics, path travel or continuously qualified thumb/pelvis separation.');
 }else if(def.group==='Hygiene'){
   // No posterior approach: +Z is the source body's anterior/chest side.
   // Each stage returns to a neutral arm target at its boundaries. The
   // composite reuses the same scalp/face/upper/lower primitives.
   const stages=['scalp','face','upper','lower'],sequence=def.id==='shower-sequence';
   const section=sequence?Math.min(3,Math.floor(phase*4)):0;
   const stage=sequence?stages[section]:def.id.slice('shower-'.length);
   const within=sequence?phase*4-section:phase;
   const reach=Math.sin(Math.PI*within)**2,sweep=Math.sin(4*Math.PI*within)*reach;
   root=rig.root.slice();root[0]+=.003*h*Math.sin(cycle);bodyQ=ry(.01*Math.sin(cycle));b.root(root,bodyQ);
   const breathing=Math.sin(cycle);
   for(const [bone,worldAxis,angle] of [['spine03',[1,0,0],stage==='lower'?9*reach:.8*breathing],['spine05',[1,0,0],.55*breathing],['neck02',[0,1,0],.45*Math.sin(cycle)],['head',[1,0,0],stage==='face'?-1.5*reach:.4*breathing]])if(rig.byName.has(bone))b.localOffset(bone,worldAxis,angle);
   const head=b.position('head'),upper=b.position('spine04'),pelvis=b.position('pelvis.L'),front=[0,0,1];
   for(const [side,sign] of [['L',1],['R',-1]]){
     const shoulder=b.position('upperarm01.'+side);
     const neutral=add(shoulder,rotate(bodyQ,[sign*.060*h,-Math.min(.77*rig.armLengths[side],.33*h),.085*h]));
     let mark;
     if(stage==='face')mark=[sign*(.070+.010*sweep)*h,head[1]+(.020+.016*sweep)*h,head[2]+.16*h];
     else if(stage==='scalp')mark=[sign*(.080+.016*sweep)*h,head[1]+(.128+.012*sweep)*h,head[2]+.135*h];
     else if(stage==='upper')mark=[sign*(.090+.020*sweep)*h,upper[1]-.055*h,upper[2]+.17*h];
     else mark=[sign*(.112+.013*sweep)*h,pelvis[1]-.16*h,pelvis[2]+.18*h];
     // Keep the approach anterior and reserve a nonzero authored skin gap.
     mark[2]=Math.max(mark[2],shoulder[2]+.10*h);
     const intended=mix(neutral,mark,reach),elbow=b.position('lowerarm01.'+side),wrist=b.position('wrist.'+side),extension=sub(intended,shoulder),distance=length(extension),shortest=Math.abs(length(sub(elbow,shoulder))-length(sub(wrist,elbow)))+.002,longest=length(sub(elbow,shoulder))+length(sub(wrist,elbow))-.002,target=add(shoulder,mul(unit(extension),clamp(distance,shortest,longest))),pole=add(shoulder,rotate(bodyQ,[sign*.19*h,-.07*h,.23*h]));
     // All wash stages have the same neutral hand frame when reach=0.
     // Avoid a 180-degree wrist flip at the composed upper->lower boundary;
     // for lower wash rotate the hand forward smoothly through anterior as reach grows.
     const normal=rotate(bodyQ,[sign*(1-reach),0,-reach]),forward=rotate(bodyQ,stage==='lower'?[0,Math.cos(Math.PI*reach),Math.sin(Math.PI*reach)]:[0,1,0]);
     arm(side,target,pole,forward,normal,'wash');
     if(reach>.7)contacts.push({actorIndex:rig.index,side,region:stage==='scalp'?'scalp':stage==='face'?'face':stage==='upper'?'upper torso':'anterior lower torso',target,normal:front,kind:'WASH_PROXIMITY_INTENT',physical_contact:'NOT_ESTABLISHED'});
   }
   limits.push('Washing uses anterior reach and separate named head/body targets; scalp/face/torso skin contact, pressure, hair and water are not physically simulated.');
 }else{
   check(partner,'This activity needs two independently bound source actors');const minH=Math.min(h,partner.height),distance=(def.id==='partner-counterbalance'?.46:.52)*Math.max(h,partner.height),yaw=role===0?0:Math.PI,sign=role===0?-1:1;bodyQ=ry(yaw);root=[0,rig.root[1],sign*distance/2];let meet=window(u,.03,.25)*(1-window(u,.65,.90)),squat=0;
   if(def.id==='partner-mirror-dance'){root[0]=(role===0?1:-1)*.10*minH*Math.sin(2*cycle);root[2]+=sign*.10*minH;squat=.025*h*(1-Math.cos(2*cycle));meet=0}
   if(def.id==='partner-passing'){root[0]=(role===0?1:-1)*.25*Math.max(h,partner.height);root[2]=sign*.65*minH*Math.cos(cycle);meet=0}
   if(def.id==='partner-counterbalance')squat=.10*h*pulse(u,.14,.5,.86);root[1]-=squat;b.root(root,bodyQ);
   for(const [side,sideSign]of [['L',1],['R',-1]]){
     const restFoot=transform(rig.feet[side].ankle);restFoot[1]=rig.feet[side].ankle[1];leg(side,restFoot,add(restFoot,rotate(bodyQ,[0,.25*h,.35*h])));b.setWorld('foot.'+side,qm(bodyQ,rig.q('foot.'+side)));
     const shoulder=b.position('upperarm01.'+side),restTarget=add(shoulder,rotate(bodyQ,[sideSign*.065*h,-.90*rig.armLengths[side],.035*h])),restForward=rotate(bodyQ,[0,-1,0]),restNormal=rotate(bodyQ,[-sideSign,0,0]);let target=restTarget,forward=restForward,normal=restNormal,active=false,contactPlane=null;
     if(def.id==='partner-handshake'&&side==='R'){const shared=[0,.66*minH+.012*minH*Math.sin(3*cycle)*meet,0];forward=rotate(bodyQ,[0,-.8,.2]);normal=rotate(bodyQ,[1,0,0]);const orientation=frameRotation(rig.hands[side].forward,rig.hands[side].normal,forward,normal),wrist=sub(add(shared,mul(normal,-.004*h)),rotate(orientation,rig.hands[side].palmOffset));target=mix(restTarget,wrist,meet);active=true;contactPlane={point:shared,normal}}
     if(def.id==='partner-high-five'&&side==='R'){const shared=[0,.88*minH,0];forward=[0,1,0];normal=rotate(bodyQ,[0,0,1]);const orientation=frameRotation(rig.hands[side].forward,rig.hands[side].normal,forward,normal),wrist=sub(add(shared,mul(normal,-.004*h)),rotate(orientation,rig.hands[side].palmOffset));target=mix(restTarget,wrist,meet);active=true;contactPlane={point:shared,normal}}
     if(def.id==='partner-counterbalance'){const shared=[sideSign*(role===0?1:-1)*.115*minH,.70*minH-squat*.5,0];forward=[0,1,0];normal=rotate(bodyQ,[0,0,1]);const orientation=frameRotation(rig.hands[side].forward,rig.hands[side].normal,forward,normal);target=mix(restTarget,sub(shared,rotate(orientation,rig.hands[side].palmOffset)),meet);active=true;contactPlane={point:shared,normal}}
     if(def.id==='partner-mirror-dance'){target=add(shoulder,rotate(bodyQ,[sideSign*(.12+.08*Math.sin(cycle))*h,(-.08+.12*Math.sin(cycle))*h,.17*h]));forward=rotate(bodyQ,[sideSign*.2,1,0]);normal=rotate(bodyQ,[0,0,1])}
     if(def.id==='partner-passing')target=add(restTarget,rotate(bodyQ,[0,0,sideSign*.04*h*Math.sin(2*cycle)]));
     if(active){const transition=slerp(identity,frameRotation(restForward,restNormal,forward,normal),meet);forward=rotate(transition,restForward);normal=rotate(transition,restNormal)}
     const pole=add(shoulder,rotate(bodyQ,[sideSign*.25*h,-.10*h,.10*h])),grip=def.id==='partner-handshake'&&side==='R'?'tips':'open';arm(side,target,pole,forward,normal,grip);if(contactPlane)for(let fit=0;fit<2;fit++){const excess=handExtent(rig,b,side,contactPlane.normal)-dot(contactPlane.point,contactPlane.normal)+.0008*h;if(excess<=0)break;target=sub(target,mul(contactPlane.normal,excess));arm(side,target,pole,forward,normal,grip)}if(active&&meet>.95)contacts.push({actorIndex:rig.index,partnerIndex:partner.index,region:'hand',side,target,normal,plane:contactPlane,kind:'PARTNER_CONTACT_INTENT'});
   }
   limits.push('Partner targets are explicit intent; no constraint forces, grip or collision response is implied.');
 }
 return {values:b.values,rig,root,bodyRotation:bodyQ,hands,limbs,contacts,water,limits,phase,secondary,worlds:b.worlds};
}

function configuration(model,id,options={}){const def=ACTIVITY_CATALOG.find(a=>a.id===id);check(def,'Unknown activity study');check(options&&typeof options==='object'&&!Array.isArray(options),'Invalid activity options');for(const k of Object.keys(options))check(['actorIndices','duration','fps','forearmTwistShare','supportElbowPole'].includes(k),'Unknown activity option '+k);const indices=options.actorIndices??Array.from({length:def.participants},(_,i)=>i);check(Array.isArray(indices)&&indices.length===def.participants&&new Set(indices).size===indices.length&&indices.every(i=>Number.isInteger(i)&&i>=0&&i<model.skins.length),'Activity participant count or identity mismatch');const duration=options.duration??def.duration,fps=options.fps??24;check(finite(duration,2,12)&&Number.isInteger(fps)&&fps>=12&&fps<=60&&duration*fps<=720,'Activity sampling budget exceeded');const forearmTwistShare=options.forearmTwistShare??0; /* Exact-source R262 wrist sweep rejects universal redistribution; opt-in RDTE only. */ check(finite(forearmTwistShare,0,.9),'Invalid forearm twist fraction');const supportElbowPole=options.supportElbowPole??{lateral:.16,vertical:.45,anterior:.23};check(supportElbowPole&&typeof supportElbowPole==='object'&&!Array.isArray(supportElbowPole)&&Object.keys(supportElbowPole).sort().join(',')==='anterior,lateral,vertical'&&finite(supportElbowPole.lateral,.05,.40)&&finite(supportElbowPole.vertical,.20,.65)&&finite(supportElbowPole.anterior,-.10,.45),'Invalid support elbow pole');return {def,indices,actors:indices.map(i=>actorRig(model,i)),duration,fps,settings:{forearmTwistShare,supportElbowPole,duration_s:duration}}}
export function sampleActivityIntent(model,id,time,options={}){const c=configuration(model,id,options);check(finite(time,0,c.duration),'Activity time is outside its clip');const sampled=c.actors.map((rig,i)=>actorSample(model,rig,c.def,time/c.duration,i,c.actors[1-i],c.settings));return {schema:'oneirifact.activity-sample/v1',activity:id,time_s:time,duration_s:c.duration,actors:sampled.map(s=>({actorIndex:s.rig.index,phase:s.phase,root:s.root,bodyRotation:s.bodyRotation,hands:s.hands,limbTargets:s.limbs,contacts:s.contacts,water_reference_y:s.water,secondary:s.secondary,limits:s.limits})),physics:'NOT_SIMULATED',sourceIdentity:'UNCHANGED'}}
export function compileActivityClip(model,id,options={}){
 const c=configuration(model,id,options),frames=Math.ceil(c.duration*c.fps),times=Float32Array.from({length:frames+1},(_,i)=>c.duration*i/frames),tracks=[],data=new Map(),rootData=new Map(),unreachable=[],extremes={max_target_residual_m:0};
 for(const rig of c.actors){for(const node of rig.skin.joints)data.set(node,new Float32Array(times.length*4));rootData.set(rig.n('root'),new Float32Array(times.length*3))}
 for(let frame=0;frame<times.length;frame++)for(let role=0;role<c.actors.length;role++){
   const s=actorSample(model,c.actors[role],c.def,frame/frames,role,c.actors[1-role],c.settings);
   for(const node of s.rig.skin.joints){let q=s.values[node].rotation;const array=data.get(node);if(frame&&dot(q,Array.from(array.subarray((frame-1)*4,frame*4)))<0)q=mul(q,-1);array.set(q,frame*4)}rootData.get(s.rig.n('root')).set(s.root,frame*3);
   for(const limb of s.limbs){extremes.max_target_residual_m=Math.max(extremes.max_target_residual_m,limb.residual);if(limb.unreachable&&unreachable.length<24)unreachable.push({actorIndex:s.rig.index,time_s:times[frame],part:limb.part,side:limb.side,residual_m:limb.residual})}
 }
 let maxQuaternionStep=0,maxRootStep=0;for(const values of data.values())for(let i=4;i<values.length;i+=4)maxQuaternionStep=Math.max(maxQuaternionStep,2*Math.acos(clamp(Math.abs(dot(Array.from(values.subarray(i-4,i)),Array.from(values.subarray(i,i+4)))),-1,1)));for(const values of rootData.values())for(let i=3;i<values.length;i+=3)maxRootStep=Math.max(maxRootStep,length(sub(Array.from(values.subarray(i-3,i)),Array.from(values.subarray(i,i+3)))));extremes.max_adjacent_quaternion_step_rad=maxQuaternionStep;extremes.max_adjacent_root_step_m=maxRootStep;for(const [node,values]of data)tracks.push({node,path:'rotation',times,values,width:4,interpolation:'LINEAR'});for(const [node,values]of rootData)tracks.push({node,path:'translation',times,values,width:3,interpolation:'LINEAR'});
 const receipt={schema:'oneirifact.authored-activity/v1',activity:id,label:c.def.label,participants:c.indices,duration_s:c.duration,samples:times.length,source_joints_per_actor:c.actors.map(r=>r.skin.joints.length),source_clip_and_buffer:'UNCHANGED',rig_binding:'CURRENT_INVERSE_BIND_FRAMES_AND_SOURCE_SEGMENT_LENGTHS',sampling:'LINEAR_TRANSLATION_AND_HEMISPHERE_ALIGNED_QUATERNIONS',secondary_motion:{schema:'oneirifact.secondary-motion-intent/v1',channels:['spine01','neck01','jaw'],physical_and_organ_response:'NOT_SIMULATED'},wrist_refinement:{method:'SAME_SOURCE_ELBOW_POLE_AND_AXIAL_TWIST_RDTE',share:c.def.group==='Support'?c.settings.forearmTwistShare:0,supportElbowPole:c.def.group==='Support'?c.settings.supportElbowPole:null,contact_and_skin_qualification:'HELD'},contact_intent:c.def.contactIntent,technique:c.def.technique,target_evaluation:extremes,unreachable_examples:unreachable,contact_acceptance:'UNQUALIFIED',collision_response:'NOT_SIMULATED',biomechanics:'AUTHORED_KINEMATIC_STUDY',sources:c.def.group==='Swimming'?ACTIVITY_SOURCES:[]};
 return {animation:{name:'r260:'+id,tracks,duration:c.duration},receipt};
}
export function appendActivityClip(model,id,options={}){const result=compileActivityClip(model,id,options),i=model.animations.findIndex(a=>a.name===result.animation.name);if(i<0)model.animations.push(result.animation);else model.animations[i]=result.animation;model.activityReceipts={...(model.activityReceipts||{}),[id]:result.receipt};model.doc.extras={...(model.doc.extras||{}),oneirifact_activity_studies:structuredClone(model.activityReceipts)};return result}

/** Evaluates actual source-frame normals after the generated clip is posed.
 * Normals are an orientation witness, not a surface collision or load proof.
 */
export function activityHandFrames(model,{actorIndex=0}={}){const r=actorRig(model,actorIndex),out={};for(const side of ['L','R']){const node=r.n('wrist.'+side),delta=qm(matrixQ(model.worlds[node]),qi(r.q('wrist.'+side))),h=r.hands[side];out[side]={palmNormal:rotate(delta,h.normal),fingerDirection:rotate(delta,h.forward),wrist:origin(model.worlds[node]),palmAnchor:add(origin(model.worlds[node]),rotate(delta,h.palmOffset))}}return out}
