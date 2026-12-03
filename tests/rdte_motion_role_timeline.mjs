// Original standalone integer-tick semantic scene/role qualification, not a physical solver.
import test from 'node:test';
import assert from 'node:assert/strict';
const id=x=>typeof x==='string'&&/^[a-z][a-z0-9.-]{0,63}$/.test(x);
const tick=x=>Number.isSafeInteger(x)&&x>=0;
const unique=xs=>new Set(xs).size===xs.length;
export function compileScene(s){
 assert(s&&Number.isSafeInteger(s.hz)&&s.hz>=12&&s.hz<=240&&tick(s.end)&&s.end>0&&s.end<=s.hz*300);
 assert(Array.isArray(s.actors)&&s.actors.length>=1&&s.actors.length<=64&&s.actors.every(id)&&unique(s.actors));
 assert(Array.isArray(s.props)&&s.props.every(id)&&unique([...s.actors,...s.props]));
 const actors=new Set(s.actors),props=new Set(s.props),all=new Set([...actors,...props]);
 assert(Array.isArray(s.segments)&&s.segments.length>0&&s.segments.length<=512);
 let end=0;
 for(const x of s.segments){assert(tick(x.start)&&tick(x.end)&&x.start===end&&x.end>x.start&&x.end-x.start<=12*s.hz);end=x.end;}
 assert.equal(end,s.end);
 assert(Array.isArray(s.lanes)&&s.lanes.length<=8192);
 const byLane=new Map();
 for(const x of s.lanes){
  assert(actors.has(x.actor)&&id(x.channel)&&tick(x.start)&&tick(x.end)&&x.start<x.end&&x.end<=s.end&&id(x.clip));
  const k=JSON.stringify([x.actor,x.channel]);if(!byLane.has(k))byLane.set(k,[]);byLane.get(k).push(x);
 }
 for(const rows of byLane.values()){let t=0;for(const x of rows.sort((a,b)=>a.start-b.start)){assert(x.start>=t,'conflicting channel');t=x.end;}}
 assert(Array.isArray(s.contacts)&&s.contacts.length<=4096&&unique(s.contacts.map(x=>x.id)));
 for(const c of s.contacts)assert(id(c.id)&&all.has(c.a)&&all.has(c.b)&&c.a!==c.b&&id(c.patchA)&&id(c.patchB)&&tick(c.start)&&tick(c.end)&&c.start<c.end&&c.end<=s.end&&['contact','support','grip'].includes(c.kind));
 assert(Array.isArray(s.supports)&&s.supports.length<=512);
 for(const q of s.supports){
  assert(actors.has(q.actor)&&tick(q.start)&&tick(q.end)&&q.start<q.end&&q.end<=s.end&&Number.isSafeInteger(q.min)&&q.min>0);
  // Check every distinct contact boundary; half-open intervals avoid vacuous checks.
  const relevant=s.contacts.filter(c=>c.kind==='support'&&c.b===q.actor&&actors.has(c.a)&&c.start<q.end&&c.end>q.start);
  const ts=[q.start,...relevant.flatMap(c=>[c.start,c.end]).filter(t=>t>=q.start&&t<q.end)];
  for(const t of ts)assert(new Set(relevant.filter(c=>c.start<=t&&t<c.end).map(c=>c.a)).size>=q.min,'support missing');
 }
 assert(Array.isArray(s.ownership)&&s.ownership.length===props.size&&unique(s.ownership.map(x=>x.prop)));
 for(const p of s.ownership){
  assert(props.has(p.prop)&&Array.isArray(p.intervals)&&p.intervals.length>0&&p.intervals.length<=512);
  let t=0,previous=null;
  for(const x of p.intervals){
   assert(actors.has(x.owner)&&tick(x.start)&&tick(x.end)&&x.start===t&&x.end>x.start&&x.end<=s.end,'ownership gap or overlap');
   if(previous&&previous.owner!==x.owner){
    const old=s.contacts.some(c=>c.kind==='grip'&&c.a===previous.owner&&c.b===p.prop&&c.start<x.start&&c.end>=x.start);
    const next=s.contacts.some(c=>c.kind==='grip'&&c.a===x.owner&&c.b===p.prop&&c.start<=x.start&&c.end>x.start);
    assert(old&&next,'handoff grips missing');
   }
   t=x.end;previous=x;
  }
  assert.equal(t,s.end);
 }
 return {status:'SEMANTIC_ONLY',actorCount:actors.size,durationTicks:s.end,hz:s.hz,segments:s.segments.length,lanes:s.lanes.length,contacts:s.contacts.length,physics:'NOT_SOLVED'};
}
const make=(n,seconds=120)=>{const hz=24,end=seconds*hz,actors=Array.from({length:n},(_,i)=>'actor-'+i),segments=[];for(let t=0;t<end;t+=12*hz)segments.push({start:t,end:Math.min(t+12*hz,end)});return {hz,end,actors,props:[],segments,lanes:actors.flatMap(actor=>segments.map(x=>({actor,channel:'body',clip:'formation-witness',...x}))),contacts:[],supports:[],ownership:[]}};
test('four to sixty-four distinct roles and 120-second segmented clock',()=>{for(const n of [4,8,24,64]){const r=compileScene(make(n));assert.equal(r.actorCount,n);assert.equal(r.durationTicks,2880);assert.equal(r.segments,10);assert.equal(r.lanes,10*n);console.log(JSON.stringify(r));}});
test('reject clock gaps, overlaps, duplicate roles and channel conflicts',()=>{const s=make(8);for(const q of [{...s,segments:s.segments.map((x,i)=>i===1?{...x,start:x.start+1}:x)},{...s,segments:s.segments.map((x,i)=>i===1?{...x,start:x.start-1}:x)},{...s,actors:[...s.actors,s.actors[0]]},{...s,lanes:[...s.lanes,s.lanes[0]]},{...s,end:s.end+.1}])assert.throws(()=>compileScene(q));});
const e=(id,a,b,kind,start,end)=>({id,a,b,kind,start,end,patchA:'hand.r',patchB:'surface'});
test('four-role support intent with distinct base actors, missing base and uncovered interval negatives',()=>{const s=make(4,4);s.contacts=[e('base1','actor-1','actor-0','support',0,s.end),e('base2','actor-2','actor-0','support',0,s.end)];s.supports=[{actor:'actor-0',start:0,end:s.end,min:2}];assert.equal(compileScene(s).status,'SEMANTIC_ONLY');assert.throws(()=>compileScene({...s,contacts:[s.contacts[0]]}));assert.throws(()=>compileScene({...s,contacts:[s.contacts[0],{...s.contacts[1],a:'actor-1'}]}));assert.throws(()=>compileScene({...s,contacts:[s.contacts[0],{...s.contacts[1],end:s.end-1}]}));});
test('four-runner canonical prop handoffs require both declared grips, no gaps or duplicate owner intervals',()=>{const s=make(4,4);s.props=['baton'];s.ownership=[{prop:'baton',intervals:s.actors.map((owner,i)=>({owner,start:24*i,end:24*(i+1)}))}];s.contacts=s.actors.map((a,i)=>e('grip-'+i,a,'baton','grip',Math.max(0,24*i-1),Math.min(s.end,24*(i+1)+1)));assert.equal(compileScene(s).contacts,4);assert.throws(()=>compileScene({...s,contacts:s.contacts.slice(1)}));assert.throws(()=>compileScene({...s,ownership:[{prop:'baton',intervals:s.ownership[0].intervals.map((x,i)=>i===1?{...x,start:23}:x)}]}));assert.throws(()=>compileScene({...s,ownership:[{prop:'baton',intervals:s.ownership[0].intervals.map((x,i)=>i===1?{...x,start:25}:x)}]}));});
test('malformed targets, duplicate prop identity, unknown patches and bounds fail closed',()=>{const s=make(4,4);assert.throws(()=>compileScene({...s,props:['actor-0']}));assert.throws(()=>compileScene({...s,contacts:[e('bad','actor-0','missing','contact',0,1)]}));assert.throws(()=>compileScene({...s,contacts:[{...e('bad','actor-0','actor-1','contact',0,1),patchA:''}]}));assert.throws(()=>compileScene(make(65)));assert.throws(()=>compileScene(make(4,301)));});
