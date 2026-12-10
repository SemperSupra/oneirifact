/* Synthetic IPA -> authored visual pose hypotheses.
 * Unknown IPA is explicitly unmapped, never claimed correct.
 * Uses sample clock from the same generated WAV, not estimated word timing.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {FACIAL_UNITS} from '../../site/human/facial-controls.js';
import {compileDetailControls} from '../../site/human/detail-controls.js';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const out=process.argv[2]||'face-speech-evidence';
const data=JSON.parse(await fs.readFile(path.join(out,'audio-events.json'),'utf8'));
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const spread=v=>({MouthLeftPullSide:v,MouthRightPullSide:v});
const shapes={rest:{},bilabial:{lowerLipUp:.36,UpperLipForward:.12},labiodental:{lowerLipBackward:.42,UpperLipUp:.12},open:{JawDrop:.48,UpperLipUp:.12},wide:{...spread(.5),JawDrop:.13},round:{LipsKiss:.46,JawDrop:.2},mid:{JawDrop:.24,...spread(.12)},tongue:{TongueUp:.28,JawDrop:.16},dental:{TongueOut:.24,JawDrop:.2},consonant:{JawDrop:.14}};
const groups={bilabial:'p b m pʰ p̚ b̚',labiodental:'f v ʋ',open:'a ɑ ɐ æ ʌ aɪ aʊ ɑɪ',wide:'i ɪ e ɛ ɜ ɨ eɪ ɛɪ',round:'u ʊ o ɔ ø œ y ʏ ɯ ɵ ʉ oʊ ɔɪ uə',mid:'ə ɤ ɘ ɚ ɝ ɒ',tongue:'t d n l ɫ ɾ r ɹ ɻ ɲ tʰ',dental:'θ ð',consonant:'s z ʃ ʒ ɕ ʑ tʃ dʒ tɕ tɕʰ k g ɡ ŋ h ɦ x ç ʔ ʁ ɣ j w kʰ'};
const table=new Map();
const normalize=s=>s.normalize('NFD').replace(/\p{M}/gu,'').replace(/[ˈˌːˑ˥˦˧˨˩]/gu,'').replace(/[\u200c\u200d]/g,'').trim();
for(const [shape,phones] of Object.entries(groups))for(const p of phones.split(' '))table.set(normalize(p),shape);
function classify(ipa){
 const n=normalize(ipa);
 if(n===''||/^[_ .|]+$/.test(n))return 'rest';
 return table.get(n)||'UNMAPPED';
}
assert.equal(classify('m'),'bilabial');assert.equal(classify('uː'),'round');assert.equal(classify('@@@'),'UNMAPPED');
const units=new Set(FACIAL_UNITS);
for(const s of Object.values(shapes))for(const [k,v] of Object.entries(s)){assert(units.has(k));assert(v>=0&&v<=1)}
const reports=[];
const modelIds=['r245-male185flat','r245-female155flat'];
const models=await Promise.all(modelIds.map(async id=>{const m=new MotionModel(await readMotionFixture('site/motion/data',id));return {id,m,i:m.meshes.findIndex(x=>x.skin===0),digest:hash(m.buffer)}}));
for(const s of data.samples){
 if(s.status!=='AUDIO_TIMED'){reports.push(s);continue}
 const audio=await fs.readFile(path.join(out,s.audio_file));assert.equal(hash(audio),s.wav_sha256);
 const input=s.events.map(e=>({...e,shape:classify(e.ipa)}));
 // At equal event timestamps, the last emitted event wins. Retain all raw events.
 const byTime=new Map(input.map(e=>[e.at_ms,e]));const events=[...byTime.values()];
 const unknown=input.filter(e=>e.shape==='UNMAPPED');
 const keys=[...new Set(Object.values(shapes).flatMap(Object.keys))];
 const duration=s.sample_count*1000/s.sample_rate_hz;
 const target=e=>shapes[e?.shape]||{};
 function frame(t){
   // Symmetric 30ms candidate transition about the provider boundary.
   let k=events.findIndex(e=>e.at_ms>t);if(k<0)k=events.length;
   let a=events[k-1],b=events[k],x=0;
   if(a&&t-a.at_ms<30){b=a;a=events[k-2];x=.5+.5*(t-b.at_ms)/30}
   else if(b&&b.at_ms-t<30)x=.5*(1-(b.at_ms-t)/30);
   const A=target(a),B=target(b),w=x*x*(3-2*x);
   const v=Object.fromEntries(keys.map(q=>[q,(A[q]||0)*(1-w)+(B[q]||0)*w]).filter(([,n])=>n>0));
   return v;
 }
 const frames=[];for(let i=0;i*1000/30<duration;i++){const t=i*1000/30;frames.push({sample:Math.round(t*s.sample_rate_hz/1000),at_ms:t,faceUnits:frame(t)})}
 frames.push({sample:s.sample_count,at_ms:duration,faceUnits:{}});
 assert(frames.every((f,i)=>f.sample>=0&&f.sample<=s.sample_count&&(i===0||f.sample>frames[i-1].sample)));
 const observation=[];
 for(const {id,m,i,digest} of models){
   assert(i>=0);let moved=0;let largest=0;let samples=0;
   for(const f of frames.filter((_,k)=>k%3===0||k===frames.length-1)){
     const time=f.at_ms/1000;
     m.setPoseOverrides(new Map());m.pose('standing',time);
     const baseline=m.vertices(i).slice();const c=compileDetailControls(m,{faceUnits:f.faceUnits});
     m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',time);const posed=m.vertices(i);let max=0;
     for(let q=0;q<posed.length;q+=3){const d=Math.hypot(posed[q]-baseline[q],posed[q+1]-baseline[q+1],posed[q+2]-baseline[q+2]);assert(Number.isFinite(d));max=Math.max(max,d)}
     if(max>1e-7)moved++;largest=Math.max(largest,max);samples++;
     const h=hash(posed);m.pose('standing',time);assert.equal(hash(m.vertices(i)),h);
     m.setPoseOverrides(new Map());m.pose('standing',time);assert.equal(hash(m.vertices(i)),hash(baseline));
   }
   assert.equal(hash(m.buffer),digest);assert(moved>0,'Expected actual source mouth motion');
   observation.push({fixture:id,source_sha256:digest,samples,moved_samples:moved,max_displacement_m:largest,reset_exact:true});
 }
 await fs.writeFile(path.join(out,s.id+'-face-timeline.json'),JSON.stringify({schema:'oneirifact.rdte.audio-clock-face-timeline/v1',audio_sha256:s.wav_sha256,sample_rate_hz:s.sample_rate_hz,sample_count:s.sample_count,frames,events:input,unknown_policy:'neutral held; not validated',scope:'authored pose hypotheses'},null,2)+'\n');
 reports.push({id:s.id,language:s.language,status:unknown.length?'PARTIAL_UNMAPPED_IPA':'TIMED_POSE_CANDIDATE',events:input.length,mapped:input.length-unknown.length,unknown:[...new Set(unknown.map(e=>e.ipa))],frames:frames.length,duration_ms:duration,models:observation});
}
const report={schema:'oneirifact.rdte.speech-timing-replay/v1',engine:data.engine,engine_version:data.engine_version,samples:reports,acceptance:'SYNTHETIC_CLOCK_AND_SOURCE_MASK_REPLAY_ONLY',limits:['No captured human alignment, tongue or tooth contact, speech recognition, acoustic quality or native product claim.','IPA mappings, 30ms transition and neutral fallback are authored hypotheses.','No synchronized visual video yet. Thai tone is preserved in raw events, not mechanically simulated.']};
await fs.writeFile(path.join(out,'speech-receipt.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
