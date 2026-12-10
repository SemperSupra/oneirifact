import test from 'node:test';import assert from 'node:assert/strict';import {buildStageCoverage} from '../site/anatomy/life-stage-gap.mjs';import {LIFE_STAGES,LIFE_STAGE_BOUNDS,anatomyAgeCompatibility} from '../site/human/life-stages.js';
test('eight source-defined stages are not invented internal anatomy',()=>{const rows=buildStageCoverage();assert.equal(rows.length,8);assert.equal(rows[0].id,'infancy');assert.equal(rows[0].exterior_state,'NOT_SOURCE_SUPPORTED');assert.equal(rows[1].exterior_overlap[0],1);assert.deepEqual(rows.at(-1).exterior_overlap,[65,90]);assert(rows.every(x=>x.qualified_internal_systems===0&&x.age_qualified_internal_atlas==='NOT_AVAILABLE'));assert.equal(rows.filter(x=>x.adult_donor_reference==='PARTIAL_UNREGISTERED_ADULT_REFERENCE').length,3);});
test('source morph bounds and developmental stage integrity fail closed',()=>{assert.equal(LIFE_STAGES.length,8);assert.deepEqual(LIFE_STAGE_BOUNDS.age_years,[1,90]);assert.throws(()=>buildStageCoverage(LIFE_STAGES,{age_years:[0,90]}),/range drift/);const duplicate=structuredClone(LIFE_STAGES);duplicate[1].id=duplicate[0].id;assert.throws(()=>buildStageCoverage(duplicate),/Unverified stage/);});
test('render contract remains explicit about sex and gender and missing age-specific organs',()=>{const rows=buildStageCoverage();assert(rows.every(x=>x.sex_characteristic_interpolation==='NOT_QUALIFIED'));assert(rows.every(x=>x.adult_donor_reference!=='COMPLETE'));});

test('exterior overlap preserves the exclusive infancy boundary and inclusive source endpoint',()=>{
  const rows=buildStageCoverage();
  assert.equal(rows[0].exterior_overlap,null);
  assert.equal(rows[0].adult_donor_reference,'NO_SUPPORTED_EXTERIOR');
  assert.equal(rows[1].exterior_upper_inclusive,false);
  assert.deepEqual(rows.at(-1).exterior_overlap,[65,90]);
  assert.equal(rows.at(-1).exterior_upper_inclusive,true);
});

test('adolescence reflects the adult-reference gate without implying age-matched organs',()=>{
  const rows=buildStageCoverage();
  assert.equal(rows.find(row=>row.id==='adolescence').adult_donor_reference,'MIXED_EXPLICIT_COMPARISON_AND_ADULT_REFERENCE');
  for(const age of [...Array.from({length:90},(_,i)=>i+1),17.999,18.001,19.999]){
    const row=rows.find(row=>row.stage_start<=age && age<row.stage_end_exclusive);
    const allowed=row.adult_donor_reference==='PARTIAL_UNREGISTERED_ADULT_REFERENCE'
      || (row.adult_donor_reference==='MIXED_EXPLICIT_COMPARISON_AND_ADULT_REFERENCE' && age>=18);
    assert.equal(allowed,anatomyAgeCompatibility(age).automaticBindingAllowed, String(age));
    assert.equal(row.qualified_internal_systems,0);
  }
});
