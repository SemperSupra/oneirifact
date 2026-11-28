/* The anatomical overlay shares motion time, never visibility-dependent transforms. */
const $=id=>document.getElementById(id);
const names={skin:'Atlas exterior / skin',skeletal:'Skeleton',muscular:'Muscles',connective:'Connective tissue',vascular:'Blood vessels',neural:'Nervous system',lymphatic:'Lymphatic system',reproductive:'Reproductive anatomy',respiratory:'Respiratory system',digestive:'Digestive system',urinary:'Urinary system',endocrine:'Endocrine system',sensory:'Sensory organs',cardiac:'Heart',other:'Other / unclassified'};
export function createAnatomyControls({state,load3d}){
  let generation=0,pending=null,receiptURL=null,taxonomyPromise=null;
  const referenceCache=new Map();
  const readyText='Reference anatomy follows the activity. Filters preserve scale, position and time. Body fit is approximate; tissue mechanics are not simulated.';
  async function taxonomy(){if(!taxonomyPromise)taxonomyPromise=fetch(new URL('../human/anatomy-taxonomy.json',location.href)).then(r=>{if(!r.ok)throw Error('Anatomical classification unavailable.');return r.json()}).catch(e=>{taxonomyPromise=null;throw e});return taxonomyPromise}
  const message=(text,error=false)=>{$('anatomy-status').textContent=text;$('anatomy-status').dataset.state=error?'error':'ready'};
  function refreshMode(){$('anatomy-controls').hidden=!state.renderer?.anatomy||state.mode!=='3d';$('anatomy-mode-note').hidden=state.mode==='3d'}
  function reset(){generation++;pending=null;if(receiptURL){URL.revokeObjectURL(receiptURL);receiptURL=null}$('anatomy-load').disabled=false;$('anatomy-load').textContent='Inspect anatomy in motion';$('anatomy-systems').replaceChildren();$('anatomy-controls').hidden=true;$('anatomy-report').hidden=true;$('anatomy-coverage').textContent='';message('Optional reference anatomy loads when requested. System filters preserve the complete body frame.');refreshMode()}
  function setAnatomySystem(id,visible){const r=state.renderer;if(!r?.anatomy)throw Error('Load the anatomical reference first.');r.setSystemVisible(id,visible);const box=[...$('anatomy-systems').querySelectorAll('input')].find(x=>x.value===id);if(box)box.checked=Boolean(visible);updateSelection()}
  function setExteriorMode(mode){if(!state.renderer)throw Error('Load 3D first.');state.renderer.setExteriorMode(mode);$('anatomy-exterior').value=mode}
  function updateSelection(){const r=state.renderer;if(!r?.anatomy)return;const visible=[...r.systemVisibility].filter(([,v])=>v).length;$('anatomy-selected').textContent=visible+' of '+r.systemVisibility.size+' available systems shown';message(!visible&&r.exteriorMode==='hidden'?'All anatomical systems and the model exterior are hidden. Select a system or show the exterior to see the body.':readyText)}
  function renderControls(){
    const r=state.renderer;
    $('anatomy-systems').replaceChildren(...[...r.systemVisibility.keys()].map(id=>{const label=document.createElement('label'),input=document.createElement('input'),span=document.createElement('span');input.type='checkbox';input.value=id;input.checked=r.systemVisibility.get(id);input.dataset.system=id;input.addEventListener('change',()=>setAnatomySystem(id,input.checked));span.textContent=names[id]||id;label.append(input,span);return label}));
    const parts=r.anatomy.meshes.reduce((n,m)=>n+(m.sourceIds?.length||m.parts?.length||0),0);
    $('anatomy-coverage').textContent=state.selected.actors.length+' actor'+(state.selected.actors.length===1?'':'s')+' · '+parts.toLocaleString()+' reference elements · incomplete source anatomy. The atlas exterior is a separate reference surface.';
    $('anatomy-report').hidden=false;
    const report={schema:'oneirifact.motion-anatomy-view/v1',package:state.selected.id,source_model_sha256:state.selected.assets.model.sha256,actors:state.selected.actors,binding:r.anatomy.receipt,source_motion_unchanged:true,anatomical_fit:'HOLD_KINEMATIC_REFERENCE_BINDING',tissue_physics:'NOT_SIMULATED'};
    if(receiptURL)URL.revokeObjectURL(receiptURL);receiptURL=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'}));$('anatomy-receipt').href=receiptURL;$('anatomy-receipt').download=state.selected.id+'-anatomy-binding.json';
    setExteriorMode('ghost');updateSelection();refreshMode();
  }
  async function loadAnatomy(){
    if(state.renderer?.anatomy){if(state.mode!=='3d')await load3d();refreshMode();return state.renderer.anatomy}
    if(pending)return pending;
    const token=generation,p=state.selected;
    pending=(async()=>{
      $('anatomy-load').disabled=true;message('Loading the anatomical reference and checking source hashes…');
      try{
        if(!state.renderer||state.mode!=='3d')await load3d();
        if(token!==generation||p!==state.selected)return;
        const renderer=state.renderer;if(!renderer)throw Error('3D is required for anatomical filters. Rendered videos cannot change layers.');
        const [api,rules]=await Promise.all([import('./anatomy-motion.js'),taxonomy()]),bindings=[],used=new Set();
        for(let actorIndex=0;actorIndex<p.actors.length;actorIndex++){
          const actor=p.actors[actorIndex],configuration=state.humanDesigns?.[actorIndex]?.design?.anatomical_configuration;
          const dataset=configuration==='male_reference'?'male':configuration==='female_reference'?'female':actor.sex_variant;
          if(!['male','female'].includes(dataset))throw Error('This actor has no declared anatomical source configuration.');
          const matches=renderer.model.meshes.filter(m=>m.skin!==undefined&&(p.actors.length===1||renderer.model.doc.nodes[m.node].name.startsWith(actor.id+'__')));
          const skins=[...new Set(matches.map(m=>m.skin))];if(skins.length!==1||used.has(skins[0]))throw Error('The actor-to-rig binding is ambiguous.');used.add(skins[0]);
          if(!referenceCache.has(dataset))referenceCache.set(dataset,api.loadAnatomyReference(dataset,{catalogURL:new URL('../anatomy/data/catalog.json',location.href).href,taxonomy:rules,onProgress:detail=>{if(token===generation)message('Loading '+dataset+' anatomy · '+(typeof detail==='string'?detail:'verifying source layers')+'…')}}).catch(e=>{referenceCache.delete(dataset);throw e}));
          const reference=await referenceCache.get(dataset);
          if(token!==generation||state.renderer!==renderer)return;
          message('Binding '+dataset+' reference anatomy to the complete rest rig…');
          bindings.push(api.bindAnatomy(renderer.model,reference,{skinIndex:skins[0],actorIndex,modelHash:p.assets.model.sha256,morphologyRevision:state.humanDesigns?.[actorIndex]?.receipt?.design_sha256||null}));
          await new Promise(resolve=>setTimeout(resolve,0));
        }
        if(token!==generation||state.renderer!==renderer)return;
        const binding=api.mergeAnatomyBindings(bindings);renderer.attachAnatomy(binding);renderControls();$('anatomy-load').textContent='Anatomy loaded';
        message(readyText);return binding;
      }catch(e){if(token===generation){message(e.message+' You can retry or continue using the original motion.',true);$('anatomy-load').textContent='Retry anatomical reference'}}
      finally{if(token===generation){pending=null;$('anatomy-load').disabled=false}}
    })();return pending;
  }
  $('anatomy-load').addEventListener('click',loadAnatomy);
  $('anatomy-exterior').addEventListener('change',()=>{setExteriorMode($('anatomy-exterior').value);updateSelection()});
  for(const [id,predicate] of [['anatomy-all',()=>true],['anatomy-none',()=>false],['anatomy-organs',key=>!['skin','skeletal','muscular','connective','other'].includes(key)],['anatomy-skeleton',key=>key==='skeletal']])$(id).addEventListener('click',()=>{for(const key of state.renderer?.systemVisibility.keys()||[])setAnatomySystem(key,predicate(key))});
  return {loadAnatomy,setAnatomySystem,setExteriorMode,setExteriorVisible:visible=>setExteriorMode(visible?'solid':'hidden'),reset,refreshMode};
}
