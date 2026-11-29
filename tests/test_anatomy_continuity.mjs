/* Actual-asset critic for R259 source-reviewed axial tissue kinematics.
 * CPU pose and edge measurements here do not call the authoring field.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {bindAnatomy,loadAnatomyReference,assertAnatomySkinningLayout,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {ANATOMY_CONTINUITY_MAP} from '../site/human/anatomy-continuity-map.js';
import {decodeParametricBasis,retargetMotionModel} from '../site/human/parametric-human.js';
import {preset} from '../site/morph/core.mjs';
import {readMotionFixture} from './motion_fixture.mjs';

const [atlasDirectory,modelDirectory,taxonomyPath,output]=process.argv.slice(2);assert(atlasDirectory&&modelDirectory&&taxonomyPath);
const sha=data=>createHash('sha256').update(data).digest('hex'),taxonomy=JSON.parse(await fs.readFile(taxonomyPath)),fetchImpl=async url=>{const b=await fs.readFile(path.join(atlasDirectory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
const reference=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),review=ANATOMY_CONTINUITY_MAP.datasets.female;
const sourceHashes=reference.layers.map(l=>[sha(l.positions),sha(l.indices)]);
const report={schema:'oneirifact.reviewed-tissue-continuity-qualification/v1',status:'PASS_BOUNDED_KINEMATIC_CONTINUITY',sourceReview:ANATOMY_CONTINUITY_MAP.schema,sourceParts:83,sourceSeamPairs:112,sourceWitnessPoints:review.sourceSeams.reduce((n,p)=>n+p.matches.length,0),negativeControls:[],cases:[],limits:ANATOMY_CONTINUITY_MAP.limits};

// Use an independent column-vector multiplication rather than the author's
// weight field. Legacy reproduces the exact previous area-proxy attachments.
function point(mesh,part,vertex,palette,legacy=false){
  const v=part.firstVertex+vertex,p=mesh.position,old=part.attachment.originalRigidProxy;
  const out=[0,0,0];for(let slot=0;slot<(legacy?1:4);slot++){
    const w=legacy?1:mesh.weights[0][v*4+slot];if(!w)continue;const a=(legacy?old.joint:mesh.joints[0][v*4+slot])*16;
    for(let k=0;k<3;k++)out[k]+=w*(palette[a+k]*p[v*3]+palette[a+k+4]*p[v*3+1]+palette[a+k+8]*p[v*3+2]+palette[a+k+12]);
  }return out;
}
function edges(mesh,part){
  const set=new Set(),list=[];for(let i=part.firstIndex;i<part.firstIndex+part.indexCount;i+=3)for(const [a,b] of [[0,1],[1,2],[2,0]]){let x=mesh.indices[i+a]-part.firstVertex,y=mesh.indices[i+b]-part.firstVertex;if(x>y)[x,y]=[y,x];const key=x+':'+y;if(set.has(key))continue;set.add(key);const length=Math.hypot(...[0,1,2].map(k=>mesh.position[(x+part.firstVertex)*3+k]-mesh.position[(y+part.firstVertex)*3+k]));if(length>1e-12)list.push([x,y,length])}return list;
}
const basis=await decodeParametricBasis(Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>[name,await fs.readFile(new URL('../site/morph/data/'+name,import.meta.url))]))));
const compact=preset('female');Object.assign(compact.shape.common,{height_m:1.45,mass_morph:.85,torso_depth:.8,torso_width:.7,torso_length:.2,spine_flexion_deg:20});Object.assign(compact.shape.regional,{upper_leg_length:.2,lower_leg_length:.8,hip_width:.8});
const tall=preset('female');Object.assign(tall.shape.common,{height_m:2,muscularity:.85,torso_depth:.2,torso_width:.2,torso_length:.8,spine_flexion_deg:-10});Object.assign(tall.shape.regional,{upper_leg_length:.8,lower_leg_length:.2,hip_width:.2});
let baseline=0,total=0,worst=0,negativeBinding;
for(const [id,actors,design] of [['r245-female155flat',[0]],['r245-female185flat',[0]],['r255-cartwheel-v2',[0]],['r255-sit-up-v2',[0]],['r255-wrestling-partner-takedown-v2',[0,1]],['r245-female155flat',[0],compact],['r245-female185flat',[0],tall]]){
  const buffer=await readMotionFixture(modelDirectory,id),original=new MotionModel(buffer),model=design?(await retargetMotionModel(original,design,{basis})).model:original;
  for(const actor of actors){
    const binding=bindAnatomy(model,reference,{skinIndex:actor,actorIndex:actor}),parts=new Map(binding.meshes.flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}]))),selected=[...parts.values()].filter(p=>p.part.skinningMode==='REVIEWED_AXIAL_LBS');
    assert.equal(selected.length,75);assert.equal(parts.size,948);assert.equal(binding.receipt.continuity_review.source_seam_pairs,112);assert.equal(binding.receipt.continuity_review.exact_source_point_witnesses,report.sourceWitnessPoints);
    const edgeLists=selected.map(({mesh,part})=>edges(mesh,part)),result={package:id,modelSha256:sha(new Uint8Array(buffer)),actor,design:design||null,poses:0,pointPoseObservations:0,maximumSeamSeparationM:0,minimumEdgeRatio:Infinity,maximumEdgeRatio:0,maximumPartEdgeRms:0,worstEdge:null,worstPartRms:null};
    for(const animation of model.animations)for(const fraction of [0,.125,.25,.375,.5,.625,.75,.875,1]){
      model.pose(animation.name,animation.duration*fraction);assertRigidAnatomyPose(model,binding);const palette=model.palettes[actor];result.poses++;
      for(const seam of review.sourceSeams){const a=parts.get(seam.sourceIds[0]),b=parts.get(seam.sourceIds[1]);for(const [av,bv] of seam.matches){
        const ap=point(a.mesh,a.part,av,palette),bp=point(b.mesh,b.part,bv,palette),distance=Math.hypot(...ap.map((v,k)=>v-bp[k]));assert(distance<1e-12,'Reviewed source tissue seam opens during motion');result.maximumSeamSeparationM=Math.max(result.maximumSeamSeparationM,distance);result.pointPoseObservations++;
        if(!design&&id==='r245-female155flat'&&animation.name==='sitting'&&fraction===0&&seam.sourceIds.includes('hra_0479_VH_F_internal_pudendal_vein_R')){const oldA=point(a.mesh,a.part,av,palette,true),oldB=point(b.mesh,b.part,bv,palette,true);baseline=Math.max(baseline,Math.hypot(...oldA.map((v,k)=>v-oldB[k])))}
      }}
      for(let n=0;n<selected.length;n++){
        const {mesh,part}=selected[n],positions=Array.from({length:part.vertexCount},(_,v)=>point(mesh,part,v,palette));let sum=0,den=0;
        for(const [a,b,bind] of edgeLists[n]){const posed=Math.hypot(...positions[a].map((v,k)=>v-positions[b][k])),ratio=posed/bind;assert(Number.isFinite(ratio)&&ratio>0,'Nonfinite or collapsed tissue edge');sum+=(posed-bind)**2;den+=bind*bind;if(ratio<result.minimumEdgeRatio){result.minimumEdgeRatio=ratio;result.worstEdge={sourceId:part.id,clip:animation.name,fraction,localVertices:[a,b],edgeRatio:ratio}}result.maximumEdgeRatio=Math.max(result.maximumEdgeRatio,ratio)}
        const rms=Math.sqrt(sum/den);if(rms>result.maximumPartEdgeRms){result.maximumPartEdgeRms=rms;result.worstPartRms={sourceId:part.id,clip:animation.name,fraction,relativeEdgeRms:rms}}
      }
    }
    // This broad geometric screen does not invent physiological tolerances.
    result.tissueMechanics='NOT_SIMULATED';result.volume='UNAVAILABLE: all selected original surfaces failed the prior strict indexed closure gate';
    total+=result.pointPoseObservations;worst=Math.max(worst,result.maximumSeamSeparationM);report.cases.push(result);
    if(!negativeBinding)negativeBinding={model,binding};
  }
}
assert(baseline>.0359&&baseline<.036,'The unchanged legacy proxy must still expose the original 35.95 mm defect');
report.expectedRed={sourceIds:['hra_0468_VH_F_inferior_rectal_vein_R','hra_0479_VH_F_internal_pudendal_vein_R'],package:'r245-female155flat',clip:'sitting',timeS:0,legacySeparationM:baseline,status:'REPRODUCED_ORIGINAL_DEFECT'};
report.summary={poses:report.cases.reduce((n,c)=>n+c.poses,0),pointPoseObservations:total,maximumSeamSeparationM:worst,minimumEdgeRatio:Math.min(...report.cases.map(c=>c.minimumEdgeRatio)),maximumEdgeRatio:Math.max(...report.cases.map(c=>c.maximumEdgeRatio)),maximumPartEdgeRms:Math.max(...report.cases.map(c=>c.maximumPartEdgeRms)),anatomicalRegistration:'HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE',tissueMechanics:'NOT_SIMULATED'};

const {model,binding}=negativeBinding,lbs=binding.meshes.find(m=>m.skinningMode==='REVIEWED_AXIAL_LBS'),part=lbs.parts[0];
const expect=(label,change,restore,pattern)=>{change();assert.throws(()=>assertAnatomySkinningLayout(model,binding),pattern,label);restore();assertAnatomySkinningLayout(model,binding);report.negativeControls.push(label)};
expect('unknown skinning mode rejected',()=>lbs.skinningMode='ARBITRARY',()=>lbs.skinningMode='REVIEWED_AXIAL_LBS',/Unknown anatomical skinning mode/);
const weight=lbs.weights[0][0];expect('negative weight rejected',()=>lbs.weights[0][0]=-.1,()=>lbs.weights[0][0]=weight,/Invalid anatomical skin joint or weight/);
expect('nonfinite weight rejected',()=>lbs.weights[0][0]=NaN,()=>lbs.weights[0][0]=weight,/Invalid anatomical skin joint or weight/);
expect('third influence rejected',()=>lbs.weights[0][2]=.1,()=>lbs.weights[0][2]=0,/undeclared extra influence slots/);
expect('weight array missing rejected',()=>lbs.weightSets=0,()=>lbs.weightSets=1,/Invalid anatomical binding arrays/);
const id=part.id;expect('nonreviewed source rejected',()=>part.id='UNREVIEWED',()=>part.id=id,/Unreviewed anatomical part/);
const oldMode=part.skinningMode;expect('mixed modes in a single draw rejected',()=>part.skinningMode='RIGID_COMPONENT',()=>part.skinningMode=oldMode,/ranges or modes differ/);
const sourceHash=part.attachment.sourceGeometrySha256;expect('changed source geometry rejected',()=>part.attachment.sourceGeometrySha256='0'.repeat(64),()=>part.attachment.sourceGeometrySha256=sourceHash,/Unreviewed anatomical part/);
const oldJointName=part.attachment.jointNames[0];expect('limb joint outside reviewed axial chain rejected',()=>part.attachment.jointNames[0]='upperleg01.L',()=>part.attachment.jointNames[0]=oldJointName,/outside the reviewed axial chain/);
const oldWeights=lbs.weights[0].slice(0,4);expect('unnormalized weights rejected',()=>lbs.weights[0].set([1,1,0,0],0),()=>lbs.weights[0].set(oldWeights,0),/normalized within the declared influence count/);
const index=part.attachment.jointIndices.at(-1)*16,old=model.palettes[lbs.skin].slice(index,index+16);for(let k=0;k<3;k++)model.palettes[lbs.skin][index+k]*=1.2;assert.throws(()=>assertRigidAnatomyPose(model,binding),/Nonrigid source joint palette/);model.palettes[lbs.skin].set(old,index);report.negativeControls.push('nonrigid blended source palette rejected');
const seam=review.sourceSeams[0],sourceLayer=reference.layers.find(l=>l.parts.some(p=>p.id===seam.sourceIds[0])),sourcePart=sourceLayer.parts.find(p=>p.id===seam.sourceIds[0]),address=(sourcePart.firstVertex+seam.matches[0][0])*3,oldCoordinate=sourceLayer.positions[address];sourceLayer.positions[address]+=.001;assert.throws(()=>bindAnatomy(model,reference),/Continuity source witness coordinate differs/);sourceLayer.positions[address]=oldCoordinate;report.negativeControls.push('changed original source seam rejected');
assert.deepEqual(reference.layers.map(l=>[sha(l.positions),sha(l.indices)]),sourceHashes,'Original source arrays must remain unchanged');
if(output){await fs.mkdir(path.dirname(path.resolve(output)),{recursive:true});await fs.writeFile(output,JSON.stringify(report,null,2))}
console.log(JSON.stringify({status:report.status,...report.summary,expectedRed:report.expectedRed,negativeControls:report.negativeControls.length,output},null,2));
