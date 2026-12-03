// Original synthetic localized-surface qualification candidate; not human anatomy/forces.
import test from 'node:test';
import assert from 'node:assert/strict';
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const unit=v=>vector(v)&&Math.abs(Math.hypot(...v)-1)<1e-6;
const key=(id,t)=>JSON.stringify([id,t]);
// Explicit surface points and outward unit normals in one frame; local point witness only.
export function check(scene,observations){
 const rejected=[],held=[],required=new Map(),seen=new Set();
 if(!Array.isArray(scene.events)||!scene.events.length||!Array.isArray(scene.ticks)||!scene.ticks.length||!Array.isArray(scene.actors)||!scene.actors.length||!Number.isSafeInteger(scene.end)||scene.end<0||typeof scene.snapshot!=='string'||!scene.snapshot) return {status:'REJECT',rejected:['INVALID_SCENE'],held:[]};
 const actors=new Set(scene.actors),ids=new Set();
 if(actors.size!==scene.actors.length||new Set(scene.ticks).size!==scene.ticks.length||scene.ticks.some(t=>!Number.isSafeInteger(t)||t<0||t>scene.end))rejected.push('IDENTITY_OR_CLOCK');
 for(const e of scene.events){
  if(typeof e.id!=='string'||!e.id||ids.has(e.id)||!actors.has(e.a)||!actors.has(e.b)||e.a===e.b||typeof e.patchA!=='string'||!e.patchA||typeof e.patchB!=='string'||!e.patchB||!Number.isSafeInteger(e.start)||!Number.isSafeInteger(e.end)||e.start<0||e.end<e.start||e.end>scene.end||![e.maxGap,e.maxPen,e.maxTangent,e.maxNormalDot].every(Number.isFinite)||e.maxGap<0||e.maxPen<0||e.maxTangent<0||e.maxNormalDot< -1||e.maxNormalDot>1||typeof e.forceRequired!=='boolean'){rejected.push('INVALID_EVENT');continue}
  ids.add(e.id);const times=scene.ticks.filter(t=>t>=e.start&&t<=e.end);if(!times.length)held.push('UNSAMPLED_EVENT');
  for(const t of times)required.set(key(e.id,t),e);
 }
 for(const o of observations){
  const k=key(o.id,o.tick),e=required.get(k);
  if(seen.has(k)||!e){rejected.push('DUPLICATE_OR_UNEXPECTED_SAMPLE');continue}seen.add(k);
  if(o.a!==e.a||o.b!==e.b||o.patchA!==e.patchA||o.patchB!==e.patchB){rejected.push('WRONG_CONTACT_PATCH');continue}
  if(o.snapshot!==scene.snapshot||!vector(o.pointA)||!vector(o.pointB)||!unit(o.normalA)||!unit(o.normalB)){held.push('GEOMETRY_UNQUALIFIED');continue}
  const d=sub(o.pointB,o.pointA),ga=dot(d,o.normalA),gb=-dot(d,o.normalB);
  const ta=Math.hypot(...d.map((x,i)=>x-ga*o.normalA[i])),tb=Math.hypot(...d.map((x,i)=>x+gb*o.normalB[i]));
  if(Math.max(ga,gb)>e.maxGap)rejected.push('GAP');
  if(Math.min(ga,gb)<-e.maxPen)rejected.push('PENETRATION');
  if(Math.max(ta,tb)>e.maxTangent)rejected.push('TANGENTIAL_MISMATCH');
  if(dot(o.normalA,o.normalB)>e.maxNormalDot)rejected.push('NORMAL_MISALIGNMENT');
  if(o.forbiddenIntersection===true)rejected.push('FORBIDDEN_INTERSECTION');
  else if(o.forbiddenIntersection!==false)held.push('FORBIDDEN_SCOPE_UNQUALIFIED');
  // No force oracle implemented, fail closed even if input claims one.
  if(e.forceRequired)held.push('FORCE_UNQUALIFIED');
 }
 for(const k of required.keys())if(!seen.has(k))held.push('MISSING_SAMPLE');
 return {status:rejected.length?'REJECT':held.length?'HOLD':'SAMPLED_POINT_ONLY',rejected:[...new Set(rejected)].sort(),held:[...new Set(held)].sort(),required:required.size,observed:seen.size,continuous:'NOT_TESTED'};
}
const event={id:'contact',a:'actor-a',b:'actor-b',patchA:'hand.R:patch17',patchB:'back:patch42',start:2,end:6,maxGap:.002,maxPen:.001,maxTangent:.002,maxNormalDot:-.9,forceRequired:false};
const scene={actors:['actor-a','actor-b','tool-1'],snapshot:'synthetic-fixture-v1',end:8,ticks:[0,2,4,6,8],events:[event]};
const observations=[2,4,6].map(t=>({id:'contact',tick:t,a:event.a,b:event.b,patchA:event.patchA,patchB:event.patchB,snapshot:scene.snapshot,pointA:[0,0,0],pointB:[0,0,.001],normalA:[0,0,1],normalB:[0,0,-1],forbiddenIntersection:false}));
const edit=(o,p)=>o.map((x,i)=>i===1?{...x,...p}:x);
const toolScene={...scene,events:[{...event,a:'tool-1',patchA:'tool:tip',patchB:'forearm:patch8'}]};
const toolObs=observations.map(o=>({...o,a:'tool-1',patchA:'tool:tip',patchB:'forearm:patch8'}));
const cases=[
 ['localized point control',scene,observations,'SAMPLED_POINT_ONLY'],
 ['missing all samples',scene,[],'HOLD'],
 ['missing middle sample',scene,[observations[0],observations[2]],'HOLD'],
 ['wrong hand',scene,edit(observations,{patchA:'hand.L:patch17'}),'REJECT'],
 ['wrong recipient',scene,edit(observations,{b:'tool-1'}),'REJECT'],
 ['normal gap',scene,edit(observations,{pointB:[0,0,.02]}),'REJECT'],
 ['penetration',scene,edit(observations,{pointB:[0,0,-.02]}),'REJECT'],
 ['tangential mismatch',scene,edit(observations,{pointB:[.02,0,.001]}),'REJECT'],
 ['reversed normals',scene,edit(observations,{normalB:[0,0,1]}),'REJECT'],
 ['invalid normal',scene,edit(observations,{normalB:[0,0,-2]}),'HOLD'],
 ['nonfinite geometry',scene,edit(observations,{pointB:[0,0,NaN]}),'HOLD'],
 ['stale geometry snapshot',scene,edit(observations,{snapshot:'stale'}),'HOLD'],
 ['other body collision',scene,edit(observations,{forbiddenIntersection:true}),'REJECT'],
 ['unknown forbidden geometry',scene,edit(observations,{forbiddenIntersection:null}),'HOLD'],
 ['support force not modeled',{...scene,events:[{...event,forceRequired:true}]},observations.map(o=>({...o,forceEvidence:'claimed'})),'HOLD'],
 ['tool tip control',toolScene,toolObs,'SAMPLED_POINT_ONLY'],
 ['wrong tool patch',toolScene,edit(toolObs,{patchB:'forearm:patch9'}),'REJECT'],
 ['tool shaft collision',toolScene,edit(toolObs,{forbiddenIntersection:true}),'REJECT'],
 ['unexpected time',scene,[...observations,{...observations[0],tick:8}],'REJECT'],
 ['duplicate observation',scene,[...observations,observations[0]],'REJECT'],
 ['unsampled event',{...scene,events:[{...event,start:3,end:3}]},[],'HOLD'],
 ['duplicate actor',{...scene,actors:[...scene.actors,'actor-a']},observations,'REJECT'],
 ['duplicate clock',{...scene,ticks:[...scene.ticks,2]},observations,'REJECT'],
 ['empty event list',{...scene,events:[]},[],'REJECT'],
 ['duplicate event',{...scene,events:[event,event]},observations,'REJECT'],
 ['invalid threshold',{...scene,events:[{...event,maxPen:-1}]},observations,'REJECT']
];
for(const [name,s,o,want] of cases)test(name,()=>{assert.equal(check(s,o).status,want);});
