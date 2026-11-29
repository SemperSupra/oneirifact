import {parseHumanDesign,keys,bounds,DESIGN_STORAGE_KEY} from './parametric-human.js';

const field=id=>document.getElementById(id);
const box=document.createElement('div');box.className='human-motion-transfer';
const button=document.createElement('button');button.id='use-design-motion';button.type='button';button.textContent='Use this design in Motion';
const note=document.createElement('p');note.id='design-transfer-status';note.className='human-description';note.setAttribute('role','status');note.textContent='Carry these body parameters into an activity. Contact and motion quality must be checked again after a shape change.';
button.setAttribute('aria-describedby',note.id);box.append(button,note);field('apply').insertAdjacentElement('afterend',box);

function currentDesign(){
  if(window.bodyShapeStudio?.getDesign)return parseHumanDesign(window.bodyShapeStudio.getDesign());
  return parseHumanDesign({schema:'oneirifact.shared-human-design/v1',mode:field('mode').value,gender:field('gender').value,presentation:field('presentation').value,linked:field('linked').checked,
    shape:{schema:'oneirifact.shared-adult-morphology/v1',common:Object.fromEntries(Object.keys(bounds).map(k=>[k,Number(field(k).value)])),appearance_mix:Number(field('mix').value),regional:Object.fromEntries(keys.map(k=>[k,Number(field(k).value)])),anatomical_configuration:field('anatomy').value}});
}
button.addEventListener('click',()=>{
  try{const design=currentDesign();localStorage.setItem(DESIGN_STORAGE_KEY,JSON.stringify(design));location.assign(new URL('../motion/?design=local',import.meta.url));}
  catch(error){note.textContent='The design could not be transferred: '+error.message+'. You can save its JSON here and open that file in Motion Studio.';}
});
