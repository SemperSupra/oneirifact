/* Small control-flow/validation witnesses. DOM and GPU allocation are stubbed;
 * this does not claim browser/WebGL execution. Detail masks use a real pinned GLB.
 * node tests/test_motion_robustness.mjs site/motion/data
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {MotionRenderer} from '../site/motion/motion-renderer.js';
import {MotionModel,IDENTITY} from '../site/motion/motion-runtime.js';
import {ANATOMY_BINDING_VERSION,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {createDetailUI} from '../site/motion/motion-detail-ui.js';
import {readMotionFixture} from './motion_fixture.mjs';

function bindingFixture(){return {receipt:{schema:ANATOMY_BINDING_VERSION,dataset:'male',actorIndex:0},meshes:[{skin:0,actorIndex:0,referenceDataset:'male',skinningMode:'RIGID_COMPONENT',count:3,weightSets:1,position:new Float32Array([0,0,0,1,0,0,0,1,0]),normals:new Float32Array([0,0,1,0,0,1,0,0,1]),sourcePositions:new Float64Array([0,0,0,1,0,0,0,1,0]),indices:new Uint32Array([0,1,2]),joints:[new Uint16Array(12)],weights:[new Float32Array([1,0,0,0,1,0,0,0,1,0,0,0])],sourceIds:['FJ1297'],system:'sensory',memberships:['sensory'],color:[.4,.3,.2,1],parts:[{id:'FJ1297',skinningMode:'RIGID_COMPONENT',firstVertex:0,vertexCount:3,firstIndex:0,indexCount:3,attachment:{joint:0}}]}]};}
const rigidModel={skins:[{joints:[0,1]}],palettes:[new Float32Array([...IDENTITY,...IDENTITY])]},oldBinding={previous:true};let allocations=0;
const renderer=Object.assign(Object.create(MotionRenderer.prototype),{model:rigidModel,anatomy:oldBinding,gl:{createVertexArray(){allocations++;throw Error('ALLOCATION_WITNESS');},bindVertexArray(){}}});
const corruptions=[
  ['old binding schema',b=>b.receipt.schema='oneirifact.reference-kinematics/v2',/current reviewed reference binding/],
  ['unknown skinning mode',b=>b.meshes[0].skinningMode='UNREVIEWED',/Unknown anatomical skinning mode/],
  ['mismatched part mode',b=>b.meshes[0].parts[0].skinningMode='REVIEWED_AXIAL_LBS',/source part ranges or modes differ/],
  ['two declared sets',b=>b.meshes[0].weightSets=2,/Invalid anatomical binding arrays/],
  ['second joint set',b=>b.meshes[0].joints.push(new Uint16Array(12)),/Invalid anatomical binding arrays/],
  ['second weight set',b=>b.meshes[0].weights.push(new Float32Array(12)),/Invalid anatomical binding arrays/],
  ['truncated joint array',b=>b.meshes[0].joints[0]=new Uint16Array(8),/Invalid anatomical binding arrays/],
  ['oversized joint array',b=>b.meshes[0].joints[0]=new Uint16Array(16),/Invalid anatomical binding arrays/],
  ['truncated weight array',b=>b.meshes[0].weights[0]=new Float32Array(8),/Invalid anatomical binding arrays/],
  ['oversized weight array',b=>b.meshes[0].weights[0]=new Float32Array(16),/Invalid anatomical binding arrays/],
  ['mixed weights',b=>b.meshes[0].weights[0].set([.5,.5,0,0]),/undeclared extra influence slots/],
  ['invalid joint',b=>b.meshes[0].joints[0][0]=2,/Invalid anatomical skin joint or weight/]
];
for(const [name,mutate,expected] of corruptions){const binding=bindingFixture();mutate(binding);assert.throws(()=>renderer.attachAnatomy(binding),expected,name);assert.equal(allocations,0,'Rejected before GPU allocation: '+name);assert.equal(renderer.anatomy,oldBinding);}
const valid=bindingFixture();assert.throws(()=>renderer.attachAnatomy(valid),/ALLOCATION_WITNESS/);assert.equal(allocations,1);
// A source part may contain separately rigid connected components. One set per
// vertex remains the contract; this guard must not demand one joint per part.
const component=bindingFixture();component.meshes[0].joints[0][4]=1;component.meshes[0].parts[0].componentAttachments=[{componentIndex:0,localVertexIndices:[1],joint:1}];assert.throws(()=>renderer.attachAnatomy(component),/ALLOCATION_WITNESS/);assert.equal(allocations,2);

class Element{
  constructor(tag='div'){this.tagName=tag;this.children=[];this.listeners=new Map();this.dataset={};this.value='';this.checked=false;this.hidden=false;this.attributes={};this.textContent='';}
  append(...children){this.children.push(...children)}
  replaceChildren(...children){this.children=[...children]}
  setAttribute(name,value){this.attributes[name]=String(value)}
  addEventListener(name,fn){if(!this.listeners.has(name))this.listeners.set(name,[]);this.listeners.get(name).push(fn)}
  querySelectorAll(tag){return this.children.flatMap(child=>[...(child.tagName===tag?[child]:[]),...(child.querySelectorAll?.(tag)||[])])}
}
function fakeDOM(){const nodes=new Map();return {nodes,getElementById(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id)},createElement(tag){return new Element(tag)},addEventListener(){},dispatchEvent(){}};}

// Execute the actual application control flow, replacing only import providers
// and browser services. The injected pose failure comes from the real rigidity
// guard, and the test follows the production tick, seek and Play handlers.
const dom=fakeDOM(),scheduled=[],cancelled=[],badModel={...rigidModel,palettes:[rigidModel.palettes[0].slice()]};badModel.palettes[0][0]=1.1;
const context=vm.createContext({document:dom,window:{},console,URL,URLSearchParams,history:{replaceState(){}},location:{search:'',href:'http://localhost/motion/'},performance:{now:()=>1000},fetch:()=>new Promise(()=>{}),IntersectionObserver:class{observe(){}disconnect(){}},createAnatomyControls:()=>({}),createDetailUI:()=>({}),createMorphologyUI:()=>({}),createActivityUI:()=>({}),createContactReviewUI:()=>({}),cancelAnimationFrame:id=>cancelled.push(id),requestAnimationFrame:fn=>{const id=scheduled.length+100;scheduled.push({id,fn});return id},throwingRenderer:{pose(){assertRigidAnatomyPose(badModel,valid)}}});
const source=(await fs.readFile(new URL('../site/motion/motion.js',import.meta.url),'utf8')).replace(/^import .*;\n/gm,'');new vm.Script(source,{filename:'motion.js'}).runInContext(context);
dom.getElementById('speed').value='1';dom.getElementById('loop').checked=true;
vm.runInContext("state.renderer=throwingRenderer;state.clip={animation_name:'guard',duration_s:4};state.playing=true;state.raf=87;state.last=1000;tick(1030)",context);
assert.equal(vm.runInContext('state.playing',context),false);assert.equal(vm.runInContext('state.raf',context),null);assert.deepEqual(cancelled,[87]);assert.equal(scheduled.length,0);assert.equal(dom.getElementById('play').textContent,'Play');assert.equal(dom.getElementById('status').dataset.state,'error');assert.match(dom.getElementById('status').textContent,/Nonrigid source joint palette/);
dom.getElementById('seek').value='.8';vm.runInContext('state.playing=true;state.raf=88',context);assert.doesNotThrow(()=>dom.getElementById('seek').oninput());assert.equal(vm.runInContext('state.playing',context),false);assert.equal(vm.runInContext('state.raf',context),null);assert.deepEqual(cancelled,[87,88]);
let successfulPoses=0;context.recoveredRenderer={pose(){successfulPoses++}};vm.runInContext('state.renderer=recoveredRenderer',context);dom.getElementById('play').onclick();assert.equal(scheduled.length,1);scheduled[0].fn(1050);assert.equal(successfulPoses,1);assert.equal(vm.runInContext('state.playing',context),true);assert.equal(vm.runInContext('state.poseError',context),null);assert.equal(dom.getElementById('status').dataset.state,'ready');assert.equal(scheduled.length,2);

// Invalid API calls must not poison the private settings/color stores. A later
// ordinary refresh and another valid edit must still work on actual source data.
const originalDocument=globalThis.document,originalOption=globalThis.Option;globalThis.document=fakeDOM();globalThis.Option=class extends Element{constructor(text,value){super('option');this.textContent=text;this.value=value}};
try{
  const model=new MotionModel(await readMotionFixture(process.argv[2]||'site/motion/data','r245-male185flat.glb')),sourceBytes=Buffer.from(model.buffer).toString('base64');
  const state={loadToken:1,selected:{actors:[{id:'male185flat',sex_variant:'male'}],assets:{model:{sha256:'test-fixture'}}},renderer:{model,anatomy:null,systemVisibility:new Map([['sensory',true]]),anatomyPartSelection:null,exteriorMode:'ghost',upload(){},draw(){},attachAnatomy(binding){this.anatomy=binding}},baseAnatomyBinding:null};
  const ui=createDetailUI({state,load3d:async()=>{throw Error('Unexpected source load')}});ui.reset();
  await ui.applyDetailPose({leftHand:'fist'},0);const before=JSON.stringify([...model.poseOverrides]);
  await assert.rejects(()=>ui.applyDetailPose({leftHand:'unknown'},0),/hand preset/);assert.equal(JSON.stringify([...model.poseOverrides]),before);await ui.refreshModel();assert.equal(JSON.stringify([...model.poseOverrides]),before);
  await assert.rejects(()=>ui.applyDetailPose({jawOpenDeg:99},0),/bounded/);await assert.rejects(()=>ui.applyDetailPose({},3),/valid source actor/);await ui.applyDetailPose({rightHand:'point'},0);assert.equal(model.poseOverrides.size,15);
  await assert.rejects(()=>ui.setIrisColor(0,'L','bad-color'),/iris color/);await assert.rejects(()=>ui.setIrisColor(3,'L','blue'),/valid source actor/);await ui.setIrisColor(0,'L','blue');
  const base=bindingFixture();state.baseAnatomyBinding=base;state.renderer.anatomy=base;await ui.refreshAnatomy();assert.equal(state.renderer.anatomy.receipt.appearance.actor_colors[0].L,'blue');
  const colored=state.renderer.anatomy;await assert.rejects(()=>ui.setIrisColor(0,'L','bad-color'),/iris color/);assert.equal(state.renderer.anatomy,colored);
  await assert.rejects(()=>ui.setIrisColor(0,'R','green'),/source geometry missing/);await ui.refreshAnatomy();assert.equal(state.renderer.anatomy.receipt.appearance.actor_colors[0].R,undefined,'Missing source geometry must not commit color');
  const stale=ui.setIrisColor(0,'L','green');state.loadToken++;await assert.rejects(()=>stale,/selected study changed/);await ui.refreshAnatomy();assert.equal(state.renderer.anatomy.receipt.appearance.actor_colors[0].L,'blue');
  await ui.setIrisColor(0,'L','#123abc');assert.equal(state.renderer.anatomy.receipt.appearance.actor_colors[0].L,'#123abc');await ui.setIrisColor(0,'L','source');assert.equal(state.renderer.anatomy.receipt.appearance.actor_colors[0].L,undefined);
  await ui.applyDetailPose({},0);assert.equal(model.poseOverrides.size,0);assert.equal(Buffer.from(model.buffer).toString('base64'),sourceBytes);ui.reset();
}finally{globalThis.document=originalDocument;globalThis.Option=originalOption;}
console.log(JSON.stringify({status:'PASS_BOUNDED_ROBUSTNESS',anatomy_layout_negatives:corruptions.length,rejection_before_gpu_allocation:true,component_rigid_layout_supported:true,rigidity_error_stops_tick_and_seek:true,playback_recovers_after_valid_pose:true,invalid_detail_and_iris_inputs_do_not_poison_state:true,source_glb_unchanged:true,browser_or_gpu_execution:'NOT_TESTED'},null,2));
