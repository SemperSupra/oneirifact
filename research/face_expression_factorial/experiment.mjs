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
const times=[0,150,350,650,1000],cases=[];
for(let i=0;i<8;i++){const c=[i&4?1:-1,i&2?1:-1,i&1?1:-1];cases.push({id:'c'+i,c,intensity:c[0]>0?.85:.45,asymmetry:c[1]>0?.35:0,onset:c[2]>0?350:100})}
cases.push({id:'center',c:[0,0,0],intensity:.65,asymmetry:.175,onset:225},{id:'center-repeat',c:[0,0,0],intensity:.65,asymmetry:.175,onset:225});
const order=[5,1,8,7,3,0,9,6,2,4];const byId=cases.map((_,i)=>cases[order[i]]);
const f=(t,onset)=>t===1000?0:t<=onset?t/onset:t<=650?1:(1000-t)/350;
const isLeft=k=>k.startsWith('Left')||k.startsWith('MouthLeft'),isRight=k=>k.startsWith('Right')||k.startsWith('MouthRight');
function controls(u,c,t){return Object.fromEntries(Object.entries(u).map(([k,v])=>[k,v*c.intensity*f(t,c.onset)*(isRight(k)?1-c.asymmetry:1)]).filter(([,v])=>v>0))}
assert.equal(recipes.length,12);assert.equal(new Set(recipes.map(x=>x[0])).size,12);
for(const [id,u] of recipes)for(const [k,v] of Object.entries(u)){assert(FACIAL_UNITS.includes(k),id+' '+k);assert(v>=0&&v<=1)}
const m=await modelFor(mode),immutable=sourceHash(m),ix=m.meshes.findIndex(x=>x.skin===0);assert(ix>=0);
clear(m);const base=m.vertices(ix).slice(),baseHash=hash(base),mesh=m.meshes[ix];
// Freeze an observation region using the union of actual source response masks,
// not an anatomy label. Include every incident triangle for the region.
const moved=new Set();
for(const [,u] of recipes){setPose(m,{faceUnits:u});const p=m.vertices(ix);for(let i=0;i<mesh.count;i++)if(dist(point(p,i),point(base,i))>1e-7)moved.add(i)}
clear(m);assert.equal(hash(m.vertices(ix)),baseHash);assert(moved.size>0);
const triangles=[],edgeMap=new Map();
for(let i=0;i<mesh.indices.length;i+=3){const v=Array.from(mesh.indices.subarray(i,i+3));if(!v.some(x=>moved.has(x)))continue;const a=area(...v.map(x=>point(base,x)));if(a>1e-12)triangles.push({v,a});for(let k=0;k<3;k++){const a=v[k],b=v[(k+1)%3],ids=[Math.min(a,b),Math.max(a,b)],key=ids.join(':');const len=dist(point(base,a),point(base,b));if(len>1e-8)edgeMap.set(key,{v:ids,len})}}
const edges=[...edgeMap.values()];assert(triangles.length>0&&edges.length>0);
function metric(p){let ms=0,mx=0,n=0,ef=0,af=0,edgeMax=0,areaMax=0;for(const i of moved){const d=dist(point(p,i),point(base,i));assert(Number.isFinite(d));ms+=d*d;mx=Math.max(mx,d);n+=int(d>1e-7)}
 for(const e of edges){const r=dist(point(p,e.v[0]),point(p,e.v[1]))/e.len;assert(Number.isFinite(r));ef+=int(r<.5||r>1.5);edgeMax=Math.max(edgeMax,Math.abs(r-1))}
 for(const t of triangles){const r=area(...t.v.map(i=>point(p,i)))/t.a;assert(Number.isFinite(r));af+=int(r<.25||r>2);areaMax=Math.max(areaMax,Math.abs(r-1))}
 return {rms:Math.sqrt(ms/moved.size),max:mx,moved:n,edgeFlags:ef,areaFlags:af,maxEdgeRatioDeviation:edgeMax,maxAreaRatioDeviation:areaMax}}
function int(v){return v?1:0}
assert.equal(metric(base).edgeFlags,0);assert.equal(metric(base).areaFlags,0);assert.equal(metric(base).rms,0);
const rows=[],effects=[];
for(const [id,u] of recipes){
 const rr=[];
 for(const c of byId){const samples=[];for(const t of times){const faceUnits=controls(u,c,t);setPose(m,{faceUnits});const p=m.vertices(ix).slice(),h=hash(p),v=metric(p);m.pose('standing',0);assert.equal(hash(m.vertices(ix)),h);if(t===0||t===1000)assert.equal(h,baseHash);samples.push({t,...v,hash:h})}
 clear(m);assert.equal(hash(m.vertices(ix)),baseHash);assert(samples.some(x=>x.moved>0),id);
 const peak=Math.max(...samples.map(x=>x.rms)),integral=samples.slice(1).reduce((s,x,i)=>s+(x.t-samples[i].t)*(x.rms+samples[i].rms)/2,0)/1000;
 const row={expression:id,case:c.id,codes:c.c,intensity:c.intensity,asymmetry:c.asymmetry,onset_ms:c.onset,peak_rms:peak,mean_time_rms:integral,peak_edge_flags:Math.max(...samples.map(x=>x.edgeFlags)),peak_area_flags:Math.max(...samples.map(x=>x.areaFlags)),samples};rows.push(row);rr.push(row)}
 const cen=rr.find(x=>x.case==='center'),rep=rr.find(x=>x.case==='center-repeat');assert.deepEqual(cen.samples,rep.samples);
 const corners=rr.filter(x=>x.case.startsWith('c')&&!x.case.startsWith('center'));assert.equal(corners.length,8);
 for(const metric of ['peak_rms','mean_time_rms','peak_edge_flags','peak_area_flags']){
 const e={};for(const axes of [[0],[1],[2],[0,1],[0,2],[1,2],[0,1,2]])e[axes.map(i=>['intensity','asymmetry','onset'][i]).join('*')]=corners.reduce((s,x)=>s+x[metric]*axes.reduce((a,i)=>a*x.codes[i],1),0)/4;
 effects.push({expression:id,metric,effects:e,center_minus_corner_mean:cen[metric]-corners.reduce((s,x)=>s+x[metric],0)/8,repeat_delta:Math.abs(cen[metric]-rep[metric])})}
}
assert.equal(sourceHash(m),immutable);assert.equal(rows.length,120);assert.equal(rows.reduce((n,x)=>n+x.samples.length,0),600);
const receipt={scope:'ACTUAL_SOURCE_EXPRESSION_FACTORIAL_DIAGNOSTIC',mode,source:immutable,recipes:recipes.map(x=>x[0]),factorial:cases,trial_order:order,frames:600,region_vertices:moved.size,edges:edges.length,triangles:triangles.length,rows,effects,limits:['Authored cue hypotheses not observed emotions, cultural priors or full activities.','Source kinematic mesh only; geometry flag thresholds exploratory, not strain or contact acceptance.','No independent identity/age or anatomical qualification.']};await write(out,'receipt.json',receipt);
console.log('FACE_EXPRESSION_AUDIT '+JSON.stringify({mode,frames:receipt.frames,trials:rows.length,region_vertices:moved.size,edges:edges.length,triangles:triangles.length,flagged_trials:rows.filter(x=>x.peak_edge_flags||x.peak_area_flags).length,effects:effects.filter(x=>x.metric==='peak_rms')}));
