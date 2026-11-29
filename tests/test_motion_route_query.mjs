import {test} from 'node:test';
import assert from 'node:assert/strict';
import {motionRouteQuery} from '../site/motion/motion-route.js';
const query=(p,c,s)=>new URLSearchParams(motionRouteQuery(p,c,s));
test('actual source Motion route retains selected package, clip and explicit local design',()=>{
  const q=query('r245-female185flat','walking','?design=local');
  assert.equal(q.get('package'),'r245-female185flat');
  assert.equal(q.get('clip'),'walking');
  assert.equal(q.get('design'),'local');
  assert.equal(q.getAll('design').length,1);
});
test('transferred design marker survives repeated clip changes without leaking other query keys',()=>{
  const once=motionRouteQuery('r245-female185flat','walking','?design=local&debug=secret');
  const twice=query('r245-female185flat','sitting',once);
  assert.equal(twice.get('design'),'local');
  assert.equal(twice.get('clip'),'sitting');
  assert.equal(twice.has('debug'),false);
  assert.equal([...twice.keys()].length,3);
});
test('reject duplicate design markers and unsupported/untrusted URL state',()=>{
  for(const input of ['?design=local&design=remote','?design=remote','?design=LOCAL','?design=%00local','?secret=leak']){
    const q=query('a','b',input);
    assert.equal(q.has('design'),false,input);
    assert.equal(q.has('secret'),false,input);
  }
});
test('special characters in canonical package/clip are URL escaped, no incidental aliases',()=>{
  const q=query('a&b','clip / %','?design=local&package=injected&clip=wrong');
  assert.equal(q.get('package'),'a&b');
  assert.equal(q.get('clip'),'clip / %');
  assert.equal(q.get('design'),'local');
  assert.equal(q.getAll('package').length,1);
  assert.equal(q.getAll('clip').length,1);
});
test('do not silently produce unusable empty package or clip targets',()=>{
  for(const args of [[null,'a'],['', 'a'],['a',''],['a',null]])assert.throws(()=>motionRouteQuery(...args));
});
