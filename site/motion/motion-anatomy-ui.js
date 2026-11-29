/* The anatomical overlay shares motion time, never visibility-dependent transforms. */
import {anatomyAgeCompatibility} from '../human/life-stages.js';
import {withWardrobeForExport} from '../human/wardrobe.js';
const $=id=>document.getElementById(id);
const names={skin:'Atlas skin · rigid reference',skeletal:'Skeleton',muscular:'Muscles',connective:'Connective tissue',vascular:'Blood vessels',neural:'Nervous system',lymphatic:'Lymphatic system',reproductive:'Reproductive anatomy',respiratory:'Respiratory system',digestive:'Digestive system',urinary:'Urinary system',endocrine:'Endocrine system',sensory:'Sensory organs',cardiac:'Heart',other:'Other / unclassified'};
export function createAnatomyControls({state,load3d}){
  let generation=0,pending=null,receiptURL=null,taxonomyPromise=null,downloadURL=null,supplementPromise=null,viewRevision=0;
  const referenceCache=new Map();
  const readyText='Bones and compact components retain their shape. Reviewed female vessels, airways and ducts bend with verified shared seams. Filters preserve scale, position and time. Tissue mechanics and anatomical fit remain under review.';
  async function taxonomy(){if(!taxonomyPromise)taxonomyPromise=fetch(new URL('../human/anatomy-taxonomy.json',location.href)).then(r=>{if(!r.ok)throw Error('Anatomical classification unavailable.');return r.json()}).catch(e=>{taxonomyPromise=null;throw e});return taxonomyPromise}
  const message=(text,error=false)=>{$('anatomy-status').textContent=text;$('anatomy-status').dataset.state=error?'error':'ready'};
  function refreshMode(){$('anatomy-controls').hidden=!state.renderer?.anatomy||state.mode!=='3d';$('anatomy-mode-note').hidden=state.mode==='3d'}
  function clearExport(){if(downloadURL){URL.revokeObjectURL(downloadURL);$('anatomy-export-status').textContent='The view changed. Prepare a new file to include the current anatomy and detail poses.'}downloadURL=null;$('anatomy-download').hidden=true;}
  function reset(){generation++;viewRevision++;pending=null;clearExport();if(receiptURL){URL.revokeObjectURL(receiptURL);receiptURL=null}$('anatomy-load').disabled=false;$('anatomy-load').textContent='Inspect anatomy in motion';$('anatomy-systems').replaceChildren();$('anatomy-controls').hidden=true;$('anatomy-report').hidden=true;$('anatomy-coverage').textContent='';message('Optional reference anatomy loads when requested. System filters preserve the complete body frame.');refreshMode()}
  function setAnatomySystem(id,visible){const r=state.renderer;if(!r?.anatomy)throw Error('Load the anatomical reference first.');r.setSystemVisible(id,visible);const box=[...$('anatomy-systems').querySelectorAll('input')].find(x=>x.value===id);if(box)box.checked=Boolean(visible);updateSelection();updateReceipt()}
  function setExteriorMode(mode){if(!state.renderer)throw Error('Load 3D first.');state.renderer.setExteriorMode(mode);$('anatomy-exterior').value=mode;updateReceipt()}
  function updateReceipt(){viewRevision++;clearExport();const r=state.renderer;if(!r?.anatomy)return;const report={schema:'oneirifact.motion-anatomy-view/v1',package:state.selected.id,source_model_sha256:state.selected.assets.model.sha256,actors:state.selected.actors,binding:r.anatomy.receipt,applied_body_designs:state.humanDesigns||{},visible_systems:[...r.systemVisibility].filter(([,v])=>v).map(([k])=>k),selected_structures:r.anatomyPartSelection?[...r.anatomyPartSelection]:null,exterior_mode:r.exteriorMode,wardrobe:{requested_visible:r.wardrobeVisible,effective_visible:r.wardrobeVisible&&r.exteriorMode==='solid'},original_source_bytes:'UNCHANGED',anatomical_fit:'HOLD_KINEMATIC_REFERENCE_BINDING',tissue_physics:'NOT_SIMULATED',detail_controls:r.model.detailReceipt||null};if(receiptURL)URL.revokeObjectURL(receiptURL);receiptURL=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'}));$('anatomy-receipt').href=receiptURL;$('anatomy-receipt').download=state.selected.id+'-anatomy-binding.json'}
  function listParts(){
    const r=state.renderer;if(!r?.anatomy)return;const q=$('anatomy-part-search').value.trim().toLowerCase(),rows=[];
    for(const m of r.anatomy.meshes)for(const p of m.parts){const names=p.names||[p.id],key=m.actorIndex+':'+p.id,label=(state.selected.actors.length>1?'Actor '+(m.actorIndex+1)+' · ':'')+names[0]+' · '+p.id;if(!q||[label,...names].join(' ').toLowerCase().includes(q))rows.push({key,label})}
    $('anatomy-parts').replaceChildren(...rows.slice(0,160).map(r=>new Option(r.label,r.key)));
    $('anatomy-part-count').textContent=rows.length+' matching structures'+(rows.length>160?' · showing the first 160; refine your search.':'.');$('anatomy-part-show').disabled=!rows.length;
  }
  function setAnatomyPartSelection(keys=null){const r=state.renderer;if(!r?.anatomy)throw Error('Load anatomy first.');r.setAnatomyPartSelection(keys);$('anatomy-part-selection').textContent=keys===null?'Showing every structure in the selected systems.':keys.length+' selected structure'+(keys.length===1?'':'s')+' · original body-relative scale and position.';updateReceipt()}
  function updateSelection(){const r=state.renderer;if(!r?.anatomy)return;const visible=[...r.systemVisibility].filter(([,v])=>v).length;$('anatomy-selected').textContent=visible+' of '+r.systemVisibility.size+' available systems shown';message(!visible&&r.exteriorMode==='hidden'?'All anatomical systems and the model exterior are hidden. Select a system or show the exterior to see the body.':((r.anatomy.receipt.actors||[r.anatomy.receipt]).some(a=>a.age_compatibility&&!a.age_compatibility.automaticBindingAllowed)?'Adult atlas comparison only; not pediatric anatomy. ':'')+readyText)}
  function renderControls(){
    const r=state.renderer;
    $('view-label').textContent=r.model.parametricReceipt?'Reference anatomy · customized body':'Reference anatomy · source motion';
    $('anatomy-systems').replaceChildren(...[...r.systemVisibility.keys()].map(id=>{const label=document.createElement('label'),input=document.createElement('input'),span=document.createElement('span');input.type='checkbox';input.value=id;input.checked=r.systemVisibility.get(id);input.dataset.system=id;input.addEventListener('change',()=>setAnatomySystem(id,input.checked));span.textContent=names[id]||id;label.append(input,span);return label}));
    const parts=r.anatomy.meshes.reduce((n,m)=>n+(m.sourceIds?.length||m.parts?.length||0),0),actors=r.anatomy.receipt.actors||[r.anatomy.receipt],extra=actors.reduce((n,a)=>n+(a.supplemental_sources||[]).reduce((k,s)=>k+s.source_node_count,0),0);
    $('anatomy-coverage').textContent=state.selected.actors.length+' actor'+(state.selected.actors.length===1?'':'s')+' · '+(parts-extra).toLocaleString()+' atlas elements'+(extra?' + '+extra+' separately sourced CT arm elements':'')+' · incomplete source anatomy. Atlas skin is an unarticulated reference shell. The Model exterior control shows the moving human.';
    const female=actors.some(a=>a.dataset==='female');$('anatomy-ct-arms').disabled=!female;$('anatomy-supplement-note').textContent=female?'Six optional arm references from a separate female CT source. The supplied right ulna is partial. Registration follows the revised rig; anatomical surface fit and joint contact remain under review.':'CT arm references are available when an actor has the female anatomical reference configuration.';
    $('anatomy-report').hidden=false;
    setExteriorMode('ghost');$('anatomy-part-search').value='';listParts();setAnatomyPartSelection(null);updateSelection();refreshMode();
  }
  async function loadAnatomy({refresh=false}={}){
    const ageChecks=(state.selected?.actors||[]).map((actor,i)=>anatomyAgeCompatibility(state.humanDesigns?.[i]?.design?.shape.common.age_years??30,{explicitAdultReference:$('anatomy-adult-reference').checked}));
    if(ageChecks.some(check=>!check.referenceDisplayAllowed)){state.renderer?.clearAnatomy();state.baseAnatomyBinding=null;clearExport();$('anatomy-report').hidden=true;refreshMode();message('The available atlas is adult anatomy. It cannot be shown as age-matched anatomy for this younger body. Enable the explicitly labeled adult comparison if needed.',true);return null;}
    if(state.renderer?.anatomy&&!refresh){if(state.mode!=='3d')await load3d();refreshMode();return state.renderer.anatomy}
    if(pending)return pending;
    const token=generation,p=state.selected,prior=state.renderer?.anatomy?{visibility:new Map(state.renderer.systemVisibility),selection:state.renderer.anatomyPartSelection?[...state.renderer.anatomyPartSelection]:null,exterior:state.renderer.exteriorMode}:null;
    pending=(async()=>{
      $('anatomy-load').disabled=true;$('anatomy-ct-arms').disabled=true;message('Loading the anatomical reference and checking source hashes…');
      try{
        if(!state.renderer||state.mode!=='3d')await load3d();
        if(token!==generation||p!==state.selected)return;
        const renderer=state.renderer;if(!renderer)throw Error('3D is required for anatomical filters. Rendered videos cannot change layers.');
        const [api,rules]=await Promise.all([import('./anatomy-motion.js'),taxonomy()]),bindings=[],used=new Set();
        for(let actorIndex=0;actorIndex<p.actors.length;actorIndex++){
          const actor=p.actors[actorIndex],configuration=state.humanDesigns?.[actorIndex]?.design?.shape?.anatomical_configuration;
          if(configuration==='UNSPECIFIED')throw Error('Choose an anatomical reference configuration for this design before loading its organs. Gender and appearance do not select anatomy.');
          const dataset=configuration==='male_reference'?'male':configuration==='female_reference'?'female':actor.sex_variant;
          if(!['male','female'].includes(dataset))throw Error('This actor has no declared anatomical source configuration.');
          const matches=renderer.model.meshes.filter(m=>m.skin!==undefined&&(p.actors.length===1||renderer.model.doc.nodes[m.node].name.startsWith(actor.id+'__')));
          const skins=[...new Set(matches.map(m=>m.skin))];if(skins.length!==1||used.has(skins[0]))throw Error('The actor-to-rig binding is ambiguous.');used.add(skins[0]);
          if(!referenceCache.has(dataset))referenceCache.set(dataset,api.loadAnatomyReference(dataset,{catalogURL:new URL('../anatomy/data/catalog.json',location.href).href,taxonomy:rules,onProgress:detail=>{if(token===generation)message('Loading '+dataset+' anatomy · '+(typeof detail==='string'?detail:'verifying source layers')+'…')}}).catch(e=>{referenceCache.delete(dataset);throw e}));
          const reference=await referenceCache.get(dataset);
          if(token!==generation||state.renderer!==renderer)return;
          message('Binding '+dataset+' reference anatomy to the complete rest rig…');
          const options={skinIndex:skins[0],actorIndex,modelHash:p.assets.model.sha256,morphologyRevision:state.humanDesigns?.[actorIndex]?.receipt?.design_sha256||null};
          let actorBinding=api.bindAnatomy(renderer.model,reference,{...options,explicitAdultReference:$('anatomy-adult-reference').checked});
          if(dataset==='female'&&$('anatomy-ct-arms').checked){
            const supplement=await import('../human/female-skeleton-supplement.js');
            if(!supplementPromise)supplementPromise=supplement.loadFemaleUpperLimbReference({assetURL:new URL('../anatomy/data/ct-regional.glb',location.href).href}).catch(e=>{supplementPromise=null;throw e});
            const source=await supplementPromise;if(token!==generation||renderer!==state.renderer)return;
            actorBinding=supplement.appendFemaleUpperLimbSupplement(actorBinding,supplement.bindFemaleUpperLimbSupplement(renderer.model,source,options));
          }
          actorBinding.receipt={...actorBinding.receipt,age_compatibility:ageChecks[actorIndex]};bindings.push(actorBinding);
          await new Promise(resolve=>setTimeout(resolve,0));
        }
        if(token!==generation||state.renderer!==renderer)return;
        const binding=api.mergeAnatomyBindings(bindings);state.baseAnatomyBinding=binding;renderer.attachAnatomy(binding);renderControls();if(prior){for(const [system,visible] of prior.visibility)if(renderer.systemVisibility.has(system))setAnatomySystem(system,visible);setExteriorMode(prior.exterior);const known=new Set(binding.meshes.flatMap(m=>m.parts.map(p=>m.actorIndex+':'+p.id)));if(prior.selection){const retained=prior.selection.filter(key=>known.has(key));setAnatomyPartSelection(retained.length?retained:null);}} $('anatomy-load').textContent='Anatomy loaded';document.dispatchEvent(new CustomEvent('oneirifact-anatomy-loaded'));
        message(ageChecks.some(check=>!check.automaticBindingAllowed)?'Adult atlas comparison only. This is not pediatric internal anatomy. '+readyText:readyText);return binding;
      }catch(e){if(token===generation){message(e.message+' You can retry or continue using the original motion.',true);$('anatomy-load').textContent='Retry anatomical reference'}}
      finally{if(token===generation){pending=null;$('anatomy-load').disabled=false;const actors=state.renderer?.anatomy?.receipt?.actors||[];$('anatomy-ct-arms').disabled=!actors.some(a=>a.dataset==='female')}}
    })();return pending;
  }
  async function exportAnatomyMotion(){
    const r=state.renderer,binding=r?.anatomy,selected=state.selected,token=state.loadToken,revision=viewRevision;
    if(!binding)throw Error('Load anatomy before exporting.');
    const options={visibleSystems:[...r.systemVisibility].filter(([,show])=>show).map(([id])=>id),selectedStructures:r.anatomyPartSelection?[...r.anatomyPartSelection]:null,exteriorMode:r.exteriorMode};
    $('anatomy-export').disabled=true;$('anatomy-export-status').textContent='Preparing the visible anatomy, source identities, rig and motion…';
    try{
      const api=await import('../human/anatomy-export.js');if(token!==state.loadToken||r!==state.renderer||binding!==r.anatomy||revision!==viewRevision)throw Error('The selected anatomy changed. Prepare the current view again.');
      const view=r.wardrobe?withWardrobeForExport(r.model,r.wardrobe,{visible:r.wardrobeVisible&&r.exteriorMode==='solid'}):r.model;if(r.wardrobe)view.doc.extras.oneirifact_wardrobe.requested_visibility=r.wardrobeVisible;const result=api.serializeAnatomyMotionGLB(view,binding,options);clearExport();downloadURL=URL.createObjectURL(new Blob([result.bytes],{type:'model/gltf-binary'}));
      $('anatomy-download').href=downloadURL;$('anatomy-download').download=selected.id+'-anatomy-motion.glb';$('anatomy-download').hidden=false;
      $('anatomy-export-status').textContent=result.receipt.anatomical_structure_count.toLocaleString()+' separately selectable anatomical structures · '+(result.bytes.length/1048576).toFixed(1)+' MiB · all '+r.model.animations.length+' clips. The current filters and exterior mode are included.';return result;
    }finally{$('anatomy-export').disabled=false}
  }
  $('anatomy-load').addEventListener('click',loadAnatomy);
  $('anatomy-adult-reference').addEventListener('change',()=>loadAnatomy({refresh:true}));
  document.addEventListener('oneirifact-anatomy-display-changed',updateReceipt);
  document.addEventListener('oneirifact-detail-changed',updateReceipt);
  document.addEventListener('oneirifact-wardrobe-changed',updateReceipt);
  $('anatomy-ct-arms').addEventListener('change',()=>loadAnatomy({refresh:true}));
  $('anatomy-export').addEventListener('click',()=>exportAnatomyMotion().catch(e=>{$('anatomy-export-status').textContent=e.message}));
  $('anatomy-exterior').addEventListener('change',()=>{setExteriorMode($('anatomy-exterior').value);updateSelection()});
  $('anatomy-part-search').addEventListener('input',listParts);
  $('anatomy-part-show').addEventListener('click',()=>{const key=$('anatomy-parts').value;if(!key)return;const r=state.renderer,m=r.anatomy.meshes.find(m=>m.parts.some(p=>m.actorIndex+':'+p.id===key));if(!m)return;setAnatomyPartSelection([key]);for(const system of m.memberships||[m.system])setAnatomySystem(system,true);setExteriorMode('ghost')});
  $('anatomy-part-clear').addEventListener('click',()=>setAnatomyPartSelection(null));
  for(const [id,predicate] of [['anatomy-all',()=>true],['anatomy-none',()=>false],['anatomy-organs',key=>!['skin','skeletal','muscular','connective','other'].includes(key)],['anatomy-skeleton',key=>key==='skeletal']])$(id).addEventListener('click',()=>{for(const key of state.renderer?.systemVisibility.keys()||[])setAnatomySystem(key,predicate(key))});
  return {loadAnatomy,exportAnatomyMotion,setAnatomySystem,setAnatomyPartSelection,setExteriorMode,setExteriorVisible:visible=>setExteriorMode(visible?'solid':'hidden'),reset,refreshMode};
}
