import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=file=>readFileSync(new URL('../site/'+file,import.meta.url),'utf8');

test('stale GLB is rejected after edits, errors and superseded builds',()=>{
 const js=source('human/body-shape-studio.js');
 const state=vm.runInNewContext('('+js.slice(js.indexOf('function createExportState'),js.indexOf('export function initializeBodyShapeStudio'))+')()');
 const reject=code=>assert.throws(()=>state.requireApplied(),e=>e.code===code);
 reject('UNAPPLIED_CHANGES');
 state.finish(state.begin(),true);state.requireApplied();
 state.edit();reject('UNAPPLIED_CHANGES');
 const first=state.begin();reject('BUILD_PENDING');
 state.edit();state.finish(first,true);reject('UNAPPLIED_CHANGES');
 const second=state.begin(),third=state.begin();
 assert.equal(state.finish(second,true),false);reject('BUILD_PENDING');
 state.finish(third,false);reject('BUILD_FAILED');
 state.finish(state.begin(),true);state.requireApplied();
 assert.match(js,/download\(exportModel\(\)/);
 assert.match(js,/exportModel,getExportState:exportsState.snapshot/);
});
test('theme resolves OS changes, preference, storage failure and reset',()=>{
 for(const denied of [true,false]){
  const root={dataset:{}},events={},select={replaceChildren(...args){assert.equal(args.length,4)},addEventListener(k,f){events[k]=f}};
  const os={matches:false,addEventListener(k,f){events.os=f}};
  const localStorage={getItem(){if(denied)throw Error();return 'contrast'},setItem(){if(denied)throw Error()}};
  vm.runInNewContext(source('human/appearance.js'),{document:{documentElement:root,querySelector:()=>select},window:{addEventListener(k,f){events[k]=f}},Option:function(){},matchMedia:()=>os,localStorage});
  assert.equal(root.dataset.palette,denied?'light':'contrast');
  os.matches=true;events.os();assert.equal(root.dataset.palette,denied?'dark':'contrast');
  select.value='light';events.change();events.os();assert.equal(root.dataset.palette,'light');
  events.storage({key:'oneirifact-theme',newValue:'dark'});assert.equal(select.value,'dark');
  events.storage({key:null,newValue:null});assert.equal(select.value,'system');
 }
});
test('viewer comes before secondary help and exports preserve panels',()=>{
 const markup=source('motion/index.html');
 assert(markup.indexOf('id="studio"')<markup.indexOf('id="help-show-all"'));
 assert(markup.indexOf('id="stage"')<markup.indexOf('class="review-actions"'));
 assert.doesNotMatch(source('motion/viewer-experience.js').split("else if(name==='export')")[1].split('for(const button')[0],/setPanels/);
});
