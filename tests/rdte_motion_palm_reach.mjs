/* Original isolated actual-source high-five reach candidate bakeoff.
 * A deterministic discovery/held morphology diagnostic, not clinical or physical acceptance. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {auditModelContacts} from '../site/human/contact-audit.js';
import {readMotionFixture} from './motion_fixture.mjs';
import * as original from '../site/human/activity-motion.js';
const output=process.argv[2];assert(output);await fs.mkdir(output,{recursive:true});
const sha=b=>createHash('sha256').update(b).digest('hex');
const pins={
 'site/human/activity-motion.js':'853e110128782703b97200f99664811ed5272ed9',
 'site/human/contact-audit.js':'403c5c99ea64efef7cc139a4a6753864307c432a',
 'site/human/parametric-human.js':'93c0937c2fe3f4a60e980b4b40070d0aa6ca89fa',
 'site/human/secondary-motion.js':'fdc7487601b60aebf7209964ef1479555ccafe08',
 'site/motion/motion-runtime.js':'896a90705dc8364e454eebcf261abdee1dcb62bc',
 'site/motion/anatomy-motion.js':'ebd411aeeb5e0bda2649104334e9282e29da390b',
 'tests/motion_fixture.mjs':'2b3570e45cb51c6cc67cbd246ca89434001dcd34',
 'gallery/motion-release-lock.json':'069ccd02c2bc6a53007bfb3cf1d90b6fbe63fdf1'
};
for(const [p,h] of Object.entries(pins)){const b=await fs.readFile(p);assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),h,p);}
const report={schema:'oneirifact.actual-palm-reach-bakeoff/v1',scope:'source palmar patches, discrete sampled geometry and bounded root/target candidates; no force, support, medical, continuous or technique acceptance',pins,source_pairs:[],discovery:[],held:[],errors:[],files:[],status:'RUNNING'};
const flush=()=>fs.writeFile(path.join(output,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const maxDiff=(a,b)=>{assert.equal(a.length,b.length);let q=0;for(let i=0;i<a.length;i++)q=Math.max(q,Math.abs(a[i]-b[i]));return q;};
async function pair(ids,label){
 const doc={asset:{version:'2.0'},scene:0,scenes:[{nodes:[]}],nodes:[],extras:{oneirifact_diagnostic:'PAIRED_REACH_NOT_PHYSICALLY_QUALIFIED'}},rest=[],meshes=[],skins=[],tracks=[],sources=[];
 for(const [actor,fixture] of ids.entries()){
  const raw=await readMotionFixture('site/motion/data',fixture),digest=sha(new Uint8Array(raw)),m=new MotionModel(raw);
  assert.equal(m.skins.length,1);assert.equal(m.skins[0].joints.length,163);assert.equal(m.maximumInfluences,9);assert.equal(m.maximumWeightSets,3);
  const base=doc.nodes.length;
  for(let i=0;i<m.doc.nodes.length;i++){const n=m.doc.nodes[i];doc.nodes.push({name:'actor-'+actor+'__'+(n.name||'node-'+i),...(n.children?{children:n.children.map(j=>j+base)}:{})});rest.push(structuredClone(m.rest[i]));if(!m.parents.has(i))doc.scenes[0].nodes.push(i+base);}
  skins.push({joints:m.skins[0].joints.map(j=>j+base),inverseBind:m.skins[0].inverseBind.slice()});
  const exterior=m.meshes.filter(x=>x.skin===0&&x.count===13380);assert.equal(exterior.length,1);
  meshes.push({...exterior[0],node:exterior[0].node+base,skin:actor});
  tracks.push(...m.animations[0].tracks.map(t=>({...t,node:t.node+base})));
  sources.push({fixture,digest,raw,joints:163,weightSets:3});
 }
 const packed=serializeMotionGLB({doc,rest,meshes,skins,animations:[{name:'source-context',tracks,duration:Math.max(...tracks.map(t=>t.times.at(-1)))}],poseOverrides:new Map()});
 const m=new MotionModel(packed.buffer.slice(packed.byteOffset,packed.byteOffset+packed.byteLength));
 assert.equal(m.skins.length,2);assert.equal(m.meshes.length,2);assert.equal(m.maximumInfluences,9);assert.equal(m.maximumWeightSets,3);
 for(let i=0;i<2;i++){assert.equal(maxDiff(m.meshes[i].position,meshes[i].position),0);assert.equal(maxDiff(m.meshes[i].indices,meshes[i].indices),0);assert.equal(maxDiff(m.skins[i].inverseBind,skins[i].inverseBind),0);for(let j=0;j<3;j++){assert.equal(maxDiff(m.meshes[i].weights[j],meshes[i].weights[j]),0);assert.equal(maxDiff(m.meshes[i].joints[j],meshes[i].joints[j]),0);}}
 report.source_pairs.push({label,sources:sources.map(({raw,...x})=>x),source_arrays_exact:true,exterior_only:true});
 return {m,sources,packed};
}
const src=await fs.readFile('site/human/activity-motion.js','utf8'),absolute=pathToFileURL(path.resolve('site/human/activity-motion.js'));
const replace=(s,a,b)=>{assert.equal(s.split(a).length,2,'Unique patch anchor '+a);return s.replace(a,b);};
async function engine(cfg){
 if(cfg.id==='baseline')return original;
 let s=replace(src,"distance=(def.id==='partner-counterbalance'?.46:.52)*Math.max(h,partner.height)","distance=(def.id==='partner-counterbalance'?.46:(def.id==='partner-high-five'?"+cfg.distance+":.52))*Math.max(h,partner.height)");
 s=replace(s,"root=[0,rig.root[1],sign*distance/2]","root=[def.id==='partner-high-five'?-sign*"+cfg.lateral+"*minH:0,rig.root[1],sign*distance/2]");
 s=replace(s,"const shared=[0,.88*minH,0]","const shared=[0,"+cfg.height+"*minH,0]");
 const rewritten=s.replace(/(from\s+)(['"])(\.[^'"]+)\2/g,(_,prefix,q,rel)=>prefix+JSON.stringify(new URL(rel,absolute).href));
 return import('data:text/javascript;base64,'+Buffer.from(rewritten).toString('base64'));
}
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),sub=(a,b)=>a.map((x,i)=>x-b[i]);
const baseCfg={id:'baseline',distance:.52,lateral:0,height:.88};
const grid=[baseCfg,...[.36,.44,.52].flatMap(distance=>[0,.10].flatMap(lateral=>[.78,.88].map(height=>({id:'d'+distance+'-x'+lateral+'-h'+height,distance,lateral,height})))).filter(x=>x.distance!==.52||x.lateral!==0||x.height!==.88)];
const discoveryFractions=[.31,.45,.60],heldFractions=[.287,.389,.533,.637];
async function evaluate(model,cfg,fractions){
 const {m,sources}=model,api=await engine(cfg),c=api.compileActivityClip(m,'partner-high-five',{fps:12,duration:5}),clip={...c.animation,name:'high-five-'+cfg.id};
 const old=m.animations.slice();m.animations=[...old,clip];const row={cfg,frames:[],intent:c.receipt.target_evaluation};
 try{
  for(const frac of fractions){
   const t=frac*clip.duration;m.pose(clip.name,t);
   const audit=auditModelContacts(m,{mesh_indices:[0,1],self:true,between:true,floor_y_m:null,max_candidate_pairs:1000000,max_witnesses:4,containment_samples:16});
   assert(audit.coverage.all_requested_pairs_tested&&!audit.coverage.budget_exhausted,'Incomplete geometry budget');
   const p=[0,1].map(i=>audit.actor_support.find(a=>a.actor===i)?.details.find(d=>d.side==='R')?.palm);
   assert(p.every(x=>x?.status==='EVALUATED_SIDE_QUALIFIED_PALMAR_PATCH'&&x.normal),'Source palmar patch missing');
   const wrist=[0,1].map(i=>api.activityHandFrames(m,{actorIndex:i}).R);
   const delta=sub(p[1].point_m,p[0].point_m),ga=dot(delta,p[0].normal),gb=-dot(delta,p[1].normal),tangent=Math.max(Math.hypot(...delta.map((x,i)=>x-ga*p[0].normal[i])),Math.hypot(...delta.map((x,i)=>x+gb*p[1].normal[i])));
   row.frames.push({frac,patch_source_vertices:p.map(x=>x.source_vertex),patch_source_triangles:p.map(x=>x.source_triangles),patch_points_m:p.map(x=>x.point_m),normal_dot:dot(p[0].normal,p[1].normal),patch_gap_m:Math.hypot(...delta),signed_normal_gaps_m:[ga,gb],tangent_m:tangent,wrist_anchor_gap_m:Math.hypot(...sub(wrist[0].palmAnchor,wrist[1].palmAnchor)),contact_status:audit.status,summary:audit.summary,coverage:audit.coverage});
  }
  row.max_gap_m=Math.max(...row.frames.map(x=>x.patch_gap_m));row.worst_normal_dot=Math.max(...row.frames.map(x=>x.normal_dot));row.total_self=row.frames.reduce((s,x)=>s+x.summary.strict_self_crossings,0);row.total_between=row.frames.reduce((s,x)=>s+x.summary.strict_between_crossings,0);row.total_interior=row.frames.reduce((s,x)=>s+x.summary.interior_samples,0);
  row.sampled_scope='EXTERIOR_ONLY; not continuous, pressure or support';row.execution='OBSERVED';
  for(const s of sources)assert.equal(sha(new Uint8Array(s.raw)),s.digest);
  return {row,clip};
 }finally{m.animations=old;}
}
async function record(group,model,cfg,fractions){try{const r=await evaluate(model,cfg,fractions);group.push(r.row);await flush();console.log(JSON.stringify({group:group===report.discovery?'discovery':'held',id:cfg.id,max_gap_m:r.row.max_gap_m,worst_normal_dot:r.row.worst_normal_dot,self:r.row.total_self,between:r.row.total_between,interior:r.row.total_interior}));return r;}catch(e){group.push({cfg,execution:'ERROR',error:String(e)});report.errors.push({cfg,error:String(e)});await flush();throw e;}}
const discovery=await pair(['r245-male155flat','r245-female185flat'],'discovery');
let winner=null;
for(const cfg of grid){const r=await record(report.discovery,discovery,cfg,discoveryFractions);if(cfg.id==='baseline')winner=r.row;}
const baseline=report.discovery[0];
const viable=report.discovery.slice(1).filter(r=>r.total_between===0&&r.total_interior===0&&r.total_self<=baseline.total_self&&r.max_gap_m<baseline.max_gap_m&&r.worst_normal_dot<=baseline.worst_normal_dot);
viable.sort((a,b)=>a.max_gap_m-b.max_gap_m||a.worst_normal_dot-b.worst_normal_dot||a.cfg.id.localeCompare(b.cfg.id));
const ranked=report.discovery.slice(1).sort((a,b)=>a.max_gap_m-b.max_gap_m||a.cfg.id.localeCompare(b.cfg.id));
winner=viable[0]||ranked[0];
report.selection={frozen_before_held:true,eligible_count:viable.length,status:viable.length?'DISCOVERY_RELATIVE_GATE_PASS':'NO_ELIGIBLE_CANDIDATE; best gap retained as diagnostic',selected:winner.cfg,discovery_baseline_gap_m:baseline.max_gap_m,discovery_candidate_gap_m:winner.max_gap_m};await flush();
const held=await pair(['r245-female155flat','r245-male185flat'],'held-morphology');
const hb=await record(report.held,held,baseCfg,heldFractions),hc=await record(report.held,held,winner.cfg,heldFractions);
const relative=hc.row.max_gap_m<hb.row.max_gap_m&&hc.row.total_self<=hb.row.total_self&&hc.row.total_between===0&&hc.row.total_interior===0&&hc.row.worst_normal_dot<=hb.row.worst_normal_dot;
report.held_comparison={relative_gate:relative,baseline_gap_m:hb.row.max_gap_m,candidate_gap_m:hc.row.max_gap_m,baseline_self:hb.row.total_self,candidate_self:hc.row.total_self,baseline_normal:hb.row.worst_normal_dot,candidate_normal:hc.row.worst_normal_dot,absolute_admission:'HELD; actual patch/continuous collision/force and independent reference required'};
for(const {row,clip} of [hb,hc]){const m=held.m,old=m.animations;m.animations=[clip];try{const packed=serializeMotionGLB(m),reload=new MotionModel(packed.buffer.slice(packed.byteOffset,packed.byteOffset+packed.byteLength));let error=0;assert.equal(reload.maximumInfluences,9);assert.equal(reload.maximumWeightSets,3);for(const frac of [.137,.619]){m.pose(clip.name,5*frac);reload.pose(clip.name,5*frac);for(let i=0;i<2;i++)error=Math.max(error,maxDiff(m.vertices(i),reload.vertices(i)));}assert(error<2e-6);const name=row.cfg.id==='baseline'?'held-baseline.glb':'held-candidate.glb';await fs.writeFile(path.join(output,name),packed);report.files.push({name,bytes:packed.byteLength,sha256:sha(packed),max_replay_error_m:error});}finally{m.animations=old;}}
report.status='DIAGNOSTIC_COMPLETE_NOT_ACCEPTED';await flush();console.log(JSON.stringify({status:report.status,selection:report.selection,held:report.held_comparison,files:report.files,errors:report.errors.length}));
