import {CONTRACT,REQUEST_SCHEMA,normalizeRequest,defaultRequest,compileRecipe,requestFromSavedSource,partLabel,partGroups} from './construction-layout.mjs';
import {parseGLB,composeDisplay,sha256} from './construction-display.mjs';
const $=id=>document.getElementById(id),viewer=$('viewer'),clone=x=>JSON.parse(JSON.stringify(x));
const state={catalog:null,active:null,baseline:null,result:null,previewRevision:0,selected:null,explode:0,isolate:false,mode:false,loading:false,display:null};
const sources=new Map(),models=new Map(),byteCache=new Map();let transaction=0,displayEpoch=0,modelURL=null,modelPending=null;
const mm=value=>(value*1000).toLocaleString(undefined,{maximumFractionDigits:2});
const title=id=>id.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
function text(tag,value,className){const el=document.createElement(tag);el.textContent=value;if(className)el.className=className;return el;}
function status(message,kind='ready'){$('status').textContent=message;$('status').dataset.state=kind;}
function error(message){$('parameter-error').textContent=message;$('parameter-error').hidden=false;}
function safeName(name){if(typeof name!=='string'||!/^[-a-z0-9_]+\.(json|glb|png)$/.test(name))throw Error('Unsupported asset name');return name;}
function assetURL(name){return 'data/'+safeName(name);}
async function verified(name){
 safeName(name);const metadata=state.catalog.files[name];if(!metadata||!Number.isInteger(metadata.bytes)||metadata.bytes<1||metadata.bytes>16000000||!/^[a-f0-9]{64}$/.test(metadata.sha256))throw Error('Asset is not in the verified catalog');
 if(!byteCache.has(name))byteCache.set(name,(async()=>{const response=await fetch(assetURL(name));if(!response.ok)throw Error('Construction asset unavailable');const bytes=new Uint8Array(await response.arrayBuffer());if(bytes.length!==metadata.bytes||await sha256(bytes)!==metadata.sha256)throw Error('Construction asset integrity check failed');return bytes;})());
 try{return await byteCache.get(name);}catch(e){byteCache.delete(name);throw e;}
}
async function source(recipe){if(!sources.has(recipe.id))sources.set(recipe.id,verified(recipe.source).then(bytes=>JSON.parse(new TextDecoder().decode(bytes))));try{return await sources.get(recipe.id);}catch(e){sources.delete(recipe.id);throw e;}}
async function model(recipe){if(!models.has(recipe.id))models.set(recipe.id,verified(recipe.model).then(bytes=>parseGLB(bytes)));try{return await models.get(recipe.id);}catch(e){models.delete(recipe.id);throw e;}}
function getState(){return clone({schema:'oneirifact.construction-browser-state/v1',ready:!!state.result,preview_revision:state.previewRevision,
 request:state.result?.request||null,scene:state.result?.scene||null,bom:state.result?.bom||[],steps:state.result?.steps||[],dimensions_m:state.result?.dimensions_m||{},
 selected_part:state.selected,view:{mode:state.mode?'3d':'reference',explode:state.explode,isolate:state.isolate,loading:state.loading,display_instance_ids:state.display?.document.nodes.map(n=>n.name)||[]},
 qualification:state.result?.checks||{},revision_scope:'Local preview counter only; not a canonical native source revision.'});}
function emit(){window.dispatchEvent(new CustomEvent('constructionchange',{detail:getState()}));}
function controlReady(ready){for(const id of ['apply','reset-recipe','download-source','download-mesh','open-3d'])$(id).disabled=!ready;}
function viewerReady(ready){for(const id of ['view-front','view-side','view-top','view-reset','explode'])$(id).disabled=!ready;}
function syncForm(){
 const p=state.result.request.parameters,rules=CONTRACT.recipes[state.active.id].parameters,fields=$('parameter-fields');fields.replaceChildren();
 const names={courses:'Wall courses',pier_spacing_studs:'Pier spacing',scale:'Uniform scale'},notes={courses:state.active.id==='brick_bridge'?'Each course adds 9.6 mm to both piers.':'Even half-height courses; each adds 4 mm.',pier_spacing_studs:'Centre-to-centre spacing on the 8 mm stud grid.',scale:'All parts and spacing scale together. No new triangles are generated.'};
 for(const [key,rule] of Object.entries(rules)){
  const label=text('label','', 'parameter'),id='parameter-'+key;label.htmlFor=id;label.append(text('span',key==='courses'&&state.active.id==='brick_bridge'?'Pier courses':names[key]));let input;
  if(rule.enum){input=document.createElement('select');for(const value of rule.enum)input.add(new Option(key==='pier_spacing_studs'?value+' studs · '+value*8+' mm':String(value),value));}
  else{input=document.createElement('input');input.type='number';input.min=rule.minimum;input.max=rule.maximum;input.step=rule.type==='integer'?'1':'0.05';input.required=true;}
  input.id=id;input.name=key;input.value=p[key];input.setAttribute('aria-describedby',id+'-note');label.append(input);const help=text('small',notes[key]);help.id=id+'-note';label.append(help);fields.append(label);
 }
}
function renderDimensions(){const list=$('dimensions');list.replaceChildren();for(const [key,value] of Object.entries(state.result.dimensions_m)){list.append(text('dt',title(key)),text('dd',mm(value)+' mm'));}}
function familySize(id){const f=state.baseline.families[id]||{},scale=state.active.id==='rod_hub_frame'?state.result.request.parameters.scale:1;
 const dimensions=f.body_size_m||f.size_m||(f.cross_section_m?[f.length_m,...f.cross_section_m]:null);
 if(dimensions)return dimensions.map(v=>mm(v*scale)).join(' × ')+' mm';
 if(f.length_m)return mm(f.length_m*scale)+' mm long · Ø '+mm(2*f.radius_m*scale)+' mm';if(f.radius_m)return 'Ø '+mm(2*f.radius_m*scale)+' mm';return 'See source';}
function renderBOM(){const body=$('bom');body.replaceChildren();for(const row of state.result.bom){const tr=document.createElement('tr');tr.dataset.definition=row.definition_id;tr.append(text('td',title(row.definition_id)),text('td',String(row.count)),text('td',familySize(row.definition_id)));body.append(tr);}}
function renderParts(){
 const focused=document.activeElement?.dataset?.part,q=$('part-search').value.trim().toLowerCase(),list=$('part-list');list.replaceChildren();let shown=0;
 for(const group of partGroups(state.result)){
  const parts=group.parts.filter(p=>!q||[p.id,p.definition_id,partLabel(p.id)].join(' ').toLowerCase().includes(q));if(!parts.length)continue;
  const details=document.createElement('details');details.className='part-group';details.open=true;details.append(text('summary',group.name+' · '+parts.length));const ul=document.createElement('ul');
  for(const p of parts){const li=document.createElement('li'),button=text('button',partLabel(p.id),'part-button'+(p.id===state.selected?' selected':''));button.dataset.part=p.id;button.setAttribute('aria-pressed',String(p.id===state.selected));button.addEventListener('click',()=>run(()=>selectPart(p.id)));li.append(button);ul.append(li);shown++;}
  details.append(ul);list.append(details);
 }
 $('part-empty').hidden=shown!==0;$('part-count').textContent=state.result.scene.instances.length+' pieces';renderSelection();
 if(focused)[...list.querySelectorAll('[data-part]')].find(button=>button.dataset.part===focused)?.focus({preventScroll:true});
}
function renderSelection(){
 const part=state.result.scene.instances.find(p=>p.id===state.selected),list=$('selected-transform');list.replaceChildren();
 $('selected-label').textContent=part?partLabel(part.id):'Select a piece';$('selected-detail').textContent=part?title(part.definition_id)+' · '+familySize(part.definition_id):'Choose a part in the list or in the 3D view.';
 if(part){for(const [label,value] of [['Position',part.transform.translation.map(mm).join(', ')+' mm'],['Rotation',part.transform.rotation.map(v=>Number(v.toFixed(2))).join(', ')+'°'],['Scale',part.transform.scale+'×']])list.append(text('dt',label),text('dd',value));const pin=text('span',part.definition_hash,'small muted');pin.title='Preserved native component definition hash';$('selected-detail').append(document.createElement('br'),pin);}
 $('isolate').disabled=!part;$('clear-selection').disabled=!part;$('isolate').setAttribute('aria-pressed',String(state.isolate));$('isolate').textContent=state.isolate?'Show all parts':'Isolate part';
}
function renderSteps(){const list=$('steps');list.replaceChildren();state.result.steps.forEach((step,index)=>{const li=document.createElement('li'),button=text('button',step.title);button.type='button';button.dataset.step=index;button.title='Select the first piece in this stage';button.addEventListener('click',()=>run(()=>selectPart(step.instance_ids[0])));li.append(button,text('p',step.description));list.append(li);});}
function render(){
 $('build-title').textContent=state.active.label;$('recipe-description').textContent=state.active.description;$('build-meta').textContent=state.result.scene.instances.length+' pieces · '+state.result.bom.length+' component definitions';
 $('numeric-note').textContent=state.active.numerical_note;$('mesh-receipt').href=assetURL(state.active.mesh_receipt);$('render-receipt').href=assetURL(state.active.render_receipt);
 $('request-preview').textContent=JSON.stringify(state.result.request,null,2);$('poster').src=assetURL(state.active.poster);$('poster').alt=state.active.label+' — actual public compiled render of the original recipe';
 for(const button of $('recipes').querySelectorAll('button'))button.setAttribute('aria-pressed',String(button.dataset.recipe===state.active.id));
 renderDimensions();renderBOM();renderParts();renderSteps();syncViewLabels();controlReady(true);
}
function syncViewLabels(){
 $('explode').value=Math.round(state.explode*100);$('explode-value').textContent=Math.round(state.explode*100)+'%';
 $('view-label').textContent=state.mode?(state.isolate?'Isolated part':state.explode?'Exploded display':'Assembled display'):'Original reference';
 const original=JSON.stringify(state.result.request)===JSON.stringify(defaultRequest(state.active.id));
 $('preview-note').textContent=original?'Rendered reference. The 3D model loads when you choose.':'This image shows the original recipe. Open 3D to see your current arrangement.';
}
function cancelDisplay(){displayEpoch++;if(modelPending)modelPending();state.loading=false;}
function referenceMode(){cancelDisplay();state.mode=false;state.display=null;viewer.hidden=true;viewer.removeAttribute('src');$('poster').hidden=false;$('load-cover').hidden=false;viewerReady(false);syncViewLabels();}
async function applyRequest(request,expectedPreviewRevision=null){
 const normalized=normalizeRequest(request);if(expectedPreviewRevision!==null&&(!Number.isInteger(expectedPreviewRevision)||expectedPreviewRevision!==state.previewRevision))throw Error('Stale local preview revision');
 if(!state.catalog)throw Error('Construction catalog is not ready');const recipe=state.catalog.recipes.find(p=>p.id===normalized.recipe_id);if(!recipe)throw Error('Construction kit is unavailable');
 const token=++transaction,b=await source(recipe);if(token!==transaction)throw Object.assign(Error('A newer arrangement superseded this request'),{code:'SUPERSEDED'});
 if(expectedPreviewRevision!==null&&expectedPreviewRevision!==state.previewRevision)throw Error('Stale local preview revision');
 const result=compileRecipe(normalized,b),keep3D=state.mode||state.loading;cancelDisplay();state.active=recipe;state.baseline=b;state.result=result;state.previewRevision++;state.selected=null;state.isolate=false;state.explode=0;$('parameter-error').hidden=true;$('part-search').value='';
 syncForm();render();emit();if(keep3D)await refreshDisplay(true);else{referenceMode();status('Recipe ready. Open interactive 3D to inspect the arrangement.');}return getState();
}
async function waitForViewer(){if(customElements.get('model-viewer'))return;await Promise.race([customElements.whenDefined('model-viewer'),new Promise((_,reject)=>setTimeout(()=>reject(Error('3D viewer runtime unavailable')),12000))]);}
async function refreshDisplay(reframe=false){
 const token=++displayEpoch,recipe=state.active,result=state.result;let nextURL=null,accepted=false;state.loading=true;viewerReady(false);status('Loading verified component meshes…','pending');
 try{
  const [asset]=await Promise.all([model(recipe),waitForViewer()]);if(token!==displayEpoch||recipe!==state.active||result!==state.result)return;
  const display=composeDisplay(asset,result,{explode:state.explode,selected:state.selected,isolate:state.isolate});
  const orbit=!reframe&&viewer.loaded?viewer.getCameraOrbit().toString():null,target=!reframe&&viewer.loaded?viewer.getCameraTarget().toString():null;
  nextURL=URL.createObjectURL(new Blob([display.bytes],{type:'model/gltf-binary'}));if(modelPending)modelPending();
  state.mode=true;state.display=display;viewer.hidden=false;$('poster').hidden=true;$('load-cover').hidden=true;viewer.alt=recipe.label+' with '+display.document.nodes.length+' named parts';
  await new Promise((resolve,reject)=>{let timer;const cleanup=()=>{clearTimeout(timer);viewer.removeEventListener('load',loaded);viewer.removeEventListener('error',failed);if(modelPending===cancel)modelPending=null;};
   const cancel=()=>{cleanup();resolve();},loaded=event=>{if(token!==displayEpoch||viewer.src!==nextURL||event.detail?.url!==nextURL)return;cleanup();resolve();},failed=()=>{cleanup();reject(Error('3D could not load on this device'));};
   // model-viewer 4.4.0's src property does not reflect to its attribute. Bind
   // through the attribute, and identify the completed load by its event URL.
   modelPending=cancel;viewer.addEventListener('load',loaded);viewer.addEventListener('error',failed);timer=setTimeout(()=>{cleanup();reject(Error('3D loading timed out'));},20000);viewer.setAttribute('src',nextURL);
  });
  if(token!==displayEpoch)return;
  if(modelURL)URL.revokeObjectURL(modelURL);modelURL=nextURL;accepted=true;
  if(orbit){viewer.cameraOrbit=orbit;viewer.cameraTarget=target;viewer.jumpCameraToGoal();}else resetCamera();
  state.loading=false;viewerReady(true);syncViewLabels();status(display.document.nodes.length+' named parts displayed. Component geometry is unchanged.');emit();
 }catch(e){if(token!==displayEpoch)return;referenceMode();status(e.message+'. Editable source and the reference image remain available.','error');emit();throw e;}
 finally{if(nextURL&&!accepted)URL.revokeObjectURL(nextURL);}
}
async function load3d(){if(!state.result)throw Error('No recipe selected');await refreshDisplay(true);return getState();}
async function selectPart(id){if(!state.result.scene.instances.some(p=>p.id===id))throw Error('Unknown part identity');state.selected=id;renderParts();if(state.mode)await refreshDisplay(state.isolate);emit();return getState();}
async function clearSelection(){state.selected=null;state.isolate=false;renderParts();if(state.mode)await refreshDisplay(false);emit();return getState();}
async function isolateSelected(enabled=true){if(typeof enabled!=='boolean'||enabled&&!state.selected)throw Error('Choose a part before isolating');state.isolate=enabled;renderSelection();if(state.mode)await refreshDisplay(true);else await load3d();emit();return getState();}
async function setExplode(amount){if(typeof amount!=='number'||!Number.isFinite(amount)||amount<0||amount>1)throw Error('Explode amount must be between zero and one');state.explode=amount;syncViewLabels();if(state.mode)await refreshDisplay(true);emit();return getState();}
function exportSource(){if(!state.result)throw Error('No recipe selected');return clone({schema:'oneirifact.construction-source-bundle/v1',request:state.result.request,scene:state.result.scene,components:state.result.components,bom:state.result.bom,steps:state.result.steps,dimensions_m:state.result.dimensions_m,checks:state.result.checks,
 provenance:{public_producer:state.active.producer,baseline_scene_sha256:state.baseline.source_scene_sha256,display_asset_sha256:state.catalog.files[state.active.model].sha256,source_asset_sha256:state.catalog.files[state.active.source].sha256},
 authority:'Editable source layout. Original component pins are preserved. This bundle has not been submitted for canonical native admission, meshing or physical fit qualification.'});}
async function exportDisplayGLB(){const active=state.active,result=state.result,asset=await model(active);return composeDisplay(asset,result).bytes;}
function save(bytes,name,type){const url=URL.createObjectURL(new Blob([bytes],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function resetCamera(){viewer.cameraTarget='auto auto auto';viewer.cameraOrbit='35deg 68deg auto';viewer.fieldOfView='auto';viewer.jumpCameraToGoal();}
function camera(theta,phi){viewer.cameraTarget='auto auto auto';viewer.cameraOrbit=theta+'deg '+phi+'deg auto';viewer.jumpCameraToGoal();}
async function run(action){try{await action();$('parameter-error').hidden=true;}catch(e){if(e.code!=='SUPERSEDED')error(e.message||'This change could not be applied.');}}
$('parameters').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const parameters={};for(const [key,value] of new FormData(e.currentTarget))parameters[key]=Number(value);await applyRequest({schema:REQUEST_SCHEMA,recipe_id:state.active.id,parameters});});});
$('reset-recipe').onclick=()=>run(()=>applyRequest(defaultRequest(state.active.id)));
$('open-3d').onclick=()=>run(load3d);$('part-search').oninput=()=>state.result&&renderParts();
$('clear-selection').onclick=()=>run(clearSelection);$('isolate').onclick=()=>run(()=>isolateSelected(!state.isolate));
let explodeTimer;$('explode').oninput=()=>{const amount=Number($('explode').value)/100;$('explode-value').textContent=Math.round(amount*100)+'%';clearTimeout(explodeTimer);explodeTimer=setTimeout(()=>run(()=>setExplode(amount)),100);};
$('view-front').onclick=()=>camera(0,90);$('view-side').onclick=()=>camera(90,90);$('view-top').onclick=()=>camera(0,0);$('view-reset').onclick=resetCamera;
$('download-source').onclick=()=>run(()=>save(JSON.stringify(exportSource(),null,2)+'\n',state.active.id+'-source.json','application/json'));
$('download-mesh').onclick=()=>run(async()=>{const id=state.active.id,bytes=await exportDisplayGLB();save(bytes,id+'-assembled.glb','model/gltf-binary');});
$('import-source').onchange=e=>{const input=e.currentTarget;run(async()=>{const file=input.files[0];if(!file)return;if(file.size>2000000)throw Error('Recipe file is too large');const parsed=JSON.parse(await file.text()),request=normalizeRequest(parsed.schema==='oneirifact.construction-source-bundle/v1'?parsed.request:parsed),recipe=state.catalog.recipes.find(r=>r.id===request.recipe_id),baseline=await source(recipe);await applyRequest(requestFromSavedSource(parsed,baseline));input.value='';});};
// Documented model-viewer material picking API: https://modelviewer.dev/docs/#entrydocs-scenegraph-methods-materialFromPoint
let down=null;viewer.addEventListener('pointerdown',e=>{down=[e.clientX,e.clientY];});viewer.addEventListener('click',e=>{if(!state.mode||state.loading||!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;const material=viewer.materialFromPoint(e.clientX,e.clientY);if(material?.name?.startsWith('part:'))run(()=>selectPart(material.name.slice(5)));});
$('theme').onchange=()=>{document.documentElement.dataset.theme=$('theme').value;try{localStorage.setItem('oneirifact-theme',$('theme').value);}catch{}};
try{const theme=localStorage.getItem('oneirifact-theme');if(['light','dark','system'].includes(theme)){$('theme').value=theme;document.documentElement.dataset.theme=theme;}}catch{}
window.constructionWorkbench=Object.freeze({contract:clone(CONTRACT),getState,applyRequest,selectPart,clearSelection,isolateSelected,setExplode,load3d,exportSource,exportDisplayGLB,
 getDisplayEvidence:()=>state.display?clone({geometry_policy:'unchanged original binary component geometry',asset_sha256:state.catalog.files[state.active.model].sha256,nodes:state.display.document.nodes,accessors:state.display.document.accessors}):null});
(async()=>{try{const response=await fetch('data/catalog.json');if(!response.ok)throw Error('Construction catalog unavailable');const catalog=await response.json();
 if(catalog.schema!=='oneirifact.construction-browser-catalog/v1'||catalog.recipes?.length!==3)throw Error('Unsupported construction catalog');
 for(const recipe of catalog.recipes){if(!Object.hasOwn(CONTRACT.recipes,recipe.id))throw Error('Unsupported construction kit');for(const key of ['source','model','poster','mesh_receipt','render_receipt'])safeName(recipe[key]);}
 state.catalog=catalog;$('recipes').replaceChildren();for(const recipe of catalog.recipes){const button=document.createElement('button');button.className='recipe-card';button.dataset.recipe=recipe.id;button.type='button';button.setAttribute('aria-pressed','false');
  const image=document.createElement('img');image.src=assetURL(recipe.poster);image.alt='';image.width=150;image.height=100;const label=document.createElement('span');label.append(text('strong',recipe.label),text('small',recipe.id==='brick_bridge'?'Stud grid and repeatable courses':recipe.id==='log_cabin'?'Crossed notches and roof panels':'Pinned rods and oriented hubs'));button.append(image,label);button.onclick=()=>run(()=>applyRequest(defaultRequest(recipe.id)));$('recipes').append(button);}
 const query=new URLSearchParams(location.search).get('recipe'),initial=Object.hasOwn(CONTRACT.recipes,query)?query:'brick_bridge';await applyRequest(defaultRequest(initial));
 }catch(e){status(e.message+'. Return to the project showcase or try again.','error');controlReady(false);}})();
