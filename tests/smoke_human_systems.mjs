// Independent combined-human browser witness. The oracle reads original GLB bytes;
// it never imports the motion evaluator, binding generator, or renderer matrices.
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile,mkdtemp,rm,writeFile,mkdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,join,extname} from 'node:path';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';

const root=resolve(process.argv[2]||'site');
const out=resolve(process.env.RUNNER_TEMP||join(tmpdir(),'oneirifact-human-systems'));
await mkdir(out,{recursive:true});
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.svg':'image/svg+xml','.mp4':'video/mp4','.glb':'model/gltf-binary','.bin':'application/octet-stream'};
const requests=[],errors=[];
const server=createServer(async(req,res)=>{try{
  const path=new URL(req.url,'http://127.0.0.1').pathname;requests.push(path);
  if(path==='/favicon.ico'){res.writeHead(204);res.end();return;}
  assert(path.startsWith('/oneirifact/'));let rel=path.slice('/oneirifact/'.length)||'index.html';if(rel.endsWith('/'))rel+='index.html';
  const file=resolve(root,rel);assert(file.startsWith(root+'/'));
  const data=await readFile(file),headers={'Content-Type':mime[extname(file)]||'application/octet-stream','Cache-Control':'no-cache','Accept-Ranges':'bytes'};
  if(req.headers.range){const m=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range);assert(m);const start=Number(m[1]),end=Math.min(data.length-1,m[2]?Number(m[2]):data.length-1);assert(start<=end);res.writeHead(206,{...headers,'Content-Range':`bytes ${start}-${end}/${data.length}`,'Content-Length':end-start+1});res.end(data.subarray(start,end+1));}
  else{res.writeHead(200,{...headers,'Content-Length':data.length});res.end(data);}
}catch(e){res.writeHead(404);res.end();errors.push({path:req.url,error:e.message});}});
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const profile=await mkdtemp(join(tmpdir(),'human-systems-chromium-'));
const report={schema:'oneirifact.human-systems-browser-qualification/v1',status:'RUNNING',source_commit:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),cases:[],static_frames:[],navigation:[],layouts:[],negative_controls:[],limits:[
  'GPU agreement establishes transport of the declared derived binding, not anatomical registration, physiological validity, tissue mechanics, or physical realism.',
  'Original atlas display geometry may be reduced. Source relationships and donor identities remain separately recorded.',
  'Observed ANGLE/SwiftShader animation-clock deltas establish continued playback, not smooth real-time performance on a user device.',
  'Viewport checks use Chromium emulation, not physical mobile hardware or native assistive-technology acceptance.'
]};

// Source census comes from the pinned inventories, independently of the binding
// receipts. The exact-ID rule file is separately qualified by the Python corpus
// gate. A renderer reporting its own layer count is not a completeness oracle.
async function expectedSourceCensus(){
  const taxonomy=JSON.parse(await readFile(join(root,'human','anatomy-taxonomy.json'),'utf8'));
  const catalogRaw=await readFile(join(root,'anatomy','data','catalog.json'));
  const sha=raw=>createHash('sha256').update(raw).digest('hex');
  assert.equal(sha(catalogRaw),taxonomy.source_catalog_sha256,'Source catalog pin changed');
  const catalog=JSON.parse(catalogRaw),result={};
  for(const sex of ['male','female']){
    const d=catalog.datasets.find(d=>d.id===sex),rules=taxonomy.datasets[sex];
    assert(/^data\/[a-z-]+\.json$/.test(d.inventory));
    const raw=await readFile(join(root,'anatomy',d.inventory));
    assert.equal(sha(raw),rules.inventory_sha256,'Source inventory pin changed');
    const rows=JSON.parse(raw);assert.equal(rows.length,rules.source_nodes);
    const excluded=new Set(rules.excluded_from_adult_motion);
    const parts=rows.filter(r=>!excluded.has(r.id)).map(r=>{
      const change=rules.corrections[r.id],primary=change?.primary_system||r.category;
      return {id:r.id,source:r.category,primary,memberships:[primary,...change?.secondary_systems||[]].sort()};
    });
    assert.equal(parts.length,sex==='male'?2234:948,'Admitted adult source census changed');
    result[sex]={parts,systems:[...new Set(parts.flatMap(p=>p.memberships))].sort(),excluded:[...excluded]};
  }
  return result;
}

function independentCensusCheck(expected){
  const anatomy=motionStudio.state.renderer.anatomy,receipts=anatomy.receipt.actors||[anatomy.receipt];
  const result=[];
  if(receipts.length!==expected.length)throw Error('Actor receipt census mismatch');
  for(let actor=0;actor<expected.length;actor++){
    const input=expected[actor],wanted=new Map(input.parts.map(p=>[p.id,p]));
    const seen=new Set(),systems=new Set(),receipt=receipts.find(r=>r.actorIndex===actor);
    if(!receipt)throw Error('Actor-specific binding receipt missing');
    for(const mesh of anatomy.layers.filter(m=>m.actorIndex===actor)){
      for(const system of mesh.memberships||[mesh.system])systems.add(system);
      if(!mesh.sourcePositions||mesh.sourcePositions.length!==mesh.position.length)throw Error('Original source-coordinate field missing');
      if(mesh.parts.length!==mesh.sourceIds.length)throw Error('Source identities and ranges disagree');
      for(const p of mesh.parts){
        const e=wanted.get(p.id);if(!e||seen.has(p.id)||!mesh.sourceIds.includes(p.id))throw Error('Dropped, invented or duplicated source identity '+p.id);
        seen.add(p.id);
        if(p.sourceSystem!==e.source||p.primarySystem!==e.primary||JSON.stringify([p.primarySystem,...p.secondarySystems].sort())!==JSON.stringify(e.memberships)||JSON.stringify([...mesh.memberships].sort())!==JSON.stringify(e.memberships))throw Error('Incorrect exact-ID membership '+p.id);
      }
    }
    if(seen.size!==wanted.size||JSON.stringify([...systems].sort())!==JSON.stringify(input.systems))throw Error('Incomplete source or filter census');
    if(receipt.source_node_count!==wanted.size||JSON.stringify([...receipt.source_ids].sort())!==JSON.stringify([...wanted.keys()].sort()))throw Error('Receipt source IDs do not match independent census');
    if(receipt.registration!=='HOLD_PROXY_CAGE_NOT_ANATOMICAL_ACCEPTANCE'||receipt.tissue_mechanics!=='NOT_SIMULATED'||receipt.morphology!=='REBIND_FROM_ACTUAL_EXTERIOR_REST; ORGAN_MORPHOLOGY_UNQUALIFIED')throw Error('Unsupported scientific acceptance promotion');
    result.push({actor,source_nodes:seen.size,systems:[...systems].sort(),excluded_source_ids:input.excluded,registration:receipt.registration,tissue_mechanics:receipt.tissue_mechanics,morphology:receipt.morphology});
  }
  return result;
}

function independentStructureSelectionCheck(){
  const r=motionStudio.state.renderer,anatomy=r.anatomy;
  const parts=anatomy.layers.flatMap((m,mesh)=>m.parts.map(p=>({mesh,actor:m.actorIndex,key:m.actorIndex+':'+p.id,...p})));
  const chosen=[...new Set(parts.map(p=>p.actor))].map(actor=>{
    const matches=parts.filter(p=>p.actor===actor);
    return matches.find(p=>p.id==='FJ2561')||matches.find(p=>p.id==='hra_0182_Allen_pineal_body_L');
  });
  if(chosen.some(p=>!p))throw Error('Representative exact anatomical structure missing');
  const keys=chosen.map(p=>p.key),equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
  const camera=[...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation],time=motionStudio.state.time,playing=motionStudio.state.playing;
  const source=r.model.meshes.map((_,i)=>r.gpuVertices(i)),derived=new Map(chosen.map(p=>[p.mesh,r.gpuAnatomyVertices(p.mesh)]));
  const checkState=()=>{
    if(time!==motionStudio.state.time||playing!==motionStudio.state.playing||!equal(camera,[...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation]))throw Error('Exact structure selection changed the camera or activity');
    for(let i=0;i<source.length;i++)if(!equal(source[i],r.gpuVertices(i)))throw Error('Exact structure selection moved the exterior');
    for(const [mesh,vertices] of derived)if(!equal(vertices,r.gpuAnatomyVertices(mesh)))throw Error('Exact structure selection moved an organ');
  };
  const draws=()=>{
    const gl=r.gl,old=gl.drawElements,rows=[];
    gl.drawElements=function(mode,count,type,offset){
      const vao=gl.getParameter(gl.VERTEX_ARRAY_BINDING),mesh=r.anatomyDraws.findIndex(d=>d.vao===vao);
      if(mesh>=0)rows.push({mesh,mode,count,type,offset});return old.call(this,mode,count,type,offset);
    };
    try{r.draw()}finally{gl.drawElements=old}
    return rows.sort((a,b)=>a.mesh-b.mesh||a.offset-b.offset);
  };
  motionStudio.setAnatomyPartSelection([]);
  if(draws().length)throw Error('An empty exact structure selection drew anatomical geometry');
  motionStudio.setAnatomyPartSelection(keys);
  const selected=draws(),expected=chosen.map(p=>({mesh:p.mesh,mode:r.gl.TRIANGLES,count:p.indexCount,type:r.gl.UNSIGNED_INT,offset:p.firstIndex*4})).sort((a,b)=>a.mesh-b.mesh||a.offset-b.offset);
  if(JSON.stringify(selected)!==JSON.stringify(expected))throw Error('Selected source structures did not draw their exact index ranges');
  checkState();
  motionStudio.setAnatomyPartSelection([...keys,keys[0]]);
  if(JSON.stringify(draws())!==JSON.stringify(expected))throw Error('Repeated source identity drew duplicate geometry');
  let rejected=false;try{motionStudio.setAnatomyPartSelection(['999:'+chosen[0].id])}catch{rejected=true}
  if(!rejected)throw Error('Structure selection accepted an unrelated actor/source key');
  motionStudio.setAnatomyPartSelection(null);
  const cleared=draws();if(cleared.length!==anatomy.layers.length||cleared.some(p=>p.offset!==0||p.count!==anatomy.layers[p.mesh].indices.length))throw Error('Clearing structure selection did not restore complete system views');
  checkState();
  const search=document.getElementById('anatomy-part-search'),select=document.getElementById('anatomy-parts');
  search.value=chosen[0].id;search.dispatchEvent(new Event('input'));
  if(!Array.from(select.options).some(o=>o.value===chosen[0].key))throw Error('Exact source structure search omitted the selected identity');
  select.value=chosen[0].key;document.getElementById('anatomy-part-show').click();checkState();
  if(!r.anatomyPartSelection.has(chosen[0].key)||r.anatomyPartSelection.size!==1)throw Error('Structure UI did not select the exact actor/source key');
  document.getElementById('anatomy-part-clear').click();motionStudio.setExteriorVisible(false);search.value='';search.dispatchEvent(new Event('input'));checkState();
  return {selected_keys:keys,actual_index_ranges:selected,source_coordinates_camera_clock_preserved:true,duplicate_geometry_rejected:true,unrelated_actor_rejected:true,search_and_clear_ui:true};
}

// This function is copied into the page as an independent test-only oracle.
// Matrices are row-major here, unlike the product's column-major evaluator.
function independentPalettes(buffer,animationName,time,restOnly=false){
  const v=new DataView(buffer),n=v.getUint32(12,true),d=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,n))),binary=28+n;
  const widths={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16};
  const types={5120:[1,'getInt8',127],5121:[1,'getUint8',255],5122:[2,'getInt16',32767],5123:[2,'getUint16',65535],5125:[4,'getUint32',4294967295],5126:[4,'getFloat32',1]};
  function array(index){const a=d.accessors[index],b=d.bufferViews[a.bufferView],[size,method,limit]=types[a.componentType],w=widths[a.type],stride=b.byteStride||size*w,result=[];for(let i=0;i<a.count;i++){const row=[];for(let k=0;k<w;k++){let x=v[method](binary+(b.byteOffset||0)+(a.byteOffset||0)+i*stride+k*size,true);if(a.normalized)x=Math.max(-1,x/limit);row.push(x);}result.push(row);}return result;}
  function mm(a,b){const o=new Array(16).fill(0);for(let r=0;r<4;r++)for(let c=0;c<4;c++)for(let k=0;k<4;k++)o[r*4+c]+=a[r*4+k]*b[k*4+c];return o;}
  function rowMajor(a){return Array.from({length:16},(_,i)=>a[(i%4)*4+Math.floor(i/4)]);}
  function normal(q){const l=Math.hypot(...q);return q.map(x=>x/l);}
  function interpolate(a,b,t){let dot=a.reduce((s,x,i)=>s+x*b[i],0);if(dot<0){b=b.map(x=>-x);dot=-dot;}if(dot>.9995)return normal(a.map((x,i)=>x+t*(b[i]-x)));const theta=Math.acos(Math.max(-1,Math.min(1,dot))),s=Math.sin(theta);return normal(a.map((x,i)=>(x*Math.sin((1-t)*theta)+b[i]*Math.sin(t*theta))/s));}
  const translations=d.nodes.map(n=>[...(n.translation||[0,0,0])]),rotations=d.nodes.map(n=>[...(n.rotation||[0,0,0,1])]),scales=d.nodes.map(n=>[...(n.scale||[1,1,1])]);
  if(!restOnly){const a=d.animations.find(a=>a.name===animationName);if(!a)throw Error('Independent oracle: unknown animation');for(const c of a.channels){const s=a.samplers[c.sampler],ts=array(s.input).map(x=>x[0]),values=array(s.output);let i=0;while(i+1<ts.length&&ts[i+1]<=time)i++;let p=values[i];if(i+1<ts.length&&s.interpolation!=='STEP'){const alpha=Math.min(1,Math.max(0,(time-ts[i])/(ts[i+1]-ts[i])));p=c.target.path==='rotation'?interpolate(p,values[i+1],alpha):p.map((x,k)=>x+alpha*(values[i+1][k]-x));}({translation:translations,rotation:rotations,scale:scales})[c.target.path][c.target.node]=p;}}
  const parents=new Map();d.nodes.forEach((n,i)=>(n.children||[]).forEach(c=>parents.set(c,i)));const worlds=[];
  function world(i){if(worlds[i])return worlds[i];let local;if(d.nodes[i].matrix)local=rowMajor(d.nodes[i].matrix);else{const [x,y,z,w]=normal(rotations[i]),[a,b,c]=scales[i],[tx,ty,tz]=translations[i];local=[(1-2*(y*y+z*z))*a,2*(x*y-z*w)*b,2*(x*z+y*w)*c,tx,2*(x*y+z*w)*a,(1-2*(x*x+z*z))*b,2*(y*z-x*w)*c,ty,2*(x*z-y*w)*a,2*(y*z+x*w)*b,(1-2*(x*x+y*y))*c,tz,0,0,0,1];}worlds[i]=parents.has(i)?mm(world(parents.get(i)),local):local;return worlds[i];}
  return d.skins.map(s=>{const inverse=array(s.inverseBindMatrices);return s.joints.map((j,i)=>mm(world(j),rowMajor(inverse[i])));});
}

function independentAnatomyCheck(restOnly=false){
  const r=motionStudio.state.renderer,layers=r.anatomy.layers,palettes=window.__independentPalettes(r.model.buffer,r.model.animation.name,r.model.time,restOnly);
  let max=0,vertices=0;const byActor=new Map();
  for(let i=0;i<layers.length;i++){
    const m=layers[i],actual=restOnly?m.position:r.gpuAnatomyVertices(i),skin=m.skinIndex??m.skin;
    if(actual.length!==m.position.length)throw Error('Anatomical GPU vertex inventory mismatch');
    let localMax=0;
    for(let j=0;j<m.count;j++){
      const p=[m.position[3*j],m.position[3*j+1],m.position[3*j+2],1],expected=[0,0,0];let total=0;
      for(let set=0;set<m.weights.length;set++)for(let k=0;k<4;k++){
        const w=m.weights[set][4*j+k],joint=m.joints[set][4*j+k];if(!Number.isFinite(w)||w<0||!Number.isInteger(joint)||joint<0||joint>=palettes[skin].length)throw Error('Invalid anatomical weight');total+=w;
        if(w){const a=palettes[skin][joint];for(let row=0;row<3;row++)expected[row]+=w*(a[row*4]*p[0]+a[row*4+1]*p[1]+a[row*4+2]*p[2]+a[row*4+3]);}
      }
      if(Math.abs(total-1)>2e-5)throw Error('Anatomical weights not normalized');
      const e=Math.hypot(...expected.map((x,k)=>x-actual[3*j+k]));if(!Number.isFinite(e))throw Error('Nonfinite anatomical position');localMax=Math.max(localMax,e);vertices++;
    }
    max=Math.max(max,localMax);byActor.set(m.actorIndex,(byActor.get(m.actorIndex)||0)+m.count);
  }
  return {maximum_error_m:max,vertices,actors:[...byActor].map(([actor,vertices])=>({actor,vertices})),layer_meshes:layers.length,rest_only:restOnly};
}

let browser,ws,cdp,stderr='';
try{
  const expectedCensus=await expectedSourceCensus();
  await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port+'/oneirifact/';
  const binary=[process.env.MOTION_BROWSER_BINARY,process.env.ONEIRIFACT_CHROMIUM,'/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].filter(Boolean).find(existsSync);assert(binary,'Chromium required');
  browser=spawn(binary,['--headless','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});browser.stderr.on('data',b=>stderr=(stderr+b).slice(-12000));let port;
  for(let i=0;i<250;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];if(port)break;}catch{}if(browser.exitCode!==null)break;await delay(100);}assert(port,'Chromium startup: '+stderr);
  const targets=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener('open',r,{once:true});ws.addEventListener('error',j,{once:true});});let id=0;const pending=new Map();
  ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const [r,j]=pending.get(m.id);pending.delete(m.id);m.error?j(Error(m.error.message)):r(m.result);}if(m.method==='Runtime.exceptionThrown')errors.push({runtime:m.params.exceptionDetails});});
  function call(method,params={}){return new Promise((r,j)=>{const n=++id;pending.set(n,[r,j]);ws.send(JSON.stringify({id:n,method,params}));setTimeout(()=>{if(pending.delete(n))j(Error('CDP timeout '+method));},60000).unref();});}
  cdp=call;
  async function value(expression){const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
  async function until(expression,timeoutMs=60000){const deadline=Date.now()+timeoutMs;do{try{if(await value(expression))return;}catch{}await delay(150);}while(Date.now()<deadline);throw Error('Browser state timeout after '+timeoutMs+' ms: '+expression);}
  async function screenshot(name){const shot=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(out,'human-'+name+'.png'),Buffer.from(shot.data,'base64'));}
  async function navSnapshot(route){
    const x=await value(`(()=>{
      const routes=['anatomy','morph','motion'],navs=[...document.querySelectorAll('nav')];
      const nav=navs.find(n=>routes.every(r=>[...n.querySelectorAll('a')].some(a=>new URL(a.href).pathname.endsWith('/'+r+'/'))));
      if(!nav)throw Error('Shared human-demo navigation missing');
      const header=nav.closest('.human-header');if(!header)throw Error('Shared human-demo header missing');
      const links=[...nav.querySelectorAll('a')].filter(a=>routes.some(r=>new URL(a.href).pathname.endsWith('/'+r+'/'))),active=links.filter(a=>a.getAttribute('aria-current')==='page');
      return {route:${JSON.stringify(route)},label:nav.getAttribute('aria-label'),viewport_width:innerWidth,header_height:header.getBoundingClientRect().height,nav_height:nav.getBoundingClientRect().height,links:links.map(a=>({text:a.textContent.trim(),path:new URL(a.href).pathname,current:a.getAttribute('aria-current'),height:a.getBoundingClientRect().height})),active:active.map(a=>new URL(a.href).pathname),overflow:document.documentElement.scrollWidth>innerWidth+1};
    })()`);
    assert.equal(x.active.length,1,'Exactly one current human demo');assert(x.active[0].endsWith('/'+route+'/'));assert(!x.overflow,'Horizontal overflow');
    const previous=report.navigation.filter(p=>p.viewport_width===x.viewport_width&&p.route!==x.route);report.navigation.push(x);
    for(const p of previous){
      for(const key of ['header_height','nav_height'])assert(Math.abs(x[key]-p[key])<=1,'Shared '+key+' differs at '+x.viewport_width+' px: '+p.route+'='+p[key]+', '+x.route+'='+x[key]);
      for(const link of x.links){const other=p.links.find(a=>a.path===link.path);assert(other&&Math.abs(link.height-other.height)<=1,'Shared navigation target height differs for '+link.path+' at '+x.viewport_width+' px: '+p.route+'='+other?.height+', '+x.route+'='+link.height);}
    }
    return x;
  }
  await call('Page.enable');await call('Runtime.enable');await call('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});await call('Page.navigate',{url:base+'motion/'});
  await until('window.motionStudio && document.getElementById("poster").naturalWidth>0');
  assert(!requests.some(p=>/\.(glb|blend|mp4)$/.test(p)),'Heavy content loaded without a choice');report.initial_transfer={no_model_anatomy_video_preload:true,requests:requests.length};await navSnapshot('motion');
  assert(await value("['loadAnatomy','setAnatomySystem','setAnatomyPartSelection','setExteriorVisible'].every(k=>typeof motionStudio[k]==='function')"),'Inspectable anatomy control API missing');
  const cases=await value(`(()=>{
    const all=motionStudio.state.packages,ids=['r245-female185flat','r245-male185flat'];
    const paired=all.find(p=>p.actors.length===2);if(!paired)throw Error('Paired source study missing');ids.push(paired.id);
    return ids.map(id=>{const p=all.find(p=>p.id===id);if(!p)throw Error('Representative source missing');return {id,actors:p.actors.length,configurations:p.actors.map(a=>a.sex_variant)}});
  })()`);
  for(const c of cases){
    await value(`(async()=>{motionStudio.selectPackage(${JSON.stringify(c.id)});await motionStudio.load3d();return true})()`);await until('motionStudio.state.renderer!==null');
    await value(`window.__independentPalettes=${independentPalettes.toString()};window.__independentAnatomyCheck=${independentAnatomyCheck.toString()};window.__independentCensusCheck=${independentCensusCheck.toString()};window.__independentStructureSelectionCheck=${independentStructureSelectionCheck.toString()};`);
    // Capture source identity before a derived anatomy binding is even requested.
    await value("window.__sourceIdentity=(()=>{const m=motionStudio.state.renderer.model;return {buffer:m.buffer,meshes:m.meshes.map(x=>({object:x,position:x.position.slice(),indices:x.indices.slice(),joints:x.joints.map(a=>a.slice()),weights:x.weights.map(a=>a.slice())})),skins:JSON.stringify(m.skins.map(s=>({joints:s.joints,inverseBind:Array.from(s.inverseBind)})))};})()");
    await value('(async()=>{await motionStudio.loadAnatomy();return true})()');await until('motionStudio.state.renderer?.anatomy?.layers?.length>0');
    await value("window.__anatomyDefaultDisplay=(()=>{const r=motionStudio.state.renderer;return {systems:[...r.systemVisibility],exterior_mode:r.exteriorMode}})()");
    const inventory=await value("(()=>{const r=motionStudio.state.renderer,a=r.anatomy,source=window.__sourceIdentity;const equal=(x,y)=>x.length===y.length&&x.every((v,i)=>v===y[i]);if(source.buffer!==r.model.buffer||source.meshes.length!==r.model.meshes.length)throw Error('Original source model replaced');source.meshes.forEach((old,i)=>{const m=r.model.meshes[i];if(m!==old.object||!equal(m.position,old.position)||!equal(m.indices,old.indices)||m.joints.length!==old.joints.length||m.weights.length!==old.weights.length||m.joints.some((x,j)=>!equal(x,old.joints[j]))||m.weights.some((x,j)=>!equal(x,old.weights[j])))throw Error('Original source geometry/weights changed');});if(source.skins!==JSON.stringify(r.model.skins.map(s=>({joints:s.joints,inverseBind:Array.from(s.inverseBind)}))))throw Error('Original bind changed');const actors=new Set(),systems=new Set(),seen=new Set();let parts=0;for(const m of a.layers){actors.add(m.actorIndex);for(const s of m.memberships||[m.system])systems.add(s);if(m.count*3!==m.position.length||m.indices.some(x=>x<0||x>=m.count))throw Error('Derived topology invalid');for(const p of m.parts||[]){const key=m.actorIndex+':'+p.id;if(seen.has(key))throw Error('Duplicated source identity '+key);seen.add(key);if(!(p.vertexCount>0&&p.indexCount>0&&p.firstVertex>=0&&p.firstIndex>=0&&p.firstVertex+p.vertexCount<=m.count&&p.firstIndex+p.indexCount<=m.indices.length))throw Error('Source part range invalid');parts++;}}return {actors:[...actors],systems:[...systems],meshes:a.layers.length,parts,source_identity_preserved:true,receipt:a.receipt}})()");
    assert.equal(inventory.actors.length,c.actors);assert(inventory.systems.length>=10,'Unexpectedly incomplete system load');assert(inventory.parts>inventory.meshes,'Source identities were collapsed');
    const census=await value(`__independentCensusCheck(${JSON.stringify(c.configurations.map(sex=>expectedCensus[sex]))})`);
    assert.equal(inventory.parts,census.reduce((n,c)=>n+c.source_nodes,0),'Actor source census mismatch');
    const rest=await value('__independentAnatomyCheck(true)');assert(rest.maximum_error_m<0.00005,'Registered bind-space identity failure: '+JSON.stringify(rest));
    const samples=[];for(const phase of [.137,.513,.883]){
      await value(`(()=>{const t=document.getElementById('seek');t.value=motionStudio.state.clip.duration_s*${phase};t.dispatchEvent(new Event('input'))})()`);
      const p=await value('__independentAnatomyCheck(false)');assert(p.maximum_error_m<0.00005,'Independent derived-position failure: '+JSON.stringify(p));samples.push(p);
    }
    // Every system mask changes draw eligibility only. Original and derived vertices
    // remain in the same posed frame; hidden exterior still anchors the camera.
    await value("(()=>{const r=motionStudio.state.renderer;motionStudio.setExteriorVisible(false);window.__maskBaseline={camera:[...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation],time:motionStudio.state.time,playing:motionStudio.state.playing,source:r.model.meshes.map((_,i)=>r.gpuVertices(i)),derived:r.anatomy.layers.map((_,i)=>r.gpuAnatomyVertices(i)),positions:r.anatomy.layers.map(m=>m.position.slice()),sourcePositions:r.anatomy.layers.map(m=>m.sourcePositions.slice()),indices:r.anatomy.layers.map(m=>m.indices.slice())};for(const id of new Set(r.anatomy.layers.flatMap(m=>m.memberships||[m.system])))motionStudio.setAnatomySystem(id,false);})()");
    // Each system remains a complete all-vertex witness. Separate CDP calls
    // bound the longest synchronous software-GPU task for paired actors.
    const maskIDs=await value("[...motionStudio.state.renderer.systemVisibility.keys()]");
    const masks=[];
    for(const id of maskIDs){
      const row=await value(`(()=>{const id=${JSON.stringify(id)},r=motionStudio.state.renderer,b=window.__maskBaseline,equal=(x,y)=>x.length===y.length&&x.every((v,i)=>v===y[i]);function draws(){const g=r.gl,old=g.drawElements;let n=0;g.drawElements=function(...a){n++;return old.apply(this,a)};try{r.draw()}finally{g.drawElements=old}return n;}const empty=draws();motionStudio.setAnatomySystem(id,true);if(motionStudio.state.time!==b.time||motionStudio.state.playing!==b.playing||!equal([...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation],b.camera))throw Error('System filter changed time/playback/camera '+id);r.model.meshes.forEach((_,i)=>{if(!equal(r.gpuVertices(i),b.source[i]))throw Error('System filter moved source '+id)});r.anatomy.layers.forEach((m,i)=>{if(!equal(m.position,b.positions[i])||!equal(m.sourcePositions,b.sourcePositions[i])||!equal(m.indices,b.indices[i]))throw Error('System filter rewrote source-derived geometry');if((m.memberships||[m.system]).includes(id)&&!equal(r.gpuAnatomyVertices(i),b.derived[i]))throw Error('System filter moved anatomy '+id)});const actual=draws()-empty,expected=r.anatomy.layers.filter(m=>(m.memberships||[m.system]).includes(id)).length;if(actual!==expected)throw Error('System filter did not govern actual draw calls '+id+' '+actual+' '+expected);motionStudio.setAnatomySystem(id,false);return {id,drawn_layer_meshes:actual};})()`);
      masks.push(row);
    }
    await value("(()=>{for(const id of motionStudio.state.renderer.systemVisibility.keys())motionStudio.setAnatomySystem(id,true)})()");
    const hiddenReplay=await value(`(()=>{
      const r=motionStudio.state.renderer,ids=[...r.systemVisibility.keys()],seek=document.getElementById('seek');
      const setTime=phase=>{seek.value=motionStudio.state.clip.duration_s*phase;seek.dispatchEvent(new Event('input'))};
      for(const id of ids)motionStudio.setAnatomySystem(id,false);
      setTime(.731);const hidden=__independentAnatomyCheck(false),before=r.anatomy.layers.map((_,i)=>r.gpuAnatomyVertices(i)),time=motionStudio.state.time;
      for(const id of ids)motionStudio.setAnatomySystem(id,true);
      if(time!==motionStudio.state.time)throw Error('Revealing anatomy changed the activity time');
      const equal=(x,y)=>x.length===y.length&&x.every((v,i)=>v===y[i]);
      for(let i=0;i<before.length;i++)if(!equal(before[i],r.gpuAnatomyVertices(i)))throw Error('Revealing anatomy changed its pose');
      setTime(.263);setTime(.731);
      for(let i=0;i<before.length;i++)if(!equal(before[i],r.gpuAnatomyVertices(i)))throw Error('Seeking backward and replaying changed the same anatomical pose');
      return {hidden_pose: hidden,reveal_preserves_pose:true,repeated_seek_identical:true};
    })()`);
    assert(hiddenReplay.hidden_pose.maximum_error_m<0.00005,'Hidden anatomy stopped following the activity');
    const structureSelection=await value('__independentStructureSelectionCheck()');
    // A source-rest miss or an actor/palette misbinding must not be masked by a
    // renderer-only comparison. Deliberately corrupt the actual GPU palette.
    if(!report.negative_controls.length){const negative=await value("(()=>{const r=motionStudio.state.renderer,old=r.model.palettes.map(p=>p.slice()),skin=r.anatomy.layers[0].skinIndex??r.anatomy.layers[0].skin;for(let j=0;j<r.model.palettes[skin].length;j+=16)r.model.palettes[skin][j+12]+=.02;r.upload();let bad;try{bad=__independentAnatomyCheck(false)}finally{r.model.palettes=old;r.upload();r.draw();}return {name:'actual_GPU_palette_translation_corruption',maximum_error_m:bad.maximum_error_m,detected:bad.maximum_error_m>.005}})()");assert(negative.detected,'Independent anatomy oracle did not detect corrupt GPU palette');report.negative_controls.push(negative);}
    // The software GPU need not produce a frame in a fixed 150 ms interval. Prove
    // exact synchronous invariance, then wait for the actual animation clock.
    // Looping separates short-clip completion from a filter-induced stop; the
    // elapsed RAF clock still predicts the precise time, including a wrap.
    await value(`(()=>{
      const s=motionStudio.state,loop=document.getElementById('loop'),seek=document.getElementById('seek');
      if(s.playing)throw Error('Playback test must begin paused');
      window.__continuousPlayback={originalLoop:loop.checked};loop.checked=true;
      seek.value='0';seek.dispatchEvent(new Event('input'));document.getElementById('play').click();
      __continuousPlayback.started={time:s.time,frameClockMs:s.last,wallMs:performance.now()};
    })()`);
    await until('motionStudio.state.playing && motionStudio.state.last>__continuousPlayback.started.frameClockMs',20000);
    await value(`(()=>{
      const s=motionStudio.state,r=s.renderer,id=r.anatomy.layers.find(m=>m.system!=='skin').system;
      const camera=()=>[...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation];
      const before={time:s.time,frameClockMs:s.last,wallMs:performance.now(),camera:camera()};
      if(!s.playing)throw Error('Playback was not active before filtering');
      motionStudio.setAnatomySystem(id,false);
      if(!s.playing||s.time!==before.time||s.last!==before.frameClockMs)throw Error('Hiding a system changed the active player or clock');
      if(camera().some((v,i)=>v!==before.camera[i]))throw Error('Hiding a system changed the active camera');
      __continuousPlayback.hidden={...before,id};
    })()`);
    try{await until('motionStudio.state.playing && motionStudio.state.last>__continuousPlayback.hidden.frameClockMs && motionStudio.state.time!==__continuousPlayback.hidden.time',20000);}
    catch(e){const diagnostic=await value('({probe:__continuousPlayback,playing:motionStudio.state.playing,time:motionStudio.state.time,frameClockMs:motionStudio.state.last,wallMs:performance.now()})');throw Error('Filtered playback did not advance: '+JSON.stringify(diagnostic)+'; '+e);}
    const continuousFiltering=await value(`(()=>{
      const s=motionStudio.state,r=s.renderer,b=__continuousPlayback.hidden;
      const time=s.time,frameClockMs=s.last,wallMs=performance.now(),speed=Number(document.getElementById('speed').value),duration=s.clip.duration_s;
      const predictedTime=(b.time+(frameClockMs-b.frameClockMs)/1000*speed)%duration;
      if(!s.playing||Math.abs(time-predictedTime)>1e-8)throw Error('Filter reset or altered elapsed animation time: '+JSON.stringify({time,predictedTime,b,frameClockMs}));
      const camera=[...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation];
      motionStudio.setAnatomySystem(b.id,true);
      if(!s.playing||s.time!==time||s.last!==frameClockMs)throw Error('Revealing a system changed the active player or clock');
      if([...r.matrix(),...r.target,r.distance,r.azimuth,r.elevation].some((v,i)=>v!==camera[i]))throw Error('Revealing a system changed the active camera');
      document.getElementById('play').click();document.getElementById('loop').checked=__continuousPlayback.originalLoop;
      document.getElementById('studio').scrollIntoView({block:'start',behavior:'instant'});
      return {system:b.id,time_before_s:b.time,time_after_s:time,predicted_time_s:predictedTime,frame_clock_delta_ms:frameClockMs-b.frameClockMs,elapsed_wall_ms:wallMs-b.wallMs,first_frame_wait_ms:b.wallMs-__continuousPlayback.started.wallMs,wait_bound_ms:20000,playing_preserved:true,clock_preserved_at_both_toggles:true,camera_preserved_at_both_toggles:true,rendering_environment:'ANGLE_SWIFTSHADER_SOFTWARE_GPU',real_time_performance:'NOT_QUALIFIED'};
    })()`);
    // Visual witnesses use the same explicit sampled pose and body-based camera.
    // Keep the intentionally demanding all-systems/reference-shell view separate
    // from the actual default: atlas shell off, articulated exterior as context.
    const captures=await value(`(()=>{
      const s=motionStudio.state,r=s.renderer,walk=s.selected.clips.find(c=>c.title==='Walk');
      if(walk)motionStudio.selectClip(walk.id);
      const seek=document.getElementById('seek');seek.value=s.clip.duration_s*.37;seek.dispatchEvent(new Event('input'));
      document.getElementById('reframe').click();document.getElementById('studio').scrollIntoView({block:'start',behavior:'instant'});
      const box=document.getElementById('canvas').getBoundingClientRect();
      return {pose:{clip_id:s.clip.id,animation:s.clip.animation_name,time_s:s.time,duration_s:s.clip.duration_s,phase:.37,playing:s.playing},camera:{frame_scope:r.frameScope,matrix:[...r.matrix()],target:[...r.target],distance:r.distance},viewport:{width:innerWidth,height:innerHeight,canvas:{x:box.x,y:box.y,width:box.width,height:box.height}},stress:{systems:[...r.systemVisibility],exterior_mode:r.exteriorMode,description:'All systems including the rigid atlas reference shell; stress witness, not the default articulated body view'},default:__anatomyDefaultDisplay};
    })()`);
    captures.stress.filename='human-'+c.id+'-all-systems-rigid-atlas-shell.png';await screenshot(c.id+'-all-systems-rigid-atlas-shell');
    await value("(()=>{for(const [id,visible] of __anatomyDefaultDisplay.systems)motionStudio.setAnatomySystem(id,visible);motionStudio.setExteriorMode(__anatomyDefaultDisplay.exterior_mode)})()");
    captures.default.filename='human-'+c.id+'-anatomy-default.png';captures.default.description='Actual initial anatomy filters restored at the same sampled activity pose; articulated model exterior supplies transparent context';await screenshot(c.id+'-anatomy-default');
    report.cases.push({id:c.id,inventory,census,hidden_seek_replay:hiddenReplay,structure_selection:structureSelection,bind_rest:rest,samples,masks,continuous_filtering:continuousFiltering,captures});console.log('HUMAN_SYSTEMS_CASE_PASS',c.id,inventory.parts,samples.reduce((m,s)=>Math.max(m,s.maximum_error_m),0),JSON.stringify(continuousFiltering));
  }
  // Atlas system changes retain actual full-donor camera values, even for small
  // organs. This catches model-viewer's per-src auto framing/clamping behavior.
  await call('Page.navigate',{url:base+'anatomy/'});await until("document.getElementById('status').dataset.state==='image'");await navSnapshot('anatomy');
  for(const sex of ['male','female']){
    await value(`(()=>{const s=document.getElementById('dataset');s.value=${JSON.stringify(sex)};s.dispatchEvent(new Event('change'));const l=document.getElementById('layer');l.value=${JSON.stringify(sex+'-skeletal')};l.dispatchEvent(new Event('change'));document.getElementById('start').click();})()`);await until("document.getElementById('status').dataset.state==='loaded'");
    await value("document.getElementById('side').click()");await delay(100);
    const before=await value("(()=>{const v=document.getElementById('viewer'),o=v.getCameraOrbit(),t=v.getCameraTarget();return {orbit:[o.theta,o.phi,o.radius],target:[t.x,t.y,t.z],fov:v.getFieldOfView()}})()");
    const layers=await value(`Array.from(document.getElementById('layer').options).map(o=>o.value).filter(s=>['endocrine','sensory','digestive'].some(k=>s===${JSON.stringify(sex+'-')}+k))`);assert(layers.length>=2);
    for(const layer of layers){await value(`(()=>{const l=document.getElementById('layer');l.value=${JSON.stringify(layer)};l.dispatchEvent(new Event('change'));})()`);await until("document.getElementById('status').dataset.state==='loaded'");await delay(100);const after=await value("(()=>{const v=document.getElementById('viewer'),o=v.getCameraOrbit(),t=v.getCameraTarget();return {orbit:[o.theta,o.phi,o.radius],target:[t.x,t.y,t.z],fov:v.getFieldOfView()}})()");for(const key of ['orbit','target'])assert(before[key].every((v,i)=>Math.abs(v-after[key][i])<1e-6),'Atlas '+sex+'/'+layer+' changed '+key);assert(Math.abs(before.fov-after.fov)<1e-6);report.static_frames.push({sex,layer,before,after});}
    await value("document.getElementById('display').scrollIntoView({block:'start',behavior:'instant'})");await screenshot(sex+'-small-organs-fixed-frame');await value("document.getElementById('image').click()");
  }
  await call('Page.navigate',{url:base+'morph/'});await until("document.getElementById('status')?.dataset.state==='loaded'");await navSnapshot('morph');await screenshot('morph-shared-navigation');
  for(const route of ['anatomy','morph','motion']){
    await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});await call('Page.navigate',{url:base+route+'/'});
    await until(route==='motion'?'window.motionStudio && document.getElementById("poster").naturalWidth>0':route==='anatomy'?"document.getElementById('status').dataset.state==='image'":"document.getElementById('status')?.dataset.state==='loaded'");await navSnapshot(route);if(route==='motion')assert(await value('!motionStudio.state.playing && !motionStudio.state.renderer'),'Reduced motion autoplay or preloading');await screenshot(route+'-mobile-shared-navigation');report.layouts.push({route,width:390,height:844,no_horizontal_overflow:true});
  }
  assert.equal(errors.length,0,JSON.stringify(errors));report.status='PASS';report.browser=await value('navigator.userAgent');report.maximum_gpu_error_m=Math.max(...report.cases.flatMap(c=>c.samples.map(s=>s.maximum_error_m)));report.complete_anatomical_vertex_comparisons=report.cases.reduce((n,c)=>n+c.samples.reduce((s,p)=>s+p.vertices,0),0);console.log('HUMAN_SYSTEMS_BROWSER_PASS',report.cases.length,report.complete_anatomical_vertex_comparisons,report.maximum_gpu_error_m);
}catch(e){report.status='FAIL';report.failure=String(e);report.stderr=stderr;if(cdp&&ws?.readyState===WebSocket.OPEN){try{const shot=await cdp('Page.captureScreenshot',{format:'png'});await writeFile(join(out,'human-failure.png'),Buffer.from(shot.data,'base64'));}catch{}}throw e;}
finally{report.errors=errors;await writeFile(join(out,'human-systems-browser-qualification.json'),JSON.stringify(report,null,2)+'\n');if(ws)ws.close();if(browser)browser.kill();server.close();await delay(200);await rm(profile,{recursive:true,force:true,maxRetries:3});}
