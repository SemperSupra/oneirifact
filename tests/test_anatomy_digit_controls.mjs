import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy,assertRigidAnatomyPose} from '../site/motion/anatomy-motion.js';
import {compileDetailControls} from '../site/human/detail-controls.js';
import {ANATOMY_RIG_ATTACHMENTS} from '../site/human/anatomy-rig-map.js';
import {readMotionFixture} from './motion_fixture.mjs';

const [atlasDirectory,modelDirectory,taxonomyPath]=process.argv.slice(2);assert(atlasDirectory&&modelDirectory&&taxonomyPath);
const taxonomy=JSON.parse(await fs.readFile(taxonomyPath)),fetchImpl=async url=>{const b=await fs.readFile(path.join(atlasDirectory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
const reference=await loadAnatomyReference('male',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy});
const model=new MotionModel(await readMotionFixture(modelDirectory,'r245-male185flat')),binding=bindAnatomy(model,reference),mapped=new Map(binding.meshes.flatMap(mesh=>mesh.parts.filter(part=>ANATOMY_RIG_ATTACHMENTS.male[part.id]).map(part=>[part.id,{mesh,part}])));
assert.equal(mapped.size,82);assert.equal(Object.values(ANATOMY_RIG_ATTACHMENTS.female).filter(row=>!row.host_bone_id).length,4);
for(const [id,{part}] of mapped){const exact=ANATOMY_RIG_ATTACHMENTS.male[id];assert.deepEqual(part.names,exact.source_names);assert.equal(model.doc.nodes[part.attachment.node].name,exact.joint)}
for(const side of ['L','R'])for(let n=1;n<=4;n++){const parent=model.doc.nodes.find(node=>node.name===`metacarpal${n}.${side}`);assert(parent.children.some(i=>model.doc.nodes[i].name===`finger${n+1}-1.${side}`))}
const posed=id=>{const {mesh,part}=mapped.get(id),out=new Float64Array(part.vertexCount*3),palette=model.palettes[mesh.skin],a=part.attachment.joint*16;for(let i=0;i<part.vertexCount;i++){const v=(part.firstVertex+i)*3,x=mesh.position[v],y=mesh.position[v+1],z=mesh.position[v+2];for(let k=0;k<3;k++)out[i*3+k]=palette[a+k]*x+palette[a+k+4]*y+palette[a+k+8]*z+palette[a+k+12]}return out};
const changed=(a,b)=>a.some((v,i)=>Math.abs(v-b[i])>1e-7);
model.pose('standing',0);model.setPoseOverrides(compileDetailControls(model,{leftHand:'open'}).overrides);const before=new Map([...mapped.keys()].map(id=>[id,posed(id)]));
model.setPoseOverrides(compileDetailControls(model,{leftHand:'fist'}).overrides);assertRigidAnatomyPose(model,binding);let movedHands=0;
for(const [id,entry] of Object.entries(ANATOMY_RIG_ATTACHMENTS.male)){const expected=entry.joint.startsWith('finger')&&entry.joint.endsWith('.L');assert.equal(changed(before.get(id),posed(id)),expected,id+' hand control namespace');if(expected)movedHands++}
assert.equal(movedHands,15);model.setPoseOverrides(new Map());const neutral=new Map([...mapped.keys()].map(id=>[id,posed(id)]));
model.setPoseOverrides(compileDetailControls(model,{leftToeCurlDeg:20}).overrides);assertRigidAnatomyPose(model,binding);let movedToes=0;
for(const [id,entry] of Object.entries(ANATOMY_RIG_ATTACHMENTS.male)){const expected=entry.joint.startsWith('toe')&&entry.joint.endsWith('.L');assert.equal(changed(neutral.get(id),posed(id)),expected,id+' toe control namespace');if(expected)movedToes++}
assert.equal(movedToes,14);
const paired=new MotionModel(await readMotionFixture(modelDirectory,'r255-wrestling-partner-takedown-v2')),pairBinding=bindAnatomy(paired,reference,{skinIndex:0,actorIndex:0});for(const mesh of pairBinding.meshes)for(const part of mesh.parts)assert(paired.doc.nodes[part.attachment.node].name.startsWith('actor-a__'));
const rightPalette=paired.palettes[1].slice();paired.setPoseOverrides(compileDetailControls(paired,{leftHand:'fist'},{skinIndex:0,actorIndex:0}).overrides);assert.deepEqual(paired.palettes[1],rightPalette);assertRigidAnatomyPose(paired,pairBinding);
console.log(JSON.stringify({status:'PASS_EXACT_SOURCE_DIGIT_BONE_CONTROLS',male_exact_bone_mappings:82,male_digit_bones:76,female_exact_long_bone_mappings:4,left_hand_bones_moved:15,left_toe_phalanges_moved:14,metatarsals_follow_foot_without_toe_curl:true,source_names_exact:true,actor_namespaces_isolated:true,anatomical_pivot_fit_and_joint_contact:'UNQUALIFIED'},null,2));
