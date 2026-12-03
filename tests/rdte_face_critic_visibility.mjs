/* Actual source head-surface closeup and finite-sample deformation diagnostics.
 * Original renderer: orthographic triangle projection, painter order, neutral
 * geometry shading. No physically based rendering or anatomy/realism approval.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {FACIAL_UNITS} from '../site/human/facial-controls.js';
import {compileDetailControls} from '../site/human/detail-controls.js';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {readMotionFixture} from './motion_fixture.mjs';
const out=process.argv[2]||'face-closeup-evidence';await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const both=(l,r,v)=>({[l]:v,[r]:v});
const smile=v=>both('MouthLeftPullUp','MouthRightPullUp',v);
const cheek=v=>both('LeftCheekUp','RightCheekUp',v);
const brow=v=>both('LeftInnerBrowUp','RightInnerBrowUp',v);
const knit=v=>both('LeftBrowDown','RightBrowDown',v);
const close=v=>both('LeftUpperLidClosed','RightUpperLidClosed',v);
const squint=v=>both('LeftLowerLidUp','RightLowerLidUp',v);
const down=v=>both('MouthLeftPullDown','MouthRightPullDown',v);
const spread=v=>both('MouthLeftPullSide','MouthRightPullSide',v);
const cases=[
 ['neutral',{}],['happiness',{...smile(.7),...cheek(.4),...squint(.15)}],
 ['sadness',{...down(.55),...brow(.55),...knit(.15)}],
 ['anger',{...knit(.65),...squint(.35),UpperLipUp:.25}],
 ['fear',{...brow(.6),...both('LeftUpperLidOpen','RightUpperLidOpen',.55),...spread(.3),JawDrop:.25}],
 ['disgust',{NoseWrinkler:.65,UpperLipUp:.45,...knit(.25)}],
 ['surprise',{...both('LeftOuterBrowUp','RightOuterBrowUp',.65),...brow(.5),...both('LeftUpperLidOpen','RightUpperLidOpen',.6),JawDrop:.55}],
 ['skepticism',{LeftOuterBrowUp:.6,MouthRightPullUp:.18}],
 ['lifting-grimace',{...knit(.55),...squint(.55),...spread(.35),JawDrop:.2}],
 ['speech-wide',{...spread(.6),JawDrop:.12}],
 ['speech-rounded',{LipsKiss:.55,JawDrop:.2}],
 ['bite',{JawDrop:.55,UpperLipUp:.18}],
 ['chew-left',{ChinLeft:.3,LeftCheekUp:.15,JawDrop:.2}],
 ['kiss-pucker',{LipsKiss:.65,...close(.35)}],
 ['portrait',{...smile(.22),...cheek(.13)}],
 ['blink',{...close(1)}],['wink',{LeftUpperLidClosed:1}],
 ['smiling-speech',{...smile(.3),JawDrop:.4}]
];
const set=new Set(FACIAL_UNITS);for(const [,u] of cases)for(const [k,v] of Object.entries(u)){assert(set.has(k));assert(v>=0&&v<=1)}
const pt=(p,i)=>Array.from(p.subarray(i*3,i*3+3));
const sub=(a,b)=>a.map((v,i)=>v-b[i]);const norm=a=>Math.hypot(...a);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const ratioStats=v=>{const a=[...v].sort((x,y)=>x-y);assert(a.length>0&&a.every(Number.isFinite));const q=p=>a[Math.floor((a.length-1)*p)];return {count:a.length,min:a[0],p01:q(.01),p05:q(.05),median:q(.5),p95:q(.95),p99:q(.99),max:a.at(-1)}};
const triangleArea=(p,t)=>norm(cross(sub(pt(p,t[1]),pt(p,t[0])),sub(pt(p,t[2]),pt(p,t[0]))))*.5;
const nfmt=x=>x.toFixed(2);
const PRIOR={"male":{"source":"00d167fb3403d3e346088523082269eadd0b6286772f2687759d48cde1a8b430","cases":{"neutral":[0,0],"happiness":[11,1],"sadness":[40,2],"anger":[8,0],"fear":[62,0],"disgust":[22,10],"surprise":[178,16],"skepticism":[16,0],"lifting-grimace":[25,2],"speech-wide":[21,0],"speech-rounded":[6,0],"bite":[140,18],"chew-left":[21,0],"kiss-pucker":[18,6],"portrait":[0,0],"blink":[112,2],"wink":[56,1],"smiling-speech":[61,3]}},"female":{"source":"fdb5b25c56d9f9d332194bfa8954ac7c3b27dcc2433878c2100b406430af94f5","cases":{"neutral":[0,0],"happiness":[17,5],"sadness":[34,0],"anger":[8,0],"fear":[50,0],"disgust":[18,6],"surprise":[170,4],"skepticism":[11,0],"lifting-grimace":[38,0],"speech-wide":[11,0],"speech-rounded":[2,0],"bite":[128,6],"chew-left":[17,0],"kiss-pucker":[26,6],"portrait":[3,0],"blink":[110,6],"wink":[55,3],"smiling-speech":[49,0]}}};
// Orthographic point-sample visibility, not whole-element visibility.
// Two independent depth calculations: projected barycentric interpolation
// and 3D Moller-Trumbore ray/triangle intersection. Both use the same
// display exterior triangle set; no other actor, eyes, hair or organs.
const VISIBLE_EPS=1e-6,OCCLUDED_EPS=1e-4;
function classifyDepth(gap){
 if(gap===null||!Number.isFinite(gap)||gap < -VISIBLE_EPS)return 'UNKNOWN';
 if(gap>OCCLUDED_EPS)return 'OCCLUDED';
 if(Math.abs(gap)<=VISIBLE_EPS)return 'VISIBLE_SAMPLE';
 return 'UNKNOWN';
}
function camera(view,front){
 return view==='front'?{dir:[0,0,front],proj:q=>[front*q[0],q[1],front*q[2]]}:{dir:[1,0,0],proj:q=>[-front*q[2],q[1],q[0]]};
}
function sceneDepth(p,indices,view,front){
 const {dir,proj}=camera(view,front), triangles=[];
 for(let j=0;j<indices.length;j+=3){
  const vertices=[indices[j],indices[j+1],indices[j+2]].map(i=>pt(p,i));
  const [a,b,c]=vertices.map(proj),e1=sub(vertices[1],vertices[0]),e2=sub(vertices[2],vertices[0]);
  triangles.push({vertices,a,b,c,e1,e2,minx:Math.min(a[0],b[0],c[0]),maxx:Math.max(a[0],b[0],c[0]),miny:Math.min(a[1],b[1],c[1]),maxy:Math.max(a[1],b[1],c[1])});
 }
 const ray=dir.map(x=>-x),cameraDepth=Math.max(...triangles.map(t=>Math.max(t.a[2],t.b[2],t.c[2])))+1;
 return {query:q=>{
   const [x,y,z]=proj(q),origin=q.map((v,k)=>v+dir[k]*(cameraDepth-z));let maxA=-Infinity,maxB=-Infinity;
   for(const t of triangles){
    if(x<t.minx-1e-9||x>t.maxx+1e-9||y<t.miny-1e-9||y>t.maxy+1e-9)continue;
    const {a,b,c}=t;
    const den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1]);
    if(Math.abs(den)>1e-15){
     const u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den;
     const v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den,w=1-u-v;
     if(Math.min(u,v,w)>=-1e-8)maxA=Math.max(maxA,u*a[2]+v*b[2]+w*c[2]);
    }
    const h=cross(ray,t.e2),det=dot(t.e1,h);
    if(Math.abs(det)>1e-15){
     const f=1/det,delta=sub(origin,t.vertices[0]),u=f*dot(delta,h),k=cross(delta,t.e1),v=f*dot(ray,k),d=f*dot(t.e2,k);
     if(u>=-1e-8&&v>=-1e-8&&u+v<=1+1e-8&&d>=0)maxB=Math.max(maxB,cameraDepth-d);
    }
   }
   const a=Number.isFinite(maxA)?maxA-z:null,b=Number.isFinite(maxB)?maxB-z:null;
   const ca=classifyDepth(a),cb=classifyDepth(b);
   const agree=ca===cb&&(a===null&&b===null||a!==null&&b!==null&&Math.abs(a-b)<=VISIBLE_EPS);
   return {state:agree?ca:'UNKNOWN',projected_depth_gap_m:a,ray_depth_gap_m:b,projected_state:ca,ray_state:cb,methods_agree:agree};
 }};
}
function visibilityControls(){
 const p=new Float64Array([-1,-1,0,1,-1,0,0,1,0,-1,-1,.1,1,-1,.1,0,1,.1]);
 const d=sceneDepth(p,[0,1,2,3,4,5],'front',1);
 for(const [q,expected] of [[[0,0,0],'OCCLUDED'],[[0,0,.1],'VISIBLE_SAMPLE'],[[2,2,0],'UNKNOWN'],[[0,0,.10005],'UNKNOWN']]){
  const r=d.query(q);assert.equal(r.state,expected);assert(r.methods_agree);
 }
 const reverse=sceneDepth(p,[0,1,2,3,4,5],'front',-1);
 assert.equal(reverse.query([0,0,0]).state,'VISIBLE_SAMPLE');
 assert.equal(reverse.query([0,0,.1]).state,'OCCLUDED');
}
visibilityControls();

const receipts=[];
const manifest=[];
for(const [sex,id] of [['male','r245-male185flat'],['female','r245-female155flat']]){
 const m=new MotionModel(await readMotionFixture('site/motion/data',id));const source=hash(m.buffer);
 const i=m.meshes.findIndex(x=>x.skin===0);assert(i>=0);const mesh=m.meshes[i];
 m.setPoseOverrides(new Map());m.pose('standing',0);const base=m.vertices(i).slice(),baseHash=hash(base);
 const ys=Array.from(base).filter((_,k)=>k%3===1),ylo=Math.min(...ys),yhi=Math.max(...ys),height=yhi-ylo;
 assert(height>.9&&height<2.6,'Expected standing adult source height');
 const cutoff=yhi-height*.175,region=new Set();
 for(let v=0;v<mesh.count;v++)if(base[v*3+1]>=cutoff)region.add(v);
 assert(region.size>100&&region.size<mesh.count*.5,'Expected bounded head crop');
 const tris=[];const ix=mesh.displayIndices||mesh.indices;
 for(let j=0;j<ix.length;j+=3){const t=[ix[j],ix[j+1],ix[j+2]];if(t.every(v=>region.has(v)))tris.push(t)}
 assert(tris.length>100,'Expected actual head triangles');
 const edgeKeys=new Set();for(const t of tris)for(const [a,b] of [[t[0],t[1]],[t[1],t[2]],[t[2],t[0]]])edgeKeys.add([Math.min(a,b),Math.max(a,b)].join(':'));
 const edges=[...edgeKeys].map(k=>k.split(':').map(Number)).map(([a,b])=>({a,b,length:norm(sub(pt(base,a),pt(base,b)))})).filter(e=>e.length>1e-8);
 const areaBase=tris.map(t=>triangleArea(base,t));
 const bounds=[0,1,2].map(axis=>{const v=[...region].map(q=>base[q*3+axis]);return [Math.min(...v),Math.max(...v)]});
 const center=bounds.map(([a,b])=>(a+b)/2);
 const span=Math.max(...bounds.map(([a,b])=>b-a));const scale=250/span;
 const head=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='head');
 const lip=m.skins[0].joints.find(j=>m.doc.nodes[j].name==='oris06');
 assert(head!==undefined&&lip!==undefined,'Required source head and lip helpers');
 const facing=m.worlds[lip][14]-m.worlds[head][14];
 assert(Math.abs(facing)>1e-5,'Cannot infer frontal direction from source helper locations');
 const front=Math.sign(facing);
 
 const project=(q,view)=>{
   const p=view==='front'?[front*(q[0]-center[0]),q[1]-center[1]]:[-front*(q[2]-center[2]),q[1]-center[1]];
   return [150+p[0]*scale,150-p[1]*scale];
 };
 const midpoint=(p,ids)=>[0,1,2].map(k=>ids.reduce((acc,v)=>acc+p[v*3+k],0)/ids.length);
 const patch=q=>bounds.map(([a,b],k)=>Math.max(0,Math.min(3,Math.floor(4*(q[k]-a)/(b-a||1))))).join(':');
 const influence=ids=>{
   const totals=new Map();
   for(const v of ids)for(let set=0;set<mesh.weightSets;set++)for(let k=0;k<4;k++){
    const w=mesh.weights[set][v*4+k],j=mesh.joints[set][v*4+k];if(w<=0)continue;
    const node=m.skins[mesh.skin].joints[j],name=m.doc.nodes[node].name||'';
    const old=totals.get(j)||{joint:j,node,name,weight:0};old.weight+=w/ids.length;totals.set(j,old);
   }
   const entries=[...totals.values()].sort((a,b)=>b.weight-a.weight||a.joint-b.joint);
   const total=entries.reduce((n,x)=>n+x.weight,0);assert(Math.abs(total-1)<2e-5);
   return {entries,weight_sum:total,dominant:entries[0].weight>=.5?entries[0].name:null,scope:'source skin influence association; not anatomical segmentation'};
 };
 const locate=(p,kind,ids,ratio)=>{
   const source_point_m=midpoint(base,ids),posed_point_m=midpoint(p,ids);
   return {kind,vertex_ids:ids,ratio,source_point_m,posed_point_m,patch:patch(source_point_m),
     projection_px:{front:project(posed_point_m,'front'),profile:project(posed_point_m,'profile')},skin_influence:influence(ids)};
 };

 const render=(p,view,findings)=>{
   const projection=q=>view==='front'?[front*(q[0]-center[0]),q[1]-center[1],front*q[2]]:[-front*(q[2]-center[2]),q[1]-center[1],q[0]];
   const eye=view==='front'?[0,0,front]:[1,0,0];
   const draw=tris.map(t=>{
     const v=t.map(k=>pt(p,k)),r=v.map(projection);
     const n=cross(sub(v[1],v[0]),sub(v[2],v[0])),nn=norm(n);
     const light=nn?Math.abs(dot(n,eye))/nn:0;
     const shade=Math.round(104+120*light),depth=r.reduce((a,q)=>a+q[2],0)/3;
     const d=r.map(q=>nfmt(150+q[0]*scale)+','+nfmt(150-q[1]*scale)).join(' ');
     return {depth,d,shade};
   }).sort((a,b)=>a.depth-b.depth);
   return '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300" viewBox="0 0 300 300"><rect width="300" height="300" fill="#222831"/>'+draw.map(t=>'<polygon points="'+t.d+'" fill="rgb('+t.shade+','+t.shade+','+t.shade+')" stroke="rgb('+t.shade+','+t.shade+','+t.shade+')" stroke-width=".25"/>').join('')+findings.filter(f=>f.visibility[view].state==='VISIBLE_SAMPLE').map(f=>{const [x,y]=f.projection_px[view];return '<circle cx="'+nfmt(x)+'" cy="'+nfmt(y)+'" r="1.7" fill="'+(f.kind==='edge'?'#ff6655':'#ffd34d')+'" opacity=".8"/>';}).join('')+'</svg>\n';
 };
 const observations=[];
 for(const [name,faceUnits] of cases){
   m.setPoseOverrides(new Map());m.pose('standing',0);
   const ctl=compileDetailControls(m,{faceUnits});m.setPoseOverrides(ctl.overrides,ctl.receipt);m.pose('standing',0);const p=m.vertices(i).slice(),h=hash(p);
   let moved=0,headMoved=0,maxMove=0,maxOutside=0;
   for(let v=0;v<mesh.count;v++){const d=norm(sub(pt(base,v),pt(p,v)));assert(Number.isFinite(d));if(d>1e-7){moved++;if(region.has(v))headMoved++}maxMove=Math.max(maxMove,d);if(!region.has(v))maxOutside=Math.max(maxOutside,d)}
   if(name!=='neutral')assert(headMoved>0,'Expected head mesh response: '+name);
   const er=edges.map(e=>norm(sub(pt(p,e.a),pt(p,e.b)))/e.length);
   const ar=tris.map((t,j)=>areaBase[j]>1e-12?triangleArea(p,t)/areaBase[j]:null).filter(x=>x!==null);
   const flagged={edge_ratio_outside_half_to_one_and_half:er.filter(v=>v<.5||v>1.5).length,area_ratio_outside_quarter_to_four:ar.filter(v=>v<.25||v>4).length};
   assert.equal(source,PRIOR[sex].source);
   assert.deepEqual(Object.values(flagged),PRIOR[sex].cases[name]);
   const findings=[];
   for(let j=0;j<edges.length;j++){const e=edges[j],r=er[j];if(r<.5||r>1.5)findings.push(locate(p,'edge',[e.a,e.b],r))}
   for(let j=0;j<tris.length;j++){if(areaBase[j]<=1e-12)continue;const r=triangleArea(p,tris[j])/areaBase[j];if(r<.25||r>4)findings.push(locate(p,'area',tris[j],r))}
   assert.equal(findings.filter(f=>f.kind==='edge').length,Object.values(flagged)[0]);
   assert.equal(findings.filter(f=>f.kind==='area').length,Object.values(flagged)[1]);
   const viewsDepth={front:sceneDepth(p,ix,'front',front),profile:sceneDepth(p,ix,'profile',front)};
   for(const f of findings)f.visibility=Object.fromEntries(Object.entries(viewsDepth).map(([v,d])=>[v,d.query(f.posed_point_m)]));
   const patchCounts={};for(const f of findings){const a=patchCounts[f.patch]||{edge:0,area:0};a[f.kind]++;patchCounts[f.patch]=a;}
   const prefix=sex+'-'+name;
   const views=[];
   if(['surprise','bite','blink'].includes(name))for(const view of ['front','profile']){const file=prefix+'-'+view+'.svg',svg=render(p,view,findings);await fs.writeFile(path.join(out,file),svg);views.push({view,file,sha256:hash(svg),triangles:tris.length})}
   m.pose('standing',0);assert.equal(hash(m.vertices(i)),h);m.setPoseOverrides(new Map());m.pose('standing',0);assert.equal(hash(m.vertices(i)),baseHash);assert.equal(hash(m.buffer),source);
   observations.push({case:name,source_sha256:source,pose_sha256:h,units:faceUnits,moved_vertices:moved,head_moved_vertices:headMoved,max_move_m:maxMove,max_outside_crop_m:maxOutside,edge_length_ratio:ratioStats(er),triangle_area_ratio:ratioStats(ar),screening_flags:flagged,findings,patch_counts:patchCounts,views,source_reset_exact:true,realism:'UNQUALIFIED'});
   manifest.push({sex,name,views,flagged});
 }
 receipts.push({sex,fixture:id,source_sha256:source,baseline_pose_sha256:baseHash,head_region_vertices:region.size,triangles:tris.length,region_selection:'standing source exterior above 82.5% observed height; not anatomically segmented',source_lip_minus_head_z_m:facing,front_sign:front,screening_thresholds:'Exploratory edge [0.5,1.5] and area [0.25,4] ratios; not physiological limits',observations});
}
const report={schema:'oneirifact.rdte.face-critic-visibility/v1',scope:'ACTUAL_SOURCE_POINT_VISIBILITY_AND_SKIN_ASSOCIATION_DIAGNOSTIC',limits:['Orthographic source mesh only; no texture, hair, lighting realism, physical contacts or eye globe registration.','Standing pose only. Kissing is pucker, no second actor; bite/chew do not include food.','Painter sorting is a display witness, not a robust renderer or occlusion oracle. Markers show only two-method agreement on visible point samples against the same display exterior mesh; painter image itself is not a depth oracle. Other meshes/eyes/hair/organs excluded; no whole-element visibility claim.','Crop uses observed height, not anatomical segmentation. Ratios compare the same indexed edges/triangles; no strain tensor, continuous collision, or biomechanical claim.'],models:receipts};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const esc=s=>s.replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
let html='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Oneirifact source facial closeups</title><style>body{font-family:system-ui;background:#1a2028;color:#eee;margin:24px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}article{border:1px solid #667;padding:12px}img{width:50%;height:auto}h2{font-size:1.1rem}a{color:#bbd6ff}</style><h1>Actual source facial defect-screen localization — diagnostic only</h1><p>Unqualified kinematic pose hypotheses; no contact or realism acceptance. Geometry-only front/profile projections; markers indicate exterior-mesh point samples with two agreeing depth methods; not complete-scene visibility or anatomical diagnosis.</p><p><a href="receipt.json">Source and numerical receipts</a></p><main>';
for(const row of manifest)html+='<article><h2>'+esc(row.sex+' / '+row.name)+'</h2>'+row.views.map(v=>'<img alt="'+esc(row.name+' '+v.view)+'" src="'+esc(v.file)+'">').join('')+'<p>Screening edge / area flags: '+row.flagged.edge_ratio_outside_half_to_one_and_half+' / '+row.flagged.area_ratio_outside_quarter_to_four+'</p></article>';
html+='</main></html>\n';await fs.writeFile(path.join(out,'index.html'),html);
console.log(JSON.stringify({status:report.scope,models:receipts.map(r=>({sex:r.sex,source_sha256:r.source_sha256,region_vertices:r.head_region_vertices,triangles:r.triangles,cases:r.observations.length,views:r.observations.reduce((n,x)=>n+x.views.length,0),max_move_m:Math.max(...r.observations.map(x=>x.max_move_m)),flagged_cases:r.observations.filter(x=>Object.values(x.screening_flags).some(Boolean)).map(x=>({case:x.case,flags:x.screening_flags}))})),limits:report.limits}));
