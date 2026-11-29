import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const load=async path=>readFile(new URL(path,import.meta.url),'utf8');
const contract=JSON.parse(await load('../site/ux-capabilities.json'));
test('public tier states are explicit and never imply an unimplemented native product',()=>{
 assert.equal(contract.schema,'oneirifact.public-audience-capabilities/v1');
 assert.deepEqual(contract.audiences,['human','automation','agent']);
 const tiers=new Map(contract.product_tiers.map(t=>[t.id,t]));
 assert.equal(tiers.size,4);
 assert.equal(tiers.get('browser-pwa-spa').status,'AVAILABLE_RESEARCH_PREVIEW');
 for(const name of ['native-mobile','native-desktop','optional-backend'])
  assert.equal(tiers.get(name).status,'NOT_RELEASED'+(name==='optional-backend'?'_AS_PRODUCT':''));
 assert.equal(contract.operation_semantics.mcp,'NOT_PROVIDED_BY_PUBLIC_SITE');
 assert.equal(contract.operation_semantics.api,'NOT_PROVIDED_BY_PUBLIC_SITE');
 assert.equal(contract.operation_semantics.cli,'NOT_PROVIDED_BY_PUBLIC_SITE');
 assert.equal(contract.operation_semantics.multi_actor_concurrency,'NOT_IMPLEMENTED');
});
test('each audience sees grounded site paths and actual browser globals only',async()=>{
 const known=new Set(['motion/','morph/','anatomy/','construction/']);
 const surfaces=contract.browser_interfaces.map(v=>v.url);
 assert.equal(new Set(surfaces).size,surfaces.length);
 assert(contract.browser_interfaces.every(v=>v.human&&v.automation&&v.agent&&v.revision));
 for(const row of contract.browser_interfaces){
  const url=row.url.replace(/#.*$/,'');assert([...known].some(prefix=>url===prefix));
  if(row.js_object) {
   const refs={'window.constructionWorkbench':'../site/construction/construction.mjs','window.bodyShapeStudio':'../site/human/body-shape-studio.js','window.motionStudio':'../site/motion/motion.js','window.oneirifactMotionLanguage':'../site/motion/motion-language-ui.js'};
   assert(refs[row.js_object],'Unknown JS actor contract '+row.js_object);
   assert((await load(refs[row.js_object])).includes(row.js_object));
  }
 }
});
test('scientific and permission boundaries remain held rather than implied accepted',()=>{
 for(const key of ['anatomical_completeness','continuous_surface_contact','tissue_organ_physics','motion_technique'])
  assert.match(contract.scientific_gates[key],/HELD|NOT_ACCEPTED|NOT_SIMULATED/);
 assert.match(contract.operation_semantics.privileged_filesystem,/UNAVAILABLE/);
});
