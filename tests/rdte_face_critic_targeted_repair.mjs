/* Actual source face displacement correction R&D. This is a derived mesh
 * experiment, NOT a skin-weight edit or anatomical muscle/contact solver.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {compileDetailControls} from '../site/human/detail-controls.js';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {readMotionFixture} from './motion_fixture.mjs';
const out=process.argv[2]||'face-local-correction-evidence';await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const both=(l,r,v)=>({[l]:v,[r]:v});
const smile=v=>both('MouthLeftPullUp','MouthRightPullUp',v);
const cheek=v=>both('LeftCheekUp','RightCheekUp',v);
const brow=v=>both('LeftInnerBrowUp','RightInnerBrowUp',v);
const close=v=>both('LeftUpperLidClosed','RightUpperLidClosed',v);
const spread=v=>both('MouthLeftPullSide','MouthRightPullSide',v);
const cases=[
 ['neutral',{}],['surprise',{...both('LeftOuterBrowUp','RightOuterBrowUp',.65),...brow(.5),...both('LeftUpperLidOpen','RightUpperLidOpen',.6),JawDrop:.55}],
 ['bite',{JawDrop:.55,UpperLipUp:.18}],['blink',{...close(1)}],
 ['fear',{...brow(.6),...both('LeftUpperLidOpen','RightUpperLidOpen',.55),...spread(.3),JawDrop:.25}],
 ['kiss-pucker',{LipsKiss:.65,...close(.35)}],['smiling-speech',{...smile(.3),JawDrop:.4}],['portrait',{...smile(.22),...cheek(.13)}]
];
const pt=(p,i)=>Array.from(p.subarray(i*3,i*3+3));
const sub=(a,b)=>a.map((v,i)=>v-b[i]);const norm=a=>Math.hypot(...a);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dist=(p,a,b)=>norm(sub(pt(p,a),pt(p,b)));
const area=(p,t)=>norm(cross(sub(pt(p,t[1]),pt(p,t[0])),sub(pt(p,t[2]),pt(p,t[0]))))*.5;
const quantile=(a,q)=>{const s=[...a].sort((a,b)=>a-b);return s[Math.floor((s.length-1)*q)]};
function topology(mesh,base){
 let ylo=Infinity,yhi=-Infinity;for(let i=1;i<base.length;i+=3){ylo=Math.min(ylo,base[i]);yhi=Math.max(yhi,base[i])}
 const cutoff=yhi-.175*(yhi-ylo),region=new Set();
 const byCoord=new Map(),vertexGroup=new Int32Array(mesh.count),groups=[];
 for(let v=0;v<mesh.count;v++){if(base[v*3+1]>=cutoff)region.add(v);const key=pt(base,v).join(',');let g=byCoord.get(key);if(g===undefined){g=groups.length;groups.push([]);byCoord.set(key,g)}groups[g].push(v);vertexGroup[v]=g}
 const tris=[],edgeMap=new Map(),display=mesh.displayIndices||mesh.indices;
 for(let j=0;j<display.length;j+=3){const t=[display[j],display[j+1],display[j+2]];
  if(!t.some(v=>region.has(v)))continue;
  if(t.every(v=>region.has(v)))tris.push(t);
  for(const [a0,b0] of [[t[0],t[1]],[t[1],t[2]],[t[2],t[0]]]){
   const a=Math.min(a0,b0),b=Math.max(a0,b0);if(!region.has(a)&&!region.has(b))continue;
   const key=a+':'+b;if(edgeMap.has(key))continue;const l=dist(base,a,b);
   if(l>1e-8)edgeMap.set(key,{a,b,l,key,g:vertexGroup[a],h:vertexGroup[b]});
  }
 }
 assert(region.size>100&&tris.length>100&&edgeMap.size>100);
 const areas=tris.map((t,i)=>({t,i,a:area(base,t)})).filter(x=>x.a>1e-12);
 return {region,groups,vertexGroup,tris,areas,edges:[...edgeMap.values()]};
}
function evaluate(base,target,p,T){
 const edgeRatios=T.edges.map(e=>dist(p,e.a,e.b)/e.l);
 const areaRatios=T.areas.map(t=>area(p,t.t)/t.a);
 const edgeBad=new Set(T.edges.filter((_,i)=>edgeRatios[i]<.5||edgeRatios[i]>1.5).map(e=>e.key));
 const areaBad=new Set(T.areas.filter((_,i)=>areaRatios[i]<.25||areaRatios[i]>4).map(t=>t.i));
 let targetSq=0,actualSq=0,errorSq=0,targetPeak=0,actualPeak=0,correctionPeak=0,maxOutside=0,maxSeamDelta=0;
 const amplitudes=[];
 for(let v=0;v<base.length/3;v++){
  const a=norm(sub(pt(target,v),pt(base,v))),b=norm(sub(pt(p,v),pt(base,v))),e=norm(sub(pt(p,v),pt(target,v)));
  targetSq+=a*a;actualSq+=b*b;errorSq+=e*e;targetPeak=Math.max(targetPeak,a);actualPeak=Math.max(actualPeak,b);correctionPeak=Math.max(correctionPeak,e);if(!T.region.has(v))maxOutside=Math.max(maxOutside,e);
  if(a>1e-6)amplitudes.push({a,b});
 }
 for(const vs of T.groups){if(vs.length<2)continue;const a=vs[0],d0=sub(pt(p,a),pt(target,a));for(const b of vs.slice(1))maxSeamDelta=Math.max(maxSeamDelta,norm(sub(d0,sub(pt(p,b),pt(target,b)))))}
 const topCut=amplitudes.length?quantile(amplitudes.map(x=>x.a),.95):0;
 const top=amplitudes.filter(x=>x.a>=topCut);
 const ratios=top.map(x=>x.b/x.a);
 return {edge_bad:edgeBad,area_bad:areaBad,metrics:{edge_flags:edgeBad.size,area_flags:areaBad.size,edge_min:Math.min(...edgeRatios),edge_p99:quantile(edgeRatios,.99),edge_max:Math.max(...edgeRatios),area_min:Math.min(...areaRatios),area_p99:quantile(areaRatios,.99),area_max:Math.max(...areaRatios),displacement_l2_retention:targetSq?Math.sqrt(actualSq/targetSq):1,peak_displacement_retention:targetPeak?actualPeak/targetPeak:1,relative_target_error:targetSq?Math.sqrt(errorSq/targetSq):0,peak_correction_m:correctionPeak,top5pct_median_amplitude_ratio:ratios.length?quantile(ratios,.5):1,max_outside_crop_correction_m:maxOutside,max_exact_rest_seam_delta_m:maxSeamDelta}};
}
function trial(base,target,T,cap){
 const active=T.groups.map(vs=>vs.every(v=>T.region.has(v))&&vs.some(v=>norm(sub(pt(target,v),pt(base,v)))>1e-6));
 const off=new Float64Array(T.groups.length*3),p=Float64Array.from(target);
 for(let step=0;step<12;step++){
  const delta=new Float64Array(off.length),count=new Uint32Array(T.groups.length);
  for(const e of T.edges){
   if(e.g===e.h||(!active[e.g]&&!active[e.h]))continue;
   const v=sub(pt(p,e.b),pt(p,e.a)),len=norm(v);if(len<1e-10)continue;
   const targetLen=Math.min(1.45*e.l,Math.max(.55*e.l,len));if(targetLen===len)continue;
   const d=v.map(x=>x*(len-targetLen)/len),share=active[e.g]&&active[e.h]?.5:1;
   if(active[e.g]){for(let k=0;k<3;k++)delta[e.g*3+k]+=share*d[k];count[e.g]++}
   if(active[e.h]){for(let k=0;k<3;k++)delta[e.h*3+k]-=share*d[k];count[e.h]++}
  }
  for(let g=0;g<T.groups.length;g++){
   if(!active[g])continue;const j=g*3;
   for(let k=0;k<3;k++)off[j+k]=off[j+k]*.97+(count[g]?.6*delta[j+k]/count[g]:0);
   const length=Math.hypot(off[j],off[j+1],off[j+2]);if(length>cap)for(let k=0;k<3;k++)off[j+k]*=cap/length;
   for(const v of T.groups[g])for(let k=0;k<3;k++)p[v*3+k]=target[v*3+k]+off[j+k];
  }
 }
 assert(p.every(Number.isFinite));return p;
}
function compare(base,target,variant,T,reference,kind){
 const {metrics,edge_bad,area_bad}=evaluate(base,target,variant,T);
 const newEdge=[...edge_bad].filter(k=>!reference.edge_bad.has(k)).length,newArea=[...area_bad].filter(k=>!reference.area_bad.has(k)).length;
 const retained=metrics.displacement_l2_retention>=.90&&metrics.displacement_l2_retention<=1.10&&metrics.peak_displacement_retention>=.85&&metrics.peak_displacement_retention<=1.15&&metrics.top5pct_median_amplitude_ratio>=.85&&metrics.top5pct_median_amplitude_ratio<=1.15&&metrics.relative_target_error<=.20;
 const local=metrics.max_outside_crop_correction_m<=1e-12&&metrics.max_exact_rest_seam_delta_m<=1e-10;
 return {kind,...metrics,new_edge_flags:newEdge,new_area_flags:newArea,pose_retained:retained,local_seam_preserved:local,diagnostic_candidate:kind.startsWith('local')&&retained&&local&&edge_bad.size<reference.edge_bad.size&&area_bad.size<=reference.area_bad.size&&newEdge===0&&newArea===0};
}
// Hypothesis: sequential per-edge corrections with a hard nonregression
// fence can rescue held source poses without creating new bad element IDs.
// Fixed 16 candidates/cap, 3 backtracks each, 2 caps; no tuning on either family.
function retainedAndLocal(metrics){
 return metrics.displacement_l2_retention>=.90&&metrics.displacement_l2_retention<=1.10&&
 metrics.peak_displacement_retention>=.85&&metrics.peak_displacement_retention<=1.15&&
 metrics.top5pct_median_amplitude_ratio>=.85&&metrics.top5pct_median_amplitude_ratio<=1.15&&
 metrics.relative_target_error<=.20&&metrics.max_outside_crop_correction_m<=1e-12&&metrics.max_exact_rest_seam_delta_m<=1e-10;
}
function sequential(base,target,T,reference,cap){
 const active=T.groups.map(vs=>vs.every(v=>T.region.has(v))&&vs.some(v=>norm(sub(pt(target,v),pt(base,v)))>1e-6));
 let p=Float64Array.from(target),current=reference;
 const attempts=[],seen=new Set();
 for(let step=0;step<16;step++){
  // Prefer elements nearest to the acceptance boundary, to isolate the
  // hypothesis that local small improvements are possible; not a severity ranking.
  const choices=T.edges.filter(e=>current.edge_bad.has(e.key)&&!seen.has(e.key)&&e.g!==e.h&&(active[e.g]||active[e.h])).map(e=>{
   const r=dist(p,e.a,e.b)/e.l;
   return {e,r,margin:Math.max(.5-r,r-1.5,0)};
  }).sort((a,b)=>a.margin-b.margin||a.e.a-b.e.a||a.e.b-b.e.b);
  if(!choices.length)break;
  const {e,r}=choices[0];seen.add(e.key);
  const v=sub(pt(p,e.b),pt(p,e.a)),len=norm(v);if(len<1e-10){attempts.push({step,edge:e.key,state:'DEGENERATE_HOLD'});continue}
  const targetLen=Math.min(1.48*e.l,Math.max(.52*e.l,len));
  const d=v.map(x=>x*(len-targetLen)/len),share=active[e.g]&&active[e.h]?.5:1;
  for(const frac of [1,.5,.25]){
   const q=p.slice();let feasible=true;
   for(const [g,sign] of [[e.g,1],[e.h,-1]]){
    if(!active[g])continue;
    const vs=T.groups[g],off=sub(pt(p,vs[0]),pt(target,vs[0])).map((x,k)=>x+sign*frac*share*d[k]);
    if(norm(off)>cap+1e-12){feasible=false;break}
    for(const i of vs)for(let k=0;k<3;k++)q[i*3+k]=target[i*3+k]+off[k];
   }
   if(!feasible){attempts.push({step,edge:e.key,frac,state:'CAP_HOLD'});continue}
   const trial=evaluate(base,target,q,T),metric=trial.metrics;
   const addedEdge=[...trial.edge_bad].filter(k=>!current.edge_bad.has(k)).length,addedArea=[...trial.area_bad].filter(k=>!current.area_bad.has(k)).length;
   const gate=retainedAndLocal(metric)&&trial.edge_bad.size<current.edge_bad.size&&trial.area_bad.size<=current.area_bad.size&&addedEdge===0&&addedArea===0;
   attempts.push({step,edge:e.key,frac,state:gate?'ACCEPT_STEP':'REJECT_STEP',before_edges:current.edge_bad.size,before_areas:current.area_bad.size,added_edges:addedEdge,added_areas:addedArea,...metric});
   if(gate){p=q;current=trial;break}
  }
 }
 const metrics=compare(base,target,p,T,reference,'local-targeted-'+cap);
 const start=reference.metrics;
 assert(metrics.edge_flags<=start.edge_flags&&metrics.area_flags<=start.area_flags&&metrics.new_edge_flags===0&&metrics.new_area_flags===0);
 return {cap,p,metrics,attempts,accepted_steps:attempts.filter(x=>x.state==='ACCEPT_STEP').length};
}

async function obj(file,p,T){
 const vs=[...T.region],map=new Map(vs.map((v,i)=>[v,i+1]));
 const s=['# Derived diagnostic head crop; not anatomical segment; original source units in meters.',...vs.map(v=>'v '+pt(p,v).map(x=>x.toFixed(8)).join(' ')),...T.tris.map(t=>'f '+t.map(v=>map.get(v)).join(' '))].join('\n')+'\n';
 await fs.writeFile(path.join(out,file),s);return {file,sha256:hash(s),vertices:vs.length,triangles:T.tris.length};
}
const models=[];
for(const [sex,id] of [['male','r245-male185flat'],['female','r245-female155flat']]){
 const m=new MotionModel(await readMotionFixture('site/motion/data',id)),source=hash(m.buffer);
 const i=m.meshes.findIndex(x=>x.skin===0);assert(i>=0);const mesh=m.meshes[i];
 m.setPoseOverrides(new Map());m.pose('standing',0);const base=m.vertices(i).slice(),baseHash=hash(base),T=topology(mesh,base),results=[];
 for(const [name,faceUnits] of cases.filter(([name])=>['surprise','bite'].includes(name))){
  const c=compileDetailControls(m,{faceUnits});m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0);const target=m.vertices(i).slice(),targetHash=hash(target);
  const reference=evaluate(base,target,target,T),negative=Float64Array.from(target,(v,k)=>base[k]+.5*(v-base[k])),a=trial(base,target,T,.0015),b=trial(base,target,T,.003);
  const variants=[compare(base,target,target,T,reference,'original'),compare(base,target,negative,T,reference,'global-attenuation-50pct'),compare(base,target,a,T,reference,'local-1.5mm'),compare(base,target,b,T,reference,'local-3mm')];
  for(const x of variants.filter(v=>v.kind.startsWith('local')))assert(x.local_seam_preserved,'No new displacement discontinuity across exact-coordinate rest seam or outside crop');
  if(name==='neutral'){assert.equal(hash(a),hash(Float64Array.from(target)));assert.equal(hash(b),hash(Float64Array.from(target)))}
  // Frozen line-search design. No tuning on the second source family.
  // Candidates are derived head positions only; reject new bad element IDs,
  // insufficient pose retention, or any outside-region/seam changes.
  const grid=[];
  for(const [cap,full] of [['1.5mm',a],['3mm',b]])for(const alpha of [.125,.25,.5,.75,1]){
    const p=Float64Array.from(target,(v,k)=>v+alpha*(full[k]-v));
    const metrics=compare(base,target,p,T,reference,'local-guarded-'+cap+'-'+alpha);
    grid.push({cap,alpha,p,metrics});
  }
  const eligible=grid.filter(x=>x.metrics.diagnostic_candidate);
  eligible.sort((a,b)=>a.metrics.edge_flags-b.metrics.edge_flags||a.metrics.area_flags-b.metrics.area_flags||a.metrics.relative_target_error-b.metrics.relative_target_error||a.metrics.peak_correction_m-b.metrics.peak_correction_m||parseFloat(a.cap)-parseFloat(b.cap)||a.alpha-b.alpha);
  const selected=eligible[0]||null;
  const targeted=[.0015,.003].map(cap=>sequential(base,target,T,reference,cap));
  const qualified=targeted.filter(x=>x.metrics.diagnostic_candidate).sort((a,b)=>a.metrics.edge_flags-b.metrics.edge_flags||a.metrics.area_flags-b.metrics.area_flags||a.metrics.relative_target_error-b.metrics.relative_target_error||a.cap-b.cap);
  const best=qualified[0]||null;
  // Never replace a prior eligible candidate merely because the new method
  // produced one: require lexicographic reduction of the two flag counts.
  let advances=!!best&&!selected;
  if(best&&selected){
    const old=evaluate(base,target,selected.p,T),next=evaluate(base,target,best.p,T);
    advances=next.edge_bad.size<=old.edge_bad.size&&next.area_bad.size<=old.area_bad.size&&
      (next.edge_bad.size<old.edge_bad.size||next.area_bad.size<old.area_bad.size)&&
      [...next.edge_bad].every(k=>old.edge_bad.has(k))&&[...next.area_bad].every(k=>old.area_bad.has(k));
  }
  const products=[];if(advances)products.push(await obj(sex+'-'+name+'-targeted.obj',best.p,T));
  const targeted_report={trials:targeted.map(({p,...r})=>r),selected:best?{cap:best.cap,metrics:best.metrics,pose_sha256:hash(best.p)}:null,advances_prior:advances,decision:advances?'DIAGNOSTIC_ADVANCE':selected?'RETAIN_PRIOR_DIAGNOSTIC':best?'DIAGNOSTIC_CANDIDATE':'HOLD'};
  const guard={grid:grid.map(({cap,alpha,metrics})=>({cap,alpha,...metrics})),
    selected:selected?{cap:selected.cap,alpha:selected.alpha,kind:selected.metrics.kind,pose_sha256:hash(selected.p)}:null,
    decision:selected?'DIAGNOSTIC_CANDIDATE':(reference.edge_bad.size===0&&reference.area_bad.size===0?'KEEP_ORIGINAL':'HOLD'),
    original_pose_sha256:targetHash};
  assert.equal(hash(m.vertices(i)),targetHash);m.setPoseOverrides(new Map());m.pose('standing',0);assert.equal(hash(m.vertices(i)),baseHash);assert.equal(hash(m.buffer),source);
  results.push({case:name,pose_units:faceUnits,source_pose_sha256:targetHash,variants,guard,targeted:targeted_report,products});
 }
 models.push({sex,id,source_sha256:source,head_region_vertices:T.region.size,edge_count:T.edges.length,exact_rest_seam_groups:T.groups.filter(v=>v.length>1).length,results});
}
const report={schema:'oneirifact.rdte.face-targeted-repair/v1',status:'FINITE_SAMPLE_TARGETED_DERIVED_TRIAL_ONLY',design:'Compare prior frozen 2x5 line-search grid with sequential per-edge correction; 2 caps (1.5 and 3 mm), at most 16 distinct flagged edges per cap, fixed 3 backtracks, closest-to-threshold order, no new flagged element IDs at any accepted step, strict edge count reduction and pose/locality/seam gates. Two target held poses and opposite-family paired controls. Known development data, not held-out.',selection:'Frozen 2 caps x 5 interpolation fractions; same gate as baseline. Sort eligible by edge flags, area flags, relative error, peak correction, cap, fraction. No eligible => keep unflagged original or HOLD. Male and female source families evaluated without adaptive tuning; neither is an independent clinical holdout. Never automatic promotion.',limits:['Source masks and skin weights unchanged; outputs are derived OBJ head crops, not rigged replacements.','Thresholds are exploratory, not physiological. No collision, contact, anatomical landmark accuracy, or dynamics.','Same two source-family adult fixtures and authored cases; not held-out human subjects.'],models};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({status:report.status,models:models.map(m=>({sex:m.sex,edge_count:m.edge_count,results:m.results.map(r=>({case:r.case,variants:r.variants.map(v=>({kind:v.kind,edge_flags:v.edge_flags,area_flags:v.area_flags,new_edge_flags:v.new_edge_flags,new_area_flags:v.new_area_flags,retention:v.displacement_l2_retention,peak_retention:v.peak_displacement_retention,error:v.relative_target_error,accepted_diagnostic:v.diagnostic_candidate})),guard_decision:r.guard.decision,guard_selected:r.guard.selected,guard_eligible:r.guard.grid.filter(x=>x.diagnostic_candidate).length,targeted_decision:r.targeted.decision,targeted_selected:r.targeted.selected,accepted_steps:r.targeted.trials.map(t=>t.accepted_steps)}))}))}));
