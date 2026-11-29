/* R264 shared presentation controller for Anatomy and Construction.
 * Original model, recipes, camera, source files, events and receipts untouched.
 */
export const VIEWER_PANEL_STATE_PREFIX='oneirifact.panels.v1.';
const allowedModes=Object.freeze(['all','suggested','none','custom']);
const get=(storage,k)=>{try{return storage?.getItem(k)||null;}catch{return null;}};
const save=(storage,k,v)=>{try{storage?.setItem(k,JSON.stringify(v));}catch{}};
export function parseViewerPanelState(raw,keys){
 if(!Array.isArray(keys)||!keys.length||keys.length>8||keys.some(k=>typeof k!=='string'||!k))throw Error('Invalid panel keys');
 const fallback=Object.fromEntries(keys.map(k=>[k,true]));
 if(typeof raw!=='string'||raw.length>512)return fallback;
 try{
  const v=JSON.parse(raw);
  if(!v||typeof v!=='object'||Array.isArray(v))return fallback;
  const result={};for(const key of keys)result[key]=typeof v[key]==='boolean'?v[key]:true;
  return result;
 }catch{return fallback;}
}
export function initializeViewerPanels({doc=globalThis.document,win=globalThis.window,storage=globalThis.localStorage}={}){
 if(!doc||!win)return null;
 const bar=doc.querySelector('[data-viewer-panels]');if(!bar)return null;
 const id=bar.dataset.viewerPanels,layout=doc.getElementById(bar.dataset.layoutId);
 if(!['construction','anatomy'].includes(id)||!layout)throw Error('Unknown responsive viewer surface');
 if(bar.dataset.ready==='true')return win.oneirifactPanelLayout;
 const buttons=Array.from(bar.querySelectorAll('button[data-panel]'));
 const specs=buttons.map(button=>({key:button.dataset.panel,button,panel:doc.getElementById(button.getAttribute('aria-controls'))}));
 const keys=specs.map(x=>x.key);
 if(!keys.length||keys.length>2||new Set(keys).size!==keys.length||specs.some(x=>!x.panel||!layout.contains(x.panel)))throw Error('Invalid panel ownership');
 const focus=bar.querySelector('[data-focus-panels]');
 const helpButtons=Array.from(bar.querySelectorAll('button[data-explanation-mode]'));
 const explainers=Array.from(doc.querySelectorAll('details.help-explain[data-help-key]'));
 if(!focus||helpButtons.length!==3||new Set(helpButtons.map(x=>x.dataset.explanationMode)).size!==3||explainers.some(x=>!x.dataset.helpKey)||new Set(explainers.map(x=>x.dataset.helpKey)).size!==explainers.length)throw Error('Incomplete viewer controls');
 let states=parseViewerPanelState(get(storage,VIEWER_PANEL_STATE_PREFIX+id),keys),focused=false,mode='none';
 const skip=new WeakMap();
 function reflect(){
  for(const spec of specs){
   const shown=states[spec.key]&&!focused;
   layout.classList.toggle('hide-'+spec.key,!states[spec.key]);
   spec.button.setAttribute('aria-expanded',String(shown));
   spec.button.textContent=(shown?'Hide ':'Show ')+spec.button.dataset.panelLabel;
  }
  layout.classList.toggle('viewer-focus',focused);
  focus.setAttribute('aria-pressed',String(focused));
  focus.textContent=focused?'Restore panels':('Focus '+(id==='anatomy'?'viewer':'assembly'));
 }
 function snapshot(){return Object.freeze({schema:'oneirifact.public-panel-layout/v1',surface:id,panels:Object.freeze({...states}),focus:focused,explanationMode:mode,openExplanations:Object.freeze(explainers.filter(x=>x.open).map(x=>x.dataset.helpKey)),role:'PRESENTATION_ONLY'});}
 function setPanelVisible(key,visible){
  if(!Object.hasOwn(states,key)||typeof visible!=='boolean')throw Error('Unknown viewer panel');
  if(!visible){const pane=specs.find(x=>x.key===key).panel;if(pane.contains(doc.activeElement))specs.find(x=>x.key===key).button.focus({preventScroll:true});}
  if(focused)focused=false;
  states={...states,[key]:visible};reflect();save(storage,VIEWER_PANEL_STATE_PREFIX+id,states);return snapshot();
 }
 function setPanels(choice){
  if(!['all','none'].includes(choice))throw Error('Unknown viewer panel preset');
  if(choice==='none')for(const spec of specs)if(spec.panel.contains(doc.activeElement))spec.button.focus({preventScroll:true});
  states=Object.fromEntries(keys.map(x=>[x,choice==='all']));focused=false;reflect();save(storage,VIEWER_PANEL_STATE_PREFIX+id,states);return snapshot();
 }
 function setFocus(value){
  if(typeof value!=='boolean')throw Error('Focus mode requires boolean');
  if(value)for(const spec of specs)if(spec.panel.contains(doc.activeElement))focus.focus({preventScroll:true});
  focused=value;reflect();return snapshot();
 }
 function setExplanations(next){
  if(!allowedModes.includes(next)||next==='custom')throw Error('Invalid explanation preset');
  mode=next;
  for(const detail of explainers){
   const should=next==='all'||(next==='suggested'&&(detail.dataset.helpFor===id||detail.dataset.helpFor==='essential'));
   if(detail.open!==should){skip.set(detail,should);detail.open=should;}
  }
  for(const button of helpButtons)button.setAttribute('aria-pressed',String(button.dataset.explanationMode===mode));
  return snapshot();
 }
 for(const spec of specs)spec.button.addEventListener('click',()=>setPanelVisible(spec.key,!states[spec.key]));
 focus.addEventListener('click',()=>setFocus(!focused));
 for(const button of helpButtons)button.addEventListener('click',()=>setExplanations(button.dataset.explanationMode));
 for(const detail of explainers)detail.addEventListener('toggle',()=>{
  if(skip.has(detail)&&skip.get(detail)===detail.open){skip.delete(detail);return}
  skip.delete(detail);mode='custom';for(const button of helpButtons)button.setAttribute('aria-pressed','false');
 });
 reflect();setExplanations('none');bar.dataset.ready='true';
 const api=Object.freeze({getState:snapshot,setPanelVisible,setPanels,setFocus,setExplanations});
 Object.defineProperty(win,'oneirifactPanelLayout',{value:api,enumerable:false,configurable:true});
 return api;
}
if(typeof document!=='undefined')initializeViewerPanels();
