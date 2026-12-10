/* Derived, source-owned adapter for the exact public R237 adult basis.
 * Original input equations: shared-design-r237-v1/core.mjs. This module adds
 * helper-coordinate access and an explicitly held kinematic motion binding.
 * It does not infer anatomical configuration from appearance or presentation.
 */
import {keys,bounds,preset,transition as adultTransition,validateDesign,validateShape} from '../morph/core.mjs';
import {MotionModel,IDENTITY,multiply,trs} from '../motion/motion-runtime.js';
import {validateLifeStageDesign,validateLifeStageShape,evaluateLifeStageRaw,createLifeStageDesign,loadLifeStageBasis,lifeStageDesignReceipt} from './life-stages.js';
const LIFESPAN_DESIGN_SCHEMA='oneirifact.shared-human-design/v2',LIFESPAN_SHAPE_SCHEMA='oneirifact.shared-human-morphology/v2';

export {keys,bounds,preset};
export {LIFE_STAGES,LIFE_STAGE_BOUNDS,FUNCTIONAL_CAPABILITIES,lifeStageForAge,lifeStageDesignReceipt,loadLifeStageBasis} from './life-stages.js';
export const DESIGN_STORAGE_KEY='oneirifact-human-design-v1';
export const PARAMETRIC_ASSETS=Object.freeze({
  release:'shared-design-r237-v1',
  'basis.bin':{bytes:7356672,sha256:'ac1337a70178720b4aa387c4d33d8239b9a3db7afa45474b6deb575e3a4ebdc4'},
  'faces.bin':{bytes:321072,sha256:'813c59ba79d891dabd4f657fe042dbc20bf21518b13a59087bd4b5bf0941f7b3'},
  'rig.json':{bytes:656172,sha256:'ab7388922a3bbcde4b0da0bb9db27c7d4c0bbcd296626655cdb309357a46b63e'}
});
const storage=new WeakMap();let basisPromise;
const require=(ok,code,message)=>{if(!ok){const error=new Error(message||code);error.code=code;throw error;}};
const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
const bytesOf=value=>value instanceof ArrayBuffer?new Uint8Array(value):new Uint8Array(value.buffer,value.byteOffset,value.byteLength);
const copy=value=>JSON.parse(JSON.stringify(value));
const canonical=value=>JSON.stringify(Array.isArray(value)?value.map(x=>JSON.parse(canonical(x))):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(k=>[k,JSON.parse(canonical(value[k]))])):value);
const norm=v=>Math.hypot(...v);
const point=(m,p)=>[0,1,2].map(r=>m[r]*p[0]+m[4+r]*p[1]+m[8+r]*p[2]+m[12+r]);
const distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const qmul=(a,b)=>{const [x,y,z,w]=a,[X,Y,Z,W]=b;const q=[w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z];const n=norm(q);return q.map(v=>v/n);};
const conjugate=q=>[-q[0],-q[1],-q[2],q[3]];

export function parseHumanDesign(input){
  // Validate before JSON can silently turn NaN or Infinity into null.
  if(typeof input!=='string')(input?.schema===LIFESPAN_DESIGN_SCHEMA?validateLifeStageDesign:validateDesign)(input);
  const text=typeof input==='string'?input:JSON.stringify(input);
  require(typeof text==='string'&&text.length<=65536,'DESIGN_BUDGET','A saved human design must be at most 64 KiB.');
  const value=JSON.parse(text);return copy(value?.schema===LIFESPAN_DESIGN_SCHEMA?validateLifeStageDesign(value):validateDesign(value));
}

export function transition(input,patch){
  if(input.schema!==LIFESPAN_DESIGN_SCHEMA)return adultTransition(input,patch);
  const design=parseHumanDesign(input),{life_profile,...legacy}=design;
  legacy.schema='oneirifact.shared-human-design/v1';legacy.shape={...design.shape,schema:'oneirifact.shared-adult-morphology/v1',common:{...design.shape.common,age_years:Math.max(25,design.shape.common.age_years),height_m:Math.min(2,Math.max(1.45,design.shape.common.height_m))}};
  const adult=adultTransition(legacy,patch);
  return parseHumanDesign({...adult,schema:LIFESPAN_DESIGN_SCHEMA,life_profile,shape:{...design.shape,appearance_mix:adult.shape.appearance_mix,anatomical_configuration:adult.shape.anatomical_configuration}});
}

export async function lifespanPreset(sex,stage,{basis,lifeBasis}={}){
  basis=basis||await loadParametricBasis();lifeBasis=lifeBasis||await loadLifeStageBasis();
  const source=storage.get(basis);require(source,'UNVERIFIED_BASIS');
  return parseHumanDesign(createLifeStageDesign(preset(sex),{stage},{adultData:source.data,lifeBasis}));
}

export async function createLifeStageHumanDesign(input,options={}, {basis,lifeBasis}={}){
  const design=parseHumanDesign(input);basis||=await loadParametricBasis();lifeBasis||=await loadLifeStageBasis();
  const source=storage.get(basis);require(source,'UNVERIFIED_BASIS');
  return copy(createLifeStageDesign(design,options,{adultData:source.data,lifeBasis}));
}

export async function decodeParametricBasis(files){
  const buffers={},names=['basis.bin','faces.bin','rig.json'];
  // Own the complete input snapshot before asynchronous verification.
  for(const name of names){
    require(files[name]!==undefined,'MISSING_BASIS_ASSET',name);
    const raw=bytesOf(files[name]);const pin=PARAMETRIC_ASSETS[name];
    require(raw.byteLength===pin.bytes,'BASIS_IDENTITY_MISMATCH','The '+name+' asset does not match the admitted R237 source.');
    buffers[name]=raw.slice().buffer;
  }
  for(const name of names){
    const pin=PARAMETRIC_ASSETS[name];
    require(await digest(buffers[name])===pin.sha256,'BASIS_IDENTITY_MISMATCH','The '+name+' asset does not match the admitted R237 source.');
  }
  const rig=JSON.parse(new TextDecoder().decode(buffers['rig.json']));
  require(rig.schema==='oneirifact.shared-browser-basis/v1'&&rig.vertex_count===19158&&rig.visible===13380&&rig.bones.length===163&&rig.weights.length===13380,'BASIS_SCHEMA');
  const token=Object.freeze({schema:'oneirifact.parametric-basis/v1',release:PARAMETRIC_ASSETS.release,vertices:19158,visibleVertices:13380,bones:163,positiveInfluences:40156});
  storage.set(token,{data:new Float32Array(buffers['basis.bin']),faces:new Uint32Array(buffers['faces.bin']),rig});
  return token;
}

export async function loadParametricBasis(){
  if(!basisPromise)basisPromise=(async()=>{
    const pairs=await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>{
      const response=await fetch(new URL('../morph/data/'+name,import.meta.url));
      require(response.ok,'BASIS_UNAVAILABLE','The shared human basis could not be loaded.');
      return [name,await response.arrayBuffer()];
    }));return decodeParametricBasis(Object.fromEntries(pairs));
  })().catch(error=>{basisPromise=undefined;throw error;});
  return basisPromise;
}

// Arithmetic and ordering deliberately match the exact original R237 evaluate.
// The independent witness compares every visible output against that function.
export function evaluateHumanShape(designOrShape,basis,options={}){
  // Keep the public options-object interface and the admitted source adapter token.
  const lifeBasis=options?.schema==='oneirifact.verified-life-stage-basis/v1'?options:options?.lifeBasis;
  const source=storage.get(basis);require(source,'UNVERIFIED_BASIS');
  const {data,rig}=source;
  const designInput=['oneirifact.shared-human-design/v1',LIFESPAN_DESIGN_SCHEMA].includes(designOrShape.schema);
  const spec=designInput?parseHumanDesign(designOrShape).shape:copy(designOrShape.schema===LIFESPAN_SHAPE_SCHEMA?validateLifeStageShape(designOrShape):validateShape(designOrShape));
  const lifespan=spec.schema===LIFESPAN_SHAPE_SCHEMA;
  const s=spec.common,N=rig.vertex_count,V=rig.visible,L=N*3;
  let raw,coefficients,lifeEvaluation;
  if(lifespan){lifeEvaluation=evaluateLifeStageRaw(spec,data,lifeBasis);raw=lifeEvaluation.raw;coefficients=lifeEvaluation.coefficients;}
  else{
    const a=(s.age_years-25)/65,m=s.muscularity,w=s.mass_morph,t=spec.appearance_mix;
    coefficients=[1];for(const sex of [1-t,t])for(const age of [1-a,a])for(const k of [1,m*(1-w),m*w,(1-m)*(1-w)])coefficients.push(sex*age*k);
    coefficients.push(s.torso_depth,s.torso_width,s.torso_length,s.torso_vshape,...keys.map(k=>spec.regional[k]));
    raw=new Float64Array(L);for(let k=0;k<coefficients.length;k++)if(coefficients[k])for(let i=0;i<L;i++)raw[i]+=coefficients[k]*data[k*L+i];
  }
  let lo=Infinity,hi=-Infinity;for(let i=0;i<V;i++){lo=Math.min(lo,raw[3*i+2]);hi=Math.max(hi,raw[3*i+2]);}
  const scale=s.height_m/(hi-lo),helpers=new Float64Array(L);
  for(let i=0;i<N;i++){helpers[3*i]=raw[3*i]*scale;helpers[3*i+1]=(raw[3*i+2]-lo)*scale;helpers[3*i+2]=-raw[3*i+1]*scale;}
  require(Array.from(helpers).every(Number.isFinite),'NONFINITE_SHAPE');
  const heads=new Float64Array(rig.bones.length*3),transforms=[],angle=s.spine_flexion_deg*Math.PI/900;
  for(let j=0;j<rig.bones.length;j++){
    const b=rig.bones[j];for(const i of b.head)for(let k=0;k<3;k++)heads[j*3+k]+=helpers[i*3+k]/b.head.length;
    const p=b.parent<0?[0,0,0]:transforms[b.parent];let [theta,ty,tz]=p;
    if(b.flex){let y=0,z=0;for(const i of b.head){y+=helpers[3*i+1];z+=helpers[3*i+2];}y/=b.head.length;z/=b.head.length;
      const cy=Math.cos(angle),sy=Math.sin(angle),dy=y-(cy*y-sy*z),dz=z-(sy*y+cy*z),cp=Math.cos(theta),sp=Math.sin(theta);ty+=cp*dy-sp*dz;tz+=sp*dy+cp*dz;theta+=angle;}
    transforms.push([theta,ty,tz]);
  }
  const visible=new Float32Array(V*3);
  for(let i=0;i<V;i++){let y=0,z=0;const x=helpers[3*i],qy=helpers[3*i+1],qz=helpers[3*i+2];
    for(const [j,wgt] of rig.weights[i]){const [t,dy,dz]=transforms[j],c=Math.cos(t),s=Math.sin(t);y+=wgt*(c*qy-s*qz+dy);z+=wgt*(s*qy+c*qz+dz);}
    visible[3*i]=x;visible[3*i+1]=y;visible[3*i+2]=z;
  }
  return {spec,visible,neutral:new Float32Array(helpers.slice(0,V*3)),helpers,heads,transforms,coefficients,...(lifespan?{lifespan:lifeEvaluation.receipt,...(designInput?{lifeProfile:lifeStageDesignReceipt(parseHumanDesign(designOrShape))}:{})}:{})};
}

function inverseRigid(m){
  let error=0;for(let c=0;c<3;c++)for(let r=0;r<3;r++)error=Math.max(error,Math.abs([0,1,2].reduce((s,k)=>s+m[c*4+k]*m[r*4+k],0)-(c===r?1:0)));
  const determinant=m[0]*(m[5]*m[10]-m[9]*m[6])-m[4]*(m[1]*m[10]-m[9]*m[2])+m[8]*(m[1]*m[6]-m[5]*m[2]);
  require(error<2e-5&&Math.abs(determinant-1)<2e-5,'NONRIGID_BIND','Source joint frames must be rigid with unit scale.');
  const out=new Float64Array(IDENTITY);for(let c=0;c<3;c++)for(let r=0;r<3;r++)out[c*4+r]=m[r*4+c];
  for(let r=0;r<3;r++)out[12+r]=-(out[r]*m[12]+out[4+r]*m[13]+out[8+r]*m[14]);return out;
}

function restWorlds(model){
  const worlds=[],visiting=new Set();
  const visit=i=>{if(worlds[i])return worlds[i];require(!visiting.has(i),'CYCLIC_HIERARCHY');visiting.add(i);const r=model.rest[i];const local=r.matrix?new Float64Array(r.matrix):trs(r.translation,r.rotation,r.scale);worlds[i]=model.parents.has(i)?multiply(visit(model.parents.get(i)),local):local;visiting.delete(i);return worlds[i];};
  model.rest.forEach((_,i)=>visit(i));return worlds;
}

function topologyAndWeights(model,skinIndex,source){
  const {rig,faces}=source,skin=model.skins[skinIndex];require(skin&&skin.joints.length===163,'UNSUPPORTED_SKIN');
  const nodes=new Map();for(const node of skin.joints){const name=model.doc.nodes[node].name?.split('__').at(-1);require(name&&!nodes.has(name),'AMBIGUOUS_JOINT_NAME');nodes.set(name,node);}
  require(rig.bones.every(b=>nodes.has(b.id)),'INCOMPATIBLE_RIG','The activity must contain the exact 163-bone MakeHuman source rig.');
  const rigNodes=rig.bones.map(b=>nodes.get(b.id)),root=rigNodes[0];
  require(!model.parents.has(root),'UNSUPPORTED_ROOT_PARENT');
  rig.bones.forEach((b,i)=>{if(b.parent>=0)require(model.parents.get(rigNodes[i])===rigNodes[b.parent],'INCOMPATIBLE_HIERARCHY');});
  const meshes=model.meshes.filter(m=>m.skin===skinIndex&&m.motionRole!=='SOURCE_MAPPED_WARDROBE');require(meshes.length===1&&meshes[0].count===rig.visible,'INCOMPATIBLE_VERTEX_IDENTITY');
  const mesh=meshes[0];require(mesh.indices.length===faces.length&&mesh.indices.every((v,i)=>v===faces[i]),'TOPOLOGY_IDENTITY_MISMATCH');
  require(mesh.weightSets===3,'INCOMPLETE_SKIN_WEIGHTS');
  let maxWeightError=0,positive=0,maximumInfluences=0;
  const rigOrder=new Map(rigNodes.map((node,i)=>[node,i]));
  for(let i=0;i<mesh.count;i++){
    const observed=new Map();for(let s=0;s<mesh.weightSets;s++)for(let k=0;k<4;k++){const w=mesh.weights[s][i*4+k],index=mesh.joints[s][i*4+k];require(Number.isFinite(w)&&w>=0&&Number.isInteger(index)&&index>=0&&index<skin.joints.length,'INVALID_SKIN_INFLUENCE');if(w>0){const j=rigOrder.get(skin.joints[index]);observed.set(j,(observed.get(j)||0)+w);positive++;}}
    maximumInfluences=Math.max(maximumInfluences,observed.size);require(observed.size===rig.weights[i].length,'WEIGHT_IDENTITY_MISMATCH');
    for(const [j,w] of rig.weights[i]){require(observed.has(j),'WEIGHT_IDENTITY_MISMATCH');maxWeightError=Math.max(maxWeightError,Math.abs(observed.get(j)-w));}
  }
  require(maximumInfluences===9&&positive===40156&&maxWeightError<2e-7,'WEIGHT_IDENTITY_MISMATCH');
  return {skin,mesh,rigNodes,root,maxWeightError,positive};
}

export function verifySourceBody(model,skinIndex,basis){
  const source=storage.get(basis);require(source,'UNVERIFIED_BASIS');
  const checked=topologyAndWeights(model,skinIndex,source);
  return {schema:'oneirifact.source-body-identity/v1',skinIndex,meshIndex:model.meshes.indexOf(checked.mesh),vertices:checked.mesh.count,triangles:checked.mesh.indices.length/3,joints:checked.rigNodes.length,positiveInfluences:checked.positive,maximumWeightError:checked.maxWeightError,status:'EXACT_SOURCE_TOPOLOGY_HIERARCHY_AND_WEIGHTS'};
}

export async function retargetMotionModel(original,input,{actorIndex=0,basis,lifeBasis,preservePoseOverrides=true}={}){
  const design=parseHumanDesign(input);basis=basis||await loadParametricBasis();const source=storage.get(basis);require(source,'UNVERIFIED_BASIS');
  require(Number.isInteger(actorIndex)&&actorIndex>=0&&actorIndex<original.skins.length,'INVALID_ACTOR');
  require(!original.parametricReceipt,'ALREADY_RETARGETED','Reapply a new design to the original activity model to avoid accumulating corrections.');
  const model=new MotionModel(original.buffer.slice(0));const binding=topologyAndWeights(model,actorIndex,source);
  const {rig}=source,{skin,mesh,rigNodes,root}=binding,jointSet=new Set(rigNodes),worlds=restWorlds(model);
  require(Array.from(worlds[mesh.node]).every((x,i)=>Math.abs(x-IDENTITY[i])<1e-6),'UNSUPPORTED_SKIN_NODE_TRANSFORM');
  const sourceRotations=new Map();
  for(const node of rigNodes){const r=model.rest[node];require(!r.matrix&&r.scale.every(x=>Math.abs(x-1)<1e-6),'NONRIGID_BIND');inverseRigid(worlds[node]);const parent=model.parents.get(node);sourceRotations.set(node,parent===undefined?r.rotation:qmul(sourceRotations.get(parent),r.rotation));}
  let maxTranslationResidual=0;const animatedProps=new Map(),skinNodeAncestors=new Set([mesh.node]);let meshParent=mesh.node;while(model.parents.has(meshParent)){meshParent=model.parents.get(meshParent);skinNodeAncestors.add(meshParent);}
  for(const animation of model.animations)for(const track of animation.tracks){
    if(!jointSet.has(track.node)){
      const isOtherActor=model.skins.some((s,i)=>i!==actorIndex&&s.joints.includes(track.node));
      if(!isOtherActor){require(!skinNodeAncestors.has(track.node),'ANIMATED_SKIN_NODE','An independently animated body mesh transform needs an explicit retarget.');if(!animatedProps.has(track.node))animatedProps.set(track.node,new Set());animatedProps.get(track.node).add(track.path);}continue;
    }
    require(track.path!=='scale','ANIMATED_BONE_SCALE');
    if(track.path==='translation'&&track.node!==root){const rest=model.rest[track.node].translation;for(let i=0;i<track.values.length;i++)maxTranslationResidual=Math.max(maxTranslationResidual,Math.abs(track.values[i]-rest[i%3]));}
  }
  require(maxTranslationResidual<1e-5,'NONRIGID_TRANSLATION_TRACK','An activity changes local bone translations; this simple rotation retarget cannot preserve its meaning.');
  if(design.schema===LIFESPAN_DESIGN_SCHEMA)lifeBasis=lifeBasis||await loadLifeStageBasis();
  const shape=evaluateHumanShape(design,basis,{lifeBasis}),targetWorlds=new Map();
  for(let i=0;i<rigNodes.length;i++){const node=rigNodes[i],m=new Float64Array(worlds[node]);m.set(shape.heads.subarray(i*3,i*3+3),12);targetWorlds.set(node,m);}
  const getHead=(name,target)=>{const i=rig.bones.findIndex(b=>b.id===name);return target?Array.from(shape.heads.subarray(i*3,i*3+3)):Array.from(worlds[rigNodes[i]].subarray(12,15));};
  const legLength=target=>['L','R'].reduce((sum,side)=>sum+distance(getHead('upperleg01.'+side,target),getHead('lowerleg01.'+side,target))+distance(getHead('lowerleg01.'+side,target),getHead('foot.'+side,target)),0)/2;
  const rootScale=legLength(true)/legLength(false);require(Number.isFinite(rootScale)&&rootScale>(design.schema===LIFESPAN_DESIGN_SCHEMA?.05:.25)&&rootScale<4,'INVALID_ROOT_SCALE');
  const oldRoot=Array.from(model.rest[root].translation),newRoot=Array.from(shape.heads.subarray(0,3)),offsets=new Map(),rootAnchors=[];
  for(let i=0;i<rigNodes.length;i++){
    const node=rigNodes[i],b=rig.bones[i],head=Array.from(shape.heads.subarray(i*3,i*3+3));
    model.rest[node].translation=b.parent<0?head:point(inverseRigid(targetWorlds.get(rigNodes[b.parent])),head);
    if(b.flex&&design.shape.common.spine_flexion_deg){const angle=design.shape.common.spine_flexion_deg*Math.PI/900,parentQ=sourceRotations.get(rigNodes[b.parent]);const offset=qmul(conjugate(parentQ),qmul([Math.sin(angle/2),0,0,Math.cos(angle/2)],parentQ));offsets.set(node,offset);model.rest[node].rotation=qmul(offset,model.rest[node].rotation);}
  }
  for(const animation of model.animations)for(const track of animation.tracks){
    if(!jointSet.has(track.node))continue;
    if(track.path==='translation'){
      const changed=new Float32Array(track.values.length);if(track.node===root){const anchor=Array.from(track.values.subarray(0,3));rootAnchors.push({animation:animation.name,source_world_x:anchor[0],source_world_z:anchor[2]});for(let i=0;i<changed.length;i++){const axis=i%3;changed[i]=axis===1?newRoot[1]+(track.values[i]-oldRoot[1])*rootScale:anchor[axis]+(track.values[i]-anchor[axis])*rootScale;}}
      else for(let i=0;i<changed.length;i++)changed[i]=model.rest[track.node].translation[i%3];track.values=changed;
    }else if(track.path==='rotation'&&offsets.has(track.node)){
      const changed=new Float32Array(track.values.length);for(let i=0;i<changed.length;i+=4)changed.set(qmul(offsets.get(track.node),Array.from(track.values.subarray(i,i+4))),i);track.values=changed;
    }
  }
  const inverseBind=new Float32Array(skin.inverseBind.length);skin.joints.forEach((node,i)=>inverseBind.set(inverseRigid(targetWorlds.get(node)),i*16));skin.inverseBind=inverseBind;
  mesh.position=shape.neutral;mesh.normals=model.normals(mesh.position,mesh.indices);
  let restFitError=0;const neutralRest=model.rest.map(r=>({...r}));for(const [node] of offsets)neutralRest[node]={...neutralRest[node],rotation:model.doc.nodes[node].rotation||[0,0,0,1]};
  const keep=model.rest;model.rest=neutralRest;const fittedWorlds=restWorlds(model);model.rest=keep;
  for(const node of rigNodes)restFitError=Math.max(restFitError,distance(Array.from(fittedWorlds[node].subarray(12,15)),Array.from(targetWorlds.get(node).subarray(12,15))));
  require(restFitError<1e-8,'JOINT_REFIT_FAILED');
  const attachedProps=[],worldProps=[];
  for(const part of model.meshes)if(part.skin===undefined){let p=part.node,attached=false;while(model.parents.has(p)){p=model.parents.get(p);if(jointSet.has(p)){attached=true;break;}}(attached?attachedProps:worldProps).push(model.doc.nodes[part.node].name||String(part.node));}
  if(typeof model.setPoseOverrides==='function')model.setPoseOverrides(preservePoseOverrides&&original.poseOverrides instanceof Map?new Map([...original.poseOverrides].map(([n,value])=>[n,{rotation:Array.from(value.rotation),mode:value.mode}])):new Map(),preservePoseOverrides?original.detailReceipt:null);
  const receipt={schema:'oneirifact.parametric-motion/v1',source_glb_sha256:await digest(original.buffer),basis_release:PARAMETRIC_ASSETS.release,design,design_sha256:await digest(new TextEncoder().encode(canonical(design))),actor_index:actorIndex,
    status:'HOLD_KINEMATIC_RETARGET',contact:'NOT_REQUALIFIED',physical_realism:'NOT_QUALIFIED',anatomical_configuration:design.shape.anatomical_configuration,...(shape.lifespan?{lifespan:shape.lifespan,life_profile:shape.lifeProfile}:{}),
    preserved:{source_bones:163,vertices:13380,triangles:26756,positive_influences:40156,maximum_influences:9,weight_sets:3,faces:'exact original order',neutral_joint_orientations:'original source orientations and roll retained'},
    refit:{method:'All 163 joint heads from post-morph source helper vertices; original orientation retained; inverse binds rebuilt.',max_head_error_m:restFitError,max_source_nonroot_translation_residual_m:maxTranslationResidual,root_displacement_scale:rootScale,root_scale_basis:'mean left/right hip-knee-ankle path length',root_motion_policy:'Preserve each clip initial world X/Z anchor; scale horizontal travel from that anchor and vertical displacement relative to the refitted rest root.',root_anchors:rootAnchors,spine_posture_offset_degrees:design.shape.common.spine_flexion_deg},
    props:{attached_original_geometry:attachedProps,attachment_fit:attachedProps.length?'UNFITTED_TO_MORPHOLOGY':'NOT_APPLICABLE',unchanged_scene_geometry:worldProps,animated_original_tracks:Array.from(animatedProps,([node,paths])=>({node,name:model.doc.nodes[node].name||String(node),paths:[...paths],status:'PRESERVED_WITHOUT_REMAP'})),interaction:'NOT_REQUALIFIED'},
    pose_overrides_policy:preservePoseOverrides?'preserve supported explicit runtime overrides':'reset',
    limitations:['Source rotation timing is reused; contacts, reach, self-intersection and balance must be requalified.','Joint heads are refitted; anatomical tail/roll axes are not newly estimated.','Organs, anatomical sex-specific morphology, eyes, expressions and tissue physics are separate capabilities.','Original source package and labels remain unchanged; this is a derived customized instance.']};
  model.parametricReceipt=receipt;model.parametricDesign=design;model.parametricRestWorlds=targetWorlds;
  model.pose(original.animation?.name||model.animations[0].name,original.time||0);
  receipt.derived_neutral_positions_sha256=await digest(mesh.position);receipt.derived_inverse_binds_sha256=await digest(inverseBind);
  return {model,receipt};
}

// Every actor is evaluated against the same untouched source. Combining only
// its owned nodes, skin and animation tracks avoids accumulating corrections.
export async function retargetMotionActors(original,designs,{basis,lifeBasis,preservePoseOverrides=true}={}){
  require(Array.isArray(designs)&&designs.length>0&&designs.length<=original.skins.length,'INVALID_ACTOR_DESIGNS','Provide one design per selected actor.');
  const selected=new Set(),inputs=designs.map(entry=>{
    require(entry&&typeof entry==='object'&&Object.keys(entry).length===2&&Object.hasOwn(entry,'actorIndex')&&Object.hasOwn(entry,'design'),'INVALID_ACTOR_DESIGN');
    require(Number.isInteger(entry.actorIndex)&&entry.actorIndex>=0&&entry.actorIndex<original.skins.length,'INVALID_ACTOR');
    require(!selected.has(entry.actorIndex),'DUPLICATE_ACTOR_DESIGN');selected.add(entry.actorIndex);return {actorIndex:entry.actorIndex,design:parseHumanDesign(entry.design)};
  }).sort((a,b)=>a.actorIndex-b.actorIndex);
  basis=basis||await loadParametricBasis();
  const results=await Promise.all(inputs.map(({actorIndex,design})=>retargetMotionModel(original,design,{actorIndex,basis,lifeBasis,preservePoseOverrides})));
  if(results.length===1)return {...results[0],receipts:[results[0].receipt]};
  const model=results[0].model;
  for(let i=1;i<results.length;i++){
    const actorIndex=inputs[i].actorIndex,derived=results[i].model,nodes=new Set(derived.skins[actorIndex].joints);
    for(const node of nodes){model.rest[node]=derived.rest[node];model.parametricRestWorlds.set(node,derived.parametricRestWorlds.get(node));}
    model.skins[actorIndex]=derived.skins[actorIndex];
    for(let j=0;j<model.meshes.length;j++)if(model.meshes[j].skin===actorIndex)model.meshes[j]=derived.meshes[j];
    for(let j=0;j<model.animations.length;j++)for(let k=0;k<model.animations[j].tracks.length;k++)if(nodes.has(model.animations[j].tracks[k].node))model.animations[j].tracks[k]=derived.animations[j].tracks[k];
  }
  const receipts=results.map(result=>result.receipt),receipt={schema:'oneirifact.parametric-motion-set/v1',source_glb_sha256:receipts[0].source_glb_sha256,basis_release:PARAMETRIC_ASSETS.release,
    status:'HOLD_KINEMATIC_RETARGET',contact:'NOT_REQUALIFIED',physical_realism:'NOT_QUALIFIED',actor_indexes:inputs.map(x=>x.actorIndex),actor_receipts:receipts,
    design_sha256:await digest(new TextEncoder().encode(canonical(inputs))),combination:'Every selected actor derived independently from the original; only its joint rest, skin geometry, inverse binds and animation tracks combined.',pose_overrides_policy:preservePoseOverrides?'preserve supported explicit runtime overrides':'reset'};
  model.parametricReceipt=receipt;model.parametricDesign=undefined;model.parametricDesigns=new Map(inputs.map(x=>[x.actorIndex,x.design]));
  model.pose(original.animation?.name||model.animations[0].name,original.time||0);
  return {model,receipts,receipt};
}

export function serializeParametricGLB(model){
  require(model.parametricReceipt,'NOT_A_PARAMETRIC_INSTANCE');
  return serializeMotionGLB(model);
}

/** Write the evaluated source or revised rig, all retained influence sets and
 * explicit detail masks. Callers may add separately identified derived meshes
 * without changing the original model or pretending it is a parametric body.
 */
export function serializeMotionGLB(model){
  const doc=copy(model.doc),chunks=[];let offset=0;doc.bufferViews=[];doc.accessors=[];doc.meshes=[];doc.animations=[];
  const overrides=model.poseOverrides instanceof Map?model.poseOverrides:new Map();
  function accessor(data,type,componentType,target){
    const source=bytesOf(data),padding=(4-offset%4)%4;
    if(padding>0){chunks.push(new Uint8Array(padding));offset+=padding;}
    const view=doc.bufferViews.length;doc.bufferViews.push({buffer:0,byteOffset:offset,byteLength:source.byteLength,...(target?{target}: {})});chunks.push(source.slice());offset+=source.byteLength;
    const width={SCALAR:1,VEC3:3,VEC4:4,MAT4:16}[type],entry={bufferView:view,componentType,count:data.length/width,type};
    if(type==='VEC3'||type==='SCALAR'){entry.min=Array(width).fill(Infinity);entry.max=Array(width).fill(-Infinity);for(let i=0;i<data.length;i++){entry.min[i%width]=Math.min(entry.min[i%width],data[i]);entry.max[i%width]=Math.max(entry.max[i%width],data[i]);}}
    return doc.accessors.push(entry)-1;
  }
  for(let i=0;i<model.rest.length;i++){const r=model.rest[i],node=doc.nodes[i];delete node.mesh;delete node.skin;if(r.matrix){node.matrix=Array.from(r.matrix);delete node.translation;delete node.rotation;delete node.scale;}else{delete node.matrix;node.translation=Array.from(r.translation);node.rotation=overrides.has(i)?qmul(r.rotation,overrides.get(i).rotation):Array.from(r.rotation);node.scale=Array.from(r.scale);}}
  const byNode=new Map();for(const m of model.meshes){if(m.displayHidden)continue;if(!byNode.has(m.node))byNode.set(m.node,[]);byNode.get(m.node).push(m);}
  doc.materials=[];
  for(const [node,parts] of byNode){const primitives=[];for(const m of parts){const attributes={POSITION:accessor(m.position,'VEC3',5126,34962),NORMAL:accessor(m.normals,'VEC3',5126,34962)};
    for(let i=0;i<m.weightSets;i++){attributes['JOINTS_'+i]=accessor(new Uint16Array(m.joints[i]),'VEC4',5123,34962);attributes['WEIGHTS_'+i]=accessor(new Float32Array(m.weights[i]),'VEC4',5126,34962);}
    const material=doc.materials.push({doubleSided:true,...(m.color[3]<1?{alphaMode:'BLEND'}:{}),pbrMetallicRoughness:{baseColorFactor:Array.from(m.color),metallicFactor:0,roughnessFactor:.9}})-1;
    const extras=copy(m.exportExtras||{});
    if(m.displayIndices){const key=m.motionRole==='SOURCE_MAPPED_WARDROBE'?'oneirifact_surface_visibility':'oneirifact_body_visibility';extras[key]={...(m.surfaceVisibility||m.bodyVisibility||extras[key]||{}),original_indices_accessor:accessor(new Uint32Array(m.indices),'SCALAR',5125,34963)};}
    primitives.push({attributes,indices:accessor(new Uint32Array(m.displayIndices||m.indices),'SCALAR',5125,34963),material,...(Object.keys(extras).length?{extras}:{})});}
    require(parts.every(m=>m.skin===parts[0].skin),'MIXED_NODE_SKINS');doc.nodes[node].mesh=doc.meshes.push({primitives})-1;if(parts[0].skin!==undefined)doc.nodes[node].skin=parts[0].skin;}
  doc.skins=model.skins.map(s=>({joints:s.joints.slice(),inverseBindMatrices:accessor(s.inverseBind,'MAT4',5126)}));
  for(const animation of model.animations){const samplers=[],channels=[];for(const t of animation.tracks){let values=new Float32Array(t.values);const override=overrides.get(t.node);if(t.path==='rotation'&&override)for(let i=0;i<values.length;i+=4){const base=override.mode==='rest-relative'?model.rest[t.node].rotation:Array.from(t.values.subarray(i,i+4));values.set(qmul(base,override.rotation),i);}const input=accessor(new Float32Array(t.times),'SCALAR',5126),output=accessor(values,t.width===4?'VEC4':'VEC3',5126);channels.push({sampler:samplers.length,target:{node:t.node,path:t.path}});samplers.push({input,output,interpolation:t.interpolation});}doc.animations.push({name:animation.name,samplers,channels});}
  doc.buffers=[{byteLength:offset}];doc.asset={version:'2.0',generator:'Oneirifact source and parametric human kinematic adapter'};doc.extras={...(doc.extras||{}),...(model.parametricReceipt?{oneirifact_parametric_motion:model.parametricReceipt}:{}),...(model.wardrobeReceipt?{oneirifact_wardrobe:model.wardrobeReceipt}:{}),oneirifact_detail_controls:{receipt:model.detailReceipt||null,pose_overrides_baked:Array.from(overrides,([node,value])=>({node,...copy(value)}))}};
  const json=new TextEncoder().encode(JSON.stringify(doc)),jsonSize=(json.length+3)&~3,binSize=(offset+3)&~3,out=new Uint8Array(28+jsonSize+binSize),v=new DataView(out.buffer);
  for(const [i,n] of [[0,0x46546c67],[4,2],[8,out.length],[12,jsonSize],[16,0x4e4f534a],[20+jsonSize,binSize],[24+jsonSize,0x004e4942]])v.setUint32(i,n,true);
  out.fill(32,20,20+jsonSize);out.set(json,20);let at=28+jsonSize;for(const chunk of chunks){out.set(chunk,at);at+=chunk.length;}return out;
}
