/* Motion Studio R264: view-only panel layout, workflows and disclosure state.
 * No model/clip/editor mutation: the source-owned motionStudio remains authority.
 * Native <details>/<summary> provide independently operable explanations.
 */
export const PANEL_STATE_KEY='oneirifact.workspace.panels.v1';
export const HELP_STATE_KEY='oneirifact.workspace.explanations.v1';
export const VIEWER_JOURNEYS=Object.freeze(['watch','create','shape','inspect','export']);

export function parsePanelState(raw){
 if(typeof raw!=='string'||raw.length>300)return {library:true,inspector:true};
 try{
  const v=JSON.parse(raw);
  if(!v||typeof v!=='object'||Array.isArray(v)||typeof v.library!=='boolean'||typeof v.inspector!=='boolean')throw Error('Bad panel state');
  return {library:v.library,inspector:v.inspector};
 }catch{return {library:true,inspector:true};}
}
export function parseExplanationState(raw,keys){
 if(!Array.isArray(keys)||keys.length>80||keys.some(k=>typeof k!=='string'||!k))throw Error('Invalid explanation IDs');
 const fallback={mode:'none',opened:{}};
 if(typeof raw!=='string'||raw.length>6000)return fallback;
 try{
  const v=JSON.parse(raw);
  if(!v||!['none','suggested','all','custom'].includes(v.mode)||!v.opened||typeof v.opened!=='object'||Array.isArray(v.opened))return fallback;
  const opened={};for(const key of keys)if(typeof v.opened[key]==='boolean')opened[key]=v.opened[key];
  return {mode:v.mode,opened};
 }catch{return fallback;}
}
const read=(storage,key)=>{try{return storage?.getItem(key)??null;}catch{return null;}};
const write=(storage,key,value)=>{try{storage?.setItem(key,JSON.stringify(value));}catch{}};
export function createViewerExperience({doc,win,storage,studio,activePane,setFocus,activatePane,isFocused}){
 const library=doc.getElementById('clip-panel'),inspector=doc.getElementById('tool-column');
 const buttons={
  library:doc.getElementById('workspace-toggle-library'),
  inspector:doc.getElementById('workspace-toggle-inspector')
 };
 const explanationButtons={
  all:doc.getElementById('help-show-all'),
  suggested:doc.getElementById('help-suggested'),
  none:doc.getElementById('help-hide-all')
 };
 const explanations=Array.from(doc.querySelectorAll('details.help-explain[data-help-key]'));
 const keys=explanations.map(d=>d.dataset.helpKey);
 const journeys=Array.from(doc.querySelectorAll('#workspace-journeys button[data-journey]'));
 if(!library||!inspector||Object.values(buttons).some(v=>!v)||Object.values(explanationButtons).some(v=>!v)||keys.length<5||new Set(keys).size!==keys.length||journeys.length!==VIEWER_JOURNEYS.length)throw Error('R264 workspace command/disclosure contract missing');
 const byKey=new Map(explanations.map(d=>[d.dataset.helpKey,d]));
 const guards=new WeakMap();
 let panels=parsePanelState(read(storage,PANEL_STATE_KEY));
 let explanation=parseExplanationState(read(storage,HELP_STATE_KEY),keys);
 let journey='overview';
 const expose=()=>{
  const focus=isFocused();
  studio.classList.toggle('library-collapsed',!panels.library);
  studio.classList.toggle('inspector-collapsed',!panels.inspector);
  for(const name of ['library','inspector']){
   const visible=panels[name]&&!focus;
   buttons[name].setAttribute('aria-expanded',String(visible));
   buttons[name].setAttribute('aria-pressed',String(visible));
   buttons[name].textContent=name==='library'?(visible?'Hide movements':'Show movements'):(visible?'Hide tools':'Show tools');
  }
 };
 function setPanelVisible(name,value,{persist=true}={}){
  if(!Object.hasOwn(panels,name)||typeof value!=='boolean')throw Error('Unknown panel or visibility');
  if(!value&&((name==='library'&&library.contains(doc.activeElement))||(name==='inspector'&&inspector.contains(doc.activeElement))))buttons[name].focus({preventScroll:true});
  if(isFocused()&&value)setFocus(false);
  panels={...panels,[name]:value};
  expose();
  if(persist)write(storage,PANEL_STATE_KEY,panels);
  return snapshot();
 }
 function setPanels(mode){
  if(!['all','none','library','inspector'].includes(mode))throw Error('Unsupported panel preset');
  if(isFocused())setFocus(false);
  panels={library:mode==='all'||mode==='library',inspector:mode==='all'||mode==='inspector'};
  const target=doc.activeElement;
  if(!panels.library&&library.contains(target))buttons.library.focus({preventScroll:true});
  if(!panels.inspector&&inspector.contains(target))buttons.inspector.focus({preventScroll:true});
  expose();write(storage,PANEL_STATE_KEY,panels);return snapshot();
 }
 function updateExplanationButtons(){
  for(const [mode,button]of Object.entries(explanationButtons))button.setAttribute('aria-pressed',String(explanation.mode===mode));
  const count=doc.getElementById('help-state-count');if(count){const n=explanations.filter(d=>d.open).length;count.textContent=n+' of '+explanations.length+' shown'+(explanation.mode==='custom'?' · Selected':'');}
 }
 function applyOpen(detail,opened){
  if(detail.open===opened)return;
  guards.set(detail,opened);
  detail.open=opened;
 }
 function isSuggested(detail){
  const audience=new Set((detail.dataset.helpFor||'').split(',').map(x=>x.trim()));
  return audience.has(activePane())||(journey==='watch'&&audience.has('watch'))||(journey==='export'&&audience.has('export'));
 }
 function applyExplanationState(){
  for(const detail of explanations){
   const open=explanation.mode==='all'?true:explanation.mode==='suggested'?isSuggested(detail):explanation.mode==='custom'?!!explanation.opened[detail.dataset.helpKey]:false;
   applyOpen(detail,open);
  }
  updateExplanationButtons();
 }
 function setExplanations(mode){
  if(!['all','suggested','none'].includes(mode))throw Error('Unknown explanations preset');
  explanation={mode,opened:explanation.opened};
  applyExplanationState();
  write(storage,HELP_STATE_KEY,explanation);
  return snapshot();
 }
 function setExplanation(name,value){
  if(!byKey.has(name)||typeof value!=='boolean')throw Error('Unknown explanation or open state');
  explanation={mode:'custom',opened:{...Object.fromEntries(explanations.map(d=>[d.dataset.helpKey,d.open])),[name]:value}};
  applyExplanationState();write(storage,HELP_STATE_KEY,explanation);
  return snapshot();
 }
 function activateJourney(name){
  if(!VIEWER_JOURNEYS.includes(name))throw Error('Unsupported user journey');
  journey=name;
  if(name!=='export'&&isFocused())setFocus(false);
  if(name==='watch')setPanels('library');
  else if(name==='create'){setPanels('inspector');activatePane('activity');}
  else if(name==='shape'){setPanels('inspector');activatePane('body');}
  else if(name==='inspect'){setPanels('inspector');activatePane('anatomy');}
  else if(name==='export'){
   const evidence=doc.getElementById('evidence-files');
   if(!evidence)throw Error('Evidence drawer missing');
   evidence.open=true;
   evidence.querySelector('summary')?.focus({preventScroll:true});
   evidence.scrollIntoView({block:'start',behavior:'instant'});
  }
  for(const button of journeys)button.setAttribute('aria-pressed',String(button.dataset.journey===name));
  if(explanation.mode==='suggested')applyExplanationState();
  return snapshot();
 }
 function snapshot(){
  return Object.freeze({panels:Object.freeze({...panels}),explanations:Object.freeze({mode:explanation.mode,openKeys:Object.freeze(explanations.filter(d=>d.open).map(d=>d.dataset.helpKey)),total:keys.length}),journey});
 }
 for(const name of ['library','inspector'])buttons[name].addEventListener('click',()=>setPanelVisible(name,!panels[name]));
 for(const [name,button]of Object.entries(explanationButtons))button.addEventListener('click',()=>setExplanations(name));
 for(const detail of explanations)detail.addEventListener('toggle',()=>{
  if(guards.has(detail)&&guards.get(detail)===detail.open){guards.delete(detail);return;}
  guards.delete(detail);
  explanation={mode:'custom',opened:Object.fromEntries(explanations.map(d=>[d.dataset.helpKey,d.open]))};
  updateExplanationButtons();write(storage,HELP_STATE_KEY,explanation);
 });
 for(const button of journeys)button.addEventListener('click',()=>activateJourney(button.dataset.journey));
 for(const button of journeys)button.setAttribute('aria-pressed',String(button.dataset.journey===journey));
 expose();applyExplanationState();
 return Object.freeze({
  onPaneChange(){if(explanation.mode==='suggested')applyExplanationState();},
  onFocusChange:expose,
  getState:snapshot,
  api:Object.freeze({setPanelVisible,setPanels,setExplanations,setExplanation,activateJourney,getViewerPreferences:snapshot})
 });
}
