import test from 'node:test';
import assert from 'node:assert/strict';
import {SECONDARY_MOTION_SCHEMA,secondaryMotionIntent} from '../site/human/secondary-motion.js';

test('all five generated families share a deterministic typed full-body breath scaffold',()=>{
 for(const family of ['Support','Swimming','Partners','Locomotion','Hygiene']){
  const before=secondaryMotionIntent({family,normalizedTime:0,duration_s:4});
  const peak=secondaryMotionIntent({family,normalizedTime:.25,duration_s:4});
  const end=secondaryMotionIntent({family,normalizedTime:1,duration_s:4});
  assert.equal(before.schema,SECONDARY_MOTION_SCHEMA);
  assert.equal(peak.physical_status,'NOT_SIMULATED');
  assert.equal(peak.channels.length,3);
  assert.deepEqual(peak.channels.map(c=>c.node),['spine01','neck01','jaw']);
  assert(peak.channels.every(c=>c.axis.length===3&&Number.isFinite(c.angle_deg)));
  assert(peak.channels.some(c=>Math.abs(c.angle_deg)>.025));
  assert(peak.unresolved.includes('diaphragm excursion and pressure'));
  for(let i=0;i<3;i++)assert(Math.abs(before.channels[i].angle_deg)<1e-12&&Math.abs(end.channels[i].angle_deg)<1e-12);
  assert.deepEqual(peak,secondaryMotionIntent({family,normalizedTime:.25,duration_s:4}));
 }
});
test('eight second washing phrase has two quiet independent respiratory cycles',()=>{
 const samples=[0,.125,.25,.375,.5,.625,.75,.875,1].map(normalizedTime=>secondaryMotionIntent({family:'Hygiene',normalizedTime,duration_s:8}));
 assert(samples.every(p=>p.cycles===2));
 assert(samples[1].channels[0].angle_deg>0&&samples[3].channels[0].angle_deg<0);
 assert(Math.abs(samples[4].channels[0].angle_deg)<1e-12);
 assert(Math.abs(samples[8].channels[0].angle_deg)<1e-12);
});
test('deliberately controlled motion retains reduced but nonzero independent breath',()=>{
 const free=secondaryMotionIntent({family:'Partners',normalizedTime:.25,duration_s:4,control:0});
 const controlled=secondaryMotionIntent({family:'Partners',normalizedTime:.25,duration_s:4,control:1});
 assert(controlled.channels[0].angle_deg>0);
 assert(controlled.channels[0].angle_deg<free.channels[0].angle_deg*.2);
});
test('rejects invalid family, timing and effort without changing physical acceptance',()=>{
 for(const arg of [
  {family:'Unknown',normalizedTime:.5,duration_s:4},
  {family:'Support',normalizedTime:-.1,duration_s:4},
  {family:'Support',normalizedTime:NaN,duration_s:4},
  {family:'Support',normalizedTime:.5,duration_s:900},
  {family:'Support',normalizedTime:.5,duration_s:4,control:2}
 ])assert.throws(()=>secondaryMotionIntent(arg));
});
