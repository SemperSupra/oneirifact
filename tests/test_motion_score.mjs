import test from 'node:test';
import assert from 'node:assert/strict';
import {MOTION_STUDIES,MOTION_SCHEMA,PRIMITIVES,STYLE_PRESETS,compileMotion,sampleMotion,scoreToJSON,action,phrase,parallel,sequence,repeat} from '../site/human/motion-language.js';

test('ten independent target scenarios compile deterministically',()=>{
 assert.equal(MOTION_STUDIES.length,10);
 assert.equal(new Set(MOTION_STUDIES.map(s=>s.id)).size,10);
 for(const study of MOTION_STUDIES){
  assert.equal(study.schema,MOTION_SCHEMA);
  const plan=compileMotion(study),again=compileMotion(study);
  assert.equal(scoreToJSON(plan),scoreToJSON(again),study.id);
  assert(plan.duration_s>2&&plan.duration_s<=300,study.id);
  assert(plan.lanes.length>2,study.id);
  assert.equal(plan.coverage.internal_anatomy,'REQUIRES_KINEMATIC_BINDING_AND_TISSUE_SOLVER');
  assert.deepEqual(plan.actors,study.actors);
  const [begin,middle,end]=[0,plan.duration_s/2,plan.duration_s].map(t=>sampleMotion(plan,t));
  assert(begin.active.length>0,study.id);
  assert(middle.active.length>0,study.id);
  assert(end.active.length>0,study.id);
  assert.deepEqual(end.events_elapsed,plan.events,study.id);
  assert.equal(begin.physical_state,'NOT_SOLVED');
  for(const lane of plan.lanes)assert(lane.start_s>=0&&lane.end_s<=plan.duration_s);
  for(const event of plan.events)assert(event.at_s>=0&&event.at_s<=plan.duration_s);
  for(const style of Object.keys(STYLE_PRESETS))assert.equal(compileMotion(study,{style}).style,style);
 }
});
test('semantic coordination uses parallel actors, sequential phrases, repeats and contact events',()=>{
 const paired=compileMotion(MOTION_STUDIES[0]);assert.equal(paired.actors.length,2);
 const at1=sampleMotion(paired,1.5).active;assert(at1.some(x=>x.actor==='lead')&&at1.some(x=>x.actor==='follow'));
 const release=paired.events.find(x=>x.type==='CONTACT_RELEASE');assert(release);
 const horseback=compileMotion(MOTION_STUDIES[5]);
 assert.equal(horseback.lanes.filter(x=>x.primitive==='mount-follow').length,3);
 const stairs=compileMotion(MOTION_STUDIES[8]);assert.equal(stairs.events.filter(x=>x.type==='FOOT_PLANT').length,4);
});
test('validates actor identities, channels, numeric duration and impossible blends',()=>{
 const original=MOTION_STUDIES[0],clone=()=>structuredClone(original);
 let bad=clone();bad.actors=['lead','lead'];assert.throws(()=>compileMotion(bad),/duplicate/);
 bad=clone();bad.props=['lead'];assert.throws(()=>compileMotion(bad),/identity collision/);
 bad=clone();bad.style='moonwalk_fast';assert.throws(()=>compileMotion(bad),/expressive quality/);
 bad=clone();bad.score=phrase('wrong',-1,[]);assert.throws(()=>compileMotion(bad),/duration/);
 bad=clone();bad.score=phrase('bad-channel',1,[action('lead','wrist','reach')]);assert.throws(()=>compileMotion(bad),/channel/);
 bad=clone();bad.score=phrase('bad-target',1,[action('lead','hand.R','grasp','unregistered.ball')]);assert.throws(()=>compileMotion(bad),/unbound target/);
 bad=clone();bad.score=phrase('bad-domain',1,[action('lead','eyes','step')]);assert.throws(()=>compileMotion(bad),/incompatible/);
 bad=clone();bad.score=parallel(phrase('a',1,[action('lead','body','step')]),phrase('b',1,[action('lead','body','turn')]));assert.throws(()=>compileMotion(bad),/conflicting parallel channel/);
 bad=clone();bad.score=repeat(40,phrase('repeat',1,[]));assert.throws(()=>compileMotion(bad),/repeat count/);
 assert.throws(()=>sampleMotion(compileMotion(original),-1),/outside/);
});
test('style is distinct from real mass and physically simulated force',()=>{
 const base=compileMotion(MOTION_STUDIES[2]);
 const graceful=compileMotion(MOTION_STUDIES[2],{style:'graceful'});
 assert.deepEqual(base.lanes,graceful.lanes);
 assert.notDeepEqual(base.style_axes,graceful.style_axes);
 assert.equal(graceful.coverage.constraints,'NOT_SOLVED');
 assert(PRIMITIVES.anatomy.includes('tissue-solve'));
});

test('static preflight rejects exponential empty repeats before allocating work',()=>{
 const tiny=phrase('empty',.001);
 const explosive=repeat(16,repeat(16,repeat(16,repeat(16,tiny))));
 assert.throws(()=>compileMotion({...MOTION_STUDIES[0],score:explosive}),/expanded score budget exceeded/);
 // Empty phrases are intentionally legal; a bounded 512-leaf score must survive.
 const boundary=repeat(16,repeat(16,repeat(2,phrase('empty',.002))));
 const plan=compileMotion({...MOTION_STUDIES[0],score:boundary});
 assert(Math.abs(plan.duration_s-1.024)<1e-9);
 assert.equal(plan.lanes.length,0);
 assert.equal(plan.events.length,0);
 assert.equal(plan.coverage.rendered_animation,'NOT_PRODUCED');
});
test('static preflight accounts for all expanded lanes, event records and source fanout',()=>{
 const lotsOfActions=repeat(16,repeat(16,repeat(3,phrase('step',.002,[action('lead','body','hold')]))));
 assert.throws(()=>compileMotion({...MOTION_STUDIES[0],score:lotsOfActions}),/expanded score budget exceeded/);
 const event={type:'CONTACT_BEGIN',at_s:0,roles:['lead','follow']};
 assert.throws(()=>compileMotion({...MOTION_STUDIES[0],score:phrase('events',1,[],Array(513).fill(event))}),/expanded score budget exceeded/);
 assert.throws(()=>compileMotion({...MOTION_STUDIES[0],score:sequence(...Array.from({length:513},()=>phrase('noop',.002)))}),/invalid composite children/);
 // Exact grammar regression remains deterministic after the bounded preflight.
 for(const study of MOTION_STUDIES){
  const first=compileMotion(study),second=compileMotion(study);
  assert.equal(scoreToJSON(first),scoreToJSON(second));
 }
});
