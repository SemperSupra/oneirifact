import {ACTIVITY_CATALOG,appendActivityClip,sampleActivityIntent} from '../human/activity-motion.js';
import {auditModelContacts} from '../human/contact-audit.js';
import {buildWardrobeBinding,withWardrobeForExport} from '../human/wardrobe.js';
import {serializeMotionGLB} from '../human/parametric-human.js';
const $=id=>document.getElementById(id);
const aquatic=name=>/swim|bathing|shower/.test(name||'');
const yieldFrame=()=>new Promise(resolve=>setTimeout(resolve,0));
const sum=(report,key)=>report.summary?.[key]||0;
const node=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e};

export function createActivityUI({state,load3d,selectPackage,selectClip,stop,showMode,updatePose,timing}){
  let revision=0,buildSequence=0,wardrobeSequence=0,wardrobeRequest=null,running=false,cancelled=false,downloads=[];
  const note=(id,text,error=false)=>{$(id).textContent=text;$(id).dataset.state=error?'error':'ready'};
  const credits=$('wardrobe-attribution')||node('p');credits.id='wardrobe-attribution';credits.className='quiet small';if(!credits.parentNode)$('wardrobe-status').insertAdjacentElement('afterend',credits);
  const safe=fn=>Promise.resolve().then(fn).catch(e=>note('activity-status',e.message,true));
  function revoke(){for(const url of downloads)URL.revokeObjectURL(url);downloads=[];$('activity-downloads').replaceChildren()}
  function download(label,data,type,filename){const url=URL.createObjectURL(new Blob([data],{type})),a=node('a',label);a.href=url;a.download=filename;downloads.push(url);$('activity-downloads').append(a)}
  function invalidate(){revision++;revoke();state.contactReport=null;$('contact-summary').replaceChildren();note('contact-status','Geometry changed. Check this pose or sample the activity again.');}
  function reset(){buildSequence++;wardrobeSequence++;wardrobeRequest=null;credits.replaceChildren();invalidate();cancelled=true;state.activeActivity=null;revoke();note('activity-status','Choose a generated activity, or replay the unchanged source clips.');note('wardrobe-status','Clothing follows the actor\'s presentation, life stage and activity.');}
  function configurations(){return state.renderer.model.skins.map((_,i)=>{const design=state.humanDesigns?.[i]?.design,actor=state.selected.actors[i];return {skinIndex:i,design,actor,presentation:design?.presentation||(actor?.sex_variant==='male'?'masculine':'feminine'),ageYears:design?.life_profile?.chronological_age_years??design?.shape.common.age_years??(actor?.morphology_label?.includes('older')?72:30)}})}
  function wardrobeCurrent(request){return !!request&&request.token===wardrobeSequence&&request.renderer===state.renderer&&request.model===state.renderer?.model&&request.loadToken===state.loadToken&&request.style===$('wardrobe-style').value&&request.clip===state.clip?.animation_name&&request.configurationKey===JSON.stringify(configurations());}
  function wardrobeReady(){return wardrobeCurrent(wardrobeRequest)&&wardrobeRequest.status==='READY'&&wardrobeRequest.binding===state.renderer.wardrobe;}
  function showCredits(binding){
    credits.replaceChildren();const credited=new Set();
    for(const actor of binding.receipt.actors)for(const source of actor.fit?.source_garments||[]){if(credited.has(source.source_id))continue;credited.add(source.source_id);const credit=node('a',source.author+' · '+source.source_id);credit.href=source.source_page;const license=node('a',source.license);license.href=source.license_url;credits.append(document.createTextNode(credited.size>1?' · ':''),credit,document.createTextNode(' ('),license,document.createTextNode('; adapted fit and display materials).'));}
  }
  async function applyWardrobe(){
    if(!state.renderer)return null;revoke();const r=state.renderer,model=r.model,token=++wardrobeSequence,style=$('wardrobe-style').value,actors=configurations();
    const request={token,renderer:r,model,style,loadToken:state.loadToken,clip:state.clip?.animation_name,configurationKey:JSON.stringify(actors),status:'PENDING'};wardrobeRequest=request;
    note('wardrobe-status','Fitting the selected clothing to this body…');
    let binding;try{binding=await buildWardrobeBinding(model,actors,{activity:request.clip,style});}catch(error){if(!wardrobeCurrent(request))return null;request.status='FAILED';request.error=error.message;throw error;}
    if(!wardrobeCurrent(request))return null;
    try{r.attachWardrobe(binding);r.setWardrobeVisible($('wardrobe-visible').checked);request.status='READY';request.binding=binding;}catch(error){request.status='FAILED';request.error=error.message;throw error;}
    document.dispatchEvent(new CustomEvent('oneirifact-wardrobe-changed'));
    const actual=binding.receipt.provider==='PINNED_SOURCE_MHCLO';
    note('wardrobe-status',binding.receipt.actors.map((a,i)=>'Actor '+(i+1)+': '+a.label).join(' · ')+(actual?'. Source garments; some deep poses and boundary overlaps still need fit refinement. Cloth and footwear forces are not simulated.':'. Surface preview or unchanged source appearance; cloth and footwear forces are not simulated.'));
    showCredits(binding);
    return binding;
  }
  function describe(){const def=ACTIVITY_CATALOG.find(a=>a.id===$('activity-choice').value);note('activity-description',def?def.technique+' '+def.participants+' participant'+(def.participants===1?'':'s')+'.':'')}
  for(const group of new Set(ACTIVITY_CATALOG.map(a=>a.group))){const opt=node('optgroup');opt.label=group;for(const def of ACTIVITY_CATALOG.filter(a=>a.group===group))opt.append(new Option(def.label,def.id));$('activity-choice').append(opt)}describe();
  if(!$('wardrobe-style').querySelector('option[value="shell"]'))$('wardrobe-style').append(new Option('Surface shell preview','shell'));

  function prepareModel(model){
    if(!state.activeActivity)return;const result=appendActivityClip(model,state.activeActivity.id);state.activeActivity.receipt=result.receipt;
  }
  state.prepareActivityModel=prepareModel;
  async function buildActivity(id=$('activity-choice').value){
    if(running)throw Error('Finish or cancel the contact scan before changing the activity.');
    const def=ACTIVITY_CATALOG.find(a=>a.id===id);if(!def)throw Error('Choose a known activity.');stop();
    let buildToken=++buildSequence;const originalLoad=state.loadToken;note('activity-status','Building '+def.label.toLowerCase()+' from the current rig…');await yieldFrame();if(buildToken!==buildSequence||originalLoad!==state.loadToken)return null;
    if(!state.selected||state.selected.actors.length!==def.participants){
      const male=state.selected?.actors[0]?.sex_variant==='male';selectPackage(def.participants===2?'r255-wrestling-partner-takedown-v2':male?'r245-male185flat':'r245-female185flat');buildToken=++buildSequence;
    }
    const selected=state.selected,loading=load3d(),loadToken=state.loadToken;await loading;if(buildToken!==buildSequence||selected!==state.selected||loadToken!==state.loadToken)return null;if(!state.renderer)throw Error('A compatible source rig could not be loaded.');
    const sourceClip=state.activeActivity?.sourceClip||state.clip,result=appendActivityClip(state.renderer.model,id);
    state.activeActivity={id,sourceClip,receipt:result.receipt};state.clip={id:'r260:'+id,animation_name:result.animation.name,title:def.label,duration_s:result.animation.duration,evaluation:'authored_kinematic_study'};
    state.time=0;$('activity-choice').value=id;describe();$('clip-title').textContent=def.label;$('clip-description').textContent=def.technique;$('preview-note').textContent='Generated on the current body and rig. Save revised activity to keep the editable motion and receipts.';
    $('show-video').disabled=true;for(const b of $('clip-list').children)b.setAttribute('aria-pressed','false');showMode('3d');updatePose();state.renderer.frame();await applyWardrobe();if(buildToken!==buildSequence)return null;invalidate();
    note('activity-status',def.label+' is ready. '+result.receipt.samples+' sampled keys per channel; '+def.participants+' actor'+(def.participants===1?'':'s')+'. Inspect the pose and run the surface checks before judging contact quality.');
    history.replaceState(null,'','?'+new URLSearchParams({package:state.selected.id,activity:id}));return result;
  }
  async function returnToSource(){const old=state.activeActivity?.sourceClip;state.activeActivity=null;selectClip(old?.id||state.selected.clips[0].id);await applyWardrobe();invalidate();note('activity-status','Original source clip restored. Generated clips remain in this session\'s revised export.');}
  function reportOptions(model){return {revision,tolerance_m:.0001,floor_y_m:aquatic(model.animation.name)?null:0,max_witnesses:24,max_candidate_pairs:1000000,containment_samples:32};}
  function renderReport(reports,{sampled=false}={}){
    const rows=reports.map(r=>({time:r.frame.time_s,self:sum(r,'strict_self_crossings'),between:sum(r,'strict_between_crossings'),ambiguous:sum(r,'coplanar_overlaps_unresolved'),interior:sum(r,'interior_samples'),status:r.status,degenerate:r.meshes.reduce((n,m)=>n+m.topology.degenerate_triangles,0),containmentHeld:(r.containment||[]).some(c=>c.status!=='SAMPLED_CLOSED_SURFACE_INTERIOR'),clearance:r.summary.minimum_floor_clearance_m,incomplete:r.coverage.budget_exhausted}));
    const max=(key)=>Math.max(...rows.map(r=>r[key]));
    const container=$('contact-summary');container.replaceChildren();const table=node('table'),head=node('tr');for(const title of ['Sample time','Self crossings','Between actors','Interior samples','Unresolved overlaps','Ground clearance'])head.append(node('th',title));const thead=node('thead');thead.append(head);table.append(thead);const tbody=node('tbody');
    for(const row of rows){const tr=node('tr'),cell=node('td'),button=node('button',row.time.toFixed(3)+' s');button.type='button';button.addEventListener('click',()=>{stop();state.time=row.time;updatePose()});cell.append(button);tr.append(cell,node('td',String(row.self)),node('td',String(row.between)),node('td',String(row.interior)),node('td',String(row.ambiguous)),node('td',row.clearance===null?'Not a ground study':(row.clearance*1000).toFixed(2)+' mm'));tbody.append(tr)}table.append(tbody);container.append(table);
    const palm=reports.length===1?reports[0].actor_support?.flatMap(a=>a.details.map(d=>'Actor '+(a.actor+1)+' '+d.side+': '+d.palm.orientation.toLowerCase().replaceAll('_',' '))):[];
    if(palm?.length)container.append(node('p','Measured palm surface proxy: '+palm.join(' · ')+'.'));
    container.append(node('p','Counts are intersecting triangle pairs, not distinct collision events or penetration depth. '+(rows.some(r=>r.incomplete)?'The search budget was reached; coverage is incomplete.':'All requested triangle pairs were screened at these sampled times.')+' '+(max('ambiguous')?'Coplanar overlaps also need review.':'')+' '+(rows.some(r=>r.containmentHeld)?'Containment was not evaluated for targets without a qualified closed, non-self-crossing surface. Interior sample zero does not prove that bodies are separate.':'Containment uses bounded surface samples only.')+' '+(max('degenerate')?'Degenerate triangles are excluded from intersection classification and need review.':'')+' Garments, organs and props are outside this body-surface check.'));
    container.append(node('p','Observed status: '+[...new Set(rows.map(r=>r.status))].map(s=>s.toLowerCase().replaceAll('_',' ')).join(' · ')+'.'));
    note('contact-status',(sampled?rows.length+' sampled poses':'Current pose')+': up to '+max('self')+' self crossing pairs and '+max('between')+' between-actor crossing pairs. '+(sampled?'Between-frame clearance remains untested.':'Use the table time to return to the inspected pose.'));
  }
  function scanButtons(active){$('contact-cancel').disabled=!active;$('contact-scan').disabled=active;$('contact-check').disabled=active;}
  async function checkPose(){
    if(running)throw Error('A contact scan is already running.');running=true;cancelled=false;scanButtons(true);
    const initialPackage=state.selected;
    try{const loading=load3d(),initialLoad=state.loadToken;await loading;if(initialPackage!==state.selected||initialLoad!==state.loadToken||!state.renderer)return null;stop();const r=state.renderer,token=state.loadToken,current=revision,time=state.time;note('contact-status','Inspecting the evaluated exterior surfaces…');await yieldFrame();
      if(cancelled||r!==state.renderer||token!==state.loadToken||current!==revision)return null;
      const report=auditModelContacts(r.model,reportOptions(r.model));if(cancelled||r!==state.renderer||current!==revision||state.time!==time)return null;state.contactReport={schema:'oneirifact.contact-sampling/v1',kind:'CURRENT_FRAME',reports:[report]};renderReport([report]);return report;
    }finally{running=false;scanButtons(false);}
  }
  async function scanActivity(){
    if(running)throw Error('A contact scan is already running.');running=true;cancelled=false;scanButtons(true);
    const initialPackage=state.selected;
    try{const loading=load3d(),initialLoad=state.loadToken;await loading;if(initialPackage!==state.selected||initialLoad!==state.loadToken||!state.renderer)return null;stop();
      const r=state.renderer,live=r.model,model=Object.assign(Object.create(Object.getPrototypeOf(live)),live),token=state.loadToken,current=revision,time=state.time,name=state.clip.animation_name,duration=state.clip.duration_s,reports=[];
      // pose() allocates new worlds and palettes. Geometry, rest frames and tracks
      // are shared read-only; the displayed model, GPU palette and camera never move.
      const isCurrent=()=>!cancelled&&r===state.renderer&&live===r.model&&token===state.loadToken&&current===revision&&state.clip.animation_name===name&&state.time===time;
      for(let i=0;i<=12;i++){
        if(!isCurrent())throw Error('Contact scan cancelled after the model or selection changed.');
        note('contact-status','Sampling pose '+(i+1)+' of 13…');await yieldFrame();if(!isCurrent())throw Error('Contact scan cancelled.');
        model.pose(name,duration*i/12);reports.push(auditModelContacts(model,{...reportOptions(model),isCurrent}));
      }
      if(!isCurrent())throw Error('Contact results became stale.');state.contactReport={schema:'oneirifact.contact-sampling/v1',kind:'THIRTEEN_PHASE_SAMPLES',reports};renderReport(reports,{sampled:true});return state.contactReport;
    }finally{running=false;scanButtons(false);}
  }
  function exportActivity(){
    if(!state.renderer)throw Error('Load the interactive model first.');if(running)throw Error('Finish or cancel the contact scan before exporting.');
    if(!wardrobeReady())throw Error('The latest clothing fit is pending, stale or failed. Apply clothing and wait for it to finish before exporting.');
    const model=state.renderer.model,binding=wardrobeRequest.binding,view=withWardrobeForExport(model,binding,{visible:$('wardrobe-visible').checked});
    view.doc.extras={...(view.doc.extras||{}),oneirifact_generated_activities:model.activityReceipts||{},oneirifact_lifespan_designs:state.humanDesigns||{}};
    const bytes=serializeMotionGLB(view),receipt={schema:'oneirifact.revised-activity-export/v1',source_package:state.selected.id,active_clip:state.clip.animation_name,generated_activities:model.activityReceipts||{},body_designs:state.humanDesigns||{},wardrobe:{...binding.receipt,visible:$('wardrobe-visible').checked},contact:state.contactReport||null,scope:'Exterior, full rig, source and generated clips, scene context and fitted apparel. Separate anatomy export remains available.'};
    revoke();download('Revised activity (.glb)',bytes,'model/gltf-binary','oneirifact-revised-activity.glb');download('Activity, design and contact receipts',JSON.stringify(receipt,null,2)+'\n','application/json','oneirifact-revised-activity.json');note('activity-status','Revised GLB and receipts are ready. All original and generated clips are included; clothing is '+($('wardrobe-visible').checked?'included.':'omitted for morphology inspection.'));return {bytes,receipt};
  }
  $('activity-choice').addEventListener('change',describe);$('activity-apply').addEventListener('click',()=>safe(()=>buildActivity()));$('activity-source').addEventListener('click',()=>safe(returnToSource));
  $('wardrobe-visible').addEventListener('change',async()=>{
    revoke();try{localStorage.setItem('oneirifact-clothing-visible',String($('wardrobe-visible').checked))}catch{}
    try{
      const selected=state.selected,loading=(!state.renderer||state.mode!=='3d')?load3d():null,loadToken=state.loadToken;
      if(loading){note('wardrobe-status','Opening the interactive clothing layer…');await loading;}
      if(selected!==state.selected||loadToken!==state.loadToken||!state.renderer)return;
      if(!state.renderer.wardrobe)await applyWardrobe();if(selected!==state.selected||loadToken!==state.loadToken||!state.renderer)return;
      state.renderer.setWardrobeVisible($('wardrobe-visible').checked);document.dispatchEvent(new CustomEvent('oneirifact-wardrobe-changed'));
      note('wardrobe-status',$('wardrobe-visible').checked?'Clothing layer visible. Body geometry and pose are unchanged.':'Clothing layer hidden for morphology and contact inspection. Body geometry, pose and camera are unchanged.');
    }catch(error){note('wardrobe-status',error.message,true);}
  });
  try{$('wardrobe-visible').checked=localStorage.getItem('oneirifact-clothing-visible')!=='false'}catch{}
  $('wardrobe-apply').addEventListener('click',()=>safe(async()=>{if(!state.renderer||state.mode!=='3d')await load3d();await applyWardrobe()}));$('contact-check').addEventListener('click',()=>checkPose().catch(e=>note('contact-status',e.message,true)));$('contact-scan').addEventListener('click',()=>scanActivity().catch(e=>note('contact-status',e.message,true)));$('contact-cancel').addEventListener('click',()=>{cancelled=true;note('contact-status','Cancelling after the current bounded frame check…')});$('activity-export').addEventListener('click',()=>safe(async()=>{if(!wardrobeReady())await applyWardrobe();return exportActivity()}));
  document.addEventListener('oneirifact-model-changed',()=>{invalidate();applyWardrobe().catch(e=>note('wardrobe-status',e.message,true))});
  document.addEventListener('oneirifact-clip-changed',()=>{buildSequence++;if(!state.clip?.id.startsWith('r260:'))state.activeActivity=null;invalidate();applyWardrobe().catch(e=>note('wardrobe-status',e.message,true))});
  document.addEventListener('oneirifact-detail-changed',invalidate);
  return {reset,buildActivity,prepareModel,applyWardrobe,checkPose,scanActivity,exportActivity,sampleActivityIntent};
}
