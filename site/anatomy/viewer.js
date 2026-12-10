'use strict';
const $=id=>document.getElementById(id), viewer=$('viewer');
let catalog,frames,active,mode=false,inventory=[],shown=40,request=0;
let currentFrame=null,desiredCamera=null,liveSource=null,loadRequest=0;
const cameraStates=new Map();
const path=p=>{if(typeof p!=='string'||!/^data\/[a-z0-9-]+\.[a-z0-9]+$/.test(p))throw Error('Unexpected asset path');return p;};
async function data(p){const r=await fetch(path(p));if(!r.ok)throw Error('Asset unavailable');return r.json();}
function status(t,state='pending'){$('status').textContent=t;$('status').dataset.state=state;}
function option(el,value,label){const o=new Option(label,value);el.add(o);}
function link(id,url){const a=$(id);a.hidden=!url;if(url)a.href=path(url);}
function chooseDataset(){
 active=catalog.datasets.find(d=>d.id===$('dataset').value);if(!active)throw Error('Unknown dataset');
 $('layer').replaceChildren();for(const m of active.layers)option($('layer'),m.id,m.label);
 $('layer').disabled=false;$('scope').textContent=active.source+'. '+active.scope;
 $('coverage-notes').replaceChildren(...(active.coverage_notes||[]).map(note=>{const li=document.createElement('li');li.textContent=typeof note==='string'?note:note.detail;return li}));$('coverage-details').hidden=!active.coverage_notes?.length;
 $('preview').src=path(active.preview);$('preview').alt=active.label+' — rendered reference';
 link('attribution',active.attribution);link('attribution2',active.additional_attribution);link('dataset-receipt',active.receipt);
 $('search').value='';inventory=[];const epoch=++request;$('inventory-panel').hidden=!active.inventory;
 if(active.inventory)data(active.inventory).then(rows=>{if(epoch===request){inventory=rows;list();}}).catch(()=>{$('count').textContent='Inventory unavailable';});
 chooseLayer();
}
function selected(){return active.layers.find(m=>m.id===$('layer').value);}
function list(){if(!active)return;const m=selected(),q=$('search').value.toLowerCase().trim(),all=inventory.filter(r=>(r.layer===m.id||r.memberships?.includes(m.canonical_system))&&(!q||[r.id,...r.names].join(' ').toLowerCase().includes(q)));$('inventory').replaceChildren();
 for(const r of all.slice(0,shown)){const li=document.createElement('li');li.textContent=r.names[0]+' · '+r.id+(r.memberships?.length>1?' · '+r.memberships.join(' / '):'')+(r.representation_note?' · '+r.representation_note:'');if(r.names.length>1){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('p');s.textContent='Source aliases and hierarchy';p.textContent=r.names.slice(1).join(' / ');d.append(s,p);li.append(d)}$('inventory').append(li);}
 $('count').textContent=all.length+' named source meshes in this system. Shared structures retain each applicable membership; they are counted once in the source inventory.';$('more').hidden=all.length<=shown;}
function frameFor(m){const binding=frames.layers[m.id],frame=binding&&frames.frames[binding.frame];if(!frame||binding.source_sha256!==m.sha256)throw Error('Reference frame identity mismatch');return frame;}
function frameNote(frame){$('frame-note').textContent=frame.kind==='full_donor'?'Full-body frame: changing systems preserves their original scale, position and your camera view. Front, Side and Reset view restore the whole reference body.':'Separate reference frame: original coordinates are preserved. A registered full-body frame is not available for this source; it is not overlaid on another donor.';}
function rememberCamera(){if(!mode||!viewer.loaded||!currentFrame||viewer.getAttribute('src')!==liveSource)return;const o=viewer.getCameraOrbit(),t=viewer.getCameraTarget();if([o.theta,o.phi,o.radius,t.x,t.y,t.z].every(Number.isFinite))cameraStates.set(currentFrame.id,{theta:o.theta,phi:o.phi,radius:o.radius,target:[t.x,t.y,t.z]});}
function fitted(frame,theta=0){const aspect=Math.max(.15,viewer.clientWidth/Math.max(1,viewer.clientHeight));const vertical=35*Math.PI/180,horizontal=2*Math.atan(Math.tan(vertical/2)*aspect);return {theta,phi:Math.PI/2,radius:frame.radius*1.08/Math.sin(Math.min(vertical,horizontal)/2),target:frame.center.slice()};}
function applyCamera(camera){viewer.minCameraOrbit='auto 5deg '+(currentFrame.radius/100)+'m';viewer.maxCameraOrbit='auto 175deg '+(fitted(currentFrame).radius*20)+'m';viewer.minFieldOfView='35deg';viewer.maxFieldOfView='35deg';viewer.fieldOfView='35deg';viewer.cameraTarget=camera.target.map(x=>x+'m').join(' ');viewer.cameraOrbit=camera.theta+'rad '+camera.phi+'rad '+camera.radius+'m';viewer.dataset.frameId=currentFrame.id;}
function chooseLayer(){const m=selected();shown=40;list();$('size').textContent=m.fidelity+' · '+(m.bytes/1048576).toFixed(1)+' MB · '+m.display_triangles.toLocaleString()+' display triangles / '+m.source_triangles.toLocaleString()+' source triangles.';frameNote(frameFor(m));
 if(mode)load();else imageStatus();}
function load(){rememberCamera();const m=selected();currentFrame=frameFor(m);mode=true;$('preview').hidden=true;viewer.hidden=false;desiredCamera=cameraStates.get(currentFrame.id)||fitted(currentFrame);applyCamera(desiredCamera);liveSource=m.file;++loadRequest;status('Loading '+m.label+' in its reference frame…','pending');viewer.setAttribute('src',path(m.file));$('start').disabled=true;$('image').disabled=false;for(const id of ['front','side','reset'])$(id).disabled=true;}
function imageStatus(){status('Showing the whole-reference image for '+active.label+'. Selected model: '+selected().label+'. Select Explore in 3D to see that model.','image');}
function image(){rememberCamera();mode=false;++loadRequest;viewer.hidden=true;viewer.removeAttribute('src');$('preview').hidden=false;$('start').disabled=false;$('image').disabled=true;for(const id of ['front','side','reset'])$(id).disabled=true;imageStatus();}
viewer.addEventListener('load',async()=>{const epoch=loadRequest;if(mode&&viewer.getAttribute('src')===selected().file){applyCamera(desiredCamera);await viewer.updateComplete;if(epoch!==loadRequest)return;viewer.jumpCameraToGoal();status(selected().label+' loaded in '+currentFrame.label+'. Drag to orbit; pinch or scroll to zoom.','loaded');for(const id of ['front','side','reset'])$(id).disabled=false;}});
viewer.addEventListener('error',()=>{if(mode){image();status('3D unavailable on this device or connection. Showing the whole-reference image for '+active.label+'. Selected model: '+selected().label+'.','error');}});
$('start').addEventListener('click',load);$('image').addEventListener('click',image);
async function orbit(theta){desiredCamera=fitted(currentFrame,theta*Math.PI/180);cameraStates.set(currentFrame.id,desiredCamera);applyCamera(desiredCamera);await viewer.updateComplete;viewer.jumpCameraToGoal();}
$('front').onclick=()=>orbit(0);$('side').onclick=()=>orbit(90);$('reset').onclick=()=>orbit(0);
$('dataset').onchange=chooseDataset;$('layer').onchange=chooseLayer;$('search').oninput=()=>{shown=40;list();};$('more').onclick=()=>{shown+=40;list();};
$('theme').onchange=()=>{document.documentElement.dataset.theme=$('theme').value;try{localStorage.setItem('oneirifact-theme',$('theme').value);}catch{}};
try{const t=localStorage.getItem('oneirifact-theme');if(['light','dark','system'].includes(t)){$('theme').value=t;document.documentElement.dataset.theme=t;}}catch{}
let evidenceLoaded=false;
function text(tag,t){const e=document.createElement(tag);e.textContent=t;return e;}
function table(parent,headers,rows){const t=document.createElement('table'),h=document.createElement('thead'),tr=document.createElement('tr');for(const x of headers)tr.append(text('th',x));h.append(tr);t.append(h);const b=document.createElement('tbody');for(const row of rows){const q=document.createElement('tr');for(const x of row)q.append(text('td',String(x)));b.append(q);}t.append(b);parent.append(t);}
async function evidence(){if(evidenceLoaded||!catalog)return;const p=$('evidence-content');p.textContent='Loading qualification evidence…';
 try{const [r,i]=await Promise.all([data(catalog.evidence.registration),data(catalog.evidence.identity)]);p.replaceChildren();p.append(text('h3','Held-out registration — millimetres RMSE'));const plot=document.createElement('img');plot.src=path(catalog.evidence.registration_plot);plot.alt='Bar chart of regional and global bone-centre residuals';p.append(plot);
 const methods=['global_rigid','global_similarity','regional_rigid','regional_similarity'];table(p,['Region','Global rigid','Global scaled','Regional rigid','Regional scaled'],Object.entries(r.summary).map(([k,v])=>[k,...methods.map(m=>v[m].rmse_mm?.toFixed(2)??'N/A')]));
 p.append(text('h3','Individual skeletal and dental identities'));const ss=i.summary.by_sex;const keys=[...new Set([...Object.keys(ss.male),...Object.keys(ss.female)])];table(p,['Status','Male','Female'],keys.map(k=>[k.replaceAll('_',' ').toLowerCase(),ss.male[k]||0,ss.female[k]||0]));
 p.append(text('p',i.summary.ct_mapped_any+' of '+i.summary.ct_total+' female CT source meshes have candidate mappings. No anatomical acceptance.'));
 for(const [label,file] of [['Registration receipt',catalog.evidence.registration],['Identity receipt',catalog.evidence.identity]]){const a=document.createElement('a');a.textContent=label;a.href=path(file);const line=document.createElement('p');line.append(a);p.append(line);}evidenceLoaded=true;
 }catch(e){p.textContent='Evidence could not be loaded. Return to the explorer or try again.';}}
function tab(which){$('explore').hidden=which!=='explore';$('evidence').hidden=which!=='evidence';$('explore-tab').setAttribute('aria-pressed',String(which==='explore'));$('evidence-tab').setAttribute('aria-pressed',String(which==='evidence'));if(which==='evidence')evidence();}
$('explore-tab').onclick=()=>tab('explore');$('evidence-tab').onclick=()=>tab('evidence');
(async()=>{try{const response=await fetch('frames.json');if(!response.ok)throw Error('Reference frames unavailable');frames=await response.json();catalog=await data(frames.catalog||'data/catalog.json');if(catalog.schema!=='oneirifact.reference-viewer/v1'||!catalog.datasets?.length||frames.schema!=='oneirifact.anatomy-camera-frames/v1')throw Error('Invalid catalog');
 for(const d of catalog.datasets)option($('dataset'),d.id,d.label);$('dataset').disabled=false;chooseDataset();image();}catch(e){status('Reference catalog unavailable. Please return to the project showcase.','error');}})();
