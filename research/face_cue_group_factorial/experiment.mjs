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
import {FACIAL_UNITS} from '../../site/human/facial-controls.js';
const [mode,out='evidence']=process.argv.slice(2);
const both=(l,r,v)=>({[l]:v,[r]:v});
const smile=v=>both('MouthLeftPullUp','MouthRightPullUp',v),down=v=>both('MouthLeftPullDown','MouthRightPullDown',v),cheek=v=>both('LeftCheekUp','RightCheekUp',v),squint=v=>both('LeftLowerLidUp','RightLowerLidUp',v),brow=v=>both('LeftInnerBrowUp','RightInnerBrowUp',v),outer=v=>both('LeftOuterBrowUp','RightOuterBrowUp',v),knit=v=>both('LeftBrowDown','RightBrowDown',v),close=v=>both('LeftUpperLidClosed','RightUpperLidClosed',v),side=v=>both('MouthLeftPullSide','MouthRightPullSide',v);
const recipes=[
 ['broad-grin',{...smile(.85),...cheek(.6),...squint(.3),JawDrop:.22}],
 ['closed-grin',{...smile(.8),...cheek(.55),...squint(.2)}],
 ['smirk',{MouthLeftPullUp:.7,LeftCheekUp:.25,RightOuterBrowUp:.2}],
 ['smug-pose',{MouthRightPullUp:.45,RightCheekUp:.18,LeftOuterBrowUp:.35,...close(.18)}],
 ['pout',{LipsKiss:.35,lowerLipForward:.55,...down(.2),...brow(.18)}],
 ['polite-smile',{...smile(.38),...cheek(.1)}],
 ['interested-listening',{...outer(.24),...brow(.15),...smile(.12)}],
 ['bored-pose',{...close(.4),...down(.18),lowerLipForward:.1}],
 ['distracted-cue',{LeftOuterBrowUp:.28,RightBrowDown:.13,JawDrop:.1}],
 ['skeptical-cue',{LeftOuterBrowUp:.55,MouthRightPullUp:.15,...squint(.1)}],
 ['suppressed-amusement',{MouthRightPullUp:.38,RightCheekUp:.2,lowerLipUp:.18}],
 ['thought-reaction',{...knit(.35),...squint(.22),lowerLipBackward:.18}]
];

const selected=recipes.filter(([id])=>['broad-grin','closed-grin','pout','skeptical-cue'].includes(id));
const m=await modelFor(mode),immutable=sourceHash(m),ix=m.meshes.findIndex(x=>x.skin===0);assert(ix>=0);
clear(m);const base=m.vertices(ix).slice(),baseHash=hash(base),mesh=m.meshes[ix];
const moved=new Set();
for(const [,u] of recipes){setPose(m,{faceUnits:u});const p=m.vertices(ix);for(let i=0;i<mesh.count;i++)if(dist(point(p,i),point(base,i))>1e-7)moved.add(i)}
clear(m);assert.equal(hash(m.vertices(ix)),baseHash);assert(moved.size>0);
const triangles=[],edgeMap=new Map();
for(let i=0;i<mesh.indices.length;i+=3){const v=Array.from(mesh.indices.subarray(i,i+3));if(!v.some(x=>moved.has(x)))continue;const a=area(...v.map(x=>point(base,x)));if(a>1e-12)triangles.push({v,a,id:i/3});for(let k=0;k<3;k++){const a=v[k],b=v[(k+1)%3],ids=[Math.min(a,b),Math.max(a,b)],key=ids.join(':');const len=dist(point(base,a),point(base,b));if(len>1e-8)edgeMap.set(key,{v:ids,len,id:key})}}
const edges=[...edgeMap.values()];assert(triangles.length>0&&edges.length>0);
function metric(p){let ms=0,mx=0;const ef=[],af=[];for(const i of moved){const d=dist(point(p,i),point(base,i));assert(Number.isFinite(d));ms+=d*d;mx=Math.max(mx,d)}
 for(const e of edges){const r=dist(point(p,e.v[0]),point(p,e.v[1]))/e.len;assert(Number.isFinite(r));if(r<.5||r>1.5)ef.push(e.id)}
 for(const t of triangles){const r=area(...t.v.map(i=>point(p,i)))/t.a;assert(Number.isFinite(r));if(r<.25||r>2)af.push(t.id)}
 return {rms:Math.sqrt(ms/moved.size),max:mx,edgeFlags:ef,areaFlags:af}}
function group(id,k){
 if(id==='pout')return ['LipsKiss','lowerLipForward'].includes(k)?0:k.includes('PullDown')?1:2;
 if(id==='skeptical-cue')return k.includes('Brow')?0:k.includes('Mouth')?1:2;
 return k.includes('Mouth')?0:k.includes('Cheek')?1:2;
}
const trial=[];
for(let i=0;i<8;i++){const codes=[i&4?1:-1,i&2?1:-1,i&1?1:-1];trial.push({id:'c'+i,codes,gain:codes.map(x=>x===1?1:.5)})}
trial.push({id:'center',codes:[0,0,0],gain:[.75,.75,.75]},{id:'center-repeat',codes:[0,0,0],gain:[.75,.75,.75]},{id:'global-low',codes:null,gain:[.5,.5,.5]});
const ordered=[7,2,8,4,0,10,5,3,9,1,6],rows=[],contrasts=[];
const evaluate=(id,u,gain)=>{setPose(m,{faceUnits:Object.fromEntries(Object.entries(u).map(([k,v])=>[k,v*.85*gain[group(id,k)]]))});const p=m.vertices(ix).slice();m.pose('standing',0);assert.equal(hash(m.vertices(ix)),hash(p));clear(m);assert.equal(hash(m.vertices(ix)),baseHash);return p};
assert.equal(metric(base).edgeFlags.length,0);assert.equal(metric(base).areaFlags.length,0);
for(const [id,u] of selected){
 assert.equal(new Set(Object.keys(u).map(k=>group(id,k))).size,3);
 const full=evaluate(id,u,[1,1,1]),original=metric(full);assert(original.rms>0);
 const edgeSet=new Set(original.edgeFlags),areaSet=new Set(original.areaFlags);
 const r=[];
 for(const n of ordered){const t=trial[n],p=evaluate(id,u,t.gain),v=metric(p);let a=0,b=0,c=0;for(const i of moved){const x=sub(point(p,i),point(base,i)),y=sub(point(full,i),point(base,i));a+=dot(x,y);b+=dot(x,x);c+=dot(y,y)}
 const retention=v.rms/original.rms,cos=b>0&&c>0?a/Math.sqrt(b*c):null,newEdges=v.edgeFlags.filter(x=>!edgeSet.has(x)),newAreas=v.areaFlags.filter(x=>!areaSet.has(x));
 const eligible=(v.edgeFlags.length<original.edgeFlags.length||v.areaFlags.length<original.areaFlags.length)&&v.edgeFlags.length<=original.edgeFlags.length&&v.areaFlags.length<=original.areaFlags.length&&newEdges.length===0&&newAreas.length===0&&retention>=.90&&cos!==null&&cos>=.98;
 const row={expression:id,case:t.id,codes:t.codes,gain:t.gain,rms:v.rms,retention,cos,edge_count:v.edgeFlags.length,area_count:v.areaFlags.length,edgeFlags:v.edgeFlags,areaFlags:v.areaFlags,newEdges,newAreas,eligible,hash:hash(p)};
 r.push(row);rows.push(row);
 }const ref=r.find(x=>x.case==='c7');assert.equal(ref.hash,hash(full));assert.deepEqual(ref.edgeFlags,original.edgeFlags);assert.deepEqual(ref.areaFlags,original.areaFlags);
 const center=r.find(x=>x.case==='center'),repeat=r.find(x=>x.case==='center-repeat');assert.equal(center.hash,repeat.hash);
 assert.equal(r.find(x=>x.case==='global-low').hash,r.find(x=>x.case==='c0').hash);
 for(const metric of ['rms','edge_count','area_count']){const corners=r.filter(x=>x.codes?.every(c=>c!==0));assert.equal(corners.length,8);const effects={};for(const axes of [[0],[1],[2],[0,1],[0,2],[1,2],[0,1,2]])effects[axes.join('*')]=corners.reduce((s,x)=>s+x[metric]*axes.reduce((a,i)=>a*x.codes[i],1),0)/4;contrasts.push({expression:id,metric,effects})}
}
assert.equal(sourceHash(m),immutable);assert.equal(rows.length,44);
const report={scope:'ACTUAL_SOURCE_CUE_GROUP_FACTORIAL_GEOMETRY_SCREEN',mode,source:immutable,region_vertices:moved.size,edges:edges.length,triangles:triangles.length,recipes:selected.map(([id,u])=>({id,groups:Object.fromEntries(Object.keys(u).map(k=>[k,group(id,k)]))})),rows,contrasts,limits:['Frozen .85 source intensity and group scales .5/1; no geometry edits, only source cue composition.','Exploratory edge/area flags, .90 RMS retention and .98 vector cosine are engineering criteria, not expression recognition or anatomical validity.','Centered repeats are reproducibility checks, not independent subjects; global-low duplicates the all-low corner intentionally.']};
await write(out,'receipt.json',report);
console.log('FACE_CUE_GROUP_AUDIT '+JSON.stringify({mode,rows:rows.length,eligible:rows.filter(x=>x.eligible).length,byExpression:selected.map(([id])=>{const r=rows.filter(x=>x.expression===id),b=r.find(x=>x.case==='c7');return {id,baseline:[b.edge_count,b.area_count],eligible:r.filter(x=>x.eligible).map(({case:c,edge_count,area_count,retention,cos})=>({case:c,edge_count,area_count,retention,cos})),bestFlags:Math.min(...r.map(x=>x.edge_count+x.area_count))}})}));
