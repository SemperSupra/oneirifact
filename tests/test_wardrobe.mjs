import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {serializeMotionGLB} from '../site/human/parametric-human.js';
import {wardrobeProfile,buildWardrobe,withWardrobeForExport} from '../site/human/wardrobe.js';
import {readMotionFixture} from './motion_fixture.mjs';
const hash=x=>createHash('sha256').update(new Uint8Array(x.buffer||x,x.byteOffset||0,x.byteLength)).digest('hex');
const raw=await readMotionFixture(process.argv[2]||'site/motion/data','r245-female185flat');
const model=new MotionModel(raw),before=hash(raw),positions=hash(model.meshes[0].position);
assert.deepEqual(wardrobeProfile({presentation:'feminine',activity:'swimming_backstroke'}).garments,['swimsuit']);
assert.deepEqual(wardrobeProfile({presentation:'masculine',activity:'swimming_backstroke'}).garments,['swim_trunks']);
assert.equal(wardrobeProfile({presentation:'masculine',activity:'walking'}).footwear,'casual_shoes');
assert.equal(wardrobeProfile({presentation:'feminine',activity:'walking'}).footwear,'flats');
assert.equal(wardrobeProfile({presentation:'masculine',ageYears:1,activity:'standing'}).garments[0],'romper');
assert.equal(wardrobeProfile({activity:'pushup_palm'}).footwear,'barefoot');
for(const input of [{ageYears:NaN},{ageYears:-1},{ageYears:131},{style:'unknown'},{presentation:'unknown'}])assert.throws(()=>wardrobeProfile(input));
const results=[];
for(const style of ['everyday','sport','swim','source']){
  const binding=buildWardrobe(model,[{presentation:'feminine',ageYears:30}],{style,activity:'push_up'});
  assert.equal(hash(raw),before);assert.equal(hash(model.meshes[0].position),positions);
  if(style==='source'){assert.equal(binding.meshes.length,0);assert.equal(binding.hiddenSourceMeshIndices.length,0);continue}
  assert.equal(binding.hiddenSourceMeshIndices.length,4);
  for(const m of binding.meshes){
    assert(m.indices.length>0&&m.position.every(Number.isFinite));assert.equal(m.weightSets,3);
    for(let i=0;i<m.count;i++){
      const v=m.exportExtras.source_vertex_indices[i];let sum=0;
      for(let s=0;s<3;s++)for(let k=0;k<4;k++){
        assert.equal(m.weights[s][i*4+k],model.meshes[0].weights[s][v*4+k]);
        assert.equal(m.joints[s][i*4+k],model.meshes[0].joints[s][v*4+k]);sum+=m.weights[s][i*4+k];
      }
      assert(Math.abs(sum-1)<2e-5);
      const d=Math.hypot(...[0,1,2].map(k=>m.position[i*3+k]-model.meshes[0].position[v*3+k]));
      assert(Math.abs(d-m.exportExtras.offset_m)<2e-7);
    }
  }
  const output=serializeMotionGLB(withWardrobeForExport(model,binding)),replay=new MotionModel(output.buffer);
  assert.equal(replay.doc.extras.oneirifact_wardrobe.selection_style,style);
  assert.equal(replay.maximumInfluences,9);assert.equal(replay.skins[0].joints.length,163);
  assert.equal(replay.meshes.length,1+binding.meshes.length);
  let maxError=0;
  for(const t of [0,.5,1]){
    model.pose('walking',t);replay.pose('walking',t);
    const a=model.vertices(0),b=replay.vertices(0);assert.equal(a.length,b.length);
    for(let i=0;i<a.length;i++)maxError=Math.max(maxError,Math.abs(a[i]-b[i]));
  }
  assert(maxError<2e-6);results.push({style,parts:binding.meshes.length,vertices:binding.meshes.reduce((n,m)=>n+m.count,0),bytes:output.byteLength,max_source_replay_error_m:maxError});
}
console.log(JSON.stringify({schema:'oneirifact.wardrobe-test/v1',status:'PASS',source_bytes_unchanged:hash(raw)===before,results},null,2));
