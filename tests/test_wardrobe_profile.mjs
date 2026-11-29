import assert from 'node:assert/strict';
import {resolveWardrobeProfile,wardrobeActivity,WARDROBE_OUTFITS,WARDROBE_FOOTWEAR} from '../site/human/wardrobe-profile.js';
const design=(gender,presentation,age=30)=>({gender,presentation,shape:{common:{age_years:age}}});
const male=design('man','masculine'),female=design('woman','feminine');
assert.equal(resolveWardrobeProfile({design:male}).outfit,'casual_masculine');
assert.equal(resolveWardrobeProfile({design:female}).outfit,'casual_feminine');
assert.equal(resolveWardrobeProfile({design:male}).footwear,'casual_flats');
assert.equal(resolveWardrobeProfile({design:male,activity:'fitness'}).footwear,'sneakers');
assert.equal(resolveWardrobeProfile({design:male,activity:'fitness'}).outfit,'sport_covered');
assert.equal(resolveWardrobeProfile({design:female,activity:'fitness'}).outfit,'sport_feminine');
assert.equal(resolveWardrobeProfile({design:design('woman','feminine',8),activity:'fitness'}).outfit,'sport_covered');
assert.equal(resolveWardrobeProfile({design:male,activity:'swim'}).outfit,'swim_trunks');
assert.equal(resolveWardrobeProfile({design:female,activity:'swim'}).outfit,'swim_onepiece');
assert.equal(resolveWardrobeProfile({design:design('nonbinary','blended'),activity:'swim'}).outfit,'swim_covered');
assert.equal(resolveWardrobeProfile({design:design('woman','feminine',8),activity:'swim'}).outfit,'swim_covered');
assert.equal(resolveWardrobeProfile({design:{...male,life_profile:{chronological_age_years:12}},activity:'swim'}).outfit,'swim_covered');
assert.equal(resolveWardrobeProfile({design:female,activity:'swim'}).footwear,'barefoot');
assert.equal(resolveWardrobeProfile({design:male,activity:'floor'}).footwear,'barefoot');
for(const profile of [male,design('nonbinary','blended'),design('woman','feminine',8),{...female,life_profile:{chronological_age_years:12}}]){
  const study=resolveWardrobeProfile({design:profile,activity:'footwear_study',sourceFootwear:'Stiletto support proxy'});
  assert.equal(study.footwear,'casual_flats');assert.equal(study.preserveSourceFootwear,false);assert.ok(study.receipt.notes.some(n=>n.includes('does not correct its contacts')));
}
assert.equal(resolveWardrobeProfile({design:female,activity:'footwear_study'}).footwear,'source');
assert.equal(resolveWardrobeProfile({design:design('man','feminine'),activity:'footwear_study'}).footwear,'source','explicit feminine presentation drives the study default');
assert.equal(resolveWardrobeProfile({design:design('woman','feminine',8),activity:'footwear_study',footwear:'source'}).footwear,'source','explicit user choice remains authoritative');
for(const activity of ['casual','fitness','floor','swim','footwear_study']){
  const explicit=resolveWardrobeProfile({design:male,activity,outfit:'swim_onepiece',footwear:'source',sourceFootwear:'Stiletto support proxy'});
  assert.equal(explicit.outfit,'swim_onepiece');assert.equal(explicit.footwear,'source');
  assert.equal(explicit.receipt.outfit_choice,'EXPLICIT');assert.equal(explicit.receipt.footwear_choice,'EXPLICIT');
}
assert.equal(resolveWardrobeProfile({design:design('man','feminine')}).outfit,'casual_feminine','explicit presentation drives clothing; gender does not override it');
assert.equal(wardrobeActivity('swimming_freestyle'),'swim');
assert.equal(wardrobeActivity('stiletto_heel_break'),'footwear_study');
assert.equal(wardrobeActivity('footwear_study'),'footwear_study');
assert.equal(wardrobeActivity('cartwheel'),'floor');
assert.equal(wardrobeActivity('squatting'),'fitness');
assert.equal(wardrobeActivity('walking'),'casual');
for(const id of ['r260:shower-face','r260:shower-scalp','r260:shower-upper','r260:shower-lower','r260:shower-sequence']){assert.equal(wardrobeActivity(id),'swim');assert.equal(resolveWardrobeProfile({design:male,activity:wardrobeActivity(id)}).footwear,'barefoot');}
assert.equal(wardrobeActivity('r260:gait-jog'),'fitness');
assert.equal(wardrobeActivity('r260:gait-run'),'fitness');
assert.equal(wardrobeActivity('r260:gait-walk'),'casual');
for(const request of [{activity:'invented'}, {outfit:'invented'}, {footwear:'stiletto'}, {outfit:null}, {design:design('man','masculine',0)}])assert.throws(()=>resolveWardrobeProfile({design:male,...request}));
assert.ok(Object.isFrozen(WARDROBE_OUTFITS)&&Object.isFrozen(WARDROBE_FOOTWEAR));
console.log('PASS wardrobe activity/profile defaults; explicit selections preserved; no automatic stilettos; source garment IDs only.');
