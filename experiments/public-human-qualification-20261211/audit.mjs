import assert from 'node:assert/strict';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {createHash,webcrypto} from 'node:crypto';
import {summarizeCoverage} from '../../site/anatomy/coverage-model.mjs';
import {buildStageCoverage} from '../../site/anatomy/life-stage-gap.mjs';
import {LIFE_STAGES,lifeStageForAge,anatomyAgeCompatibility} from '../../site/human/life-stages.js';

const raw=await readFile(new URL('../../site/human/anatomy-taxonomy.json',import.meta.url));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const digest=sha(raw);
assert.equal(digest,'a9e0ee6eea54bc9db1990b045ec957aebd7a9585185659c56709d8eb1aff59ba');
assert.equal(Buffer.from(await webcrypto.subtle.digest('SHA-256',raw)).toString('hex'),digest);
assert.equal(createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex'),'9890886ea5b445d007527ec4fce6326fd0b76392');
const taxonomy=JSON.parse(raw);
function audit(t){
 const systems=new Set(t.systems);
 assert.equal(systems.size,15);
 const result={};
 for(const [name,d] of Object.entries(t.datasets)){
  const declared=d.primary_category_counts;
  const counts=new Map(Object.entries(d.source_category_counts));
  const excluded=new Set(d.excluded_from_adult_motion);
  assert.equal(excluded.size,d.excluded_from_adult_motion.length);
  assert([...excluded].every(x=>typeof x==='string'&&x.length));
  assert.equal([...counts.values()].reduce((a,b)=>a+b,0),d.source_nodes);
  let primaryChanges=0,secondary=0;
  for(const [id,c] of Object.entries(d.corrections)){
   assert(!excluded.has(id));
   assert(counts.has(c.source_category));
   assert(systems.has(c.primary_system));
   assert(Array.isArray(c.secondary_systems));
   assert.equal(new Set(c.secondary_systems).size,c.secondary_systems.length);
   for(const v of c.secondary_systems) assert(systems.has(v)&&v!==c.primary_system);
   secondary+=c.secondary_systems.length;
   if(c.source_category!==c.primary_system){
    counts.set(c.source_category,counts.get(c.source_category)-1);
    counts.set(c.primary_system,(counts.get(c.primary_system)??0)+1);
    primaryChanges++;
   }
  }
  for(const k of new Set([...counts.keys(),...Object.keys(declared)])){
   assert((counts.get(k)??0)>=0);
   assert.equal(counts.get(k)??0,declared[k]??0);
  }
  assert.equal(d.source_nodes-excluded.size,d.adult_motion_source_nodes);
  assert.equal(declared.pregnancy_reference??0,excluded.size);
  assert.equal([...systems].reduce((n,k)=>n+(declared[k]??0),0),d.adult_motion_source_nodes);
  assert.equal(d.coverage_status,'PARTIAL_SOURCE_REFERENCE');
  result[name]={sourceRows:d.source_nodes,adultRows:d.adult_motion_source_nodes,excluded:excluded.size,corrections:Object.keys(d.corrections).length,primaryChanges,secondaryMemberships:secondary};
 }
 assert.equal(t.capabilities.anatomical_completeness,'NOT_ESTABLISHED');
 return result;
}
const totals=audit(taxonomy);
assert.equal(totals.male.corrections+totals.female.corrections,250);
const modifications=[
 ['primary_category_swap',t=>{t.datasets.male.primary_category_counts.skeletal--;t.datasets.male.primary_category_counts.muscular++},false],
 ['coordinated_category_swap',t=>{for(const key of ['source_category_counts','primary_category_counts']){t.datasets.male[key].skeletal--;t.datasets.male[key].muscular++}},true],
 ['changed_declared_inventory_digest',t=>t.datasets.male.inventory_sha256='0'.repeat(64),true],
 ['duplicate_exclusion',t=>t.datasets.female.excluded_from_adult_motion[0]=t.datasets.female.excluded_from_adult_motion[1],false],
 ['inflated_completeness',t=>t.capabilities.anatomical_completeness='COMPLETE',false]
];
const accepts=(fn,t)=>{try{fn(t);return true}catch{return false}};
const controls=modifications.map(([id,mutate,expectedLedger])=>{
 const t=structuredClone(taxonomy);mutate(t);
 const ledgerAccepted=accepts(audit,t);
 assert.equal(ledgerAccepted,expectedLedger,id);
 const identityAccepted=sha(Buffer.from(JSON.stringify(t)))===digest;
 assert.equal(identityAccepted,false,id);
 return {id,baselineConsumerAccepted:accepts(summarizeCoverage,t),ledgerAccepted,identityAccepted};
});
assert.notEqual(sha(Buffer.concat([raw,Buffer.from(' ')])),digest);
const stages=buildStageCoverage();assert.equal(stages.length,LIFE_STAGES.length);
assert(stages.every(s=>s.qualified_internal_systems===0));
const samples=new Set(Array.from({length:521},(_,i)=>i/4));
for(const a of [0,1,3,6,10,18,20,40,65,90,130]) for(const q of [a-1e-7,a,a+1e-7]) if(q>=0&&q<=130)samples.add(q);
let mismatch=0,firstMismatch=null;
for(const a of [...samples].sort((a,b)=>a-b)){
 const s=stages.find(x=>x.id===lifeStageForAge(a).id);assert(s);
 if(a<1||a>90)continue;
 const observed=anatomyAgeCompatibility(a).automaticBindingAllowed;
 const wholeBin=s.adult_donor_reference==='PARTIAL_UNREGISTERED_ADULT_REFERENCE';
 if(observed!==wholeBin){mismatch++;firstMismatch??=a;}
}
const receipt={scope:'Exact public metadata and authoring runtime diagnostic; not anatomical completeness, fit or growth validation',taxonomyBytes:raw.length,taxonomySha256:digest,totals,controls,stageSamples:samples.size,wholeBinEligibilityMismatches:mismatch,firstMismatch,infancyProjection:stages.find(s=>s.id==='infancy'),ageQualifiedSystems:stages.map(s=>s.qualified_internal_systems)};
const out=process.argv[2];assert(out);await mkdir(out,{recursive:true});await writeFile(out+'/native-taxonomy.json',JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt));