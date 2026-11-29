/* Source-owned Body Shape Studio controller. The restored adult release is
 * immutable; this controller adds source life stages and a removable apparel
 * layer while retaining the original adult controls and design format. */
import {keys,bounds,preset,transition,parseHumanDesign,decodeParametricBasis,evaluateHumanShape,serializeMotionGLB} from './parametric-human.js';
import {LIFE_STAGES,LIFE_STAGE_BOUNDS,FUNCTIONAL_CAPABILITIES,lifeStageForAge,loadLifeStageBasis,createLifeStageDesign} from './life-stages.js';
import {createStaticWardrobeModel,withWardrobeForExport} from './wardrobe.js';

export const CLOTHING_VISIBILITY_KEY='oneirifact-clothing-visible';
const nativeDesign=design=>design.schema==='oneirifact.shared-human-design/v2'&&design.shape.schema==='oneirifact.shared-human-morphology/v2';
const clone=value=>JSON.parse(JSON.stringify(value));
const originalMaterials=new WeakMap();
const labels={age_years:'Morphology age (years)',height_m:'Stature (m)',muscularity:'Muscularity',mass_morph:'Mass shape',torso_depth:'Torso depth',torso_width:'Torso width',torso_length:'Torso length',torso_vshape:'Torso taper',spine_flexion_deg:'Spine posture (degrees)'};

/** Material zero is the complete body. Each subsequent material belongs to a
 * separately exported garment. This operation does not replace the GLB, alter
 * positions, or touch the camera. Restore the original color and alpha mode. */
export function setBodyClothingVisible(view,visible){
  if(typeof visible!=='boolean')throw Error('Clothing visibility must be explicit.');
  const materials=view.model?.materials||[];
  for(const material of materials.slice(1)){
    if(!originalMaterials.has(material))originalMaterials.set(material,{color:Array.from(material.pbrMetallicRoughness.baseColorFactor),alphaMode:material.getAlphaMode()});
    const original=originalMaterials.get(material);
    material.setAlphaMode(visible?original.alphaMode:'BLEND');
    material.pbrMetallicRoughness.setBaseColorFactor(visible?original.color.slice():[...original.color.slice(0,3),0]);
  }
  return materials.length>1;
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

function readVisibility(storage){try{return storage.getItem(CLOTHING_VISIBILITY_KEY)!=='false';}catch{return true;}}
function writeVisibility(storage,visible){try{storage.setItem(CLOTHING_VISIBILITY_KEY,String(visible));}catch{}}

export function initializeBodyShapeStudio({document:doc=globalThis.document,storage=globalThis.localStorage}={}){
  const $=id=>doc.getElementById(id),view=$('view');
  if(!view||!$('fields'))throw Error('Body Shape Studio controls are unavailable.');
  if(view.dataset.bodyShapeController==='ready')throw Error('Body Shape Studio is already initialized.');
  view.dataset.bodyShapeController='ready';
  let design=preset(),basis,adultData,faces,rig,lifeBasis,lifeFailure,previousURL,pendingCamera=null;
  let clothingVisible=readVisibility(storage),wardrobeStyle='everyday',currentModel=null,currentBinding=null,displayedDesign=null,loadGeneration=0;
  const fields=[...Object.entries(bounds).map(([key,[min,max]])=>({key,min,max,regional:false})),...keys.map(key=>({key,min:0,max:1,regional:true}))];
  const element=(name,properties={})=>Object.assign(doc.createElement(name),properties);
  const option=(label,value,disabled=false)=>element('option',{textContent:label,value,disabled});
  const status=(text,state='dirty')=>{$('status').dataset.state=state;$('status').textContent=text;};
  const dirty=()=>status('Parameters changed; apply to update exterior geometry.');
  function labeled(parent,label,control){const item=element('label',{htmlFor:control.id,textContent:label});parent.append(item,control);return control;}
  function options(control,values,selected){control.replaceChildren(...values.map(value=>option(value,value)));control.value=selected;}
  function download(bytes,type,name){const url=URL.createObjectURL(new Blob([bytes],{type})),link=element('a',{href:url,download:name});link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}

  for(const field of fields){
    const {key,min,max,regional}=field,label=element('label',{htmlFor:key,textContent:labels[key]||key.replaceAll('_',' ')}),output=element('output',{id:key+'-out'});
    const input=element('input',{type:'range',id:key,min,max,step:key==='age_years'||key==='spine_flexion_deg'?1:.01});
    label.append(output);$('fields').append(label,input);
    input.addEventListener('input',()=>{
      (regional?design.shape.regional:design.shape.common)[key]=Number(input.value);output.textContent=input.value;
      if(key==='age_years')syncLife();dirty();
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

  function edit(patch){try{design=transition(design,patch);sync();dirty();}catch(error){sync();status(error.message+'. Choose an explicit supported gender and presentation before changing modes.','held');}}
  for(const id of ['mode','gender','presentation'])$(id).addEventListener('change',()=>edit({[id]:$(id).value}));
  $('linked').addEventListener('change',()=>edit({linked:$('linked').checked}));$('anatomy').addEventListener('change',()=>edit({anatomy:$('anatomy').value}));$('mix').addEventListener('input',()=>edit({mix:Number($('mix').value)}));

  function sourceDesign(options,base=design){if(!lifeBasis)throw Error(lifeFailure||'Life-stage source is still loading.');return parseHumanDesign(createLifeStageDesign(base,options,{adultData,lifeBasis}));}
  stage.addEventListener('change',()=>{
    try{design=stage.value==='adult_source'?preset(design.presentation==='masculine'?'male':'female'):sourceDesign({stage:stage.value});sync();dirty();}
    catch(error){sync();status(error.message,'held');}
  });
  chronological.addEventListener('change',()=>{
    try{if(!chronological.checkValidity())throw Error('Chronological age must be from 0 to 130, or left unspecified.');design=sourceDesign({chronologicalAgeYears:chronological.value===''?null:Number(chronological.value),heightM:design.shape.common.height_m});sync();dirty();}
    catch(error){sync();status(error.message,'held');}
  });
  functional.addEventListener('change',()=>{try{design=sourceDesign({functionalCapability:functional.value,heightM:design.shape.common.height_m});sync();dirty();}catch(error){sync();status(error.message,'held');}});

  for(const sex of ['male','female'])$(sex).addEventListener('click',()=>{
    try{const previous=design,next=preset(sex);design=nativeDesign(previous)?sourceDesign({morphologyAgeYears:previous.shape.common.age_years,chronologicalAgeYears:previous.life_profile.chronological_age_years,functionalCapability:previous.life_profile.functional_capability},next):next;sync();if(basis)update();}
    catch(error){status(error.message,'held');}
  });

  function updateClothingNote(){
    const label=currentBinding?.receipt?.actors[0]?.label;
    clothingNote.textContent=(label?label+'. ':'')+(clothingVisible?'Clothing is visible. Hide it to inspect the complete body.':'Clothing is hidden. Body geometry, posture and camera are unchanged.')+' These fitted surfaces do not simulate cloth drape or pressure.';
  }
  function setClothingVisible(visible,{remember=true}={}){
    if(typeof visible!=='boolean')throw Error('Clothing visibility must be explicit.');
    clothingVisible=visible;visibility.checked=visible;setBodyClothingVisible(view,visible);if(remember)writeVisibility(storage,visible);updateClothingNote();return visible;
  }
  visibility.addEventListener('change',()=>setClothingVisible(visibility.checked));
  style.addEventListener('change',()=>{wardrobeStyle=style.value;if(basis)update();});
  frame.addEventListener('click',async()=>{pendingCamera=null;view.cameraTarget='auto auto auto';view.cameraOrbit='auto auto auto';await view.updateComplete;view.jumpCameraToGoal();});

  function update(){
    try{
      if(!basis)throw Error('Body source is still loading.');
      const evaluatedDesign=parseHumanDesign(design),shape=evaluateHumanShape(evaluatedDesign,basis,{lifeBasis});
      const built=createStaticWardrobeModel(shape.visible,faces,rig,{presentation:evaluatedDesign.presentation,ageYears:evaluatedDesign.life_profile?.chronological_age_years??evaluatedDesign.shape.common.age_years,style:wardrobeStyle});
      built.model.doc.extras={oneirifact_human_design:clone(evaluatedDesign)};const bytes=serializeMotionGLB(withWardrobeForExport(built.model,built.binding,{visible:true}));
      const camera=captureBodyCamera(view)||pendingCamera,url=URL.createObjectURL(new Blob([bytes],{type:'model/gltf-binary'}));
      currentModel=built.model;currentBinding=built.binding;displayedDesign=evaluatedDesign;pendingCamera=camera;loadGeneration++;
      status('Updating exterior…','loading');view.src=url;if(previousURL)URL.revokeObjectURL(previousURL);previousURL=url;
      $('save').disabled=false;saveGLB.disabled=false;frame.disabled=false;updateClothingNote();return true;
    }catch(error){status(error.message,'error');return false;}
  }
  view.addEventListener('load',async()=>{
    const generation=loadGeneration;setBodyClothingVisible(view,clothingVisible);await restoreBodyCamera(view,pendingCamera);if(generation!==loadGeneration)return;
    pendingCamera=null;view.alt='Human exterior body design with optional clothing layer';
    status('Generated exterior geometry; internal anatomy not generated. Clothing can be hidden for morphology inspection.','loaded');
  });
  view.addEventListener('error',()=>status('3D display unavailable.','error'));
  $('apply').addEventListener('click',update);
  $('save').addEventListener('click',()=>{try{download(JSON.stringify(parseHumanDesign(design),null,2)+'\n','application/json','shared-human-design.json');}catch(error){status(error.message,'held');}});
  saveGLB.addEventListener('click',()=>{try{if(!currentModel)throw Error('Apply a body design before exporting.');download(serializeMotionGLB(withWardrobeForExport(currentModel,currentBinding,{visible:clothingVisible})),'model/gltf-binary','human-body-design.glb');}catch(error){status(error.message,'held');}});
  $('load').addEventListener('change',async()=>{try{const file=$('load').files[0];if(!file||file.size>65536)throw Error('Design file must be at most 64 KiB.');design=parseHumanDesign(await file.text());sync();dirty();}catch(error){status(error.message,'held');}});

  sync();updateClothingNote();
  const ready=(async()=>{
    try{
      const pairs=await Promise.all(['basis.bin','faces.bin','rig.json'].map(async name=>{const response=await fetch(new URL('../morph/data/'+name,import.meta.url));if(!response.ok)throw Error('The shared human basis could not be loaded.');return [name,await response.arrayBuffer()];}));
      const files=Object.fromEntries(pairs);basis=await decodeParametricBasis(files);adultData=new Float32Array(files['basis.bin']);faces=new Uint32Array(files['faces.bin']);rig=JSON.parse(new TextDecoder().decode(files['rig.json']));
      $('apply').disabled=false;update();
    }catch(error){status(error.message,'error');return false;}
    try{lifeBasis=await loadLifeStageBasis();}catch(error){lifeFailure=error.message;}syncLife();return true;
  })();
  const api=Object.freeze({ready,getDesign:()=>parseHumanDesign(design),getDisplayedDesign:()=>displayedDesign&&clone(displayedDesign),
    setDesign(input,{apply=false}={}){design=parseHumanDesign(input);sync();dirty();return apply?update():true;},
    apply:update,setClothingVisible,getClothingVisible:()=>clothingVisible,
    exportModel(){if(!currentModel)throw Error('Apply a body design before exporting.');return serializeMotionGLB(withWardrobeForExport(currentModel,currentBinding,{visible:clothingVisible}));},
    getSourceStatus:()=>({adult:!!basis,lifeStages:!!lifeBasis,lifeStageError:lifeFailure||null})});
  return api;
}

if(typeof document!=='undefined'&&document.getElementById('view')&&document.getElementById('fields'))window.bodyShapeStudio=initializeBodyShapeStudio();
