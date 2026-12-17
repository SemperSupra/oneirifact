/* Source-owned Body Shape Studio controller. The restored adult release is
 * immutable; this controller adds source life stages and a removable apparel
 * layer while retaining the original adult controls and design format. */
import {keys,bounds,preset,transition,parseHumanDesign,decodeParametricBasis,retargetMotionModel,serializeMotionGLB} from './parametric-human.js';
import {MotionModel} from '../motion/motion-runtime.js';
import {LIFE_STAGES,LIFE_STAGE_BOUNDS,FUNCTIONAL_CAPABILITIES,lifeStageForAge,loadLifeStageBasis,createLifeStageDesign} from './life-stages.js';
import {buildWardrobeBinding,withWardrobeForExport} from './wardrobe.js';

export const CLOTHING_VISIBILITY_KEY='oneirifact-clothing-visible';
const nativeDesign=design=>design.schema==='oneirifact.shared-human-design/v2'&&design.shape.schema==='oneirifact.shared-human-morphology/v2';
const clone=value=>JSON.parse(JSON.stringify(value));
const originalMaterials=new WeakMap(),previewMaterialRoles=new WeakMap();
const labels={age_years:'Morphology age (years)',height_m:'Stature (m)',muscularity:'Muscularity',mass_morph:'Mass shape',torso_depth:'Torso depth',torso_width:'Torso width',torso_length:'Torso length',torso_vshape:'Torso taper',spine_flexion_deg:'Spine posture (degrees)'};

/** Only the separate garment and complementary body-coverage materials change.
 * The complete source exterior remains in the canonical model and export. */
export function setBodyClothingVisible(view,visible,roles=previewMaterialRoles.get(view)){
  if(typeof visible!=='boolean')throw Error('Clothing visibility must be explicit.');
  const materials=view.model?.materials||[];
  const groups=roles?[['garment',roles.garments],['coverage',roles.coverage]]:[['garment',materials.slice(1).map((_,i)=>i+1)]];
  let changed=false;
  for(const [kind,indices] of groups)for(const index of indices){
    const material=materials[index];if(!material)continue;
    if(!originalMaterials.has(material))originalMaterials.set(material,{color:Array.from(material.pbrMetallicRoughness.baseColorFactor),alphaMode:material.getAlphaMode()});
    const original=originalMaterials.get(material),show=kind==='coverage'?!visible:visible;
    material.setAlphaMode(show?original.alphaMode:'BLEND');
    material.pbrMetallicRoughness.setBaseColorFactor(show?original.color.slice():[...original.color.slice(0,3),0]);changed=true;
  }
  return changed;
}

export const STUDIO_SOURCE=Object.freeze({
  package:'r255-push-up-v2',path:'../motion/data/r255-exercise-dance-v2/push_up/motion.glb',bytes:2507792,
  sha256:'169c689ecd0ba5ea9f03a59bf32373a1242095a689921fb77423f0eb2ef50ad2',
  actor:Object.freeze({id:'actor-a',sex_variant:'female',stature_m:1.8499999999999999,morphology_label:'female185flat',footwear:'barefoot',source_bind_sha256:'5f67bccd498851bc4db640b7ae3fdb5c3c68cfaee38ba245ec4584fea7fec89d'})
});
const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');

export async function loadStudioSource(){
  const response=await fetch(new URL(STUDIO_SOURCE.path,import.meta.url));
  if(!response.ok)throw Error('The verified preview body is unavailable.');
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength!==STUDIO_SOURCE.bytes||await digest(bytes)!==STUDIO_SOURCE.sha256)throw Error('The preview body does not match its pinned source.');
  return new MotionModel(bytes);
}

export function makeStudioRestPose(model){
  if(!model.parametricReceipt)throw Error('Apply a body design before creating its neutral Studio preview.');
  const root=model.skins[0].joints[0];
  const excluded=model.meshes.filter(mesh=>mesh.skin!==0).map(mesh=>({node:mesh.node,name:model.doc.nodes[mesh.node].name||String(mesh.node)}));
  model.meshes=model.meshes.filter(mesh=>mesh.skin===0);
  model.animations=[{name:'body_shape_rest',duration:0,tracks:[{node:root,path:'translation',times:new Float32Array([0]),values:new Float32Array(model.rest[root].translation),width:3,interpolation:'STEP'}]}];
  model.parametricReceipt.studio_preview={schema:'oneirifact.body-shape-preview/v1',pose:'SOURCE_NEUTRAL_WITH_DESIGN_SPINE_POSTURE',animation:'body_shape_rest',duration_s:0,original_source_activity:'REPLACED_IN_DERIVED_PREVIEW_ONLY',excluded_source_scene_meshes:excluded};
  model.pose('body_shape_rest',0);return model;
}

/** Model-viewer receives an exact full-weight neutral snapshot. The canonical
 * source rig remains separate for downloads and transfer. This avoids relying
 * on a display loader to consume the source's three skin-influence sets.
 * The second body primitive contains only the complementary source triangles;
 * toggling its material reveals the full body without a reload or camera reset. */
export function createStudioViewerModel(model,binding){
  if(model.meshes.length!==1||model.meshes[0].count!==13380)throw Error('The Studio preview requires one complete source body.');
  const dressed=withWardrobeForExport(model,binding,{visible:true}),source=model.meshes[0];
  const bodyIndex=dressed.meshes.findIndex(mesh=>mesh.position===source.position);
  if(bodyIndex<0)throw Error('The wardrobe binding removed the source body.');
  const body=dressed.meshes[bodyIndex],visible=body.displayIndices||body.indices,covered=[];
  let next=0;
  for(let t=0;t<source.indices.length;t+=3){
    if(next<visible.length&&source.indices[t]===visible[next]&&source.indices[t+1]===visible[next+1]&&source.indices[t+2]===visible[next+2])next+=3;
    else covered.push(source.indices[t],source.indices[t+1],source.indices[t+2]);
  }
  if(next!==visible.length)throw Error('The wardrobe body mask must preserve source triangle order.');
  const positions=MotionModel.prototype.vertices.call(dressed,bodyIndex),normals=model.normals(positions,source.indices);
  const staticPart=(part,position,index,role)=>({...part,node:0,skin:undefined,position,indices:index,
    displayIndices:undefined,joints:[],weights:[],weightSets:0,normals:role.startsWith('STUDIO_BODY')?normals:model.normals(position,part.indices),
    exportExtras:{...(part.exportExtras||{}),studio_preview_role:role}});
  const parts=[staticPart(body,positions,new Uint32Array(visible),'STUDIO_BODY_DISPLAY')],roles={garments:[],coverage:[]};
  if(covered.length){roles.coverage.push(parts.length);parts.push(staticPart(source,positions,new Uint32Array(covered),'STUDIO_BODY_COVERAGE_REVEAL'));}
  for(let i=0;i<dressed.meshes.length;i++){
    if(i===bodyIndex||dressed.meshes[i].displayHidden)continue;
    const part=dressed.meshes[i];roles.garments.push(parts.length);
    parts.push(staticPart(part,MotionModel.prototype.vertices.call(dressed,i),new Uint32Array(part.displayIndices||part.indices),'STUDIO_GARMENT_DISPLAY'));
  }
  const receipt={schema:'oneirifact.body-shape-viewer/v1',geometry:'FULL_SOURCE_WEIGHT_NEUTRAL_SNAPSHOT',source_vertices:source.count,source_triangles:source.indices.length/3,
    visible_body_triangles:visible.length/3,covered_body_triangles:covered.length/3,coverage:'DISJOINT_SOURCE_TRIANGLE_PARTITION',canonical_rig:'RETAINED_SEPARATELY_FOR_EXPORT',material_roles:roles};
  return {model:{doc:{asset:{version:'2.0'},scene:0,scenes:[{nodes:[0]}],nodes:[{name:'body_shape_neutral_display'}],extras:{...(dressed.doc.extras||{}),oneirifact_studio_preview:receipt}},
    rest:[{translation:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]}],meshes:parts,skins:[],poseOverrides:new Map(),
    animations:[{name:'body_shape_display',duration:0,tracks:[{node:0,path:'translation',times:new Float32Array([0]),values:new Float32Array([0,0,0]),width:3,interpolation:'STEP'}]}]},roles,receipt};
}

export function captureBodyCamera(view){
  if(!view.loaded)return null;
  const orbit=view.getCameraOrbit(),target=view.getCameraTarget(),fov=view.getFieldOfView();
  const camera={orbit:[orbit.theta,orbit.phi,orbit.radius],target:[target.x,target.y,target.z],fov};
  return [...camera.orbit,...camera.target,fov].every(Number.isFinite)?camera:null;
}

export async function restoreBodyCamera(view,camera){
  if(!camera)return;
  // Absolute bounds keep a smaller new body from clamping the retained orbit.
  view.minCameraOrbit='auto auto 0.001m';view.maxCameraOrbit='auto auto 100m';
  view.cameraOrbit=camera.orbit[0]+'rad '+camera.orbit[1]+'rad '+camera.orbit[2]+'m';
  view.cameraTarget=camera.target.map(value=>value+'m').join(' ');
  view.fieldOfView=camera.fov+'deg';
  await view.updateComplete;view.jumpCameraToGoal();
}

/** Fit the actual neutral display vertices. Explicit absolute coordinates avoid
 * the viewer retaining an earlier body's automatic camera-distance basis. */
export function studioFrameCamera(model,width,height,fov=30){
  if(!Number.isFinite(width)||!Number.isFinite(height)||width<=0||height<=0||!Number.isFinite(fov)||fov<=0||fov>=120)throw Error('A finite preview viewport is required.');
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
  for(const mesh of model.meshes)if(!mesh.displayHidden)for(let i=0;i<mesh.position.length;i++){const axis=i%3,value=mesh.position[i];if(!Number.isFinite(value))throw Error('Non-finite preview bounds.');lo[axis]=Math.min(lo[axis],value);hi[axis]=Math.max(hi[axis],value);}
  if(!lo.every(Number.isFinite)||!hi.every(Number.isFinite))throw Error('The preview has no finite body bounds.');
  const target=lo.map((value,i)=>(value+hi[i])/2),half=lo.map((value,i)=>(hi[i]-value)/2),tangent=Math.tan(fov*Math.PI/360);
  const radius=(Math.max(half[1]/tangent,half[0]/(tangent*width/height))+half[2])*1.08;
  return {orbit:[0,Math.PI/2,Math.max(radius,.01)],target,fov};
}

function readVisibility(storage){try{return storage.getItem(CLOTHING_VISIBILITY_KEY)!=='false';}catch{return true;}}
function writeVisibility(storage,visible){try{storage.setItem(CLOTHING_VISIBILITY_KEY,String(visible));}catch{}}

// Only the latest successful build of the current draft may be exported.
export function createExportState(){
  let draft=0,applied=null,generation=0,building=false,failed=false;
  function snapshot(){
    const code=building?'BUILD_PENDING':failed?'BUILD_FAILED':applied!==draft?'UNAPPLIED_CHANGES':'READY';
    return {draft,applied,code,canExport:code==='READY'};
  }
  return Object.freeze({
    snapshot,
    edit(){draft++;failed=false;},
    begin(){building=true;failed=false;return {draft,generation:++generation};},
    finish(ticket,ok){
      if(ticket.generation!==generation)return false;
      building=false;failed=!ok;
      if(ok)applied=ticket.draft;
      return true;
    },
    requireApplied(){
      const state=snapshot();
      if(!state.canExport)throw Object.assign(Error('Apply the current design before exporting GLB.'),state);
    }
  });
}

export function initializeBodyShapeStudio({document:doc=globalThis.document,storage=globalThis.localStorage}={}){
  const $=id=>doc.getElementById(id),view=$('view');
  if(!view||!$('fields'))throw Error('Body Shape Studio controls are unavailable.');
  if(view.dataset.bodyShapeController==='ready')throw Error('Body Shape Studio is already initialized.');
  view.dataset.bodyShapeController='ready';
  // The viewer's default wiggle prompt changes the inspection orbit after
  // three idle seconds. Keep the drag hint without moving the model.
  view.setAttribute('interaction-prompt-style','basic');
  let design=preset(),basis,adultData,sourceModel,lifeBasis,lifeFailure,previousURL,pendingCamera=null,currentPreview=null;
  let clothingVisible=readVisibility(storage),wardrobeStyle='everyday',currentModel=null,currentBinding=null,displayedDesign=null,loadGeneration=0;
  const fields=[...Object.entries(bounds).map(([key,[min,max]])=>({key,min,max,regional:false})),...keys.map(key=>({key,min:0,max:1,regional:true}))];
  const element=(name,properties={})=>Object.assign(doc.createElement(name),properties);
  const option=(label,value,disabled=false)=>element('option',{textContent:label,value,disabled});
  const status=(text,state='dirty')=>{$('status').dataset.state=state;$('status').textContent=text;};
  const exportsState=createExportState();
  function refreshExport(){
    const {canExport}=exportsState.snapshot();
    saveGLB.disabled=!canExport;
    $('save').textContent=canExport?'Save design JSON':'Save draft JSON';
  }
  function dirty(){
    exportsState.edit();refreshExport();
    status('Unapplied changes. Apply to update the preview and enable GLB export.');
  }
  function exportModel(){
    exportsState.requireApplied();
    return serializeMotionGLB(withWardrobeForExport(currentModel,currentBinding,{visible:clothingVisible}));
  }
  function labeled(parent,label,control){const item=element('label',{htmlFor:control.id,textContent:label});parent.append(item,control);return control;}
  function options(control,values,selected){control.replaceChildren(...values.map(value=>option(value,value)));control.value=selected;}
  function download(bytes,type,name){const url=URL.createObjectURL(new Blob([bytes],{type})),link=element('a',{href:url,download:name});link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}

  for(const field of fields){
    const {key,min,max,regional}=field,label=element('label',{htmlFor:key,textContent:labels[key]||key.replaceAll('_',' ')}),output=element('output',{id:key+'-out'});
    const input=element('input',{type:'range',id:key,min,max,step:key==='age_years'||key==='spine_flexion_deg'?1:.01});
    label.append(output);$('fields').append(label,input);
    input.addEventListener('input',()=>{
      (regional?design.shape.regional:design.shape.common)[key]=Number(input.value);
      dirty();output.textContent=input.value;
      if(key==='age_years')syncLife();
    });
  }

  const lifeSection=element('fieldset',{id:'body-life-controls'});
  lifeSection.append(element('legend',{textContent:'Life stage and characteristics'}));
  const stage=labeled(lifeSection,'Body life-stage preset',element('select',{id:'body-life-stage',disabled:true}));
  stage.append(option('Original adult design (25–90 years)','adult_source'),...LIFE_STAGES.map(item=>option(item.label+(item.sourceSupported===false?' — source not available':''),item.id,item.sourceSupported===false)));
  const chronological=labeled(lifeSection,'Chronological age (optional, years)',element('input',{type:'number',id:'body-chronological-age',min:0,max:130,step:'any',placeholder:'Unspecified',disabled:true}));
  const functional=labeled(lifeSection,'Functional capability (annotation)',element('select',{id:'body-functional-capability',disabled:true}));
  functional.append(...FUNCTIONAL_CAPABILITIES.map(value=>option(value.replaceAll('_',' '),value)));
  const lifeNote=element('p',{id:'body-life-status',className:'human-description'});lifeNote.setAttribute('role','status');lifeSection.append(lifeNote);
  $('fields').before(lifeSection);

  const clothingSection=element('fieldset',{id:'body-clothing-controls'});
  clothingSection.append(element('legend',{textContent:'Clothing layer'}));
  const visibility=element('input',{type:'checkbox',id:'body-clothing-visible',checked:clothingVisible}),visibilityLabel=element('label',{textContent:' Show clothing and footwear'});
  visibilityLabel.prepend(visibility);clothingSection.append(visibilityLabel);
  const style=labeled(clothingSection,'Clothing style',element('select',{id:'body-wardrobe-style'}));
  style.append(option('Everyday','everyday'),option('Sport','sport'),option('Swimwear','swim'));
  const clothingNote=element('p',{id:'body-clothing-status',className:'human-description'});clothingNote.setAttribute('role','status');clothingSection.append(clothingNote);
  const frame=element('button',{type:'button',id:'body-frame-model',textContent:'Frame model',disabled:true});clothingSection.append(frame);
  $('view').after(clothingSection);
  const saveGLB=element('button',{type:'button',id:'body-save-glb',textContent:'Save visible model (.glb)',disabled:true});$('save').after(saveGLB);

  function syncLife(){
    const isNative=nativeDesign(design),profile=design.life_profile;
    stage.value=isNative?lifeStageForAge(design.shape.common.age_years).id:'adult_source';
    chronological.value=profile?.chronological_age_years??'';functional.value=profile?.functional_capability||'unspecified';
    stage.disabled=chronological.disabled=functional.disabled=!lifeBasis;
    if(lifeFailure){lifeNote.textContent='Additional life-stage shapes are unavailable: '+lifeFailure+'. The original adult design remains available.';return;}
    lifeNote.textContent=isNative?
      'Source body targets support modeling ages 1–90. Chronological age and functional capability are independent annotations; they do not assign ability or change the motion. Shapes below one year, prenatal shapes and pediatric internal anatomy are not available. Modeling age is an approximate design parameter, not a growth or puberty measurement.':
      (lifeBasis?'Choose a life-stage preset to use the one-year, child, adult and older-adult source body targets. Stature remains independently editable.':'Loading additional source life stages…');
  }

  function sync(){
    $('mode').value=design.mode;options($('gender'),design.mode==='binary'?['man','woman']:['man','woman','nonbinary','unspecified'],design.gender);
    options($('presentation'),design.mode==='binary'?['masculine','feminine']:['masculine','feminine','blended'],design.presentation);
    $('anatomy').value=design.shape.anatomical_configuration;$('linked').checked=design.linked;$('blend').hidden=design.mode!=='advanced';$('mix').value=design.shape.appearance_mix;
    const commonBounds=nativeDesign(design)?LIFE_STAGE_BOUNDS:bounds;
    for(const {key,regional} of fields){
      const input=$(key),value=(regional?design.shape.regional:design.shape.common)[key];
      if(!regional){input.min=commonBounds[key][0];input.max=commonBounds[key][1];}
      input.step=key==='age_years'?(nativeDesign(design)?0.1:1):key==='spine_flexion_deg'?1:key==='height_m'&&nativeDesign(design)?0.001:0.01;
      input.value=value;$(key+'-out').textContent=Number(value.toFixed(5));
    }
    syncLife();
  }

  function edit(patch){try{design=transition(design,patch);dirty();sync();}catch(error){sync();status(error.message+'. Choose an explicit supported gender and presentation before changing modes.','held');}}
  for(const id of ['mode','gender','presentation'])$(id).addEventListener('change',()=>edit({[id]:$(id).value}));
  $('linked').addEventListener('change',()=>edit({linked:$('linked').checked}));$('anatomy').addEventListener('change',()=>edit({anatomy:$('anatomy').value}));$('mix').addEventListener('input',()=>edit({mix:Number($('mix').value)}));

  function sourceDesign(options,base=design){if(!lifeBasis)throw Error(lifeFailure||'Life-stage source is still loading.');return parseHumanDesign(createLifeStageDesign(base,options,{adultData,lifeBasis}));}
  stage.addEventListener('change',()=>{
    try{design=stage.value==='adult_source'?preset(design.presentation==='masculine'?'male':'female'):sourceDesign({stage:stage.value});dirty();sync();}
    catch(error){sync();status(error.message,'held');}
  });
  chronological.addEventListener('change',()=>{
    try{if(!chronological.checkValidity())throw Error('Chronological age must be from 0 to 130, or left unspecified.');design=sourceDesign({chronologicalAgeYears:chronological.value===''?null:Number(chronological.value),heightM:design.shape.common.height_m});dirty();sync();}
    catch(error){sync();status(error.message,'held');}
  });
  functional.addEventListener('change',()=>{try{design=sourceDesign({functionalCapability:functional.value,heightM:design.shape.common.height_m});dirty();sync();}catch(error){sync();status(error.message,'held');}});

  for(const sex of ['male','female'])$(sex).addEventListener('click',()=>{
    try{const previous=design,next=preset(sex);design=nativeDesign(previous)?sourceDesign({morphologyAgeYears:previous.shape.common.age_years,chronologicalAgeYears:previous.life_profile.chronological_age_years,functionalCapability:previous.life_profile.functional_capability},next):next;dirty();sync();if(basis)update();}
    catch(error){status(error.message,'held');}
  });

  function updateClothingNote(){
    const actor=currentBinding?.receipt?.actors[0],label=actor?.label;
    const sourceNote=actor?.provider==='PINNED_SOURCE_MHCLO'?' Source garments are mapped to this body.':'';
    clothingNote.textContent=(label?label+'. ':'')+(clothingVisible?'Clothing is visible. Hide it to inspect the complete body.':'Clothing is hidden. Body geometry, posture and camera are unchanged.')+sourceNote+' These fitted surfaces do not simulate cloth drape or pressure.';
    const credits=new Map((actor?.fit?.source_garments||[]).filter(item=>item.license==='CC-BY-4.0'||item.license==='CC BY 4.0').map(item=>[item.source_id,item]));
    for(const item of credits.values())clothingNote.append(' ',element('a',{href:item.source_page,textContent:item.author+' · '+item.license}));
  }
  function setClothingVisible(visible,{remember=true}={}){
    if(typeof visible!=='boolean')throw Error('Clothing visibility must be explicit.');
    clothingVisible=visible;visibility.checked=visible;setBodyClothingVisible(view,visible);if(remember)writeVisibility(storage,visible);updateClothingNote();return visible;
  }
  visibility.addEventListener('change',()=>setClothingVisible(visibility.checked));
  style.addEventListener('change',()=>{const clean=exportsState.snapshot().canExport;wardrobeStyle=style.value;dirty();if(clean)update();});
  frame.addEventListener('click',async()=>{try{if(!currentPreview)return;pendingCamera=null;await restoreBodyCamera(view,studioFrameCamera(currentPreview.model,view.clientWidth,view.clientHeight,view.getFieldOfView()));}catch(error){status(error.message,'held');}});

  async function update(){
    const generation=++loadGeneration,ticket=exportsState.begin();refreshExport();
    try{
      if(!basis||!sourceModel)throw Error('Body source is still loading.');
      const evaluatedDesign=parseHumanDesign(design),requestedStyle=wardrobeStyle,camera=captureBodyCamera(view)||pendingCamera;
      status('Updating exterior…','loading');saveGLB.disabled=true;
      const result=await retargetMotionModel(sourceModel,evaluatedDesign,{basis,lifeBasis,preservePoseOverrides:false});
      if(generation!==loadGeneration)return false;
      const model=makeStudioRestPose(result.model);
      model.doc.extras={...(model.doc.extras||{}),oneirifact_human_design:clone(evaluatedDesign)};
      const binding=await buildWardrobeBinding(model,[{skinIndex:0,design:evaluatedDesign,actor:STUDIO_SOURCE.actor,presentation:evaluatedDesign.presentation,ageYears:evaluatedDesign.shape.common.age_years}],{activity:'standing',style:requestedStyle,basis,lifeBasis});
      if(generation!==loadGeneration)return false;
      const preview=createStudioViewerModel(model,binding),bytes=serializeMotionGLB(preview.model),url=URL.createObjectURL(new Blob([bytes],{type:'model/gltf-binary'}));
      currentModel=model;currentBinding=binding;displayedDesign=evaluatedDesign;pendingCamera=camera;currentPreview={...preview,generation,url};
      view.src=url;if(previousURL)URL.revokeObjectURL(previousURL);previousURL=url;
      exportsState.finish(ticket,true);
      $('save').disabled=false;refreshExport();frame.disabled=false;updateClothingNote();return true;
    }catch(error){if(generation===loadGeneration){exportsState.finish(ticket,false);refreshExport();status(error.message+' Apply again before exporting GLB.','error');}return false;}
  }
  view.addEventListener('load',async()=>{
    const preview=currentPreview;if(!preview||view.src!==preview.url)return;
    previewMaterialRoles.set(view,preview.roles);setBodyClothingVisible(view,clothingVisible);await restoreBodyCamera(view,pendingCamera);if(preview.generation!==loadGeneration)return;
    pendingCamera=null;view.alt='Human exterior body design with optional clothing layer';
    if(exportsState.snapshot().canExport)status('Exterior applied. Internal anatomy is not generated.','loaded');else status('Apply pending changes before exporting GLB.');
  });
  view.addEventListener('error',()=>status('3D display unavailable.','error'));
  $('apply').addEventListener('click',update);
  $('save').addEventListener('click',()=>{try{download(JSON.stringify(parseHumanDesign(design),null,2)+'\n','application/json','shared-human-design.json');}catch(error){status(error.message,'held');}});
  saveGLB.addEventListener('click',()=>{try{download(exportModel(),'model/gltf-binary','human-body-design.glb');}catch(error){status(error.message,'held');}});
  let selection=0;
  $('load').addEventListener('change',async()=>{
    // Even an invalid newer selection supersedes an outstanding read.
    const request=++selection, draft=exportsState.snapshot().draft;
    const current=()=>request===selection && draft===exportsState.snapshot().draft;
    let next;
    try{
      const file=$('load').files[0];
      if(!file||file.size>65536)throw Error('Design file must be at most 64 KiB.');
      const text=await file.text();
      if(!current())return;
      next=parseHumanDesign(text);
    }catch(error){
      if(current())status(error.message,'held');
      return;
    }
    design=next;
    try{dirty();sync();}catch(error){status(error.message,'held');}
  });

  sync();updateClothingNote();
  const ready=(async()=>{
    try{
      const [pairs,original]=await Promise.all([Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>{const response=await fetch(new URL('../morph/data/'+name,import.meta.url));if(!response.ok)throw Error('The shared human basis could not be loaded.');return [name,await response.arrayBuffer()];})),loadStudioSource()]);
      const files=Object.fromEntries(pairs);basis=await decodeParametricBasis(files);adultData=new Float32Array(files['basis.bin']);sourceModel=original;
      try{lifeBasis=await loadLifeStageBasis();}catch(error){lifeFailure=error.message;}syncLife();
      $('apply').disabled=false;return await update();
    }catch(error){status(error.message,'error');return false;}
  })();
  const api=Object.freeze({ready,getDesign:()=>parseHumanDesign(design),getDisplayedDesign:()=>displayedDesign&&clone(displayedDesign),
    setDesign(input,{apply=false}={}){design=parseHumanDesign(input);dirty();sync();return apply?update():true;},
    apply:update,setClothingVisible,getClothingVisible:()=>clothingVisible,
    exportModel,getExportState:exportsState.snapshot,
    getWardrobeReceipt:()=>currentBinding&&clone(currentBinding.receipt),getPreviewReceipt:()=>currentPreview&&clone(currentPreview.receipt),
    getSourceStatus:()=>({adult:!!basis,sourceBody:!!sourceModel,lifeStages:!!lifeBasis,lifeStageError:lifeFailure||null})});
  return api;
}

if(typeof document!=='undefined'&&document.getElementById('view')&&document.getElementById('fields'))window.bodyShapeStudio=initializeBodyShapeStudio();
