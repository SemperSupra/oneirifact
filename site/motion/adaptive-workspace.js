/* Adaptive layout controller: presentation-only, source/pose/clock/export state
 * remain with Motion Studio. No network, privileged filesystem or MCP actions.
 * Accessible manual-activation tabs follow WAI-ARIA APG keyboard semantics.
 */
import {createViewerExperience} from './viewer-experience.js';
export const WORKSPACE_PANES=Object.freeze([
 Object.freeze({key:'activity',label:'Activity',selector:'.activity-lab'}),
 Object.freeze({key:'score',label:'MotionScore',selector:'.motion-score-panel'}),
 Object.freeze({key:'body',label:'Body',selector:'#human-morphology-editor'}),
 Object.freeze({key:'anatomy',label:'Anatomy',selector:'.anatomy-panel'}),
 Object.freeze({key:'details',label:'Hands & face',selector:'#human-detail-editor'})
]);
export const WORKSPACE_STORAGE_KEY='oneirifact.workspace.inspector.v1';
export function classifyWorkspace(width,height){
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<=0||height<=0)throw Error('Invalid viewport dimensions');
 return width>=1500&&height>=680?'expanded':width>=1050&&height>=640?'medium':'compact';
}
export function canvasPixelSize(cssWidth,cssHeight,dpr,{maxDpr=2,pixelBudget=8000000}={}){
 if(![cssWidth,cssHeight,dpr,maxDpr,pixelBudget].every(x=>typeof x==='number'&&Number.isFinite(x)&&x>0))throw Error('Invalid canvas size or budget');
 const scale=Math.min(dpr,maxDpr,Math.sqrt(pixelBudget/(cssWidth*cssHeight))),w=Math.max(1,Math.round(cssWidth*scale)),h=Math.max(1,Math.round(cssHeight*scale));
 return Object.freeze({width:w,height:h,effectiveDpr:scale,physicalPixels:w*h,limitedByBudget:scale<Math.min(dpr,maxDpr)});
}
export function initializeAdaptiveWorkspace({doc=globalThis.document,win=globalThis.window,storage=globalThis.localStorage}={}){
 if(!doc||!win)return null;
 const studio=doc.getElementById('studio'),list=doc.getElementById('workspace-tabs'),focus=doc.getElementById('workspace-focus');
 if(!studio||!list||!focus)throw Error('Adaptive workspace structural contract unavailable');
 if(list.dataset.initialized==='true')return win.oneirifactWorkspace;
 const panels=WORKSPACE_PANES.map(spec=>{const panel=studio.querySelector(spec.selector);if(!panel)throw Error('Missing inspector: '+spec.key);return {...spec,panel}});
 const tabs=new Map();const container=doc.getElementById('tool-column');
 if(!container||panels.some(({panel})=>panel.parentElement!==container))throw Error('Inspector panes must retain original ownership');
 let active='activity',focused=false,experience=null;
 function snapshot(){return Object.freeze({schema:'oneirifact.workspace-ui/v1',activePane:active,focusViewer:focused,viewportClass:doc.documentElement.dataset.workspaceMode,cssWidth:doc.documentElement.clientWidth,cssHeight:win.innerHeight,panelKeys:WORKSPACE_PANES.map(p=>p.key),source:'PRESENTATION_ONLY',runtimeTier:'WEB_RESEARCH_PWA',...(experience?.getState()||{})});}
 function activate(key,{persist=true}={}){
  const selected=panels.find(p=>p.key===key);if(!selected)throw Error('Unsupported workspace pane: '+key);
  // Returning to a tab never rebuilds the model, changes source assets, camera
  // or animation clock. Preserve every existing form value and selected clip.
  active=key;
  for(const p of panels){
   const current=p.key===key,tab=tabs.get(p.key);
   p.panel.hidden=!current;
   if(current&&p.panel.tagName==='DETAILS')p.panel.open=true;
   tab.setAttribute('aria-selected',String(current));tab.tabIndex=current?0:-1;
  }
  if(persist)try{storage?.setItem(WORKSPACE_STORAGE_KEY,key);}catch{}
  experience?.onPaneChange();
  return snapshot();
 }
 function setFocus(enabled){
  if(typeof enabled!=='boolean')throw Error('Focus mode requires a boolean');
  if(enabled&&container.contains(doc.activeElement))focus.focus({preventScroll:true});
  focused=enabled;studio.classList.toggle('viewer-focused',enabled);
  focus.setAttribute('aria-pressed',String(enabled));focus.textContent=enabled?'Restore workspace':'Focus viewer';
  focus.setAttribute('aria-label',enabled?'Restore motion tools and movement browser':'Maximize motion viewer');
  experience?.onFocusChange();
  return snapshot();
 }
 function updateViewport(){
  doc.documentElement.dataset.workspaceMode=classifyWorkspace(doc.documentElement.clientWidth||win.innerWidth,win.innerHeight);
  // Compact screens never lock controls out behind an expanded view.
  if(doc.documentElement.dataset.workspaceMode==='compact'&&focused)setFocus(false);
  return snapshot();
 }
 for(let i=0;i<panels.length;i++){
  const p=panels[i],button=doc.createElement('button');
  p.panel.id||='workspace-pane-'+p.key;
  button.type='button';button.id='workspace-tab-'+p.key;button.textContent=p.label;
  button.setAttribute('role','tab');button.setAttribute('aria-controls',p.panel.id);
  p.panel.setAttribute('role','tabpanel');p.panel.setAttribute('aria-labelledby',button.id);p.panel.tabIndex=0;
  button.addEventListener('click',()=>activate(p.key));
  button.addEventListener('keydown',event=>{
   const index=panels.findIndex(v=>v.key===p.key);
   let next=null;
   if(event.key==='ArrowRight')next=(index+1)%panels.length;
   else if(event.key==='ArrowLeft')next=(index+panels.length-1)%panels.length;
   else if(event.key==='Home')next=0;
   else if(event.key==='End')next=panels.length-1;
   if(next!==null){event.preventDefault();tabs.get(panels[next].key).focus();return;}
   if(event.key==='Enter'||event.key===' '){event.preventDefault();activate(p.key);}
  });
  tabs.set(p.key,button);list.append(button);
 }
 function followHash(){
  const hash=decodeURIComponent(win.location.hash.slice(1));
  const match=panels.find(p=>p.panel.id===hash||(hash==='anatomy-title'&&p.key==='anatomy')||(hash==='motion-score-title'&&p.key==='score')||(hash==='activity-lab-title'&&p.key==='activity')||(hash==='detail-actor'&&p.key==='details'));
  if(match)activate(match.key,{persist:false});
 }
 list.dataset.initialized='true';focus.addEventListener('click',()=>setFocus(!focused));
 win.addEventListener('resize',updateViewport,{passive:true});
 win.addEventListener('hashchange',followHash);
 updateViewport();
 let saved=null;try{saved=storage?.getItem(WORKSPACE_STORAGE_KEY)}catch{}
 activate(WORKSPACE_PANES.some(p=>p.key===saved)?saved:'activity',{persist:false});
 followHash();
 experience=createViewerExperience({doc,win,storage,studio,activePane:()=>active,setFocus,activatePane:(key)=>activate(key),isFocused:()=>focused});
 const api=Object.freeze({getState:snapshot,activatePane:(key)=>activate(key),setFocus,refreshViewport:updateViewport,...experience.api,capabilities:()=>Object.freeze({presentation:'VIEWPORT_ADAPTIVE',selectedModel:'MOTION_STUDIO_OWNER',sourceAndExport:'UNCHANGED',threeD:'ON_DEMAND',nativeDesktop:'NOT_IMPLEMENTED_HERE',cliApiMcpParity:'ROADMAP',panelVisibility:'PRESENTATION_ONLY',helpMode:'PROGRESSIVE_DISCLOSURE'})});
 Object.defineProperty(win,'oneirifactWorkspace',{configurable:true,enumerable:false,value:api});
 return api;
}
