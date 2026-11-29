// Actual byte-level glTF readback. The oracle has its own matrix, animation and
// skin evaluator and reads every exported anatomical vertex and influence.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,mergeAnatomyBindings} from '../site/motion/anatomy-motion.js';
import {serializeAnatomyMotionGLB} from '../site/human/anatomy-export.js';
import {serializeMotionGLB,decodeParametricBasis,preset,retargetMotionActors} from '../site/human/parametric-human.js';
import {compileDetailControls,mergeDetailOverrides,withIrisColors} from '../site/human/detail-controls.js';
import {readMotionFixture} from './motion_fixture.mjs';
import {decodeIndependentGLB,evaluateIndependentGLB} from './independent_gltf.mjs';

const [site='site',output]=process.argv.slice(2),atlas=path.join(site,'anatomy/data'),motion=path.join(site,'motion/data');
if(output)await fs.mkdir(output,{recursive:true});
const hash=b=>createHash('sha256').update(b).digest('hex');
const buffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const taxonomy=JSON.parse(await fs.readFile(path.join(site,'human/anatomy-taxonomy.json')));
const fetchImpl=async url=>({ok:true,arrayBuffer:async()=>buffer(await fs.readFile(path.join(atlas,new URL(url).pathname.split('/').at(-1))))});
const refs={};for(const dataset of ['male','female'])refs[dataset]=await loadAnatomyReference(dataset,{catalogURL:'https://source.invalid/catalog.json',fetchImpl,taxonomy});
const identity=model=>[hash(new Uint8Array(model.buffer)),...model.meshes.flatMap(m=>[hash(m.position),hash(m.indices),...m.joints.map(hash),...m.weights.map(hash)]),JSON.stringify(model.poseOverrides?[...model.poseOverrides]:[])];
const report={schema:'oneirifact.anatomy-export-qualification/v1',status:'RUNNING',cases:[],limitations:['Agreement qualifies serialization of the declared kinematic binding, not anatomical fit, contact or physical tissue mechanics.']};
let basis;
for(const scenario of [
  {id:'male-source',file:'r245-male185flat.glb',datasets:['male'],systems:['skeletal','cardiac','sensory']},
  {id:'female-source-continuity',file:'r245-female155flat.glb',datasets:['female'],systems:['vascular','respiratory','sensory']},
  {id:'paired-revised',file:'r255-wrestling-partner-takedown-v2.glb',datasets:['male','female'],systems:['cardiac','sensory'],morph:true}
]){
  let model=new MotionModel(await readMotionFixture(motion,scenario.file));
  if(scenario.morph){
    if(!basis){const files={};for(const name of ['basis.bin','faces.bin','rig.json'])files[name]=await fs.readFile(path.join(site,'morph','data',name));basis=await decodeParametricBasis(files);}
    const designs=scenario.datasets.map((dataset,actorIndex)=>{const design=preset(dataset);design.shape.common.height_m=actorIndex?1.51:1.97;design.shape.regional.shoulder=actorIndex?.25:.8;return {actorIndex,design}});
    model=(await retargetMotionActors(model,designs,{basis})).model;
  }
  const controls=scenario.datasets.map((_,i)=>compileDetailControls(model,i?{rightHand:'point',jawOpenDeg:8}:{leftHand:'fist',leftToeCurlDeg:12,jawOpenDeg:11},{actorIndex:i,skinIndex:i}));
  const details=mergeDetailOverrides(controls);model.setPoseOverrides(details.overrides,details.receipt);
  let binding=mergeAnatomyBindings(scenario.datasets.map((dataset,i)=>bindAnatomy(model,refs[dataset],{skinIndex:i,actorIndex:i,modelHash:hash(new Uint8Array(model.buffer))})));
  binding=withIrisColors(binding,Object.fromEntries(scenario.datasets.map((_,i)=>[i,{L:'blue',R:'green'}])));
  const before=identity(model),bindingHashes=binding.meshes.map(m=>[hash(m.position),hash(m.indices),...m.weights.map(hash)]),clock=[model.animation.name,model.time];
  const input={visibleSystems:scenario.systems,exteriorMode:'ghost'},product=serializeAnatomyMotionGLB(model,binding,input),source=decodeIndependentGLB(serializeMotionGLB(model)),decoded=decodeIndependentGLB(product.bytes);
  const selected=binding.meshes.filter(m=>m.memberships.some(s=>scenario.systems.includes(s))).flatMap(m=>m.parts.map(p=>({mesh:m,part:p})));
  assert.equal(product.receipt.anatomical_structure_count,selected.length);assert.equal(decoded.doc.skins.length,model.skins.length);assert.equal(decoded.doc.animations.length,model.animations.length);
  assert.equal(new Set(product.receipt.structures.map(p=>p.actor_index+':'+p.source_id)).size,selected.length,'Multiple memberships must not duplicate geometry');
  assert.deepEqual(identity(model),before);assert.deepEqual(binding.meshes.map(m=>[hash(m.position),hash(m.indices),...m.weights.map(hash)]),bindingHashes);assert.deepEqual([model.animation.name,model.time],clock,'Export changed activity');
  const wanted=new Map(selected.map(({mesh,part})=>[mesh.actorIndex+':'+part.id,{mesh,part}]));
  const clips=scenario.morph?model.animations.slice(0,1):['walking','sitting'].map(name=>model.animations.find(a=>a.name===name));
  let maxError=0,vertices=0,blendedVertices=0;const samples=[];
  for(const clip of clips){assert(clip);for(const phase of [.0,.371,.85]){
    const time=clip.duration*phase,baseline=evaluateIndependentGLB(source,clip.name,time),actual=evaluateIndependentGLB(decoded,clip.name,time);
    for(const exported of actual.meshes){const record=decoded.doc.nodes[exported.node].extras?.oneirifact_anatomical_structure;if(!record)continue;
      const entry=wanted.get(record.actor_index+':'+record.source_id);assert(entry,'Unselected structure was exported');const {mesh,part}=entry,palette=baseline.palettes[mesh.skin];
      assert.equal(exported.points.length,part.vertexCount*3);assert.equal(decoded.accessor(exported.primitive.indices).count,part.indexCount);
      const indices=decoded.accessor(exported.primitive.indices).data;for(let i=0;i<indices.length;i++)assert.equal(indices[i],mesh.indices[part.firstIndex+i]-part.firstVertex);
      for(let v=0;v<part.vertexCount;v++){const i=v+part.firstVertex,p=mesh.position.subarray(i*3,i*3+3),expected=[0,0,0];let positive=0;
        for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const weight=mesh.weights[set][i*4+k];if(!weight)continue;positive++;const a=palette[mesh.joints[set][i*4+k]];for(let axis=0;axis<3;axis++)expected[axis]+=weight*(a[axis*4]*p[0]+a[axis*4+1]*p[1]+a[axis*4+2]*p[2]+a[axis*4+3]);}
        const err=Math.hypot(...expected.map((x,k)=>x-exported.points[v*3+k]));assert(Number.isFinite(err));maxError=Math.max(maxError,err);vertices++;if(positive>1)blendedVertices++;
      }
    }
    const original=actual.meshes.filter(m=>!decoded.doc.nodes[m.node].extras?.oneirifact_anatomical_structure);assert.equal(original.length,baseline.meshes.length);
    for(let i=0;i<original.length;i++){assert.equal(original[i].points.length,baseline.meshes[i].points.length);for(let v=0;v<original[i].points.length;v++)assert(Math.abs(original[i].points[v]-baseline.meshes[i].points[v])<1e-8,'Exterior or scene transport changed');}
    samples.push({clip:clip.name,phase,time_s:time});
  }}
  assert(maxError<2e-6,'Exported anatomical geometry differs from independent source palettes');
  if(scenario.id==='female-source-continuity')assert(blendedVertices>0,'Reviewed tissue export failed to retain multiple active weights');
  const first=selected[0],only=serializeAnatomyMotionGLB(model,binding,{visibleSystems:scenario.systems,selectedStructures:[first.mesh.actorIndex+':'+first.part.id],exteriorMode:'hidden'});
  assert.equal(only.receipt.anatomical_structure_count,1);const solo=decodeIndependentGLB(only.bytes);assert.equal(solo.doc.nodes.filter(n=>n.mesh!==undefined&&n.skin!==undefined).length,1,'Hidden exterior remained in export');
  assert.throws(()=>serializeAnatomyMotionGLB(model,binding,{visibleSystems:[]}),/at least one visible/);assert.throws(()=>serializeAnatomyMotionGLB(model,binding,{selectedStructures:['missing']}),/Unknown export structure/);assert.throws(()=>serializeAnatomyMotionGLB(model,binding,{visibleSystems:['invented']}),/Unknown export system/);
  const file=scenario.id+'-anatomy-motion.glb';if(output)await fs.writeFile(path.join(output,file),product.bytes);
  report.cases.push({id:scenario.id,file,bytes:product.bytes.length,sha256:hash(product.bytes),anatomical_structures:selected.length,independently_evaluated_vertices:vertices,blended_vertex_samples:blendedVertices,maximum_error_m:maxError,source_unchanged:true,clock_unchanged:true,samples});
}
report.status='PASS_INDEPENDENT_ANATOMY_GLB_READBACK';if(output)await fs.writeFile(path.join(output,'anatomy-export-qualification.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
