// Local catalog/diagnostic preflight. Actual GPU/media checks remain smoke_motion.mjs.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
import {loadLockedMotionCatalogs,assertMotionProductIdentities,assertMotionOracleProducts,MOTION_SOURCE_GROUPS,NATIVE_DIAGNOSTIC_METRIC_KEYS} from './motion_catalog_contract.mjs';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),site=path.resolve(process.argv[2]||path.join(root,'site')),out=process.argv[3]&&path.resolve(process.argv[3]);
const lock=JSON.parse(await readFile(path.join(root,'gallery/motion-release-lock.json'),'utf8')),nativeLock=JSON.parse(await readFile(path.join(root,'gallery/r260-motion-release-lock.json'),'utf8'));
assert.deepEqual(lock.packs.slice(4),nativeLock.packs,'Activate the exact separately qualified native release entries');
const loaded=await loadLockedMotionCatalogs(site,lock),products=loaded.products;
const oracle={source_products:products.map(p=>({id:p.id,model_path:p.base_url+p.assets.model.path,model_sha256:p.assets.model.sha256,animation_names:p.clips.map(c=>c.animation_name),actor_count:p.actors.length}))};
assertMotionOracleProducts(oracle,products);
const negatives=[];
function reject(name,operation){assert.throws(operation);negatives.push({name,status:'REJECTED'});}
reject('missing native study',()=>assertMotionProductIdentities(products.slice(0,-1)));
reject('same-count duplicate substitution',()=>assertMotionProductIdentities([...products.slice(0,-1),products.at(-2)]));
reject('same-count unknown study substitution',()=>assertMotionProductIdentities([...products.slice(0,-1),{id:'r260-unqualified-replacement-v1'}]));
for(const [field,value] of [['model_sha256','0'.repeat(64)],['model_path','data/wrong/model.glb'],['animation_names',['wrong_clip']],['actor_count',99]]){
  const changed=structuredClone(oracle);changed.source_products.at(-1)[field]=value;
  reject('oracle '+field+' mismatch',()=>assertMotionOracleProducts(changed,products));
}

// Exercise the actual measurement-panel function with the exact locked catalog.
// This checks value/label selection without claiming browser layout or WebGL coverage.
const source=await readFile(path.join(site,'motion/motion.js'),'utf8'),start=source.indexOf('function measuredLimits(p){'),end=source.indexOf('\nfunction details(p){',start);assert(start>=0&&end>start);
function element(tag,text){return {tag,textContent:text??'',hidden:false,dataset:{},children:[],classList:{toggle(){}},replaceChildren(...nodes){this.children=nodes;},append(...nodes){this.children.push(...nodes);}};}
const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,element('div'));return elements.get(id);};
const measuredLimits=vm.runInNewContext('('+source.slice(start,end)+')',{$:get,el:element});
const diagnostics=[];
for(const p of products){
  measuredLimits(p);
  assert.equal(get('measurements').hidden,!p.measured_limits);
  if(!MOTION_SOURCE_GROUPS.r260.includes(p.id))continue;
  assert.deepEqual(p.qualification,{transport:'PASS',realism:'HOLD_AUTHORED_KINEMATICS',contact:'FAIL_DIAGNOSTIC',physics:'NOT_SIMULATED',retarget:'NOT_APPLICABLE_ORIGINAL_AUTHORED_TARGETS'});
  assert.equal(p.technique_disposition,'NOT_ACCEPTED');assert.equal(p.measured_limits.technique,'NOT_ACCEPTED');
  const expectedKeys=NATIVE_DIAGNOSTIC_METRIC_KEYS.filter(key=>key.split('.').reduce((value,k)=>value?.[k],p.measured_limits.metrics)!=null),fields=get('measurement-grid').children.filter(n=>n.tag==='dd');
  assert.deepEqual(fields.map(n=>n.dataset.metric),expectedKeys,'Native metric coverage '+p.id);
  for(const field of fields){const expected=field.dataset.metric.split('.').reduce((value,k)=>value[k],p.measured_limits.metrics);assert.deepEqual(JSON.parse(String(field.dataset.value)),expected,'Exact diagnostic '+p.id+': '+field.dataset.metric);}
  assert.match(get('contact-note').textContent,/diagnostic failed/);
  assert.match(get('measurement-note').textContent,/not penetration depths/);
  assert(!get('measurement-note').textContent.includes('Palm tracking measures'),'An absent legacy palm diagnostic must not create a palm-contact claim');
  assert.equal(get('measurement-note').textContent.includes('Contact-intent tracking measures'),Number.isFinite(p.measured_limits.metrics.max_declared_contact_intent_distance_m));
  assert(p.assets.evidence.some(asset=>asset.path.endsWith('/surface-crossing.json')));
  diagnostics.push({id:p.id,fields:fields.length,contact:p.qualification.contact,technique:p.technique_disposition,values_match_locked_catalog:true});
}
for(const [field,value] of [['max_ik_target_error_m',NaN],['palmar_down_cosine_range',[0,Infinity]],['elbow_flexion_deg_range',[90,10]]]){
  const p=structuredClone(products.at(-1));p.measured_limits.metrics[field]=value;reject('invalid diagnostic '+field,()=>measuredLimits(p));
}
assert.equal(diagnostics.length,12);
const report={schema:'oneirifact.motion-catalog-activation-preflight/v1',status:'PASS_LOCAL_CATALOG_AND_DIAGNOSTICS',census:loaded.census,groups:MOTION_SOURCE_GROUPS,diagnostics,negative_controls:negatives,browser_qualification:'NOT_RUN',public_activation:'NOT_PERFORMED'};
if(out){await mkdir(out,{recursive:true});await writeFile(path.join(out,'motion-catalog-preflight.json'),JSON.stringify(report,null,2)+'\n');}
console.log(JSON.stringify({status:report.status,census:loaded.census,diagnostics:diagnostics.length,negativeControls:negatives.length}));
