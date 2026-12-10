/* Original isolated facial performance R&D witness.
 * Uses the existing source facial compiler, never edits canonical geometry.
 * Authored weights/timings are hypotheses, NOT measured expressions or visemes.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {FACIAL_UNITS} from '../site/human/facial-controls.js';
import {compileDetailControls,mergeDetailOverrides} from '../site/human/detail-controls.js';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {readMotionFixture} from './motion_fixture.mjs';
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const both=(l,r,v)=>({[l]:v,[r]:v});
const smile=v=>both('MouthLeftPullUp','MouthRightPullUp',v);
const down=v=>both('MouthLeftPullDown','MouthRightPullDown',v);
const brow=v=>both('LeftInnerBrowUp','RightInnerBrowUp',v);
const outer=v=>both('LeftOuterBrowUp','RightOuterBrowUp',v);
const knit=v=>both('LeftBrowDown','RightBrowDown',v);
const cheek=v=>both('LeftCheekUp','RightCheekUp',v);
const squint=v=>both('LeftLowerLidUp','RightLowerLidUp',v);
const close=v=>both('LeftUpperLidClosed','RightUpperLidClosed',v);
const side=v=>both('MouthLeftPullSide','MouthRightPullSide',v);
const open=v=>both('LeftUpperLidOpen','RightUpperLidOpen',v);
const F=(id,category,peak,extra={})=>({id,category,frames:[{t:0,u:{}},{t:200,u:peak},{t:650,u:peak},{t:1000,u:{}}],...extra});
const cases=[
 F('happiness','emotion',{...smile(.7),...cheek(.4),...squint(.15)}),
 F('sadness','emotion',{...down(.55),...brow(.55),...knit(.15)}),
 F('anger','emotion',{...knit(.65),...squint(.35),UpperLipUp:.25}),
 F('fear','emotion',{...brow(.6),...outer(.35),...open(.55),...side(.3),JawDrop:.25}),
 F('disgust','emotion',{NoseWrinkler:.65,UpperLipUp:.45,...knit(.25)}),
 F('surprise','emotion',{...outer(.65),...brow(.5),...open(.6),JawDrop:.55}),
 F('contempt','emotion',{MouthLeftPullUp:.5,LeftCheekUp:.25}),
 F('embarrassment','emotion',{...smile(.25),...brow(.2),...close(.12)}),
 F('anxiety','emotion',{...knit(.2),...brow(.35),lowerLipBackward:.2}),
 F('affection','emotion',{...smile(.35),...cheek(.2),...squint(.15)}),
 F('skepticism','subtle',{LeftOuterBrowUp:.6,MouthRightPullUp:.18}),
 F('concentration','subtle',{...knit(.3),...squint(.25),lowerLipUp:.2}),
 F('boredom','subtle',{...close(.25),...down(.18)}),
 F('confusion','subtle',{LeftOuterBrowUp:.4,RightBrowDown:.35}),
 F('restrained-amusement','subtle',{MouthRightPullUp:.35,RightCheekUp:.2}),
 F('running-exertion','physical',{...squint(.25),JawDrop:.25,...knit(.2)},{clip:'walking',body_binding:'WALKING_SOURCE_PROXY_ONLY'}),
 F('lifting-grimace','physical',{...knit(.55),...squint(.55),...side(.35),JawDrop:.2}),
 F('swimming-breath','physical',{...close(.22),LipsKiss:.25,JawDrop:.3}),
 F('fight-focus','physical',{...knit(.65),...squint(.45),...side(.15)}),
 F('dance-smile','physical',{...smile(.55),...cheek(.3),JawDrop:.1},{clip:'walking',body_binding:'WALKING_SOURCE_PROXY_ONLY'}),
 F('fatigue-recovery','physical',{...close(.22),JawDrop:.45}),
 F('speech-aa','speech',{JawDrop:.45,UpperLipUp:.1}),
 F('speech-ee','speech',{...side(.6),JawDrop:.12}),
 F('speech-oo','speech',{LipsKiss:.55,JawDrop:.2}),
 F('speech-mbp','speech',{lowerLipUp:.4,UpperLipForward:.15}),
 F('speech-fv','speech',{lowerLipBackward:.45,UpperLipUp:.2}),
 F('speech-th','speech',{TongueOut:.24,JawDrop:.18}),
 F('whisper','speech',{JawDrop:.18,...side(.2)}),
 F('shout','speech',{JawDrop:.75,...side(.35),...knit(.25)}),
 F('laugh','speech',{...smile(.65),...cheek(.45),...squint(.25),JawDrop:.38}),
 F('cry','speech',{...down(.55),...brow(.5),...close(.2),JawDrop:.35}),
 F('sing','speech',{JawDrop:.55,UpperLipUp:.15,...cheek(.15)}),
 F('bite','oral',{JawDrop:.55,UpperLipUp:.18}),
 F('chew-left','oral',{ChinLeft:.3,LeftCheekUp:.15,JawDrop:.2}),
 F('chew-right','oral',{ChinRight:.3,RightCheekUp:.15,JawDrop:.2}),
 F('sip','oral',{LipsKiss:.4,CheeksSuck:.15}),
 F('swallow-proxy','oral',{lowerLipUp:.2,ChinDown:.1}),
 F('lick','oral',{TongueOut:.5,TongueUp:.3,JawDrop:.22}),
 F('blow','oral',{LipsKiss:.35,CheeksPump:.25}),
 F('taste-sour','oral',{NoseWrinkler:.28,LipsKiss:.3,...squint(.22)}),
 F('kiss-pucker','contact',{LipsKiss:.65,...close(.35)},{contact:'UNSOLVED'}),
 F('cheek-kiss-pucker','contact',{LipsKiss:.45,...smile(.1)},{contact:'UNSOLVED'}),
 F('hug-affection','contact',{...smile(.3),...close(.25)},{contact:'UNSOLVED'}),
 F('grooming-reaction','contact',{...close(.25),...smile(.15)},{contact:'UNSOLVED'}),
 F('portrait','posing',{...smile(.22),...cheek(.13)}),
 F('runway','posing',{...squint(.14),lowerLipForward:.1},{clip:'walking',body_binding:'WALKING_SOURCE_PROXY_ONLY'}),
 F('glamour','posing',{MouthLeftPullUp:.25,RightOuterBrowUp:.15,lowerLipForward:.13}),
 F('commercial','posing',{...smile(.55),...cheek(.3)}),
 F('candid','posing',{MouthRightPullUp:.4,RightCheekUp:.2}),
 F('blink','involuntary',{...close(1)}),
 F('wink','involuntary',{LeftUpperLidClosed:1}),
 F('yawn','involuntary',{JawDrop:.8,...close(.5)}),
 F('sneeze-proxy','involuntary',{...close(.8),NoseWrinkler:.4,JawDrop:.35}),
 F('cough-proxy','involuntary',{...close(.3),JawDrop:.35,...knit(.3)}),
 F('startle','involuntary',{...open(.6),...outer(.5),JawDrop:.3})
];
cases.push({id:'smiling-speech',category:'compound',frames:[
 {t:0,u:{}},{t:100,u:{...smile(.3),lowerLipUp:.4}},{t:250,u:{...smile(.3),JawDrop:.4}},
 {t:400,u:{...smile(.3),LipsKiss:.3}},{t:550,u:{...smile(.3),...close(.9)}},
 {t:700,u:{...smile(.3),...side(.3),JawDrop:.12}},{t:1000,u:{}}]});
cases.push({id:'chew-cycle',category:'compound',frames:[
 {t:0,u:{}},{t:120,u:{JawDrop:.35}},{t:260,u:{ChinLeft:.25,lowerLipUp:.18}},
 {t:400,u:{JawDrop:.3}},{t:540,u:{ChinRight:.25,lowerLipUp:.18}},{t:700,u:{lowerLipUp:.2}},{t:1000,u:{}}]});
const units=new Set(FACIAL_UNITS);
function validate(c){
 assert(c&&typeof c.id==='string'&&Array.isArray(c.frames)&&c.frames.length>=2&&c.frames.length<=64);
 assert.equal(c.frames[0].t,0);assert.equal(c.frames.at(-1).t,1000);
 let prev=-1;for(const f of c.frames){assert(Number.isSafeInteger(f.t)&&f.t>prev&&f.t<=1000);prev=f.t;
 assert(f.u&&typeof f.u==='object'&&!Array.isArray(f.u));
 for(const [k,v] of Object.entries(f.u)){assert(units.has(k),'Unknown unit '+k);assert(Number.isFinite(v)&&v>=0&&v<=1);}
 for(const [a,b] of [['LeftUpperLidOpen','LeftUpperLidClosed'],['RightUpperLidOpen','RightUpperLidClosed'],['ChinLeft','ChinRight']])assert(!(f.u[a]>0&&f.u[b]>0),'Opposing units');
 }
}
function sample(c,t){
 assert(Number.isSafeInteger(t)&&t>=0&&t<=1000);
 const b=c.frames.findIndex(f=>f.t>=t);if(b===0)return {...c.frames[0].u};
 const a=c.frames[b-1],z=c.frames[b],r=(t-a.t)/(z.t-a.t),s=r*r*(3-2*r);
 return Object.fromEntries([...new Set([...Object.keys(a.u),...Object.keys(z.u)])].sort().map(k=>[k,(a.u[k]||0)*(1-s)+(z.u[k]||0)*s]).filter(([,v])=>v>0));
}
for(const c of cases){validate(c);for(let t=0;t<=1000;t+=25){const u=sample(c,t);for(const v of Object.values(u))assert(v>0&&v<=1);assert.deepEqual(u,sample(c,t));}assert.deepEqual(sample(c,0),{});assert.deepEqual(sample(c,1000),{});}
assert.equal(new Set(cases.map(c=>c.id)).size,cases.length);
for(const bad of [{t:100,u:{Unknown:1}},{t:100,u:{JawDrop:2}},{t:100,u:{JawDrop:NaN}},{t:100,u:{LeftUpperLidOpen:.5,LeftUpperLidClosed:.5}},{t:0,u:{}}])assert.throws(()=>validate({id:'negative',frames:[{t:0,u:{}},bad,{t:1000,u:{}}]}));
assert.throws(()=>sample(cases[0],1001));
const [mode='coverage',out='face-performance-evidence']=process.argv.slice(2);
assert(['coverage','male','female','paired'].includes(mode));await fs.mkdir(out,{recursive:true});
const receipt={schema:'oneirifact.rdte-face-performance/v1',mode,fixture_count:cases.length,source_units:units.size,coverage:Object.fromEntries([...new Set(cases.map(c=>c.category))].map(k=>[k,cases.filter(c=>c.category===k).length])),status:'AUTHORING_HYPOTHESES_ONLY',limits:['No validated emotion recognition, phoneme/audio alignment, tongue/teeth/lip/eyelid contact, force, tissue, gaze or swallowing simulation.','Body activity names describe intended scenarios; most use standing facial-only replay.','Explicit pose masks are rest-relative; source authored facial transitions and combined-unit biomechanics are unqualified.','Kissing is pucker isolation only, not a contact scene.'],rows:[]};
const write=(name,data)=>fs.writeFile(path.join(out,name),JSON.stringify(data,null,2)+'\n');
await write('fixture-library.json',cases);
const srcDir='site/motion/data';
const immutable=m=>hash(Buffer.concat([Buffer.from(m.buffer),...m.meshes.flatMap(x=>[x.position,x.indices,...x.joints,...x.weights].map(a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength)))]));
if(mode==='male'||mode==='female'){
 const id=mode==='male'?'r245-male185flat':'r245-female155flat',m=new MotionModel(await readMotionFixture(srcDir,id)),original=immutable(m),i=m.meshes.findIndex(x=>x.skin===0);
 assert(i>=0);receipt.fixture_id=id;receipt.source_sha256=hash(m.buffer);
 for(const c of cases){
  const clip=c.clip||'standing',row={id:c.id,clip,body_binding:c.body_binding||'STANDING_FACE_ONLY',samples:[],contact:c.contact||'NOT_TESTED'};
  for(const t of [0,100,200,375,550,650,850,1000]){
   const bodyTime=t/3000;m.setPoseOverrides(new Map());m.pose(clip,bodyTime);const baseline=m.vertices(i).slice();
   const faceUnits=sample(c,t),ctl=compileDetailControls(m,{faceUnits});m.setPoseOverrides(ctl.overrides,ctl.receipt);m.pose(clip,bodyTime);const after=m.vertices(i).slice(),h=hash(after);
   let count=0,max=0;for(let v=0;v<after.length;v+=3){const d=Math.hypot(after[v]-baseline[v],after[v+1]-baseline[v+1],after[v+2]-baseline[v+2]);assert(Number.isFinite(d));if(d>1e-7)count++;max=Math.max(max,d);}
   m.pose(clip,bodyTime);assert.equal(hash(m.vertices(i)),h,'repeat pose determinism');
   m.setPoseOverrides(new Map());m.pose(clip,bodyTime);assert.equal(hash(m.vertices(i)),hash(baseline),'exact reset');
   if(!Object.keys(faceUnits).length)assert.equal(count,0);
   row.samples.push({t,unit_count:Object.keys(faceUnits).length,affected_nodes:ctl.overrides.size,moved_vertices:count,max_displacement_m:max,posed_sha256:h});
  }
  row.has_mesh_response=row.samples.some(x=>x.moved_vertices>0);receipt.rows.push(row);
 }
 assert.equal(immutable(m),original);receipt.immutable_source=true;
 receipt.zero_response_cases=receipt.rows.filter(x=>!x.has_mesh_response).map(x=>x.id);
 receipt.status='ACTUAL_SOURCE_SAMPLED_DIAGNOSTIC';
}
if(mode==='paired'){
 const id='r255-wrestling-partner-takedown-v2',m=new MotionModel(await readMotionFixture(srcDir,id)),original=immutable(m),a=m.meshes.findIndex(x=>x.skin===0),b=m.meshes.findIndex(x=>x.skin===1),clip=m.animations[0].name;
 assert(a>=0&&b>=0);receipt.fixture_id=id;receipt.source_sha256=hash(m.buffer);
 for(const t of [0,100,200,375,550,650,850,1000]){
  const bt=t/3000;m.setPoseOverrides(new Map());m.pose(clip,bt);const A=hash(m.vertices(a)),B=hash(m.vertices(b));
  const ca=compileDetailControls(m,{faceUnits:sample(cases.find(x=>x.id==='kiss-pucker'),t)},{skinIndex:0,actorIndex:0});
  const cb=compileDetailControls(m,{faceUnits:sample(cases.find(x=>x.id==='cheek-kiss-pucker'),t)},{skinIndex:1,actorIndex:1});
  m.setPoseOverrides(ca.overrides,ca.receipt);m.pose(clip,bt);assert.equal(hash(m.vertices(b)),B,'A must not modify B');
  m.setPoseOverrides(cb.overrides,cb.receipt);m.pose(clip,bt);assert.equal(hash(m.vertices(a)),A,'B must not modify A');
  const merged=mergeDetailOverrides([ca,cb]);m.setPoseOverrides(merged.overrides,merged.receipt);m.pose(clip,bt);
  receipt.rows.push({t,a_changed:hash(m.vertices(a))!==A,b_changed:hash(m.vertices(b))!==B,contact:'NOT_TESTED'});
  m.setPoseOverrides(new Map());m.pose(clip,bt);assert.equal(hash(m.vertices(a)),A);assert.equal(hash(m.vertices(b)),B);
 }
 assert.equal(immutable(m),original);receipt.immutable_source=true;receipt.status='ACTUAL_PAIRED_MASK_ISOLATION_ONLY';
}
await write('receipt.json',receipt);
console.log(JSON.stringify({mode,status:receipt.status,fixtures:cases.length,coverage:receipt.coverage,rows:receipt.rows.length,zero_response_cases:receipt.zero_response_cases,limits:receipt.limits}));
