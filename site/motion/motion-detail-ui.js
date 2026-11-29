/* Explicit source-joint masks and source-part appearance controls. */
const $=id=>document.getElementById(id);
const validActor=(state,index)=>{if(!Number.isInteger(index)||index<0||index>=(state.selected?.actors?.length||0))throw Error('Choose a valid source actor.');};
export function actorSkin(state,actorIndex){
  validActor(state,actorIndex);
  const actor=state.selected.actors[actorIndex],model=state.renderer.model;
  const ids=[...new Set(model.meshes.filter(m=>m.skin!==undefined&&(state.selected.actors.length===1||model.doc.nodes[m.node].name.startsWith(actor.id+'__'))).map(m=>m.skin))];
  if(ids.length!==1)throw Error('The selected actor has no unambiguous source rig.');return ids[0];
}
export function createDetailUI({state,load3d}){
  let settings={},colors={},receiptURL=null;
  const api=()=>import('../human/detail-controls.js');
  const actor=()=>Number($('detail-actor').value||0);
  function note(text,error=false){$('detail-status').textContent=text;$('detail-status').dataset.state=error?'error':'ready'}
  function controls(){const value={leftHand:$('detail-left-hand').value,rightHand:$('detail-right-hand').value};
    for(const side of ['left','right']){if($('detail-'+side+'-fingers-enable').checked)value[side+'FingerCurl']=[...$('detail-'+side+'-fingers').querySelectorAll('input')].map(x=>Number(x.value));if($('detail-'+side+'-toes-enable').checked)value[side+'ToeCurlDeg']=Number($('detail-'+side+'-toes').value)}
    if($('detail-jaw-enable').checked)value.jawOpenDeg=Number($('detail-jaw').value);
    value.expression=$('detail-expression').value;value.expressionStrength=Number($('detail-expression-strength').value);
    for(const side of ['left','right']){if($('detail-'+side+'-blink-enable').checked)value[side+'Blink']=Number($('detail-'+side+'-blink').value);if($('detail-'+side+'-brow-enable').checked)value[side+'BrowRaise']=Number($('detail-'+side+'-brow').value);if($('detail-'+side+'-gaze-enable').checked){value[side+'EyeYawDeg']=Number($('detail-'+side+'-gaze-yaw').value);value[side+'EyePitchDeg']=Number($('detail-'+side+'-gaze-pitch').value)}}return value;
  }
  function fill(){const value=settings[actor()]||{};for(const side of ['left','right']){$('detail-'+side+'-hand').value=value[side+'Hand']||'authored';$('detail-'+side+'-fingers-enable').checked=Boolean(value[side+'FingerCurl']);[...$('detail-'+side+'-fingers').querySelectorAll('input')].forEach((e,i)=>e.value=value[side+'FingerCurl']?.[i]??0);$('detail-'+side+'-toes-enable').checked=value[side+'ToeCurlDeg']!==undefined;$('detail-'+side+'-toes').value=value[side+'ToeCurlDeg']??0}
    $('detail-expression').value=value.expression||'authored';$('detail-expression-strength').value=value.expressionStrength??1;for(const side of ['left','right']){$('detail-'+side+'-blink-enable').checked=value[side+'Blink']!==undefined;$('detail-'+side+'-blink').value=value[side+'Blink']??0;$('detail-'+side+'-brow-enable').checked=value[side+'BrowRaise']!==undefined;$('detail-'+side+'-brow').value=value[side+'BrowRaise']??0;$('detail-'+side+'-gaze-enable').checked=value[side+'EyeYawDeg']!==undefined||value[side+'EyePitchDeg']!==undefined;$('detail-'+side+'-gaze-yaw').value=value[side+'EyeYawDeg']??0;$('detail-'+side+'-gaze-pitch').value=value[side+'EyePitchDeg']??0}
    $('detail-jaw-enable').checked=value.jawOpenDeg!==undefined;$('detail-jaw').value=value.jawOpenDeg??0;for(const side of ['L','R'])$('detail-iris-'+side).value=colors[actor()]?.[side]||'source';
  }
  function reset(){settings={};colors={};state.baseAnatomyBinding=null;if(receiptURL)URL.revokeObjectURL(receiptURL);receiptURL=null;$('detail-receipt').hidden=true;$('detail-actor').replaceChildren(...(state.selected?.actors||[]).map((a,i)=>new Option('Actor '+(i+1)+' · source '+a.sex_variant,i)));fill();note('Hand, toe, jaw and source facial poses apply to the interactive rig. Eye gaze and iris colors use the loaded anatomical reference.');$('detail-eye-coverage').textContent='Eye components are checked against each loaded source.'}
  async function applyDetailPose(input=null,index=actor()){
    validActor(state,index);const selected=state.selected;if(!state.renderer)await load3d();if(!state.renderer)throw Error('Load a supported 3D model first.');
    const model=state.renderer.model,token=state.loadToken,lib=await api();if(state.renderer?.model!==model||state.selected!==selected||state.loadToken!==token)throw Error('The selected study changed.');
    const candidate={...settings,[index]:input!==null?structuredClone(input):controls()};
    const results=Object.entries(candidate).map(([i,value])=>lib.compileDetailControls(model,value,{actorIndex:Number(i),skinIndex:actorSkin(state,Number(i))}));
    const merged=lib.mergeDetailOverrides(results),gazeChanged=JSON.stringify(gazeSettings(candidate))!==JSON.stringify(gazeSettings(settings)),prepared=gazeChanged?prepareAnatomyDisplay(lib,candidate,colors,{requireGaze:true}):null;
    const report={...merged.receipt,source_model_sha256:state.selected.assets.model.sha256,capabilities:state.selected.actors.map((_,i)=>lib.detailCapabilities(model,{skinIndex:actorSkin(state,i)}))};
    model.setPoseOverrides(merged.overrides,merged.receipt);state.renderer.upload();if(prepared)attachAnatomyDisplay(prepared);else state.renderer.draw();settings=candidate;
    if(receiptURL)URL.revokeObjectURL(receiptURL);receiptURL=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'}));$('detail-receipt').href=receiptURL;$('detail-receipt').download=state.selected.id+'-detail-controls.json';$('detail-receipt').hidden=false;
    note('Selected facial and detail poses now follow the activity. Eye gaze rotates the available globe components around measured centers. Orbital fit, lid contact and expression realism still need refinement.');document.dispatchEvent(new CustomEvent('oneirifact-detail-changed'));return report;
  }
  async function refreshModel(){if(!state.renderer)return;const lib=await api(),results=Object.entries(settings).map(([i,value])=>lib.compileDetailControls(state.renderer.model,value,{actorIndex:Number(i),skinIndex:actorSkin(state,Number(i))}));const merged=lib.mergeDetailOverrides(results);state.renderer.model.setPoseOverrides(merged.overrides,merged.receipt);state.renderer.upload();state.renderer.draw()}
  async function setIrisColor(index,side,color){
    validActor(state,index);if(!['L','R'].includes(side))throw Error('Choose a left or right iris.');const token=state.loadToken,selected=state.selected,lib=await api();if(token!==state.loadToken||selected!==state.selected)throw Error('The selected study changed.');
    if(color!=='source'&&(typeof color!=='string'||(!Object.hasOwn(lib.IRIS_COLORS,color)&&!/^#[0-9a-fA-F]{6}$/.test(color))))throw Error('Use an iris color preset or #RRGGBB.');
    const candidate={...colors,[index]:{...colors[index]}};if(color==='source')delete candidate[index][side];else candidate[index][side]=color;
    const binding=applyAnatomyColors(lib,candidate);colors=candidate;return binding;
  }
  function gazeSettings(poseSettings){const gaze={};for(const [index,value] of Object.entries(poseSettings).sort((a,b)=>Number(a[0])-Number(b[0]))){const selected=Object.fromEntries(['leftEyeYawDeg','leftEyePitchDeg','rightEyeYawDeg','rightEyePitchDeg'].filter(k=>value[k]!==undefined).map(k=>[k,value[k]]));if(Object.keys(selected).length)gaze[index]=selected}return gaze}
  function prepareAnatomyDisplay(lib,poseSettings,candidateColors,{requireGaze=false}={}){
    const gaze=gazeSettings(poseSettings);
    const base=state.baseAnatomyBinding;if(!base||!state.renderer?.anatomy){if(requireGaze&&Object.keys(gaze).length)throw Error('Load anatomy in motion before applying eye gaze.');return}
    let binding=lib.withAnatomicalGaze(base,gaze);binding=lib.withIrisColors(binding,candidateColors);if($('detail-eye-shells').checked)binding=lib.withEyeDisplayMaterials(binding);return binding;
  }
  function attachAnatomyDisplay(binding){
    const r=state.renderer,visibility=new Map(r.systemVisibility),selection=r.anatomyPartSelection?[...r.anatomyPartSelection]:null,exterior=r.exteriorMode;r.attachAnatomy(binding);r.systemVisibility=visibility;r.anatomyPartSelection=selection===null?null:new Set(selection);r.exteriorMode=exterior;r.draw();document.dispatchEvent(new CustomEvent('oneirifact-anatomy-display-changed'));
  }
  function applyAnatomyColors(lib,candidate){
    const binding=prepareAnatomyDisplay(lib,settings,candidate);if(!binding){note('Load anatomy in motion to inspect and color its eye components.');return}attachAnatomyDisplay(binding);
    const coverage=lib.eyeCoverage(binding);$('detail-eye-coverage').textContent=coverage.map(c=>'Actor '+(c.actorIndex+1)+': '+Object.entries(c.roles).filter(([,s])=>Object.values(s).some(v=>v.status==='SOURCE_GEOMETRY_PRESENT')).map(([role])=>role).join(', ')+'.').join(' ')+' Source components are partial. Per-eye gaze uses the sclera geometry; source facial units move the exterior lids. Orbital fit, lid contact, accommodation and optics remain unqualified.';return binding;
  }
  async function refreshAnatomy(){const token=state.loadToken,lib=await api();if(token!==state.loadToken)return;return applyAnatomyColors(lib,colors)}
  for(const side of ['left','right']){$('detail-'+side+'-fingers').replaceChildren(...['Thumb','Index','Middle','Ring','Little'].map(name=>{const label=document.createElement('label'),span=document.createElement('span'),input=document.createElement('input');span.textContent=name;input.type='range';input.min=0;input.max=1;input.step=.01;input.value=0;input.setAttribute('aria-label',side+' '+name.toLowerCase()+' curl');label.append(span,input);return label}))}
  const safely=work=>Promise.resolve().then(work).catch(e=>note(e.message,true));
  $('detail-frame-face')?.addEventListener('click',()=>safely(async()=>{if(!state.renderer)await load3d();if(!state.renderer||typeof state.renderer.frameFace!=='function')throw Error('Load a supported model before framing its face.');state.renderer.frameFace(actorSkin(state,actor()))}));
  $('detail-actor').addEventListener('change',fill);$('detail-apply').addEventListener('click',()=>safely(()=>applyDetailPose()));
  $('detail-reset').addEventListener('click',()=>safely(async()=>{await applyDetailPose({},actor());fill()}));
  for(const side of ['L','R'])$('detail-iris-'+side).addEventListener('change',()=>safely(()=>setIrisColor(actor(),side,$('detail-iris-'+side).value)));
  $('detail-eye-shells').addEventListener('change',()=>safely(refreshAnatomy));document.addEventListener('oneirifact-anatomy-loaded',()=>safely(refreshAnatomy));
  return {reset,refreshModel,refreshAnatomy,applyDetailPose,setIrisColor};
}
