import assert from 'node:assert/strict';
import {setBodyClothingVisible,captureBodyCamera,restoreBodyCamera,CLOTHING_VISIBILITY_KEY} from '../site/human/body-shape-studio.js';

function material(color,mode='OPAQUE'){
  return {mode,calls:0,pbrMetallicRoughness:{baseColorFactor:color.slice(),setBaseColorFactor(value){this.baseColorFactor=value.slice();}},
    getAlphaMode(){return this.mode;},setAlphaMode(value){this.mode=value;this.calls++;}};
}
const body=material([.6,.7,.8,1]),shirt=material([.2,.3,.4,1]),sheer=material([.1,.2,.3,.4],'BLEND');
const view={src:'exact-source',loaded:true,model:{materials:[body,shirt,sheer]},positions:new Float32Array([0,1,2,3,4,5]),
  getCameraOrbit:()=>({theta:.7,phi:1.3,radius:2.8}),getCameraTarget:()=>({x:.1,y:.9,z:-.2}),getFieldOfView:()=>32,
  updateComplete:Promise.resolve(),jumpCameraToGoal(){this.cameraRestored=true;}};
const originalPositions=Array.from(view.positions),camera=captureBodyCamera(view);
for(let i=0;i<3;i++){
  assert(setBodyClothingVisible(view,false));assert.equal(shirt.mode,'BLEND');assert.equal(shirt.pbrMetallicRoughness.baseColorFactor[3],0);assert.equal(sheer.pbrMetallicRoughness.baseColorFactor[3],0);
  assert(setBodyClothingVisible(view,true));assert.equal(shirt.mode,'OPAQUE');assert.deepEqual(shirt.pbrMetallicRoughness.baseColorFactor,[.2,.3,.4,1]);assert.equal(sheer.mode,'BLEND');assert.deepEqual(sheer.pbrMetallicRoughness.baseColorFactor,[.1,.2,.3,.4]);
}
assert.equal(body.calls,0);assert.deepEqual(body.pbrMetallicRoughness.baseColorFactor,[.6,.7,.8,1]);assert.equal(view.src,'exact-source');assert.deepEqual(Array.from(view.positions),originalPositions);assert.deepEqual(captureBodyCamera(view),camera);
assert.equal(setBodyClothingVisible({model:{materials:[body]}},false),false);assert.equal(setBodyClothingVisible({},true),false);assert.throws(()=>setBodyClothingVisible(view,0),/explicit/);
await restoreBodyCamera(view,camera);assert.equal(view.cameraOrbit,'0.7rad 1.3rad 2.8m');assert.equal(view.cameraTarget,'0.1m 0.9m -0.2m');assert.equal(view.fieldOfView,'32deg');assert(view.cameraRestored);
assert.equal(captureBodyCamera({...view,loaded:false}),null);assert.equal(captureBodyCamera({...view,getFieldOfView:()=>NaN}),null);assert.equal(CLOTHING_VISIBILITY_KEY,'oneirifact-clothing-visible');
console.log('BODY_SHAPE_CLOTHING_AND_CAMERA_PASS');
