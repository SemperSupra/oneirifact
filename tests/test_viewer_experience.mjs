import test from 'node:test';
import assert from 'node:assert/strict';
import {PANEL_STATE_KEY,HELP_STATE_KEY,VIEWER_JOURNEYS,parsePanelState,parseExplanationState} from '../site/motion/viewer-experience.js';

test('named viewer controls, full domain of user journeys and stable storage IDs',()=>{
 assert.deepEqual(VIEWER_JOURNEYS,['watch','create','shape','inspect','export']);
 assert(Object.isFrozen(VIEWER_JOURNEYS));
 assert(PANEL_STATE_KEY.startsWith('oneirifact.workspace.'));
 assert(HELP_STATE_KEY.startsWith('oneirifact.workspace.'));
 assert.notEqual(PANEL_STATE_KEY,HELP_STATE_KEY);
});
test('explicit saved panel states remain independent and malformed storage fails open',()=>{
 assert.deepEqual(parsePanelState('{"library":false,"inspector":true}'),{library:false,inspector:true});
 assert.deepEqual(parsePanelState('{"library":true,"inspector":false}'),{library:true,inspector:false});
 assert.deepEqual(parsePanelState('{"library":false,"inspector":false}'),{library:false,inspector:false});
 for(const malformed of [null,'','bad','true','[]','{"library":1,"inspector":false}','{"library":false}','{"library":true,"inspector":"hidden"}','{'.repeat(301)]){
  assert.deepEqual(parsePanelState(malformed),{library:true,inspector:true},String(malformed).slice(0,35));
 }
});
test('explanation modes admit only known safe IDs and bounded JSON storage',()=>{
 const keys=['source','body','contact'];
 assert.deepEqual(parseExplanationState(null,keys),{mode:'none',opened:{}});
 assert.deepEqual(parseExplanationState('{"mode":"custom","opened":{"source":true,"body":false,"unexpected":true}}',keys),{mode:'custom',opened:{source:true,body:false}});
 assert.deepEqual(parseExplanationState('{"mode":"all","opened":{}}',keys),{mode:'all',opened:{}});
 assert.deepEqual(parseExplanationState('{"mode":"suggested","opened":{"source":true}}',keys),{mode:'suggested',opened:{source:true}});
 for(const malformed of ['not json','{}','{"mode":"run","opened":{}}','{"mode":"custom","opened":[]}','"'.repeat(6001)])assert.deepEqual(parseExplanationState(malformed,keys),{mode:'none',opened:{}});
 for(const invalid of [[...Array(81).keys()].map(String),[3],['', 'source']])assert.throws(()=>parseExplanationState(null,invalid));
});
