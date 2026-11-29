// R276 independent original GLB source-evaluated reference contact sheets.
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {decodeIndependentGLB,evaluateIndependentGLB} from '../../tests/independent_gltf.mjs';

const [outArg,sex]=process.argv.slice(2);
assert(outArg && ['male','female'].includes(sex));
const out=resolve(outArg),hex=x=>createHash('sha256').update(x).digest('hex');
const receipt=JSON.parse(await readFile(join(out,'receipt.json'),'utf8'));
assert.equal(receipt.cell,sex+'-adult');
assert.equal(receipt.age_specific_internal,'NOT_AVAILABLE');
assert.equal(receipt.tissue_mechanics,'NOT_SIMULATED');
const schemes={cardiac:'#ff697e',respiratory:'#5cd3ed',digestive:'#efc46a'};
const times=[['walking',.25,'Walking: 25%','front'],['walking',.75,'Walking: 75%','angle'],['sitting',.25,'Sitting: 25%','front'],['sitting',.75,'Sitting: 75%','angle']];
const report={schema:'oneirifact.r276.actual-age-atlas-visual/v1',sex,source_sha:process.env.GITHUB_SHA||'unknown',
  original_receipt_sha256:hex(await readFile(join(out,'receipt.json'))),
  status:'REFERENCE_DISPLAY_ONLY_NO_AGE_SPECIFIC_ORGANS_OR_TISSUE_PHYSICS',images:[]};
function pixel(v,view){
  const [x,y,z]=v;
  return view==='front'?[x,y,z]:[.72*x+.694*z,y,.72*z-.694*x];
}
function panel(model,pose,index,view){
  const meshes=pose.meshes,cloud=[],systemSet=new Set();
  let organNodes=0,bodyNodes=0;
  for(const m of meshes){
    const kind=model.doc.nodes[m.node]?.extras?.oneirifact_anatomical_structure?.primary_system;
    if(kind && !Object.hasOwn(schemes,kind))continue;
    if(kind){organNodes++;systemSet.add(kind)}else bodyNodes++;
    const n=m.points.length/3,limit=kind?25:1300,step=Math.max(1,Math.floor(n/limit));
    for(let i=0,k=0;i<n&&k<limit;i+=step,k++){
      const p=Array.from(m.points.subarray(i*3,i*3+3));
      assert(p.every(Number.isFinite),'Invalid source vertex');
      cloud.push({coord:pixel(p,view),kind:kind||'body'});
    }
  }
  assert(organNodes>20 && bodyNodes>0 && cloud.length>200,'No original moving anatomy and body');
  for(const key of Object.keys(schemes))assert(systemSet.has(key),'Original system absent: '+key);
  const body=cloud.filter(p=>p.kind==='body'),minX=Math.min(...body.map(p=>p.coord[0])),
    maxX=Math.max(...body.map(p=>p.coord[0])),minY=Math.min(...body.map(p=>p.coord[1])),
    maxY=Math.max(...body.map(p=>p.coord[1]));
  assert(maxX>minX&&maxY>minY,'Degenerate exterior bounds');
  const x=32+(index%2)*575,y=152+Math.floor(index/2)*502,w=552,h=475;
  const scale=Math.min((w-60)/((maxX-minX)*1.35),(h-75)/((maxY-minY)*1.22));
  const centerX=(minX+maxX)/2,centerY=(minY+maxY)/2;
  const circles=cloud.sort((a,b)=>(a.kind==='body'?0:1)-(b.kind==='body'?0:1)).map(p=>{
    const cx=x+w/2+(p.coord[0]-centerX)*scale;
    const cy=y+h/2-(p.coord[1]-centerY)*scale;
    const color=p.kind==='body'?'#acbad0':schemes[p.kind],rad=p.kind==='body'?.5:1.5,alpha=p.kind==='body'?.19:.88;
    return '<circle cx="'+cx.toFixed(1)+'" cy="'+cy.toFixed(1)+'" r="'+rad+'" fill="'+color+'" opacity="'+alpha+'"/>';
  }).join('');
  return {html:'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="13" fill="#142239" stroke="#39485f"/>'+
      '<text x="'+(x+20)+'" y="'+(y+32)+'" font-family="sans-serif" font-size="19" fill="#f4f6fb">'+times[index][2]+'</text>'+
      circles+'<text x="'+(x+18)+'" y="'+(y+h-13)+'" font-family="sans-serif" font-size="12" fill="#a8b5c7">Actual glTF evaluated surface samples; reference only</text>',
    organNodes,bodyNodes,pointCount:cloud.length,systems:[...systemSet].sort()};
}
for(const stage of ['early_adulthood','late_adulthood']){
  const rep=receipt.reps.find(r=>r.stage===stage);
  assert(rep&&rep.sex===sex);
  assert.equal(rep.scope,'ADULT_REFERENCE_DISPLAY_ANIMATED_NOT_AGE_SPECIFIC_ORGANS');
  const raw=await readFile(join(out,rep.exported_glb));
  assert.equal(hex(raw),rep.glb_sha256,'Original R275 artifact hash mismatch');
  const model=decodeIndependentGLB(raw),panels=[],observed=[];
  for(let i=0;i<times.length;i++){
    const [clip,fraction,_,view]=times[i],end=rep.samples.find(s=>s.clip===clip&&s.fraction===1);
    assert(end && end.time_s>0,'Missing source clock reference');
    const pose=evaluateIndependentGLB(model,clip,end.time_s*fraction);
    const data=panel(model,pose,i,view);
    panels.push(data.html);
    observed.push({clip,fraction,view,organ_nodes:data.organNodes,exterior_nodes:data.bodyNodes,sampled_points:data.pointCount,systems:data.systems});
  }
  const age=rep.morphology_age_years;
  const head='<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="1190" viewBox="0 0 1180 1190">'+
    '<rect width="1180" height="1190" fill="#0a1424"/>'+
    '<text x="33" y="42" font-family="sans-serif" font-size="27" fill="#f4f6fb">'+sex.toUpperCase()+' — exterior age '+age+'; original moving adult atlas</text>'+
    '<text x="33" y="70" font-family="sans-serif" font-size="15" fill="#b9c6d7">Morphology-retargeted exterior; adult donor organ geometry NOT age-specific or physically solved</text>';
  let legend='';
  for(const [i,k] of Object.keys(schemes).entries()){
    const x=45+i*160;
    legend+='<circle cx="'+x+'" cy="98" r="7" fill="'+schemes[k]+'"/><text x="'+(x+15)+'" y="104" fill="#e0e8f2" font-family="sans-serif" font-size="14">'+k+'</text>';
  }
  const foot='<text x="33" y="1161" font-family="sans-serif" font-size="14" fill="#b9c6d7">NO pediatric anatomy, organ sliding, strain, mass/pressure, breathing or medical validity is established.</text></svg>';
  const svgFile=sex+'-'+stage+'-reference-motion.svg';
  const svgBytes=Buffer.from(head+legend+panels.join('')+foot);
  await writeFile(join(out,svgFile),svgBytes);
  report.images.push({stage,age,glb:rep.exported_glb,glb_sha256:hex(raw),svg:svgFile,svg_sha256:hex(svgBytes),svg_bytes:svgBytes.length,observed});
}
await writeFile(join(out,'r276-visual-receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log('R276_ACTUAL_GLB_REFERENCE_CONTACT_SHEETS_PASS',JSON.stringify(report.images.map(x=>({stage:x.stage,age:x.age,bytes:x.svg_bytes,systems:x.observed[0].systems}))));
