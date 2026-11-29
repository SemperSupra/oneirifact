// Exact release membership. A duplicate or replacement cannot satisfy this census.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';

export const MOTION_PACK_PACKAGE_IDS=Object.freeze({
  'motion-r253-v2':Object.freeze([
    'r245-female155flat','r245-female185stiletto','r245-male155stiletto','r245-male185flat',
    'r245-maleolderflat','r245-male155flat','r245-male185stiletto','r245-female155stiletto',
    'r245-female185flat','r248-female155flat','r248-maleolderflat','r247-male155flat-07-01',
    'r247-male185flat-07-01','r247-male155flat-13-01','r247-male185flat-13-01',
    'r246-male155flat','r246-female185flat'
  ]),
  'r255-support-events-v2':Object.freeze([
    'r255-backward-fall-v2','r255-slip-fall-v2','r255-stiletto-heel-break-v2','r255-trip-fall-v2'
  ]),
  'r255-acrobatics-combat-v2':Object.freeze([
    'r255-cartwheel-v2','r255-judo-partner-throw-v2','r255-karate-sequence-v2',
    'r255-somersault-v2','r255-wrestling-partner-takedown-v2'
  ]),
  'r255-exercise-dance-v2':Object.freeze([
    'r255-dance-steps-v2','r255-diagnostic-poses-v2','r255-push-up-v2','r255-sit-up-v2'
  ]),
  'r260-swimming-strokes-v1':Object.freeze([
    'r260-swimming-backstroke-v1','r260-swimming-breaststroke-v1',
    'r260-swimming-butterfly-v1','r260-swimming-front-crawl-v1'
  ]),
  'r260-partner-contact-studies-v1':Object.freeze([
    'r260-partner-handshake-v1','r260-partner-high-five-v1','r260-partner-object-handoff-v1',
    'r260-partner-shared-carry-v1','r260-partner-side-step-dance-v1'
  ]),
  'r260-technique-exercise-v1':Object.freeze([
    'r260-push-up-v1','r260-push-up-fingertips-v1','r260-push-up-fists-v1'
  ])
});
export const MOTION_SOURCE_GROUPS=Object.freeze(Object.fromEntries(
  [['legacy',['motion-r253-v2']],['r255',Object.keys(MOTION_PACK_PACKAGE_IDS).filter(p=>p.startsWith('r255-'))],['r260',Object.keys(MOTION_PACK_PACKAGE_IDS).filter(p=>p.startsWith('r260-'))]]
    .map(([group,packs])=>[group,Object.freeze(packs.flatMap(p=>MOTION_PACK_PACKAGE_IDS[p]))])
));
export const NATIVE_DIAGNOSTIC_METRIC_KEYS=Object.freeze([
  'max_ik_target_error_m','max_declared_contact_intent_distance_m','minimum_whole_skin_y_m',
  'minimum_interpolated_whole_skin_y_m','max_limb_length_drift_m','max_intermediate_relative_rotation_error_rad',
  'max_root_speed_m_s','palmar_down_cosine_range','elbow_flexion_deg_range',
  'surface_crossing_summary.samples','surface_crossing_summary.proper_crossing_pairs',
  'surface_crossing_summary.self_crossing_pairs','surface_crossing_summary.inter_participant_crossing_pairs',
  'surface_crossing_summary.body_object_crossing_pairs'
]);
const sorted=values=>[...values].sort();
export function assertMotionProductIdentities(products,label='motion products'){
  const actual=products.map(p=>p.id),expected=Object.values(MOTION_PACK_PACKAGE_IDS).flat();
  assert.deepEqual(sorted(actual),sorted(expected),label+' must contain exactly the 42 released study identities');
  return Object.fromEntries(Object.entries(MOTION_SOURCE_GROUPS).map(([group,ids])=>[group,actual.filter(id=>ids.includes(id)).length]));
}
export async function loadLockedMotionCatalogs(site,releaseLock){
  assert.equal(releaseLock.schema,'oneirifact.motion-browser-releases/v1');
  assert.deepEqual(releaseLock.packs.map(p=>p.pack_id),Object.keys(MOTION_PACK_PACKAGE_IDS),'Exact seven release identities and order');
  const index=JSON.parse(await readFile(path.join(site,'motion/catalogs.json'),'utf8'));
  assert.equal(index.schema,'oneirifact.motion-browser-index/v1');
  assert.deepEqual(index.packs.map(p=>p.pack_id),releaseLock.packs.map(p=>p.pack_id),'Restored index and release lock membership');
  const packs=[];
  for(const [i,locked] of releaseLock.packs.entries()){
    const entry=index.packs[i];
    assert.deepEqual(entry,{pack_id:locked.pack_id,catalog:`data/${locked.pack_id}/catalog.json`,base_url:`data/${locked.pack_id}/`,archive_url:`https://github.com/${locked.repository}/releases/download/${locked.tag}/${locked.asset}`,archive_sha256:locked.sha256},'Restored release identity '+locked.pack_id);
    const catalog=JSON.parse(await readFile(path.join(site,'motion',entry.catalog),'utf8'));
    assert.equal(catalog.pack_id,locked.pack_id);
    assert.deepEqual(sorted(catalog.packages.map(p=>p.id)),sorted(MOTION_PACK_PACKAGE_IDS[locked.pack_id]),'Exact study identities in '+locked.pack_id);
    assert.equal(catalog.packages.length,locked.packages);
    assert.equal(catalog.packages.flatMap(p=>p.clips).filter(c=>c.preview).length,locked.previews);
    packs.push({entry,locked,catalog});
  }
  const products=packs.flatMap(({entry,catalog})=>catalog.packages.map(p=>({...p,pack_id:entry.pack_id,base_url:entry.base_url})));
  const groups=assertMotionProductIdentities(products,'locked catalogs');
  assert.deepEqual(groups,{legacy:17,r255:13,r260:12});
  const census={...groups,packages:products.length,previews:products.flatMap(p=>p.clips).filter(c=>c.preview).length,actors:products.reduce((n,p)=>n+p.actors.length,0)};
  assert.deepEqual(census,{legacy:17,r255:13,r260:12,packages:42,previews:57,actors:49});
  return {packs,products,census};
}
export function assertMotionOracleProducts(oracle,products){
  assertMotionProductIdentities(oracle.source_products,'independent position oracle');
  for(const observed of oracle.source_products){
    const expected=products.find(p=>p.id===observed.id);
    assert.equal(observed.model_path,expected.base_url+expected.assets.model.path,'Oracle model path '+observed.id);
    assert.equal(observed.model_sha256,expected.assets.model.sha256,'Oracle model digest '+observed.id);
    assert.deepEqual(observed.animation_names,expected.clips.map(c=>c.animation_name),'Oracle named clips '+observed.id);
    assert.equal(observed.actor_count,expected.actors.length,'Oracle actor count '+observed.id);
  }
}
