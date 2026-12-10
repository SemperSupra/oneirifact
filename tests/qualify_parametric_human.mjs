/* Exact source evaluator parity, real-package retargeting and export witnesses.
 * Run after restoring the pinned morphology and motion releases.
 * node tests/qualify_parametric_human.mjs site /tmp/parametric-evidence
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';

const site=path.resolve(process.argv[2]||'site'),out=path.resolve(process.argv[3]||'/tmp/parametric-evidence'),dataRoot=path.resolve(process.argv[4]||path.join(site,'motion/data'));
const api=await import(pathToFileURL(path.join(site,'human/parametric-human.js')));
const {evaluate}=await import(pathToFileURL(path.join(site,'morph/core.mjs')));
const {MotionModel}=await import(pathToFileURL(path.join(site,'motion/motion-runtime.js')));
const sha=data=>createHash('sha256').update(data instanceof ArrayBuffer?new Uint8Array(data):data).digest('hex');
const buffer=bytes=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>[name,await fs.readFile(path.join(site,'morph/data',name))])));
const basis=await api.decodeParametricBasis(files),basisData=new Float32Array(buffer(files['basis.bin'])),rig=JSON.parse(files['rig.json']);
const maxDifference=(a,b)=>{assert.equal(a.length,b.length);let max=0;for(let i=0;i<a.length;i++){assert.ok(Number.isFinite(a[i])&&Number.isFinite(b[i]));max=Math.max(max,Math.abs(a[i]-b[i]));}return max;};
const report={schema:'oneirifact.parametric-human-qualification/v1',status:'RUNNING',basis_release:basis.release,parity:[],packages:[],negative_controls:[],artifacts:[]};
await fs.mkdir(out,{recursive:true});

function neutral(){const d=api.preset('female');d.shape.common={age_years:25,height_m:1.68,muscularity:0,mass_morph:1,torso_depth:0,torso_width:0,torso_length:0,torso_vshape:0,spine_flexion_deg:0};d.shape.regional=Object.fromEntries(api.keys.map(k=>[k,0]));return d;}
const cases=[];
for(const sex of ['female','male'])for(const age of [25,90])for(const muscle of [0,1])for(const mass of [0,1]){const d=neutral();d.gender=sex==='male'?'man':'woman';d.presentation=sex==='male'?'masculine':'feminine';d.shape.appearance_mix=sex==='male'?1:0;d.shape.anatomical_configuration=sex+'_reference';Object.assign(d.shape.common,{age_years:age,muscularity:muscle,mass_morph:mass});cases.push(['corner-'+[sex,age,muscle,mass].join('-'),d]);}
cases.push(['neutral',neutral()]);
for(const key of ['torso_depth','torso_width','torso_length','torso_vshape']){const d=neutral();d.shape.common[key]=1;cases.push([key,d]);}
for(const key of api.keys){const d=neutral();d.shape.regional[key]=1;cases.push([key,d]);}
assert.equal(cases.length,32);
for(const angle of [-10,12,20]){const d=api.preset('male');d.shape.common.spine_flexion_deg=angle;d.shape.common.height_m=1.72;d.shape.regional.shoulder=.8;cases.push(['spine-'+angle,d]);}
for(const [name,d] of cases){const expected=evaluate(d.shape,basisData,rig),observed=api.evaluateHumanShape(d,basis),difference=maxDifference(expected,observed.visible);assert.equal(difference,0,'Original evaluator parity: '+name);report.parity.push({name,components:expected.length,max_absolute_difference:difference});}

function sourceSnapshot(model){return sha(JSON.stringify({doc:model.doc,rest:model.rest,meshes:model.meshes.map(m=>({position:sha(m.position),indices:sha(m.indices),weights:m.weights.map(sha),joints:m.joints.map(sha)})),skins:model.skins.map(s=>sha(s.inverseBind)),animations:model.animations.map(a=>a.tracks.map(t=>sha(t.values))),buffer:sha(model.buffer)}));}
let first,paired,accepted=0,rejected=0;
const index=JSON.parse(await fs.readFile(path.join(dataRoot,'../catalogs.json')));
for(const pack of index.packs){
  const base=path.join(dataRoot,pack.pack_id),catalog=JSON.parse(await fs.readFile(path.join(base,'catalog.json')));
  for(const pkg of catalog.packages){
    const raw=await fs.readFile(path.join(base,pkg.assets.model.path));assert.equal(sha(raw),pkg.assets.model.sha256);
    const original=new MotionModel(buffer(raw)),snapshot=sourceSnapshot(original),actorIndex=original.skins.length>1?1:0;
    const design=api.preset(accepted%2?'male':'female');design.shape.common.height_m=accepted%2?1.82:1.58;design.shape.common.spine_flexion_deg=accepted%3?0:12;design.shape.regional.shoulder=.8;design.shape.regional.upper_leg_length=.2;design.shape.regional.hip_width=.3;
    let result;
    try{result=await api.retargetMotionModel(original,design,{actorIndex,basis});}
    catch(error){assert.ok(['ANIMATED_SKIN_NODE','NONRIGID_TRANSLATION_TRACK','ANIMATED_BONE_SCALE'].includes(error.code),'Unexpected unsupported package '+pkg.id+': '+error.message);report.packages.push({id:pkg.id,status:'EXPLICITLY_UNSUPPORTED',reason:error.code});rejected++;continue;}
    assert.equal(sourceSnapshot(original),snapshot,'Original input remains immutable: '+pkg.id);accepted++;
    const {model,receipt}=result,meshIndex=model.meshes.findIndex(m=>m.skin===actorIndex),shape=api.evaluateHumanShape(design,basis);
    model.animations.push({name:'qualification-rest',tracks:[],duration:0});model.pose('qualification-rest',0);
    const restDifference=maxDifference(model.vertices(meshIndex),shape.visible);assert.ok(restDifference<2e-6,'Refitted rig reproduces source static pose '+pkg.id+': '+restDifference);model.animations.pop();
    let maximumOtherActorDifference=0,maximumBoneLengthDrift=0;
    const lengths=new Map();for(const node of model.skins[actorIndex].joints){const parent=model.parents.get(node);if(parent!==undefined)lengths.set(node,Math.hypot(...model.rest[node].translation));}
    for(const animation of model.animations){const root=model.skins[actorIndex].joints.find(n=>!model.parents.has(n)),track=animation.tracks.find(t=>t.node===root&&t.path==='translation'),sourceTrack=original.animations.find(a=>a.name===animation.name).tracks.find(t=>t.node===root&&t.path==='translation');if(track){assert.equal(track.values[0],sourceTrack.values[0],'Horizontal scene anchor X');assert.equal(track.values[2],sourceTrack.values[2],'Horizontal scene anchor Z');}const time=animation.duration*.37;model.pose(animation.name,time);original.pose(animation.name,time);
      for(const [node,length] of lengths){const a=model.worlds[node],b=model.worlds[model.parents.get(node)];maximumBoneLengthDrift=Math.max(maximumBoneLengthDrift,Math.abs(Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14])-length));}
      for(let i=0;i<model.meshes.length;i++)if(model.meshes[i].skin!==undefined&&model.meshes[i].skin!==actorIndex)maximumOtherActorDifference=Math.max(maximumOtherActorDifference,maxDifference(model.vertices(i),original.vertices(i)));
    }
    assert.ok(maximumBoneLengthDrift<1e-6);assert.equal(maximumOtherActorDifference,0);
    for(const prop of receipt.props.animated_original_tracks)for(const animation of model.animations){const previous=original.animations.find(a=>a.name===animation.name);for(const track of animation.tracks.filter(t=>t.node===prop.node)){const sourceTrack=previous.tracks.find(t=>t.node===track.node&&t.path===track.path);assert.deepEqual(track.values,sourceTrack.values);assert.deepEqual(track.times,sourceTrack.times);}}
    const entry={id:pkg.id,status:'PASS_KINEMATIC_TRANSPORT',actor_index:actorIndex,clips:model.animations.length,source_glb_sha256:sha(raw),static_source_pose_max_error_m:restDifference,maximum_bone_length_drift_m:maximumBoneLengthDrift,unselected_actor_max_error_m:maximumOtherActorDifference,refit:receipt.refit,props:receipt.props,contact:'NOT_REQUALIFIED'};
    if(!first||original.skins.length>1){
      const encoded=api.serializeParametricGLB(model),roundtrip=new MotionModel(buffer(encoded));let maximumRoundtripDifference=0;
      for(const a of model.animations)for(const t of [0,a.duration*.37,a.duration]){model.pose(a.name,t);roundtrip.pose(a.name,t);for(let i=0;i<model.meshes.length;i++)maximumRoundtripDifference=Math.max(maximumRoundtripDifference,maxDifference(model.vertices(i),roundtrip.vertices(i)));}
      assert.ok(maximumRoundtripDifference<2e-6);entry.glb_roundtrip_max_error_m=maximumRoundtripDifference;
      const name=pkg.id+'-parametric.glb';await fs.writeFile(path.join(out,name),encoded);await fs.writeFile(path.join(out,pkg.id+'-parametric.json'),JSON.stringify(receipt,null,2)+'\n');report.artifacts.push({name,bytes:encoded.byteLength,sha256:sha(encoded)});
    }
    if(!first)first={original:new MotionModel(buffer(raw)),raw,design};
    if(!paired&&original.skins.length>1)paired={original:new MotionModel(buffer(raw)),id:pkg.id};
    report.packages.push(entry);
  }
}
assert.ok(accepted>=10,'The full restored gallery is required for this gate.');

assert.ok(paired,'A real paired activity is required.');
const designA=api.preset('female'),designB=api.preset('male');Object.assign(designA.shape.common,{height_m:1.53,spine_flexion_deg:15});designA.shape.regional.hip_width=.8;Object.assign(designB.shape.common,{height_m:1.94,muscularity:.3,spine_flexion_deg:-8});designB.shape.regional.shoulder=.9;
const pairedInputs=[{actorIndex:0,design:designA},{actorIndex:1,design:designB}],pairedSnapshot=sourceSnapshot(paired.original),combined=await api.retargetMotionActors(paired.original,pairedInputs,{basis}),reversed=await api.retargetMotionActors(paired.original,pairedInputs.toReversed(),{basis}),singles=await Promise.all(pairedInputs.map(({actorIndex,design})=>api.retargetMotionModel(paired.original,design,{actorIndex,basis})));
assert.equal(sourceSnapshot(paired.original),pairedSnapshot);assert.equal(combined.receipts.length,2);assert.equal(combined.receipt.design_sha256,reversed.receipt.design_sha256);
const combinedBytes=api.serializeParametricGLB(combined.model),combinedReadback=new MotionModel(buffer(combinedBytes));let combinedError=0;
for(const animation of combined.model.animations)for(const time of [0,animation.duration*.37,animation.duration]){
  for(const m of [combined.model,reversed.model,combinedReadback,...singles.map(s=>s.model)])m.pose(animation.name,time);
  for(let i=0;i<combined.model.meshes.length;i++){const mesh=combined.model.meshes[i],observed=combined.model.vertices(i);assert.equal(maxDifference(observed,reversed.model.vertices(i)),0);if(mesh.skin!==undefined)assert.equal(maxDifference(observed,singles[mesh.skin].model.vertices(i)),0);combinedError=Math.max(combinedError,maxDifference(observed,combinedReadback.vertices(i)));}
}
assert.ok(combinedError<2e-6);const combinedName=paired.id+'-two-designs.glb';await fs.writeFile(path.join(out,combinedName),combinedBytes);report.artifacts.push({name:combinedName,bytes:combinedBytes.byteLength,sha256:sha(combinedBytes)});report.paired_designs={id:paired.id,actors:2,independent_actor_equivalence:'EXACT',input_order_equivalence:'EXACT',glb_roundtrip_max_error_m:combinedError,source_unchanged:true,design_sha256:combined.receipt.design_sha256};

async function rejects(name,operation,code){let failed=false;try{await operation();}catch(error){failed=true;if(code)assert.equal(error.code,code,name);}assert.ok(failed,'Negative control did not reject: '+name);report.negative_controls.push({name,result:'REJECTED',expected_code:code||'validation error'});}
await rejects('basis byte corruption',()=>api.decodeParametricBasis({...files,'basis.bin':Uint8Array.from(files['basis.bin'],(x,i)=>i===7?x^1:x)}),'BASIS_IDENTITY_MISMATCH');
await rejects('nonfinite design',()=>api.parseHumanDesign({...first.design,shape:{...first.design.shape,common:{...first.design.shape.common,height_m:NaN}}}));
await rejects('unknown anatomical configuration',()=>api.parseHumanDesign({...first.design,shape:{...first.design.shape,anatomical_configuration:'inferred'}}));
await rejects('invalid actor',()=>api.retargetMotionModel(first.original,first.design,{actorIndex:4,basis}),'INVALID_ACTOR');
const once=await api.retargetMotionModel(first.original,first.design,{basis});await rejects('cumulative retarget',()=>api.retargetMotionModel(once.model,first.design,{basis}),'ALREADY_RETARGETED');
await rejects('duplicate actor designs',()=>api.retargetMotionActors(paired.original,[pairedInputs[0],pairedInputs[0]],{basis}),'DUPLICATE_ACTOR_DESIGN');
await rejects('empty actor designs',()=>api.retargetMotionActors(paired.original,[],{basis}),'INVALID_ACTOR_DESIGNS');

function mutateAccessor(original,index,element,delta){const raw=original.buffer.slice(0),a=original.doc.accessors[index],v=original.doc.bufferViews[a.bufferView],width={SCALAR:1,VEC3:3,VEC4:4}[a.type],component=a.componentType,bytes={5123:2,5125:4,5126:4}[component],at=original.bin+(v.byteOffset||0)+(a.byteOffset||0)+Math.floor(element/width)*(v.byteStride||width*bytes)+(element%width)*bytes,view=new DataView(raw),getter=component===5126?'getFloat32':component===5125?'getUint32':'getUint16',setter=component===5126?'setFloat32':component===5125?'setUint32':'setUint16';view[setter](at,view[getter](at,true)+delta,true);return new MotionModel(raw);}
const source=first.original,skinMesh=source.meshes.find(m=>m.skin===0),primitive=source.doc.meshes[source.doc.nodes[skinMesh.node].mesh].primitives[0];

  
// Real restored basis inputs must be owned before asynchronous verification.
const callerFiles=Object.fromEntries(Object.entries(files).map(([name,data])=>[name,Uint8Array.from(data)]));
const pendingBasis=api.decodeParametricBasis(callerFiles);
for(const bytes of Object.values(callerFiles))bytes[0]^=1;
const ownedBasis=await pendingBasis;
assert.equal(maxDifference(api.evaluateHumanShape(first.design,ownedBasis).visible,api.evaluateHumanShape(first.design,basis).visible),0);
const validIdentity=api.verifySourceBody(source,0,basis);
assert.deepEqual(api.verifySourceBody(source,0,ownedBasis),validIdentity);
report.owned_basis_snapshot={status:'PASS',source_assets:3,visible_coordinate_parity:'EXACT',source_identity:'EXACT'};

// Identity checks must enforce the same influence-domain invariants as import.
const identityMesh=source.meshes[validIdentity.meshIndex],slot=identityMesh.weights[0].findIndex(w=>w===0);
let setIndex=0,slotIndex=slot;
if(slotIndex<0){for(let s=1;s<identityMesh.weightSets;s++){slotIndex=identityMesh.weights[s].findIndex(w=>w===0);if(slotIndex>=0){setIndex=s;break;}}}
assert.ok(slotIndex>=0,'A real inactive influence slot is required');
const beforeIdentity=sourceSnapshot(source),originalWeight=identityMesh.weights[setIndex][slotIndex],originalJoints=identityMesh.joints[setIndex];
try{
  for(const value of [-.25,NaN,-Infinity]){
    identityMesh.weights[setIndex][slotIndex]=value;
    await rejects('invalid inactive weight '+String(value),()=>api.verifySourceBody(source,0,basis),'INVALID_SKIN_INFLUENCE');
  }
  identityMesh.weights[setIndex][slotIndex]=originalWeight;
  identityMesh.joints[setIndex]=Float64Array.from(originalJoints);
  for(const value of [-1,.5,source.skins[0].joints.length]){
    identityMesh.joints[setIndex][slotIndex]=value;
    await rejects('invalid inactive joint '+String(value),()=>api.verifySourceBody(source,0,basis),'INVALID_SKIN_INFLUENCE');
  }
}finally{
  identityMesh.weights[setIndex][slotIndex]=originalWeight;
  identityMesh.joints[setIndex]=originalJoints;
}
assert.equal(sourceSnapshot(source),beforeIdentity);
assert.deepEqual(api.verifySourceBody(source,0,basis),validIdentity);
report.influence_domain={status:'PASS',negative_controls:6,source_restored:true};

await rejects('source topology mutation',()=>api.retargetMotionModel(mutateAccessor(source,primitive.indices,0,1),first.design,{basis}),'TOPOLOGY_IDENTITY_MISMATCH');
const ninth=skinMesh.weights[2].findIndex(x=>x>0);assert.ok(ninth>=0);
await rejects('ninth influence mutation',()=>api.retargetMotionModel(mutateAccessor(source,primitive.attributes.WEIGHTS_2,ninth,1e-6),first.design,{basis}),'WEIGHT_IDENTITY_MISMATCH');
const nonroot=source.doc.animations[0].channels.find(c=>c.target.path==='translation'&&c.target.node!==source.skins[0].joints[0]),translationAccessor=source.doc.animations[0].samplers[nonroot.sampler].output;
await rejects('nonroot animated translation',()=>api.retargetMotionModel(mutateAccessor(source,translationAccessor,0,.01),first.design,{basis}),'NONRIGID_TRANSLATION_TRACK');

// Rebuild only the JSON chunk, keeping the complete original binary bytes.
function mutateDocument(original,change){const doc=structuredClone(original.doc);change(doc);const j=new TextEncoder().encode(JSON.stringify(doc)),n=(j.length+3)&~3,b=new Uint8Array(original.buffer,original.bin),out=new Uint8Array(28+n+b.length),v=new DataView(out.buffer);for(const [i,x] of [[0,0x46546c67],[4,2],[8,out.length],[12,n],[16,0x4e4f534a],[20+n,b.length],[24+n,0x004e4942]])v.setUint32(i,x,true);out.fill(32,20,20+n);out.set(j,20);out.set(b,28+n);return new MotionModel(out.buffer);}
await rejects('nonrigid source joint scale',()=>api.retargetMotionModel(mutateDocument(source,d=>{d.nodes[d.skins[0].joints[1]].scale=[1,1.1,1];}),first.design,{basis}),'NONRIGID_BIND');
await rejects('independently animated body mesh',()=>api.retargetMotionModel(mutateDocument(source,d=>{const channel=structuredClone(d.animations[0].channels.find(c=>c.target.path==='translation'));channel.target.node=skinMesh.node;d.animations[0].channels.push(channel);}),first.design,{basis}),'ANIMATED_SKIN_NODE');

if(typeof first.original.setPoseOverrides==='function'){
  const node=first.original.doc.nodes.findIndex(n=>n.name==='finger2-1.L'),rotation=[Math.sin(.25),0,0,Math.cos(.25)];assert.ok(node>=0);
  for(const mode of ['add','rest-relative']){
    first.original.setPoseOverrides(new Map([[node,{rotation,mode}]]),{test:mode});const {model}=await api.retargetMotionModel(first.original,first.design,{basis});assert.equal(model.poseOverrides.size,1);assert.deepEqual(model.detailReceipt,{test:mode});
    const roundtrip=new MotionModel(buffer(api.serializeParametricGLB(model)));let difference=0;for(const t of [0,.47,1]){model.pose(model.animations[0].name,t);roundtrip.pose(roundtrip.animations[0].name,t);for(let i=0;i<model.meshes.length;i++)difference=Math.max(difference,maxDifference(model.vertices(i),roundtrip.vertices(i)));}assert.ok(difference<2e-6);report[mode+'_override_export_max_error_m']=difference;
    const reset=await api.retargetMotionModel(first.original,first.design,{basis,preservePoseOverrides:false});assert.equal(reset.model.poseOverrides.size,0);assert.equal(reset.model.detailReceipt,null);
  }
}else report.pose_overrides='Runtime seam absent in this checkout; integrated gate must qualify it.';
report.status='PASS_KINEMATIC_TRANSPORT';report.accepted_packages=accepted;report.explicitly_unsupported_packages=rejected;report.physical_realism='NOT_QUALIFIED';report.contact='NOT_REQUALIFIED';
await fs.writeFile(path.join(out,'parametric-human-qualification.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({status:report.status,parity_cases:report.parity.length,accepted_packages:accepted,explicitly_unsupported_packages:rejected,negative_controls:report.negative_controls.length,output:out},null,2));
