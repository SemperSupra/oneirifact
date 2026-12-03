// Original synthetic qualification candidate. Not production/continuous-time clearance.
import test from 'node:test';
import assert from 'node:assert/strict';
import {auditContactGeometry as audit} from '../site/human/contact-audit.js';
const box=(id,actor,center,h=.5)=>({id,actor,positions:[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]].flatMap(p=>p.map((x,k)=>x*h+center[k])),indices:[0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]});
const sparse=n=>Array.from({length:n},(_,i)=>box('m'+String(i).padStart(3,'0'),i,[3*i,0,0]));
const key=(a,b)=>JSON.stringify([a,b].sort());
export function partition(meshes,{budget=1000000,maxTasks=10000}={}){
  assert(Number.isSafeInteger(budget)&&budget>=1&&budget<=5000000);
  assert(Number.isSafeInteger(maxTasks)&&maxTasks>=1);
  assert(meshes.length>0&&meshes.every(m=>typeof m.id==='string'&&m.id.length&&m.actor!==undefined));
  assert.equal(new Set(meshes.map(m=>m.id)).size,meshes.length);
  const ordered=meshes.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const rows=[],holds=[],defects=[];let remaining=budget,executed=0;
  for(let i=0;i<ordered.length;i++)for(let j=i;j<ordered.length;j++){
    const a=ordered[i],b=ordered[j],same=i===j,k=key(a.id,b.id);
    if(remaining<1||executed>=maxTasks){holds.push({k,reason:'GLOBAL_BUDGET'});continue}
    executed++;
    try{
      const r=audit(same?[a]:[a,b],{floor_y_m:null,max_candidate_pairs:remaining,containment_samples:32,self:true,between:true});
      remaining-=r.coverage.candidate_pairs;
      const match=[...r.self,...r.between].filter(x=>key(x.mesh_a,x.mesh_b)===k);
      const interiors=same||a.actor===b.actor?[]:r.containment;
      // Preserve positive defect evidence even on incomplete tasks.
      if(match.some(x=>x.strict_surface_crossings)||interiors.some(c=>c.interior_samples))defects.push({k,crossings:match.reduce((s,x)=>s+x.strict_surface_crossings,0),inside:interiors.reduce((s,c)=>s+c.interior_samples,0)});
      if(match.length!==1||!match[0].complete||r.coverage.budget_exhausted){holds.push({k,reason:'INCOMPLETE'});continue}
      const q=match[0];
      if(q.coplanar_overlaps_unresolved||r.meshes.some(m=>m.topology.degenerate_triangles)||(!same&&a.actor===b.actor)||(!same&&a.actor!==b.actor&&(interiors.length!==2||interiors.some(c=>c.status!=='SAMPLED_CLOSED_SURFACE_INTERIOR'||c.ambiguous_samples))))holds.push({k,reason:'GEOMETRY_OR_CONTAINMENT_UNQUALIFIED'});
      rows.push({k,crossings:q.strict_surface_crossings,inside:interiors.reduce((s,c)=>s+c.interior_samples,0)});
    }catch(e){holds.push({k,reason:'SOURCE_REJECTED',message:String(e.message)})}
  }
  const expected=ordered.length*(ordered.length+1)/2;
  const status=defects.length?'REJECT':holds.length||rows.length!==expected?'HOLD':'SAMPLED_ONLY';
  return {status,expected,rows,holds,defects,remaining,executed,continuous:'NOT_TESTED'};
}
function verified(r,n){assert.equal(r.rows.length,n*(n+1)/2);assert.equal(new Set(r.rows.map(x=>x.k)).size,r.rows.length);assert.equal(r.continuous,'NOT_TESTED');}
test('source rejects more than sixteen meshes; partition enumerates 17 and 64 without duplicates',()=>{assert.throws(()=>audit(sparse(17),{floor_y_m:null}),/one and sixteen/);for(const n of [17,64]){const r=partition(sparse(n));verified(r,n);assert.equal(r.status,'SAMPLED_ONLY');console.log(JSON.stringify({n,rows:r.rows.length,status:r.status}))}});
test('cross-partition intersection, containment and same-actor crossing remain visible',()=>{for(const [center,h,actor,type] of [[[.61,.12,.19],.5,16,'cross'],[[.03,.04,.05],.1,16,'inside'],[[.61,.12,.19],.5,0,'cross']]){const m=sparse(17);m[16]=box('m016',actor,center,h);const r=partition(m);verified(r,17);assert.equal(r.status,'REJECT');const d=r.defects.find(x=>x.k===key('m000','m016'));assert(d);assert(type==='cross'?d.crossings>0:d.inside>0)}});
test('monolithic oracle agrees on all pair crossing counts for dense fixture within original cap',()=>{const m=Array.from({length:8},(_,i)=>box('m'+i,i,[.13*i,.04*i,.03*i]));const full=audit(m,{floor_y_m:null});const r=partition(m);verified(r,8);const expected=new Map([...full.self,...full.between].map(x=>[key(x.mesh_a,x.mesh_b),x.strict_surface_crossings]));assert.equal(expected.size,r.rows.length);for(const x of r.rows)assert.equal(x.crossings,expected.get(x.k));assert.equal(r.status,'REJECT');assert.equal(r.defects.length,28)});
test('open target, incomplete budget and missing task fail closed; duplicate IDs rejected',()=>{const m=sparse(17);m[16]={...m[16],indices:m[16].indices.slice(6)};assert.equal(partition(m).status,'HOLD');assert.equal(partition(sparse(17),{budget:1}).status,'HOLD');assert.equal(partition(sparse(17),{maxTasks:8}).status,'HOLD');assert.throws(()=>partition([m[0],m[0]]));});
test('stable pair results under reverse input order',()=>{const m=sparse(17);m[16]=box('m016',16,[.61,.12,.19]);assert.deepEqual(partition(m),partition(m.slice().reverse()))});
