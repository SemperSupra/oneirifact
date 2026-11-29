import test from 'node:test';
import assert from 'node:assert/strict';
import {WORKSPACE_PANES,WORKSPACE_STORAGE_KEY,classifyWorkspace,canvasPixelSize} from '../site/motion/adaptive-workspace.js';
test('stable inspector panes are named, unique and usable by humans and automation',()=>{
 const keys=WORKSPACE_PANES.map(p=>p.key);
 assert.deepEqual(keys,['activity','score','body','anatomy','details']);
 assert.equal(new Set(keys).size,keys.length);
 assert(WORKSPACE_STORAGE_KEY.startsWith('oneirifact.'));
 assert(WORKSPACE_PANES.every(p=>p.selector&&p.label&&Object.isFrozen(p)));
});
test('viewport classification is based on CSS width and height, not physical device type',()=>{
 for(const [width,height,expect] of [
  [320,700,'compact'],[390,844,'compact'],[820,1180,'compact'],
  [1366,768,'medium'],[1440,900,'medium'],
  [2560,1440,'expanded'],[3840,1080,'expanded'],
  [2560,600,'compact'],[1500,680,'expanded']
 ])assert.equal(classifyWorkspace(width,height),expect,width+'x'+height);
 for(const [width,height] of [[0,700],[NaN,1000],[1000,Infinity],[-1,900]])assert.throws(()=>classifyWorkspace(width,height));
});
test('high-DPI render budget avoids unbounded memory while retaining full resolution when cheap',()=>{
 for(const [w,h,dpr,budget] of [[390,760,3,4000000],[1600,850,2,8000000],[3440,1440,2,8000000],[1280,720,1,8000000]]){
  const size=canvasPixelSize(w,h,dpr,{pixelBudget:budget});
  assert(size.width>0&&size.height>0&&size.physicalPixels<=budget+Math.max(w,h)*3);
  assert(size.effectiveDpr<=Math.min(dpr,2));
  assert(Math.abs(size.width/size.height-w/h)<.004);
 }
 const bounded=canvasPixelSize(3440,1440,2,{pixelBudget:8000000});
 assert(bounded.limitedByBudget);
 const regular=canvasPixelSize(800,400,2,{pixelBudget:8000000});
 assert.equal(regular.width,1600);
 assert.equal(regular.height,800);
 for(const args of [[0,10,1],[10,-10,1],[10,10,0],[10,10,NaN]])assert.throws(()=>canvasPixelSize(...args));
});
