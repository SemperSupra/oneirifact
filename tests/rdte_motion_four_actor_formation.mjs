/* Original isolated four-human formation transport and actual geometry replay.
 * Source rigs, full skin weights and independent phases; no human/physics acceptance. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {deflateSync} from 'node:zlib';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {appendActivityClip} from '../site/human/activity-motion.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {auditModelContacts} from '../site/human/contact-audit.js';
import {readMotionFixture} from './motion_fixture.mjs';
const output=process.argv[2];assert(output);await fs.mkdir(output,{recursive:true});
const sha=b=>createHash('sha256').update(b).digest('hex');
const pins={
 'site/human/activity-motion.js':'853e110128782703b97200f99664811ed5272ed9',
 'site/human/contact-audit.js':'403c5c99ea64efef7cc139a4a6753864307c432a',
 'site/human/parametric-human.js':'93c0937c2fe3f4a60e980b4b40070d0aa6ca89fa',
 'site/motion/motion-runtime.js':'896a90705dc8364e454eebcf261abdee1dcb62bc',
 'tests/motion_fixture.mjs':'2b3570e45cb51c6cc67cbd246ca89434001dcd34',
 'gallery/motion-release-lock.json':'069ccd02c2bc6a53007bfb3cf1d90b6fbe63fdf1'
};
for(const [p,h] of Object.entries(pins)){const b=await fs.readFile(p);assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),h,p);}
const fps=12,cycle=48,ticks=192,times=Float32Array.from({length:ticks+1},(_,i)=>i/fps);
const specs=[
 ['actor-a','r245-male155flat',[-.95,0,.8],0],
 ['actor-b','r245-female185flat',[.95,0,.8],12],
 ['actor-c','r245-male185flat',[-.95,0,-.8],24],
 ['actor-d','r245-female155flat',[.95,0,-.8],36]
];
const report={schema:'oneirifact.four-actor-formation/v1',scope:'Four source human exterior rigs, staggered in-place gait, 16-second common clock; NOT a dance, validated walking, physical contact or competition routine.',pins,fps,ticks,actors:[],samples:[],files:[],status:'RUNNING'};
const flush=()=>fs.writeFile(path.join(output,'receipt.json'),JSON.stringify(report,null,2)+'\n');
const source=[],doc={asset:{version:'2.0'},scene:0,scenes:[{nodes:[]}],nodes:[],extras:{oneirifact_diagnostic:'SOURCE_FORMATION_NOT_PHYSICALLY_QUALIFIED'}},rest=[],meshes=[],skins=[],tracks=[];
const maxDiff=(a,b)=>{assert.equal(a.length,b.length);let max=0;for(let i=0;i<a.length;i++)max=Math.max(max,Math.abs(a[i]-b[i]));return max;};
for(const [id,fixture,offset,phase] of specs){
 const raw=await readMotionFixture('site/motion/data',fixture),digest=sha(new Uint8Array(raw)),m=new MotionModel(raw);
 assert.equal(m.skins.length,1);assert.equal(m.skins[0].joints.length,163);assert.equal(m.maximumInfluences,9);assert.equal(m.maximumWeightSets,3);
 const selected=m.meshes.map((x,i)=>({x,i})).filter(({x})=>x.skin===0&&x.count===13380);assert.equal(selected.length,1,'Exact exterior source');
 const clip=appendActivityClip(m,'gait-walk',{fps,duration:4}).animation;assert.equal(clip.duration,4);
 const base=doc.nodes.length,si=skins.length,meshMap=[];
 for(let i=0;i<m.doc.nodes.length;i++){const n=m.doc.nodes[i];doc.nodes.push({name:id+'__'+(n.name||'node-'+i),...(n.children?{children:n.children.map(j=>j+base)}:{})});rest.push(structuredClone(m.rest[i]));}
 const wrapper=doc.nodes.length;doc.nodes.push({name:id+'__formation-placement',children:m.doc.nodes.map((_,i)=>i).filter(i=>!m.parents.has(i)).map(i=>base+i)});rest.push({translation:offset.slice(),rotation:[0,0,0,1],scale:[1,1,1]});doc.scenes[0].nodes.push(wrapper);
 skins.push({joints:m.skins[0].joints.map(j=>base+j),inverseBind:m.skins[0].inverseBind.slice()});
 // Keep every original skinned primitive, including source garments where present.
 // Rigid environment props are intentionally omitted from this in-place study.
 for(let i=0;i<m.meshes.length;i++){const x=m.meshes[i];if(x.skin!==0)continue;const k=meshes.length;meshes.push({...x,node:x.node+base,skin:si});meshMap.push([i,k]);}
 let seamTranslation=0,seamRotation=0;
 for(const t of clip.tracks){assert.equal(t.times.length,cycle+1);assert.equal(t.interpolation,'LINEAR');const a=t.values.subarray(0,t.width),b=t.values.subarray(cycle*t.width,(cycle+1)*t.width);
  if(t.path==='rotation'){let dot=0;for(let k=0;k<4;k++)dot+=a[k]*b[k];seamRotation=Math.max(seamRotation,1-Math.min(1,Math.abs(dot)));}else seamTranslation=Math.max(seamTranslation,maxDiff(a,b));
  const values=new Float32Array((ticks+1)*t.width);
  for(let i=0;i<=ticks;i++){const p=((i+phase)%cycle)*t.width,q=Array.from(t.values.subarray(p,p+t.width));if(t.path==='rotation'&&i){let d=0;for(let k=0;k<4;k++)d+=q[k]*values[(i-1)*4+k];if(d<0)for(let k=0;k<4;k++)q[k]=-q[k];}values.set(q,i*t.width);}
  tracks.push({...t,node:t.node+base,times,values});
 }
 assert(seamTranslation<1e-5&&seamRotation<1e-5,'Periodic source seam gate');
 const exterior=meshMap.find(([i])=>i===selected[0].i)[1];
 source.push({m,clip,raw,digest,offset,phase,meshMap,exterior});
 report.actors.push({id,fixture,source_sha256:digest,offset,phase_ticks:phase,joints:163,weight_sets:m.maximumWeightSets,influences:m.maximumInfluences,source_skinned_meshes:meshMap.length,exterior_vertices:13380,seam_translation_m:seamTranslation,seam_rotation_residual:seamRotation});
 await flush();
}
assert.equal(skins.length,4);assert.equal(new Set(tracks.map(t=>t.node+'/'+t.path)).size,tracks.length);
const animation={name:'four-actor-formation-study',tracks,duration:ticks/fps};
const composite={doc,rest,meshes,skins,animations:[animation],poseOverrides:new Map()};
const packed=serializeMotionGLB(composite),reload=new MotionModel(packed.buffer.slice(packed.byteOffset,packed.byteOffset+packed.byteLength));
assert.equal(reload.skins.length,4);assert.equal(reload.maximumInfluences,9);assert.equal(reload.maximumWeightSets,3);assert.equal(reload.animations.length,1);assert.equal(reload.animations[0].duration,16);assert.equal(reload.animations[0].tracks.length,tracks.length);
assert.equal(reload.meshes.length,meshes.length);
for(let i=0;i<skins.length;i++){assert.deepEqual(reload.skins[i].joints,skins[i].joints);assert.equal(maxDiff(reload.skins[i].inverseBind,skins[i].inverseBind),0);}
for(let i=0;i<meshes.length;i++){const a=meshes[i],b=reload.meshes[i];assert.equal(a.count,b.count);assert.equal(maxDiff(a.position,b.position),0);assert.equal(maxDiff(a.indices,b.indices),0);for(let s=0;s<a.weightSets;s++){assert.equal(maxDiff(a.weights[s],b.weights[s]),0);assert.equal(maxDiff(a.joints[s],b.joints[s]),0);}}
const exterior=source.map(s=>s.exterior);
let error=0;
for(const t of [.137,3.947,4.031,8.137,12.773,15.913]){
 reload.pose(animation.name,t);let sampleError=0;
 for(const s of source){const local=(t+s.phase/fps)%4;s.m.pose(s.clip.name,local);
  for(const [a,b] of s.meshMap){const u=s.m.vertices(a),v=reload.vertices(b);assert.equal(u.length,v.length);for(let i=0;i<u.length;i++)sampleError=Math.max(sampleError,Math.abs(u[i]+s.offset[i%3]-v[i]));}
  assert.equal(sha(new Uint8Array(s.raw)),s.digest);
 }
 error=Math.max(error,sampleError);report.samples.push({t,max_source_replay_error_m:sampleError});
}
assert(error<.0001,'Preserve source posed geometry within 0.1mm');
const glb='formation-four-humans.glb';await fs.writeFile(path.join(output,glb),packed);report.files.push({name:glb,bytes:packed.byteLength,sha256:sha(packed)});report.replay={tracks:tracks.length,animation_seconds:16,max_error_m:error,source_arrays_exact:true};await flush();
// Minimal dependency-free orthographic software raster: actual evaluated triangles,
// z-buffered and flat-shaded. No imagined picture or physical lighting claim.
const crc=b=>{let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return (c^0xffffffff)>>>0;};
function chunk(type,data){const t=Buffer.from(type),b=Buffer.alloc(12+data.length);b.writeUInt32BE(data.length);t.copy(b,4);data.copy(b,8);b.writeUInt32BE(crc(Buffer.concat([t,data])),8+data.length);return b;}
function png(rgb,w,h){const ih=Buffer.alloc(13);ih.writeUInt32BE(w);ih.writeUInt32BE(h,4);ih[8]=8;ih[9]=2;const lines=Buffer.alloc(h*(1+w*3));for(let y=0;y<h;y++)Buffer.from(rgb.buffer,rgb.byteOffset+y*w*3,w*3).copy(lines,y*(1+w*3)+1);return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',ih),chunk('IDAT',deflateSync(lines)),chunk('IEND',Buffer.alloc(0))]);}
function render(model,angle,tilt){
 const W=900,H=640,rgb=new Uint8Array(W*H*3),depth=new Float64Array(W*H).fill(-Infinity);
 for(let i=0;i<rgb.length;i+=3){rgb[i]=233;rgb[i+1]=237;rgb[i+2]=240;}
 const ca=Math.cos(angle),sa=Math.sin(angle),ct=Math.cos(tilt),st=Math.sin(tilt),parts=[];
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
 for(let mi=0;mi<model.meshes.length;mi++){const v=model.vertices(mi),p=new Float64Array(v.length);
  for(let i=0;i<v.length;i+=3){const x=ca*v[i]-sa*v[i+2],z=sa*v[i]+ca*v[i+2],y=ct*v[i+1]-st*z,d=st*v[i+1]+ct*z;p[i]=x;p[i+1]=y;p[i+2]=d;xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);}
  parts.push({m:model.meshes[mi],p});
 }
 const scale=Math.min((W-60)/(xmax-xmin),(H-60)/(ymax-ymin)),cx=(xmin+xmax)/2,cy=(ymin+ymax)/2;
 const palette=[[73,119,164],[157,105,73],[64,140,126],[138,97,148]];
 for(const {m,p} of parts){for(let i=0;i<p.length;i+=3){p[i]=W/2+(p[i]-cx)*scale;p[i+1]=H/2-(p[i+1]-cy)*scale;}
  const idx=m.displayIndices||m.indices,base=palette[m.skin%4];
  for(let k=0;k<idx.length;k+=3){const a=idx[k]*3,b=idx[k+1]*3,c=idx[k+2]*3,ax=p[a],ay=p[a+1],bx=p[b],by=p[b+1],cx=p[c],cy=p[c+1],u=bx-ax,v=by-ay,xx=cx-ax,yy=cy-ay,den=u*yy-v*xx;if(Math.abs(den)<1e-9)continue;
   const nz=den,dx=p[b+2]-p[a+2],dy=p[c+2]-p[a+2],nx=v*dy*scale-dx*scale*yy,ny=dx*scale*xx-u*dy*scale,light=.50+.50*Math.abs(nz)/(Math.hypot(nx,ny,nz)||1);
   const loX=Math.max(0,Math.floor(Math.min(ax,bx,cx))),hiX=Math.min(W-1,Math.ceil(Math.max(ax,bx,cx))),loY=Math.max(0,Math.floor(Math.min(ay,by,cy))),hiY=Math.min(H-1,Math.ceil(Math.max(ay,by,cy)));
   for(let y=loY;y<=hiY;y++)for(let x=loX;x<=hiX;x++){const qx=x+.5-ax,qy=y+.5-ay,s=(qx*yy-qy*xx)/den,t=(u*qy-v*qx)/den;if(s<0||t<0||s+t>1)continue;const d=p[a+2]+s*dx+t*dy,j=y*W+x;if(d<=depth[j])continue;depth[j]=d;for(let l=0;l<3;l++)rgb[j*3+l]=Math.round(base[l]*light);}
  }
 }
 assert(depth.some(x=>Number.isFinite(x)),'Nonempty evaluated render');
 return png(rgb,W,H);
}
for(const t of [1.37,9.61]){reload.pose(animation.name,t);const a=auditModelContacts(reload,{mesh_indices:exterior,self:true,between:true,floor_y_m:null,max_candidate_pairs:2000000,max_witnesses:4,containment_samples:16});report.samples.push({t,contact:{status:a.status,summary:a.summary,coverage:a.coverage,selection:a.selection,between:a.between}});for(const [name,yaw,tilt] of [['front',0,0],['oblique',.63,.24]]){const f='formation-'+t+'-'+name+'.png',b=render(reload,yaw,tilt);await fs.writeFile(path.join(output,f),b);report.files.push({name:f,bytes:b.byteLength,sha256:sha(b)});}await flush();}
report.status='DIAGNOSTIC_COMPLETE_NOT_ACCEPTED';report.admission='HELD: source gait and self-intersection defects; sampled exterior only, clothing collision, foot support, continuous and physical realism not qualified';await flush();console.log(JSON.stringify({status:report.status,actors:report.actors.length,...report.replay,contacts:report.samples.filter(s=>s.contact).map(s=>({t:s.t,status:s.contact.status,summary:s.contact.summary,coverage:s.contact.coverage})),files:report.files}));
