import test from 'node:test';
import assert from 'node:assert/strict';
import {VIEWER_PANEL_STATE_PREFIX,parseViewerPanelState} from '../site/viewer-panel-controls.js';

test('viewer panel preferences are private to each surface, not a model transaction',()=>{
 assert.equal(VIEWER_PANEL_STATE_PREFIX,'oneirifact.panels.v1.');
 assert.deepEqual(parseViewerPanelState(null,['controls']),{controls:true});
 assert.deepEqual(parseViewerPanelState('{"controls":false}',['controls']),{controls:false});
 assert.deepEqual(parseViewerPanelState('{"configuration":true,"hierarchy":false}',['configuration','hierarchy']),{configuration:true,hierarchy:false});
 assert.deepEqual(parseViewerPanelState('{"configuration":false,"hierarchy":false}',['configuration','hierarchy']),{configuration:false,hierarchy:false});
});
test('malformed preferences fail open with every control accessible',()=>{
 for(const raw of ['oops','[]','true','null','{"controls":"false"}','{'.repeat(513)]){
  assert.deepEqual(parseViewerPanelState(raw,['controls']),{controls:true});
 }
 assert.deepEqual(parseViewerPanelState('{"configuration":false}',['configuration','hierarchy']),{configuration:false,hierarchy:true});
});
test('invalid or huge panel key sets are rejected',()=>{
 for(const invalid of [[],[''],[2],Array.from({length:9},(_,i)=>''+i)])assert.throws(()=>parseViewerPanelState(null,invalid));
});
