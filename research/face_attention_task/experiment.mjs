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
const modelFor=async mode=>{assert(['male','female'].includes(mode));return new MotionModel(await readMotionFixture('site/motion/data',mode==='male'?'r245-male185flat':'r245-female155flat'))};
const setPose=(m,controls)=>{const a=compileDetailControls(m,controls);m.setPoseOverrides(a.overrides,a.receipt);m.pose('standing',0);return a};
const clear=m=>{m.setPoseOverrides(new Map());m.pose('standing',0)};
const write=async(out,name,x)=>{await fs.mkdir(out,{recursive:true});await fs.writeFile(path.join(out,name),JSON.stringify(x,null,2)+'\n')};
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {withAnatomicalGaze,ocularGazeCapabilities} from '../../site/human/ocular-kinematics.js';
const out=process.argv[2]||'evidence';
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8')),fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join('site/anatomy/data',new URL(url).pathname.split('/').at(-1)))});
const rad=Math.PI/180;
function solve(center,frame,target){const v=unit(sub(target,center)),x=dot(v,frame.right),y=dot(v,frame.up),z=dot(v,frame.forward);
const yaw=Math.atan2(x,z)/rad,pitch=Math.asin(Math.max(-1,Math.min(1,y)))/rad;
return z>0&&Math.abs(yaw)<=25&&Math.abs(pitch)<=20?{yaw,pitch}:{hold:'HEAD_REORIENTATION_REQUIRED',yaw,pitch}}
const fixtureFrame={right:[1,0,0],up:[0,1,0],forward:[0,0,1]};
assert(Math.abs(solve([0,0,0],fixtureFrame,[0,0,1]).yaw)<1e-10);
assert(solve([0,0,0],fixtureFrame,[1,0,0]).hold);
assert(solve([0,0,0],fixtureFrame,[0,0,-1]).hold);
function centroid(binding,ids){let weight=0,total=[0,0,0];for(const m of binding.meshes)for(const p of m.parts)if(ids.includes(p.id))for(let i=p.firstIndex;i<p.firstIndex+p.indexCount;i+=3){const [a,b,c]=[0,1,2].map(k=>point(m.position,m.indices[i+k])),w=area(a,b,c);weight+=w;total=add(total,mul(add(add(a,b),c),w/3))}assert(weight>1e-12);return mul(total,1/weight)}
const ang=(a,b)=>Math.acos(Math.max(-1,Math.min(1,dot(unit(a),unit(b)))))/rad;
// Original scripted target locations in a common source-head frame, not
// empirical fixation durations or safe driving recommendations.
const tasks=[
{id:'reading-ltr',points:[[-.10,-.08,.46],[-.03,-.08,.46],[.04,-.08,.46],[.11,-.08,.46],[-.10,-.12,.46]]},
{id:'reading-rtl',points:[[.11,-.08,.46],[.04,-.08,.46],[-.03,-.08,.46],[-.10,-.08,.46],[.11,-.12,.46]]},
{id:'computer',points:[[0,.01,.65],[.15,.01,.65],[0,-.17,.54],[-.16,.02,.65],[0,.01,.65]]},
{id:'driving',points:[[0,.03,8.0],[-.3,.04,.65],[0,-.16,.65],[.3,.04,.65],[0,.03,8.0]]},
{id:'conversation',points:[[.02,.04,.8],[-.03,.01,.8],[.16,-.05,.75],[.02,.04,.8],[.8,0,.2]]},
{id:'attention-switch',points:[[0,0,.7],[.18,.08,.8],[.9,0,.3],[0,-.06,.7],[0,0,.7]]}];
const results=[];
for(const mode of ['male','female']){
 const m=await modelFor(mode);clear(m);const immutable=sourceHash(m),ref=await loadAnatomyReference(mode,{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy}),base=bindAnatomy(m,ref),caps=ocularGazeCapabilities(base)[0].eyes;
 const hashes=base.meshes.map(x=>hash(x.position)),mid=mul(add(caps.L.center_registered_m,caps.R.center_registered_m),.5),forward=unit(add(caps.L.forward,caps.R.forward)),right=unit(cross([0,1,0],forward)),up=unit(cross(forward,right));
 const rows=[];
 for(const task of tasks){let prevEnd=0;for(let i=0;i<task.points.length;i++){const [x,y,z]=task.points[i],target=add(mid,add(add(mul(right,x),mul(up,y)),mul(forward,z))),start=i*550,end=start+450;
 assert(start>=prevEnd&&end>start);prevEnd=end;
 const L=solve(caps.L.center_registered_m,caps.L,target),R=solve(caps.R.center_registered_m,caps.R,target),row={task:task.id,event:i,start_ms:start,end_ms:end,transition:i?'SACCADE_TARGET_CHANGE':'ACQUIRE',blink_between_events:i===2,requested_offset_m:[x,y,z],L,R};
 if(L.hold||R.hold){rows.push({...row,status:'HELD_HEAD_REORIENTATION_REQUIRED'});continue}
 const g=withAnatomicalGaze(base,{0:{leftEyeYawDeg:L.yaw,leftEyePitchDeg:L.pitch,rightEyeYawDeg:R.yaw,rightEyePitchDeg:R.pitch}});const errors={};
 for(const side of ['L','R']){const f=caps[side],c=centroid(g,f.source_iris_ids),v=sub(c,f.center_registered_m),t=sub(target,f.center_registered_m),err=ang(v,t);assert(Number.isFinite(err));errors[side]=err}
 assert(Math.max(errors.L,errors.R)<.05,'Independent iris direction residual');
 assert.deepEqual(base.meshes.map(x=>hash(x.position)),hashes);rows.push({...row,status:'SOURCE_GLOBE_TARGET_DIAGNOSTIC',errors_deg:errors});
 }}
 assert(rows.some(x=>x.status.startsWith('HELD'))&&rows.some(x=>x.status.startsWith('SOURCE')));
 assert.equal(sourceHash(m),immutable);assert.deepEqual(base.meshes.map(x=>hash(x.position)),hashes);
 const accepted=rows.filter(x=>x.errors_deg);results.push({mode,source:immutable,events:rows.length,reachable:accepted.length,held:rows.length-accepted.length,max_error_deg:Math.max(...accepted.flatMap(x=>Object.values(x.errors_deg))),rows});
}
await write(out,'receipt.json',{scope:'SOURCE_GLOBE_BINOCULAR_TASK_TARGET_DIAGNOSTIC',results,limits:['Scripted static source-head target tracks, no body/prop simulation, empirical saccade/blink timing, orbit fit, optics, or physical driving/reading/interaction acceptance.','Blink events are annotations, not lid simulation. Unreachable targets require head/body behavior, never clamped.']});
console.log('FACE_ATTENTION_AUDIT '+JSON.stringify(results.map(({rows,...r})=>r)));
