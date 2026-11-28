/* Independent numerical critic for source-derived morphology and retargeting.
 * It reads serialized GLB bytes with its own row-major hierarchy/LBS evaluator.
 * The original, hash-pinned R237 evaluator is the exterior geometry reference.
 * Usage: node tests/verify_parametric_human.mjs [site] [motion-data] [report.json]
 */
import assert from 'node:assert/strict';
import {decodeIndependentGLB,evaluateIndependentGLB,transpose,inverseRigidRow} from './independent_gltf.mjs';
import {readFile,readdir,writeFile,mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve,join,dirname} from 'node:path';
import {pathToFileURL} from 'node:url';

const site=resolve(process.argv[2]||'site'),motionData=resolve(process.argv[3]||join(site,'motion/data'));
const output=process.argv[4];
const hash=a=>createHash('sha256').update(a instanceof ArrayBuffer?new Uint8Array(a):ArrayBuffer.isView(a)?new Uint8Array(a.buffer,a.byteOffset,a.byteLength):a).digest('hex');
const copy=a=>JSON.parse(JSON.stringify(a));
const canonical=a=>a&&typeof a==='object'?(Array.isArray(a)?'['+a.map(canonical).join(',')+']':'{'+Object.keys(a).sort().map(k=>JSON.stringify(k)+':'+canonical(a[k])).join(',')+'}'):JSON.stringify(a);
const maxError=(a,b)=>{assert.equal(a.length,b.length,'Numeric field size');let worst=0;for(let i=0;i<a.length;i++){assert(Number.isFinite(a[i])&&Number.isFinite(b[i]));worst=Math.max(worst,Math.abs(a[i]-b[i]));}return worst;};
const decode=decodeIndependentGLB,evaluateGLB=evaluateIndependentGLB;

const report={schema:'oneirifact.independent-parametric-human/v1',status:'RUNNING',cases:[],negative_controls:[],limits:[
  'These checks establish numerical source conservation, helper-based joint refitting and serialized kinematic replay.',
  'No anatomical organ morphology, tissue mechanics, contact, realistic expressions or physiological acceptance follows.'
]};
try{
  const coreRaw=await readFile(join(site,'morph/core.mjs'));
  assert.equal(hash(coreRaw),'cf2c01bc374efbc373c72cdd4a0734744b365e95cfc9ce5214741a4348a26325','The independent R237 exterior reference must remain exact.');
  const api=await import(pathToFileURL(join(site,'human/parametric-human.js'))),core=await import(pathToFileURL(join(site,'morph/core.mjs'))),{MotionModel}=await import(pathToFileURL(join(site,'motion/motion-runtime.js')));
  const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>[name,await readFile(join(site,'morph/data',name))])));
  const basis=await api.decodeParametricBasis(files),rig=JSON.parse(files['rig.json']),basisData=new Float32Array(files['basis.bin'].buffer,files['basis.bin'].byteOffset,files['basis.bin'].byteLength/4);
  const fixtures=new Map();for(const entry of await readdir(motionData,{withFileTypes:true}))if(entry.isDirectory()){
    let catalog;try{catalog=JSON.parse(await readFile(join(motionData,entry.name,'catalog.json'),'utf8'))}catch{continue}
    for(const p of catalog.packages||[])fixtures.set(p.id,{...p,file:resolve(motionData,entry.name,p.assets.model.path)});
  }
  const female=core.preset('female');Object.assign(female.shape.common,{height_m:1.51,mass_morph:.8,torso_depth:.65,spine_flexion_deg:15});Object.assign(female.shape.regional,{upper_leg_length:.65,lower_leg_length:.2,hip_width:.55});
  const male=core.preset('male');Object.assign(male.shape.common,{height_m:1.93,muscularity:.62,torso_width:.48});Object.assign(male.shape.regional,{upper_leg_length:.2,lower_leg_length:.7,upper_arm:.8});
  const blend=core.transition(core.preset('female'),{mode:'advanced',gender:'nonbinary',linked:false,mix:.37,anatomy:'UNSPECIFIED'});Object.assign(blend.shape.common,{height_m:1.76,spine_flexion_deg:-8,torso_length:.65});
  const cases=[
    {id:'male-regional',package:'r245-male185flat',designs:[{actorIndex:0,design:male}]},
    {id:'female-spine',package:'r245-female185flat',designs:[{actorIndex:0,design:female}]},
    {id:'independent-appearance-configuration',package:'r245-male185flat',designs:[{actorIndex:0,design:blend}]},
    {id:'paired-second-actor-only',package:'r255-wrestling-partner-takedown-v2',designs:[{actorIndex:1,design:male}]},
    {id:'paired-two-distinct-designs',package:'r255-wrestling-partner-takedown-v2',designs:[{actorIndex:0,design:male},{actorIndex:1,design:female}]}
  ];

  function expectedHeads(shape){
    // Per-vertex dot products independently reconstruct the exact basis field.
    const p=shape.common,t=shape.appearance_mix,a=(p.age_years-25)/65,coefficients=[1];
    for(const sex of [1-t,t])for(const age of [1-a,a])for(const term of [1,p.muscularity*(1-p.mass_morph),p.muscularity*p.mass_morph,(1-p.muscularity)*(1-p.mass_morph)])coefficients.push(sex*age*term);
    coefficients.push(p.torso_depth,p.torso_width,p.torso_length,p.torso_vshape,...rig.regional_keys.map(k=>shape.regional[k]));
    const length=rig.vertex_count*3,field=new Float64Array(length);
    for(let i=0;i<length;i++)for(let k=0;k<coefficients.length;k++)field[i]+=coefficients[k]*basisData[k*length+i];
    let lo=Infinity,hi=-Infinity;for(let i=0;i<rig.visible;i++){lo=Math.min(lo,field[i*3+2]);hi=Math.max(hi,field[i*3+2]);}
    const factor=p.height_m/(hi-lo);
    return rig.bones.map(b=>b.head.reduce((head,i)=>[head[0]+field[i*3]*factor/b.head.length,head[1]+(field[i*3+2]-lo)*factor/b.head.length,head[2]-field[i*3+1]*factor/b.head.length],[0,0,0]));
  }
  const sourceState=model=>canonical({buffer:hash(model.buffer),rest:model.rest,skins:model.skins.map(s=>({joints:s.joints,inverse:hash(s.inverseBind)})),meshes:model.meshes.map(m=>({position:hash(m.position),indices:hash(m.indices),joints:m.joints.map(hash),weights:m.weights.map(hash)})),animations:model.animations.map(a=>({name:a.name,tracks:a.tracks.map(t=>({node:t.node,path:t.path,times:hash(t.times),values:hash(t.values)}))}))});

  function inspectDerivative(originalRaw,derivedRaw,designs){
    const source=decode(originalRaw),derived=decode(derivedRaw),oldRest=evaluateGLB(source,null,0,true),newRest=evaluateGLB(derived,null,0,true),selected=new Map(designs.map(d=>[d.actorIndex,d.design]));
    const receipt=derived.doc.extras.oneirifact_parametric_motion,actors=receipt.actor_receipts||[receipt];
    assert.equal(receipt.status,'HOLD_KINEMATIC_RETARGET');assert.equal(receipt.physical_realism,'NOT_QUALIFIED');
    assert.equal(actors.length,designs.length);assert.equal(source.doc.animations.length,derived.doc.animations.length);
    const selectedNodes=new Set();let inverseError=0,spineError=0,headError=0,headsChecked=0;
    for(const [actor,design] of selected){
      const skin=source.doc.skins[actor],nextSkin=derived.doc.skins[actor],heads=expectedHeads(design.shape),byName=new Map(skin.joints.map(n=>[source.doc.nodes[n].name.split('__').at(-1),n])),nodes=rig.bones.map(b=>byName.get(b.id));nodes.forEach(n=>selectedNodes.add(n));
      const perActor=actors.find(r=>r.actor_index===actor);assert(perActor,'Actor-specific receipt');assert.equal(perActor.design_sha256,hash(canonical(core.validateDesign(design))));assert.equal(perActor.source_glb_sha256,hash(originalRaw));assert.equal(perActor.anatomical_configuration,design.shape.anatomical_configuration);assert.equal(perActor.status,'HOLD_KINEMATIC_RETARGET');assert.equal(perActor.contact,'NOT_REQUALIFIED');
      assert.deepEqual(nextSkin.joints,skin.joints,'Original joint identities/order');
      const inverse=derived.accessor(nextSkin.inverseBindMatrices).data;
      for(let j=0;j<skin.joints.length;j++){
        const node=skin.joints[j],bone=nodes.indexOf(node),world=oldRest.worlds[node].slice();for(let k=0;k<3;k++)world[k*4+3]=heads[bone][k];
        inverseError=Math.max(inverseError,maxError(transpose(inverse.subarray(j*16,(j+1)*16)),inverseRigidRow(world)));
        if(!design.shape.common.spine_flexion_deg){headsChecked++;for(let k=0;k<3;k++)headError=Math.max(headError,Math.abs(newRest.worlds[node][k*4+3]-heads[bone][k]));}
      }
      const neutral=copy(design.shape);neutral.common.spine_flexion_deg=0;
      const expectedPosition=core.evaluate(neutral,basisData,rig),oldMeshes=oldRest.meshes.filter(m=>m.skin===actor),newMeshes=newRest.meshes.filter(m=>m.skin===actor);assert.equal(newMeshes.length,1);assert.equal(oldMeshes.length,1);
      assert.equal(maxError(newMeshes[0].position,expectedPosition),0,'Serialized exterior must equal the original R237 shape basis');
      spineError=Math.max(spineError,maxError(newMeshes[0].points,core.evaluate(design.shape,basisData,rig)));
      const oldPrimitive=oldMeshes[0].primitive,newPrimitive=newMeshes[0].primitive;
      assert.equal(maxError(source.accessor(oldPrimitive.indices).data,derived.accessor(newPrimitive.indices).data),0,'Exact ordered source triangles');
      for(let set=0;set<3;set++)for(const semantic of ['JOINTS_','WEIGHTS_'])assert.equal(maxError(source.accessor(oldPrimitive.attributes[semantic+set]).data,derived.accessor(newPrimitive.attributes[semantic+set]).data),0,'All source skin influences retained');
      const length=(points)=>['L','R'].reduce((sum,side)=>{const p=['upperleg01.','lowerleg01.','foot.'].map(name=>points(rig.bones.findIndex(b=>b.id===name+side)));return sum+Math.hypot(...p[0].map((x,k)=>x-p[1][k]))+Math.hypot(...p[1].map((x,k)=>x-p[2][k]));},0)/2;
      const scale=length(i=>heads[i])/length(i=>[3,7,11].map(k=>oldRest.worlds[nodes[i]][k]));assert(Math.abs(scale-perActor.refit.root_displacement_scale)<1e-12);
      for(const animation of source.doc.animations){const next=derived.doc.animations.find(a=>a.name===animation.name);assert(next);assert.equal(next.channels.length,animation.channels.length);
        const c=animation.channels.find(c=>c.target.node===nodes[0]&&c.target.path==='translation');if(!c)continue;
        const d=next.channels.find(c=>c.target.node===nodes[0]&&c.target.path==='translation'),before=source.accessor(animation.samplers[c.sampler].output).data,after=derived.accessor(next.samplers[d.sampler].output).data;
        assert.equal(after[0],before[0],'Authored initial world X anchor');assert.equal(after[2],before[2],'Authored initial world Z anchor');
        for(let i=0;i<before.length;i++){const axis=i%3,expected=axis===1?heads[0][1]+(before[i]-oldRest.worlds[nodes[0]][7])*scale:before[axis]+(before[i]-before[axis])*scale;assert(Math.abs(after[i]-expected)<3e-7,'Root travel independently scales around its authored anchor');}
      }
    }
    assert(inverseError<3e-7,'Refitted inverse binds differ from independent helper heads/orientations');assert(headError<1e-8,'Refitted joint heads differ');assert(spineError<2e-6,'Refitted neutral spine differs from original R237 evaluation');
    for(let i=0;i<source.doc.skins.length;i++)if(!selected.has(i)){
      assert.deepEqual(derived.doc.skins[i].joints,source.doc.skins[i].joints);assert.equal(maxError(derived.accessor(derived.doc.skins[i].inverseBindMatrices).data,source.accessor(source.doc.skins[i].inverseBindMatrices).data),0);
      const before=oldRest.meshes.filter(m=>m.skin===i),after=newRest.meshes.filter(m=>m.skin===i);assert.equal(before.length,after.length);before.forEach((m,j)=>assert.equal(maxError(m.position,after[j].position),0,'Unselected actor geometry unchanged'));
    }
    for(const animation of source.doc.animations){const next=derived.doc.animations.find(a=>a.name===animation.name);for(const channel of animation.channels){
      const target=next.channels.find(c=>c.target.node===channel.target.node&&c.target.path===channel.target.path);assert(target,'All original channels retained');
      assert.equal(maxError(source.accessor(animation.samplers[channel.sampler].input).data,derived.accessor(next.samplers[target.sampler].input).data),0,'Animation timestamps retained');
      if(!selectedNodes.has(channel.target.node))assert.equal(maxError(source.accessor(animation.samplers[channel.sampler].output).data,derived.accessor(next.samplers[target.sampler].output).data),0,'Other actor and scene-prop tracks unchanged');
    }}
    return {inverse_bind_error_m:inverseError,neutral_joint_head_error_m:headsChecked?headError:null,neutral_joint_heads_checked:headsChecked,refitted_inverse_binds_checked:163*designs.length,neutral_spine_vertex_error_m:spineError,source_triangle_weight_identity:true,scene_anchors_preserved:true};
  }

  let negativeInput;
  for(const test of cases){
    const fixture=fixtures.get(test.package);assert(fixture,'Exact representative public package');assert(fixture.file.startsWith(motionData+'/'));
    const raw=await readFile(fixture.file);assert.equal(raw.length,fixture.assets.model.bytes);assert.equal(hash(raw),fixture.assets.model.sha256);
    const original=new MotionModel(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength));original.pose(original.animations.at(-1).name,original.animations.at(-1).duration*.231);const before=sourceState(original);
    const result=test.designs.length===1?await api.retargetMotionModel(original,test.designs[0].design,{actorIndex:test.designs[0].actorIndex,basis}):await api.retargetMotionActors(original,test.designs,{basis});
    assert.equal(sourceState(original),before,'Original model/rest/rig/skin/animations mutated');
    const serialized=api.serializeParametricGLB(result.model),transport=inspectDerivative(raw,serialized,test.designs),decoded=decode(serialized),roundTrip=new MotionModel(serialized.buffer.slice(serialized.byteOffset,serialized.byteOffset+serialized.byteLength));
    let worst=0,compared=0;const clips=[decoded.doc.animations[0].name,decoded.doc.animations.at(-1).name];
    for(const name of new Set(clips))for(const phase of [.137,.731]){
      const duration=result.model.animations.find(a=>a.name===name).duration,time=duration*phase;result.model.pose(name,time);roundTrip.pose(name,time);const expected=evaluateGLB(decoded,name,time);
      assert.equal(expected.meshes.length,result.model.meshes.length);
      expected.meshes.forEach((m,i)=>{worst=Math.max(worst,maxError(m.points,result.model.vertices(i)),maxError(m.points,roundTrip.vertices(i)));compared+=m.position.length/3;});
    }
    assert(worst<5e-5,'Independent serialized hierarchy/LBS replay disagrees');assert.equal(sourceState(original),before,'Original source changed during derivative replay');
    await assert.rejects(()=>api.retargetMotionModel(result.model,test.designs[0].design,{basis}),e=>e.code==='ALREADY_RETARGETED');
    report.cases.push({id:test.id,package:test.package,actors_changed:test.designs.map(d=>d.actorIndex),source_glb_sha256:hash(raw),serialized_glb_sha256:hash(serialized),...transport,replay_error_m:worst,vertices_compared:compared,original_source_preserved:true,reapply_to_derived_rejected:true});
    if(!negativeInput)negativeInput={raw,serialized,designs:test.designs};
    console.log('INDEPENDENT_PARAMETRIC_CASE_PASS',test.id,worst);
  }
  for(const kind of ['position','inverse_bind','ninth_influence']){
    const {raw,serialized,designs}=negativeInput,changed=new Uint8Array(serialized),doc=decode(changed),skin=doc.doc.skins[0],node=doc.doc.nodes.find(n=>n.skin===0),primitive=doc.doc.meshes[node.mesh].primitives[0];
    const field=kind==='inverse_bind'?doc.accessor(skin.inverseBindMatrices):doc.accessor(primitive.attributes[kind==='position'?'POSITION':'WEIGHTS_2']);
    const element=kind==='ninth_influence'?field.data.findIndex(w=>w>0):kind==='inverse_bind'?12:0;assert(element>=0);
    const byte=field.offset+Math.floor(element/field.width)*field.stride+element%field.width*field.size;
    doc.view.setFloat32(byte,kind==='ninth_influence'?0:doc.view.getFloat32(byte,true)+.001,true);
    let detected;try{inspectDerivative(raw,changed,designs)}catch(error){detected=error;}assert(detected?.code==='ERR_ASSERTION','Independent critic accepted or could not assess actual '+kind+' corruption');const expectedReason={position:'Serialized exterior',inverse_bind:'Refitted inverse binds',ninth_influence:'All source skin influences'}[kind];assert(detected.message.includes(expectedReason),'Unexpected negative-control failure: '+detected.message);report.negative_controls.push({name:'actual_serialized_'+kind+'_corruption',status:'PASS_REJECTED',reason:detected.message.split('\n')[0]});
  }
  report.status='PASS_BOUNDED_NUMERICAL_RETARGET';report.vertices_compared=report.cases.reduce((n,c)=>n+c.vertices_compared,0);report.maximum_replay_error_m=Math.max(...report.cases.map(c=>c.replay_error_m));
}catch(error){report.status='FAIL';report.failure=String(error);throw error;}
finally{if(output){await mkdir(dirname(resolve(output)),{recursive:true});await writeFile(output,JSON.stringify(report,null,2)+'\n');}}
console.log(JSON.stringify(report,null,2));
