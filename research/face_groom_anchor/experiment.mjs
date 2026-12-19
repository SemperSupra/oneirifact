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
const trials=[{brow:0,blink:0},{brow:.7,blink:0},{brow:0,blink:.7},{brow:.7,blink:.7}],rows=[];
for(const t of trials){setPose(m,{leftBrowRaise:t.brow,rightBrowRaise:t.brow,leftBlink:t.blink,rightBlink:t.blink});const posed=m.vertices(ix).slice(),h=hash(posed);
 for(const a of anchors){const v=a.v.map(i=>point(posed,i)),restRoot=blend(a.base),root=blend(v),oracle=blend(a.v.map(skinPoint)),err=dist(root,oracle);assert(err<5e-7);
 const nearest=a.base.map((p,i)=>({i,d:dist(p,restRoot)})).sort((a,b)=>a.d-b.d)[0].i,near=add(restRoot,sub(v[nearest],a.base[nearest]));const fixedError=dist(root,restRoot),nearestError=dist(root,near);
 for(const length of [.004,.010]){if(area(...v)<1e-12){rows.push({group:a.group,triangle:a.i/3,brow:t.brow,blink:t.blink,length_m:length,status:'HELD_DEGENERATE_TRIANGLE'});continue}
 const g=guide(v,length),rootError=dist(g[0],root),lenError=Math.abs(dist(g[0],g[1])+dist(g[1],g[2])-length);assert(rootError<1e-12&&lenError<1e-10);
 rows.push({group:a.group,triangle:a.i/3,score:a.score,brow:t.brow,blink:t.blink,length_m:length,status:'CANDIDATE_ROOT_TRANSPORT',fixedError,nearestError,barycentricOracleError:err,guideLengthError:lenError,rootError})}
 }m.pose('standing',0);assert.equal(hash(m.vertices(ix)),h);clear(m);assert.equal(hash(m.vertices(ix)),neutralHash)}
assert.equal(sourceHash(m),immutable);assert.equal(rows.length,256);
const good=rows.filter(x=>x.status==='CANDIDATE_ROOT_TRANSPORT'),active=good.filter(x=>x.brow||x.blink);assert(active.some(x=>x.fixedError>1e-5));assert(active.some(x=>x.nearestError>1e-7));
const report={scope:'ACTUAL_SOURCE_BROW_LID_CANDIDATE_GROOM_ROOT_TRANSPORT',mode,source:immutable,anchors:anchors.length,rows:rows.length,held:rows.length-good.length,active_max_fixed_error_m:Math.max(...active.map(x=>x.fixedError)),active_max_nearest_error_m:Math.max(...active.map(x=>x.nearestError)),max_barycentric_oracle_error_m:Math.max(...good.map(x=>x.barycentricOracleError)),max_guide_length_error_m:Math.max(...good.map(x=>x.guideLengthError)),samples:rows,limits:['Candidate triangles from source skin weights, not anatomical follicle or lid-margin localization.','Original two-segment guides, no hair dynamics, eyelash-globe/skin collisions or visual acceptance.','Independent weighted-skin arithmetic oracle, no source modification or raw geometry export.']};
await write(out,'receipt.json',report);const {samples,...summary}=report;console.log('FACE_GROOM_AUDIT '+JSON.stringify(summary));
