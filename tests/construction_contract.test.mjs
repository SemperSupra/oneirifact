import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {CONTRACT,REQUEST_SCHEMA,normalizeRequest,defaultRequest,compileRecipe,requestFromSavedSource} from '../site/construction/construction-layout.mjs';
import {parseGLB,composeDisplay,displayPosition,displayRotation} from '../site/construction/construction-display.mjs';
const data=new URL('../site/construction/data/',import.meta.url),baselines={},models={};
for(const id of Object.keys(CONTRACT.recipes)){
 baselines[id]=JSON.parse(await readFile(new URL(id+'-source.json',data)));
 models[id]=parseGLB(await readFile(new URL(id+'.glb',data)));
}
const request=(recipe_id,parameters={})=>({schema:REQUEST_SCHEMA,recipe_id,parameters});
test('all defaults reproduce the archived pinned source scenes exactly',()=>{
 for(const id of Object.keys(baselines))assert.deepEqual(compileRecipe(defaultRequest(id),baselines[id]).scene,baselines[id].scene);
});
test('all 25 independently executed native CLI oracles agree on request, source, BOM and steps',async()=>{
 const oracle=JSON.parse(await readFile(new URL('fixtures/construction-native-oracles.json',import.meta.url)));assert.equal(oracle.cases.length,25);
 for(const row of oracle.cases){const result=compileRecipe(row.request,baselines[row.request.recipe_id]);assert.deepEqual(result.request,row.normalized_request,row.id+' request');assert.deepEqual(result.scene,row.scene,row.id+' source');assert.deepEqual(result.bom,row.bom,row.id+' BOM');assert.deepEqual(result.steps,row.steps,row.id+' steps');}
});
test('all permitted layouts preserve pins, reusable parts, stable identities and budget',()=>{
 const cases=[];for(let courses=1;courses<=6;courses++)for(const pier_spacing_studs of [4,6])cases.push(request('brick_bridge',{courses,pier_spacing_studs}));
 for(const courses of [4,6,8,10,12])cases.push(request('log_cabin',{courses}));for(const scale of [.5,.75,1,1.25,2])cases.push(request('rod_hub_frame',{scale}));
 for(const r of cases){const b=baselines[r.recipe_id],before=JSON.stringify(b),out=compileRecipe(r,b);assert.equal(JSON.stringify(b),before);assert(out.scene.instances.length<=32);assert.equal(new Set(out.scene.instances.map(p=>p.id)).size,out.scene.instances.length);
  assert.equal(out.bom.reduce((n,row)=>n+row.count,0),out.scene.instances.length);assert.equal(out.steps.flatMap(s=>s.instance_ids).length,out.scene.instances.length);
  const pins=new Map(b.scene.instances.map(p=>[p.definition_id,p.definition_hash]));for(const p of out.scene.instances)assert.equal(p.definition_hash,pins.get(p.definition_id));
  assert.equal(out.checks.physical_fit,'NOT_QUALIFIED');assert.equal(out.checks.mesh_clearance,'NOT_QUALIFIED');
 }
});
test('strict request rejects ambiguous, nonfinite and unsupported input',()=>{
 for(const bad of [null,[],{},request('unknown'),{...request('brick_bridge'),extra:true},{...request('brick_bridge'),parameters:null},request('brick_bridge',{courses:null}),request('brick_bridge',{courses:'3'}),request('brick_bridge',{courses:2.5}),request('brick_bridge',{courses:7}),request('brick_bridge',{courses:0}),request('brick_bridge',{pier_spacing_studs:5}),request('brick_bridge',{stud_size:8}),request('log_cabin',{courses:5}),request('log_cabin',{courses:14}),request('rod_hub_frame',{scale:0}),request('rod_hub_frame',{scale:-1}),request('rod_hub_frame',{scale:NaN}),request('rod_hub_frame',{scale:Infinity}),request('rod_hub_frame',{scale:2.01})])assert.throws(()=>normalizeRequest(bad));
});
test('source-to-display basis and XYZ order match actual producer transforms',()=>{
 for(const [id,b] of Object.entries(baselines)){
  const nodes=new Map(models[id].document.nodes.map(n=>[n.name,n]));
  for(const p of b.scene.instances){const n=nodes.get(p.id),t=displayPosition(p.transform.translation),q=displayRotation(p.transform.rotation);
   for(let i=0;i<3;i++)assert(Math.abs(t[i]-(n.translation||[0,0,0])[i])<1e-8,id+': translation '+p.id);
   const actual=n.rotation||[0,0,0,1],sign=q.reduce((s,v,i)=>s+v*actual[i],0)<0?-1:1;
   for(let i=0;i<4;i++)assert(Math.abs(q[i]*sign-actual[i])<2e-7,id+': rotation '+p.id);
  }
 }
});
test('display variants preserve every binary geometry byte and definition identity',()=>{
 const hash=x=>createHash('sha256').update(x).digest('hex');
 for(const id of Object.keys(baselines)){
  const out=compileRecipe(defaultRequest(id),baselines[id]),model=models[id],before=JSON.stringify(model.document);
  for(const explode of [0,.4,1]){const display=composeDisplay(model,out,{explode,selected:out.scene.instances[0].id}),decoded=parseGLB(display.bytes);assert.equal(hash(decoded.binary),hash(model.binary));assert.equal(decoded.document.nodes.length,out.scene.instances.length);assert.deepEqual(decoded.document.accessors,model.document.accessors);assert.deepEqual(decoded.document.bufferViews,model.document.bufferViews);for(const n of decoded.document.nodes)assert.equal(n.extras.oneirifact_definition_hash,out.scene.instances.find(p=>p.id===n.name).definition_hash);}
  assert.equal(JSON.stringify(model.document),before);
  assert.equal(composeDisplay(model,out,{selected:out.scene.instances[0].id,isolate:true}).document.nodes.length,1);
  assert.throws(()=>composeDisplay(model,out,{selected:'missing'}));assert.throws(()=>composeDisplay(model,out,{explode:1.1}));assert.throws(()=>composeDisplay(model,out,{isolate:true}));
 }
});
test('malformed or substituted GLB fails before display',()=>{
 assert.throws(()=>parseGLB(new Uint8Array(32)));const g=models.brick_bridge,result=compileRecipe(defaultRequest('brick_bridge'),baselines.brick_bridge);
 const broken={...g,document:JSON.parse(JSON.stringify(g.document))};broken.document.nodes.forEach(n=>n.extras.oneirifact_definition_hash='sha256:'+'0'.repeat(64));assert.throws(()=>composeDisplay(broken,result));
});
test('all repeated instances have byte-identical reusable local mesh data',()=>{
 const hash=x=>createHash('sha256').update(x).digest('hex');
 for(const model of Object.values(models)){const seen=new Map(),accessor=id=>{const a=model.document.accessors[id],v=model.document.bufferViews[a.bufferView];return [a.count,a.type,a.componentType,hash(model.binary.subarray((v.byteOffset||0)+(a.byteOffset||0),(v.byteOffset||0)+v.byteLength))].join(':');};
  for(const node of model.document.nodes){const key=node.extras.oneirifact_definition_id+'@'+node.extras.oneirifact_definition_hash,signature=model.document.meshes[node.mesh].primitives.map(p=>Object.entries(p.attributes).sort().map(([k,v])=>k+accessor(v)).join('|')+'|'+accessor(p.indices)).join(';');if(seen.has(key))assert.equal(signature,seen.get(key));else seen.set(key,signature);}
 }
});
test('saved recipe imports preserve source and reject edited geometry instead of discarding it',()=>{
 const baseline=baselines.brick_bridge,result=compileRecipe(defaultRequest('brick_bridge'),baseline),bundle={schema:'oneirifact.construction-source-bundle/v1',request:result.request,scene:result.scene,components:result.components};assert.deepEqual(requestFromSavedSource(bundle,baseline),result.request);
 const edited=structuredClone(bundle);edited.scene.instances[0].transform.translation[0]+=.001;assert.throws(()=>requestFromSavedSource(edited,baseline),/outside the bounded recipe/);
 const geometry=structuredClone(bundle);geometry.components.brick_2x2.graph.features[0].params.width+=.001;assert.throws(()=>requestFromSavedSource(geometry,baseline),/outside the bounded recipe/);
});
