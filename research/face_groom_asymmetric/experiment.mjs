import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
import {compileDetailControls} from '../../site/human/detail-controls.js';
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const sourceHash=m=>hash(Buffer.concat([Buffer.from(m.buffer),...m.meshes.flatMap(x=>[x.position,x.indices,...x.joints,...x.weights].map(a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength)))]));
const dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i])),sub=(a,b)=>a.map((v,i)=>v-b[i]),add=(a,b)=>a.map((v,i)=>v+b[i]),mul=(a,k)=>a.map(v=>v*k),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>{const n=Math.hypot(...a);assert(n>1e-12&&Number.isFinite(n));return mul(a,1/n)};
const point=(p,i)=>Array.from(p.subarray(i*3,i*3+3));
const area=(a,b,c)=>Math.hypot(...cross(sub(b,a),sub(c,a)))/2;
const modelFor=async mode=>{assert(['male','female'].includes(mode));return new MotionModel(await readMotionFixture('site/motion/data',mode==='male'?'r245-male155flat':'r245-female185flat'))};
const setPose=(m,controls)=>{const a=compileDetailControls(m,controls);m.setPoseOverrides(a.overrides,a.receipt);m.pose('standing',0);return a};
const clear=m=>{m.setPoseOverrides(new Map());m.pose('standing',0)};
const write=async(out,name,x)=>{await fs.mkdir(out,{recursive:true});await fs.writeFile(path.join(out,name),JSON.stringify(x,null,2)+'\n')};
const [mode,out='evidence']=process.argv.slice(2);
const m=await modelFor(mode),ix=m.meshes.findIndex(x=>x.skin===0);assert(ix>=0);const mesh=m.meshes[ix],immutable=sourceHash(m);clear(m);const base=m.vertices(ix).slice(),neutralHash=hash(base);
const groups=[['brow-L',{leftBrowRaise:1}],['brow-R',{rightBrowRaise:1}],['lid-L',{leftBlink:1}],['lid-R',{rightBlink:1}]];
function influence(i,ids){let w=0;for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++)if(ids.has(mesh.joints[set][i*4+k]))w+=mesh.weights[set][i*4+k];return w}
const bary=[.2,.3,.5],blend=(verts,w=bary)=>[0,1,2].map(k=>verts.reduce((n,v,i)=>n+w[i]*v[k],0));
function frame(v){const x=unit(sub(v[1],v[0])),n=unit(cross(sub(v[1],v[0]),sub(v[2],v[0]))),y=unit(cross(n,x));return {x,y,n}}
function guide(v,length){const root=blend(v),f=frame(v),d=unit(add(mul(f.n,.8),mul(f.y,.6)));return [root,add(root,mul(d,length*.5)),add(root,mul(d,length))]}
assert(dist(blend([[0,0,0],[1,0,0],[0,1,0]]),[.3,.5,0])<1e-12);
assert.throws(()=>frame([[0,0,0],[1,0,0],[2,0,0]]));
const anchors=[];
for(const [group,ctl] of groups){const c=compileDetailControls(m,ctl),ids=new Set(c.receipt.channels.map(x=>x.joint));assert(ids.size>0);
 const candidates=[];for(let i=0;i<mesh.indices.length;i+=3){const v=Array.from(mesh.indices.subarray(i,i+3));if(new Set(v).size!==3)continue;
 const tri=v.map(k=>point(base,k)),a=area(...tri);if(a<=1e-10)continue;
 const score=v.reduce((n,k)=>n+influence(k,ids),0)/3;if(score>.03)candidates.push({i,v,score})}
 candidates.sort((a,b)=>b.score-a.score||a.i-b.i);assert(candidates.length>=8,group+' candidate coverage');
 const chosen=[];for(const v of candidates){if(chosen.some(x=>x.v.every(k=>v.v.includes(k))))continue;chosen.push(v);if(chosen.length===8)break}assert.equal(chosen.length,8);for(const a of chosen)anchors.push({...a,group,base:a.v.map(k=>point(base,k))});
}
// Independent direct weighted skin evaluation at the anchor, before rounding
// each posed vertex to Float32. Linearity gives the barycentric root oracle.
function skinPoint(i){const p=point(mesh.position,i),out=[0,0,0],palette=m.palettes[mesh.skin];for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){const w=mesh.weights[set][i*4+k],j=mesh.joints[set][i*4+k]*16;if(!w)continue;for(let r=0;r<3;r++)out[r]+=w*(palette[j+r]*p[0]+palette[j+4+r]*p[1]+palette[j+8+r]*p[2]+palette[j+12+r])}return out}

// The existing compiler distinguishes an explicitly zero rest-relative
// override from an absent channel. Preserve the observed difference as evidence.
const zeroCompiled=setPose(m,{leftBrowRaise:0,rightBrowRaise:0,leftBlink:0,rightBlink:0});
const zeroPose=m.vertices(ix).slice(),zeroHash=hash(zeroPose);
let zeroMax=0,zeroChanged=0;
for(let i=0;i<mesh.count;i++){const d=dist(point(base,i),point(zeroPose,i));zeroMax=Math.max(zeroMax,d);zeroChanged+=Number(d>1e-7)}
const explicitZero={overrideCount:zeroCompiled.overrides.size,hashEqualsAuthored:zeroHash===neutralHash,maxDisplacementM:zeroMax,changedVertices:zeroChanged};
clear(m);assert.equal(hash(m.vertices(ix)),neutralHash);
console.log('FACE_ZERO_CONTROL_WITNESS '+JSON.stringify(explicitZero));
const pulse=(t,a,b)=>t>a&&t<b?Math.sin(Math.PI*(t-a)/(b-a)):0;
const traces=[
 {id:'staggered-unilateral-blink',at:t=>({leftBlink:.9*pulse(t,0,.45),rightBlink:.9*pulse(t,.55,1)})},
 {id:'opposed-brow-blink',at:t=>({leftBrowRaise:.85*pulse(t,0,1),rightBlink:.9*pulse(t,.2,.7)})},
 {id:'asymmetric-combined',at:t=>({leftBrowRaise:.8*pulse(t,0,.7),rightBrowRaise:.35*pulse(t,.3,1),leftBlink:.85*pulse(t,.25,.55),rightBlink:.65*pulse(t,.55,.9)})}
];
const methods=['edge','rest-projection','parallel-projection'],times=Array.from({length:41},(_,i)=>i/40),rows=[],prev=new Map(),initial=new Map();
function tangent(v,method,rest,old){
 const n=unit(cross(sub(v[1],v[0]),sub(v[2],v[0]))),edge=unit(sub(v[1],v[0]));
 if(method==='edge')return {n,x:edge};
 // Project fixed rest tangent or previous tangent onto actual posed plane.
 // Explicitly refuse degenerate projection, do not silently choose another axis.
 const seed=method==='parallel-projection'&&old?old:rest,proj=sub(seed,mul(n,dot(seed,n)));
 if(Math.hypot(...proj)<1e-8)return null;
 return {n,x:unit(proj)};
}
const degrees=(a,b)=>Math.acos(Math.max(-1,Math.min(1,dot(unit(a),unit(b)))))*180/Math.PI;
for(const trace of traces){
 prev.clear();initial.clear();
 for(let i=0;i<times.length;i++){const t=times[i],c=trace.at(t);
 // Omitted channels retain authored motion. Endpoints clear the mask exactly.
 if(i===0||i===40)clear(m);
 else{const controls=Object.fromEntries(Object.entries(c).filter(([,v])=>v>1e-12));if(Object.keys(controls).length)setPose(m,controls);else clear(m)}
 const posed=m.vertices(ix).slice(),h=hash(posed);
 for(const a of anchors){
  const v=a.v.map(k=>point(posed,k)),root=blend(v),oracle=blend(a.v.map(skinPoint)),err=dist(root,oracle);assert(err<5e-7);
  for(const method of methods){const key=a.group+':'+a.i+':'+method,last=prev.get(key),rest=frame(a.base).x,fr=area(...v)>1e-12?tangent(v,method,rest,last?.x):null;
   if(!fr){for(const length of [.004,.01])rows.push({trace:trace.id,frame:i,group:a.group,triangle:a.i/3,method,length_m:length,status:'HELD_DEGENERATE_FRAME'});prev.delete(key);continue}
   const y=unit(cross(fr.n,fr.x));assert(Math.abs(dot(fr.n,fr.x))<1e-8&&Math.abs(dot(fr.n,y))<1e-8&&Math.abs(dot(fr.x,y))<1e-8);
   const d=unit(add(mul(fr.n,.8),mul(y,.6)));if(i===0)initial.set(key,d);
   const jump=last?degrees(last.d,d):null,reset=i===40&&initial.has(key)?degrees(initial.get(key),d):null;
   prev.set(key,{x:fr.x,d});
   for(const length of [.004,.01]){const tip=add(root,mul(d,length)),lenErr=Math.abs(dist(root,tip)-length);assert(lenErr<1e-10);
    rows.push({trace:trace.id,frame:i,t,group:a.group,triangle:a.i/3,method,length_m:length,status:'SCOPED_GUIDE_FRAME_SAMPLE',root_oracle_error_m:err,guide_length_error_m:lenErr,jump_deg:jump,reset_deg:reset,large_jump:jump!==null&&jump>20})}
  }
 }
 m.pose('standing',0);assert.equal(hash(m.vertices(ix)),h);if(i===0||i===40)assert.equal(h,neutralHash);
 }clear(m);assert.equal(hash(m.vertices(ix)),neutralHash);
}
assert.equal(sourceHash(m),immutable);assert.equal(rows.length,3*41*32*3*2);
const summary=methods.map(method=>{const r=rows.filter(x=>x.method===method),g=r.filter(x=>x.status==='SCOPED_GUIDE_FRAME_SAMPLE');return {method,samples:r.length,held:r.length-g.length,large_jumps:g.filter(x=>x.large_jump).length,max_jump_deg:Math.max(...g.filter(x=>x.jump_deg!==null).map(x=>x.jump_deg)),max_reset_deg:Math.max(...g.filter(x=>x.reset_deg!==null).map(x=>x.reset_deg)),max_root_error_m:Math.max(...g.map(x=>x.root_oracle_error_m)),max_length_error_m:Math.max(...g.map(x=>x.guide_length_error_m))}});
const report={scope:'ACTUAL_SOURCE_ASYMMETRIC_GROOM_TEMPORAL_FRAME_DIAGNOSTIC',mode,source:immutable,anchors:anchors.length,samples:rows.length,explicitZero,summary,rows,limits:['Source-weighted triangle candidates, no anatomical follicle mapping.','Projection-based transport only, no physical hair collision, stiffness, integration or visual qualification.','20 degree sampled jump is exploratory; projected previous tangent can accumulate geometric phase, report reset drift rather than overwrite.']};
await write(out,'receipt.json',report);console.log('FACE_GROOM_TEMPORAL_AUDIT '+JSON.stringify({mode,anchors:anchors.length,samples:rows.length,explicitZero,summary}));
