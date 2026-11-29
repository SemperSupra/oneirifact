import {MOTION_STUDIES,STYLE_PRESETS,compileMotion,sampleMotion,scoreToJSON} from '../human/motion-language.js';
const $=id=>document.getElementById(id);
const labels={
 en:{name:'English',style:'Style',planned:'Semantic score only — no 3D bake, contact forces or anatomical tissue solver',review:'Review this motion plan',download:'Download compiled score'},
 de:{name:'Deutsch',style:'Ausdruck',planned:'Nur semantische Partitur — keine 3D-Berechnung, Kontaktkräfte oder Gewebesimulation',review:'Bewegungsplan bewerten',download:'Kompilierte Partitur herunterladen'},
 th:{name:'ไทย',style:'ลีลา',planned:'แบบแผนการเคลื่อนไหวเท่านั้น — ยังไม่ได้สร้างแอนิเมชัน 3 มิติหรือจำลองแรงและเนื้อเยื่อ',review:'ให้ความเห็นเกี่ยวกับแผนท่าทาง',download:'ดาวน์โหลดข้อมูลท่าทาง'}
};
const styleNames={
 neutral:['Neutral','Neutral','เป็นกลาง'],slow:['Slow','Langsam','ช้า'],speedy:['Fast','Schnell','เร็ว'],
 graceful:['Graceful','Anmutig','สง่างาม'],abrupt:['Abrupt','Abrupt','ฉับพลัน'],robotic:['Robotic','Roboterhaft','เหมือนหุ่นยนต์'],
 clumsy:['Clumsy','Ungeschickt','เก้กัง'],gentle:['Gentle','Sanft','อ่อนโยน'],forceful:['Forceful','Kraftvoll','หนักแน่น']
};
const langIndex={en:0,de:1,th:2};
function node(tag,content){const n=document.createElement(tag);if(content!==undefined)n.textContent=content;return n}
export function initializeMotionLanguage(){
 const container=$('motion-language');if(!container)return null;
 const scene=$('score-scene'),style=$('score-style'),language=$('score-language'),seek=$('score-seek'),status=$('score-status'),table=$('score-table'),active=$('score-active'),download=$('score-download'),feedback=$('score-feedback');
 for(const s of MOTION_STUDIES){const opt=node('option',s.title);opt.value=s.id;scene.append(opt)}
 for(const key of Object.keys(STYLE_PRESETS)){const opt=node('option',key);opt.value=key;style.append(opt)}
 let compiled=null,lastURL=null;
 function draw(){
  const def=MOTION_STUDIES.find(x=>x.id===scene.value),l=labels[language.value]||labels.en,ix=langIndex[language.value]||0;
  status.textContent=l.planned+'. '+def.requirements.join(', ')+'.';
  $('score-style-label').textContent=l.style;
  for(const option of style.options)option.textContent=styleNames[option.value]?.[ix]||option.value;
  compiled=compileMotion(def,{style:style.value});
  seek.max=String(compiled.duration_s);seek.value='0';seek.disabled=false;
  table.replaceChildren();const head=node('tr');for(const title of ['Start (s)','End (s)','Actor','Channel','Primitive','Target'])head.append(node('th',title));const h=node('thead');h.append(head);table.append(h);
  const body=node('tbody');for(const lane of compiled.lanes){const row=node('tr');for(const x of [lane.start_s.toFixed(2),lane.end_s.toFixed(2),lane.actor,lane.channel,lane.primitive,lane.target||'—'])row.append(node('td',x));body.append(row)}table.append(body);
  if(lastURL)URL.revokeObjectURL(lastURL);
  const blob=new Blob([scoreToJSON(compiled)],{type:'application/json'});lastURL=URL.createObjectURL(blob);download.href=lastURL;download.download=compiled.id+'-motion-score.json';download.textContent=l.download;
  feedback.textContent=l.review;sample();updateFeedback();
 }
 function sample(){
  if(!compiled)return;const time=Number(seek.value),out=sampleMotion(compiled,time);
  $('score-time').textContent=time.toFixed(2)+' / '+compiled.duration_s.toFixed(2)+' s';
  const actions=out.active.map(x=>x.actor+' · '+x.channel+' · '+x.primitive+' ('+(x.progress*100).toFixed(0)+'%)');
  active.textContent=actions.join(' | ')||'No active directives at this instant.';
  updateFeedback();
 }
 function updateFeedback(){
  if(!compiled)return;
  const title='Motion review: '+compiled.id;
  const body=[
   'MotionScore ID: '+compiled.id,
   'Expressive style: '+compiled.style,
   'Time (seconds): '+Number(seek.value).toFixed(2),
   'Build: R261 semantic prototype; not physically validated',
   '',
   'Observed behavior / expected motion:',
   '',
   'Body, face, hands, feet, eyes, contact or anatomy issue:',
   '',
   'Browser/OS/device (optional):'
  ].join('\n');
  feedback.href='https://github.com/SemperSupra/oneirifact/issues/new?'+new URLSearchParams({title,body}).toString();
 }
 scene.addEventListener('change',draw);style.addEventListener('change',draw);language.addEventListener('change',draw);seek.addEventListener('input',sample);
 draw();
 return {getPlan:()=>compiled,setStudy(id){if(!MOTION_STUDIES.some(s=>s.id===id))throw Error('Unknown motion study');scene.value=id;draw();return compiled},setStyle(id){if(!Object.hasOwn(STYLE_PRESETS,id))throw Error('Unknown style');style.value=id;draw();return compiled}};
}
if(typeof document!=='undefined')window.oneirifactMotionLanguage=initializeMotionLanguage();
